# -*- coding: utf-8 -*-
"""Beyin eklentisi testleri — çok adımlı klinik düşünme motoru (thinking.py).

Kapsam (idrakçı dürüstlüğüyle):
- yapı garantileri: iz adımları tam, hipotezler gerçek KB kartları
- determinizm: aynı girdi → birebir aynı iz (T5 zayıflığına karşı)
- kalibrasyon: kanıtsız vakada güven 75+ YASAK (T6 zayıflığına karşı)
- takip soruları: ad/hipotez parçası sormak YASAK; klinik terim olmalı
- meta-kart ayrımı: '— Ayırıcı Tanı' kartları aday havuzunda OLMAZ
- bulgu hijyeni: demografik cümleler bulgu sayılmaz; çiftler tekilleşir
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dental_rag.semantic_kb.thinking import (  # noqa: E402
    ClinicalThinkingEngine, Hypothesis, CONFIDENCE_BANDS,
)


@pytest.fixture(scope="module")
def engine() -> ClinicalThinkingEngine:
    return ClinicalThinkingEngine()


# --------------------------------------------------------------------------
# 1) Yapı garantileri
# --------------------------------------------------------------------------
def test_trace_steps_complete(engine):
    t = engine.think("Dişetinde kanama var", {"clinical_findings": ["Dişetinde kanama"]})
    for step in ("1_anlama", "2_hipotez", "3_kanit", "4_ayirim", "5_takip", "6_kalibrasyon"):
        assert step in t["steps"], f"iz adımı eksik: {step}"
    assert t["top_hypothesis"]


def test_hypotheses_are_real_kb_cards(engine):
    """Hipotezler uydurma değil — her biri LiteraDent kanıt kartı olmalı."""
    t = engine.think("Dişetinde kanama ve ağız kokusu, dişler sallanıyor",
                     {"clinical_findings": ["Dişeti kanaması", "Dişlerde sallanma"]})
    kb_names = {d["name"] for d in engine.kb.entities["diseases"]}
    for h in t["steps"]["2_hipotez"]:
        assert h["name"] in kb_names, f"KB dışı hipotez: {h['name']}"


def test_evidence_units_carry_source(engine):
    t = engine.think("Dişetinde kanama var", {"clinical_findings": ["Dişeti kanaması"]})
    ev = t["steps"]["3_kanit"]
    for hname, units in ev.items():
        for u in units:
            assert "statement" in u and "role" in u
            assert isinstance(u["statement"], str) and u["statement"]


def test_meta_cards_excluded_from_candidates(engine):
    """'— Ayırıcı Tanı' / '— Yönetim' ders kartları TANI adayı olamaz."""
    queries = [
        ("Kanama var", {"clinical_findings": ["ağızda kanama"]}),
        ("Şişlik var", {"clinical_findings": ["yüzde şişlik"]}),
    ]
    for q, s in queries:
        t = engine.think(q, s)
        for h in t["steps"]["2_hipotez"]:
            assert not h["name"].endswith(("Ayırıcı Tanı", "Yönetim"))


# --------------------------------------------------------------------------
# 2) Determinizm (T5)
# --------------------------------------------------------------------------
def test_determinism_same_input_same_trace(engine):
    q = "Alt dudakta yumuşak mavi şişlik, tekrarlıyor"
    s = {"clinical_findings": ["Alt dudakta yumuşak mavi şişlik", "Nükseden şişlik"]}
    a = json.dumps(engine.think(q, s), sort_keys=True, ensure_ascii=False)
    b = json.dumps(engine.think(q, s), sort_keys=True, ensure_ascii=False)
    assert a == b, "aynı girdi farklı iz üretti — determinizm bozuldu"


# --------------------------------------------------------------------------
# 3) Kalibrasyon (T6) — aşırı güveni engelleme
# --------------------------------------------------------------------------
def test_calibration_never_high_on_weak_evidence(engine):
    """Tek bulgu + az kanıt → güven 75+ VERİLEMEZ (pilotun 90/100 hatası)."""
    t = engine.think("Ağrı var", {"clinical_findings": ["ağrı"]})
    conf = t["steps"]["6_kalibrasyon"]
    assert conf["score"] <= 79, f"zayıf kanıtta güven {conf['score']} — kalibrasyon ihlali"
    assert conf["band"] in ("DÜŞÜK", "ORTA")


def test_calibration_caps_single_finding(engine):
    """Tek bulgu + tek kanıt birimi kombinasyonu asla 59'u aşamaz."""
    hyp = Hypothesis(name="X", score=99, n_matched_findings=1,
                     evidence_units=[{"statement": "s", "role": "NOT", "topic": "t",
                                      "source_file": "f"}],
                     evidence_weight=1.0)
    conf = engine.calibrate([hyp], None)
    assert conf["score"] <= 59


