"""Paylaşılan Türkçe metin normalizasyon çekirdeği.

Tek amacı: sistemin İKİ anlama hattının (Academic AI v2 + uzman ajan motoru)
AYNI kanonik yazım yüzeyinde çalışması. Kopya kalıp listeleri/kural çiftleri
kurulmaz; yalnızca katlama yardımcıları burada yaşar.

Kullanıcı ilkesi: "binlerce testle geliştirilen Academic AI ile bu çalışma
ayrı ada olmayacak — ortak Türkçe anlama çekirdeği."

İki kat:
- soft_fold:  küçük harf + diakritiksiz + yalnız harf/rakam (koşturma YOK)
             → konu ipucu / kelime aramaları (çift harfli kelimeler korunur:
             "cerrahi" bozulmaz)
- canonical_fold: soft_fold + 2+ aynı harf koşturmasını tekler
             → kalıp eşleşmesi ("zarrari"->"zarari", "çooook"->"cok",
             "hicbiiir"->"hicbir", emoji/noktalama temiz)
"""
from __future__ import annotations

import re

_FOLD_MAP = str.maketrans("çğıöşü", "cgiosu")


def soft_fold(text: str) -> str:
    """Küçük harf + diakritiksiz + yalnız harf/rakam; harf koşturması KORUNUR.

    Konu ipucu aramaları bunu kullanır: çökertme "cerrahi" gibi gerçek çift
    harfli kelimeleri ("cerahi" yaparak) yanlışlıkla bozuyordu.
    """
    if not text:
        return ""
    t = text.replace("İ", "i").replace("I", "i").lower().translate(_FOLD_MAP)
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return " ".join(t.split())


def canonical_fold(text: str) -> str:
    """Kalıp eşleşme biçimi: soft_fold + koşturma tekleme.

    Gürültülü gerçek yazım (BAĞIRMA, emoji, koşturmalı harf, noktalama kaybı)
    kalıp sözlüğüyle eşleşebilir; kalıplar da aynı dönüşümden geçer.
    """
    if not text:
        return ""
    t = soft_fold(text)
    t = re.sub(r"(.)\1+", r"\1", t)  # "hicbiiir"/"zarrari" -> "hicbir"/"zarari"
    return t
