"""Oturum belleği — sunucu tarafı süreklilik (PR #290 denetim turu, 2027-01-02).

Denetim bulgusu (sahibin beyin-eksikleri listesi, madde 5): Klinik Arkadaşım
ekranı sohbeti YALNIZ istemci `history` dizisiyle taşıyordu. Sayfa yenilenir,
oturum düşer ya da istemci geçmişi göndermezse motor her soruyu SIFIRDAN
işliyordu — "evet onaylıyorum", "bunu özetle" gibi göndermeler bağlamsız
kalıyor, netleştirme sorusuna düşüyordu.

ÇÖZÜM (bu modül, deterministik + PII'siz):
- Kullanıcının SpecialistConsultation kayıtları zaten sunucuda kalıcı (her
  soru + final yanıt). İstemci geçmişi BOŞSA son N soru/yanıt çifti
  'Kullanıcı/Asistan' metnine çevrilip dialogue olarak motora verilir —
  turkish_followup çözümlemesi birebir çalışır.
- İstemci geçmişi VARSA (mevcut davranış) sunucu kaydı KULLANILMAZ; istemci
  sözleşmesi değişmez.
- PII disiplini: yalnız soru metni ve (kaynak bölümü temizlenmiş) yanıt
  özeti taşınır; hasta kimliği bundle'la zaten giremez. Ek hasta dosyası
  depolanmaz — hasta-dosyası belleği bilinçli olarak bu motorun dışıdır
  (ayrı ürün yüzeyi, PII guard'lı).

Sınırlar: son 3 kayıt, soru başına 1200 karakter (klinik_arkadas_api'nin
_MAX_HISTORY_TURNS bant genişliği disipliniyle uyumlu).
"""
from __future__ import annotations

import re

# Sunucudan taşınacak en fazla soru/yanıt çifti (bant genişliği disiplini).
_MAX_SERVER_TURNS = 3
_MAX_TURN_CHARS = 1200

_SOURCES_SECTION_RE = re.compile(
    r"\n*Kullanılan kaynaklar:\s*\n?.*$", re.DOTALL)
_BIBLIOGRAPHY_NOTE_RE = re.compile(r"\n*BİBLİYOGRAFİK KAYIT ONLY.*$", re.DOTALL)


def _clean_answer(answer: str) -> str:
    """Yanıttan kaynak bölümünü kaldırır (motor-mesajı sözleşmesi)."""
    text = _SOURCES_SECTION_RE.sub("", answer or "")
    text = _BIBLIOGRAPHY_NOTE_RE.sub("", text)
    return " ".join(text.split())


def server_dialogue_fallback(session, owner_user_id: int) -> str:
    """İstemci geçmişi yoksa: kullanıcının son danışma kayıtlarından dialogue.

    Boş dönebilir (kayıt yoksa); çağıran taraf boş dialogue ile mevcut
    davranışa düşer. Yalnız okur; yazmaz.
    """
    from sqlmodel import select
    from app.specialists.memory import SpecialistConsultation

    rows = session.exec(
        select(SpecialistConsultation)
        .where(SpecialistConsultation.owner_user_id == owner_user_id)
        .order_by(SpecialistConsultation.created_at.desc(),
                  SpecialistConsultation.id.desc())
        .limit(_MAX_SERVER_TURNS)
    ).all()
    if not rows:
        return ""
    lines: list[str] = []
    for row in reversed(rows):  # kronolojik sıra: en eski → en yeni
        question = (row.question or "").strip()
        answer = _clean_answer(row.final_answer or "")
        if not question:
            continue
        lines.append(f"Kullanıcı: {question[:_MAX_TURN_CHARS]}")
        if answer:
            lines.append(f"Asistan: {answer[:_MAX_TURN_CHARS]}")
    return "\n".join(lines)
