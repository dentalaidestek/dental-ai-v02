"""Deterministic, structure-aware chunking for Academic AI V2.

The indexer deliberately keeps this module provider and database independent.
That makes a generation reproducible after a crash and lets retrieval evolve
without changing the source-page checkpoints.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


_BULLET_RE = re.compile(r"^\s*(?:[-*•◦▪] |\d+[.)]\s+|[A-ZÇĞİÖŞÜ][.)]\s+)")
_TABLE_GAP_RE = re.compile(r"\S\s{2,}\S")
_MCQ_STEM_RE = re.compile(r"^\s*(?:soru\s*)?\d{1,3}[.)]\s+", re.I)
_MCQ_OPTION_RE = re.compile(r"^\s*[A-E][.)]\s+", re.I)
_MCQ_EXPLANATION_RE = re.compile(
    r"^\s*(?:doğru\s+cevap|cevap|yanıt|açıklama|çözüm)\s*[:.\-–]",
    re.I,
)
_DENTAL_HEADING_RE = re.compile(
    r"\b(?:tanı|tanım|etyoloji|patogenez|sınıflama|klinik|radyografik|"
    r"endikasyon|kontrendikasyon|tedavi|komplikasyon|prognoz|ayırıcı tanı|"
    r"histoloji|bulgu|semptom|teşhis|korunma|materyal|teknik|faz|evre|derece)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DentalChunk:
    text: str
    section_title: str | None
    content_kind: str


def normalize_extracted_text(value: str | None) -> str:
    """Normalize PDF text while preserving lines used for headings and tables."""
    value = (value or "").replace("\r\n", "\n").replace("\r", "\n")
    # Bazı PDF font alt kümeleri eksik glifleri NUL (0x00) gibi kontrol
    # karakterleriyle kodlar. PostgreSQL TEXT sütununa NUL yazılamaz; temizlenmezse
    # sayfa kontrol noktası kaydı kalıcı olarak başarısız olur (INDEX_FAILED).
    # Satır sonu ve sekme korunur, diğer C0 kontrolleri ve DEL ayıklanır.
    value = "".join(ch for ch in value if ch in "\n\t" or (ch >= " " and ch != "\x7f"))
    # Tabs are expanded, but repeated spaces stay intact because they are the
    # only table-column signal many PDF extractors preserve.
    lines = [line.expandtabs(4).strip() for line in value.split("\n")]
    compact: list[str] = []
    blank = False
    for line in lines:
        if line:
            compact.append(line)
            blank = False
        elif compact and not blank:
            compact.append("")
            blank = True
    return "\n".join(compact).strip()


def _is_heading(line: str) -> bool:
    raw = line.strip()
    # Sentence continuations and clinical values are body text, even when a
    # keyword such as 'derece' appears in a short extracted line.
    if re.match(r'^[+−-]?\d', raw) or (raw and raw[0].islower()
            and any(ch.isdigit() for ch in raw) and not raw.endswith(':')):
        return False
    # Slides often use title case and a dash for headings, rather than all
    # capitals. A sentence/definition or an MCQ option is not such a heading.
    slide_title = re.sub(r"^(?:[A-ZÇĞİÖŞÜ]\s*-\s*|[-•]\s*)", "", raw).rstrip(":")
    # PDF text extraction can surround an internal hyphen with spaces. The
    # separator is not a lowercase title word (e.g. 'Deri - Kemik Noktaları').
    title_words = [word for word in slide_title.split() if word not in {'-', '–', '—'}]
    if (2 <= len(title_words) <= 8 and len(slide_title) <= 110
            and not re.search(r"[:.!?;()]", slide_title)
            and not re.match(r"^[A-E][.)]\s", raw)
            and all(word[0].isupper() for word in title_words)):
        return True
    if _TABLE_GAP_RE.search(raw):
        return False  # Column labels belong to their table, not its section path.
    stripped = raw.rstrip(":")
    if not stripped or len(stripped) > 110 or _BULLET_RE.match(line):
        return False
    words = stripped.split()
    if len(words) > 12:
        return False
    letters = [ch for ch in stripped if ch.isalpha()]
    if len(letters) < 2:
        return False  # A single diagram label is not a new document section.
    uppercase_ratio = sum(ch.isupper() for ch in letters) / max(1, len(letters))
    title_shape = raw.endswith(":") or uppercase_ratio >= 0.72
    return title_shape or bool(_DENTAL_HEADING_RE.search(stripped) and len(words) <= 8)


def _next_section_title(previous: str | None, line: str, *, consecutive: bool) -> str:
    """Carry a slide's parent across pages, including sibling subheadings."""
    raw = line.strip().rstrip(":")
    numbered = bool(re.match(r"^[A-ZÇĞİÖŞÜ]\s*-\s*", raw))
    label = re.sub(r"\s+", " ", re.sub(r"^(?:[A-ZÇĞİÖŞÜ]\s*-\s*|[-•]\s*)", "", raw))
    if not previous or numbered:
        return label
    path = previous.split(" > ")
    # Unmarked sibling slide headings (e.g. two kinds of points) share their
    # final noun. Only replace an existing child, never infer a new parent.
    if len(path) > 1 and path[-1].split()[-1].casefold() == label.split()[-1].casefold():
        return " > ".join([*path[:-1], label])
    # Explicit list headings on a slide are children of its current heading.
    if consecutive and not label.isupper():
        return " > ".join([*path, label])
    return label


