"""Knowledge-base document loading, extraction, and chunking."""

import hashlib
import logging
import os
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx", ".html", ".htm"}


def build_document_id(file_path: str, chunk_index: int, content_hash: str) -> str:
    raw = f"{Path(file_path).as_posix()}:{chunk_index}:{content_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def extract_text_from_file(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()

    if ext in {".txt", ".md"}:
        return Path(file_path).read_text(encoding="utf-8", errors="replace")

    if ext == ".pdf":
        try:
            import pypdf

            with open(file_path, "rb") as file:
                reader = pypdf.PdfReader(file)
                return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            logger.warning("pypdf 未安装，跳过 PDF 文件: %s", file_path)
            return ""

    if ext == ".docx":
        try:
            from docx import Document

            doc = Document(file_path)
            return "\n".join(paragraph.text for paragraph in doc.paragraphs)
        except ImportError:
            logger.warning("python-docx 未安装，跳过 DOCX 文件: %s", file_path)
            return ""

    if ext in {".html", ".htm"}:
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(
                Path(file_path).read_text(encoding="utf-8", errors="replace"),
                "html.parser",
            )
            return soup.get_text(separator="\n")
        except ImportError:
            logger.warning("beautifulsoup4 未安装，使用原始 HTML 文本: %s", file_path)
            return Path(file_path).read_text(encoding="utf-8", errors="replace")

    return ""


def chunk_text(text: str, chunk_size: int = 512, overlap: int = 50) -> List[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between 0 and chunk_size - 1")
    if not text.strip():
        return []

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for line in lines:
        line_len = len(line)
        if current and current_len + line_len > chunk_size:
            chunks.append("\n".join(current))
            overlap_lines: list[str] = []
            overlap_len = 0
            for previous in reversed(current):
                if overlap_len + len(previous) > overlap:
                    break
                overlap_lines.insert(0, previous)
                overlap_len += len(previous)
            current = overlap_lines
            current_len = overlap_len

        current.append(line)
        current_len += line_len

    if current:
        chunks.append("\n".join(current))
    return chunks


def load_single_document(file_path: str, vendor: Optional[str] = None) -> List[dict]:
    path = Path(file_path)
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        logger.warning("不支持的文件格式: %s", file_path)
        return []

    text = extract_text_from_file(file_path)
    if not text.strip():
        logger.warning("文件内容为空: %s", file_path)
        return []

    chunks = chunk_text(text)
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    vendor_name = vendor or "unknown"
    docs = []

    for index, chunk in enumerate(chunks):
        content_hash = hashlib.sha256(chunk.encode("utf-8")).hexdigest()
        docs.append(
            {
                "content": chunk,
                "metadata": {
                    "filename": path.name,
                    "vendor": vendor_name,
                    "platform": None,
                    "chunk_index": index,
                    "file_path": str(path),
                    "file_hash": file_hash,
                    "content_hash": content_hash,
                    "document_id": build_document_id(str(path), index, content_hash),
                },
            }
        )

    logger.info("从 %s 提取了 %d 个片段", path.name, len(docs))
    return docs


def load_documents_from_directory(directory: str, vendor: Optional[str] = None) -> List[dict]:
    base_path = Path(directory)
    if not base_path.exists():
        logger.warning("目录不存在: %s", directory)
        return []

    all_docs = []
    for file_path in base_path.rglob("*"):
        if file_path.name.lower() == "readme.md":
            continue
        if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        file_vendor = vendor
        if file_vendor is None:
            relative = file_path.relative_to(base_path)
            parts = str(relative).split(os.sep)
            file_vendor = parts[0] if len(parts) > 1 else "unknown"
        all_docs.extend(load_single_document(str(file_path), vendor=file_vendor))

    logger.info("从 %s 共加载 %d 个文档片段", directory, len(all_docs))
    return all_docs
