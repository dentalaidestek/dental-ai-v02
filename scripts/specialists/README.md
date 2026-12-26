# Specialist agents offline pipeline

Bu hatt, ders notu paketinden `specialists_knowledge/` verisini üretir.
Sandbox'ta 2026-12-25'te TAM KAPSAM çalıştırılmıştır; tekrar çalıştırmak için not
dosyalarının `notes_raw/` altında hedef klasör yapısında bulunması gerekir
(indirme: `yandex_download.py` deseni — Yandex public API ile klasör ağacını
dolaşır; klasör öğeleri `type: "dir"` döndürür).

1. `extract_notes.py` — PDF (pypdfium2; taranmışsa sınırlı tesseract OCR tur+eng),
   PPTX/PPT (python-pptx; .ppt için izole profilli LibreOffice dönüşümü),
   DOCX/DOC, JPG OCR, SDOCX denemesi. Çıktı: `extracted/*.json` (sayfa metinleri +
   slayt başlıkları). `.part` (devam eden indirme) dosyaları atlanır.
2. `build_units_full.py` — **TAM KAPSAM birim üretimi**: her alt başlık (slayt başlığı
   / sayfa başlık satırı / DOCX başlığı; yapı yoksa başlık-bilinçli metin parçası) için
   `note_section` bilgi birimi üretir (statement=başlık, details=kaynak metni).
   Aynı geçiş `topic_inventory.json` (durum: structured), `manifest.json` ve
   Bilgi Kapsam Matrisi'ni (`coverage_matrix.json|md`) gerçek sayılarla üretir.
   Özet birimler için `seed_units.py` (LLM tohumlama, sağlayıcı shim'i ile) ayrıca
   çalıştırılabilir; ürünü `specialties/<key>/units.jsonl` içine gider.
3. `retry_failed.py` — başarısız .ppt/.doc dönüşümlerini seri biçimde yeniden dener.

Ek bağımlılıklar (yalnızca offline hatt): `python-pptx`, `python-docx`, `pytesseract`,
`pypdfium2`, LibreOffice (`soffice`), tesseract + `app/tessdata` (tur+eng; blob
sha1'leri repo ile birebir doğrulanmalı).

Çalışma zamanında bilgi birimi üretimi (structured/refine) `app/specialists/ingest.py`
üzerinden sağlayıcı destekli, bütçeli biçimde yapılır; çevrimdışı üretim için sağlayıcı
shim'i (ör. `generate` parametresi) kullanılabilir.
