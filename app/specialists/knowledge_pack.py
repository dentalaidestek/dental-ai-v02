"""Specialist knowledge pack loader and bounded hybrid retrieval.

TEK BİLGİ DEPOSU (sahip emri, 2027-01-01):
- `knowledge_unified/units.jsonl(.gz)` varsa motor bilgini YALNIZ oradan okur
  (tek yer kuralı). Kaynak katmanı provenans olarak `corpus` alanında yaşar.
- specialty=literature havuzu (PubMed vb.) tüm uzmanlıklara çapraz-sözcüksel
  erişilir (sadece sözcüksel skor; embedding yok).
- Eski katmanlar yalnızca tek depo YOKSA geriye dönük uyumluluk için çalışır:
1. PRIMARY  — specialists_knowledge/specialties/<key>/units*.jsonl (ders notu bilgi birimleri;
              units.jsonl = LLM tohumlu özet birimler, units_full.jsonl = tam kapsam
              deterministik note_section birimleri — tümü yüklenir)
2. SHARED   — dental_rag/knowledge_base/<folder>/*.txt|md (ADA kaynaklı paylaşılan kanıt)
3. RUNTIME  — SpecialistKnowledgeUnit tablosu (canlı öğrenme ile eklenen/güncellenen bilgi)

Hibrit retrieval (prompt madde ③, 2026-12-28):
- SÖZCÜKSEL: kelime örtüşmesi + kavram paketi sinyali (diakritik katlamalı,
  deterministik; birim token kümeleri yüklemede bir kez hesaplanır).
- ANLAMSAL: app.specialists.embedding — Türkçe karakter n-gramlı hashing
  embedding (blake2b, sağlayıcı çağrısız); SPECIALIST_SEMANTIC_WEIGHT=0 ile
  hibrit tamamen kapatılabilir (salt sözcüksel davranışa birebir dönüş).
- ÇELİŞKİ: app.specialists.contradictions.detect_unit_contradictions —
  retrieval çıktısındaki birimler arası zıt yönlü/sayısal iddia adayları.
- KAYNAK/SAYFA: her birim kaynak dosya/bölüm/sayfa referansı taşır (değişmedi);
  klinik güven seviyesi (prompt madde ⑦) grading.py'den gelip evidence_tier
  alanına hidratlanır (ders-notu önceliği EĞİTİM ekseninde değişmeden kalır).

Yeni bağımlılık yoktur; numpy varsa matris araması kullanılır.
"""
from __future__ import annotations

import glob
import gzip
import json
import os
import threading
from dataclasses import dataclass, field

import re

from app.specialists.registry import SPECIALTIES

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def pack_root() -> str:
    """Paket kökü (test ve dağıtım için env ile ezilebilir)."""
    return os.getenv("SPECIALIST_PACK_ROOT") or os.path.join(_REPO_ROOT, "specialists_knowledge")


def rag_root() -> str:
    return os.getenv("SPECIALIST_RAG_ROOT") or os.path.join(_REPO_ROOT, "dental_rag", "knowledge_base")


def unified_store_paths() -> list[str]:
    """TEK BİLGİ DEPOSU dosyaları; boşsa eski dosya yoluna düşülür.

    Tek depo = tek klasör: units.jsonl.gz (yerel hızlı yol) YOKSA
    units-shard-*.jsonl metin parçaları (GitHub taşınabilir) YOKSA units.jsonl.

    Mod kuralı: SPECIALIST_PACK_ROOT/SPECIALIST_RAG_ROOT ile test/dağıtım fixture'i
    çalışıyorsa tek depo YALNIZCA SPECIALIST_UNIFIED_ROOT açıkça verilmişse aranır
    (fixture testleri eski dosya yoluyla birebir çalışmaya devam eder).
    """
    explicit = os.getenv("SPECIALIST_UNIFIED_ROOT")
    if explicit:
        roots = [explicit]
    elif os.getenv("SPECIALIST_PACK_ROOT") or os.getenv("SPECIALIST_RAG_ROOT"):
        return []
    else:
        roots = [os.path.join(_REPO_ROOT, "knowledge_unified")]
    out: list[str] = []
    for root in roots:
        gz = os.path.join(root, "units.jsonl.gz")
        if os.path.isfile(gz):
            out.append(gz)
            continue
        shards = sorted(glob.glob(os.path.join(root, "units-shard-*.jsonl")))
        if shards:
            out.extend(shards)
            continue
        single = os.path.join(root, "units.jsonl")
        if os.path.isfile(single):
            out.append(single)
    return out