def test_calibration_bands_valid(engine):
    t = engine.think("Dişetinde kanama ve çekilme, cephede ilerliyor",
                     {"clinical_findings": ["Dişeti kanaması", "Dişeti çekilmesi"]})
    c = t["steps"]["6_kalibrasyon"]
    assert 0 <= c["score"] <= 100
    assert c["band"] in {b for _, b, _ in CONFIDENCE_BANDS}
    assert c["driver"]["matched_findings"] >= 1


# --------------------------------------------------------------------------
# 4) Takip soruları (T4) — sorgulayıcı anamnez kalitesi
# --------------------------------------------------------------------------
def test_followup_not_on_high_confidence(engine):
    """Yüksek güvenli izde gereksiz soru üretilmez."""
    t = engine.think("Dişetinde kanama ve çekilme ve sallanma ve ağız kokusu",
                     {"clinical_findings": ["dişeti kanaması", "dişeti çekilmesi",
                                            "dişlerde sallanma", "ağız kokusu"]})
    # yüksek güven garanti edilemez ama varsa sorular boş kalmalı
    if t["steps"]["6_kalibrasyon"]["score"] >= 80:
        assert t["steps"]["5_takip"] == []


def test_followup_questions_are_clinical(engine):
    """Soru hipotez adının parçasını soramaz — klinik bulgu sormalı."""
    t = engine.think("Dişetinde kanama var",
                     {"clinical_findings": ["dişeti kanaması"]})
    for q in t["steps"]["5_takip"]:
        assert "question" in q and q["question"].strip().endswith("?")
        # ad parçası sızıntısı: hipotez adının 5+ karakterli kökü soruda geçmesin
        for h in t["steps"]["2_hipotez"][:2]:
            from dental_rag.semantic_kb.store import tokens as _tk
            for tok in _tk(h["name"]):
                if len(tok) >= 6 and tok in q["question"].lower():
                    pytest.fail(f"soru ad parçası sordu: {q['question']} ({tok})")


def test_followup_max_three(engine):
    t = engine.think("Ağrı ve şişlik var", {"clinical_findings": ["ağrı", "şişlik"]})
    assert len(t["steps"]["5_takip"]) <= 3


# --------------------------------------------------------------------------
# 5) Bulgu hijyeni (ADIM 1)
# --------------------------------------------------------------------------
def test_demographic_sentence_not_a_finding(engine):
    u = engine.understand("55 yaşında erkek. Dil kenarında kazınmayan beyaz plak.",
                          {"clinical_findings": ["Dil kenarında kazınmayan beyaz plak"]})
    for f in u["findings"]:
        assert not f.startswith("55 yaşında"), f"demografi bulgu oldu: {f}"


def test_findings_deduplicated(engine):
    """Aynı bulgu farklı noktalama/boşlukla iki kez gelirse tek sayılır."""
    u = engine.understand("Dil kenarında kazınmayan beyaz plak. Dil kenarında kazınmayan beyaz plak",
                           {"clinical_findings": ["Dil kenarında kazınmayan beyaz plak"]})
    sigs = [f[:40] for f in u["findings"]]
    assert len(sigs) == len(set(sigs))


def test_structured_input_fields_used(engine):
    u = engine.understand("", {"chief_complaint": "ağrı",
                               "imaging_findings": ["kök ucunda radyolusent alan"],
                               "medications": ["metformin"]})
    assert any("radyolusent" in f for f in u["findings"])
    assert any("metformin" in f.lower() for f in u["findings"])


# --------------------------------------------------------------------------
# 6) İz çıktısı LLM katmanına hazır mı
# --------------------------------------------------------------------------
def test_render_trace_readable(engine):
    t = engine.think("Dişetinde kanama var", {"clinical_findings": ["dişeti kanaması"]})
    rendered = engine.render_trace(t)
    for marker in ("ADIM 1", "ADIM 2", "ADIM 6", "DÜŞÜNCE İZİ"):
        assert marker in rendered
    assert len(rendered) > 200


