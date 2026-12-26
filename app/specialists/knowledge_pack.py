"""Specialist knowledge pack loader and bounded retrieval.

Üç bilgi katmanı (kaynak önceliği sırasıyla):
1. PRIMARY  — specialists_knowledge/specialties/<key>/units*.jsonl (ders notu bilgi birimleri;
              units.jsonl = LLM tohumlu özet birimler, units_full.jsonl = tam kapsam
              deterministik note_section birimleri — tümü yüklenir)
2. SHARED   — dental_rag/knowledge_base/<folder>/*.txt|md (ADA kaynaklı paylaşılan kanıt)
3. RUNTIME  — SpecialistKnowledgeUnit tablosu (canlı öğrenme ile eklenen/güncellenen bilgi)

Retrieval deterministiktir (kelime örtüşmesi + kavram paketi sinyali), yeni bağımlılık
getirmez ve her bağlam için karakter bütçesiyle sınırlıdır.
"""
from __future__ import annotations

import glob
import json
import os
import threading
from dataclasses import dataclass

import re

from app.specialists.registry import SPECIALTIES

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def pack_root() -> str:
    """Paket kökü (test ve dağıtım için env ile ezilebilir)."""
    return os.getenv("SPECIALIST_PACK_ROOT") or os.path.join(_REPO_ROOT, "specialists_knowledge")


def rag_root() -> str:
    return os.getenv("SPECIALIST_RAG_ROOT") or os.path.join(_REPO_ROOT, "dental_rag", "knowledge_base")


PACK_ROOT = pack_root()
RAG_ROOT = rag_root()

_WORD = re.compile(r"[a-zçğıöşü0-9]+")
_TURKISH_MAP = str.maketrans("çğıöşü", "cgiosu")

_MAX_SHARED_CHUNKS = 40
_SHARED_CHUNK_CHARS = 1400


@dataclass(frozen=True)
class KnowledgeItem:
    specialty: str
    topic: str
    subtopic: str
    unit_kind: str
    statement: str
    details: str
    source_file: str
    source_section: str
    source_page: int | None
    origin: str  # notes | shared | runtime
    score: float = 0.0

    def as_context_line(self) -> str:
        page = f", sayfa {self.source_page}" if self.source_page else ""
        section = f" > {self.source_section}" if self.source_section else ""
        return (f"[{self.origin}|{self.unit_kind}] {self.statement}"
                + (f" — {self.details}" if self.details else "")
                + f" (KAYNAK: {self.source_file}{section}{page})")

    def citation(self) -> dict:
        return {"file": self.source_file, "section": self.source_section,
                "page": self.source_page, "origin": self.origin}


def _fold_tokens(text: str) -> set[str]:
    lowered = (text or "").casefold().translate(_TURKISH_MAP)
    return set(_WORD.findall(lowered))


def _score_tokens(query_tokens: set[str], text: str) -> float:
    if not query_tokens or not text:
        return 0.0
    tokens = _fold_tokens(text)
    if not tokens:
        return 0.0
    overlap = len(query_tokens & tokens)
    if not overlap:
        return 0.0
    coverage = overlap / len(query_tokens)
    density = overlap / (len(tokens) ** 0.5)
    return coverage * 2.0 + density


class _PackCache:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.notes: dict[str, list[KnowledgeItem]] = {}
        self.shared: dict[str, list[tuple[str, str]]] = {}  # folder -> [(file, text)]
        self.loaded = False

    def reset(self) -> None:
        with self.lock:
            self.notes.clear()
            self.shared.clear()
            self.loaded = False


_CACHE = _PackCache()