def unified_store_path() -> str:
    """Geriye dönük kolaylık: ilk depo dosyası (yoksa boş)."""
    paths = unified_store_paths()
    return paths[0] if paths else ""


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
    source_id: str = ""
    # score eşitlik karşılaştırmasına GİRMEZ: aynı birim farklı sorgularda
    # farklı skor alabilir; tekilleştirme (retrieve_multi) birim kimliğine
    # göre çalışmalı, skor farkıyla kopya üretmemeli (madde 4 düzeltmesi).
    score: float = field(default=0.0, compare=False)
    # Skor şeffaflığı (madde 4, 2027-01-02): retrieval artık gerçek skoru ve
    # bileşen dökümünü taşır (sıralama davranışı DEĞİŞMEDİ; yalnız gözlemlenebilirlik).
    score_debug: str = field(default="", compare=False, repr=False)
    # Hidratlanmış türetilmiş veriler (karşılaştırmaya/temsile girmez):
    token_set: frozenset[str] | None = field(default=None, compare=False, repr=False)
    concept_token_set: frozenset[str] | None = field(default=None, compare=False, repr=False)
    embed_text: str = field(default="", compare=False, repr=False)
    evidence_tier: str = field(default="", compare=False, repr=False)

    @property
    def is_bibliographic_only(self) -> bool:
        return (self.unit_kind == "reference"
                and self.source_file.startswith("literadent.app — Tedavi Yöntemleri modülü referans listesi"))

    @property
    def clinical_use(self) -> bool:
        return not self.is_bibliographic_only

    @property
    def full_text_available(self) -> bool:
        return not self.is_bibliographic_only

    @property
    def reference_verification_status(self) -> str:
        match = re.search(r"\((DOGRULANDI|KISMEN_DOGRULANDI|DOGRULANAMADI)\)\s*$",
                          self.source_section or "")
        return match.group(1) if match else ""

    def as_context_line(self) -> str:
        page = f", sayfa {self.source_page}" if self.source_page else ""
        section = f" > {self.source_section}" if self.source_section else ""
        from app.specialists import grading
        tier = self.evidence_tier or grading.tier_for_unit(
            unit_kind=self.unit_kind, source_file=self.source_file,
            details=self.details, origin=self.origin)
        tier_label = grading.TIER_LABELS.get(tier, "bilinmiyor")
        bibliography_warning = (
            " | BIBLİYOGRAFİK KAYIT ONLY — tam metin yok; klinik iddia/öneri dayanağı değildir"
            if self.is_bibliographic_only else "")
        return (f"[{self.origin}|{self.unit_kind}|evidence_tier={tier}:{tier_label}] {self.statement}"
                + (f" — {self.details}" if self.details else "")
                + bibliography_warning
                + f" (KAYNAK: {self.source_file}{section}{page})")

    def citation(self) -> dict:
        from app.specialists import grading
        tier = self.evidence_tier or grading.tier_for_unit(
            unit_kind=self.unit_kind, source_file=self.source_file,
            details=self.details, origin=self.origin)
        citation = {"source_id": self.source_id or None,
                    "file": self.source_file, "section": self.source_section,
                    "page": self.source_page, "origin": self.origin,
                    "evidence_tier": tier,
                    "evidence_tier_label": grading.TIER_LABELS.get(tier, "bilinmiyor"),
                    "clinical_use": self.clinical_use,
                    "full_text_available": self.full_text_available,
                    "reference_verification_status": self.reference_verification_status}
        if self.clinical_use:
            # A bounded excerpt of the actual retrieved unit, never its bibliographic label.
            citation["source_quote"] = " ".join(
                part.strip() for part in (self.statement, self.details) if part and part.strip()
            )[:1200]
        if self.is_bibliographic_only:
            citation["title"] = (self.statement or "")[:500]
            citation["bibliographic_details"] = (self.details or "")[:1000]
        return citation


