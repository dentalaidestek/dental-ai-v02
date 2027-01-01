#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""understanding.py — MOTORUN KENDİ ANLAMA KATMANI (2027-01-01).

Sahip emri: "motor akıllı olmalı — sesli muayene sorusunu KENDİSİ anlamalı,
dışarıdan 'bu sesli muayene' denmemeli." Bu modül motorun girişine konur:
gelen HER metnin TİPİNİ ve Klinik İÇERİĞİNİ motorun kendisi çözer.

ÜÇ TİP (motora asla söylenmez, kendisi anlar):
  SESLI_VAKA    — hasta konuşması: 1. tekil şahıs + belirti/şikayet kalıbı
                  ("dişimde sızı var, soğukta artıyor")
  VAKA_ANLATIMI — hekim anlatımı: 3. kişi + yaş/cinsiyet + süre + belirti
                  ("kırk beş yaşında hastam, üç gündür ağrı...")
  BILGI_SORUSU  — konu sorusu ("nedir", "nasıl yapılır", "hangi ilaç"...)

VERİ KAYNAĞI: dalda toplanan veriler — knowledge_unified'dan üretilen
dental_rag/data/symptom_specialty.json (build_symptom_routing.py) +
academic_adapter.py'nin anamnez desenleri + reasoner.py'nin niyet desenleri.
Ağ çağrısı YOK; dış model YOK; deterministiktir.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_DATA = Path(__file__).resolve().parent / 'data' / 'symptom_specialty.json'

_TR_FOLD = str.maketrans('çğıöşüÇĞİÖŞÜ', 'cgiosucgiosu')

def fold_tr(text: str) -> str:
    return (text or '').casefold().translate(_TR_FOLD)

# ---------------------------------------------------------------------------
# Belirti algılama — konuşma dilindeki kalıplar → belirti anahtarları.
# Anahtarlar dental_rag/data/symptom_specialty.json ile birebir aynıdır.
# ---------------------------------------------------------------------------
SYMPTOM_PATTERNS: dict[str, list[str]] = {
    'dis_agrisi': ['diş ağrısı', 'dişim ağrıyor', 'dişleri ağrıyor', 'dişte ağrı',
                   'diş ağrıyor', 'dişimde ağrı', 'ağrı dişimde', 'ağrı var',
                   'ağrısı var', 'şiddetli ağrı', 'ağrım var', 'diş ağrım',
                   'dişim çok ağrı'],
    'sizi': ['sızı', 'sizim', 'sizisi', 'sizli'],
    'sicak_hassasiyeti': ['sıcakla artıyor', 'sıcakta artıyor', 'sıcak hassasiyet',
                          'sıcakla artan', 'sıcakta hassas', 'sıcak dokununca',
                          'sıcak uyaran', 'sıcakla tetiklen'],
    'soguk_hassasiyeti': ['soğukla artıyor', 'soğukta artıyor', 'soğuk hassasiyet',
                          'soğuğa hassas', 'soğuk dokununca', 'soğuk uyaran',
                          'soğukta ağrıyor', 'soğuk içince ağrı', 'soğuk su'],
    'gece_agrisi': ['gece ağrıyor', 'gece ağrısı', 'gece uykudan uyandırıyor',
                    'gece uyanıyorum', 'geceleri ağrıyor', 'gece uykuyu'],
    'isirma_agrisi': ['ısırdığında ağrı', 'ısırdığında hassas', 'çiğnerken ağrı',
                      'çiğnerken hassas', 'ısırınca ağrı', 'ısırınca hassas',
                      'lokma basınca', 'üstüne basınca ağrı', 'perküsyon',
                      'üstüne bastığında'],
    'spontan_agri': ['kendiliğinden ağrı', 'sürekli ağrıyor', 'dinmeyen ağrı',
                     'durmayan ağrı', 'spontan ağrı'],
    'mobilite': ['dişim sallanıyor', 'diş sallanıyor', 'dişi sallanıyor',
                 'sallanan diş', 'dişi gevşedi', 'dişim gevşedi', 'gevşeyen diş',
                 'mobilite'],
    'dis_cekim': ['çektirme', 'çektirmam', 'çektirmek', 'diş çektir',
                  'çekilmesi gerek', 'diş çekimi'],
    'diseti_kanamasi': ['dişetim kanıyor', 'dişetleri kanıyor', 'diş etim kanıyor',
                        'diş etleri kanıyor', 'dişeti kanaması', 'fırçalarken kanıyor',
                        'kanayan dişetleri', 'dişeti kanamlar', 'tükürükte kan'],
    'agiz_kokusu': ['ağız kokusu', 'ağzımda koku', 'ağzında koku', 'nefes kokusu',
                    'kötü koku', 'kokuyor ağzım', 'halitozis'],
    'curuk': ['çürüğü var', 'çürüğüm var', 'çürük var', 'çürük oluşmuş',
              'dişim çürüdü', 'çürük diş', 'karies', 'derin çürük'],
    'sislik': ['şişlik', 'yanağımda şiş', 'şişmiş', 'ödem var',
               'yanak şiş', 'çene şiş'],
    'apse': ['apse', 'cerahat', 'iltihaplandı', 'iltihap var', 'püy'],
    'dis_tasi': ['diş taşları', 'diş taşı', 'taşları var', 'taşlanma', 'tartar'],
    'cekim_sonrasi_kanama': ['çekimden sonra kanama', 'çekim sonrası kanama',
                             'kanama başladı', 'kanama durmuyor',
                             'çektirdim kanıyor', 'soketten kanama', 'kanıyor durmuyor'],
    'kuru_soket': ['tatlı koku', 'kuru soket', 'alveolit'],
    'dis_kirilmasi': ['dişim kırıldı', 'dişi kırıldı', 'kırık diş',
                      'dişimin bir parçası kırıldı', 'diş kırıldı', 'kırıldı dişim'],
    'yara': ['yaram var', 'yara var', 'üçer var', 'ucuk',
             'iyileşmeyen yara', 'lekem var', 'aftım'],
    'tirmalama': ['gıcırdatıyorum', 'gıcırdatıyor', 'tırmalıyorum', 'bruksizm',
                  'parafonksiyon'],
    'estetik_sikayet': ['rengi bozuldu', 'rengi değişti', 'estetik'],
    'sut_disi_agrisi': ['süt dişi ağrıyor', 'çocuğumun dişi ağrıyor',
                        'çocuk diş ağrısı', 'bebeğimin dişi'],
}

