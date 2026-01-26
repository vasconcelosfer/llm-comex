import os
from typing import List, Set
from collections import defaultdict
from collections import Counter

# LangChain Imports
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_core.documents import Document

# --- CONFIGURATION ---
PERSIST_DIRECTORY = "./chroma_db_aduanera"


os.environ["GOOGLE_API_KEY"] = "AIzaSyBt8z_sEMpbRz49swnjIN15_TV1auZHbNA"

# --- CONFIGURACIÓN ---
PERSIST_DIRECTORY = "./chroma_db_aduanera"

def retrieve_hierarchical_context(vectorstore: Chroma, query: str) -> str:
    """
    Esta función recupera documentos pero los ORGANIZA jerárquicamente
    para obligar al LLM a pensar primero en Partidas y luego en Subpartidas.
    """
    
    # 1. Búsqueda Semántica Inicial (Traemos bastantes candidatos, ej: 15)
    # Buscamos "pistas" de dónde puede estar el producto.
    raw_results = vectorstore.similarity_search(
        query, 
        k=15,
        filter={"type": "nomenclator"} # Primero miramos solo nomenclador
    )
    
    # 2. Agrupar por PARTIDA (4 Dígitos)
    # Identificamos qué Partidas (ej: 8518, 8527) compiten.
    candidates = defaultdict(list)
    chapters_involved = set()
    
    for doc in raw_results:
        code = doc.metadata.get("code", "")
        # Asumimos que el código tiene puntos "85.18.xx" o limpio "8518xx"
        # Normalizamos para obtener los primeros 4 chars limpios
        clean_code = code.replace(".", "")
        heading_code = clean_code[:4] # Ej: "8518"
        
        if len(heading_code) == 4:
            candidates[heading_code].append(doc)
            chapters_involved.add(heading_code[:2]) # Ej: "85"

    # 3. Recuperar Notas Legales de los Capítulos Involucrados
    # Esto es CRÍTICO: Traer las reglas de juego de esos capítulos.
    legal_context = []
    for chap_id in chapters_involved:
        notes = vectorstore.similarity_search(
            "nota legal", k=10, 
            filter={"$and": [{"type": "legal_note"}, {"associated_code": chap_id}]}
        )
        legal_context.extend(notes)

    # 4. Construir el Texto del Contexto Estructurado
    formatted_context = "--- NOTAS LEGALES Y DE CAPÍTULO (PRIORIDAD MÁXIMA) ---\n"
    for note in legal_context:
        formatted_context += f"• [Nota Legal Cap {note.metadata.get('associated_code')}]: {note.page_content}\n"
    
    formatted_context += "\n--- ANÁLISIS DE PARTIDAS CANDIDATAS ---\n"
    
    # Iteramos por cada Partida encontrada (Las opciones a evaluar)
    for heading, docs in candidates.items():
        formatted_context += f"\n>>> OPCIÓN PARTIDA {heading}:\n"
        
        # Intentamos poner el texto de la partida primero si está entre los docs
        # (Si el doc es nivel 'Partida', va primero)
        docs.sort(key=lambda x: x.metadata.get("level") != "Partida")
        
        for doc in docs:
            level = doc.metadata.get("level", "Posición")
            code = doc.metadata.get("code", "")
            content = doc.page_content
            formatted_context += f"   - [{level} {code}]: {content}\n"

    return formatted_context

def classify_merchandise_hierarchical(query: str):
    print(f"--- Clasificando Jerárquicamente: '{query}' ---")

    embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")
    
    if not os.path.exists(PERSIST_DIRECTORY):
        print("Error: DB no encontrada.")
        return

    vectorstore = Chroma(
        persist_directory=PERSIST_DIRECTORY,
        embedding_function=embeddings
    )

    # 1. Recuperación Estructurada
    context_str = retrieve_hierarchical_context(vectorstore, query)
    
    # 2. LLM y Prompt
    llm = ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)

    template = """
    Eres un Oficial de Clasificación experto. Debes clasificar siguiendo la LÓGICA JERÁRQUICA del Sistema Armonizado.

    --- CONSULTA ---
    Mercadería: {question}

    --- CONTEXTO ESTRUCTURADO ---
    {context}

    --- INSTRUCCIONES DE RAZONAMIENTO (Paso a Paso) ---
    1. **Descarte por Notas Legales:** Revisa primero las Notas Legales arriba citadas. ¿Alguna nota EXCLUYE la mercadería de un Capítulo o Partida candidata? (Ej: "Este capítulo no comprende...")
    2. **Selección de Partida (4 Dígitos):** De las "Opciones de Partida" listadas abajo, elige la que mejor describa el producto por su TEXTO DE PARTIDA. 
       - Si el texto de la Partida (los primeros 4 dígitos) no cubre el producto, DESCARTA todas sus subpartidas internas.
       - No saltes a una subpartida específica sin validar antes la Partida padre.
    3. **Selección de Subpartida:** Una vez elegida la Partida ganadora, busca dentro de ella la subpartida más específica.

    --- FORMATO DE RESPUESTA ---
    1. **Análisis de Notas Legales:** (Si aplica).
    2. **Análisis de Partidas:** (Compara las opciones de 4 dígitos. Por qué eliges una y descartas la otra).
    3. **Conclusión:** Posición NCM final.
    """

    prompt = ChatPromptTemplate.from_template(template)

    chain = (
        {"context": lambda x: context_str, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )

    try:
        response = chain.invoke(query)
        print("\n=== DICTAMEN JERÁRQUICO ===\n")
        print(response)
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    while True:
        q = input("\nMercadería ('q' salir): ")
        if q.lower() in ['q', 'exit']: break
        classify_merchandise_hierarchical(q)