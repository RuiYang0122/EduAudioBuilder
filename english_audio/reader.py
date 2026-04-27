import re
from pathlib import Path
from typing import List


SUPPORTED_EXTENSIONS = {".txt", ".md", ".docx"}


def read_file_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    if ext == ".docx":
        try:
            from docx import Document
        except Exception as exc:
            raise RuntimeError(f"读取 docx 需要安装 python-docx：{type(exc).__name__}: {exc}") from exc
        doc = Document(str(path))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    raise ValueError(f"Unsupported file extension: {path.suffix}")


def list_input_files(input_dir: Path) -> List[Path]:
    files: List[Path] = []
    for p in input_dir.rglob("*"):
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(p)
    return sorted(files)


def safe_stem(path: Path) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", path.stem).strip("_")
