#!/usr/bin/env python3
"""Tüm ders notlarından metin çıkarımı (konu envanteri ve matris için temel).

Girdi : EXTRACT_NOTES_RAW (veya --raw) — örn. <raw_kökü>/<klasör>/<dosya>
Çıktı : EXTRACT_NOTES_OUT (veya --out) — <safe_rel>.json
        {rel, kind, pages, chars, text, page_texts:[{page,text}],
         slide_titles:[...], headings:[...], method, notes}

Taşınabilirlik sözleşmesi (sahip talimatı 8146521188, Ekip 20 madde ④ — 28.12.2026):
SABİT KİŞİSEL DİZİN YOKTUR. RAW/OUT yalnızca açık kaynaklardan gelir:
1) --raw / --out CLI argümanları, 2) EXTRACT_NOTES_RAW / EXTRACT_NOTES_OUT
ortam değişkenleri. Modül İMPORT edilince hiçbir dizine dokunulmaz (CI
runner'larında /home gibi yollara yazma izni yoktur); dizinler yalnızca main()
çalışınca oluşturulur.

Kurallar:
- PDF: pypdfium2 metin katmanı; ortalama metin çok düşükse sayfa başına sınırlı OCR.
- PPTX: python-pptx (slayt başlıkları + gövde metni; başlık = title placeholder veya
  ilk/üst metin kutusu).
- PPT: soffice ile pptx'e çevir (başarısızsa txt'ye).
- DOCX: python-docx (Heading stilleri korunur). DOC: soffice ile docx/txt.
- SDOCX: zip içinde document.xml dene (Yandex OOXML türevi); başarısızsa 'failed'.

OCR YENİDEN KULLANIMI (AI-MOTOR 20, madde ④ — ikinci OCR hattı YASAK):
tüm OCR (PDF sayfası + JPG/PNG) Academic V2'nin `app.study_local_ocr`
modülünden gider: sürümlü motor (adaptive dental tur+eng), diş sözlük
listesi, sınırlı dpi/piksel/zaman, kalite yeniden denemesi. Bu betik OCR
yapmaz — yalnızca study_local_ocr'u çağırır; o modül çalışmazsa OCR gerektiren
dosyalar gürültülü biçimde 'failed' işaretlenir (sessiz yedek YOK).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

# Yollar yapılandırılabilir; CI/Render'da özgün Termux kullanıcısının evini varsayma.
# Öncelik: EXTRACT_NOTES_RAW/OUT (bu betiğin adları) → SPECIALIST_RAW/EXTRACTED_ROOT
# (00 hattının adları) → koşucunun KENDİ evi altında taşınabilir varsayılan.
# Sabit kişisel dizin (özellikle eski kullanıcının ev kökü) asla geçmez
# (sahip talimatı 8146521188).
_PROJECT_ROOT = os.path.join(os.path.expanduser("~"), "my-project")
RAW = (os.environ.get("EXTRACT_NOTES_RAW")
       or os.getenv("SPECIALIST_RAW_ROOT")
       or os.path.join(_PROJECT_ROOT, "notes_raw"))
OUT = (os.environ.get("EXTRACT_NOTES_OUT")
       or os.getenv("SPECIALIST_EXTRACTED_ROOT")
       or os.path.join(_PROJECT_ROOT, "extracted"))
OCR_PAGE_LIMIT = 30
OCR_MIN_CHARS_PER_PAGE = 40
PPT_TIMEOUT = 120

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

def configure_paths(raw: str, out: str) -> None:
    """RAW/OUT'u açıkça ayarlar (CLI bağımsız değişkenlerinden)."""
    global RAW, OUT
    RAW = raw
    OUT = out


def safe_rel(path: str) -> str:
    return os.path.relpath(path, RAW).replace(os.sep, "/")


def out_path(rel: str) -> str:
    return os.path.join(OUT, rel.replace("/", "__") + ".json")


def _ocr_engine():
    """Academic V2 yerel OCR modülü (app.study_local_ocr) — tek OCR motoru.

    İkinci bir OCR yolu YOKTUR: modül import edilemezse burada patlar; çağıran
    yer dosyayı 'failed' olarak işaretler ve ilerleme kaybolmaz.
    """
    from app import study_local_ocr
    return study_local_ocr