# Belirti anahtarı → klinik adlandırma (cevapta ve tanı adayı eşlemesinde)
SYMPTOM_TR = {
    'dis_agrisi': 'diş ağrısı', 'sizi': 'sızı', 'sicak_hassasiyeti': 'sıcak hassasiyeti',
    'soguk_hassasiyeti': 'soğuk hassasiyeti', 'gece_agrisi': 'gece ağrısı',
    'isirma_agrisi': 'ısırmada ağrı (perküsyon hassasiyeti)',
    'spontan_agri': 'spontan/sürekli ağrı', 'mobilite': 'diş mobilitesi (sallanma)',
    'diseti_kanamasi': 'dişeti kanaması', 'agiz_kokusu': 'ağız kokusu (halitozis)',
    'curuk': 'çürük (karies)', 'sislik': 'şişlik/ödem', 'apse': 'apse/iltihap',
    'dis_tasi': 'diş taşı', 'cekim_sonrasi_kanama': 'çekim sonrası kanama',
    'kuru_soket': 'kuru soket/alveolit şüphesi', 'dis_kirilmasi': 'diş kırığı',
    'yara': 'ağız yarası/lezyon', 'tirmalama': 'parafonksiyon (gıcırdatma)',
    'estetik_sikayet': 'estetik şikayet', 'sut_disi_agrisi': 'süt dişi ağrısı',
    'dis_cekim': 'diş çekimi isteği',
}

