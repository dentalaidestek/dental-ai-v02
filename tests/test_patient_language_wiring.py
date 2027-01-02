"""Hasta dili katmanı bağlaması (motor turu 3, 2027-01-02) — regresyon kilitleri.

Denetim bulgusu: app/specialists/patient_language.py (159 satır, 20 kalıp
ailesi) SON commit'te eklenmiş ama HİÇBİR yere bağlanmamıştı — routing sinyal
birleşiminde ve retrieval sorgularında yoktu. Bu dosya bağlamanın sözleşmesini
kilitler:

1) ROUTING: hasta dili kalıbı uzmanlık sinyali verir (x1.5 katsayı) —
   turu 2'de yanlış giden B02 (lidokain → oral_surgery YANLIŞ) ve B5/V35
   ('elektrik çarpması gibi' → dil eşleşmesi yok) vakaları.
2) RETRIEVAL: expand_query klinik terim genişletmesi ask_motor ve
   orchestrator'da destek sorgusu olarak girer.
3) KORUMA: mevcut doğru yönlendirmeler bozulmaz; dil kalıbı olmayan
   sorularda davranış birebir aynı kalır (sinyal 0, genişletme boş).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.specialists import embedding, knowledge_pack  # noqa: E402
from app.specialists.patient_language import (  # noqa: E402
    expand_query,
    matched_phrases,
    routing_signals,
)
from app.specialists.routing import route_question  # noqa: E402

V35 = ("40 yaşında bir erkeğim. Bir yıldır sağ yüzümde aralıklarla gelen, "
       "elektrik çarpması gibi çok şiddetli ağrılar çekiyorum.")


@pytest.fixture()
def real_pack(monkeypatch):
    """Gerçek paket kökü (tur-3 test dosyasıyla aynı fixture disiplini)."""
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


# --- 1) KALIP → SİNYAL / GENİŞLETME ---------------------------------------

def test_b02_lidokain_sinyali_dental_anesthesiology():
    """Turu 2 B02: 'lidokain' anlatımı dental_anesthesiology sinyali taşır."""
    scores = routing_signals("Lokal anestezide lidokainin maksimum güvenli dozu nedir?")
    assert scores.get("dental_anesthesiology", 0.0) >= 3.0


def test_v35_elektrik_calpmasi_sinyali_oral_diag():
    """Turu 2 V35/B5: 'elektrik çarpması gibi' oral_diag sinyali taşır."""
    scores = routing_signals(V35)
    assert scores.get("oral_diagnosis_radiology", 0.0) >= 3.0
    assert "elektrik çarpması gibi" in matched_phrases(V35)


def test_v35_genişletme_trigeminal_nevralji():
    """Hasta dili → klinik terim genişletmesi (B5 kök neden: kelime örtüşmesi yok)."""
    terms = expand_query(V35)
    assert any("trigeminal" in t for t in terms)
    assert any("nevralji" in t for t in terms)


def test_buyuk_i_katlamasi():
    """Büyük 'İ' katlaması: 'ELEKTRİK ÇARPMASI GİBİ' aynı kalıba düşer."""
    assert routing_signals("ELEKTRİK ÇARPMASI GİBİ AĞRIM VAR")
    assert matched_phrases("ELEKTRİK ÇARPMASI GİBİ AĞRIM VAR")


def test_klinik_terimli_soru_genişletme_bos():
    """Koruma: klinik terimli soruda genişletme yoktur (davranış değişmez)."""
    assert expand_query("Apikal periodontit nedir?") == []


# --- 2) ROUTING UÇTAN UCA (turu 2 düzeltme kilitleri) ----------------------

def test_b02_lidokain_routing_artik_anestezi(real_pack):
    """Turu 2 B02: lidokain dozu sorusu oral_surgery DEĞİL dental_anesthesiology."""
    decision = route_question(
        "Lokal anestezide lidokainin maksimum güvenli dozu nedir?")
    assert decision.primary == "dental_anesthesiology"


def test_v35_elektrik_routing_oral_diag(real_pack):
    """Turu 2 V35: 'elektrik çarpması gibi' vakası oral_diag'e gider."""
    decision = route_question(V35)
    assert decision.primary == "oral_diagnosis_radiology"


def test_hasta_dili_gerekce_gorunur(real_pack):
    """Sinyal sadece etki etmez; DENETLENEBİLİR gerekçe olarak da görünür."""
    decision = route_question("Diş etim fırçalarken kanıyor, ne yapmalıyım?")
    reasons = [r for t in decision.targets for r in t.reasons]
    assert any("hasta dili" in r for r in reasons)


# --- 3) RETRIEVAL UÇTAN UCA -------------------------------------------------

def test_v35_genişletme_ile_altin_birim_bulunur(real_pack):
    """Dil kalıbı + genişletme ile 'trigeminal nevralji' birimi depodan çıkar.

    Turu 2 B5 kök nedeni: hasta ifadesi ile birim arasında kelime örtüşmesi
    yoktu; genişletme sorgusu köprüyü kurar. (Paket kökü fixture'ı legacy
    dosya yolunu kullanır — kalıp aynı: destek sorgusu havuza ulaşır.)
    """
    expansions = expand_query(V35)
    queries = [V35] + expansions
    items = knowledge_pack.retrieve_multi(
        "oral_diagnosis_radiology", queries, top_k=8)
    text = " ".join((i.statement or "") + " " + (i.details or "") for i in items).casefold()
    assert "nevralji" in text or "trigeminal" in text, (
        "genişletme sorgusu trigeminal nevralji birimine ulaşmalı")


def test_soru_kendi_top_k_garantisi_korunur(real_pack):
    """Koruma: genişletme sorunun kendi top-k sonuçlarını dışarı itmez."""
    question = "Diş etim fırçalarken kanıyor, ne yapmalıyım?"
    base = knowledge_pack.retrieve("periodontology", question, top_k=8)
    expanded = knowledge_pack.retrieve_multi(
        "periodontology", [question] + expand_query(question), top_k=8)
    base_first = [i.statement for i in base[:4]]
    for statement in base_first:
        assert statement in [i.statement for i in expanded], (
            "ilk sorgunun sonuçları genişletme ile düşmemeli")