def ocr_pdf_page(path: str, page_number: int, document) -> str:
    """PDF sayfasını study_local_ocr ile tanır (sürümlü, diş sözlüklü, sınırlı)."""
    from pathlib import Path
    try:
        engine = _ocr_engine()
        result = engine.ocr_material_page(Path(path), mime_type="application/pdf",
                                          page_number=page_number, pdf_document=document)
        return result.text or ""
    except Exception as exc:
        raise RuntimeError(f"study_local_ocr PDF sayfa OCR başarısız: {type(exc).__name__}") from exc


def ocr_image_file(path: str) -> str:
    """JPG/PNG dosyasını study_local_ocr ile tanır (tek sayfa)."""
    from pathlib import Path
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp"}.get(os.path.splitext(path)[1].lower(), "image/jpeg")
    try:
        engine = _ocr_engine()
        result = engine.ocr_material_page(Path(path), mime_type=mime, page_number=1)
        return result.text or ""
    except Exception as exc:
        raise RuntimeError(f"study_local_ocr görsel OCR başarısız: {type(exc).__name__}") from exc


def extract_pdf(path: str) -> dict:
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    page_texts = []
    for index in range(len(doc)):
        try:
            page = doc[index]
            textpage = page.get_textpage()
            text = textpage.get_text_bounded() or ""
        except Exception:
            text = ""
        page_texts.append({"page": index + 1, "text": text})
    total_chars = sum(len(p["text"]) for p in page_texts)
    needs_ocr = total_chars < OCR_MIN_CHARS_PER_PAGE * max(1, len(page_texts))
    method = "pdf-text"
    ocr_note = ""
    if needs_ocr and len(doc) > 0:
        method = "pdf-ocr"
        limit = min(len(doc), OCR_PAGE_LIMIT)
        ocr_failures = 0
        for index in range(limit):
            if len(page_texts[index]["text"].strip()) > 20:
                continue
            try:
                text = ocr_pdf_page(path, index + 1, doc)
                if text.strip():
                    page_texts[index]["text"] = text
                else:
                    ocr_failures += 1
            except Exception as exc:
                ocr_failures += 1
                ocr_note = str(exc)[:160]
                break  # OCR motoru kullanılamıyorsa kalan sayfalarda tekrar deneme
        note = f"OCR ilk {limit} sayfa ile sınırlı; toplam {len(doc)} sayfa" if len(doc) > limit else ""
        if ocr_note:
            note = (note + " | " if note else "") + f"OCR motoru hata verdi: {ocr_note}"
    else:
        note = ""
    doc.close()
    text = "\n\n".join(f"[sayfa {p['page']}]\n{p['text']}" for p in page_texts if p["text"].strip())
    return {"kind": "pdf", "pages": len(page_texts), "chars": len(text), "text": text,
            "page_texts": page_texts, "slide_titles": [], "headings": [], "method": method,
            "notes": note}


def extract_pptx(path: str) -> dict:
    from pptx import Presentation
    prs = Presentation(path)
    slide_titles, body_parts = [], []
    for number, slide in enumerate(prs.slides, 1):
        title = ""
        body = []
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            frame_text = "\n".join(p.text for p in shape.text_frame.paragraphs if p.text.strip())
            if not frame_text.strip():
                continue
            if not title and (shape == slide.shapes.title or
                              (hasattr(shape, "is_placeholder") and shape.is_placeholder and
                               shape.placeholder_format.type in (13, 1) or
                               (shape == slide.shapes.title))):
                title = frame_text.strip()
            else:
                body.append(frame_text)
        if not title:
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                    title = shape.text_frame.text.strip().splitlines()[0][:120]
                    break
        slide_titles.append({"slide": number, "title": title})
        body_parts.append(f"[slayt {number}] {title}\n" + "\n".join(body))
    text = "\n\n".join(body_parts)
    return {"kind": "pptx", "pages": len(slide_titles), "chars": len(text), "text": text,
            "page_texts": [{"page": s["slide"], "text": body_parts[i]} for i, s in enumerate(slide_titles)],
            "slide_titles": slide_titles, "headings": [], "method": "pptx", "notes": ""}


