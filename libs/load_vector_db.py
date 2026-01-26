import os
import json
from typing import List, Dict, Any
from tqdm import tqdm
import time

# LangChain imports
from langchain_core.documents import Document
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

# --- CONFIGURATION ---
# Persistence directory for the vector database
PERSIST_DIRECTORY = "./chroma_db_aduanera"

os.environ["GOOGLE_API_KEY"] = "AIzaSyBt8z_sEMpbRz49swnjIN15_TV1auZHbNA"
# --- JSON PROCESSORS ---

class DocumentLoader:
    """
    Generic class to handle loading of different JSON structures into LangChain Documents.
    """

    @staticmethod
    def load_nomenclator(json_path: str) -> List[Document]:
        """
        Loads the Nomenclator (Tariff Schedule) JSON.
        Expected structure: Flattened list of tariff positions.
        """
        documents = []
        if not os.path.exists(json_path):
            print(f"[WARN] Nomenclator file not found: {json_path}")
            return []

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            for item in data:
                # Primary search text: Hierarchy + Description
                # If 'texto_busqueda' (pre-computed hierarchy) is missing, fallback to description
                search_text = item.get('texto_busqueda') or item.get('descripcion_propia', '')
                
                # Semantic Content: Code + Text
                page_content = f"{item.get('codigo', 'UNKNOWN')} - {search_text}"

                # Metadata for filtering
                meta = item.get("metadata", {})
                rates = item.get("rates", {})

                metadata = {
                    "type": "nomenclator",
                    "code": item.get("codigo"),
                    "level": meta.get("nivel", "unknown"), # e.g., "Partida", "Subpartida"
                    "chapter_id": meta.get("capitulo_id", ""),
                    "section_id": meta.get("seccion_id", ""),
                    # Store rates as stringified JSON to retrieve later without vectorizing numbers
                    "rates_info": json.dumps(rates, ensure_ascii=False)
                }

                documents.append(Document(page_content=page_content, metadata=metadata))
            
            print(f"[INFO] Loaded {len(documents)} Nomenclator records.")
            return documents

        except Exception as e:
            print(f"[ERROR] Failed to load Nomenclator: {e}")
            return []

    @staticmethod
    def load_rule_notes(json_path: str) -> List[Document]:
        """
        Loads the Explanatory Notes for General Rules (previously processed from PDF).
        Expected structure: List of dicts with 'page_content' and 'metadata'.
        """
        documents = []
        if not os.path.exists(json_path):
            print(f"[WARN] Rule Notes file not found: {json_path}")
            return []

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            for item in data:
                # Assuming the JSON already has the LangChain-friendly structure
                # from the previous parsing step.
                content = item.get("page_content", "")
                meta = item.get("metadata", {})
                
                # Enforce consistent type tagging
                meta["type"] = "explanatory_note_rule"
                
                documents.append(Document(page_content=content, metadata=meta))

            print(f"[INFO] Loaded {len(documents)} Rule Explanatory Notes.")
            return documents

        except Exception as e:
            print(f"[ERROR] Failed to load Rule Notes: {e}")
            return []

    @staticmethod
    def load_legal_notes(json_path: str) -> List[Document]:
        """
        Carga Notas Legales con TU estructura específica.
        Estructura esperada:
        {
            "id": "sec_1_nota_2",
            "text": "...",
            "metadata": { "tipo": "...", "seccion_id": "I", ... }
        }
        """
        documents = []
        if not os.path.exists(json_path):
            print(f"[WARN] Archivo no encontrado: {json_path}")
            return []

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            for item in data:
                raw_meta = item.get("metadata", {})
                
                # 1. Extraer campos clave de TU estructura
                tipo_nota = raw_meta.get("tipo", "").lower() # "nota de seccion" / "nota de capitulo"
                seccion_id = raw_meta.get("seccion_id", "")
                capitulo_id = raw_meta.get("capitulo_id", "N/A")
                nota_numero = raw_meta.get("nota_numero", "")
                texto_nota = item.get("text", "")
                
                # Descripciones para enriquecer el contexto (opcionales)
                desc_seccion = raw_meta.get("seccion_desc") or ""
                desc_capitulo = raw_meta.get("capitulo_desc") or ""

                # 2. Determinar Nivel y Código Asociado para filtrado
                level = "unknown"
                associated_code = ""
                context_prefix = ""

                if "seccion" in tipo_nota:
                    level = "section"
                    associated_code = seccion_id # Ej: "I"
                    # Contexto rico para el vector: "Nota de Sección I (Animales vivos...): Texto..."
                    context_prefix = f"Nota Legal {nota_numero} de la Sección {seccion_id} ({desc_seccion}): "
                
                elif "capitulo" in tipo_nota:
                    level = "chapter"
                    associated_code = capitulo_id # Ej: "01"
                    context_prefix = f"Nota Legal {nota_numero} del Capítulo {capitulo_id} ({desc_capitulo}): "
                
                elif "subpartida" in tipo_nota:
                    level = "subheading"
                    associated_code = capitulo_id
                    context_prefix = f"Nota de Subpartida (Capítulo {capitulo_id}): "

                # 3. Crear el contenido final del vector
                final_content = f"{context_prefix}{texto_nota}"

                # 4. Metadata estandarizada para el Retriever
                metadata = {
                    "type": "legal_note",
                    "level": level,           # 'section', 'chapter'
                    "code": associated_code,  # 'I', '01', '85'
                    "note_number": nota_numero,
                    "original_id": item.get("id")
                }

                documents.append(Document(page_content=final_content, metadata=metadata))

            print(f"[INFO] Notas Legales: {len(documents)} cargadas.")
            return documents

        except Exception as e:
            print(f"[ERROR] Error cargando Notas Legales: {e}")
            return []

