import hashlib
import re
from dataclasses import dataclass
from typing import List


SECTION_HEADER_RE = re.compile(
    r"^(?:\d+(?:\.\d+)?)\s{1,4}[A-Z][^\n]{2,90}$"
)


@dataclass
class KBChunk:
    chunk_id: str
    section: str
    text: str
    source_url: str
    start_char: int
    end_char: int

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "section": self.section,
            "text": self.text,
            "source_url": self.source_url,
            "start_char": self.start_char,
            "end_char": self.end_char,
        }


def clean_kb_text(raw: str) -> str:
    """Normalize Google Docs export formatting into clean readable text."""
    text = raw.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            lines.append("")
            continue
        # Collapse runs of tabs/multiple spaces while preserving content
        normalized = re.sub(r"[ \t]+", " ", stripped)
        lines.append(normalized)
    cleaned = "\n".join(lines)
    # Collapse 3+ consecutive newlines into 2
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_knowledge_base(
    raw_text: str,
    *,
    source_url: str,
    chunk_size: int = 750,
    chunk_overlap: int = 120,
) -> List[KBChunk]:
    """
    Split the Alumnx Knowledge Base into meaningful section-aware chunks
    with overlap so retrieval preserves complete context (tables, FAQs, schedules).
    """
    cleaned = clean_kb_text(raw_text)
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    sections: List[tuple[str, List[str]]] = []
    current_section = "Overview"
    current_paras: List[str] = []

    for para in paragraphs:
        first_line = para.split("\n", 1)[0].strip()
        if SECTION_HEADER_RE.match(first_line) and len(first_line) <= 95:
            if current_paras:
                sections.append((current_section, current_paras))
                current_paras = []
            current_section = first_line
            current_paras.append(para)
        else:
            current_paras.append(para)
    if current_paras:
        sections.append((current_section, current_paras))

    chunks: List[KBChunk] = []
    chunk_idx = 0
    cursor = 0

    for section_title, paras in sections:
        section_text = "\n\n".join(paras)
        # Keep section title prefix inside chunk for stronger semantic & BM25 recall
        if len(section_text) <= chunk_size:
            chunk_idx += 1
            chunks.append(
                KBChunk(
                    chunk_id=f"kb-{chunk_idx:03d}",
                    section=section_title,
                    text=section_text,
                    source_url=source_url,
                    start_char=cursor,
                    end_char=cursor + len(section_text),
                )
            )
            cursor += len(section_text) + 2
            continue

        # Sliding window respecting paragraph boundaries
        buf = ""
        buf_start = cursor
        for para in paras:
            candidate = f"{buf}\n\n{para}".strip() if buf else para
            if len(candidate) <= chunk_size:
                buf = candidate
                continue

            if buf:
                chunk_idx += 1
                chunk_body = buf if buf.startswith(section_title) else f"[{section_title}]\n{buf}"
                chunks.append(
                    KBChunk(
                        chunk_id=f"kb-{chunk_idx:03d}",
                        section=section_title,
                        text=chunk_body,
                        source_url=source_url,
                        start_char=buf_start,
                        end_char=buf_start + len(buf),
                    )
                )
                overlap_text = buf[-chunk_overlap:] if chunk_overlap > 0 else ""
                buf = f"{overlap_text}\n\n{para}".strip() if overlap_text else para
                buf_start = max(0, buf_start + len(chunk_body) - len(overlap_text))
            else:
                # Single very large paragraph: hard split with overlap
                step = max(100, chunk_size - chunk_overlap)
                for offset in range(0, len(para), step):
                    part = para[offset : offset + chunk_size].strip()
                    if not part:
                        continue
                    chunk_idx += 1
                    chunk_body = f"[{section_title}]\n{part}"
                    chunks.append(
                        KBChunk(
                            chunk_id=f"kb-{chunk_idx:03d}",
                            section=section_title,
                            text=chunk_body,
                            source_url=source_url,
                            start_char=cursor + offset,
                            end_char=cursor + offset + len(part),
                        )
                    )
                buf = ""
        if buf:
            chunk_idx += 1
            chunk_body = buf if buf.startswith(section_title) else f"[{section_title}]\n{buf}"
            chunks.append(
                KBChunk(
                    chunk_id=f"kb-{chunk_idx:03d}",
                    section=section_title,
                    text=chunk_body,
                    source_url=source_url,
                    start_char=buf_start,
                    end_char=buf_start + len(buf),
                )
            )
        cursor += len(section_text) + 2

    return chunks
