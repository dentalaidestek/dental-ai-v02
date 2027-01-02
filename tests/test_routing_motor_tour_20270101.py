"""Motor turu (2027-01-01) yönlendirme regresyonları — sahip kuralı: her çalışma
motora sorulur, cevap incelenir.

Bu dosya, sahibin doğrudan sorularıyla yapılan 5 vakalık turda bulunan
yanlış yönlendirmelerin düzeltisini kilitler. Kök neden (otopsi ile kanıtlı):
kavram grafi, sıradan anatomi eşleşmelerini ('diş', 'diş eti', 'mandibula' →
oral_anatomy_histology) surgical_disease ajanına +5 HAM sinyal olarak veriyor
ve tek aile sinyali (x1.5 = 7.5) anahtar + konu-terimi uzlaşısını eziyordu:

1) 'Diş etim fırçalarken kanıyor' → surgical_disease YANLIŞTI → şimdi periodontology
2) 'Diş çürüğü nasıl önlenir, flor macunu' → surgical_disease YANLIŞTI → şimdi pedodontics
3) DUS-011 'ana bağlayıcı / lingual bar / ağız tabanı 11 mm' → surgical_disease
   YANLIŞTI → şimdi prosthodontics (ayrıca eksik protetik çıpalar registry'ye eklendi)
4) DUS-017 'overdenture avantajları' → periodontology YANLIŞTI → şimdi prosthodontics
5) 'Apikal periodontit nedir' → periodontology YANLIŞTI → şimdi endodontics

Ayrıca mevcut DOĞRU davranışlar bozulmaz (koruma vakaları). Tamamı
deterministiktir; sağlayıcı çağrısı yoktur; gerçek paket yoksa atlanır.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import embedding, knowledge_pack  # noqa: E402
from app.specialists.routing import (  # noqa: E402
    _graph_specialties,
    route_question,
)

DUS_011 = ("Alt çenesinde sadece periodontal olarak sağlıklı anterior dişlere sahip "
           "bir hastada gingival marjin ile ağız tabanı arasındaki mesafe 11 mm’dir. "
           "Planlama ilkeleri doğrultusunda, bu hastada kullanılacak ana bağlayıcı ve "
           "gerekçesi aşağıdakilerden hangisinde doğru olarak verilmiştir?")
DUS_017 = ("Aşağıdakilerden hangisi “overdenture” protezlerin avantajlarından biri "
           "değildir? A) Psikolojik travmanın azalması B) Doğal dişlerin derin "
           "duyusunun korunması C) Alveolar kemiğin korunması D) Mevcut doğal "
           "dişlerin korunması E) Estetik olması")


@pytest.fixture()
def real_pack(monkeypatch):
    """Gerçek paket kökü (konu envanteri + hastalık dizini + referanslar)."""
    root = Path(__file__).resolve().parents[1] / "specialists_knowledge"
    if not root.is_dir():  # pragma: no cover - paketsiz ortamda atlama
        pytest.skip("gerçek paket yok")
    monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(root))
    monkeypatch.delenv("SPECIALIST_SEMANTIC_WEIGHT", raising=False)
    from app.specialists import routing
    routing.reset_disease_name_cache()
    routing.reset_topic_term_cache()
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()
    yield root
    routing.reset_disease_name_cache()
    routing.reset_topic_term_cache()
    knowledge_pack._CACHE.reset()
    embedding.reset_cache()


# --- TUR VAKALARI (düzeltme kilitleri) -------------------------------------

def test_hasta_dis_eti_kanamasi_routes_periodontology(real_pack):
    """Tur vakası 1: 'diş' anatomi düğümü artık surgical_disease sinyali vermez."""
    decision = route_question("Diş etim fırçalarken kanıyor, bu neden olur, ne yapmalıyım?")
    assert decision.primary == "periodontology"


def test_typo_dis_eti_kanamasi_primary_artik_periodontology(real_pack):
    """Eski 'bilinen davranış' (kavram grafi cerrahiyi öne çıkarıyordu) düzeltildi:
    typo'lu hasta sorusu artık periodontology BİRİNCİL hedeftir, top-3'te sürüklenen
    değil (bkz. test_specialists_core.test_routing_typo_keeps_specialty_in_top_targets
    docstring'i — 2027-01-01'de güncellendi)."""
    decision = route_question("Dis eti kanamasi var, fircalayinca kaniyor, ne yapmaliyim?")
    assert decision.primary == "periodontology"


def test_dus_ana_baglayici_routes_prosthodontics(real_pack):
    """Tur vakası 3: DUS-011 gerçek soru metni — ana bağlayıcı/lingual bar/ağız
    tabanı çıpaları protetik dala taşır; 'periodontal'/'gingiva' geçmesine rağmen."""
    decision = route_question(DUS_011)
    assert decision.primary == "prosthodontics"


def test_dus_overdenture_routes_prosthodontics(real_pack):
    """Tur vakası 4: DUS-017 gerçek soru metni (opsiyonlar dahil — 'alveolar
    kemiğin korunması' opsiyonundaki tesadüfi perio grafi düğümü artık kararı
    götüremez: grafi ailesi üst sınırlıdır)."""
    decision = route_question(DUS_017)
    assert decision.primary == "prosthodontics"


def test_apikal_periodontit_routes_endodontics(real_pack):
    """Tur vakası 5: 'apikal periodontit' endodonti konusudur; periodontitis
    grafi düğümü (kısaltılmış katkı) 'apikal' + 'apikal periodontit' anahtar
    uzlaşısına yenik düşer."""
    decision = route_question("Apikal periodontit nedir, tedavisi nasıl olur?")
    assert decision.primary == "endodontics"


def test_flor_curuk_onleme_routes_pedodontics(real_pack):
    """Tur vakası 2: çocuk/erişkin ayrımı olmasa da çürük önleme + flor sorusu
    pediatrik/restoratif alana gider; cerrahi hastalığa DEĞİL."""
    decision = route_question("Diş çürüğü nasıl önlenir, flor içeren diş macunu kullanmalı mıyım?")
    assert decision.primary in ("pedodontics", "restorative")


def test_anatomi_dugumu_graf_sinyali_notr(real_pack):
    """Kök neden birimi: 'diş etim' metninde kavram grafi HİÇBİR uzmanlığa sinyal
    vermemeli (oral_anatomy_histology nötr) — eski davranışta surgical_disease:5."""
    assert _graph_specialties("Diş etim fırçalarken kanıyor, bu neden olur?") == {}


def test_anatomi_sorusu_surgical_disease_olmaz(real_pack):
    """Anatomi sorusu cerrahi hastalık dersiyle KARIŞMAZ (farklı dallar)."""
    decision = route_question("Mandibula anatomisinde koronoid proces nerededir?")
    assert decision.primary != "surgical_disease"


# --- KORUMA VAKALARI (mevcut doğru davranış bozulmaz) -----------------------

def test_agresif_periodontitis_still_periodontology(real_pack):
    decision = route_question("Agresif periodontitis hastasında furkasyon tutulumu nasıl değerlendirilir?")
    assert decision.primary == "periodontology"


def test_sefalometrik_still_orthodontics(real_pack):
    decision = route_question("Hastanın sefalometrik analizinde ANB 6 derece, overjet 9 mm; "
                              "iskeletsel Sınıf II maloklüzyon tedavisinde fonksiyonel aparey "
                              "seçimi nasıl olmalı?")
    assert decision.primary == "orthodontics"


def test_gomulu_dis_osteit_still_oral_surgery(real_pack):
    decision = route_question("Gömülü yirmi yaş dişi çekimi sonrası alveol osteit tedavisi nasıl olur?")
    assert decision.primary == "oral_surgery"


def test_pulpitis_kanal_still_endodontics(real_pack):
    decision = route_question("Irreversible pulpitis tanılı bir dişte kanal tedavisi sonrası "
                              "kompozit restorasyon mu kron mu yapılmalı?")
    assert decision.primary == "endodontics"
