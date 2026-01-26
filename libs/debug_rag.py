import os
import argparse

# LangChain Imports
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

# --- CONFIGURATION ---
PERSIST_DIRECTORY = "./chroma_db_aduanera"
# Ensure your API Key is set
os.environ["GOOGLE_API_KEY"] = "AIzaSyBt8z_sEMpbRz49swnjIN15_TV1auZHbNA"
# os.environ["GOOGLE_API_KEY"] = "YOUR_API_KEY"

def inspect_database():
    """
    Diagnostic tool to check what is actually inside the Vector Store.
    """
    print(f"--- DIAGNOSTICS FOR: {PERSIST_DIRECTORY} ---")

    # 1. Initialize Embeddings
    print("Loading Embeddings Model...")
    embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")

    # 2. Load DB
    if not os.path.exists(PERSIST_DIRECTORY):
        print(f"[ERROR] Directory {PERSIST_DIRECTORY} does not exist.")
        print("Please run ingest_rag.py first.")
        return

    vectorstore = Chroma(
        persist_directory=PERSIST_DIRECTORY,
        embedding_function=embeddings
    )
    
    # Chroma doesn't have a direct 'count' method in standard LangChain wrapper easily accessible,
    # but we can try a dummy search or check collection directly if needed.
    # Let's try a semantic search for the item that failed.
    
    test_query = "parlante bluetooth con radio fm"
    print(f"\n--- TESTING RETRIEVAL FOR: '{test_query}' ---")
    
    # We ask for the top 5 results along with their similarity scores
    # Note: In cosine distance, lower is usually better (closer to 0), 
    # but strictly depends on the metric used by Chroma (L2 vs Cosine).
    results = vectorstore.similarity_search_with_score(test_query, k=5)

    if not results:
        print("[WARNING] No results found. The database might be empty.")
    else:
        print(f"Found {len(results)} documents:\n")
        for i, (doc, score) in enumerate(results):
            print(f"RESULT #{i+1} (Score: {score:.4f})")
            print(f"Type: {doc.metadata.get('type', 'N/A')}")
            print(f"Code: {doc.metadata.get('code', 'N/A')}")
            # Show a snippet of the content
            snippet = doc.page_content[:150].replace('\n', ' ')
            print(f"Content: {snippet}...")
            print("-" * 30)

    # 3. Check for Chapter 85 specifically using a filter
    print("\n--- CHECKING FOR CHAPTER 85 EXISTENCE ---")
    try:
        # We try to fetch ANY document that belongs to chapter 85
        # This confirms if the data was ingested correctly.
        # Note: Filtering syntax depends on how metadata was stored.
        # Assuming 'chapter_id' or 'associated_code' (from legal notes) is '85'.
        
        # We try to retrieve using the 'nomenclator' type and filter metadata
        # (This is a retrieval attempt, not a direct SQL query, so we use a relevant query term)
        results_85 = vectorstore.similarity_search(
            "maquinas y aparatos electricos", 
            k=1, 
            filter={"chapter_id": "85"}
        )
        
        if results_85:
            print("[SUCCESS] Chapter 85 data DETECTED in the database.")
            print(f"Sample: {results_85[0].page_content[:100]}...")
        else:
            print("[CRITICAL WARNING] No documents found for Chapter 85 with filter {'chapter_id': '85'}.")
            print("Possible reasons:")
            print("1. The JSON 'nomenclador.json' did not contain Chapter 85.")
            print("2. The metadata field name is different (e.g., 'capitulo_id' vs 'chapter_id').")
            print("3. Ingestion failed silently.")

    except Exception as e:
        print(f"[ERROR] Filter check failed: {e}")

if __name__ == "__main__":
    inspect_database()