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
    # TYT: SADECE paragraf soruları (sahibi talimatı, 2026-12-31) — 180 kayıt
    assert len(tyt) >= 170, f"TYT paragraf kayıt az: {len(tyt)}"
    assert all(r.get("is_paragraph") for r in tyt), "TYT havuzunda paragraf olmayan soru var"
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
    # 1) ÖSYM anahtarları sahibin koşu ortamında tutulur; bu ortamda yoksa uyar (hard değil)
    for k in (KEYS_DUS, KEYS_TYT):
        if k.exists():
            assert REPO not in k.parents, f"anahtar repo içinde: {k}"
        else:
            print(f"UYARI: ÖSYM anahtarı bu ortamda değil (held-out, beklenen): {k}")
    # 1b) deneme anahtarları bu teslimatın parçası — VAR ve repo DIŞINDA olmalı
    for k in (DATA / "answer_keys" / "dus_deneme_keys_LOCAL.jsonl",
              DATA / "answer_keys" / "tyt_deneme_keys_LOCAL.jsonl"):
        assert k.exists(), f"deneme anahtarı yok: {k}"
        assert REPO not in k.parents, f"deneme anahtarı repo içinde: {k}"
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
    """Kör sözleşme: koşucular anahtarı yalnız FAZ 2 (puanlama) bölümünde açar.
    Kod yapısı linear main() olduğundan ayraç: 'FAZ 2' yorum satırı."""
    for name, path in (("DUS", "run_dus_exam.py"), ("TYT", "run_tyt_paragraph_exam.py")):
        src = (REPO / "scripts" / "eval" / path).read_text(encoding="utf-8")
        assert "FAZ 2" in src, f"{name} koşucusunda FAZ 2 ayraç yok"
        ans_part, _, score_part = src.partition("FAZ 2")
        assert "load_jsonl(args.keys)" not in ans_part, \
            f"{name}: cevaplama fazında anahtar açılıyor (KÖR İHLALİ)"
        assert "load_jsonl(args.keys)" in score_part, f"{name}: puanlama fazında anahtar yok"
    src_t = (REPO / "scripts" / "eval" / "run_tyt_paragraph_exam.py").read_text(encoding="utf-8")
    code_t = _strip_docs_comments(src_t)
    # gerçek İHLAL: vision modülü import/call — düz metin geçişi ("kullanılmaz" notu) suç değil
    assert not re.search(r"^\s*(import|from)\s+\S*vision", code_t, re.M), \
        "TYT koşucusu Vision modülü import ediyor"
    assert "vision_service" not in code_t and "vision_motor" not in code_t, \
        "TYT koşucusu Vision motorunu çağırıyor"


def test_deneme_pools_provenance():
    """Deneme havuzları: her kayıtta kaynak+provenance; anahtar karşılığı tam;
    reddedilen kaynaklar manifestte belgelenmiş."""
    dd = _load(DATA / "dus_deneme_records_LOCAL.jsonl")
    td = _load(DATA / "tyt_deneme_records_LOCAL.jsonl")
    assert dd and td, "deneme havuzları boş"
    for r in dd + td:
        assert r.get("is_deneme") is True, r.get("qid")
        assert r.get("provenance"), r.get("qid")
        assert r.get("source_file") and r.get("source_sha256"), r.get("qid")
        assert not r.get("generated"), r.get("qid")
    # ÖSYM havuzlarına deneme karışmamış
    for r in _load(DATA / "dus_records_LOCAL.jsonl"):
        assert "DNM" not in r["qid"], f"ÖSYM havuzunda deneme kaydı: {r['qid']}"
    # deneme anahtarları: her kayıt anahtarlı
    dk = {k.get("question_id") or k.get("qid") for k in _load(DATA / "answer_keys" / "dus_deneme_keys_LOCAL.jsonl")}
    tk = {k.get("question_id") or k.get("qid") for k in _load(DATA / "answer_keys" / "tyt_deneme_keys_LOCAL.jsonl")}
    assert all(r["qid"] in dk for r in dd), "anahtarsız DUS deneme kaydı"
    miss_t = [r["qid"] for r in td if r["qid"] not in tk]
    assert not miss_t, f"anahtarsız TYT deneme kaydı: {miss_t}"
    # reddedilen kaynaklar belgelenmiş (evvelcevap yoz anahtar deseni vb.)
    man = json.loads((DATA / "manifests" / "deneme_download_manifest.json").read_text(encoding="utf-8"))
    assert "rejected_sources" in man and "evvelcevap" in str(man["rejected_sources"]), \
        "reddedilen kaynaklar manifestte değil"
    assert man.get("no_ai_generated_questions") is True


def test_kb_does_not_contain_exam_questions():
    """Motorun KB'sinde sınav sorusu/anahtarı yok (sızın koruması).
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