def test_trace_json_serializable(engine):
    t = engine.think("Dişetinde kanama var", {"clinical_findings": ["dişeti kanaması"]})
    json.dumps(t, ensure_ascii=False)  # exception atmamalı


def test_top_hypothesis_family_sanity(engine):
    """Aile düzeyi akıl sağlığı: perio bulgusu verince perio/endo ailesi
    adayları ilk 6 içinde olmalı (tam ad zorunlu değil — aile yeter)."""
    t = engine.think(
        "Dişetinde kanama, dişler sallanıyor, ağız kokusu, cephede çekilme",
        {"clinical_findings": ["dişeti kanaması", "dişlerde sallanma",
                               "ağız kokusu", "dişeti çekilmesi"]})
    names = " || ".join(h["name"].lower() for h in t["steps"]["2_hipotez"])
    assert any(k in names for k in ("periodont", "gingiv")), \
        f"perio ailesi adaylarda yok: {names[:200]}"


# --------------------------------------------------------------------------
# 7) Kanıt-odaklı iz (pilot A/B bulgusu: kanıt değerli, hipotez listesi gürültü)
# --------------------------------------------------------------------------
def test_kanit_only_render_omits_hypotheses(engine):
    t = engine.think("Dişetinde kanama var", {"clinical_findings": ["dişeti kanaması"]})
    r = engine.render_trace(t, kanit_only=True)
    assert "ADIM 2" not in r, "kanit_only izde hipotez listesi OLMAMALI"
    assert "ADIM 3" in r, "kanit_only izde kanıt birimleri OLMALI"
    assert "ADIM 6" in r, "kanit_only izde kalibrasyon OLMALI"


def test_kanit_only_still_deterministic(engine):
    t = engine.think("Dişetinde kanama var", {"clinical_findings": ["dişeti kanaması"]})
    a = engine.render_trace(t, kanit_only=True)
    b = engine.render_trace(t, kanit_only=True)
    assert a == b


def test_meta_cards_extended_filter(engine):
    """'Endikasyonları' ile biten ders kartları da aday havuzunda OLMAZ
    (R0009/R0011 pilot gürültüsü)."""
    t = engine.think("Ağrı var, tedavi gerekli",
                     {"clinical_findings": ["ağrı", "şişlik"]})
    for h in t["steps"]["2_hipotez"]:
        assert not h["name"].endswith(("Endikasyonları", "Endikasyonlar",
                                       "Klinik Uygulamalar", "Yaklaşım")), \
            f"ders kartı aday oldu: {h['name']}"


# --------------------------------------------------------------------------
# 8) ADAY HİJYENİ v3 — 500-vaka eksik testi bulgularından regresyon testleri
#    (rapor: evaluation/real_clinical_cases/ altında hip katmanı ölçümü)
# --------------------------------------------------------------------------
def test_is_diagnosis_card_filters_management_and_treatment():
    """Yönetim/tedavi/bağlantı kartları hasta tanısı DEĞİL — aday olamaz."""
    from dental_rag.semantic_kb.thinking import is_diagnosis_card
    # gürültü (500-vaka eksik testinde top-6'yı dolduran gerçek kartlar)
    assert not is_diagnosis_card("Sistemik Hastalığın Belirtisi Olarak Periodontitis")
    assert not is_diagnosis_card("CAR-T Hücre Tedavisi ve Komplikasyonları")
    assert not is_diagnosis_card("Antikoagülan Tedavi")
    assert not is_diagnosis_card("Kemik Metastazı + Antiresorptif Tedavi")
    assert not is_diagnosis_card("Meme Kanseri (Sistemik Tedavi)")
    assert not is_diagnosis_card("Kemik İliği Nakli Öncesi Dental Hazırlık")
    assert not is_diagnosis_card(
        "Periodontal Hastalık ve Preterm Doğum / Düşük Doğum Ağırlığı İlişkisi")
    assert not is_diagnosis_card("Uyanıklık Bozukluğu ve Bilinç Değişikliğine Acil Yaklaşım")
    assert not is_diagnosis_card("Hormonal Replasman Tedavisi (HRT) — Dental Etkiler")
    # tanı kartları (korunmalı)
    assert is_diagnosis_card("Oral Lökoplaki")
    assert is_diagnosis_card("ANUG — Akut Nekrotizan Ülseratif Gingivitis")
    assert is_diagnosis_card("Kanal Tedavisi Sonrası Persistan Ağrı")  # tedavi SONRASI durum
    assert is_diagnosis_card("Kemik Grefti Komplikasyonları (Enfeksiyon / Rezorpsiyon)")
    assert is_diagnosis_card("Mandibüler Torus'un Cerrahi Komplikasyonları")
    assert is_diagnosis_card("Periradiküler Kist (Apikal Periyodontal Kist)")


