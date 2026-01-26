import os
import argparse
from typing import List

# LangChain Imports
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough

# --- CONFIGURATION ---
PERSIST_DIRECTORY = "./chroma_db_aduanera"
# Ensure your API Key is set
# os.environ["GOOGLE_API_KEY"] = "YOUR_API_KEY"
os.environ["GOOGLE_API_KEY"] = "AIzaSyBt8z_sEMpbRz49swnjIN15_TV1auZHbNA"

def format_docs(docs: List) -> str:
    """
    Helper function to format retrieved documents into a string for the prompt.
    Includes metadata source to help the LLM cite sources correctly.
    """
    formatted_text = ""
    for doc in docs:
        source_type = doc.metadata.get("type", "desconocido")
        code = doc.metadata.get("code", "N/A")
        
        formatted_text += f"\n[Fuente: {source_type} | Código: {code}]\n"
        formatted_text += f"Contenido: {doc.page_content}\n"
        formatted_text += "-" * 20
    return formatted_text

def classify_merchandise(query: str):
    print(f"--- Clasificando: '{query}' ---")

    # 1. Initialize Embeddings
    embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")

    # 2. Load the Vector Database
    if not os.path.exists(PERSIST_DIRECTORY):
        print("Error: Database not found. Please run ingest_rag.py first.")
        return

    vectorstore = Chroma(
        persist_directory=PERSIST_DIRECTORY,
        embedding_function=embeddings
    )

    # 3. Define the Retriever
    # Fetch top 10 documents to ensure context coverage (Headings + Explanatory Notes)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 10})

    # 4. Define the LLM (Gemini Pro)
    # Temperature 0 is mandatory for legal/customs strictness.
    llm = ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)

    # 5. Define the Prompt Template in SPANISH
    # We inject the HARDCODED General Rules definitions here.
    template = """
    Eres un experto Clasificador Arancelario de la Aduana Argentina.
    Tu objetivo es determinar la Posición Arancelaria (NCM) correcta para la mercadería descrita.

    --- AXIOMAS: REGLAS GENERALES DE INTERPRETACIÓN (TEXTO LEGAL) ---
    Utiliza estas reglas como base inmutable para tu razonamiento:

    REGLA 1: La clasificación está determinada legalmente por los textos de las partidas y de las Notas de Sección o de Capítulo y, si no son contrarias a los textos de dichas partidas y Notas, de acuerdo con las Reglas siguientes.
    
    REGLA 2:
    a) Cualquier referencia a un artículo alcanza al artículo incompleto o sin terminar, si presenta las características esenciales del completo. También alcanza al completo/terminado cuando se presente desmontado.
    b) Cualquier referencia a una materia alcanza a dicha materia mezclada o asociada con otras. La clasificación de productos mezclados o manufacturas compuestas se efectuará según la Regla 3.

    REGLA 3: Cuando una mercancía pudiera clasificarse en dos o más partidas (por la Regla 2b u otro caso):
    a) La partida más específica tendrá prioridad sobre las más genéricas.
    b) Los productos mezclados, manufacturas compuestas o juegos/surtidos se clasifican según la materia o artículo que les confiera su CARÁCTER ESENCIAL.
    c) Si no aplican a) ni b), se clasifican en la última partida por orden de numeración.

    REGLA 4: Las mercancías que no puedan clasificarse por las reglas anteriores se clasifican en la partida con la que tengan mayor analogía.

    REGLA 5:
    a) Los estuches para cámaras, instrumentos, armas, etc., apropiados para contener un artículo determinado, de uso prolongado y presentados con el artículo, se clasifican con él (salvo que confieran el carácter esencial).
    b) Los envases que contengan mercancías se clasifican con ellas (salvo que sean susceptibles de uso repetido).

    REGLA 6: La clasificación en subpartidas está determinada legalmente por los textos de estas subpartidas y Notas de subpartida, comparando solo subpartidas del mismo nivel.

    --- CONTEXTO RECUPERADO (NOTAS EXPLICATIVAS Y NOMENCLADOR) ---
    Utiliza este contexto para interpretar los axiomas anteriores:
    {context}
    
    --- CONSULTA DEL USUARIO ---
    Mercadería: {question}

    --- INSTRUCCIONES DE RESPUESTA ---
    1. **Análisis Legal:** Comienza citando la Regla General que justifica tu decisión (Ej: "Aplico la Regla 3b porque es un kit...").
    2. **Filtrado:** Verifica Notas de Sección/Capítulo en el contexto que incluyan o excluyan el producto.
    3. **Determinación:** Indica la Posición Arancelaria (NCM) más adecuada.
    4. **Fundamentación:** Basa tu argumento en las Notas Explicativas recuperadas.

    Respuesta:
    """

    prompt = ChatPromptTemplate.from_template(template)

    # 6. Build the Chain
    rag_chain = (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )

    # 7. Execute
    try:
        response = rag_chain.invoke(query)
        print("\n=== RESULTADO DE CLASIFICACIÓN ===\n")
        print(response)
    except Exception as e:
        print(f"Error during execution: {e}")

if __name__ == "__main__":
    while True:
        user_input = input("\nIngrese la descripción de la mercadería (o 'q' para salir): ")
        if user_input.lower() in ['q', 'quit', 'exit']:
            break
        classify_merchandise(user_input)