# Tanı adayı eşlemesi: (ad, gereken belirti kümesi, depo doğrulama sorguları,
# en az kaç belirti eşleşmeli). Her aday depoda DOĞRULANIR — kanıt birimi
# bulunamazsa aday gösterilmez; uydurma yok.
DIAGNOSIS_CANDIDATES: list[tuple[str, set[str], list[str], int]] = [
    ('irreversibl pulpitis',
     {'dis_agrisi', 'gece_agrisi', 'sicak_hassasiyeti'},
     ['irreversibl pulpitis', 'pulpa nekrozu', 'kanal tedavisi'], 2),
    ('reversibl pulpitis',
     {'soguk_hassasiyeti', 'dis_agrisi', 'sizi'},
     ['reversibl pulpitis', 'gedik'], 2),
    ('akut apikal periodontit',
     {'isirma_agrisi', 'sislik', 'dis_agrisi'},
     ['apikal periodontit', 'periapikal', 'apikal abse'], 2),
    ('kronik periodontit',
     {'diseti_kanamasi', 'dis_tasi', 'agiz_kokusu'},
     ['periodontit', 'diş taşı', 'yüzey temizliği', 'küretaj'], 2),
    ('alveolit / kuru soket',
     {'kuru_soket', 'cekim_sonrasi_kanama'},
     ['alveolit', 'kuru soket'], 1),
    ('çekim sonrası kanama',
     {'cekim_sonrasi_kanama'},
     ['çekim sonrası kanama', 'soket', 'hemostaz'], 1),
    ('diş kırığı',
     {'dis_kirilmasi', 'isirma_agrisi'},
     ['diş kırığı', 'kırık', 'restorasyon'], 2),
    ('periapikal abse',
     {'sislik', 'apse', 'mobilite', 'dis_agrisi'},
     ['apikal abse', 'periapikal', 'insizyon', 'drenaj'], 2),
    ('çürüğe bağlı pulpitis',
     {'curuk', 'isirma_agrisi', 'sicak_hassasiyeti', 'soguk_hassasiyeti'},
     ['pulpitis', 'çürük', 'kanal tedavisi'], 2),
    ('mobilite (periodontal/endodontik değerlendirme)',
     {'mobilite'},
     ['mobilite', 'periodontit'], 1),
]

# Belirti kalıpları yüklenirken KATLANIR (sorgu metniyle aynı normalizasyon);
# kısa kalıplar (≤4 harf katlanmış) tam kelime sınırı ister ('aft' → 'tarafta' sızmaz),
# uzun kalıplar ek almış biçimleri de yakalar ('mobilite' → 'mobilitede').
def _compile_patterns(table: dict[str, list[str]]) -> dict[str, list['re.Pattern']]:
    out: dict[str, list[re.Pattern]] = {}
    for key, patterns in table.items():
        compiled = []
        for pat in patterns:
            f = fold_tr(pat)
            if len(f) <= 4:
                compiled.append(re.compile(r'\b' + re.escape(f) + r'\b'))
            else:
                compiled.append(re.compile(r'\b' + re.escape(f)))
        out[key] = compiled
    return out

_SYMPTOM_RES = _compile_patterns(SYMPTOM_PATTERNS)
_SPEAKER_LINE_RE = re.compile(r'^\s*(Hasta|Hekim|Doktor|Diş hekimi|Şahit|Refakatçi)\s*:', re.M)
_AGE_RE = re.compile(r'\b(\d{1,2}|kırk beş|[a-zçğıöşü]{3,10})\s*yaşında\b', re.I)
_NUMBER_AGE_RE = re.compile(r'\b(\d{1,2})\s*yaşında\b', re.I)
_DUR_RE = re.compile(
    r'\b((\d+|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|on beş|yirmi|otuz|kırk)\s*'
    r'(gün|hafta|ay|yıl))\b(dür|dir|dır|dır|dır)?', re.I)
_FIRST_PERSON_RE = re.compile(
    r'\b(dişim|dişimde|ağzım|dişetim|yanağım|çenem|çenemde|kullanıyorum|'
    r'korkuyorum|endişelen|yapıyorum|varım|sızım)\b', re.I)
_PATIENT_THIRD_RE = re.compile(
    r'\b(hastam|vakam|hastamız)\w*|\b(bir hasta|hastanın|hastası|kendisi|şikayeti|'
    r'başvuran hasta|erkek hasta|kadın hasta|hastanem)\b', re.I)
_QUESTION_RE = re.compile(r'\b(nedir|ne demek|nasıl|nelerdir|hangi|neden|kimler|'
                          r'mıdır|midir|anlat|açıkla|özetle|kaç|ne zaman)\b', re.I)
_INFO_SEEK_RE = re.compile(r'\b(bilgi|öğrenmek|merak|sormak|istiyorum)\b', re.I)
_MED_RE = re.compile(r'\b(metformin|insülin|alendronat|bisfosfonat|denosumab|zoledron|warfarin|'
                     r'apiksaban|rivaroksaban|dabigatran|kumadin|aspirin|prednizon|'
                     r'sertralin|ibuprofen|parasetamol|diklofenak|amoksisilin|klindamisin|'
                     r'azitromisin|metronidazol|artikain|lidokain|penisilin)\w*\b', re.I)
