import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), "../utils"))

import llm_rag

current_dir = os.path.dirname(__file__)
dataset_path = os.path.join(current_dir, "../utils/rag-facts.txt")
dataset_path = os.path.abspath(dataset_path)

llm_rag.init_rag(dataset_path)
print(f"RAG initialized with the dataset : {dataset_path}")