def item_text(item: KnowledgeItem) -> str:
    """Sözcüksel skorun baktığı tam metin (hidrasyonla birebir aynı)."""
    return f"{item.topic} {item.subtopic} {item.statement} {item.details}"


def _hydrate(item: KnowledgeItem) -> KnowledgeItem:
    """Türetilmiş alanları bir kez hesaplar (donmuş verisınıfı; geri döner).

    token_set/concept_token_set: retrieval hız için bir kez hesaplanan
    katlanmış token kümeleri. embed_text: anlamsal embedding girdisi.
    evidence_tier: klinik güven seviyesi (grading.tier_for_unit, madde ⑦).
    """
    object.__setattr__(item, "token_set", _fold_tokens(item_text(item)))
    object.__setattr__(item, "concept_token_set",
                      _fold_tokens(f"{item.topic} {item.statement}"))
    object.__setattr__(item, "embed_text", item_text(item))
    from app.specialists import grading
    object.__setattr__(item, "evidence_tier", grading.tier_for_unit(
        unit_kind=item.unit_kind, source_file=item.source_file,
        details=item.details, origin=item.origin))
    return item


def _fold_tokens(text: str) -> frozenset[str]:
    lowered = (text or "").casefold().translate(_TURKISH_MAP)
    return frozenset(_WORD.findall(lowered))


def _score_token_set(query_tokens: set[str], tokens: frozenset[str] | set[str]) -> float:
    if not query_tokens or not tokens:
        return 0.0
    overlap = len(query_tokens & tokens)
    if not overlap:
        return 0.0
    coverage = overlap / len(query_tokens)
    density = overlap / (len(tokens) ** 0.5)
    return coverage * 2.0 + density


def _score_tokens(query_tokens: set[str], text: str) -> float:
    """Geriye dönük uyum: metinden hesaplar (hidratlanmamış öğeler için)."""
    if not query_tokens or not text:
        return 0.0
    return _score_token_set(query_tokens, _fold_tokens(text))


class _PackCache:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.notes: dict[str, list[KnowledgeItem]] = {}
        self.shared: dict[str, list[tuple[str, str, frozenset[str]]]] = {}  # folder -> [(file, text, tokens)]
        self.literature: list[tuple[KnowledgeItem, frozenset[str]]] = []  # tek depo çapraz havuz
        self.unified_active: bool = False
        self.loaded = False

    def reset(self) -> None:
        with self.lock:
            self.notes.clear()
            self.shared.clear()
            self.literature.clear()
            self.unified_active = False
            self.loaded = False
        # Türetilmiş indeksler paket önbelleğiyle birlikte yaşar.
        from app.specialists import embedding as _embedding, grading as _grading
        _embedding.reset_cache()
        _grading._SOURCE_TIER_CACHE.clear()


_CACHE = _PackCache()