# GENEL sınıf adları yalnız KULLANIM fiiliyle med sayılır ('antibiyotik yazılır
# mı?' bir SORU; 'antibiyotik kullanıyorum' bir med beyanıdır).
_MED_CLASS_RE = re.compile(r'\b(antibiyotik|analjezik|antikoagülan|kortizon|sedatif)\w*\b', re.I)
_USAGE_RE = re.compile(r'\b(kullan\w*|alıyorum|alıyor|içiyorum|başlad\w*|reçete\w*|tedavi gör\w*)\b', re.I)
_DOSE_RE = re.compile(r'\b\d+\s*(mg|ml|g|damla|unit|iu)\b', re.I)
_ALLERGY_RE = re.compile(r'\b(alerj(im|isi)|alerjim|tahammülsüzlük)\b', re.I)
_PREGNANT_RE = re.compile(r'\b(hamile|gebe|gebeliğin|emzir)\w*\b', re.I)
_NEG_RE = re.compile(r'\b(yok(tur)?|kullanmıyorum|icmiyorum|değil|'
                     r'hatırlamıyorum|bilmiyorum|geçirilmedi|olmadı)\b', re.I)
_FEAR_RE = re.compile(r'\b(kork\w*|endişe\w*|kayg\w*|bayıl\w*|panik\w*)\b', re.I)
_LOCATION_RE = re.compile(r'\b(üst|alt|sol|sağ)\s*(çene|azı|ön diş|kesici|köpek|'
                          r'arkan|arka diş)\b|\b(\d{1,2})\s*no(?:maru|lu)?\b', re.I)


def _load_signal_table() -> dict:
    try:
        return json.loads(_DATA.read_text(encoding='utf-8')).get('belirtiler', {})
    except (OSError, ValueError):
        return {}


_SIGNALS = _load_signal_table()


@dataclass
class Understanding:
    """Motorun ham girdiden kendi çıkardığı anlama."""
    tip: str = 'bilgi_sorusu'          # SESLI_VAKA | VAKA_ANLATIMI | BILGI_SORUSU
    belirtiler: list[str] = field(default_factory=list)
    belirti_metinleri: list[str] = field(default_factory=list)
    uzmanlik_sinyali: dict[str, float] = field(default_factory=dict)  # belirti verisinden
    sure: str | None = None
    yas: str | None = None
    konum: str | None = None
    ilaclar: list[str] = field(default_factory=list)
    dozlar: list[str] = field(default_factory=list)
    alerji: bool = False
    gebelik: bool = False
    olumsuzlama: bool = False
    korku: bool = False
    konusmacili_transkript: bool = False
    tip_gerekceleri: list[str] = field(default_factory=list)
    tani_adaylari: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            'tip': self.tip,
            'belirtiler': self.belirtiler,
            'belirti_metinleri': self.belirti_metinleri,
            'uzmanlik_sinyali': self.uzmanlik_sinyali,
            'sure': self.sure, 'yas': self.yas, 'konum': self.konum,
            'ilaclar': self.ilaclar, 'dozlar': self.dozlar,
            'alerji': self.alerji, 'gebelik': self.gebelik,
            'olumsuzlama': self.olumsuzlama, 'korku': self.korku,
            'tani_adaylari': self.tani_adaylari,
            'tip_gerekceleri': self.tip_gerekceleri,
        }


