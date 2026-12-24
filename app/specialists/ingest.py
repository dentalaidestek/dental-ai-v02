"""Ingestion: ders notu metnini yapılandırılmış bilgi birimlerine dönüştürür.

Aynı kod iki yerde çalışır:
- runtime: admin tetiklemeli dilim (WorkJob) — app sağlayıcı zinciri (Gemini/Anthropic)
- offline: scripts/specialists/extract_knowledge_units.py — sağlayıcı shim'i ile

generate_text bağımlılığı enjekte edilebilir; bölyce çevrimdışı üretim ile canlı
üretim aynı sözleşmeyi kullanır ve birim formatı tek kalır. Her birim kaynak
dosya/bölüm/sayfa referansı taşır; upsert idempotenttir (unit_key).
"""
from __future__ import annotations

import json
import logging
import re

from sqlmodel import select

from app.specialists.memory import SpecialistTopicRow, now, upsert_unit
from app.specialists.registry import specialty

logger = logging.getLogger(__name__)

_UNIT_KINDS = ("definition", "classification", "etiology", "pathogenesis", "clinical_finding",
               "diagnostic_method", "differential_diagnosis", "indication", "contraindication",
               "treatment", "treatment_stage", "material", "technique", "advantage",
               "disadvantage", "complication", "prognosis", "decision_rule", "exception",
               "reference_value")

_INGEST_CONTRACT = (
    "Yalnızca JSON döndur: {\"units\": [{\"unit_kind\", \"topic\", \"subtopic\", \"statement\", "
    "\"details\", \"source_section\", \"source_page\"}]}. unit_kind şu değerlerden biri: "
    + ", ".join(_UNIT_KINDS) + ". "
    "statement: tek, kanonik, kısa bilgi cümlesi (tanım/endikasyon/kural/özellik). "
    "details: kaynaktaki açıklama (gerekiyorsa 1-3 cümle). Her birim metinde GERÇEKTEN geçen "
    "bilgiden türetilir; metinde olmayan bilgi eklenmez. Aynı bilgiyi iki kez yazma. "
    "Klinik karar mantığı, istisnalar ve önemli sayısal değerler ayrı birimler olur."
)

_SECTION_CHARS = 3500


def split_sections(text: str, *, chunk_chars: int = _SECTION_CHARS) -> list[tuple[str, int]]:
    """Metni başlık-bilinçli parçalara böler; (metin, yaklaşık sayfa) döndürür."""
    cleaned = re.sub(r"[ \t]+", " ", text or "")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    sections: list[tuple[str, int]] = []
    buffer: list[str] = []
    size = 0
    for paragraph in paragraphs:
        if size + len(paragraph) > chunk_chars and buffer:
            sections.append(("\n".join(buffer), 0))
            buffer, size = [], 0
        buffer.append(paragraph)
        size += len(paragraph) + 1
    if buffer:
        sections.append(("\n".join(buffer), 0))
    return sections


def ingest_section(session, *, specialty_key: str, topic: str, subtopic: str,
                   source_file: str, source_section: str, source_page: int | None,
                   text: str, budget=None, generate=None) -> int:
    """Bir metin bölümünden bilgi birimleri üretip hafızaya işler. Returns eklenen birim sayısı."""
    if not (text or "").strip():
        return 0
    spec = specialty(specialty_key)
    prompt = (
        f"UZMANLIK: {spec.label}\nKAYNAK DOSYA: {source_file}"
        + (f" (sayfa {source_page})" if source_page else "")
        + f"\nKONU: {topic}" + (f" / {subtopic}" if subtopic else "")
        + f"\n\nKAYNAK METIN:\n{text[:6000]}\n\n{_INGEST_CONTRACT}"
    )
    if generate is None:
        from app.specialists.provider import generate_text as _default_generate
        generate = _default_generate
    if budget is not None:
        budget.spend_provider()
    raw, _model = generate(system_prompt=(
        "Sen ders notlarını yapılandırılmış akademik bilgi birimlerine dönüştüren bir "
        "içerik mimarısın. Yalnızca kaynaktaki bilgiyi işler, ekleme yapmazsın."),
        prompt=prompt, max_output_tokens=2600, purpose=f"ingest:{specialty_key}")
    try:
        start = raw.find("{")
        end = raw.rfind("}")
        data = json.loads(raw.strip().strip("`")[4:] if raw.strip().startswith("```") else
                          (raw[start:end + 1] if start >= 0 else raw))
    except ValueError:
        logger.info("ingest json parse failed specialty=%s file=%s", specialty_key, source_file)
        return 0
    added = 0
    for unit in (data.get("units") or ())[:24]:
        statement = str(unit.get("statement") or "").strip()
        if not statement or len(statement) > 1200:
            continue
        unit_kind = str(unit.get("unit_kind") or "definition").strip().lower()
        if unit_kind not in _UNIT_KINDS:
            unit_kind = "definition"
        unit_topic = str(unit.get("topic") or topic).strip() or topic
        unit_subtopic = str(unit.get("subtopic") or subtopic or "").strip()
        page = unit.get("source_page")
        if not isinstance(page, int):
            page = source_page
        _, created = upsert_unit(
            session, specialty=specialty_key, topic=unit_topic, subtopic=unit_subtopic,
            unit_kind=unit_kind, statement=statement,
            details=str(unit.get("details") or "")[:3000],
            source_file=source_file,
            source_section=str(unit.get("source_section") or source_section or "")[:200],
            source_page=page, origin="notes",
            change_reason="ingest")
        added += 1 if created else 0
    if added:
        rows = session.exec(select(SpecialistTopicRow).where(
            SpecialistTopicRow.specialty == specialty_key,
            SpecialistTopicRow.topic == topic,
            SpecialistTopicRow.subtopic == subtopic or "").limit(5)).all()
        for row in rows:
            row.status = "structured"
            row.unit_count += added
            row.updated_at = now()
            session.add(row)
    session.flush()
    return added