def _item_from_row(row: dict, default_specialty: str) -> KnowledgeItem:
    from app.specialists import grading
    item = KnowledgeItem(
        specialty=row.get("specialty") or default_specialty,
        topic=row.get("topic") or "",
        subtopic=row.get("subtopic") or "",
        unit_kind=row.get("unit_kind") or "definition",
        statement=row.get("statement") or "",
        details=row.get("details") or "",
        source_file=row.get("source_file") or "",
        source_section=row.get("source_section") or "",
        source_page=row.get("source_page") if isinstance(row.get("source_page"), int) else None,
        origin=row.get("origin") or "notes",
        source_id=row.get("uid") or row.get("source_id") or "")
    object.__setattr__(item, "token_set", _fold_tokens(item_text(item)))
    object.__setattr__(item, "concept_token_set",
                      _fold_tokens(f"{item.topic} {item.statement}"))
    object.__setattr__(item, "embed_text", item_text(item))
    object.__setattr__(item, "evidence_tier", grading.tier_for_unit(
        unit_kind=item.unit_kind, source_file=item.source_file,
        details=item.details, origin=item.origin))
    return item


def _load_unified_store(path: str) -> None:
    """TEK DEPO: tüm bilgi birimleri tek dosyadan yüklenir.

    - candidate_only/clinical_use=false satırları karantina disiplini gereği atlanır
      (depoda dururlar ama retrieval'a girmezler).
    - specialty=literature (ve kayıt defterinde olmayan diğer alanlar) çapraz
      havuza alınır; tüm uzmanlıklardan yalnızca sözcüksel erişilir.
    """
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("candidate_only") is True or row.get("clinical_use") is False:
                continue
            key = row.get("specialty") or "literature"
            item = _item_from_row(row, key)
            _CACHE.notes.setdefault(key, []).append(item)
            if key not in SPECIALTIES:
                _CACHE.literature.append((item, item.token_set))
    _CACHE.unified_active = True


def _load_notes_units() -> None:
    from app.specialists import grading
    unified_paths = unified_store_paths()
    if unified_paths:
        for path in unified_paths:
            _load_unified_store(path)
        return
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
                        # Quarantined bibliography candidates must not enter clinical retrieval.
                        if row.get("candidate_only") is True or row.get("clinical_use") is False:
                            continue
                        item = KnowledgeItem(
                            specialty=row.get("specialty") or key,
                            topic=row.get("topic") or "",
                            subtopic=row.get("subtopic") or "",
                            unit_kind=row.get("unit_kind") or "definition",
                            statement=row.get("statement") or "",
                            details=row.get("details") or "",
                            source_file=row.get("source_file") or "",
                            source_section=row.get("source_section") or "",
                            source_page=row.get("source_page"),
                            origin="notes",
                            source_id=row.get("source_id") or "")
                        object.__setattr__(item, "token_set", _fold_tokens(item_text(item)))
                        object.__setattr__(item, "concept_token_set",
                                            _fold_tokens(f"{item.topic} {item.statement}"))
                        object.__setattr__(item, "embed_text", item_text(item))
                        object.__setattr__(item, "evidence_tier", grading.tier_for_unit(
                            unit_kind=item.unit_kind, source_file=item.source_file,
                            details=item.details, origin=item.origin))
                        items.append(item)
            except OSError:
                continue
        if found:
            _CACHE.notes[key] = items


