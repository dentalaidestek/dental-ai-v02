"""Aktif Soru Sorma katmanı — eksik muayene bilgisini motor kendisi sorar.

Sahibin beyin-eksikleri listesi (2027-01-02), madde 6: "Aktif soru sorma ve
planlama — eksik muayene bilgisi tamamlanmalı." Mevcut motor her soruya eldeki
bilgiyle yanıt verir; klinik değerlendirme için kritik bir eksen (süre,
lokasyon, uyaran, sistemik durum) eksikse bunu SORMAZ. İnsan hekim önce eksik
anamnesi tamamlar.

SÖZLEŞME (deterministik; sağlayıcı çağrısı YOK):
- Yalnız HASTA-ANLATIMI şikayet sorularında çalışır ('ağrım var', 'dişetim
  kanıyor'). Tanım/sınav/bilgi soruları ('nedir', 'nasıl yapılır',
  'kontrendikasyon', DUS/TYT kökleri) ASLA tetiklenmez — bilgi motorunun
  cevap disiplini bozulmaz.
- Eksik eksen başına EN FAZLA 1 soru; toplamda ≤4 soru; yanıtın SONUNA
  'Eksik muayene bilgisi' bölümü olarak EKLENİR (mevcut yanıt değiştirilmez,
  silinmez).
- Bayrak: SPECIALIST_ACTIVE_QUESTIONER=0 ile tamamen kapatılabilir
  (davranış öncekiyle birebir aynı olur).

Eksenler (klinik anamnes omurgası):
1. SÜRE   — 'ne zamandır' eksikse.
2. YER    — diş numarası/bölge beyanı eksikse.
3. UYARAN — soğuk/sıcak/gece/spontan/çiğneme tetikleyicisi eksikse.
4. SİSTEMİK — ilaç/tedavi kararı içeren sorularda yaş/gebelik/alerji/ilaç
   beyanı eksikse.
"""
from __future__ import annotations

import os
import re

MAX_QUESTIONS = 4

# Hasta-anlatımı şikayet sinyalleri (birincil tetik).
_COMPLAINT_RX = re.compile(
    r"\b(ağrı|ağrım|agrı|agrim|sızı|zipliyor|zonkluyor|zonklar|şişlik|şismiş|"
    r"sislik|kanama|kanıyor|kanıyor|hassas|hassasiyet|sallanıyor|çürüdü|"
    r"curuk|çürüğüm|kurudu| kırıldı|kırığım|yarık|akıntı|akin|kötü koku|"
    r"kokuyor|yutmuyor|yutkunamıyorum|uyuyamıyorum|uykudan|uyandı|rötuş değil)\w*",
    re.IGNORECASE)
_FIRST_PERSON_RX = re.compile(
    r"\b(var|yapmalıyım|olmalı|gelir|geliyor|oluyor|çekiyorum|oluyor|korkuyorum)\b")

# Bilgi/tanım sorusu sinyalleri (tetiklenme YASAĞI).
_KNOWLEDGE_RX = re.compile(
    r"(nedir|ne demek|tanımı|tanımla|sınıflandır|nasıl yapılır|nasıl uygulanır|"
    r"kontrendik|endikasyon|ayrıcı tanı|farkı nedir|kaç çeşit|türleri|"
    r"aşağıdakilerden|hasta hakkında hangisi|doğru|yanlış|kılavuzda|protokolü)",
    re.IGNORECASE)

# Eksen varlık sinyalleri.
_DURATION_RX = re.compile(
    r"(ne zamandır|kaç gündür|kaç hafta|kaç aydır|bir yıldır|aylardır|haftadır|"
    r"gündür|dünden beri|sabahtan|hafta önce|ay önce|yıl önce|günden beri|\d+\s*(gün|hafta|ay|yıl))",
    re.IGNORECASE)
_LOCATION_RX = re.compile(
    r"(\b\d{1,2}\s*(numara|numaralı|nolu|no'lu|num|no)\b|sağ|sol|üst çene|alt çene|"
    r"ön diş|arka diş|azı|kütük|keser diş|bölge|çenede|yanakta|dudağım|dilimde|"
    r"dişetimde|diş etimde|\barka\s|\bön\s)",
    re.IGNORECASE)