def understand(text: str) -> Understanding:
    """HAM METİN → anlama. Motorun kendi ilk adımıdır; dış etiket istemez."""
    raw = text or ''
    folded = fold_tr(raw)
    u = Understanding()
    u.konusmacili_transkript = bool(_SPEAKER_LINE_RE.search(raw))

    # ---- belirti çıkarma (konuşma dili kalıpları, katlanmış eşleşme) -----
    for key, patterns in _SYMPTOM_RES.items():
        for rx in patterns:
            m = rx.search(folded)
            if m:
                u.belirtiler.append(key)
                u.belirti_metinleri.append(m.group(0))
                break
    u.belirtiler = list(dict.fromkeys(u.belirtiler))

    # ---- belirti → uzmanlık sinyali (depo verisinden üretilen tablo) ------
    for key in u.belirtiler:
        weights = (_SIGNALS.get(key) or {}).get('uzmanliklar') or {}
        for spec, w in weights.items():
            if spec == 'literature':
                continue    # PubMed havuzu klinik yönlendirme yapmaz
            u.uzmanlik_sinyali[spec] = round(
                u.uzmanlik_sinyali.get(spec, 0.0) + w, 3)

    # ---- klinik olgular ---------------------------------------------------
    m = _DUR_RE.search(raw)
    u.sure = m.group(1) if m else None
    m = _AGE_RE.search(raw)
    u.yas = (m.group(0) if m else None)
    m = _LOCATION_RE.search(raw)
    u.konum = (m.group(0) if m else None).lower() if m else None
    u.ilaclar = sorted(set(_MED_RE.findall(raw)))
    for m in _MED_CLASS_RE.finditer(raw):
        window = raw[max(0, m.start() - 60):m.end() + 60]
        if _USAGE_RE.search(window):
            u.ilaclar.append(m.group(0).casefold())
    u.ilaclar = sorted(set(u.ilaclar))
    u.dozlar = [x.group(0) for x in _DOSE_RE.finditer(raw)]
    u.alerji = bool(_ALLERGY_RE.search(raw))
    u.gebelik = bool(_PREGNANT_RE.search(raw))
    u.olumsuzlama = bool(_NEG_RE.search(raw))
    u.korku = bool(_FEAR_RE.search(raw))

    # ---- TİP KARARI (motora söylenmez — kendisi anlar) --------------------
    first = bool(_FIRST_PERSON_RE.search(raw))
    third = bool(_PATIENT_THIRD_RE.search(raw))
    has_symptoms = bool(u.belirtiler)
    question_like = bool(_QUESTION_RE.search(raw)) and not third

    if u.konusmacili_transkript and (has_symptoms or _MED_RE.search(raw)):
        u.tip = 'SESLI_VAKA'
        u.tip_gerekceleri.append('konuşmacılı transkript (Hasta:/Hekim:) + klinik içerik')
    elif has_symptoms and first:
        u.tip = 'SESLI_VAKA'
        u.tip_gerekceleri.append('hasta konuşması: 1. tekil şahıs + belirti (%s)'
                                 % ', '.join(u.belirtiler[:3]))
    elif has_symptoms and (third or u.yas):
        u.tip = 'VAKA_ANLATIMI'
        u.tip_gerekceleri.append('vaka anlatımı: %s%s + belirti (%s)'
                                 % (u.yas or '', ' yaş' if u.yas else '',
                                    ', '.join(u.belirtiler[:3])))
    elif has_symptoms and u.sure and question_like:
        u.tip = 'VAKA_ANLATIMI'
        u.tip_gerekceleri.append('süre + belirti + ne yapmalıyım sorusu')
    elif third or (u.yas and u.sure):
        u.tip = 'VAKA_ANLATIMI'
        u.tip_gerekceleri.append('hasta/hastam ifadesi veya yaş+süre örgüsü')
    elif question_like or _INFO_SEEK_RE.search(raw):
        u.tip = 'BILGI_SORUSU'
        u.tip_gerekceleri.append('bilgi sorusu kalıbı (nedir/nasıl/hangi...)')
    else:
        u.tip = 'BILGI_SORUSU'
        u.tip_gerekceleri.append('varsayılan: konu sorusu')

    # ---- tanı adayları (her aday case_flow içinde depoda doğrulanır) ------
    if u.belirtiler:
        sym_set = set(u.belirtiler)
        for name, required, queries, min_hits in DIAGNOSIS_CANDIDATES:
            if len(required & sym_set) >= min_hits:
                u.tani_adaylari.append(name)
    return u


def is_case(und: Understanding) -> bool:
    return und.tip in ('SESLI_VAKA', 'VAKA_ANLATIMI')


if __name__ == '__main__':
    import sys
    for q in sys.argv[1:]:
        res = understand(q)
        print('Q:', q[:80])
        print('  tip:', res.tip, '| belirtiler:', res.belirtiler,
              '| tanı adayları:', res.tani_adaylari[:4])
        print('  sinyal:', dict(sorted(res.uzmanlik_sinyali.items(),
                                       key=lambda kv: -kv[1])[:4]))
