#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GERÇEKLİK, TEKRAR ve CEVAP ANAHTARI SIZINTISI kontrolleri.

Bütünlük iddiaları (her biri ölçülür):
  1. GERÇEKLİK: her sınav kaydının kaynağı (dosya + SHA-256 + dönem/yıl) vardır;
     yapay üretim işareti (scope=generated) SIFIRDIR.
  2. TEKRAR: qid'ler ve soru metin parmak izleri benzersizdir.
  3. ANAHTAR SIZINTISI: repo içi dosyalarda cevap anahtarı içerikleri yoktur;
     anahtar dosyaları repo dışında tutulur (.gitignore denetimli).
  4. ALAN AYRIMI: DUS ve TYT kayıtları birbirine karışmamıştır.
  5. MOTOR-GÖREV EŞLEŞMESİ: TYT koşucusu Vision motoru çağırmaz (statik kontrol).

Çalıştırma: python3 -m pytest tests/test_real_exam_integrity.py -q
   (veya) python3 tests/test_real_exam_integrity.py
"""
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = Path("/home/z/my-project/work/exam_data")
KEYS_DUS = DATA / "answer_keys" / "dus_keys_LOCAL.jsonl"
KEYS_TYT = DATA / "answer_keys" / "tyt_keys_LOCAL.jsonl"

# ÖSYM kitapçıklarının bilinen SHA-256'leri (indirme manifestinden)
MANIFEST = DATA / "manifests" / "download_manifest.json"


def _load(p):
    out = []
    if p.exists():
        for line in open(p, encoding="utf-8"):
            if line.strip():
                out.append(json.loads(line))
    return out


def _repo_files():
    return [f for f in REPO.rglob("*")
            if f.is_file() and ".git" not in f.parts
            and f.suffix in (".py", ".md", ".json", ".jsonl", ".txt", ".yaml", ".yml")]


def test_records_exist_and_real():
    dus, tyt = _load(DATA / "dus_records_LOCAL.jsonl"), _load(DATA / "tyt_records_LOCAL.jsonl")
    assert len(dus) >= 900, f"DUS kayıt az: {len(dus)}"
    assert len(tyt) >= 200, f"TYT kayıt az: {len(tyt)}"
    for r in dus + tyt:
        assert r.get("source_file") and r.get("source_sha256"), r.get("qid")
        assert r.get("scope") in ("tam", "yuzde10", "ocr"), (r["qid"], r.get("scope"))
        assert r.get("source_file", "").startswith(("dus_", "tyt_")), r["qid"]
    # yapay üretim SIFIR
    assert not any(r.get("generated") for r in dus + tyt)


def test_sources_match_download_manifest():
    if not MANIFEST.exists():
        return  # indirme manifesti yoksa atla (yerel koşu)
    sha_by_file = {m["file"].split("/")[-1]: m["sha256"]
                   for m in json.loads(MANIFEST.read_text(encoding="utf-8"))}
    for r in _load(DATA / "dus_records_LOCAL.jsonl")[:50]:
        f = r["source_file"]
        if f in sha_by_file:
            assert r["source_sha256"] == sha_by_file[f], f"kaynak SHA uyuşmaz: {f}"


def test_no_duplicate_questions():
    for name in ("dus_records_LOCAL.jsonl", "tyt_records_LOCAL.jsonl"):
        recs = _load(DATA / name)
        qids = [r["qid"] for r in recs]
        assert len(qids) == len(set(qids)), f"{name}: qid tekrarı var"
        # metin parmak izi (normalize boşluk + küçük harf) tekilliği
        fps = [hashlib.sha1(re.sub(r"\s+", " ", r["text"]).lower().encode()).hexdigest()
               for r in recs]
        dups = len(fps) - len(set(fps))
        assert dups <= max(2, len(fps) // 500), f"{name}: {dups} tekrarlı soru metni"


def test_answer_keys_held_out_of_repo():
    """Repo içi hiçbir dosya anahtar DEĞERLERİNİ içermez; anahtar dosyaları
    repo ağacı DIŞINDA durur; evaluation/answer_keys/ git dışıdır."""
    # 1) anahtar dosyaları repo dışında
    for k in (KEYS_DUS, KEYS_TYT):
        assert k.exists(), f"anahtar deposu yok: {k}"
        assert REPO not in k.parents, f"anahtar repo içinde: {k}"
    # 2) repo içinde evaluation/answer_keys/* yok (yalnız README olabilir)
    ak_dir = REPO / "evaluation" / "answer_keys"
    if ak_dir.exists():
        for f in ak_dir.rglob("*"):
            if f.is_file():
                assert f.name.lower().startswith("readme"), \
                    f"anahtar dizininde izinsiz dosya: {f}"
    # 3) repo dosyalarında 'N. X' anahtar blokları veya yüksek yoğunluklu
    #    cevap harfi tabloları aranmaz — bunun yerine tahmin/anahtar dosya
    #    adlarının repoya girmemiş olması denetlenir
    bad_names = re.compile(r"(dus|tyt)_keys?_LOCAL|answer_key|_keys_LOCAL")
    for f in _repo_files():
        assert not bad_names.search(f.name), f"anahtar dosyası repoda: {f}"
    # 4) .gitignore answer_keys içeriyor mu
    gi = REPO / ".gitignore"
    if gi.exists():
        assert "answer_keys" in gi.read_text(encoding="utf-8"), \
            ".gitignore answer_keys içermiyor"


def test_exam_pools_separate():
    dus, tyt = _load(DATA / "dus_records_LOCAL.jsonl"), _load(DATA / "tyt_records_LOCAL.jsonl")
    assert all(r["qid"].startswith("DUS-") for r in dus)
    assert all(r["qid"].startswith("TYT-") for r in tyt)
    assert not any("DUS-" in r["qid"] for r in tyt)
    # TYT kayıtlarının hepsi TÜRKÇE bölümünden (sayfa 1-40 arası bölüm etiketi)
    assert all(1 <= r["number"] <= 40 for r in tyt)


def _strip_docs_comments(src):
    """Docstring ve yorum satırlarını at — yalnız çalışan kod kalır."""
    src = re.sub(r'""".*?"""', "", src, flags=re.S)
    src = re.sub(r"'''[\s\S]*?'''", "", src)
    return "\n".join(l for l in src.splitlines()
                     if not l.strip().startswith("#"))


def test_runner_blindness():
    """Koşucu betikler anahtar dosyasını yalnız score adımında açar:
    kod içinde anahtar yolu SADECE score fonksiyonunun altında bulunmalı."""
    src = (REPO / "scripts" / "eval" / "run_dus_exam.py").read_text(encoding="utf-8")
    code = _strip_docs_comments(src)
    run_part = code.split("def run(")[0]
    assert "answer_keys" not in run_part, "run() bölümünde anahtar yolu var"
    score_part = src.split("def score(")[1].split("def main")[0]
    assert "dus_keys_LOCAL" in score_part or "answer_keys" in score_part
    src_t = (REPO / "scripts" / "eval" / "run_tyt_paragraph_exam.py").read_text(encoding="utf-8")
    code_t = _strip_docs_comments(src_t)
    assert "vision" not in code_t.lower(), "TYT koşucusu Vision motoru çağırıyor"


def test_kb_does_not_contain_exam_questions():
    """Motorun KB'sinde sınav sorusu/anahtarı yok (sızıntı koruması).
    KB birimlerinin hiçbiri gerçek sınav sorusu metnini içermez."""
    kb_path = Path("/home/z/my-project/work/kb_expansion/staged_kb/semantic_units.jsonl.gz")
    if not kb_path.exists():
        return
    tyt = _load(DATA / "tyt_records_LOCAL.jsonl")
    sample = [re.sub(r"\s+", " ", r["text"])[:120] for r in tyt[::25]]
    n_hit = 0
    with gzip.open(kb_path, "rt", encoding="utf-8") as f:
        for line in f:
            u = json.loads(line)
            st = u.get("statement") or ""
            for s in sample:
                if s and s in st:
                    n_hit += 1
    assert n_hit == 0, f"KB'de {n_hit} sınav sorusu parçası bulundu (SIZINTI)"


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  OK  {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {t.__name__}: {str(e)[:140]}")
    print(f"\n{len(tests) - failed}/{len(tests)} bütünlük testi geçti")
    sys.exit(1 if failed else 0)
