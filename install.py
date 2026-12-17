"""Prepare the local environment and a verified Stockfish 19 Windows build."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import venv
import zipfile


ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
LOCAL = ROOT / ".local"
ARCHIVE = "stockfish-windows-x86-64-universal.zip"
URL = "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/" + ARCHIVE
SHA256 = "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"


def verified(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == SHA256


def install_stockfish():
    LOCAL.mkdir(exist_ok=True)
    executable = LOCAL / "stockfish.exe"
    if executable.is_file():
        return
    with tempfile.TemporaryDirectory(dir=LOCAL) as folder:
        archive = Path.home() / "Downloads" / ARCHIVE
        if not verified(archive):
            print("Downloading Stockfish 19...", flush=True)
            archive = Path(folder) / ARCHIVE
            with urllib.request.urlopen(URL, timeout=90) as source, archive.open("wb") as target:
                shutil.copyfileobj(source, target)
            if not verified(archive):
                raise ValueError("Stockfish archive checksum mismatch.")
        with zipfile.ZipFile(archive) as release:
            for name, output in (("Copying.txt", "Stockfish-Copying.txt"),
                                 (ARCHIVE[:-4] + ".exe", executable.name)):
                temp = Path(folder) / output
                with release.open("stockfish/" + name) as source, temp.open("wb") as target:
                    shutil.copyfileobj(source, target)
                temp.replace(LOCAL / output)
        print("Stockfish 19 installed (SHA-256 verified).")


def main():
    if not PYTHON.is_file():
        venv.create(ROOT / ".venv", with_pip=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check",
                    "-r", str(ROOT / "requirements.txt")], check=True)
    install_stockfish()
    (LOCAL / "ready").write_text("1", encoding="ascii")


if __name__ == "__main__":
    main()