def _load_shared_folder(folder: str) -> list[tuple[str, str, frozenset[str]]]:
    directory = os.path.join(rag_root(), folder)
    if not os.path.isdir(directory):
        return []
    chunks: list[tuple[str, str, frozenset[str]]] = []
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
            chunk = text[start:start + _SHARED_CHUNK_CHARS]
            chunks.append((name, chunk, _fold_tokens(chunk[:2000])))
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

    Hibrit skor = sözcüksel örtüşme + kavram paketi bonusu + köken bonusu
    + SPECIALIST_SEMANTIC_WEIGHT * anlamsal kosinüs (embedding). Ağırlık 0
    yapıldığında sonuçlar salt sözcüksel davranışa birebir döner.

    runtime_session verilirse, canlı öğrenme tablosundaki en yeni birimler de katılır.
    """
    ensure_loaded()
    from app.specialists import embedding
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

    candidates: list[KnowledgeItem] = notes_units(specialty_key)
    notes_count = len(candidates)

    if runtime_session is not None:
        try:
            from sqlmodel import select
            from app.specialists.memory import SpecialistKnowledgeUnit
            rows = runtime_session.exec(select(SpecialistKnowledgeUnit).where(
                SpecialistKnowledgeUnit.specialty == specialty_key,
                SpecialistKnowledgeUnit.status != "retired")
                .order_by(SpecialistKnowledgeUnit.updated_at.desc()).limit(400)).all()
            for row in rows:
                candidates.append(_hydrate(KnowledgeItem(
                    specialty=row.specialty, topic=row.topic, subtopic=row.subtopic,
                    unit_kind=row.unit_kind, statement=row.statement, details=row.details,
                    source_file=row.source_file, source_section=row.source_section,
                    source_page=row.source_page, origin="runtime")))
        except Exception:
            pass

    # Anlamsal benzerlikler: paket birimleri için önbellekli indeks,
    # runtime birimleri için tekil kosinüs.
    w_sem = embedding.semantic_weight()
    sims: list[float] = [0.0] * len(candidates)
    query_vec = embedding.embed(question) if w_sem > 0 else None
    if query_vec is not None and notes_count:
        sims[:notes_count] = embedding.similarities_for(
            specialty_key, question, [item.embed_text for item in candidates[:notes_count]])
        for idx in range(notes_count, len(candidates)):
            sims[idx] = embedding._cosine_sparse(
                query_vec, embedding.embed(candidates[idx].embed_text))

    def score_item(index: int, item: KnowledgeItem) -> float:
        tokens = item.token_set if item.token_set is not None else _fold_tokens(item_text(item))
        base = _score_token_set(query_tokens, tokens)
        concept_tokens = (item.concept_token_set if item.concept_token_set is not None
                          else _fold_tokens(f"{item.topic} {item.statement}"))
        concept_bonus = _score_token_set(boost_tokens, concept_tokens) * 0.5
        origin_bonus = {"notes": 1.0, "runtime": 0.75, "shared": 0.5}.get(item.origin, 0.0)
        sem_part = w_sem * sims[index]
        score = base + concept_bonus + origin_bonus + sem_part
        # Sıralama kalitesi (denetim sonraki adım 3, 2027-01-02): başlık
        # artıkları ('Nasıl oluşur') demote edilir; soru deseniyle rolü
        # uyumlu birimler bonus alır (GeneralMotor PATTERN_ROLES disiplini).
        # Rol bonusu YALNIZ taban ilgililik varken eklenir — sıfır örtüşmeli
        # birim bonusla sızmaz (güvenlik eşiği: ham skor >= 0.20).
        from app.specialists import retrieval_quality
        density = retrieval_quality.density_factor((item.statement or ""))
        score = score * density
        role = 0.0
        if base >= 0.20:
            statement = (item.statement or "") + " " + (item.topic or "")
            role = retrieval_quality.role_bonus(question, statement)
            score += role
        # MADDE 4 (skor şeffaflığı): sıralamayı oluşturan bileşenler her
        # birimde görünür taşınır; ölçüm çıktılarındaki score=0.0 opaklığı biter.
        object.__setattr__(item, "score_debug",
                          f"base={base:.3f} concept={concept_bonus:.3f} "
                          f"origin={origin_bonus:.2f} sem={sem_part:.3f} "
                          f"density={density:.2f} role={role:.2f}")
        return score

    scored_notes = sorted(((score_item(idx, item), idx, item)
                           for idx, item in enumerate(candidates)),
                          key=lambda triple: (-triple[0], triple[1]))
    # MADDE 4: dönen birimler GERÇEK skorlarını taşır (önceden yalnız
    # literature/shared etiketli birimler taşıyordu; notlar 0.0 kalıyordu).
    picked: list[KnowledgeItem] = []
    for score, _idx, item in scored_notes[:top_k]:
        if score <= 0.15:
            continue
        object.__setattr__(item, "score", round(score, 4))
        picked.append(item)
    if not picked and scored_notes and scored_notes[0][0] > 0:
        _fallback_score, _fallback_idx, fallback_item = scored_notes[0]
        object.__setattr__(fallback_item, "score", round(_fallback_score, 4))
        picked = [fallback_item]

    if include_shared:
        shared_items: list[KnowledgeItem] = []
        if _CACHE.unified_active:
            # TEK DEPO çapraz havuzu: literature (PubMed/dergi) — yalnız sözcüksel.
            for item, tokens in _CACHE.literature:
                score = _score_token_set(query_tokens, tokens) * 0.6
                if score > 0.3:
                    object.__setattr__(item, "score", score)
                    shared_items.append(item)
            shared_items.sort(key=lambda item: -item.score)
            # (a) notlar dolduramadıysa kalan slotlar literature ile dolar;
            # (b) notlar dolsa bile en iyi 2 literature birimi sınırlı ek bütçeyle
            #     taşınır (retrieve_multi +bütçe örüntüsü) — dergi bilgisi erişilebilir kalır.
            picked.extend(shared_items[: max(0, top_k - len(picked))])
            extra = [item for item in shared_items if item not in picked][:2]
            picked.extend(extra)
        else:
            for folder in shared_folder_names(specialty_key):
                if folder not in _CACHE.shared:
                    _CACHE.shared[folder] = _load_shared_folder(folder)
                for filename, text, chunk_tokens in _CACHE.shared[folder]:
                    score = _score_token_set(query_tokens, chunk_tokens) * 0.6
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


def probe_specialties(question: str, *, top_k: int = 3, max_specialties: int = 3,
                      min_score: float = 0.5,
                      runtime_session=None) -> list[dict]:
    """Sinyalsiz soru için çoklu-uzmanlık erişim sondası (deterministik, sağlayıcısız).

    Beyin geliştirme turu (2027-01-02): yönlendirme hiçbir uzmanlık sinyali
    bulamazsa soru 'general_dentistry' çıkmazına düşüyor — o uzmanlıkta bilgi
    paketi yoktur, taslak/hazırlık hiç kurulamaz, soru hata ile sonuçlanıyordu.
    Sonda sorunun KENDİ İÇERİĞİYLE en iyi eşleşen paketleri bulur: her
    uzmanlıkta top_k erişimi yapılır; en iyi gerçek skoru min_score üzerinde
    olan uzmanlıklar skora (eşitlikte alfabetik) göre sıralanıp döner.
    Uydurma yönlendirme YOKTUR — yalnızca retrieval'ın kendi eşleşme kanıtı
    konuşur. Sinyallı sorularda orchestrator sondayı hiç çağırmaz; mevcut
    yönlendirme davranışı birebir korunur.
    """
    ensure_loaded()
    candidates: list[dict] = []
    for key in sorted(_CACHE.notes):
        items = retrieve(key, question, top_k=top_k, include_shared=False,
                         runtime_session=runtime_session)
        if not items:
            continue
        best = round(items[0].score or 0.0, 4)
        if best >= min_score:
            candidates.append({"specialty": key, "score": best,
                               "top_statement": (items[0].statement or "")[:120]})
    candidates.sort(key=lambda c: (-c["score"], c["specialty"]))
    return candidates[:max_specialties]


def detect_unit_contradictions(items) -> list[dict]:
    """Retrieval çıktısındaki birimler arası çelişki adayları (madde ③).

    Ayrıntılar app.specialists.contradictions docstring'inde; otomatik çözüm
    uygulanmaz — adaylar bundle'a taşınır, karar hekimindir.
    """
    from app.specialists.contradictions import detect_unit_contradictions as _detect
    clinical_items = [item for item in items if item.clinical_use]
    return _detect(clinical_items)
