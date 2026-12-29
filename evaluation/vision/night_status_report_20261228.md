# Ekip 10 — Gece Durum Raporu (anlamlı değişiklikler) — 2026-12-28 ~00:45 TRT

> **Kanal notu:** Bu rapor PR #286 review kanalından da yayımlandı (review id 6523920838).
> #287'ye issue-comment yazımı PAT izni (issues:write eksik) ve MCP hatası nedeniyle bloke — dürüst engel kaydıdır.

## EKİP 10 — GECE DURUM RAPORU (anlamlı değişiklikler) — 28.12.2026 ~00:45 (TRT)

**Branch:** `ai-motor/10-kaggle-vision-20261227` · **Yeni HEAD:** `aec3df24` (origin'e push edildi, doğrulandı) · PR #286 superseded/kapalı — takip dalı bu.

### 1) Probe yetkisi GERİ GELDİ + V4.3 v2 gerçek durum
Sahip KGAT token'ı yeniden verdi; kimlik doğrulamalı API probe çalışıyor. **V4.3 v2 şu an `running`** (authenticated API: 21:33:36Z ve 21:40:49Z probe'ları; output henüz 0 dosya — tamamlanma kanıtı yok, iddia yok). Önceki "queued" 20:51Z kaydından sonra GPU'ya girdi. `UNKNOWN_NO_TRAIN_MANIFEST` kapanmadı; kapanış yalnız gerçek train manifest + `LEAKAGE_FREE_MANIFEST_COMPLETE` ile.

### 2) CodeRabbit bulguları — güncel HEAD'de YENİDEN doğrulandı (gece kontrolü emri)
A1–A5 mimari + B1–B16 inline karar tablosu `evaluation/vision/coderabbit_closure_20261228.md`; bugün `aec3df24` üzerinde gerçek test koşusuyla tekrar doğrulandı:
- 6 zorunlu maddenin kod öğeleri fiziksel olarak doğrulandı (cell-6 mounted-input skip `if source_status.get(key,{}).get('ok'): continue`; `EXHAUSTIVE_COCO` açık allowlist; `license_lane` + `commercial_training_sources()`; sürümkalı Figshare DOI + `_safe_tar_members` + `skipped_unconfined`; `_code_state` PINNED provenance koşulu + `pinned_status_withheld_reason`; warm median 3.41 s etiketleme).
- **pytest 79 passed** (75 sözleşme + 4 YENİ leakage-guard testi) + `compileall` OK — gerçek çıktı, bu HEAD'de.

### 3) YENİ TESLİM — vision48 specialist eğitimi sızıntı-safe yapıldı (commit `aec3df24`)
Koşusuz bir gerçek risk kapatıldı: `vision48_specialists.py` Track A/B kaynakları (kaggle31 + Zenodo14) kilitli havuz kaynağıyla örtüşebiliyor; önceki sürüm holdout hariç tutmuyordu. Şimdi:
- **Fail-closed:** 564 kilitli holdout hash dosyası verilmeden eğitim BAŞLAMAZ (`HOLDOUT REQUIRED` exit).
- remap_split her görüntünün SHA-256'sini hesaplar; holdout eşleşmesi görüntüyü VE etiketini eğitimden çıkarır (`excluded_holdout_images` + `holdout_exclusions_track_*.json`).
- Her track için tam SHA-256 **train manifest** yazılır (`train_manifest_track_A/B.json`) ve satır-içi denetim kesişim=0 değilse **eğitimi reddeder** (`assert_no_holdout_leak` → `HOLDOUT_LEAK` RuntimeError).
- 4 yeni regresyon testi: `tests/test_vision48_specialists_leakage.py` (hariç tutma, kesişim reddi, hash yükleme formları, fail-closed main) — **79/79 yeşil**.

### 4) YENİ — Specialist eğitimi kernel'i FIRLATILDI
`cihanakak47/dentalai-vision48-specialists-v1` (v1, script, GPU, internet açık, private) push edildi; **son durum `queued`** (V4.3 GPU slotunu kullanıyor). Gömülü kanıt: `vision48_specialists.py` SHA-256 `61758dcd…` (branch `aec3df24` birebir) + `locked_holdout_hashes_564.txt` SHA-256 `6eec3372…` (repo provenance ile aynı). Kernel çalıştığında: Track A (10 uzman sınıfı, kaggle31) + Track B (6 sınıf, Zenodo14), yolo11s, 960px, 80 epoch, patience 15, resume-capable; çıktılar `/kaggle/working` (best.pt + train manifest + leakage verdict).

### 5) Koordinatör çapraz kontrol bulgusu — Ekip 20 beş-dosya farkı KAPALI
Gece kontrolünde istenen 5 dosyalık fark yeniden ölçüldü: `contradictions.py`, `embedding.py`, `knowledge_pack.py` blob-birebir MATCH; `grading.py` + `orchestrator.py` farkı **entegrasyon dalı LEHİNE** (entegrasyon `retrieved_items` pre-fetch optimizasyonu ve `literadent.app` önekini içeriyor; Ekip 20 dalındaki kopyalar daha eski). → Eylem gerekmez; **PASS**.

### Engeller / açık durum (dürüst)
- V4.3 v2 `running` — tamamlandı KANITI YOK; metrik yok.
- Specialist kernel `queued` — GPU slotu bekliyor.
- #290 HEAD hâlâ ilerliyor (son `5bf5c161`, 00:40 TRT) — CI run'lar dalga dalga iptal/yeniden kuyruk; sabit HEAD yeşil CI henüz kanıtlanmadı (Team 00 takibinde).
- Roboflow 403 bot-gate + HF gated + 3 kısıtlı Zenodo kaydı sahibi onayında (değişiklik yok).
- PR #387 repo'da YOK (issue/PR 404) — emirler #287'den izlendi ([11] §6 ile tutarlı).

### Yapılmayanlar
Yeni model EĞİTİLMEDİ (iki GPU koşusu henüz bitmedi); metrik/best.pt yok; 9 üretim checkpoint'ine, main'e, production/Modal/feature-flag'lere dokunulmadı; PR #290 DRAFT kalıyor.

**Sonraki ölçülebilir teslim:** V4.3 COMPLETE olduğunda — kernels/output + artifact SHA-256 + `manifest_leakage_audit` + 80-hedef karar tablosu + (manifest tamamsa) `UNKNOWN_NO_TRAIN_MANIFEST` kapanışı; specialist kernel COMPLETE olduğunda — best.pt + mAP50/50-95 + train manifest'ler + yeni-eski karşılaştırma taslağı. Her ikisi sonuçta tek sonuç PR'ı olarak entegrasyon dalına gidecek.