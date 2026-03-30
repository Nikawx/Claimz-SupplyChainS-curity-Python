import os
import subprocess
from multiprocessing import Process
import requests

from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI

from metrics.logger import log

from utils import llm
from utils import generate_html
from utils.download_requested_package import download_requested_package
from utils.launch_llm_analysis import launch_llm_analysis


PYPI_URL = "https://pypi.org/pypi/package_name/json"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAPPORTS_DIR = os.path.join(BASE_DIR, "rapports")


app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=FileResponse)
def get_index():
    index_path = os.path.join("static", "index.html")
    return FileResponse(index_path)


@app.get("/rapports", response_class=HTMLResponse)
def get_rapports():
    try:
        return generate_html.rapports()
    except:
        return f"No reports yet."


@app.get("/rapports/{filename}")
def get_rapport(filename: str):
    if not os.path.isdir("rapports/"):
        log("INFO : /rapports requested but rapports/ directory does not exist yet.")
        return PlainTextResponse("No reports yet.", status_code=404)

    white_list = os.listdir("rapports/")
    if filename in white_list:
        safe_filename = os.path.basename(filename)
        content = generate_html.rapport_file(safe_filename)
        if content:
            return PlainTextResponse(content)
        returned_msg = f"Error: {filename} not found :-("
        log("ERROR : "+returned_msg)
        return PlainTextResponse(returned_msg, status_code=404)
    log(f"STRANGE : {filename} not in white list for /rapports/filename route")
    return PlainTextResponse("Are you sure about that ?", status_code=404)


@app.get("/claim")
def claim(requested_package: str):
    try:
        result, download_dir = download_requested_package(requested_package)
        package_name, package_version = result

        launch_llm_analysis(llm, download_dir)

        returned_msg = f"Your package: {package_name, package_version} is being analyzed; it will soon be available on the private repository !"
        log("INFO : "+returned_msg)
        return returned_msg
    except:
        log("ERROR : "+result)
        return result