def _load_notes_units() -> None:
    specialties_dir = os.path.join(pack_root(), "specialties")
    if not os.path.isdir(specialties_dir):
        return
    for key in os.listdir(specialties_dir):
        units_paths = sorted(glob.glob(os.path.join(specialties_dir, key, "units*.jsonl")))
        if not units_paths:
            continue
        items: list[KnowledgeItem] = []
        found = False
        for units_path in units_paths:
            if not os.path.isfile(units_path):
                continue
            found = True
            try:
                with open(units_path, encoding="utf-8") as handle:
                    for line in handle:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            row = json.loads(line)
                        except ValueError:
                            continue
                        items.append(KnowledgeItem(
                            specialty=row.get("specialty") or key,
                            topic=row.get("topic") or "",
                            subtopic=row.get("subtopic") or "",
                            unit_kind=row.get("unit_kind") or "definition",
                            statement=row.get("statement") or "",
                            details=row.get("details") or "",
                            source_file=row.get("source_file") or "",
                            source_section=row.get("source_section") or "",
                            source_page=row.get("source_page"),
                            origin="notes"))
            except OSError:
                continue
        if found:
            _CACHE.notes[key] = items


def _load_shared_folder(folder: str) -> list[tuple[str, str]]:
    directory = os.path.join(rag_root(), folder)
    if not os.path.isdir(directory):
        return []
    chunks: list[tuple[str, str]] = []
    for name in sorted(os.listdir(directory)):
        if not name.lower().endswith((".txt", ".md")):
            continue
        path = os.path.join(directory, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            continue
        # Buyuk dosyalari sinirli parcalara bol (shared chunk budget).
        for start in range(0, min(len(text), 60000), _SHARED_CHUNK_CHARS):
            chunks.append((name, text[start:start + _SHARED_CHUNK_CHARS]))
            if len(chunks) >= _MAX_SHARED_CHUNKS:
                break
        if len(chunks) >= _MAX_SHARED_CHUNKS:
            break
    return chunks


def ensure_loaded() -> None:
    if _CACHE.loaded:
        return
    with _CACHE.lock:
        if _CACHE.loaded:
            return
        _load_notes_units()
        _CACHE.loaded = True


def notes_units(specialty_key: str) -> list[KnowledgeItem]:
    ensure_loaded()
    return list(_CACHE.notes.get(specialty_key, ()))


def shared_folder_names(specialty_key: str) -> tuple[str, ...]:
    return SPECIALTIES.get(specialty_key).rag_folders if specialty_key in SPECIALTIES else ()


def retrieve(specialty_key: str, question: str, *, top_k: int = 10,
             include_shared: bool = True, runtime_session=None) -> list[KnowledgeItem]:
    """Uzmanlık için soruyla en ilgili bilgi birimlerini döndürür (kaynak önceliği korunur).

    runtime_session verilirse, canlı öğrenme tablosundaki en yeni birimler de katılır.
    """
    ensure_loaded()
    query_tokens = _fold_tokens(question)
    spec = SPECIALTIES.get(specialty_key)
    if spec is None:
        return []
    boost_tokens: set[str] = set()
    for concept_key in spec.concept_keys:
        try:
            from app.dental_specialty_concepts import SPECIALTY_CONCEPTS
            from app.dental_specialty_concepts_extended import EXTENDED_SPECIALTY_CONCEPTS
            for pack in (SPECIALTY_CONCEPTS.get(concept_key, ()),
                         EXTENDED_SPECIALTY_CONCEPTS.get(concept_key, ())):
                for entry in pack:
                    boost_tokens.update(_fold_tokens(" ".join(entry[2])))
                    boost_tokens.update(_fold_tokens(entry[1]))
        except Exception:
            pass

    def score_item(item: KnowledgeItem) -> float:
        base = _score_tokens(query_tokens, f"{item.topic} {item.subtopic} {item.statement} {item.details}")
        concept_bonus = _score_tokens(boost_tokens, f"{item.topic} {item.statement}") * 0.5
        origin_bonus = {"notes": 1.0, "runtime": 0.75, "shared": 0.5}.get(item.origin, 0.0)
        return base + concept_bonus + origin_bonus

    candidates: list[KnowledgeItem] = list(notes_units(specialty_key))

    if runtime_session is not None:
        try:
            from sqlmodel import select
            from app.specialists.memory import SpecialistKnowledgeUnit
            rows = runtime_session.exec(select(SpecialistKnowledgeUnit).where(
                SpecialistKnowledgeUnit.specialty == specialty_key,
                SpecialistKnowledgeUnit.status != "retired")
                .order_by(SpecialistKnowledgeUnit.updated_at.desc()).limit(400)).all()
            for row in rows:
                candidates.append(KnowledgeItem(
                    specialty=row.specialty, topic=row.topic, subtopic=row.subtopic,
                    unit_kind=row.unit_kind, statement=row.statement, details=row.details,
                    source_file=row.source_file, source_section=row.source_section,
                    source_page=row.source_page, origin="runtime"))
        except Exception:
            pass

    scored_notes = sorted(((score_item(item), item) for item in candidates), key=lambda p: -p[0])
    picked: list[KnowledgeItem] = [item for score, item in scored_notes[:top_k] if score > 0.15]
    if not picked and scored_notes and scored_notes[0][0] > 0:
        picked = [scored_notes[0][1]]

    if include_shared and len(picked) < top_k:
        shared_items: list[KnowledgeItem] = []
        for folder in shared_folder_names(specialty_key):
            if folder not in _CACHE.shared:
                _CACHE.shared[folder] = _load_shared_folder(folder)
            for filename, text in _CACHE.shared[folder]:
                score = _score_tokens(query_tokens, text[:2000]) * 0.6
                if score > 0.3:
                    shared_items.append(KnowledgeItem(
                        specialty=specialty_key, topic="Paylaşılan akademik kaynak",
                        subtopic="", unit_kind="reference", statement=text.strip()[:600],
                        details="", source_file=f"dental_rag/{folder}/{filename}",
                        source_section="", source_page=None, origin="shared", score=score))
        shared_items.sort(key=lambda item: -item.score)
        picked.extend(shared_items[: max(0, top_k - len(picked))])
    return picked


def retrieve_multi(specialty_key: str, queries, *, top_k: int = 12,
                   include_shared: bool = True, runtime_session=None) -> list[KnowledgeItem]:
    """Çok sorgulu erişim: soru ASIL sinyal, model terimleri destekleme.

    Kapalı sınav seti (1000 soru) ölçümü iki ucu gösterdi:
    - Sorguları TEK metinde birleştirmek terim kapsama skorunu sulandırır,
      erişim isabetini düşürür (B0002: sıra 10 → bulunamıyor).
    - Salt 'en iyi sıra birleşimi' de sorunun kendi 7-12. sıra isabetlerini
      model terimlerinin sonuçları dışarıda bırakmasına izin verir.

    Bu yüzden: sorunun (ilk sorgunun) kendi top-12'si TAMAMEN GARANTİDİR
    (tek sorgulu davranışa göre gerileme yok); çoklu sorguda bağlam bütçesi
    +8 birim genişler (toplam ≤20) ve ek slotlar model terimlerinin en iyi
    sıra birleşimiyle dolar — hasta dili/parafraz sorularda erişimi kurtarır.
    """
    if isinstance(queries, str):
        queries = [queries]
    queries = [q for q in queries if (q or "").strip()]
    if not queries:
        return []
    multi = len(queries) > 1
    budget = top_k + 8 if multi else top_k
    question_items = retrieve(specialty_key, queries[0], top_k=budget,
                              include_shared=include_shared,
                              runtime_session=runtime_session)
    guaranteed = question_items[:top_k]
    best_rank: dict[KnowledgeItem, int] = {}
    for query in queries[1:]:
        for rank, item in enumerate(retrieve(specialty_key, query, top_k=top_k,
                                              include_shared=include_shared,
                                              runtime_session=runtime_session), 1):
            if item not in best_rank or rank < best_rank[item]:
                best_rank[item] = rank
    merged = list(guaranteed)
    merged.extend(item for item, _rank in sorted(best_rank.items(), key=lambda kv: kv[1])
                  if item not in merged)
    if len(merged) < budget:
        merged.extend(item for item in question_items if item not in merged)
    return merged[:budget]


def pack_stats() -> dict[str, int]:
    """Paketteki birim sayılarını döndürür (kapsam matrisi ve /status uç noktası için)."""
    ensure_loaded()
    return {key: len(items) for key, items in _CACHE.notes.items()}
