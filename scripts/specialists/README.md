# Specialist agents offline pipeline

Bu hatt, ders notu paketinden `specialists_knowledge/` verisini üretir.
Sandbox'ta 2026-12-25'te çalıştırılmıştır; tekrar çalıştırmak için not dosyalarının
`notes_raw/` altında hedef klasör yapısında bulunması gerekir.

1. `extract_notes.py` — PDF (pypdfium2; taranmışsa sınırlı tesseract OCR tur+eng),
   PPTX/PPT (python-pptx; .ppt için izole profilli LibreOffice dönüşümü),
   DOCX/DOC, JPG OCR, SDOCX denemesi. Çıktı: `extracted/*.json` (sayfa metinleri + slayt başlıkları).
2. `retry_failed.py` — başarısız .ppt/.doc dönüşümlerini seri biçimde yeniden dener.
3. `build_topic_inventory.py` — konu envanteri + manifest + Bilgi Kapsam Matrisi üretir
   (`specialists_knowledge/{topic_inventory,manifest,coverage_matrix}.json|md`).

Ek bağımlılıklar (yalnızca offline hatt): `python-pptx`, `python-docx`, `pytesseract`,
`pypdfium2`, LibreOffice (`soffice`), tesseract + `app/tessdata` (tur+eng).
Bilgi birimi üretimi (structured units) runtime'da `app/specialists/ingest.py` üzerinden
sağlayıcı destekli, bütçeli biçimde yapılır; çevrimdışı üretim için sağlayıcı shim'i
(ör. `generate` parametresi) kullanılabilir.
