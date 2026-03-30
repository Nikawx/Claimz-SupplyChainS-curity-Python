import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAPPORTS_DIR = os.path.join(BASE_DIR, "../rapports")


def rapports():
    html = "<body>"
    for files in os.listdir(RAPPORTS_DIR):
        html += f"<a href='/rapports/{files}'>{files}</a><br>"

    return f"{html}</body>"


def rapport_file(filename):
    file_path = os.path.join(RAPPORTS_DIR, filename)
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return content
    return None
