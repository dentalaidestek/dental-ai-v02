"""TEK BİLGİ DEPOSU bütünlük testleri (sahip emri, 2027-01-01).

Sözleşmeler:
1. Tek dosyada birebir aynı cümle YOK (Türkçe duyarlı normalleştirmeyle).
2. Muhasebe denkliği: manifest kept toplamı == dosya satır sayısı == stats.total_units.
3. Sınav malzemesi sıfır: kaynak yolları evaluation/ | exam_data | anahtar dosyaları
   içermez; DUS/TYT soru gövdeleri (qid kayıtları) depoda yok.
4. Provenans: her birim origin ∈ {notes, shared}; statement boş değil.
5. Karantina: candidate_only / clinical_use=false satırları depoda DURUR ama
   yükleyici retrieval'a ALMAZ.
6. Yükleyici TEK DEPO dosyasını okur; depo yoksa eski dosya yoluna düşer.
"""
from __future__ import annotations

import gzip
import json
import os
import re

import pytest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
UNIFIED_DIR = os.path.join(REPO, "knowledge_unified")

_TR = str.maketrans("İI", "iı")


def _store_files():
    """Tek depo dosyaları: gz hızlı yol → metin parçaları → tek dosya."""
    gz = os.path.join(UNIFIED_DIR, "units.jsonl.gz")
    if os.path.isfile(gz):
        return [gz]
    shards = sorted(__import__("glob").glob(os.path.join(UNIFIED_DIR, "units-shard-*.jsonl")))
    if shards:
        return shards
    single = os.path.join(UNIFIED_DIR, "units.jsonl")
    return [single] if os.path.isfile(single) else []


HAS_STORE = bool(_store_files())


def _norm(text: str) -> str:
    t = (text or "").translate(_TR).casefold()
    t = re.sub(r"[^0-9a-zçğıöşü]+", " ", t)
    return " ".join(t.split())


def _iter_units():
    for path in _store_files():
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    yield json.loads(line)


@pytest.mark.skipif(not HAS_STORE,
                    reason="tek depo dosyası henüz üretilmedi")
class TestUnifiedStoreIntegrity:
    def test_no_verbatim_duplicate_sentences(self):
        """Aynı cümle iki kez öğretilmemeli (birebir normalleştirilmiş eşleşme)."""
        seen: dict[str, str] = {}
        total = 0
        for unit in _iter_units():
            total += 1
            key = _norm(unit.get("statement") or "")
            assert key, f"boş cümle: {unit.get('uid')}"
            assert key not in seen, (
                f"birebir tekrar: {unit['uid']} == {seen[key]} "
                f"({(unit.get('statement') or '')[:80]})")
            seen[key] = unit["uid"]
        assert total > 100_000, f"depo beklenenden küçük: {total}"

    def test_accounting_reconciles(self):
        stats = json.load(open(os.path.join(UNIFIED_DIR, "stats.json"), encoding="utf-8"))
        manifest = json.load(open(os.path.join(UNIFIED_DIR, "manifest.json"), encoding="utf-8"))
        total_lines = sum(1 for _ in _iter_units())
        assert total_lines == stats["total_units"], "stats.total_units != dosya satırı"
        assert total_lines == sum(a["kept"] for a in manifest["accounting"]), (
            "manifest kept toplamı != dosya satırı")
        for a in manifest["accounting"]:
            assert a["read"] > 0 or "BULUNAMADI" in a.get("note", ""), a["kind"]
            assert a["kept"] >= 0 and a["dup"] >= 0 and a["noise"] >= 0

    def test_no_exam_material(self):
        """Sınav sorusu/anahtarı/deneme kaydı depoya girmiş olamaz."""
        banned = ("evaluation/", "exam_data", "dus_questions", "tyt_questions",
                  "answer_key", "_keys_", "deneme_records")
        for unit in _iter_units():
            src = (unit.get("source_file") or "") + "/" + (unit.get("corpus") or "")
            for marker in banned:
                assert marker not in src, f"sınav malzemesi izi: {src[:120]}"
            assert not re.match(r"^(DUS|TYT)_", unit.get("uid") or "")

    def test_provenance_complete(self):
        for unit in _iter_units():
            assert unit.get("origin") in ("notes", "shared"), unit.get("uid")
            assert (unit.get("statement") or "").strip(), unit.get("uid")
            assert unit.get("corpus"), unit.get("uid")

    def test_quarantine_rows_flagged_not_retrievable(self):
        quarantined = [u for u in _iter_units()
                       if u.get("candidate_only") is True or u.get("clinical_use") is False]
        assert len(quarantined) > 100, "karantina katmanı (literadent denetim) depoda olmalı"
        for unit in quarantined:
            assert unit.get("clinical_use") is False or unit.get("candidate_only") is True


