# source du code : https://huggingface.co/blog/ngxson/make-your-own-rag
import ollama
import os
import pickle

EMBEDDING_MODEL = "llama3.1"
VECTOR = []
CACHE_FILE = "rag-cache.pkl"

def _ollama_client():
    # Use OLLAMA_HOST when running in Docker / remote environments.
    host = os.getenv("OLLAMA_HOST")
    return ollama.Client(host=host) if host else ollama.Client()

def _embed(client, text, model=EMBEDDING_MODEL):
    try:
        return client.embed(model=model, input=text)['embeddings'][0]
    except Exception as e:
        low = str(e).lower()
        if "model" in low and "not found" in low and hasattr(client, "pull"):
            client.pull(model)
            return client.embed(model=model, input=text)['embeddings'][0]
        raise


def init_rag(dataset_path="rag-facts.txt", use_cache=True):
    global VECTOR

    if use_cache and os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "rb") as f:
            VECTOR = pickle.load(f)
        print(f"[RAG] {len(VECTOR)} chunks chargés depuis {CACHE_FILE}")
        return

    VECTOR = []
    client = _ollama_client()
    with open(dataset_path, "r", encoding="utf-8") as f:
        for chunk in f:
            chunk = chunk.strip()
            if chunk:
                embedding = _embed(client, chunk, model=EMBEDDING_MODEL)
                VECTOR.append((chunk, embedding))

    if use_cache:
        with open(CACHE_FILE, "wb") as f:
            pickle.dump(VECTOR, f)

    print(f"[RAG] {len(VECTOR)} chunks créés et sauvegardés dans {CACHE_FILE}")


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x ** 2 for x in a) ** 0.5
    norm_b = sum(x ** 2 for x in b) ** 0.5
    return dot / (norm_a * norm_b)


def retrieve(query, top_n=50):
    if not VECTOR:
        init_rag()

    client = _ollama_client()
    query_emb = _embed(client, query, model=EMBEDDING_MODEL)
    sims = [(chunk, cosine_similarity(query_emb, emb)) for chunk, emb in VECTOR]
    sims.sort(key=lambda x: x[1], reverse=True)
    return sims[:top_n]
