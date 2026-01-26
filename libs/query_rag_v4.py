import os
import json
from collections import Counter
from typing import List, Dict, Tuple

# LangChain Imports
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.documents import Document

# --- CONFIGURATION ---
PERSIST_DIRECTORY = "./chroma_db_aduanera"
# Make sure your GOOGLE_API_KEY is set in the environment
os.environ["GOOGLE_API_KEY"] = "AIzaSyBt8z_sEMpbRz49swnjIN15_TV1auZHbNA"

class TariffAgent:
    def __init__(self):
        # Initialize Core Components
        self.embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")
        
        if not os.path.exists(PERSIST_DIRECTORY):
            raise FileNotFoundError(f"Database not found at {PERSIST_DIRECTORY}. Run ingest_rag.py first.")
            
        self.vectorstore = Chroma(
            persist_directory=PERSIST_DIRECTORY,
            embedding_function=self.embeddings
        )
        
        # Use temperature=0 for strict legal reasoning
        self.llm = ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)

    def step_1_normalize_term(self, user_input: str) -> str:
        """
        Translates commercial slang into technical NCM terminology.
        Example: "iPhone" -> "Teléfono celular inteligente..."
        """
        print(f"\n[STEP 1] Normalizing term: '{user_input}'...")
        
        # PROMPT EN ESPAÑOL
        template = """
        Eres un Experto en Terminología Aduanera. Tu tarea es convertir el INPUT DEL USUARIO (nombre comercial o jerga) en una DESCRIPCIÓN TÉCNICA apropiada para el Nomenclador Común del Mercosur (NCM).
        
        Reglas:
        1. Elimina marcas comerciales (ej: 'Nike' -> 'Calzado deportivo').
        2. Explicita los materiales si están implícitos (ej: 'Tupper' -> 'Recipiente de plástico para uso doméstico').
        3. Usa terminología formal del NCM/Sistema Armonizado.
        4. Genera SOLAMENTE la frase técnica en español. No des explicaciones.
        
        Input del Usuario: {input}
        Descripción Técnica NCM:
        """
        prompt = ChatPromptTemplate.from_template(template)
        chain = prompt | self.llm | StrOutputParser()
        
        normalized = chain.invoke({"input": user_input})
        print(f"   -> Result: '{normalized}'")
        return normalized

    def step_2_identify_chapter(self, tech_term: str) -> str:
        """
        Identifies the most likely Chapter (2 digits) by scanning the Nomenclator.
        """
        print(f"\n[STEP 2] Identifying Chapter for: '{tech_term}'...")
        
        # Broad search in Nomenclator
        results = self.vectorstore.similarity_search(
            tech_term, 
            k=10,
            filter={"type": "nomenclator"}
        )
        
        # Count frequency of Chapters in results
        chapter_counts = Counter()
        for doc in results:
            chap = doc.metadata.get("chapter_id")
            if chap:
                chapter_counts[chap] += 1
        
        if not chapter_counts:
            return None

        # Get the most frequent chapter
        best_chapter = chapter_counts.most_common(1)[0][0]
        print(f"   -> Most likely Chapter detected: {best_chapter}")
        return best_chapter

    def step_3_legal_validation(self, chapter_id: str, tech_term: str) -> Tuple[bool, str]:
        """
        The 'Gatekeeper'. Retrieves Legal Notes for the Chapter/Section and checks for exclusions.
        Returns: (is_valid, reasoning)
        """
        print(f"\n[STEP 3] Validating Legal Notes for Chapter {chapter_id}...")
        
        # 1. Retrieve Chapter Notes
        chap_notes = self.vectorstore.similarity_search(
            "nota legal", k=15,
            filter={"$and": [{"type": "legal_note"}, {"associated_code": chapter_id}, {"level": "chapter"}]}
        )
        
        context_text = "\n".join([doc.page_content for doc in chap_notes])
        
        if not context_text:
            print("   -> No specific Legal Notes found. Proceeding with caution.")
            return True, "No se encontraron notas de exclusión en la base de datos."

        # 3. LLM Analysis - PROMPT EN ESPAÑOL
        template = """
        Eres un Oficial Legal de Aduanas Senior. 
        Tu misión es verificar si el PRODUCTO está legalmente EXCLUIDO del Capítulo {chapter} basándote en las Notas Legales proporcionadas.

        --- PRODUCTO ---
        {product}

        --- NOTAS LEGALES (Capítulo {chapter}) ---
        {context}

        --- INSTRUCCIONES ---
        Analiza principalmente las "Notas de Exclusión" (ej: "Este capítulo no comprende...", "Se excluyen...").
        
        Si el producto ESTÁ EXCLUIDO, responde: "EXCLUIDO: [Motivo breve y cita de la Nota]"
        Si el producto pertenece a este capítulo (o no hay exclusión), responde: "VALIDO"
        """
        
        prompt = ChatPromptTemplate.from_template(template)
        chain = prompt | self.llm | StrOutputParser()
        
        decision = chain.invoke({"chapter": chapter_id, "product": tech_term, "context": context_text})
        print(f"   -> Legal Verdict: {decision.strip()}")
        
        if "EXCLUIDO" in decision.upper():
            return False, decision
        return True, decision

    def step_4_find_heading_and_subheading(self, chapter_id: str, tech_term: str) -> str:
        """
        Drills down within the verified Chapter to find Heading (4-digit) and Subheading.
        """
        print(f"\n[STEP 4] Drilling down in Chapter {chapter_id}...")
        
        # Search ONLY within the validated Chapter
        results = self.vectorstore.similarity_search(
            tech_term,
            k=8,
            filter={"$and": [{"type": "nomenclator"}, {"chapter_id": chapter_id}]}
        )
        
        context_docs = "\n".join([f"[{doc.metadata.get('code')}] {doc.page_content}" for doc in results])
        
        # PROMPT EN ESPAÑOL
        template = """
        Eres un Especialista en Clasificación Arancelaria.
        Hemos validado legalmente que el producto pertenece al Capítulo {chapter}.
        Ahora, debes determinar la mejor PARTIDA (4 dígitos) y SUBPARTIDA (NCM).

        --- PRODUCTO ---
        {product}

        --- POSICIONES CANDIDATAS (Capítulo {chapter}) ---
        {context}

        --- TAREA ---
        1. Selecciona la Partida (4 dígitos) más específica según el texto.
        2. Dentro de esa partida, selecciona la Subpartida/Posición NCM más adecuada.
        3. Explica tu razonamiento basándote en los textos de partida.

        Formato de Respuesta:
        **Posición NCM:** [Código]
        **Razonamiento:** [Explicación técnica]
        """
        
        prompt = ChatPromptTemplate.from_template(template)
        chain = prompt | self.llm | StrOutputParser()
        
        final_verdict = chain.invoke({"chapter": chapter_id, "product": tech_term, "context": context_docs})
        return final_verdict

    def classify(self, user_query: str):
        print(f"--- STARTING HIERARCHICAL CLASSIFICATION FOR: '{user_query}' ---")
        
        # 1. Normalize
        tech_term = self.step_1_normalize_term(user_query)
        if not tech_term:
            print("❌ No se pudo identificar el termino tecnico.")
            return
        
        # 2. Identify Chapter
        chapter_id = self.step_2_identify_chapter(tech_term)
        if not chapter_id:
            print("❌ No se pudo identificar un Capítulo relevante.")
            return

        # 3. Legal Validation
        is_valid, reason = self.step_3_legal_validation(chapter_id, tech_term)
        
        if not is_valid:
            print(f"❌ ALTO: El producto está legalmente excluido del Capítulo {chapter_id}.")
            print(f"Motivo: {reason}")
            print("El sistema debería buscar ahora en el capítulo mencionado en la exclusión (Lógica pendiente de implementar).")
            return

        # 4. Final Classification
        result = self.step_4_find_heading_and_subheading(chapter_id, tech_term)
        
        print("\n=== REPORTE FINAL DE CLASIFICACIÓN ===")
        print(f"Producto: {user_query} ({tech_term})")
        print(f"Capítulo Validado: {chapter_id}")
        print(result)

# --- EXECUTION ---
if __name__ == "__main__":
    agent = TariffAgent()
    while True:
        q = input("\nIngrese mercadería (o 'q' para salir): ")
        if q.lower() in ['q', 'exit']: break
        agent.classify(q)