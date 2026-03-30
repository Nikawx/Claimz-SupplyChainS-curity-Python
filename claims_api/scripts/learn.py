import os
import subprocess


def load_all_reports():
    reports_dir = os.path.join(os.path.dirname(__file__), '..', 'rapports')
    all_reports = ""
    for filename in os.listdir(reports_dir):
        file_path = os.path.join(reports_dir, filename)
        if os.path.isfile(file_path) and filename.endswith('.txt'):
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                all_reports += f"\n--- Report: {filename} ---\n{content}\n"
    return all_reports.strip()


def ask_ollama(all_reports):
    prompt = f"""
You are an AI knowledge extractor. Your task is to carefully read the reports below and summarize what has been learned into clear, **general factual statements**.

Guidelines:
- Output one fact per line.
- Do not number or bullet them.
- Each fact should express a general insight or lesson learned, not a technical detail.
- Avoid referring to specific filenames, versions, probabilities, or code snippets.
- Focus on summarizing general patterns, qualities, or conclusions (e.g. security, structure, purpose, simplicity).
- Write in clear, neutral English.
- Avoid repetition or speculation.

Reports:
{all_reports}
"""
    result = subprocess.run(
        ["ollama", "run", "llama3.1"],
        input=prompt.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    return result.stdout.decode("utf-8").strip()


def save_facts_to_file(facts, filename="learned-facts.txt"):
    output_path = os.path.join(os.path.dirname(__file__), filename)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(facts)


all_reports = load_all_reports()
learned_facts = ask_ollama(all_reports)
save_facts_to_file(learned_facts)
