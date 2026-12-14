"""On-demand installation of the local models shipped separately from AIRA."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DEFAULT_MODELS = (Path(os.environ["LOCALAPPDATA"]) / "AIRA" / "models"
                  if getattr(sys, "frozen", False) and "LOCALAPPDATA" in os.environ
                  else ROOT / "models")
MODELS = Path(os.environ.get("AIRA_MODELS", str(DEFAULT_MODELS))).resolve()
WHISPER_DIR = Path(os.environ.get("AIRA_WHISPER_MODEL", str(MODELS / "whisper-base")))
SKETCH_MODEL = Path(os.environ.get("PORTRAIT_SKETCH_MODEL", str(MODELS / "U2Net_Portrait_Sketch.tflite")))
ARTLINE_MODEL = Path(os.environ.get("ARTLINE_CHECKPOINT", str(MODELS / "ArtLine_650.pkl")))
ARTLINE_RUNTIME = MODELS.parent / ".artline-venv"
ARTLINE_PYTHON = Path(os.environ.get("ARTLINE_PYTHON", str(ARTLINE_RUNTIME / "Scripts" / "python.exe")))
WHISPER_URL = "https://huggingface.co/Systran/faster-whisper-base/resolve/ebe41f7/"


@dataclass(frozen=True)
class Download:
    path: Path
    url: str
    size: int
    sha256: str

    def present(self) -> bool:
        try:
            return self.path.is_file() and self.path.stat().st_size == self.size
        except OSError:
            return False


@dataclass(frozen=True)
class Model:
    label: str
    purpose: str
    files: tuple[Download, ...]


CATALOG = {
    "clean": Model("Clean Line", "Face details and background removal", (
        Download(MODELS / "face_detection_yunet_2023mar.onnx",
                 "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
                 232589, "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
        Download(MODELS / "face_parsing_resnet18.onnx",
                 "https://github.com/yakhyo/face-parsing/releases/download/weights/resnet18.onnx",
                 53205364, "0d9bd318e46987c3bdbfacae9e2c0f461cae1c6ac6ea6d43bbe541a91727e33f"),
        Download(MODELS / "informative-drawings.onnx",
                 "https://huggingface.co/rocca/informative-drawings-line-art-onnx/resolve/main/model.onnx",
                 17193338, "1fef40b8f7126d827e30fbebccf95ae9b0b391795df926bf9366a821bad4f498"),
        Download(MODELS / "u2net_human_seg.onnx",
                 "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx",
                 175997641, "01eb6a29a5c4d8edb30b56adad9bb3a2a0535338e480724a213e0acfd2d1c73c"),
    )),
    "u2net": Model("U²-Net Portrait Sketch", "Pencil-style portrait sketches", (
        Download(SKETCH_MODEL,
                 "https://huggingface.co/litert-community/U2Net-Portrait-Sketch-LiteRT/resolve/main/portrait.tflite",
                 176124376, "83d7f0d698682eee2380cf09643560aabeacf30c0bd8083dc07ce47071afdc7d"),
    )),
    "artline": Model("ArtLine", "Portrait line art · includes a separate Python runtime", (
        Download(ARTLINE_MODEL, "https://www.dropbox.com/s/starqc9qd2e1lg1/ArtLine_650.pkl?dl=1",
                 355962147, "f4a323992ee59c8fed4af0b5ec23b0a008b45d57b0d4420b2e1ca2f76f351f9e"),
    )),
    "whisper": Model("Whisper base", "Offline voice input", (
        Download(WHISPER_DIR / "config.json", WHISPER_URL + "config.json",
                 2309, "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a"),
        Download(WHISPER_DIR / "tokenizer.json", WHISPER_URL + "tokenizer.json",
                 2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
        Download(WHISPER_DIR / "vocabulary.txt", WHISPER_URL + "vocabulary.txt",
                 459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
        Download(WHISPER_DIR / "model.bin", WHISPER_URL + "model.bin",
                 145217532, "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"),
    )),
}

_lock = threading.Lock()
_active: str | None = None
_progress: dict = {}
_errors: dict[str, str] = {}


def _artline_runtime_ready() -> bool:
    if not ARTLINE_PYTHON.is_file():
        return False
    if "ARTLINE_PYTHON" in os.environ:
        return True
    if (ARTLINE_RUNTIME / ".aira-installing").is_file():
        return False
    packages = ARTLINE_RUNTIME / "Lib" / "site-packages"
    return all((packages / name / "__init__.py").is_file() for name in ("fastai", "torch"))


def installed(key: str) -> bool:
    return all(file.present() for file in CATALOG[key].files) and (
        key != "artline" or _artline_runtime_ready()
    )


def status() -> dict:
    with _lock:
        models = []
        for key, model in CATALOG.items():
            ready = installed(key)
            state = "installing" if _active == key else "installed" if ready else "missing"
            item = {"id": key, "label": model.label, "purpose": model.purpose,
                    "bytes": sum(file.size for file in model.files), "state": state,
                    "error": _errors.get(key)}
            if _active == key:
                item.update(_progress)
            models.append(item)
        return {"directory": str(MODELS), "active": _active, "models": models}


def start(key: str) -> None:
    global _active
    if key not in CATALOG:
        raise ValueError("Unknown local model.")
    with _lock:
        if installed(key):
            return
        if _active == key:
            return
        if _active is not None:
            raise ValueError("Wait for the current model installation to finish.")
        _errors.pop(key, None)
        _progress.clear()
        _progress.update(phase="Preparing…", downloaded=0)
        _active = key
        threading.Thread(target=_install, args=(key,), name=f"model-install-{key}", daemon=True).start()


def _set_progress(**values) -> None:
    with _lock:
        _progress.update(values)


def _download(file: Download, already_done: int) -> None:
    file.path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    count = 0
    part = None
    try:
        with tempfile.NamedTemporaryFile(dir=file.path.parent, suffix=".part", delete=False) as target:
            part = Path(target.name)
            with urlopen(file.url, timeout=30) as response:
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    count += len(chunk)
                    if count > file.size:
                        raise ValueError("The download is larger than expected.")
                    target.write(chunk)
                    digest.update(chunk)
                    _set_progress(downloaded=already_done + count)
        if count != file.size or digest.hexdigest() != file.sha256:
            raise ValueError("The downloaded file failed verification. Try again.")
        part.replace(file.path)
    finally:
        if part is not None:
            part.unlink(missing_ok=True)


def _install_artline_runtime() -> None:
    script = ROOT / "Setup-ArtLine.ps1"
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if not script.is_file() or not powershell.is_file():
        raise ValueError("The ArtLine runtime installer requires the Windows version of AIRA.")
    if "ARTLINE_PYTHON" in os.environ:
        raise ValueError("The configured ArtLine Python path is missing. Check ARTLINE_PYTHON and restart AIRA.")
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(script), "-DataRoot", str(MODELS.parent), "-RuntimeOnly"],
        capture_output=True, text=True, errors="replace", timeout=1200,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode or not _artline_runtime_ready():
        print("ArtLine runtime setup failed:", result.stderr or result.stdout)
        raise ValueError("ArtLine runtime setup failed. Check your internet connection and disk space, then retry.")


def _install(key: str) -> None:
    global _active
    files = CATALOG[key].files
    error = None
    try:
        missing = [file for file in files if not file.present()]
        runtime = key == "artline" and not _artline_runtime_ready()
        parents = {file.path.parent for file in missing}
        if runtime:
            parents.add(ARTLINE_RUNTIME.parent)
        for parent in parents:
            parent.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(parent).free < sum(file.size for file in missing) + (2_000_000_000 if runtime else 0):
                raise ValueError("There is not enough free disk space for this model." +
                                 (" Allow about 2 GB extra for the ArtLine runtime." if runtime else ""))
        downloaded = sum(file.size for file in files if file not in missing)
        for file in missing:
            _set_progress(phase=f"Downloading {file.path.name}", downloaded=downloaded)
            _download(file, downloaded)
            downloaded += file.size
        if runtime:
            _set_progress(phase="Installing ArtLine’s Python runtime…", downloaded=downloaded)
            _install_artline_runtime()
    except HTTPError as exc:
        error = f"The model server returned HTTP {exc.code}. Try again later."
    except (URLError, TimeoutError):
        error = "The download connection failed. Check your internet connection and retry."
    except subprocess.TimeoutExpired:
        error = "The ArtLine runtime setup timed out. Try again."
    except (OSError, ValueError) as exc:
        error = str(exc)
    finally:
        with _lock:
            if error:
                _errors[key] = error
            _active = None
