from __future__ import annotations

"""Bitişik bulgu motoru — mevcut 48 motorun çıktıları arasında birlikte-görülme analizi.

Yeni bir model eğitmez veya indirmez. `registry48` stratejileriyle yayınlanan
doğrulanmış bulgular, pipeline'ın helper sinyalleri ve varsa zayıf adaylar
üzerinde, radyoloji pratiğinde birlikte görülme önceliği yüksek bulgu çiftlerini
bulur ve HER YEREL KANIT VARSA hedef bulguyu "bitişik aday" olarak raporlar.

Fail-safe politikası (repo geneliyle aynı, test ile sabitlenmiştir):
- Burada üretilen hiçbir kayıt klinik bulgu değildir: `validation_status`
  her zaman `CANDIDATE_NOT_VALIDATED`, `candidate_only=True`,
  `display_eligible=False`.
- Güven skorları uydurulmaz, eklenmez veya toplanmaz; yalnızca kaynak
  kayıtlarda zaten var olan değerler değiştirilmeden taşınır.
- Yerel kanıt bulunmayan yüksek-öncelik eşleşmeler bulgu adayı değil,
  `izleme_listesi` kaydıdır (klinisyene "izle" notu, görüntüde işaret yok).
- Kaynak bulgu kayıtları asla değiştirilmez.
"""

import math
from dataclasses import dataclass

from vision_service.cv_signals import bbox_distance, bbox_iou
from vision_service.motors.catalog import FINDING_CATALOG

VALID_KAPSAM = {"FDI_AYNI", "FDI_KOMSU", "BOLGE"}
VALID_ONCU = {"YUKSEK", "ORTA"}

# Bitişik aday kanıtı olarak kabul edilen yerel sinyaller.
KANIT_ZAYIF_ADAY = "zayif_aday"
KANIT_YARDIMCI_SINYAL = "yardimci_sinyal"

# Helper sinyalleri hangi canonical hedefleri destekler? (registry48/step1/tvem/
# findings9 normalize katmanlarında kullanılan exact sinyal adları ile aynı.)
YARDIMCI_SINYAL_DESTEK = {
    "BONE_LOSS_GENERIC": frozenset({
        "HORIZONTAL_BONE_LOSS", "VERTICAL_BONE_LOSS", "FURCATION_BONE_LOSS", "PERI_IMPLANT_BONE_LOSS",
    }),
    "MANDIBULAR_CANAL_HELPER": frozenset({"MANDIBULAR_CANAL_PROXIMITY"}),
    "MAXILLARY_SINUS_HELPER": frozenset({"MAXILLARY_SINUS_MUCOSAL_THICKENING", "MAXILLARY_SINUS_OPACIFICATION"}),
    "CYST_HELPER": frozenset({"JAW_RADIOLUCENT_LESION"}),
    "CYSTIC_LESION_CANDIDATE": frozenset({"JAW_RADIOLUCENT_LESION"}),
    "UNSPECIFIED_LESION_HELPER": frozenset({"JAW_RADIOLUCENT_LESION", "JAW_RADIOPAQUE_LESION", "MIXED_DENSITY_JAW_LESION"}),
    "ROOT_RESORPTION_GENERIC": frozenset({"EXTERNAL_ROOT_RESORPTION", "INTERNAL_ROOT_RESORPTION"}),
    "PRIMARY_TOOTH_HELPER": frozenset({"RETAINED_PRIMARY_TOOTH"}),
    "TOOTH_GERM_HELPER": frozenset({"UNERUPTED_TOOTH"}),
    "APICAL_LESION_CANDIDATE": frozenset({"PERIAPICAL_RADIOLUCENCY"}),
    "FURCATION_LESION_CANDIDATE": frozenset({"FURCATION_BONE_LOSS"}),
    "WISDOM_TOOTH_PRESENT": frozenset({"IMPACTED_THIRD_MOLAR"}),
}


@dataclass(frozen=True)
class BitisikKural:
    kaynak: str
    hedef: str
    kapsam: str   # FDI_AYNI | FDI_KOMSU | BOLGE (aynı kadranda/çene bölgesi)
    oncu: str     # YUKSEK | ORTA birlikte-görülme önceliği (sayısal oran iddiası değildir)
    iliski_tr: str


def _r(kaynak: str, hedef: str, kapsam: str, oncu: str, iliski_tr: str) -> BitisikKural:
    return BitisikKural(kaynak, hedef, kapsam, oncu, iliski_tr)


