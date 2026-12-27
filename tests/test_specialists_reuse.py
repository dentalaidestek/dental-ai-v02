"""Academic V2 altyapı yeniden kullanım denetimi (madde ④).

İkinci bir sağlayıcı/OCR/RAG/kuyruk katmanı kurulmadığını kanıtlar:
1. extract_notes.py OCR'ı YALNIZCA app.study_local_ocr üzerinden yapar
   (tesseract CLI/pytesseract referansı kalmadı; monkeypatch ile çağrı yolu).
2. provider köprüsü study_provider + provider_budget zincirini kullanır.
3. paylaşılan kanıt katmanı dental_rag/knowledge_base kökünden okunur.
4. WorkJob kind'ları mevcut kuyruğa ek olarak tanımlı (SPECIALIST_*).
5. yönlendirme dental_knowledge_graph + dental_semantics sinyallerini kullanır.
6. Held-out disiplini: cevap anahtarı repoda yok; koşucular anahtarı repo
   DIŞINDAN okur, üretici anahtarı repo dışına yazar.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from app.specialists import knowledge_pack, provider as specialist_provider  # noqa: E402


def _load_extract_notes():
    spec = importlib.util.spec_from_file_location(
        "extract_notes_test_subject",
        REPO_ROOT / "scripts" / "specialists" / "extract_notes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_extract_notes_ocr_wired_to_study_local_ocr(tmp_path, monkeypatch):
    """OCR çağrıları study_local_ocr.ocr_material_page'a gider (kayıt kanıtı)."""
    module = _load_extract_notes()
    calls = []

    class _Result:
        def __init__(self, text):
            self.text = text

    from app import study_local_ocr
    monkeypatch.setattr(study_local_ocr, "ocr_material_page",
                        lambda path, *, mime_type, page_number, pdf_document=None:
                        calls.append((str(path), mime_type, page_number)) or _Result("OCR metni"))
    image = tmp_path / "slayt.jpg"
    image.write_bytes(b"\xff\xd8\xff\xe0FAKEJPEG")  # uzantı yeterli; motor stub'lanmış
    text = module.ocr_image_file(str(image))
    assert text == "OCR metni"
    assert calls and calls[0][1] == "image/jpeg" and calls[0][2] == 1


def test_extract_notes_has_no_second_ocr_pipeline():
    """Kaynakta tesseract CLI / pytesseract / sabit tessdata yolu kalmamalı."""
    module = _load_extract_notes()
    source = (REPO_ROOT / "scripts" / "specialists" / "extract_notes.py").read_text(
        encoding="utf-8")
    assert "pytesseract" not in source
    assert '"tesseract"' not in source and "'tesseract'" not in source
    assert "TESSDATA" not in source
    assert "/home/z/my-project" not in source
    assert "--raw-dir" in source and "--out-dir" in source
    # OCR motoru tek yerden gelir:
    assert hasattr(module, "ocr_pdf_page") and hasattr(module, "ocr_image_file")
    assert "study_local_ocr" in source


def test_provider_bridge_reuses_academic_v2_chain():
    """specialist provider köprüsü study_provider + provider_budget kullanır."""
    import inspect
    source = inspect.getsource(specialist_provider.generate_text)
    assert "study_provider" in source or "get_generation_targets" in source
    assert "provider_budget" in source or "reservation" in source


def test_shared_layer_reads_from_dental_rag_root(tmp_path, monkeypatch):
    """Paylaşılan kanıt katmanı dental_rag kökünden okunur (ikinci kopya kurulmaz)."""
    default_root = knowledge_pack.rag_root().rstrip("/")
    assert default_root.endswith("dental_rag/knowledge_base"), default_root
    monkeypatch.setenv("SPECIALIST_RAG_ROOT", str(tmp_path))
    assert knowledge_pack.rag_root() == str(tmp_path)


def test_work_worker_defines_specialist_kinds():
    source = (REPO_ROOT / "app" / "work_worker.py").read_text(encoding="utf-8")
    assert "SPECIALIST_LEARNING_SLICE" in source
    assert "SPECIALIST_PACK_IMPORT" in source


def test_routing_reuses_knowledge_graph_and_semantics():
    source = (REPO_ROOT / "app" / "specialists" / "routing.py").read_text(encoding="utf-8")
    assert "dental_knowledge_graph" in source
    assert "dental_semantics" in source


def test_offline_eval_harness_holds_key_outside_repo():
    """Koşucular anahtarı repo DIŞINDAN okur; repoya anahtar yazan yol yoktur."""
    runner = (REPO_ROOT / "scripts" / "eval" / "run_examiner_100k.py").read_text(encoding="utf-8")
    assert "repo DIŞI" in runner
    assert "--key-out" in (REPO_ROOT / "scripts" / "eval" / "build_examiner_100k.py").read_text(
        encoding="utf-8")
    # Anahtar repoya işlenmedi: repo içinde anahtar dosyası aranmaz-satırlanmaz.
    for forbidden in ("answer_key", "answer_key_100k"):
        matches = list(REPO_ROOT.rglob(f"{forbidden}*"))
        assert not matches, f"repo içinde anahtar bulundu: {matches[:3]}"
