"""Dental AI klinik yorumu — TEK BİLGİ DEPOSU (motor) kanıt bağlamı.

Motor turu 5 (2027-01-02). Dental AI'ın klinik bulgudan yorum akışı
(app.main::_get_specialty_rag_context → build_preliminary_prompt) şu ana
dek yalnız ESKİ dental_rag/knowledge_base (.txt/.md kartlar) üzerinden
kanıt alıyordu; 114.563 birimlik Tek Bilgi Deposu (knowledge_unified) bu
akışta kullanılmıyordu. Bu modül ikisini birleştirir:

- MOTOR bölümü: hastaların klinik metninden, klinik router'ın seçtiği
  uzmanlık havuzlarının İLK İKİSİNDEN knowledge_pack.retrieve_multi ile
  birimler alınır (tur-4 sıralama kalitesi filtreleri dahil) ve
  [MOTOR KANIT BAĞLAMI] bölümü olarak eski kanıt bağlamına EKLENİR.
- Eski kartlar KORUNUR (yalnızca ek; mevcut davranış küçülmez).
- Güvenlik: uzmanlık ajanları kapalıysa (SPECIALIST_AGENTS_ENABLED=0) veya
  depo yüklenemezse bölüm sessizce boş döner — Dental AI eski haliyle
  çalışmaya devam eder (fail-safe, soru sahipsiz kalmaz).
- Hasta dili genişletmesi de sorguya katılır ('dolgam kırıldı' → 'kırık
  restorasyon' birimleri klinik metin hasta anlatımıysa bulunur).

Birim biçimi ai_engine'in beklentisine uyar: her satır dosya/bölüm/sayfa
taşır; BİBLİYOGRAFİK-TEK birimler uyarı etiketiyle girer.
"""
from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

# Klinik router anahtarı → motor uzmanlık anahtarı (registry'de olmayanlar).
_KEY_MAP = {
    "dental_public_health": "public_health",
    "orofacial_pain": "occlusion",
    "oral_medicine": "oral_pathology",
}

_MAX_UNITS_PER_SPECIALTY = 5
_MAX_CHARS = 3200


def _motor_enabled() -> bool:
    """Uzmanlık ajanları bayrağı + ayrı kapatma anahtarı (DENTAL_MOTOR_CONTEXT)."""
    if (os.getenv("DENTAL_MOTOR_CONTEXT", "1") or "").strip() == "0":
        return False
    try:
        from app.specialists.orchestrator import agents_enabled
        return bool(agents_enabled())
    except Exception:
        return False


def motor_context_block(rag_query: str, specialties, *, tooth_number: str = "",
                        clinical_notes: str = "") -> str:
    """Dental AI için motor kanıt bölümü; hata/bayrak kapalıysa boş döner."""
    if not _motor_enabled():
        return ""
    query = (rag_query or "").strip()
    if not query:
        return ""
    try:
        from app.specialists import knowledge_pack, patient_language
        knowledge_pack.ensure_loaded()
        # Hasta dili genişletmesi: klinik not hasta anlatımı içerebilir.
        expansions = [term for term in patient_language.expand_query(query)
                      if term and term not in query]
        # Uzmanlık eşleme: klinik router anahtarları → motor havuzları.
        mapped = []
        for specialty in (specialties or []):
            key = _KEY_MAP.get(str(specialty), str(specialty))
            if key not in mapped and key in knowledge_pack.pack_stats():
                mapped.append(key)
        lines: list[str] = []
        for specialty in mapped[:2]:
            try:
                items = knowledge_pack.retrieve_multi(
                    specialty, [query] + expansions[:3], top_k=_MAX_UNITS_PER_SPECIALTY)
            except Exception as exc:  # noqa: BLE001 - tek havuz hatası akışı durdurmaz
                logger.info("motor context specialty=%s failed: %s", specialty, exc)
                continue
            if not items:
                continue
            if lines:
                lines.append("")
            lines.append(f"[{specialty} — MOTOR]")
            for item in items[:_MAX_UNITS_PER_SPECIALTY]:
                line = item.as_context_line()
                if item.is_bibliographic_only:
                    line = f"{line} (BİBLİYOGRAFİK KAYIT ONLY)"
                lines.append(f"- {line}")
        block = "\n".join(lines)[:_MAX_CHARS]
        return block
    except Exception as exc:  # noqa: BLE001 - fail-safe: Dental AI eski akışla sürer
        logger.info("motor context unavailable, legacy RAG only: %s", exc)
        return ""
