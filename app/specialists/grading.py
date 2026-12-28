"""Bilgi seviyelendirme (evidence grading) — klinik güven hiyerarşisi.

Prompt madde ⑦ (AI-MOTOR 20, 2026-12-28): bilgi kaynakları klinik ağırlık
bakımından seviyelenir ve çelişki/güven kararlarında bu seviye kullanılır:

    resmi kılavuz/kurumsal bildiri (official)
        > sistematik derleme (systematic)
        > düzey-1 kanıt: meta-analiz (level_1)
        > diğer literatür referansı (reference: anlatımsal derleme,
          olgu sunumu, türü belirtilmemiş kayıt; paylaşılan ADA katmanı)
        > ders notu / öğrenme hafızası (course_notes: eski eğitim içeriği)

Dikkat — iki farklı öncelik EKSENİ vardır ve kasıtlı olarak ayrı tutulur:

1. EĞİTİM/sınav ekseni (knowledge_pack.origin bonusu, değişmedi): sınavlar
   müfredatı (ders notlarını) sınar; bu eksen kullanıcı içeriğine sadıktır.
2. KLİNİK güven ekseni (bu modül): gerçek hasta kararlarında resmi kılavuz
   ve sistematik derleme, ders notunun ÜSTÜNDE gelir. Bu eksen yalnızca
   (a) ClinicalEvidenceBundle kaynak kalitesi, (b) klinik çelişki çözüm
   önceliği, (c) bundle güven tavanı kararlarında kullanılır.

Sınıflandırma tamamen deterministiktir (yayın tipi metninden kural tabanlı);
sağlayıcı çağrısı yoktur. Kural tablosu `grading_rules()` ile raporlanabilir.
"""
from __future__ import annotations

import re
from collections import Counter

# Seviyeler: düşük rank = yüksek klinik güven.
TIERS = ("official", "systematic", "level_1", "reference", "course_notes")
TIER_RANK = {tier: rank for rank, tier in enumerate(TIERS, start=1)}
TIER_LABELS = {
    "official": "resmi kılavuz / kurumsal bildiri",
    "systematic": "sistematik derleme",
    "level_1": "düzey-1 kanıt (meta-analiz)",
    "reference": "literatür referansı",
    "course_notes": "ders notu / öğrenme hafızası",
}

# Klinik bundle güven tavanları (⑦ karar bağlantısı): yalnızca
# course_notes seviyesindeki kaynaklarla desteklenen klinik değerlendirme
# en fazla 0.65 güven taşıyabilir; resmi kılavuz desteği 0.95'e kadar serbest.
TIER_CONFIDENCE_CAPS = {
    "official": 0.95,
    "systematic": 0.90,
    "level_1": 0.85,
    "reference": 0.75,
    "course_notes": 0.65,
}

_PUB_TYPE_RE = re.compile(r"Yayın tipi:\s*([^|]+)")

# Yayın tipi metninden seviye kuralları (sıra önemlidir; ilk eşleşme kazanır).
_PUB_TYPE_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("kılavuz", "uzlaşı raporu", "kılavuz · derleme"), "official"),
    (("sistematik derleme",), "systematic"),
    (("meta-analiz",), "level_1"),
)


def publication_type(details: str) -> str:
    """LiteraDENT referans biriminin yayın tipi metni (yoksa boş)."""
    match = _PUB_TYPE_RE.search(details or "")
    return (match.group(1).strip().casefold() if match else "")


def tier_for_unit(*, unit_kind: str = "", source_file: str = "", details: str = "",
                  origin: str = "notes") -> str:
    """Bir bilgi biriminin klinik güven seviyesi (deterministik).

    Kurallar (belgelenmiş sıra):
    1. unit_kind == "official_statement" → resmi (units_official.jsonl katmanı;
       CDC/TİTCK gibi kurumsal bildiriler).
    2. LiteraDENT kaynakçası (source_file "literadent.com" veya "literadent.app" ile başlar):
       yayın tipinde kılavuz/uzlaşı → official; sistematik derleme →
       systematic; meta-analiz → level_1;其余 → reference.
    3. Paylaşılan dental_rag katmanı (origin == "shared") → reference
       (profesyonel birlik ikincil kaynakları).
    4. Kalan her şey (ders notu birimleri, öğrenme hafızası) → course_notes.
    """
    if (unit_kind or "").strip().lower() == "official_statement":
        return "official"
    if (source_file or "").startswith(("literadent.com", "literadent.app")):
        pub = publication_type(details or "")
        if pub:
            for needles, tier in _PUB_TYPE_RULES:
                if any(needle in pub for needle in needles):
                    return tier
        return "reference"
    if origin == "shared":
        return "reference"
    return "course_notes"


