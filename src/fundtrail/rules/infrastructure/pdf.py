from pathlib import Path

from pypdf import PdfReader


class NoTextError(Exception):
    pass


def extract_text(path: Path) -> str:
    text = "\n".join(page.extract_text() for page in PdfReader(path).pages)
    if not text.strip():
        raise NoTextError(f"{path.name} has no text (scanned PDF?)")
    return text