def _with_soffice(path: str, target: str, loader) -> object | None:
    """Dönüştür, loader ile OKU, sonra temizle (tmp bağlamı dosyayı erken silmesin)."""
    import shutil
    tmp = tempfile.mkdtemp(prefix="lo_out_")
    profile = tempfile.mkdtemp(prefix="lo_profile_")
    try:
        subprocess.run(
            ["soffice", "--headless", "--norestore",
             f"-env:UserInstallation=file://{profile}",
             "--convert-to", target, "--outdir", tmp, path],
            capture_output=True, text=True, timeout=PPT_TIMEOUT)
        for name in sorted(os.listdir(tmp)):
            try:
                result = loader(os.path.join(tmp, name))
            except Exception:
                result = None
            if result is not None:
                return result
        return None
    except Exception:
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)


def extract_ppt(path: str) -> dict:
    def _load_pptx(converted: str):
        data = extract_pptx(converted)
        data["method"] = "ppt->pptx"
        return data

    data = _with_soffice(path, "pptx", _load_pptx)
    if isinstance(data, dict):
        data["kind"] = "ppt"
        return data

    def _load_txt(converted: str) -> str:
        with open(converted, encoding="utf-8", errors="replace") as handle:
            return handle.read() or None

    text = _with_soffice(path, "txt:Text", _load_txt) or ""
    return {"kind": "ppt", "pages": 0, "chars": len(text), "text": text, "page_texts": [],
            "slide_titles": [], "headings": [], "method": "ppt->txt",
            "notes": "" if text.strip() else "soffice dönüştürmesi metin vermedi"}


def extract_docx(path: str) -> dict:
    import docx
    document = docx.Document(path)
    headings, parts = [], []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name or "").lower()
        if style.startswith("heading") or style.startswith("title") or style.startswith("başlık"):
            level = "".join(ch for ch in style if ch.isdigit()) or "1"
            headings.append({"level": int(level), "text": text})
            parts.append(f"{'#' * int(level)} {text}")
        else:
            parts.append(text)
    text = "\n\n".join(parts)
    return {"kind": "docx", "pages": 0, "chars": len(text), "text": text, "page_texts": [],
            "slide_titles": [], "headings": headings, "method": "docx", "notes": ""}


def extract_image(path: str) -> dict:
    try:
        text = ocr_image_file(path)
    except Exception as exc:
        text = ""
        note = f"OCR motoru hata verdi: {str(exc)[:160]}"
        return {"kind": "image", "pages": 1, "chars": 0, "text": "",
                "page_texts": [], "slide_titles": [], "headings": [],
                "method": "failed", "notes": note}
    return {"kind": "image", "pages": 1, "chars": len(text), "text": text,
            "page_texts": [{"page": 1, "text": text}], "slide_titles": [], "headings": [],
            "method": "image-ocr", "notes": "" if text.strip() else "OCR metin vermedi"}


def extract_sdocx(path: str) -> dict:
    import zipfile
    try:
        with zipfile.ZipFile(path) as archive:
            name = next((n for n in archive.namelist() if n.endswith("document.xml")), None)
            if name is None:
                raise ValueError("document.xml yok")
            import re as _re
            raw = archive.read(name).decode("utf-8", errors="replace")
            text = _re.sub(r"<[^>]+>", "\n", raw)
            text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
            return {"kind": "sdocx", "pages": 0, "chars": len(text), "text": text,
                    "page_texts": [], "slide_titles": [], "headings": [],
                    "method": "sdocx-unzip", "notes": ""}
    except Exception:
        return {"kind": "sdocx", "pages": 0, "chars": 0, "text": "", "page_texts": [],
                "slide_titles": [], "headings": [], "method": "failed",
                "notes": "sdocx açılamadı (Yandex şifreli biçim olabilir)"}