# Birlikte-görülme önceliği tablosu. Her kural standart radyoloji pratiğindeki
# birlikte-görülme bilgisini özetler; bu bilgi bir "öncelik sınıfı"dır ve
# doğrulanmış bir istatistiksel oran iddiası değildir. Gözlenen oranlar yalnız
# kendi vaka verisinden `vaka_eslesme_ekle` ile hesaplanır.
BITISIK_ONCU_TABLOSU: tuple[BitisikKural, ...] = (
    # MOTOR 1 — TOOTH / FDI
    _r("MISSING_TOOTH", "PONTIC", "FDI_KOMSU", "YUKSEK", "Eksik diş boşluğu köprü ile restore edilir; komşu bölgede pontik aranır."),
    _r("MISSING_TOOTH", "BRIDGE", "FDI_KOMSU", "YUKSEK", "Eksik diş komşu köprü gövdesine bağlanır; ayak kronları komşu dişlerdedir."),
    _r("MISSING_TOOTH", "IMPLANT", "FDI_KOMSU", "ORTA", "Boşluk implante de restore edilmiş olabilir; komşu dişte implant aranır."),
    _r("MISSING_TOOTH", "RETAINED_PRIMARY_TOOTH", "BOLGE", "ORTA", "Kalıcı diş eksikliğinde süt dişi ağızda kalabilir."),
    _r("SUPERNUMERARY_TOOTH", "UNERUPTED_TOOTH", "BOLGE", "ORTA", "Süpernümerer diş komşu kalıcı dişin sürmesini engelleyebilir."),
    _r("SUPERNUMERARY_TOOTH", "IMPACTED_TOOTH", "BOLGE", "ORTA", "Fazla diş komşu dişin gömülü kalmasıyla birlikte görülür."),
    _r("RETAINED_PRIMARY_TOOTH", "UNERUPTED_TOOTH", "FDI_AYNI", "YUKSEK", "Süt dişi altında sürmemiş kalıcı diş gizli olabilir; aynı FDI kontrol edilir."),
    _r("RETAINED_PRIMARY_TOOTH", "IMPACTED_TOOTH", "FDI_AYNI", "YUKSEK", "Persistan süt dişi altında gömülü kalıcı diş birlikte aranır."),
    _r("UNERUPTED_TOOTH", "RETAINED_PRIMARY_TOOTH", "FDI_AYNI", "YUKSEK", "Sürmemiş kalıcı dişin üzerinde süt dişi korunmuş olabilir."),
    _r("UNERUPTED_TOOTH", "IMPACTED_TOOTH", "BOLGE", "ORTA", "Sürme gecikmesi bölgesinde gömülü diş paterni kontrol edilir."),
    _r("IMPACTED_TOOTH", "IMPACTED_THIRD_MOLAR", "BOLGE", "YUKSEK", "Gömülü diş 20 yaş dişi anatomisinde ise sınıflama daraltılır; bölgede molar aranır."),
    _r("IMPACTED_TOOTH", "JAW_RADIOLUCENT_LESION", "BOLGE", "ORTA", "Gömülü diş çevresinde foliküler genişleme (radyolüsent alan) kontrol edilir."),
    _r("IMPACTED_THIRD_MOLAR", "MANDIBULAR_CANAL_PROXIMITY", "BOLGE", "YUKSEK", "Mandibula posterior gömülü 20 yaş dişinde kanal komşuluğu birlikte değerlendirilir."),
    _r("IMPACTED_THIRD_MOLAR", "JAW_RADIOLUCENT_LESION", "BOLGE", "ORTA", "Gömülü molar çevresinde foliküler radyolüsent alan kontrol edilir."),
    _r("RESIDUAL_ROOT", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "Rezidüel kök ucunda apikal radyolüsent alan birlikte aranır."),
    _r("RESIDUAL_ROOT", "CARIES", "FDI_KOMSU", "ORTA", "Rezidüel kök komşuluğundaki dişlerde çürük birlikte kontrol edilir."),
    # MOTOR 2 — RESTORATIVE / ENDO
    _r("FILLING", "RECURRENT_CARIES", "FDI_AYNI", "YUKSEK", "Dolgu kenarında sekonder çürük şüphesi aynı dişte aranır."),
    _r("FILLING", "CARIES", "FDI_KOMSU", "ORTA", "Dolgunun komşu kontak yüzeylerinde çürük birlikte kontrol edilir."),
    _r("FILLING", "ROOT_CANAL_TREATED", "FDI_AYNI", "ORTA", "Derin dolgu altında kanal tedavisi birlikte görülebilir."),
    _r("CROWN", "RECURRENT_CARIES", "FDI_AYNI", "YUKSEK", "Kron kenarında sekonder çürük şüphesi aynı dişte aranır."),
    _r("CROWN", "ROOT_CANAL_TREATED", "FDI_AYNI", "YUKSEK", "Kron altında kanal tedavili diş birlikte görülür."),
    _r("CROWN", "CARIES", "FDI_KOMSU", "ORTA", "Kronlu dişin komşu kontak yüzeylerinde çürük kontrol edilir."),
    _r("INLAY_ONLAY", "RECURRENT_CARIES", "FDI_AYNI", "ORTA", "İnley/onley kenarlarında sekonder çürük kontrol edilir."),
    _r("INLAY_ONLAY", "CARIES", "FDI_KOMSU", "ORTA", "İnley/onley komşuluğundaki kontak yüzeylerinde çürük aranır."),
    _r("BRIDGE", "PONTIC", "FDI_KOMSU", "YUKSEK", "Köprü gövdesi arasında pontik birlikte görülür."),
    _r("BRIDGE", "CROWN", "FDI_KOMSU", "YUKSEK", "Köprü ayakları komşu dişlerde kron olarak görünür."),
    _r("BRIDGE", "RECURRENT_CARIES", "FDI_KOMSU", "ORTA", "Köprü ayak kronlarının kenarlarında sekonder çürük kontrol edilir."),
    _r("PONTIC", "BRIDGE", "FDI_KOMSU", "YUKSEK", "Pontik, komşu köprü gövdesi/ayaklarıyla birlikte değerlendirilir."),
    _r("PONTIC", "MISSING_TOOTH", "BOLGE", "ORTA", "Pontik bölgesi altında eksik diş boşluğu birlikte anılır."),
    _r("IMPLANT", "IMPLANT_SUPPORTED_CROWN", "FDI_AYNI", "YUKSEK", "Implant üstü kron aynı dişte birlikte aranır."),
    _r("IMPLANT", "PERI_IMPLANT_BONE_LOSS", "FDI_AYNI", "YUKSEK", "Implant boyun bölgesinde kemik kaybı şüphesi aynı dişte kontrol edilir."),
    _r("IMPLANT_SUPPORTED_CROWN", "IMPLANT", "FDI_AYNI", "YUKSEK", "İmplant üstü kronun altında implant gövdesi aynı dişte aranır."),
    _r("IMPLANT_SUPPORTED_CROWN", "PERI_IMPLANT_BONE_LOSS", "FDI_AYNI", "ORTA", "İmplant üstü kron bölgesinde peri-implant kemik kaybı kontrol edilir."),
    _r("ROOT_CANAL_TREATED", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "Kanal tedavili dişte apikal radyolüsent alan aynı kök ucunda aranır."),
    _r("ROOT_CANAL_TREATED", "CROWN", "FDI_AYNI", "YUKSEK", "Kanal tedavili diş çoğunlukla kron ile restore edilmiştir."),
    _r("ROOT_CANAL_TREATED", "UNDERFILLED_ROOT_CANAL", "FDI_AYNI", "ORTA", "Kanal dolgusunun apikale ulaşmaması şüphesi aynı kökte kontrol edilir."),
    _r("ROOT_CANAL_TREATED", "OVERFILLED_ROOT_CANAL", "FDI_AYNI", "ORTA", "Kanal dolgusunun apikali aşma şüphesi aynı kökte kontrol edilir."),
    _r("ROOT_CANAL_TREATED", "ENDO_POST", "FDI_AYNI", "ORTA", "Kanal içinde post varlığı aynı kökte kontrol edilir."),
    _r("ENDO_POST", "ROOT_CANAL_TREATED", "FDI_AYNI", "YUKSEK", "Post aynı kökte kanal tedavisiyle birlikte görülür."),
    _r("ENDO_POST", "CROWN", "FDI_AYNI", "ORTA", "Post üstü koronal restorasyon (kron) aynı dişte aranır."),
    _r("ENDO_POST", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Post'lu kök ucunda apikal radyolüsent alan kontrol edilir."),
    _r("UNDERFILLED_ROOT_CANAL", "ROOT_CANAL_TREATED", "FDI_AYNI", "YUKSEK", "Kısa kanal dolgusu şüphesi kanal tedavili diş kaydıyla birlikte anılır."),
    _r("UNDERFILLED_ROOT_CANAL", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "Kısa dolgunun ucunda apikal lezyon şüphesi aynı kök ucunda aranır."),
    _r("OVERFILLED_ROOT_CANAL", "ROOT_CANAL_TREATED", "FDI_AYNI", "YUKSEK", "Taşkın kanal dolgusu şüphesi kanal tedavili diş kaydıyla birlikte anılır."),
    _r("OVERFILLED_ROOT_CANAL", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Taşkın dolgu çevresinde apikal radyolüsent alan kontrol edilir."),
    _r("BROKEN_ENDO_INSTRUMENT", "ROOT_CANAL_TREATED", "FDI_AYNI", "YUKSEK", "Kırık alet şüphesi kanal tedavili diş kaydıyla birlikte anılır."),
    _r("BROKEN_ENDO_INSTRUMENT", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Kırık alet bölgesinde apikal radyolüsent alan kontrol edilir."),
    _r("APICAL_SURGERY", "ROOT_CANAL_TREATED", "FDI_AYNI", "YUKSEK", "Apikal cerrahi bulgusu kanal tedavili dişle birlikte görülür."),
    _r("APICAL_SURGERY", "PERIAPICAL_RADIOPACITY", "FDI_AYNI", "YUKSEK", "Retrograd dolgu/apikal opasite aynı kök ucunda birlikte aranır."),
    # MOTOR 3 — PATHOLOGY
    _r("CARIES", "DEEP_CARIES", "FDI_AYNI", "YUKSEK", "Aynı dişte çürüğün pulpaya doğru derinleşmesi kontrol edilir."),
    _r("CARIES", "RECURRENT_CARIES", "FDI_AYNI", "ORTA", "Çürük mevcut dolgu kenarında sekonder lezyonla birlikte görülebilir."),
    _r("CARIES", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "İlerlemiş çürükte apikal komplikasyon aynı kök ucunda kontrol edilir."),
    _r("CARIES", "CALCULUS", "FDI_KOMSU", "ORTA", "Çürük aktif komşulukta radyografik diş taşı birlikte görülür."),
    _r("DEEP_CARIES", "CARIES", "FDI_AYNI", "YUKSEK", "Derin çürük aynı dişte başlangıç çürüğü alanıyla birlikte raporlanır."),
    _r("DEEP_CARIES", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "Pulpaya yakın derin çürükte apikal tutulum aynı kök ucunda aranır."),
    _r("RECURRENT_CARIES", "FILLING", "FDI_AYNI", "YUKSEK", "Sekonder çürük mevcut dolgu kenarında birlikte görülür."),
    _r("RECURRENT_CARIES", "CROWN", "FDI_AYNI", "ORTA", "Sekonder çürük kron kenarında birlikte görülebilir."),
    _r("RECURRENT_CARIES", "CARIES", "FDI_AYNI", "ORTA", "Sekonder çürük aynı dişte başka çürük alanıyla birlikte görülebilir."),
    _r("PERIAPICAL_RADIOLUCENCY", "LOSS_OF_LAMINA_DURA", "FDI_AYNI", "YUKSEK", "Apikal radyolüsenside lamina dura bütünlük kaybı aynı kök ucunda aranır."),
    _r("PERIAPICAL_RADIOLUCENCY", "WIDENED_PDL", "FDI_AYNI", "YUKSEK", "Apikal radyolüsenside PDL genişlemesi aynı kökte birlikte kontrol edilir."),
    _r("PERIAPICAL_RADIOLUCENCY", "CONDENSING_OSTEITIS_PATTERN", "FDI_AYNI", "ORTA", "Uyaran kaynaklı kondanse kemik paterni aynı kök ucunda kontrol edilir."),
    _r("PERIAPICAL_RADIOLUCENCY", "CARIES", "FDI_AYNI", "ORTA", "Apikal radyolüsensinin kaynak çürük alanı aynı dişte kontrol edilir."),
    _r("PERIAPICAL_RADIOLUCENCY", "ROOT_CANAL_TREATED", "FDI_AYNI", "ORTA", "Apikal radyolüsent alan kanal tedavili dişle birlikte görülebilir."),
    _r("PERIAPICAL_RADIOPACITY", "CONDENSING_OSTEITIS_PATTERN", "FDI_AYNI", "YUKSEK", "Apikal radyoopasite kondanse kemik paterniyle birlikte değerlendirilir."),
    _r("PERIAPICAL_RADIOPACITY", "APICAL_SURGERY", "FDI_AYNI", "ORTA", "Retrograd dolgu/apikal cerrahi materyali aynı kök ucunda kontrol edilir."),
    _r("PERIAPICAL_RADIOPACITY", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Mikst apikal patern aynı kök ucunda birlikte kontrol edilir."),
    _r("WIDENED_PDL", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "PDL genişlemesi apikal radyolüsent alanla birlikte değerlendirilir."),
    _r("WIDENED_PDL", "LOSS_OF_LAMINA_DURA", "FDI_AYNI", "ORTA", "PDL genişlemesinde lamina dura kaybı aynı kökte kontrol edilir."),
    _r("LOSS_OF_LAMINA_DURA", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "Lamina dura kaybı apikal radyolüsent alanla birlikte değerlendirilir."),
    _r("LOSS_OF_LAMINA_DURA", "WIDENED_PDL", "FDI_AYNI", "ORTA", "Lamina dura kaybında PDL genişlemesi aynı kökte kontrol edilir."),
    _r("CONDENSING_OSTEITIS_PATTERN", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "YUKSEK", "Kondanse patern genellikle apikal radyolüsent kaynağıyla birlikte görülür."),
    _r("CONDENSING_OSTEITIS_PATTERN", "CARIES", "FDI_AYNI", "ORTA", "Kondanse paternin uyaran çürük kaynağı aynı dişte kontrol edilir."),
    _r("EXTERNAL_ROOT_RESORPTION", "INTERNAL_ROOT_RESORPTION", "BOLGE", "ORTA", "Rezorpsiyon paternleri bölgede birlikte ayrıştırılır."),
    _r("EXTERNAL_ROOT_RESORPTION", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Rezorpsiyon bölgesinde apikal radyolüsent alan kontrol edilir."),
    _r("EXTERNAL_ROOT_RESORPTION", "ORTHODONTIC_APPLIANCE", "BOLGE", "ORTA", "Ortodontik tedavi öyküsü rezorpsiyon şüphesiyle birlikte anılır."),
    _r("INTERNAL_ROOT_RESORPTION", "EXTERNAL_ROOT_RESORPTION", "BOLGE", "ORTA", "Rezorpsiyon paternleri bölgede birlikte ayrıştırılır."),
    _r("INTERNAL_ROOT_RESORPTION", "ROOT_CANAL_TREATED", "FDI_AYNI", "ORTA", "İnternal rezorpsiyon kanal tedavili dişte birlikte görülebilir."),
    _r("ROOT_DILACERATION", "IMPACTED_TOOTH", "BOLGE", "ORTA", "Dilasere kök gömülü kalma ile birlikte görülebilir."),
    _r("ROOT_DILACERATION", "EXTERNAL_ROOT_RESORPTION", "BOLGE", "ORTA", "Kökmorfoloji anomalileri bölgede birlikte kontrol edilir."),
    _r("TOOTH_FRACTURE", "ROOT_FRACTURE", "FDI_AYNI", "ORTA", "Kron kırığında kök kırığı şüphesi aynı dişte kontrol edilir."),
    _r("TOOTH_FRACTURE", "CARIES", "FDI_AYNI", "ORTA", "Kırık dişte çürük kaynaklı yapı zayıflığı kontrol edilir."),
    _r("TOOTH_FRACTURE", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Kırık dişte apikal komplikasyon aynı kök ucunda kontrol edilir."),
    _r("ROOT_FRACTURE", "TOOTH_FRACTURE", "FDI_AYNI", "YUKSEK", "Kök kırığı kron kırığı bulgusuyla aynı dişte birlikte değerlendirilir."),
    _r("ROOT_FRACTURE", "PERIAPICAL_RADIOLUCENCY", "FDI_AYNI", "ORTA", "Kök kırığı hattında apikal radyolüsent alan kontrol edilir."),
    _r("JAW_RADIOLUCENT_LESION", "MIXED_DENSITY_JAW_LESION", "BOLGE", "ORTA", "Lezyon içi dansite değişimi mikst patern açısından kontrol edilir."),
    _r("JAW_RADIOLUCENT_LESION", "IMPACTED_TOOTH", "BOLGE", "ORTA", "Radyolüsent lezyon gömülü dişle ilişkili olabilir."),
    _r("JAW_RADIOPAQUE_LESION", "MIXED_DENSITY_JAW_LESION", "BOLGE", "ORTA", "Lezyon çevresi radyolüsent bileşen açısından kontrol edilir."),
    _r("MIXED_DENSITY_JAW_LESION", "JAW_RADIOLUCENT_LESION", "BOLGE", "YUKSEK", "Mikst lezyon radyolüsent bileşeniyle birlikte raporlanır."),
    _r("MIXED_DENSITY_JAW_LESION", "JAW_RADIOPAQUE_LESION", "BOLGE", "YUKSEK", "Mikst lezyon radyoopak bileşeniyle birlikte raporlanır."),
    # MOTOR 4 — PERIODONTAL
    _r("HORIZONTAL_BONE_LOSS", "CALCULUS", "BOLGE", "YUKSEK", "Horizontal kemik kaybı radyografik diş taşıyla birlikte görülür."),
    _r("HORIZONTAL_BONE_LOSS", "VERTICAL_BONE_LOSS", "BOLGE", "ORTA", "Genel kayıp üzerinde lokal dikey defekt birlikte kontrol edilir."),
    _r("HORIZONTAL_BONE_LOSS", "FURCATION_BONE_LOSS", "BOLGE", "ORTA", "Azı bölgelerinde furkasyon tutulumu birlikte kontrol edilir."),
    _r("HORIZONTAL_BONE_LOSS", "MISSING_TOOTH", "BOLGE", "ORTA", "İleri periodontal kayıpta eksik dişler birlikte görülür."),
    _r("VERTICAL_BONE_LOSS", "HORIZONTAL_BONE_LOSS", "BOLGE", "YUKSEK", "Dikey defekt genellikle genel horizontal kayıp üzerine gelir."),
    _r("VERTICAL_BONE_LOSS", "FURCATION_BONE_LOSS", "BOLGE", "ORTA", "Azı bölgesi dikey defekt furkasyon tutulumuyla birlikte kontrol edilir."),
    _r("VERTICAL_BONE_LOSS", "CALCULUS", "BOLGE", "ORTA", "Dikey defekt bölgesinde radyografik diş taşı kontrol edilir."),
    _r("FURCATION_BONE_LOSS", "VERTICAL_BONE_LOSS", "BOLGE", "YUKSEK", "Furkasyon tutulumu dikey defekt paterniyle birlikte görülür."),
    _r("FURCATION_BONE_LOSS", "HORIZONTAL_BONE_LOSS", "BOLGE", "YUKSEK", "Furkasyon tutulumu genel horizontal kayıpla birlikte görülür."),
    _r("CALCULUS", "HORIZONTAL_BONE_LOSS", "BOLGE", "YUKSEK", "Radyografik diş taşı horizontal kemik kaybıyla birlikte görülür."),
    _r("CALCULUS", "VERTICAL_BONE_LOSS", "BOLGE", "ORTA", "Diş taşı komşuluğunda lokal dikey defekt kontrol edilir."),
    _r("CALCULUS", "CARIES", "FDI_KOMSU", "ORTA", "Diş taşı birikimi kontak yüzeylerinde çürük riskiyle birlikte görülür."),
    _r("PERI_IMPLANT_BONE_LOSS", "IMPLANT", "FDI_AYNI", "YUKSEK", "Peri-implant kayıp implant gövdesiyle aynı dişte birlikte anılır."),
    _r("PERI_IMPLANT_BONE_LOSS", "IMPLANT_SUPPORTED_CROWN", "FDI_AYNI", "YUKSEK", "Peri-implant kayıp implant üstü kronla birlikte anılır."),
    # MOTOR 5 — ANATOMY / EXTRA
    _r("MAXILLARY_SINUS_MUCOSAL_THICKENING", "MAXILLARY_SINUS_OPACIFICATION", "BOLGE", "ORTA", "Sinüs mukozal kalınlaşma opasifikasyonla birlikte değerlendirilir."),
    _r("MAXILLARY_SINUS_MUCOSAL_THICKENING", "PERIAPICAL_RADIOLUCENCY", "BOLGE", "ORTA", "Maksilla posterior apikal lezyon-sinüs komşuluğu birlikte kontrol edilir."),
    _r("MAXILLARY_SINUS_OPACIFICATION", "MAXILLARY_SINUS_MUCOSAL_THICKENING", "BOLGE", "YUKSEK", "Sinüs opasifikasyonu mukozal kalınlaşma paterniyle birlikte değerlendirilir."),
    _r("MANDIBULAR_CANAL_PROXIMITY", "IMPACTED_THIRD_MOLAR", "BOLGE", "YUKSEK", "Kanal komşuluğu en sık gömülü 20 yaş dişiyle birlikte görülür."),
    _r("MANDIBULAR_CANAL_PROXIMITY", "IMPACTED_TOOTH", "BOLGE", "ORTA", "Kanal komşuluğu bölgede gömülü diş paterniyle birlikte kontrol edilir."),
    _r("CONDYLAR_FLATTENING", "CONDYLAR_EROSION", "BOLGE", "ORTA", "Kondil morfoloji bulguları birlikte ayrıştırılır."),
    _r("CONDYLAR_FLATTENING", "CONDYLAR_ASYMMETRY", "BOLGE", "ORTA", "Düzleşme karşı kondille asimetriyle birlikte kontrol edilir."),
    _r("CONDYLAR_EROSION", "CONDYLAR_FLATTENING", "BOLGE", "YUKSEK", "Kondil erozyonu düzleşme bulgusuyla birlikte değerlendirilir."),
    _r("CONDYLAR_EROSION", "CONDYLAR_ASYMMETRY", "BOLGE", "ORTA", "Erozyon kontralateral kondil farkıyla birlikte kontrol edilir."),
    _r("CONDYLAR_ASYMMETRY", "CONDYLAR_FLATTENING", "BOLGE", "ORTA", "Asimetri kondil düzleşmesiyle birlikte değerlendirilir."),
    _r("CONDYLAR_ASYMMETRY", "CONDYLAR_EROSION", "BOLGE", "ORTA", "Asimetri kondil erozyonuyla birlikte değerlendirilir."),
    _r("ORTHODONTIC_APPLIANCE", "EXTERNAL_ROOT_RESORPTION", "BOLGE", "ORTA", "Ortodontik aparey kök rezorpsiyon şüphesiyle birlikte kontrol edilir."),
    _r("ORTHODONTIC_APPLIANCE", "CARIES", "BOLGE", "ORTA", "Aparey çevresinde plak tutulumu ve çürük birlikte kontrol edilir."),
)

_BITISIK_TABLOSU: dict[str, tuple[BitisikKural, ...]] = {}
for _rule in BITISIK_ONCU_TABLOSU:
    _BITISIK_TABLOSU.setdefault(_rule.kaynak, ())
    _BITISIK_TABLOSU[_rule.kaynak] = _BITISIK_TABLOSU[_rule.kaynak] + (_rule,)

# Tablo bütünlüğü: registry48 tarzı import-zamanı doğrulama.
assert set(_BITISIK_TABLOSU) == set(FINDING_CATALOG), "Bitişik tablo 48/48 kaynak bulguyu kapsamalıdır"
for _rule in BITISIK_ONCU_TABLOSU:
    assert _rule.kaynak in FINDING_CATALOG and _rule.hedef in FINDING_CATALOG, _rule
    assert _rule.kaynak != _rule.hedef, _rule
    assert _rule.kapsam in VALID_KAPSAM and _rule.oncu in VALID_ONCU, _rule
    assert _rule.iliski_tr, _rule


def komsu_fdi(fdi: int) -> list[int]:
    """FDI komşuları: aynı kadranda pozisyon ±1. Geçersiz FDI için boş liste."""
    try:
        deger = int(fdi)
    except (TypeError, ValueError):
        return []
    q, p = divmod(deger, 10)
    if q not in {1, 2, 3, 4} or not 1 <= p <= 8:
        return []
    out = []
    for delta in (-1, 1):
        komsu = p + delta
        if 1 <= komsu <= 8:
            out.append(q * 10 + komsu)
    return out


def _quadrant(fdi) -> str | None:
    try:
        deger = int(fdi)
    except (TypeError, ValueError):
        return None
    if deger in range(11, 19) or deger in range(21, 29):
        return "UST_" + ("SAG" if deger in range(11, 19) else "SOL")
    if deger in range(31, 39) or deger in range(41, 49):
        return "ALT_" + ("SOL" if deger in range(31, 39) else "SAG")
    return None


def _kapsam_fdiler(kapsam: str, fdi) -> set[str]:
    hedef = komsu_fdi(fdi) if kapsam == "FDI_KOMSU" else []
    if kapsam == "FDI_AYNI":
        return {str(int(fdi))} if fdi is not None and str(int(fdi)).isdigit() else set()
    if kapsam == "FDI_KOMSU":
        return {str(f) for f in hedef}
    q = _quadrant(fdi)
    return {q} if q else set()


def _bbox_merkez(bbox) -> tuple[float, float] | None:
    if not bbox or len(bbox) != 4:
        return None
    try:
        x1, y1, x2, y2 = (float(v) for v in bbox)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
        return None
    return (x1 + x2) / 2.0, (y1 + y2) / 2.0


def _kayit_fdi(kayit: dict) -> str | None:
    deger = kayit.get("fdi")
    try:
        n = int(deger)
    except (TypeError, ValueError):
        return None
    return str(n) if 11 <= n <= 48 and divmod(n, 10)[0] in {1, 2, 3, 4} else None


def _kapsamda_mi(fdi_str: str | None, kapsam_fdiler: set[str]) -> bool:
    """FDI kaydı kapsamın içinde mi? BOLGE kapsamı kadrana göre eşleşir."""
    if not kapsam_fdiler or fdi_str is None:
        return False
    if fdi_str in kapsam_fdiler:
        return True
    try:
        q = _quadrant(int(fdi_str))
    except (TypeError, ValueError):
        return False
    return q is not None and q in kapsam_fdiler


def _kanit_ara(hedef: str, kapsam_fdiler: set[str], *, zayif_adaylar, yardimci_sinyaller, disler) -> list[dict]:
    kanitlar: list[dict] = []
    for aday in zayif_adaylar or []:
        if str(aday.get("finding_code") or "").upper() != hedef:
            continue
        aday_fdi = _kayit_fdi(aday)
        if _kapsamda_mi(aday_fdi, kapsam_fdiler):
            kanitlar.append({"tur": KANIT_ZAYIF_ADAY, "motor": aday.get("motor"), "confidence": aday.get("confidence"), "bbox": aday.get("bbox"), "fdi": aday_fdi})
    for sinyal in yardimci_sinyaller or []:
        sinyal_ad = str(sinyal.get("signal") or "").upper()
        if sinyal_ad not in YARDIMCI_SINYAL_DESTEK or hedef not in YARDIMCI_SINYAL_DESTEK[sinyal_ad]:
            continue
        sinyal_fdi = _kayit_fdi(sinyal)
        if _kapsamda_mi(sinyal_fdi, kapsam_fdiler):
            kanitlar.append({"tur": KANIT_YARDIMCI_SINYAL, "motor": sinyal.get("motor"), "confidence": sinyal.get("confidence"), "bbox": sinyal.get("bbox"), "fdi": sinyal_fdi, "signal": sinyal_ad})
    # Kapsam yalnız kadranda (BOLGE) ise ve kayıt FDI'sizse, diş kutusu üstünden
    # kadrana düşen yardımcı sinyal kabul edilmez: FDI'siz kanıt tahmin edilmez.
    return kanitlar


def bitisik_bulgu_analizi(
    *,
    bulgular: list[dict],
    disler: list[dict] | None = None,
    zayif_adaylar: list[dict] | None = None,
    yardimci_sinyaller: list[dict] | None = None,
    eslesme_istatistigi: dict | None = None,
) -> dict:
    """Yayınlanmış bulgular için bitişik hedefleri yerel kanıtla değerlendirir.

    Döndürülen kayıtlar:
    - `bitisik_adaylari`: yerel kanıtlı hedefler (candidate_only, display_eligible=False)
    - `izleme_listesi`: yerel kanıtsız YUKSEK-öncelik hedefler (bulgu değildir)
    - `eslesme_raporu`: kaynak bulgu başına kural → durum özeti
    """
    adaylar: list[dict] = []
    izleme: list[dict] = []
    rapor: list[dict] = []
    goren_kaynaklar: set[tuple[str, str]] = set()

    for kaynak in bulgular:
        kaynak_kod = str(kaynak.get("finding_code") or "").upper()
        if kaynak_kod not in _BITISIK_TABLOSU:
            continue
        kaynak_fdi = _kayit_fdi(kaynak)
        satirlar = []
        for kural in _BITISIK_TABLOSU[kaynak_kod]:
            kapsam_fdiler = _kapsam_fdiler(kural.kapsam, kaynak_fdi)
            kanitlar = _kanit_ara(
                kural.hedef, kapsam_fdiler,
                zayif_adaylar=zayif_adaylar, yardimci_sinyaller=yardimci_sinyaller,
                disler=disler,
            )
            gozlenen = gozlenen_eslesme(eslesme_istatistigi, kural.kaynak, kural.hedef) if eslesme_istatistigi else None
            if kanitlar:
                hedef_fdi = kanitlar[0].get("fdi") or (sorted([f for f in kapsam_fdiler if f.isdigit()])[0] if any(f.isdigit() for f in kapsam_fdiler) else None)
                adaylar.append({
                    "motor": "bitisik_motoru",
                    "kaynak_bulgu": kural.kaynak,
                    "kaynak_fdi": kaynak_fdi,
                    "hedef_bulgu": kural.hedef,
                    "hedef_label": FINDING_CATALOG[kural.hedef][0],
                    "hedef_fdi": hedef_fdi,
                    "kapsam": kural.kapsam,
                    "oncu": kural.oncu,
                    "iliski_tr": kural.iliski_tr,
                    "kanit": kanitlar,
                    "gozlenen_eslesme": gozlenen,
                    "validation_status": "CANDIDATE_NOT_VALIDATED",
                    "candidate_only": True,
                    "display_eligible": False,
                })
                satirlar.append({"hedef": kural.hedef, "durum": "kanitli_aday", "kanit_sayisi": len(kanitlar)})
                goren_kaynaklar.add((kaynak_kod, kural.hedef))
            elif kural.oncu == "YUKSEK":
                izleme.append({
                    "motor": "bitisik_motoru",
                    "kaynak_bulgu": kural.kaynak,
                    "kaynak_fdi": kaynak_fdi,
                    "hedef_bulgu": kural.hedef,
                    "hedef_label": FINDING_CATALOG[kural.hedef][0],
                    "kapsam": kural.kapsam,
                    "oncu": kural.oncu,
                    "iliski_tr": kural.iliski_tr,
                    "aciklama": "Yerel kanıt bulunamadı; izleme listesi kaydıdır, bulgu değildir.",
                    "gozlenen_eslesme": gozlenen,
                })
                satirlar.append({"hedef": kural.hedef, "durum": "izleme", "kanit_sayisi": 0})
            else:
                satirlar.append({"hedef": kural.hedef, "durum": "kanitsiz_orta_oncu", "kanit_sayisi": 0})
        rapor.append({
            "kaynak_bulgu": kaynak_kod,
            "kaynak_fdi": kaynak_fdi,
            "kaynak_confidence": kaynak.get("confidence"),
            "kural_sayisi": len(satirlar),
            "satirlar": satirlar,
        })

    # Aynı (hedef, hedef_fdi) birden çok kaynak bulgudan gelebilir: kanıt
    # kaynakları korunarak tek kayıtta birleştirilir.
    teklesmis: dict[tuple, dict] = {}
    for aday in adaylar:
        anahtar = (aday["hedef_bulgu"], str(aday.get("hedef_fdi")))
        mevcut = teklesmis.get(anahtar)
        if mevcut is None:
            teklesmis[anahtar] = aday
            continue
        mevcut["kanit"].extend(aday["kanit"])
        mevcut.setdefault("kaynak_bulgu_listesi", [mevcut["kaynak_bulgu"]]).append(aday["kaynak_bulgu"])

    return {
        "motor": "bitisik_motoru",
        "bitisik_adaylari": list(teklesmis.values()),
        "izleme_listesi": izleme,
        "eslesme_raporu": rapor,
        "istatistik_bagli": bool(eslesme_istatistigi),
    }


# ---------------------------------------------------------------------------
# Kendi vaka verisinden gözlenen birlikte-görülme istatistiği. Sayısal oranlar
# yalnız buradan gelir; tablodaki YUKSEK/ORTA sınıfları öncelik etiketidir,
# oran iddiası değildir.
# ---------------------------------------------------------------------------

def bos_eslesme_istatistigi() -> dict:
    return {"vakalar": 0, "eslesme": {}}


def vaka_eslesme_ekle(istatistik: dict, bulgular: list[dict]) -> None:
    """Bir vakanın yayınlanmış bulgularını istatistiğe işler (yerinde güncelleme).

    Kapsam doğrulaması tablodaki `kapsam` alanına göre yapılır: FDI_AYNI için
    hedef aynı FDI'de, FDI_KOMSU için komşu FDI'de, BOLGE için aynı kadranda
    bulunmalıdır.
    """
    if not isinstance(istatistik, dict) or "eslesme" not in istatistik:
        raise ValueError("Geçersiz istatistik havuzu")
    eslesme: dict[str, dict] = istatistik["eslesme"]
    istatistik["vakalar"] = int(istatistik.get("vakalar", 0)) + 1
    kod_fdi: list[tuple[str, str]] = []
    for bulgu in bulgular or []:
        kod = str(bulgu.get("finding_code") or "").upper()
        if kod not in FINDING_CATALOG:
            continue
        fdi = _kayit_fdi(bulgu)
        if fdi is not None:
            kod_fdi.append((kod, fdi))
    kodlar = {kod for kod, _ in kod_fdi}
    for kaynak, kurallar in _BITISIK_TABLOSU.items():
        if kaynak not in kodlar:
            continue
        kaynak_fdiler = [fdi for kod, fdi in kod_fdi if kod == kaynak]
        for kural in kurallar:
            # Payda: kaynak bulgunun görüldüğü her vaka sayılır (hedef varlığından bağımsız).
            anahtar = f"{kaynak}->{kural.hedef}"
            hucre = eslesme.setdefault(anahtar, {"toplam": 0, "birlikte": 0})
            hucre["toplam"] = int(hucre.get("toplam", 0)) + 1
            if kural.hedef not in kodlar:
                continue
            hedef_fdiler = [fdi for kod, fdi in kod_fdi if kod == kural.hedef]
            yer = False
            if kural.kapsam == "FDI_AYNI":
                yer = bool(set(kaynak_fdiler) & set(hedef_fdiler))
            elif kural.kapsam == "FDI_KOMSU":
                yer = any(f in komsu_fdi(int(kf)) for kf in kaynak_fdiler for f in hedef_fdiler)
            else:
                qk = {_quadrant(f) for f in kaynak_fdiler} - {None}
                qh = {_quadrant(f) for f in hedef_fdiler} - {None}
                yer = bool(qk & qh)
            if yer:
                hucre["birlikte"] = int(hucre.get("birlikte", 0)) + 1


def gozlenen_eslesme(istatistik: dict | None, kaynak: str, hedef: str) -> dict | None:
    if not istatistik:
        return None
    hucre = (istatistik.get("eslesme") or {}).get(f"{kaynak}->{hedef}")
    if not hucre:
        return None
    toplam = int(hucre.get("toplam", 0)); birlikte = int(hucre.get("birlikte", 0))
    if toplam <= 0:
        return None
    return {"vaka_sayisi": toplam, "birlikte_gorulen": birlikte, "gozlenen_oran": round(birlikte / toplam, 4)}
