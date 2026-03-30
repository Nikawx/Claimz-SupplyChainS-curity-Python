import pathlib
import subprocess

DEVPI_URL = "http://devpi:3141/root/secure"
DEVPI_USER = "root"
DEVPI_PASS = "acoolpasswordtochange"


def devpi_upload(package_dir: pathlib.Path):
    subprocess.run(
        ["devpi", "use", DEVPI_URL],
        check=True
    )

    subprocess.run(
        ["devpi", "login", DEVPI_USER, "--password", DEVPI_PASS],
        check=True
    )

    dist_dir = package_dir / "dist"
    if not dist_dir.exists() or not any(dist_dir.iterdir()):
        subprocess.run(
            ["python3", "-m", "build"],
            cwd=str(package_dir),
            check=True
        )

    subprocess.run(
        ["devpi", "upload", "--from-dir", "dist", "--debug"],
        cwd=str(package_dir),
        check=True
    )
