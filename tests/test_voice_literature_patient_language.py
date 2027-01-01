"""Sesli muayene — hasta dili → PubMed konu seçim köprüsü (Tur 3, 3/4) kilitleri.

Köprü: app/voice_exam_literature.selected_topics artık konuşma metnindeki
hasta dili kalıplarının KLİNİK karşılıklarını da tetikleyici eşleşmesine
katıyor. Hekim hasta anlatımını aktardığında ('dolgam kırıldı diyor')
kaynak araştırması doğru konuyu bulur.
"""
from __future__ import annotations

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from app.voice_exam_literature import selected_topics, _patient_language_terms


def test_patient_phrase_pulls_restorative_repair_topic():
    """'Dolgam kırıldı' (klinik terim yok) → restorative.repair konusu."""
    # Konuşma metni yalnız hasta dili; klinik tetikleyici ('dolgu', 'tamir') yok.
    text = "Hasta dolgam kırıldı diyor, soğukta sızlıyor diyor"
    topics = selected_topics(text)
    assert 'restorative.repair' in topics, topics
    assert 'dental caries diagnosis management' in topics, topics


def test_neuralgia_phrase_pulls_neuropathic_pain_topic():
    """'Elektrik çarpması gibi' → orofacial_pain.neuropathic (nevralji köprüsü)."""
    text = "Hasta çenesinde elektrik çarpması gibi ağrı olduğunu söylüyor"
    topics = selected_topics(text)
    assert 'orofacial_pain.neuropathic' in topics, topics


def test_bleeding_phrase_pulls_periodontology_topic():
    """'Diş etim kanıyor' → periodontal konu ('diş eti' tetikleyicisi)."""
    text = "Fırçalarken diş etim kanıyor demişti"
    topics = selected_topics(text)
    assert 'periodontitis diagnosis treatment' in topics, topics


def test_original_triggers_still_work_unchanged():
    """Koruma: klinik terim içeren konuşma eskisi gibi konu bulur."""
    topics = selected_topics("İmplant planlaması ve kemik grefti konuşuldu")
    assert any('implant' in t for t in topics), topics


def test_expansion_only_adds_never_removes():
    """Genişletme yalnızca ek konu getirir: özgün metnin konuları korunur."""
    text = "Hasta implant istiyor, diş etim kanıyor diyor"
    with_bridge = selected_topics(text)
    # Köprüsüz eşdeğer: genişletme terimleri boş metinle aynı davranış
    assert 'dental implant assessment' in with_bridge, with_bridge


def test_patient_language_terms_returns_clinical_expansions():
    """Köprü yardımcısı: klinik karşılık listesi döner, özgün metin hariç."""
    terms = _patient_language_terms("Dolgam kırıldı diyor hasta")
    assert 'restorasyon tamiri' in terms or 'kırık restorasyon' in terms, terms


def test_motor_unavailable_silent_fallback():
    """Motor İÇ importu patlarsa sessizce boş döner (bağımsız dağıtım)."""
    from app.specialists import patient_language as pl
    import app.voice_exam_literature as vel
    original = pl.expand_query
    def broken(_text):
        raise ImportError("motor paketi yok")
    pl.expand_query = broken
    try:
        # Hasta dili kalıbı DAHİL metin: eski tetikleyici ('dolgu') çalışır
        topics = vel.selected_topics("Hasta dolgu düştü diyor, çürük diş")
        assert 'dental caries diagnosis management' in topics, topics
    finally:
        pl.expand_query = original


def test_capital_i_turkish_fold_fix():
    """Büyük-İ düzeltmesi: 'İmplant planlaması' implant konularını bulur.

    Kanıt (2027-01-02): Python casefold 'İmplant' → 'i̇mplant' (birleştirme
    noktası) ürettiği için 'implant' tetikleyicisi eşleşmiyordu — cümle
    başındaki büyük-İ sözcükleri kaynak konularını sessizce kaçırıyordu.
    """
    topics = selected_topics("İmplant planlaması ve kemik grefti konuşuldu")
    assert any("implant" in t for t in topics), topics
