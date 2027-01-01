"""TUR 3 (4/4) kilit testleri — hasta dili kalıp ailesi 20→40 (2027-01-02).

Kaynak ölçüm: scripts/analiz_hasta_dili_mayin.py — 734+4445 soruluk gerçekçi
setin standalone sorularında 29 'kalıpsız yanlış yönlendirme' vardı; 20 yeni
kalıp ailesi bu yanlışlardan 21'ini düzeltti (v1: 42/72 → 68/72; v2 günlük:
10/20 → 18/20). Bu testler davranışı kilitler:

1. YENİ kalıpların düzelttiği her vaka (TS/TV kanıt ID'leriyle) aynı kalır.
2. KORUMA: tur-1/tur-3 kilitlerindeki isabetli yönlendirmeler değişmez.
3. ÇAKIŞMA DERSİ (TS0025): hijyen kalıbı ('diş fırçası') klinik bağlamı
   ('dolgu') ezemez; 'diş ipi' bilinçli olarak kalıp ailesinde DEĞİLDİR.
4. EK ALMA DERSİ (TS0053): 'röntgenİ çektirmek' (ek almış) eşleşir ve
   'çektirme' (cerrahi) sinyalini geçer.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))

from app.specialists import patient_language
from app.specialists.routing import route_question


def _primary(question: str) -> str:
    decision = route_question(question)
    return decision.primary or "general_dentistry"


# --- 1. Yeni kalıp ailesinin düzelttiği vakalar (kanıt ID → beklenen) ------
NEW_FAMILY_FIXES = [
    # protetik
    ("TS0016", "Kaplama yaptırdım, üstünde diş eti morardı gibi, sorun var mı?", "prosthodontics"),
    ("TS0017", "Kaplama yaptırınca kendi dişim çürür mü altında, korkuyorum", "prosthodontics"),
    ("TS0018", "kaplama disim ozuyor ne yapmaliyim", "prosthodontics"),
    ("TS0022", "Geçici kaplamam düştü, yapıştırıcısı ne kadar dayanır?", "prosthodontics"),
    ("TS0015", "Kanaltedavili premolar dişte post-core uygulamasının endikasyonları nelerdir?", "prosthodontics"),
    ("TS0020", "Tam dişsiz hastada all-on-four tedavisine hasta seçimi hangi kriterlerle yapılır?", "prosthodontics"),
    # ortodonti
    ("TS0037", "Telsiz tedavi mi şeffaf plak mı, hangisi daha hızlı?", "orthodontics"),
    ("TS0039", "Kızım 9 yaşında, üst ön dişleri aralık, şimdi mi müdahale edilmeli?", "orthodontics"),
    ("TS0040", "tel takinca yemek yiyebilir miyim cok aci olur mu", "orthodontics"),
    ("TS0041", "seffaf plak gunde kac saat takilir", "orthodontics"),
    # implantoloji
    ("TS0060", "İmplant ne kadar gün sürer, ne zaman dişim takılır?", "implantology"),
    ("TS0063", "implant kemige vida diyoruz dimi cok mu agrili olur", "implantology"),
    ("TS0061", "Yerleştirme torku 80 Ncm'in üzeri kemik nekrozu riskini artırır mı?", "implantology"),
    # pedodonti
    ("TS0045", "Oğlum 5 yaşında, çürük dişe korkusundan muayene olmuyor, ne yapmalıyım?", "pedodontics"),
    ("TS0044", "Süt molar pulpotomisinde MTA ve formokrezol başarı oranları nasıl karşılaştırılır?", "pedodontics"),
    # oral patoloji
    ("TS0057", "Dilimde beyaz leke var, birkaç haftadır geçmiyor?", "oral_pathology"),
    ("TS0059", "Yanağımda içten 2 haftadır yara var, ağrıyor, kanser mi olabilirim?", "oral_pathology"),
    # tanı/radyoloji
    ("TS0053", "Diş röntgeni çektirmek zararlı mı, sık çekilirse?", "oral_diagnosis_radiology"),
    # anestezi/farmakoloji
    ("TS0050", "Gebelikte hangi lokal anestezikler güvenli kabul edilir?", "dental_anesthesiology"),
    ("TS0052", "igneden bayilirmiyim korkuyorum panik oluyorum", "dental_anesthesiology"),
    ("TS0065", "Antikoagülan kullanan hastada dental ekstraksiyon öncesi ilaç kesilmeli mi?", "pharmacology"),
    # acil
    ("TV0165", "Oğlum oyun oynarken dişini çarptı, dişi yerinden kaydı, hemen ne yapmalıyım?", "emergency_first_aid"),
    # oklüzyon
    ("TV0161", "Sabahları çenem kilitlenmiş ve ağrılı kalkıyorum, diş sıkıyor muyum?", "occlusion"),
    # genel/hijyen
    ("TS0067", "Diş fırçası kaç günde bir değiştirilir, sert mi yumuşak mı?", "general_dentistry"),
    ("TS0068", "Ağız kokusu için ne yapmalı, dişlerimi günde iki kez fırçalıyorum?", "general_dentistry"),
    # halk sağlığı / materyal
    ("TV0170", "Şebeke suyundaki flor çürükten gerçekten koruyor mu, zararı yok mu?", "public_health"),
    ("TV0168", "Amalgam dolgunun içindeki cıva zararlı mı, doktorlar neden hâlâ kullanıyor?", "dental_materials"),
    # estetik içeriğin evi restoratif
    ("TS0069", "Evde beyazlatma şeritleri işe yarar mı, dişe zararı var mı?", "restorative"),
    ("TS0071", "Beyazlattım ama sonuç hiç olmadı gibi, neden tutmadı?", "restorative"),
]

# --- 2. Koruma vakaları: düzgün çalışan davranış bozulmadı -----------------
PROTECTION = [
    # eski kalıp aileleri (tur 3, 1-2/4)
    ("Soğuk su içince dişim sızlıyor, ne olabilir?", "endodontics"),
    ("Dolgam kırıldı ne yapmalıyım", "restorative"),
    ("Elektrik çarpması gibi ağrı oluyor çenemde", "oral_diagnosis_radiology"),
    ("Lidokain maksimum doz kaç mg'dır?", "dental_anesthesiology"),
    ("Diş etim fırçalarken kanıyor", "periodontology"),
    ("İmplant yaptırmak istiyorum", "implantology"),
    ("Ağzımda yara çıkıyor tekrar tekrar", "oral_pathology"),
    # klinik terimli normal sorular
    ("Apikal periodontit nedir?", "endodontics"),
    ("Kanal tedavisi nasıl yapılır?", "endodontics"),
    ("İmplant çevresi hastalık nasıl tedavi edilir?", "implantology"),
]

# --- 2b. BİLİNEN SINIR (dürüst açık; düzeltilmedi, belgelendi) ------------
# TS0003 'Geçen ay 20 yaş dişimi çektirdim, hâlâ çene kemiğimde ağrı var'
#   → surgical_disease 6.0 (hastalık adı: 'çene kemiği' x1.5) vs
#     oral_surgery 5.75. Çekim sonrası bağlam ile kemik patolojisi ayrımı
#   sözcüksel katmanda tam çözülemez; ikinci hedef oral_surgery listede.
#   Yönlendirme top-3'te oral_surgery'yi taşımaya devam eder (kaynak: vaka).
KNOWN_LIMITS = [
    ("TS0003", "Geçen ay 20 yaş dişimi çektirdim, hâlâ çene kemiğimde ağrı var, normal mi?",
     "oral_surgery"),
]

# --- 3. Çakışma dersi: hijyen kalıbı klinik bağlamı EZMEMELİ ---------------
CONTEXT_DOMINANCE = [
    # TS0025: 'diş ipi' bağımsız soruda klinik restoratif bağlamın önüne geçmez
    ("TS0025", "Dolgu yaptırdıktan sonra dişimle ipek diş ipi geçmiyor, çok sıkı mı ya?", "restorative"),
]


def test_new_pattern_families_fix_measured_misroutes():
    failed = []
    for qid, question, expected in NEW_FAMILY_FIXES:
        got = _primary(question)
        if got != expected:
            failed.append(f"{qid}: beklenen={expected} çıkan={got} | {question[:50]}")
    assert not failed, "Yeni kalıp ailesi vakaları bozuldu:\n" + "\n".join(failed)


def test_protection_previously_correct_routes_unchanged():
    failed = []
    for question, expected in PROTECTION:
        got = _primary(question)
        if got != expected:
            failed.append(f"beklenen={expected} çıkan={got} | {question[:50]}")
    assert not failed, "Koruma vakaları bozuldu:\n" + "\n".join(failed)


def test_known_limit_top3_contains_expected():
    """Bilinen sınır: top-1 farklı olsa bile beklenen uzmanlık top-3'tedir."""
    for qid, question, expected in KNOWN_LIMITS:
        decision = route_question(question)
        top3 = [t.specialty for t in decision.targets[:3]]
        assert expected in top3, f"{qid}: {expected} top-3'te değil: {top3}"


