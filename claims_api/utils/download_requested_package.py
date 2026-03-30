import os
import subprocess
import requests
import tarfile


PYPI_URL = "https://pypi.org/pypi/package_name/json"

def download_file(url, dest_path):
    with requests.get(url, stream=True, timeout=10) as r:
        r.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)


def extract_tar_gz(path, extract_to):
    with tarfile.open(path, "r:gz") as tar:
        tar.extractall(path=extract_to)


def download_requested_package(requested_package: str):
    try:
        package_name, package_version = (requested_package.split("==") + ["latest"])[:2]
        package_data_url = PYPI_URL.replace("package_name", package_name)

        package_data = requests.get(package_data_url).json()

        if package_version == "latest":
            package_version = package_data["info"]["version"]

        releases = package_data.get("releases", {})
        if package_version not in releases or not releases[package_version]:
            return "Version not found", None

        for file_info in releases[package_version]:
            if file_info["packagetype"] == "sdist":
                url_of_targz = file_info["url"]

                download_dir = f"sandbox/{package_name}_{package_version}"
                os.makedirs(download_dir, exist_ok=True)

                tar_path = os.path.join(download_dir, url_of_targz.split("/")[-1])
                download_file(url_of_targz, tar_path)

                extract_tar_gz(tar_path, download_dir)

                return (package_name, package_version), download_dir

        return "No sdist file found", None

    except Exception as e:
        return f"Error: {str(e)}", None
