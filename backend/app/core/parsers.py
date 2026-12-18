"""Turn uploaded resumes into plain text and split them into sections."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pdfplumber
from docx import Document

SECTION_HEADINGS = {
    "summary": ["summary", "professional summary", "profile", "objective", "about me"],
    "education": ["education", "academic background", "academics"],
    "experience": [
        "experience", "work experience", "professional experience", "employment",
        "work history", "internships", "internship experience",
    ],
    "projects": ["projects", "academic projects", "personal projects", "selected projects"],
    "skills": ["skills", "technical skills", "core skills", "skills & tools", "technologies", "tech stack"],
    "certifications": ["certifications", "certificates", "licenses & certifications"],
    "awards": ["awards", "honors", "achievements"],
    "leadership": ["leadership", "activities", "volunteering", "volunteer experience", "extracurricular"],
    "publications": ["publications", "research"],
}

_HEADING_LOOKUP = {h: key for key, hs in SECTION_HEADINGS.items() for h in hs}


@dataclass
class ParsedResume:
    text: str
    sections: dict[str, str] = field(default_factory=dict)
    file_type: str = "text"
    pages: int = 1
    has_images: bool = False
    has_tables: bool = False
    multi_column_suspected: bool = False

    @property
    def section_names(self) -> list[str]:
        return list(self.sections.keys())


class UnsupportedFile(ValueError):
    pass


def parse_resume(filename: str, data: bytes) -> ParsedResume:
    name = filename.lower()
    if name.endswith(".pdf"):
        return _parse_pdf(data)
    if name.endswith(".docx"):
        return _parse_docx(data)
    if name.endswith(".txt") or name.endswith(".md"):
        text = data.decode("utf-8", errors="ignore")
        return ParsedResume(text=text, sections=split_sections(text), file_type="text")
    raise UnsupportedFile("Please upload a PDF, DOCX or TXT file.")


def _parse_pdf(data: bytes) -> ParsedResume:
    texts: list[str] = []
    has_images = has_tables = multi_col = False
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        pages = len(pdf.pages)
        for page in pdf.pages:
            texts.append(page.extract_text() or "")
            if page.images:
                has_images = True
            try:
                if page.find_tables():
                    has_tables = True
            except Exception:  # pdfplumber can fail on odd layouts; not fatal
                pass
            multi_col = multi_col or _looks_multi_column(page)
    text = "\n".join(texts)
    return ParsedResume(
        text=text,
        sections=split_sections(text),
        file_type="pdf",
        pages=pages,
        has_images=has_images,
        has_tables=has_tables,
        multi_column_suspected=multi_col,
    )


def _looks_multi_column(page) -> bool:
    """Heuristic: many words start near the middle of the page -> two columns."""
    words = page.extract_words() or []
    if len(words) < 40:
        return False
    mid = page.width / 2
    line_starts: dict[int, float] = {}
    for w in words:
        key = round(w["top"])
        line_starts[key] = min(line_starts.get(key, w["x0"]), w["x0"])
    # Words that begin a visual block in the right half while the same line
    # also has text on the left half.
    right_starts = sum(
        1 for w in words
        if abs(w["x0"] - mid) < page.width * 0.08 and line_starts.get(round(w["top"]), mid) < mid * 0.5
    )
    return right_starts > len(line_starts) * 0.3


def _parse_docx(data: bytes) -> ParsedResume:
    doc = Document(io.BytesIO(data))
    lines = [p.text for p in doc.paragraphs]
    has_tables = bool(doc.tables)
    for table in doc.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text for cell in row.cells))
    has_images = bool(doc.inline_shapes)
    text = "\n".join(lines)
    return ParsedResume(
        text=text, sections=split_sections(text), file_type="docx",
        has_images=has_images, has_tables=has_tables,
    )


def _heading_key(line: str) -> str | None:
    clean = re.sub(r"[^a-z& ]", "", line.strip().lower()).strip()
    if not clean or len(clean) > 40:
        return None
    return _HEADING_LOOKUP.get(clean)


def split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current = "header"
    for line in text.splitlines():
        key = _heading_key(line)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip() or k != "header"}