def main():
    # --- FILE PATHS ---
    # Update these paths to match your actual filenames
    path_nomenclator = "./output/nomenclador_flattened.json"
    path_rule_notes = "./output/explanatory_notes_rules.json"
    path_legal_notes = "./output/arancel_flattened.json" # New file

    all_docs = []

    print("--- Starting Ingestion Process (JSON Mode) ---")

    # 1. Load Documents
    all_docs.extend(DocumentLoader.load_nomenclator(path_nomenclator))
    all_docs.extend(DocumentLoader.load_rule_notes(path_rule_notes))
    all_docs.extend(DocumentLoader.load_legal_notes(path_legal_notes))

    total_docs = len(all_docs)
    if not all_docs:
        print("❌ No hay documentos para procesar.")
        return
    
    print(f"✅ Total de documentos a vectorizar: {total_docs}")

    # Inicializar Embeddings
    embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")
    
    print("--- 2. Iniciando Vectorización por Lotes (Batching) ---")
    print("Esto puede tardar. Se procesarán en bloques para evitar timeouts.")

    # Definimos el tamaño del lote. 100 es un número seguro para evitar Rate Limits agresivos.
    BATCH_SIZE = 100 
    
    # Inicializamos Chroma (si ya existe, carga la persistencia)
    vectorstore = Chroma(
        embedding_function=embeddings,
        persist_directory=PERSIST_DIRECTORY
    )

    # Loop con barra de progreso
    for i in tqdm(range(0, total_docs, BATCH_SIZE), desc="Vectorizando"):
        batch = all_docs[i : i + BATCH_SIZE]
        
        try:
            # Añadimos el lote actual
            vectorstore.add_documents(batch)
            
            # Opcional: Pequeña pausa para ser amable con la API si usás la capa gratuita
            # time.sleep(0.5) 
            
        except Exception as e:
            print(f"\n⚠️ Error en el lote {i}: {e}")
            # Aquí podrías implementar lógica para guardar qué lote falló
            continue

    print(f"\n🎉 ¡Éxito! Base de datos guardada en: {PERSIST_DIRECTORY}")

if __name__ == "__main__":
    main()