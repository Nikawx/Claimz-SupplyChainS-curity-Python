import os
import pathlib
import shutil

import ollama

from .llm_rag import retrieve
from .devpi_upload import devpi_upload
from metrics.logger import log


def _ollama_client():
    # By default, the python client talks to http://localhost:11434.
    # In Docker, point it to the host or to a dedicated `ollama` service via OLLAMA_HOST.
    host = os.getenv("OLLAMA_HOST")
    return ollama.Client(host=host) if host else ollama.Client()


def ask_ollama(code, model="llama3.1"):
    query = f"Analyse this code for security vulnerabilities:\n{code}"
    try:
        top_chunks = retrieve(query)
        context = "\n".join(f" - {chunk}" for chunk, _ in top_chunks)
    except Exception as e:
        # Don't crash the full analysis if RAG/embeddings are unavailable.
        log(f"ERROR : RAG/Ollama unavailable for embeddings: {e}")
        context = ""

    prompt_path = os.path.join(os.path.dirname(__file__), "prompt.txt")
    with open(prompt_path, "r", encoding="utf-8") as f:
        prompt_sample = f.read()

    prompt = (
        prompt_sample
        .replace("{{context}}", context)
        .replace("{{code}}", code)
    )

    client = _ollama_client()
    try:
        result = client.generate(model=model, prompt=prompt)
        return (result.get("response") or "").strip()
    except Exception as e:
        # If the model is missing, try to pull it once, then retry.
        low = str(e).lower()
        if "model" in low and "not found" in low and hasattr(client, "pull"):
            try:
                log(f"INFO : Pulling Ollama model {model} (missing locally).")
                client.pull(model)
                result = client.generate(model=model, prompt=prompt)
                return (result.get("response") or "").strip()
            except Exception as e2:
                msg = f"[ERROR] Ollama generation failed after pull attempt: {e2}"
                log(f"ERROR : {msg}")
                return msg

        # Make the failure explicit in the report, but keep the pipeline running.
        msg = f"[ERROR] Failed to connect to Ollama for generation: {e}"
        log(f"ERROR : {msg}")
        return msg

def analyse(download_dir, model="llama3.1"):
    project_name = pathlib.Path(download_dir).name
    rapport_path = pathlib.Path("rapports") / f"{project_name}.txt"
    project_dir = pathlib.Path(download_dir)

    os.makedirs("rapports", exist_ok=True)
    os.makedirs("safe_depot", exist_ok=True)

    with open(rapport_path, "w", encoding="utf-8") as fichier:
        for py_file in project_dir.rglob("*.py"):
            code = py_file.read_text(encoding="utf-8", errors="ignore")
            print(f"\nAnalyse de {py_file}")
            header = f"\nAnalyse de {py_file}\n"
            rapport = ask_ollama(code, model=model)
            # rapport = "" # for testing
            fichier.write(header)
            fichier.write(rapport + "\n")

    safe_path = pathlib.Path("safe_depot") / project_name

    if safe_path.exists():
        shutil.rmtree(safe_path)

    shutil.move(download_dir, safe_path)

    for sub in safe_path.iterdir():
        if sub.is_dir() and (sub / "pyproject.toml").exists():
            devpi_upload(sub)
            break
    else:
        log("ERROR : No package containing pyproject.toml was found; the library is probably too old.")
        return