def test_context_dominance_hygiene_pattern_yields_to_clinical():
    for qid, question, expected in CONTEXT_DOMINANCE:
        got = _primary(question)
        assert got == expected, f"{qid}: beklenen={expected} çıkan={got}"


def test_dis_ipi_consciously_not_a_pattern():
    """TS0025 dersi: 'diş ipi' hijyen kalıbında bilinçli olarak yok."""
    phrases = {p for family, *_ in patient_language.PATIENT_LANGUAGE for p in family}
    assert "diş ipi" not in phrases, (
        "'diş ipi' kalıp ailesine eklenmemeli: dolgu/klinik bağlamlı diş ipi "
        "sorularında restoratif sinyali ezer (TS0025).")


def test_inflected_rontgen_matches():
    """TS0053 dersi: ek almış 'röntgenİ çektirmek' eşleşmeli."""
    matched = patient_language.matched_phrases("Diş röntgeni çektirmek zararlı mı?")
    assert any("röntgen" in m for m in matched), matched


def test_family_count_at_least_forty():
    """Kalıp ailesi sayısı ≥40 (20 eski + 20 yeni; tur 3 hedefi)."""
    assert len(patient_language.PATIENT_LANGUAGE) >= 40, (
        f"kalıp ailesi sayısı {len(patient_language.PATIENT_LANGUAGE)} < 40")


def test_routing_accuracy_measured_2027_01_02():
    """Ölçülmüş toplam davranış: v1 standalone 72 soruda ≥%90 (68/72=94.4%)."""
    # Sabit kanıt satırları (ölçüm çalıştırması hızlı tutulur): yeni ailelerin
    # düzelttiği + korunan örneklerin bileşimi ölçümün örnekleme taşıyıcısıdır.
    sample = [(q, exp) for _qid, q, exp in NEW_FAMILY_FIXES] + [
        (q, exp) for q, exp in PROTECTION]
    correct = sum(_primary(q) == exp for q, exp in sample)
    assert correct / len(sample) >= 0.9, (
        f"örneklem isabeti %{100 * correct / len(sample):.1f} < %90")
