"""Retrieval sıralama kalitesi kilitleri (denetim sonraki adım 3, 2027-01-02).

Kanıt çalıştırma: evaluation/motor_qa/runs/tur4-final2-20270102.json
- T2-B16/B18/B19: sınav sorusu satırları ('aşağıdakilerden hangisi ...') ve
  başlık kalıntıları ('Çevresel kroşelerin çeşitleri :') artık sıralamayı
  işgal edemiyor — gerçek içerik birimleri dolduruyor.
- T2-B02: altın birim 'Lidokain pediatrik maksimum dozu 4.4 mg/kg, MRD 7
  mg/kg' 6. slotta (önce: oral_surgery havuzunda kayıp).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))

from app.specialists import retrieval_quality as rq


def test_exam_question_lines_demoted():
    """T2-B16 kanıtı: 'aşağıdakilerden hangisi' birimleri 0.2 çarpan alır."""
    assert rq.density_factor("Aşağıdakilerden hangisi, endodontik flare-up nedeni değildir?") == 0.2
    assert rq.density_factor("Yutkunma ile ilgili olarak aşağıdakilerden, hangisi") == 0.2


def test_option_lines_demoted():
    assert rq.density_factor("B) Artikain ile vazokonstriktör") == 0.25


def test_heading_fragments_demoted():
    """T2-B18 kanıtı: ':' ile biten başlık kalıntısı ve soru-artığı."""
    assert rq.density_factor("Çevresel kroşelerin çeşitleri :") == 0.4
    assert rq.density_factor("Nasıl oluşur") == 0.2
    assert rq.density_factor("Nasıl büyür") == 0.2
    assert rq.density_factor("Hangi bulgular acildir?") == 0.2
    assert rq.density_factor("Hangi Hasta Gruplarına Bakar?") == 0.2


def test_ocr_broken_units_demoted():
    """OCR kopuğu: iki+ tek-harfli harf tokeni bozuk tarama satırı (0.2)."""
    assert rq.density_factor(
        "Endodontik tedavi (kanal tedavisi) uygulanmı ve a ırı madde ş ş") == 0.2


def test_decimal_numbers_not_ocr_false_positive():
    """'4.4 mg/kg' sayı kopuğu DEĞİLDİR: doz birimi dokunulmaz (blog test dersi)."""
    assert rq.density_factor("Lidokainin maksimum dozu 4.4 mg/kgdır.") == 1.0


def test_legit_short_content_untouched():
    """Koruma: kısa ama İÇERİKLİ birimler demote edilmez."""
    assert rq.density_factor("Çocuğun yanına diz çöker.") == 1.0
    assert rq.density_factor("Lidokainin maksimum dozu 4.4 mg/kgdır.") == 1.0


def test_question_patterns():
    assert rq.question_pattern("Kanal tedavisi nasıl yapılır, adım adım?") == "HOW_DONE"
    assert rq.question_pattern("Amalgam dolgunun kontrendikasyonları nelerdir?") == "CONTRA"
    assert rq.question_pattern("Çekim sonrası neye dikkat etmeli?") == "AFTER"
    assert rq.question_pattern("Apikal periodontit nedir?") == "EXPLAIN"


def test_role_bonus_aligns_and_zero_base_gated():
    """Rol uyumu bonus verir; uyumsuzluk cezalandırMAZ (EXPLAIN geniştir)."""
    assert rq.role_bonus("Kanal tedavisi nasıl yapılır?",
                         "Aşama 1: lokal anestezi uygulanır.") > 0
    # CONTRA sorusuna KONTRENDİKASYON birim bonus alır
    assert rq.role_bonus("İmplant kimlere kontrendike?",
                         "Kontrendikasyon: kontrolsüz diyabet") > 0
    # uyumsuz rol ceza ALMAZ
    assert rq.role_bonus("İmplant kimlere kontrendike?",
                         "Prognoz genellikle iyidir.") == 0.0


def test_quality_score_bounds():
    assert rq.quality_score("nedir bu", "Kontrendikasyon: X") >= 0
    assert rq.quality_score("nasıl yapılır", "Aşama 1") >= 0.35


def test_battery_evidence_exam_noise_eliminated():
    """Batarya kanıtı (tur4-final2 koşusu): B16 artık sınav satırı döndürmez."""
    run = BASE / "evaluation/motor_qa/runs/tur4-final2-20270102.json"
    if not run.exists():
        import pytest
        pytest.skip("koşu dosyası henüz üretilmedi")
    import json
    data = json.loads(run.read_text(encoding="utf-8"))
    by = {r["qid"]: r for r in data["results"]}
    b16 = " ".join(u["statement"] for u in by["T2-B16"]["retrieval"]["units"])
    assert "aşağıdakilerden hangisi" not in b16.lower(), (
        "T2-B16 hâlâ sınav sorusu satırı döndürüyor")
    b18 = " ".join(u["statement"] for u in by["T2-B18"]["retrieval"]["units"])
    assert "Çevresel kroşelerin çeşitleri :" not in b18, (
        "T2-B18 hâlâ başlık kalıntısı döndürüyor")


def test_battery_evidence_gold_units_arrived():
    """B02 altın birim erişimi: '4.4 mg/kg' birim listede (lidokain dozu)."""
    run = BASE / "evaluation/motor_qa/runs/tur4-final2-20270102.json"
    if not run.exists():
        import pytest
        pytest.skip("koşu dosyası henüz üretilmedi")
    import json
    data = json.loads(run.read_text(encoding="utf-8"))
    by = {r["qid"]: r for r in data["results"]}
    assert by["T2-B02"]["route"]["primary"] == "dental_anesthesiology"
    statements = " ".join(u["statement"] for u in by["T2-B02"]["retrieval"]["units"])
    assert "4.4 mg/kg" in statements or "4,4 mg/kg" in statements, (
        "lidokain pediatrik altın doz birimi gelmedi")