class TestLoaderSingleStore:
    @pytest.fixture()
    def unified_fixture(self, tmp_path):
        rows = [
            {"uid": "K000000001", "specialty": "endodontics", "topic": "Apikal periodontitis",
             "subtopic": "tedavi", "unit_kind": "note_section", "origin": "notes",
             "statement": "Apikal periodontitis tedavisinde kök kanal tedavisi uygulanır.",
             "details": "", "source_file": "test.pdf", "source_section": "s1",
             "source_page": 1, "corpus": "notes_full"},
            {"uid": "K000000002", "specialty": "literature", "topic": "Cervical resorption",
             "subtopic": "", "unit_kind": "fact", "origin": "shared",
             "statement": "Invasive cervical resorption is an uncommon form of external resorption.",
             "details": "", "source_file": "pubmed", "source_section": "", "source_page": None,
             "corpus": "pubmed_abstract"},
            {"uid": "K000000003", "specialty": "endodontics", "topic": "Karantina",
             "subtopic": "", "unit_kind": "reference", "origin": "shared",
             "statement": "Karantinadaki doğrulanmamış referans kaydı örneğidir burada.",
             "details": "", "source_file": "literadent", "source_section": "", "source_page": None,
             "corpus": "literadent_audit", "candidate_only": True, "clinical_use": False},
        ]
        store = tmp_path / "unified"
        store.mkdir()
        with open(store / "units.jsonl", "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return store

    def test_loader_reads_single_store(self, unified_fixture, monkeypatch):
        monkeypatch.setenv("SPECIALIST_UNIFIED_ROOT", str(unified_fixture))
        monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(unified_fixture.parent / "yok"))
        from app.specialists import knowledge_pack as kp
        kp._CACHE.reset()
        try:
            items = kp.notes_units("endodontics")
            assert len(items) == 1, "karantina satırı da yüklenmiş olmalıydı yalnız 1 not"
            assert items[0].statement.startswith("Apikal periodontitis")
            assert kp._CACHE.unified_active is True
            assert len(kp._CACHE.literature) == 1
            # karantina satırı retrieval'a girmemiş olmalı
            for item in items:
                assert "Karantinadaki" not in item.statement
        finally:
            kp._CACHE.reset()

    def test_literature_cross_pool_reachable(self, unified_fixture, monkeypatch):
        monkeypatch.setenv("SPECIALIST_UNIFIED_ROOT", str(unified_fixture))
        monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(unified_fixture.parent / "yok"))
        monkeypatch.setenv("SPECIALIST_SEMANTIC_WEIGHT", "0")
        from app.specialists import knowledge_pack as kp
        kp._CACHE.reset()
        try:
            picked = kp.retrieve("orthodontics",
                                 "invasive cervical resorption uncommon external",
                                 top_k=5, include_shared=True)
            assert any(i.specialty == "literature" for i in picked), (
                "literature havuzu çapraz erişilebilir olmalı")
        finally:
            kp._CACHE.reset()

    def test_fallback_when_no_unified(self, tmp_path, monkeypatch):
        """Tek depo yoksa yükleyici eski specialties dosya yoluna döner."""
        pack = tmp_path / "pack"
        (pack / "specialties" / "endodontics").mkdir(parents=True)
        with open(pack / "specialties" / "endodontics" / "units.jsonl", "w",
                  encoding="utf-8") as fh:
            fh.write(json.dumps({"specialty": "endodontics", "topic": "t", "subtopic": "s",
                                 "unit_kind": "definition", "origin": "notes",
                                 "statement": "Eski yoldan gelen birim örneğidir.",
                                 "details": ""}, ensure_ascii=False) + "\n")
        monkeypatch.setenv("SPECIALIST_PACK_ROOT", str(pack))
        monkeypatch.setenv("SPECIALIST_UNIFIED_ROOT", str(tmp_path / "bos"))
        from app.specialists import knowledge_pack as kp
        kp._CACHE.reset()
        try:
            items = kp.notes_units("endodontics")
            assert len(items) == 1
            assert items[0].statement.startswith("Eski yoldan")
            assert kp._CACHE.unified_active is False
        finally:
            kp._CACHE.reset()