def extract_doc(path: str) -> dict:
    def _load_docx(converted: str):
        data = extract_docx(converted)
        data["method"] = "doc->docx"
        data["kind"] = "doc"
        return data

    data = _with_soffice(path, "docx", _load_docx)
    if isinstance(data, dict):
        return data

    def _load_txt(converted: str) -> str:
        with open(converted, encoding="utf-8", errors="replace") as handle:
            return handle.read() or None

    text = _with_soffice(path, "txt:Text", _load_txt) or ""
    return {"kind": "doc", "pages": 0, "chars": len(text), "text": text, "page_texts": [],
            "slide_titles": [], "headings": [], "method": "doc->txt",
            "notes": "" if text.strip() else "soffice dönüştürmesi metin vermedi"}


def extract_one(path: str) -> dict:
    rel = safe_rel(path)
    extension = os.path.splitext(path)[1].lower()
    if extension == ".pdf":
        data = extract_pdf(path)
    elif extension == ".pptx":
        data = extract_pptx(path)
    elif extension == ".ppt":
        data = extract_ppt(path)
    elif extension == ".docx":
        data = extract_docx(path)
    elif extension == ".doc":
        data = extract_doc(path)
    elif extension in {".jpg", ".jpeg", ".png"}:
        data = extract_image(path)
    elif extension == ".sdocx":
        data = extract_sdocx(path)
    else:
        data = {"kind": extension or "?", "pages": 0, "chars": 0, "text": "", "page_texts": [],
                "slide_titles": [], "headings": [], "method": "failed",
                "notes": "desteklenmeyen tür"}
    data["rel"] = rel
    data["status"] = "extracted" if (data["chars"] >= 200 or data.get("slide_titles")) else "failed"
    os.makedirs(os.path.dirname(out_path(rel)) or ".", exist_ok=True)
    with open(out_path(rel), "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    return {"rel": rel, "status": data["status"], "kind": data["kind"],
            "method": data["method"], "chars": data["chars"], "pages": data["pages"],
            "notes": data["notes"]}


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Ders notu metin çıkarımı (taşınabilir yollar)")
    parser.add_argument("--raw", default=RAW,
                        help="girdi kökü (veya EXTRACT_NOTES_RAW / SPECIALIST_RAW_ROOT)")
    parser.add_argument("--out", default=OUT,
                        help="çıktı kökü (veya EXTRACT_NOTES_OUT / SPECIALIST_EXTRACTED_ROOT)")
    args = parser.parse_args()
    configure_paths(args.raw, args.out)
    # ProcessPoolExecutor işçileri modülü yeniden import eder (fork/pickle); CLI
    # argümanları onlara taşınmaz. Yolları ENV'e de yaz — işçiler modül seviyesinde
    # ENV'den okur (yukarıdaki RAW/OUT tanımı).
    os.environ["EXTRACT_NOTES_RAW"] = RAW
    os.environ["EXTRACT_NOTES_OUT"] = OUT
    os.makedirs(OUT, exist_ok=True)
    files = []
    for root, _dirs, names in os.walk(RAW):
        for name in names:
            if name.endswith(".part"):
                continue
            files.append(os.path.join(root, name))
    files.sort()
    print(f"{len(files)} dosya", flush=True)
    started = time.time()
    done = 0
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(extract_one, path): path for path in files}
        for future in as_completed(futures):
            path = futures[future]
            try:
                summary = future.result()
            except Exception as exc:
                summary = {"rel": safe_rel(path), "status": "failed", "method": "exception",
                           "chars": 0, "pages": 0, "notes": type(exc).__name__}
                with open(out_path(summary["rel"]), "w", encoding="utf-8") as handle:
                    json.dump({"rel": summary["rel"], "status": "failed", "chars": 0,
                               "text": "", "page_texts": [], "slide_titles": [], "headings": [],
                               "kind": "?", "method": "exception", "notes": type(exc).__name__,
                               "pages": 0}, handle, ensure_ascii=False)
            done += 1
            flag = "" if summary["status"] == "extracted" else " <<< " + summary["status"]
            print(f"[{done}/{len(files)}] {summary['rel']} ({summary['method']}, "
                  f"{summary['chars']} kar){flag}", flush=True)
    print(f"TAMAM {(time.time()-started)/60:.1f} dk", flush=True)


if __name__ == "__main__":
    main()