def _content_kind(lines: list[str]) -> str:
    nonempty = [line for line in lines if line.strip()]
    if not nonempty:
        return "TEXT"
    table_rows = sum(bool(_TABLE_GAP_RE.search(line)) or line.count("|") >= 2 for line in nonempty)
    bullets = sum(bool(_BULLET_RE.match(line)) for line in nonempty)
    figure_terms = sum(bool(re.search(r"\b(?:şekil|resim|grafik|diagram|tablo|radyografi|röntgen|panoramik|opg|cbct|"
            r"periapikal|bitewing|sefalogram|sefalometrik|fotoğraf|görüntü)\s*\d*", line, re.I)) for line in nonempty)
    if table_rows >= 2 or (table_rows and len(nonempty) <= 5):
        return "TABLE"
    if figure_terms and len(nonempty) <= 10:
        return "VISUAL"
    if bullets >= max(2, len(nonempty) // 2):
        return "LIST"
    return "TEXT"


def _split_mcq_blocks(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Keep MCQ stems/options clean; preamble and explanations remain TEXT."""
    blocks: list[tuple[str, list[str]]] = []
    preamble: list[str] = []
    current: list[str] = []
    seen_option = False

    def flush_question() -> None:
        nonlocal current, seen_option
        if current:
            blocks.append(("QUESTION" if seen_option else "TEXT", current))
        current = []
        seen_option = False

    for line in lines:
        if _MCQ_STEM_RE.match(line):
            if current:
                flush_question()
            elif preamble:
                blocks.append(("TEXT", preamble))
                preamble = []
            current = [line]
            continue
        if not current:
            preamble.append(line)
            continue
        if seen_option and _MCQ_EXPLANATION_RE.match(line):
            flush_question()
            preamble = [line]
            continue
        if _MCQ_OPTION_RE.match(line):
            seen_option = True
        current.append(line)
    if current:
        flush_question()
    if preamble:
        blocks.append(("TEXT", preamble))
    return blocks if any(kind == "QUESTION" for kind, _ in blocks) else []


def _split_long_block(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r"(?<=[.!?;:])\s+", text)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            pieces.append(current)
            overlap = current[-overlap_chars:].lstrip() if overlap_chars else ""
            current = (overlap + " " + sentence).strip()
        else:
            current = (current + " " + sentence).strip()
    if current:
        pieces.append(current)
    # A PDF extraction can contain a single punctuation-free run.
    if len(pieces) == 1 and len(pieces[0]) > max_chars:
        raw = pieces[0]
        pieces = []
        start = 0
        while start < len(raw):
            end = min(len(raw), start + max_chars)
            pieces.append(raw[start:end].strip())
            if end == len(raw):
                break
            start = max(start + 1, end - overlap_chars)
    return [piece for piece in pieces if piece]


def chunk_dental_page(
    text: str,
    *,
    inherited_section_title: str | None = None,
    max_chars: int = 1800,
    min_chars: int = 180,
    overlap_chars: int = 180,
) -> list[DentalChunk]:
    """Split one page without separating a heading from its dental content.

    Page-local chunks keep citations exact. Retrieval expands neighboring pages
    when cross-page context is useful.
    """
    normalized = normalize_extracted_text(text)
    if not normalized:
        return []
    lines = normalized.splitlines()
    sections: list[tuple[str | None, list[str]]] = []
    title: str | None = inherited_section_title
    body: list[str] = []
    consecutive_heading = False
    for line in lines:
        if _is_heading(line):
            if body:
                sections.append((title, body))
            elif consecutive_heading:
                sections.append((title, []))  # Preserve heading-only outlines.
            title = _next_section_title(title, line, consecutive=consecutive_heading)
            body = []
            consecutive_heading = True
        else:
            body.append(line)
            if line.strip():
                consecutive_heading = False
    if body or title:
        sections.append((title, body))

    # Merge tiny fragments into the previous section unless doing so would
    # erase a useful heading boundary.
    merged: list[tuple[str | None, list[str]]] = []
    for section_title, section_lines in sections:
        section_text = "\n".join(section_lines).strip()
        if merged and len(section_text) < min_chars and section_title is None:
            merged[-1][1].extend(["", *section_lines])
        else:
            merged.append((section_title, list(section_lines)))

    chunks: list[DentalChunk] = []
    for section_title, section_lines in merged:
        mcq_blocks = _split_mcq_blocks(section_lines)
        if mcq_blocks:
            for block_kind, block in mcq_blocks:
                block_text = "\n".join(block).strip()
                if not block_text:
                    continue
                chunks.append(DentalChunk(block_text, section_title, block_kind))
            continue
        body_text = "\n".join(section_lines).strip()
        complete = f"{section_title}\n{body_text}".strip() if section_title else body_text
        if not complete:
            continue
        kind = _content_kind(section_lines)
        for piece in _split_long_block(complete, max_chars, overlap_chars):
            chunks.append(DentalChunk(piece, section_title, kind))
    return chunks or [DentalChunk(normalized, None, _content_kind(lines))]