def tier_rank(tier: str) -> int:
    """Seviyenin kural önceliği (1 en güçlü). Bilinmeyenler en zayıf sayılır."""
    return TIER_RANK.get(tier, len(TIERS))


def confidence_cap(tier: str) -> float:
    return TIER_CONFIDENCE_CAPS.get(tier, TIER_CONFIDENCE_CAPS["course_notes"])


def grade_items(items) -> dict[str, list[int]]:
    """Birim listesini seviyeleyip seviye→indeks listesi döndürür."""
    buckets: dict[str, list[int]] = {tier: [] for tier in TIERS}
    for idx, item in enumerate(items):
        buckets[tier_for_unit(
            unit_kind=getattr(item, "unit_kind", ""),
            source_file=getattr(item, "source_file", ""),
            details=getattr(item, "details", ""),
            origin=getattr(item, "origin", "notes"))].append(idx)
    return buckets


def grading_stats(items) -> dict[str, dict]:
    """Seviye dağılımı (raporlama ve test için)."""
    counts = Counter(
        tier_for_unit(
            unit_kind=getattr(item, "unit_kind", ""),
            source_file=getattr(item, "source_file", ""),
            details=getattr(item, "details", ""),
            origin=getattr(item, "origin", "notes"))
        for item in items)
    return {"total": sum(counts.values()),
            "by_tier": {tier: counts.get(tier, 0) for tier in TIERS}}


_SOURCE_TIER_CACHE: dict[str, dict[str, str]] = {}


def source_file_tier_map() -> dict[str, str]:
    """Paketteki tüm birimlerden dosya→en-iyi-seviye haritası (önbellekli).

    Çelişki çözümünde taslakların kaynak DOSYALARI bu harita üzerinden
    seviyelenir (taslakta birim nesnesi yaşamaz, dosya/bölüm/sayfa kalır).
    """
    from app.specialists import knowledge_pack
    knowledge_pack.ensure_loaded()
    root = knowledge_pack.pack_root()
    cached = _SOURCE_TIER_CACHE.get(root)
    if cached is not None:
        return cached
    best: dict[str, str] = {}
    for specialty_key in knowledge_pack._CACHE.notes:
        for item in knowledge_pack.notes_units(specialty_key):
            tier = tier_for_unit(
                unit_kind=item.unit_kind, source_file=item.source_file,
                details=item.details, origin=item.origin)
            file_key = item.source_file or ""
            if file_key and tier_rank(tier) < tier_rank(best.get(file_key, "course_notes")):
                best[file_key] = tier
    _SOURCE_TIER_CACHE[root] = best
    return best


def resolve_tier_precedence(source_files: list[str]) -> tuple[str, int]:
    """Kaynak dosya listesinin en güçlü klinik seviyesi (dosya yoksa course_notes)."""
    mapping = source_file_tier_map()
    best_tier, best_rank = "course_notes", tier_rank("course_notes")
    for file_key in source_files:
        tier = mapping.get(file_key or "", "course_notes")
        rank = tier_rank(tier)
        if rank < best_rank:
            best_tier, best_rank = tier, rank
    return best_tier, best_rank


def grading_rules() -> list[str]:
    """Kural tablosunun insan-okur özeti (rapor ve dokümantasyon için)."""
    rules = [
        "unit_kind=official_statement → official (resmi kurumsal bildiri)",
        "literadent.com kaynakçası: yayın tipi kılavuz/uzlaşı raporu → official",
        "literadent.com kaynakçası: yayın tipi sistematik derleme → systematic",
        "literadent.com kaynakçası: yayın tipi meta-analiz → level_1",
        "literadent.com kaynakçası: diğer yayın tipleri → reference",
        "origin=shared (dental_rag ADA katmanı) → reference",
        "kalan tüm birimler (ders notu, öğrenme hafızası) → course_notes",
    ]
    rules.extend(f"güven tavanı {tier} = {cap:.2f}" for tier, cap in TIER_CONFIDENCE_CAPS.items())
    return rules