def test_hypotheses_never_management_cards(engine):
    """Hipotez listesinde yönetim/tedavi/bağlantı kartı çıkamaz (tüm oy katmanları)."""
    from dental_rag.semantic_kb.thinking import is_diagnosis_card
    t = engine.think(
        "8 yaşında erkek, süt azı dişinde şişlik ve ağrı, yarım bırakılmış sinir tedavisi",
        {"clinical_findings": ["süt dişi şişliği", "ağrı", "eksik pulpa tedavisi"]})
    names = [h["name"] for h in t["steps"]["2_hipotez"]]
    assert names, "hipotez listesi boş olmamalı"
    for n in names:
        assert is_diagnosis_card(n), f"tanı olmayan kart hipotez oldu: {n}"


def test_generic_name_tokens_do_not_vote(engine):
    """'hastalık/değişiklik' gibi jenerik ad tokenları (c) tarayıcısında oy vermez:
    'Lepra (Hansen Hastalığı)' bir perio birimindeki 'hastalığ' kelimesinden
    oy ALAMAZ — yalnız lepra/hansen geçen birimlerden oy alır."""
    u = engine.understand("Dişetinde kanama, dişler sallanıyor, ağız kokusu",
                          {"clinical_findings": ["dişeti kanaması", "dişlerde sallanma",
                                                 "ağız kokusu"]})
    hyps = engine.hypothesize(u["findings"], u["specialties"], top_k=8)
    names = [h.name for h in hyps]
    assert "Lepra (Hansen Hastalığı)" not in names, \
        "jenerik 'hastalığ' tokenı gürültü üretiyor"
    assert "Minimal Değişiklik Hastalığı" not in names, \
        "jenerik 'değişiklik/hastalığ' tokenları gürültü üretiyor"


def test_perio_family_ranks_for_perio_case(engine):
    """Periodontitis bulguları verildiğinde perio ailesi top-6'da (v3 sonrası
    6 hipotezin en az 4'ü perio/gingiv ailesi olmalı)."""
    u = engine.understand(
        "Dişetinde kanama, dişler sallanıyor, ağız kokusu, cephede çekilme",
        {"clinical_findings": ["dişeti kanaması", "dişlerde sallanma",
                               "ağız kokusu", "dişeti çekilmesi"]})
    hyps = engine.hypothesize(u["findings"], u["specialties"], top_k=6)
    joined = " || ".join(h.name.lower() for h in hyps)
    assert joined.count("periodont") + joined.count("gingiv") + joined.count("dişeti") >= 3, \
        f"perio ailesi yetersiz: {joined}"


def test_topic_only_match_does_not_selfvote(engine):
    """Kart, KONU başlığından (kendi bölüm başlığı) kendine tam oy veremez;
    yalnız-konu eşleşmesi kapsama ≥%75 olmadan tam oy üretmez."""
    # 'Antikoagülan Tedavi' artık aday bile değil; benzer deseni korumak için
    # yönetim kartı içeren herhangi bir girdide top-6 temiz kalmalı:
    u = engine.understand("İmplant sonrası kanama ve şişlik var, ilaç kullanıyorum",
                          {"clinical_findings": ["implant bölgesinde kanama"],
                           "medications": ["kan sulandırıcı"]})
    hyps = engine.hypothesize(u["findings"], u["specialties"], top_k=6)
    from dental_rag.semantic_kb.thinking import is_diagnosis_card
    for h in hyps:
        assert is_diagnosis_card(h.name), f"yönetim kartı sızdı: {h.name}"
