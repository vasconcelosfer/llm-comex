import os
from collections import defaultdict
from typing import List

# LangChain Imports
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough

# --- CONFIGURACIÓN ---
PERSIST_DIRECTORY = "./chroma_db_aduanera"

os.environ["GOOGLE_API_KEY"] = "AIzaSyBt8z_sEMpbRz49swnjIN15_TV1auZHbNA"
def expand_query_to_ncm_terms(query: str) -> str:
    """
    Usa el LLM para 'traducir' la búsqueda del usuario a terminología NCM.
    Ej: "Parlante" -> "Altavoz Altoparlante Amplificador"
    """
    llm = ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)
    
    template = """
    Actúa como un traductor terminológico para Aduanas.
    Tu tarea es generar 5 palabras clave o frases técnicas del Nomenclador Común del Mercosur (NCM) que sean sinónimos o estén relacionadas técnicamente con la búsqueda del usuario.
    
    NO expliques nada. Solo devuelve las palabras separadas por espacios.
    
    Usuario: "{query}"
    Palabras clave NCM:
    """
    
    prompt = ChatPromptTemplate.from_template(template)
    chain = prompt | llm | StrOutputParser()
    
    expanded_terms = chain.invoke({"query": query})
    print(f"[DEBUG] Expansión de Query: '{query}' -> '{expanded_terms.strip()}'")
    return expanded_terms.strip()

def retrieve_hierarchical_context(vectorstore: Chroma, query: str) -> str:
    # 1. PASO NUEVO: Expansión de Consulta
    # Buscamos tanto por lo que dijo el usuario COMO por los términos técnicos
    ncm_terms = expand_query_to_ncm_terms(query)
    combined_query = f"{query} {ncm_terms}"
    
    # 2. Búsqueda Semántica con la Query Enriquecida
    raw_results = vectorstore.similarity_search(
        combined_query, 
        k=15,
        filter={"type": "nomenclator"} 
    )
    
    # ... (El resto de la lógica de agrupación sigue igual) ...
    candidates = defaultdict(list)
    chapters_involved = set()
    
    for doc in raw_results:
        code = doc.metadata.get("code", "")
        # Limpieza básica de código
        clean_code = code.replace(".", "")
        heading_code = clean_code[:4] 
        
        if len(heading_code) >= 4:
            candidates[heading_code].append(doc)
            chapters_involved.add(heading_code[:2])

    # 3. Recuperar Notas Legales
    legal_context = []
    for chap_id in chapters_involved:
        # Filtramos notas de capítulo y sección
        notes = vectorstore.similarity_search(
            "nota legal", k=15, 
            filter={"$and": [{"type": "legal_note"}, {"associated_code": chap_id}]}
        )
        legal_context.extend(notes)

    # 4. Formatear Contexto
    formatted_context = "--- NOTAS LEGALES Y DE CAPÍTULO ---\n"
    if not legal_context:
        formatted_context += "No se encontraron notas legales específicas para los capítulos candidatos.\n"
    
    seen_notes = set()
    for note in legal_context:
        if note.page_content not in seen_notes:
            formatted_context += f"• [Nota {note.metadata.get('level')} {note.metadata.get('associated_code')}]: {note.page_content}\n"
            seen_notes.add(note.page_content)
    
    formatted_context += "\n--- ANÁLISIS DE PARTIDAS CANDIDATAS ---\n"
    
    if not candidates:
        formatted_context += "No se encontraron partidas candidatas relevantes en la búsqueda.\n"

    for heading, docs in candidates.items():
        formatted_context += f"\n>>> OPCIÓN PARTIDA {heading}:\n"
        docs.sort(key=lambda x: x.metadata.get("level") != "Partida")
        
        for doc in docs:
            level = doc.metadata.get("level", "Posición")
            code = doc.metadata.get("code", "")
            # Recortamos el contenido para no saturar el prompt
            content = doc.page_content[:400] 
            formatted_context += f"   - [{level} {code}]: {content}...\n"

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

    # Recuperación
    context_str = retrieve_hierarchical_context(vectorstore, query)
    
    # Generación
    llm = ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)

    template = """
    Eres un Oficial de Clasificación experto. Tu tarea es clasificar la mercadería basándote EXCLUSIVAMENTE en la lógica legal y el contexto provisto.

    --- CONSULTA ---
    Mercadería: {question}

    --- CONTEXTO ESTRUCTURADO ---
    {context}

    --- INSTRUCCIONES CRÍTICAS ---
    1. **Validación de Candidatos:** El sistema de búsqueda puede haber traído partidas incorrectas por coincidencia de palabras (ej: "Radio" de rueda vs "Radio" FM). 
       - Si una partida candidata es claramente errónea (ej: Partes de vehículos para un producto electrónico), DESCÁRTALA explícitamente citando la Nota Legal pertinente si existe, o usando el sentido común técnico.
    2. **Prioridad:** Notas Legales > Texto de Partida > Reglas Generales.
    3. **Si falta información:** Si ninguna de las partidas candidatas es correcta, indícalo y sugiere en qué Capítulo debería buscarse (usando tu conocimiento general como respaldo).

    --- FORMATO DE RESPUESTA ---
    1. **Análisis de Candidatos Recuperados:** (Evalúa si las partidas provistas en el contexto son pertinentes o errores de homonimia).
    2. **Dictamen Legal:** (Aplica Reglas y Notas).
    3. **Conclusión:** Posición NCM final sugerida.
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