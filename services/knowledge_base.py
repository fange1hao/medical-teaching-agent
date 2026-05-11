from __future__ import annotations

import re
import zipfile
from functools import lru_cache
from html import unescape
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from docx import Document
from pypdf import PdfReader


SUPPORTED_SUFFIXES = {".docx", ".pdf", ".txt", ".md", ".pptx"}

CASE_KEYWORDS: dict[str, list[str]] = {
    "hypertension": [
        "高血压",
        "卡托普利",
        "降压",
        "咳嗽",
        "漏服",
        "头晕",
        "血压监测",
        "依从性",
        "限盐",
    ],
    "coronary": [
        "冠心病",
        "心绞痛",
        "硝酸甘油",
        "舌下含服",
        "胸痛",
        "头痛",
        "避光",
        "低血压",
        "随身携带",
    ],
}

COMMON_KEYWORDS = ["药学", "用药", "不良反应", "禁忌", "注意事项", "安全", "监测", "患者", "药师"]


def _normalize_text(text: str) -> str:
    cleaned = text.replace("\u3000", " ")
    cleaned = re.sub(r"\r\n?", "\n", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _collect_files(sources: list[str]) -> list[Path]:
    files: list[Path] = []
    for source in sources:
        if not source:
            continue
        path = Path(source)
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
            files.append(path)
            continue
        if path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and child.suffix.lower() in SUPPORTED_SUFFIXES:
                    files.append(child)
    unique: list[Path] = []
    seen: set[str] = set()
    for path in files:
        key = str(path.resolve()).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _extract_docx_text(path: Path) -> str:
    doc = Document(str(path))
    chunks: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            chunks.append(text)
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                chunks.append(row_text)
    return _normalize_text("\n".join(chunks))


def _extract_pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    chunks: list[str] = []
    for page in reader.pages[:80]:
        text = (page.extract_text() or "").strip()
        if text:
            chunks.append(text)
    return _normalize_text("\n".join(chunks))


def _extract_text_file(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gbk", "gb18030"):
        try:
            return _normalize_text(path.read_text(encoding=encoding))
        except UnicodeDecodeError:
            continue
    return ""


def _extract_pptx_text(path: Path) -> str:
    chunks: list[str] = []
    with zipfile.ZipFile(path) as zf:
        slide_names = sorted(name for name in zf.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        for slide_name in slide_names[:60]:
            xml_text = zf.read(slide_name)
            root = ElementTree.fromstring(xml_text)
            texts = [node.text.strip() for node in root.iter() if node.tag.endswith("}t") and node.text and node.text.strip()]
            if texts:
                chunks.append(" ".join(texts))
    return _normalize_text("\n".join(chunks))


def _extract_text_by_suffix(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _extract_docx_text(path)
    if suffix == ".pdf":
        return _extract_pdf_text(path)
    if suffix == ".pptx":
        return _extract_pptx_text(path)
    if suffix in {".txt", ".md"}:
        return _extract_text_file(path)
    return ""


@lru_cache(maxsize=32)
def _cached_extract(path_text: str) -> str:
    path = Path(path_text)
    try:
        return _extract_text_by_suffix(path)
    except Exception:
        return ""


def _split_segments(text: str) -> list[str]:
    rough_parts = re.split(r"\n{2,}", text)
    segments: list[str] = []
    for part in rough_parts:
        normalized = _normalize_text(part)
        if not normalized:
            continue
        if len(normalized) > 340:
            sentence_parts = re.split(r"(?<=[。！？；;.!?])", normalized)
            merged = ""
            for sentence in sentence_parts:
                sentence = sentence.strip()
                if not sentence:
                    continue
                if len(merged) + len(sentence) <= 280:
                    merged += sentence
                else:
                    if merged:
                        segments.append(merged)
                    merged = sentence
            if merged:
                segments.append(merged)
        else:
            segments.append(normalized)
    return [segment for segment in segments if len(segment) >= 18]


def _score_segment(segment: str, keywords: list[str]) -> int:
    score = 0
    lowered = segment.lower()
    for keyword in keywords:
        score += lowered.count(keyword.lower()) * 3
    score += min(3, len(segment) // 80)
    return score


def _build_reference_text(case_id: str, extracted_items: list[tuple[Path, str]], max_chars: int) -> tuple[str, list[str]]:
    keywords = CASE_KEYWORDS.get(case_id, []) + COMMON_KEYWORDS
    scored_segments: list[tuple[int, str, str]] = []

    for path, text in extracted_items:
        for segment in _split_segments(text):
            score = _score_segment(segment, keywords)
            if score > 0:
                scored_segments.append((score, path.name, segment))

    scored_segments.sort(key=lambda item: (-item[0], len(item[2])))

    selected_segments: list[str] = []
    used_sources: list[str] = []
    used_source_set: set[str] = set()
    current_length = 0

    for _, source_name, segment in scored_segments:
        line = f"[来源：{source_name}] {segment}"
        if line in selected_segments:
            continue
        if current_length + len(line) > max_chars and selected_segments:
            break
        selected_segments.append(line)
        current_length += len(line) + 2
        if source_name not in used_source_set:
            used_source_set.add(source_name)
            used_sources.append(source_name)
        if len(selected_segments) >= 12:
            break

    if not selected_segments:
        for path, text in extracted_items:
            fallback = _normalize_text(text[: min(len(text), max_chars // max(1, len(extracted_items)))])
            if not fallback:
                continue
            line = f"[来源：{path.name}] {fallback}"
            if current_length + len(line) > max_chars and selected_segments:
                break
            selected_segments.append(line)
            current_length += len(line) + 2
            used_sources.append(path.name)
            if len(selected_segments) >= 4:
                break

    return "\n\n".join(selected_segments), used_sources


def load_knowledge_reference(case_id: str, knowledge_settings: dict[str, Any] | None) -> dict[str, Any]:
    settings = knowledge_settings or {}
    if not settings.get("enabled", True):
        return {
            "enabled": False,
            "reference_text": "",
            "used_sources": [],
            "available_sources": [],
        }

    sources = [str(item) for item in settings.get("sources", []) if str(item).strip()]
    files = _collect_files(sources)
    extracted_items: list[tuple[Path, str]] = []
    for path in files[:24]:
        text = _cached_extract(str(path.resolve()))
        if text:
            extracted_items.append((path, text[:40000]))

    max_chars = int(settings.get("max_reference_chars", 4200) or 4200)
    reference_text, used_sources = _build_reference_text(case_id, extracted_items, max_chars=max_chars)
    return {
        "enabled": True,
        "reference_text": reference_text,
        "used_sources": used_sources,
        "available_sources": [str(path) for path, _ in extracted_items],
    }
