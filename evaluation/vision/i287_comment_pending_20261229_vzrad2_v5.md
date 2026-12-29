## EKİP 10 — Track A v5 EĞİTİMİ FIRLATILDI: vzrad2-v6 zenginleştirmesi (ENDO_POST +12.314 temiz RCT kutusu — ~7× büyüme) — 29.12.2026

**Dal:** `ai-motor/10-kaggle-vision-20261227` @ `a81b3152` · **Kernel:** `dentalai-vision48-specialists-v1` **v5** (push OK; versionNumber=5, error=null; status **QUEUED** — PAI-V2'nin ardından; farklı eğitim hattı, paralel yasağı ihlali yok).

**Sahip emri:** "doğruluk oranları artsın" — eval-v5-tracka'da ENDO_POST 7/15 ve ORTHO 9/15 TP ile 13-TP eşiğinin altında kalmıştı; kuyruktaki "vzrad2-v6 ile Track A zenginleştirme" maddesi (8176806704) bu turda teslim edildi.

### 1) vzrad2-v6 indirildi + içerik/sızıntı denetimi (kanıt: `vzrad2_v6_content_audit.json` + `vzrad2_v6_holdout_leakage_check.json`)

- **Kaynak:** `rojannessari1/dental-vzrad2-yolo26` (Roboflow vzrad2 **v6**; data.yaml license **CC BY 4.0**) — 8.423 görüntü (train 4.772/valid 2.071/test 1.580), 14 sınıf, **tamamı SHA-256'lendi**.
- **Sınıf envanteri:** Root Canal Treatment **12.670 kutu/3.284 dosya** · Root Piece 2.060 · Mandibular Canal 621 · Retained root 43 (+ eşlenmeyen 10 sınıf).
- **SIZINTI DENETİMİ (fail-closed):** 8.423 ∩ kilit v1 564 = **192** VE ∩ kilit v2 654 = **192** (görüntüler kaggle31 ailesiyle aynı — teyit) → **192 görüntü eğitimden DIŞLANIR** (kernel içi hash-dışlama + assert_no_holdout_leak).
- **Temiz katkı (kilit-dışı):** **ENDO_POST +12.314 kutu/3.201 dosya** (mevcut ~1.880 kutuya ~7× büyüme) · **RESIDUAL_ROOT +1.991/683** (ACCEPT pekiştirme) · **MANDIBULAR_CANAL_HELPER +600/310**.

### 2) Eğitim tasarımı (d4047997 → `training/vision48_specialists.py` v5)

- `prepare_vzrad2()`: Retained root + Root Piece → RESIDUAL_ROOT · Root Canal Treatment → ENDO_POST (apico_715 RCT eşlemesiyle AYNI semantik) · Mandibular Canal → MANDIBULAR_CANAL_HELPER; kalan 10 sınıf Track A karşılığı yok → **eğitime ALINMAZ** (dürüst kayıt).
- **SHA-bazlı BİRLEŞTİRME:** kaggle31/apico tarafından hazırlanmış aynı görüntü varsa yeni sınıf kutuları mevcut etiket dosyasına EKLENİR (görüntü kopyalanmaz — kaggle31 ailesi örtüşmesi bu yolla zararsız); yeni görüntüler 'vz_' önekiyle eklenir. Kernel iki mount düzenini de (eski/yeni Kaggle layout) otomatik bulur.
- Kilit: **AKTİF v2 (654)** gömülü; run/export: `vision48_core31_v5` / `vision48_core31v5_best.pt`.
- **Test:** `test_vision48_specialists_leakage` **10/10** (3 yeni vzrad2: kilit-dışlama+yeni-görüntü+eşlenmeyen-sınıf atlama; SHA-birleştirme mevcut etikete 0/3/6 sınıfları ekler; env fail-closed).

### 3) Dürüstlük
QUEUED ≠ tamamlandı; hiçbir metrik yok. ENDO_POST'un 7→13+ çıkacağı GARANTİ DEĞİLDİR — kanıt yalnız kilitli havuz eski-yeni karşılaştırmasıyla (guard'lar geçerse) gelir. v5 eğitim tamamlanınca: sızıntı denetimi (kesişim=0 şartı) → kanıt işleme → **eval-v6-tracka** fırlatma → tek yorumla yayım.

*Not: bu kayıt dosyada bekletiliyor — GitHub MCP yorum kanalı bu oturumda arızalı (add_issue_comment 4+ deneme başarısız) + PAT issues:write yok (403 kanıtlandı). Kanal açılınca bu dosya birebir #287'ye aktarılmalı (önceki i287_comment_pending deseninin aynısı).*
