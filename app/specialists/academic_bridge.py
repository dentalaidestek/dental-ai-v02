"""Academic AI v2 ile uzman ajan motoru arasındaki TÜRKÇE ANLAMA KÖPRÜSÜ.

Kullanıcı ilkesi: "binlerce testle geliştirilen Academic AI kısmını buraya
bağla" — iki anlama hattı ayrı ada DEĞİL, tek beyin gibi çalışır.

Akış (2026-12-31):
- Uzman motorunda Türkçe devam (takip) sorusu tespit edilince çözümleme
  ÖNCE Academic AI'nın olgun çözümleyicisine (study_retrieval_v2
  .resolve_followup_query — 824 testle oturmuş) verilir: hitap/konu-dışı
  sarmalları ("ya kral", "hocam", "abi", "lütfen") ayıklar, konu geçişlerini
  ("şimdi X'e geçelim") ve soru referanslarını tanır, 8 pencere çok-turlu
  durumu çözümler.
- Academic çözümleyicisi somut konu ÇÖZÜMLEYEBİLİRDİSE (çıktı girdiden
  farklıysa) sonuç kabul edilir; üzerine uzman tarafının NİYET TALİMATI
  (detay/özet/örnek/... ) eklenir — taslak/sentez katmanı "kullanıcı benden
  ne istiyor" bilgisini kaybetmesin.
- Çözümleyemezse (sessiz yedek): turkish_followup.resolve_followup'un
  deterministik omurgası (son SOMUT kullanıcı sorusu) devreye girer.
  Zincir takiplerde ikisi birlikte çalışır: Academic sarmalları temizler,
  deterministik omurga takip-only satırları atlayıp İLK somut konuyu bulur.

Sözleşme: resolve_followup(question, dialogue, intent) -> (str, str)
    (ara_soru, kaynak) — kaynak: "academic" | "deterministic".
    Ara-soru yalnızca iç hattın (yönlendirme/erişim/taslak) girdisidir.
"""
from __future__ import annotations

import logging

from app.specialists.turkish_followup import (
    detect_followup, has_topic_hint, parse_dialogue,
    resolve_followup as deterministic_resolve,
    _INTENT_INSTRUCTIONS)

logger = logging.getLogger("specialists.academic_bridge")


def dialogue_history(dialogue: str) -> list[dict]:
    """"Kullanıcı:/Asistan:" biçimli konuşmayı Academic'in {role, content}
    geçmiş biçimine çevirir (en yakın 8 tur — Academic pencere sözleşmesi).

    Zincir temizliği (2026-12-31): Academic çözümleyicisi KONUYU son kullanıcı
    satırından alır; zincir takipte son kullanıcı satırı takip-only olabilir
    ("Ben bunu anlamadım, daha detaylı anlat") — bu satır konu TAŞIMAZ.
    Bu yüzden takip-only kullanıcı turları (ve hemen ardındanki asistan
    yanıtı) atılır: Academic her zaman SOMUT kullanıcı sorularıyla beslenir.
    """
    turns = parse_dialogue(dialogue)
    cleaned: list[tuple[str, str]] = []
    drop_next_assistant = False
    for role, text in turns:
        if role == "user":
            pure_followup = (detect_followup(text) is not None
                             and not has_topic_hint(text))
            if pure_followup:
                drop_next_assistant = True
                continue
            cleaned.append(("user", text))
        else:
            if drop_next_assistant:
                drop_next_assistant = False
                continue
            cleaned.append(("assistant", text))
    return [{"role": "user" if role == "user" else "assistant", "content": text}
            for role, text in cleaned][-8:]


def _academic_resolved(question: str, history: list[dict]) -> str | None:
    """Academic AI v2 çözümleyicisi SOMUT KONU ÇIKARABİLDİYSE çözümlenmiş
    sorguyu döndürür; çıkaramadıysa None (sessiz yedek)."""
    try:
        from app.study_retrieval_v2 import resolve_followup_query
        resolved = resolve_followup_query(question, history)
    except Exception as exc:  # import/çalışma hatası: bağ kopmasın
        logger.info("academic resolver unavailable, fallback: %s", exc)
        return None
    if not resolved or not str(resolved).strip():
        return None
    clean_in = " ".join((question or "").split())
    clean_out = " ".join(str(resolved).split())
    if clean_out == clean_in:
        # Çözümleyici girdiyle aynı şeyi döndürdü: konu ÇÖZÜMLENMEDİ.
        return None
    return clean_out


def resolve_followup(question: str, dialogue: str, intent: str) -> tuple[str, str]:
    """Devam sorusunu çöümle: Academic-önce, deterministik-yedek.

    Dönen tuple: (ara_soru, kaynak). Kaynak "academic" ise ara-soru
    Academic çözümlemesi + niyet talimatıdır; "deterministic" ise klasik
    son-somut-konu omurgasıdır.
    """
    history = dialogue_history(dialogue)
    resolved = _academic_resolved(question, history) if history else None
    if resolved:
        instruction = _INTENT_INSTRUCTIONS.get(
            intent, "kullanıcı bu konuyu tekrar ele almayı istiyor")
        logger.info("followup resolved by academic core: %.120s", resolved)
        return f"{resolved} ({instruction})", "academic"
    ara = deterministic_resolve(question, dialogue, intent)
    return ara, "deterministic"