_STIMULUS_RX = re.compile(
    r"(soğuk|sıcak|sıcakta|tatlı|gece|kendiliğinden|spontan|çiğnerken|ısırınca|"
    r"yemek yerken|elektrik|çarpma|uyaran|tetik)",
    re.IGNORECASE)
_SYSTEMIC_RX = re.compile(
    r"(yaşında|yaşındayım|gebe|hamile|emzir|alerjim|alerjisi|ilaç kullan|ilaç kullanıyorum|"
    r"diyabet|şeker hastası|tansiyon|kalp|kan sulandır|kan sulandırıcı|kortizon|"
    r"biphozfonat|bisfosfonat|sistemik|hastalığım|ameliyat)",
    re.IGNORECASE)
# Sistemik eksen yalnız ilaç/tedavi kararı sorularında sorulur.
_SYSTEMIC_TRIGGER_RX = re.compile(
    r"(anestezi|anestezik|lidokain|artikain|septanest|ilaç|antibiyotik|reçete|"
    r"doz|mg|çekim|cerrahi|implant|kan sulandırıcı|kestirme|dolgu|kanal tedavisi yap)",
    re.IGNORECASE)

_AXIS_QUESTIONS = {
    "süre": "Şikayetiniz ne zamandır var (gün/hafta/ay olarak)?",
    "yer": ("Hangi dişte/bölgede (varsa diş numarası, sağ-sol ve üst-alt "
            "bilgisiyle)?"),
    "uyaran": ("Ağrıyı tetikleyen var mı: soğuk, sıcak, çiğneme, gece veya "
               "kendiliğinden mi?"),
    "sistemik": ("Sistemik durumunuz (yaş, gebelik, alerji, kullandığınız "
                 "ilaçlar — özellikle kan sulandırıcı) nedir?"),
}


def active_questioner_enabled() -> bool:
    """SPECIALIST_ACTIVE_QUESTIONER bayrağı (varsayılan AÇIK)."""
    raw = (os.getenv("SPECIALIST_ACTIVE_QUESTIONER") or "1").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def is_complaint_question(question: str) -> bool:
    """Hasta-anlatımı şikayet sorusu mu? (bilgi sorusu DEĞİL)."""
    text = question or ""
    if not text.strip():
        return False
    if _COMPLAINT_RX.search(text) is None:
        return False
    # 'Ağrı nedir' gibi tanım soruları şikayet değildir: bilgi kalıbı ağır
    # basıyorsa (şikayet sözcüğü + nedir/tanım) yine de sorulmaz.
    if _KNOWLEDGE_RX.search(text) and _FIRST_PERSON_RX.search(text) is None:
        return False
    return True


def missing_axes(question: str) -> list[str]:
    """Şikayet sorusunda eksik klinik anamnes eksenleri (sıralı, ≤MAX)."""
    if not is_complaint_question(question):
        return []
    axes: list[str] = []
    if _DURATION_RX.search(question) is None:
        axes.append("süre")
    if _LOCATION_RX.search(question) is None:
        axes.append("yer")
    if _STIMULUS_RX.search(question) is None:
        axes.append("uyaran")
    if (_SYSTEMIC_TRIGGER_RX.search(question) is not None
            and _SYSTEMIC_RX.search(question) is None):
        axes.append("sistemik")
    return axes[:MAX_QUESTIONS]


def build_questions(question: str) -> list[str]:
    """Eksik eksenler için somut soru cümleleri."""
    return [_AXIS_QUESTIONS[axis] for axis in missing_axes(question)]


def section_text(question: str) -> str:
    """Yanıt sonuna eklenecek 'Eksik muayene bilgisi' bölümü (boş dönebilir)."""
    if not active_questioner_enabled():
        return ""
    questions = build_questions(question)
    if not questions:
        return ""
    lines = "\n".join(f"- {q}" for q in questions)
    return (
        "\n\nEksik muayene bilgisi (daha net değerlendirme için):\n"
        + lines
        + "\n(Bu bilgilerle yanıt netleşir; acil belirtilerde gecikmeden "
          "hekiminize başvurun.)"
    )
