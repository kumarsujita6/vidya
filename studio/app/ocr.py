"""Optional local Tesseract OCR detection and execution (strictly offline)."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .database import require

COMMON_WINDOWS_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)
RECOMMENDED_LANGS = ("eng", "ori")


@dataclass
class OcrStatus:
    installed: bool
    executable: str
    version: str
    languages: list[str]
    missing_languages: list[str]
    instructions: str

    def to_dict(self) -> dict:
        return {
            "installed": self.installed,
            "executable": self.executable,
            "version": self.version,
            "languages": self.languages,
            "missing_languages": self.missing_languages,
            "instructions": self.instructions,
        }


def find_tesseract_executable() -> str:
    env_override = os.environ.get("TESSERACT_CMD", "").strip()
    if env_override and Path(env_override).is_file():
        return env_override
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in COMMON_WINDOWS_PATHS:
        if Path(candidate).is_file():
            return candidate
    return ""


def detect_ocr() -> OcrStatus:
    exe = find_tesseract_executable()
    if not exe:
        return OcrStatus(
            installed=False,
            executable="",
            version="",
            languages=[],
            missing_languages=list(RECOMMENDED_LANGS),
            instructions=(
                "Tesseract OCR is optional and not detected. Manual transcription remains fully "
                "available. To enable local OCR on Windows, install Tesseract OCR (with English "
                "'eng' and Odia 'ori' tessdata packs) and ensure tesseract.exe is on PATH or set "
                "TESSERACT_CMD. Studio never installs system software automatically."
            ),
        )
    version = ""
    langs: list[str] = []
    try:
        v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=8, check=False)
        if v.stdout:
            version = v.stdout.splitlines()[0].strip()
        ll = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=8, check=False)
        for line in (ll.stdout or "").splitlines():
            clean = line.strip()
            if clean and not clean.lower().startswith("list of available"):
                langs.append(clean)
    except (OSError, subprocess.SubprocessError):
        pass
    missing = [code for code in RECOMMENDED_LANGS if code not in langs]
    note = (
        "All recommended language packs (eng, ori) are available."
        if not missing
        else f"Missing optional language pack(s): {', '.join(missing)}. Add corresponding .traineddata files to Tesseract's tessdata folder."
    )
    return OcrStatus(
        installed=True,
        executable=exe,
        version=version,
        languages=sorted(langs),
        missing_languages=missing,
        instructions=note,
    )


def run_local_ocr(image_path: Path, language: str = "eng") -> tuple[str, str, str]:
    """Run local Tesseract OCR on an image file.

    Returns (text, engine_label, confidence_label).
    Raises ValueError if Tesseract or requested language data is unavailable.
    """
    status = detect_ocr()
    require(
        status.installed,
        "Local OCR (Tesseract) is not installed. Use manual transcription in the Inspector.",
    )
    requested = [part.strip() for part in language.split("+") if part.strip()]
    require(requested, "Specify an OCR language code (e.g., eng, ori, or eng+ori).")
    for code in requested:
        require(
            code in status.languages,
            f"OCR language pack '{code}' is not installed. Available: {', '.join(status.languages) or 'none'}.",
        )
    require(image_path.is_file(), "Page image not found. Extract the page first.")
    proc = subprocess.run(
        [status.executable, str(image_path), "stdout", "-l", "+".join(requested)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    require(proc.returncode == 0, f"Tesseract failed: {proc.stderr.strip()[:240]}")
    text = proc.stdout.strip()
    return text, status.version or "Tesseract OCR", "Estimated (OCR)"
