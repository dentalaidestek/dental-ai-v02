# AI-MOTOR/10 — ZORUNLU İŞ TAKİBİ YANITI + EKİP TALİMATLARI — 28.12.2026

**Yanıt hedefi:** #287 "ZORUNLU İŞ TAKİBİ — 27.12.2026" yorumu, Ekip 10 bölümü.
**Yanıt formatı:** koordinatörün istediği 5 madde. Kanıtsız "tamamlandı" yoktur; her madde commit/dosya/çıktı referansı taşır.

---

## 1. Sorumlu ajan ve aktif branch + HEAD SHA

- **Ekip:** 10 — Kaggle / Vision (PR #286)
- **Branch:** `ai-motor/10-kaggle-vision-20261227`
- **HEAD (bu teslim):** bu belgenin commit'i (önceki HEAD `91ab0af5` = V4.3 düzeltmesi; `ba5e76f8` = köprü uyumluluk düzeltmesi)
- **Push durumu (dürüst):** sandbox'ta GitHub PAT yok; push denenip `could not read Username` ile reddedildi. Teslim formatı: patch + bundle (`download/0001-*.patch`, `0002-*.patch`, `dentalai-branch-10-kaggle-vision.bundle`) + bu belge. PAT sağlanırsa push tek komuttur.

## 2. Tamamlanan somut işler (commit + dosya)

| İş | Dosya | Kanıt |
| --- | --- | --- |
| **CI 2-vs-8 hatası lisans sınıflandırmasıyla çözüldü** (körlemesine 8 YAPILMADI) | `training/source_catalog.py`, `tests/test_training_sources.py` | `TrainingSource.license_lane` alanı + `commercial_training_sources()` / `research_test_sources()` / `license_lane_is_valid()` API; test artık 8 kaynağın **tam listesini sabit allowlist** olarak doğruluyor VE NC/Unknown → ticari havuz dışı bölümlemesini test ediyor |
| **Lisans matrisi** (43 kaynak: edinilebilirlik katmanı + lisans şeridi + havuz kararı) | `scripts/license_matrix.py` → `evaluation/vision/license_matrix.json` | 43 kaynak; 8 otomatik transport; **6 commercial_ok** (kaggle31 Apache-2.0, zenodo14 CC-BY-4.0, children_pano CC0, periapical_extra Apache-2.0, oral_cancer_photo Apache-2.0, oral_lesion_malignancy Apache-2.0); **2 research/test** (dental_xray_seg64 **CC BY-NC-SA 4.0**, mouth_oral_diseases **Unknown**); NC/Unknown'ın ticari havuza girişi testle kapatıldı |
| **Eğitim manifesti ↔ holdout sızıntı denetim altyapısı** (UNKNOWN_NO_TRAIN_MANIFEST kapanış kuralı makineyle uygulanır) | `scripts/manifest_leakage_audit.py`, `tests/test_manifest_leakage_audit.py` | CLI: `--train-dir`/`--train-manifest` + `--holdout` → overlap/duplicate/verdict raporu; `LEAKAGE_FREE_MANIFEST_COMPLETE` olmadan metrik yayını CI'de bloklanır (exit code 1) |
| **V4.3 gerçeği:** kernel ASLA fırlatılmadı — düzeltme kaydı | `evaluation/vision/kaggle_v43_launch.json` (schema 2 LAUNCH CORRECTION) | Önceki "queued" iddiasının kanıtları çürütüldü (kernel_id V4.2 kopyası, placeholder saat, push kanıtı yok). Kaggle API bu oturumda credsiz 401 dönerken **kesin durum doğrulaması yapılamıyor** — kimlik bilgisi verilirse `kernels/status` ile tek komutta kanıtlanır |
| **Team 00 köprü uyumsuzluğu** (benim kapsamımın entegrasyon düzeltmesi) | `vision_service/clinical_evidence_bundle.py`, `tests/test_clinical_evidence_bundle.py` | Köprü `image["findings"]` okuyor, biz `clinical_evidence` yazıyordu → birleşik motor görsel kanıtı tamamen kaybederdi. `findings` alias (aynı liste objesi) + `review_state: "unreviewed"` + 3 regresyon testi |
| **9 production checkpoint'e dokunulmadı** | `vision_service/model_manifest.py` değişmedi | diff'te dosya yok |

## 3. Çalıştırılan testler + gerçek sonuçlar

```
$ python3 -m pytest -q tests/test_training_sources.py
9 passed in 0.20s          # 2-vs-8 CI hatası lisans sözleşmesiyle kapandı

$ python3 -m pytest -q tests/test_manifest_leakage_audit.py
6 passed in 0.16s          # sızıntı/tekrar/verdict/CLI-çıkış sözleşmeleri

$ python3 -m pytest -q tests/test_vision_registry.py tests/test_baseline_notebook.py \
      tests/test_tooth_evidence.py tests/test_clinical_evidence_bundle.py \
      tests/test_baseline_test_harness.py
37 passed in 0.43s         # vision paketi + 3 yeni köprü-uyum testi (önceki tur)
```
CI bağlantısı: push yapılamadığı için Actions tetiklenmedi; yukarıdaki çıktılar entegre çalışma ağacının gerçek koşularıdır (kopyala-yapıştır, yürütülmüş hali dosyada).

## 4. Açık engeller + gereken erişim/karar + çözüm tarihi

1. **Kaggle kimlik bilgisi (kritik yol):** V4.3 fırlatması VE `kernels/status` doğrulaması için geçerli Kaggle token bu oturuma verilmeli (sandbox geri dönüşümünde eski `/tmp/.kagglecred` silindi). **Çözüm:** token sağlandığı gün — notebook içeriği hazır (`kaggle_check/dentalai_v43_notebook.txt`), tek eksik `kaggle kernels push`. Token gelmeden eğitimi "başlatıldı" diye yazmam; koordinatör raporu da aynısını yapmalı.
2. **UNKNOWN_NO_TRAIN_MANIFEST:** denetim altyapısı hazır; kapanması için (a) V4.3 eğitim görüntülerinin indirilmiş kopyası + (b) kilitli 564 hash'in dosyası gerekiyor. (b) holdout hash seti repo içinde dosya olarak yok (yalnız embedded Kaggle artifact'te) — **koordinatör/sahip, hash setini `evaluation/vision/` altına koymalı veya hangi artifact'ten üretileceğini onaylamalı.** Tahmin: token + hash seti geldiğinde aynı gün.
3. **GitHub PAT:** push + PR #286 güncellemesi + #287'ye bu yanıtın yorum olarak düşülmesi için. Tahmin: PAT sağlanınca dakikalar.

## 5. Bir sonraki ölçülebilir teslim

Token sağlanırsa: (1) V4.3 fırlatma + `kernels/status` çıktısıyla kanıt; (2) eğitim görüntü manifesti + 564 hash karşılaştırması → `LEAKAGE_FREE_MANIFEST_COMPLETE` raporu; (3) push + PR #286 güncellemesi + bu belgenin #287'ye yorum olarak işlenmesi. Token gelmezse: ticari havuzun 6 kaynağı için indirme+havuz birleştirme planını (boyut/bant genişliği maliyetiyle) bir sonraki ölçülebilir teslim olarak sunarım.

---

# EKİP TALİMATLARI — diğer ekiplerin eksikleri için (bu belge #287'ye yorum yapıldığında bağlanır)

## Ekip 00 — Koordinasyon (PR #290)

1. **`docs/AI_MOTOR_INTEGRATION.md` §6/§10 düzeltmesi (ŞİMDİ):** "80x80 V4.3 koşusu başlatıldı ama tamamlanmadı" ifadesi yanlıştır — kernel **hiç fırlatılmadı** (kanıt: `evaluation/vision/kaggle_v43_launch.json` schema 2). Raporda "hazırlık tamam, fırlatma yapılmadı" olarak düzeltin.
2. **Köprü testinizi gerçek çıktıyla koşun (ŞİMDİ):** `tests/test_unified_engine_bridges.py` örneği uydurma zarfla geçiyor; gerçek `vision_service.clinical_evidence_bundle.clinical_evidence_bundle()` çıktısıyla koşulunca `image["findings"]` anahtarını bulamıyordu (0 bulgu — sessiz kanıt kaybı). Benim tarafımda `findings` alias + `review_state` eklendi; sizin tarafınızda **testi gerçek çıktı üreticisine bağlamanız** kalıyor (regresyon testlerim: `tests/test_clinical_evidence_bundle.py::Team00BridgeCompatTests`).
3. **564 holdout hash setini dosyalaştırın:** Ekip 10'un sızıntı denetimi (`scripts/manifest_leakage_audit.py`) hazır ama hash seti repo içinde erişilebilir bir dosyada değil. Hash setini `evaluation/vision/` altına koyun veya hangi embedded artifact'ten üretileceğini yazın; aksi halde UNKNOWN_NO_TRAIN_MANIFEST hiçbir ekipçe kapatılamaz.
4. **Birleşik PR #290 için tam CI kanıtı** (sizin emriniz): ekip başına yeşil CI birleşik ağaç için kanıt değildir; 15 commit'lik ağaçta tam `vision48-ci` + `voice-regression` koşusunu Actions'ta tetikleyip PR'a bağlayın.
5. **SPECIALTY_KEYS 23 + RAG 13 yönlendirme sözleşmesi:** 23 anahtar kararı ile mevcut `clinical_rag_router`'ın 13 uzmanlık listesi arasındaki dönüşüm haritasını `app/unified_engine_bridges.py`'de belgelenmiş tabloya bağlayın (adaptör alias'ları zaten var; eksik olan dokümandaki açık referanstır).

## Ekip 20 — Specialist/Academic (PR #291)

1. **`surgical_disease` yönlendirme (top1 0,05):** konu terim indeksine genel-tıp sözcükleri yerine uzmanlık-ayırt edici sinyaller ekleyin; mevcut 1000 soruluk kapalı sınavda top1/top3 vaka-bazlı yeniden ölçün, gerileyen uzmanlık 0 kalmalı.
2. **9 OCR başarısız dosya:** dosya dosya sınıflandırma tablosu (5 Adli tıp JPG, 3 İlk yardım, 1 şifreli sdocx) + her biri için yeniden işleme yöntemi (JPG → OCR ön işlemi; sdocx → şifre çözüm kararı sahibin). SharePoint 4. Sınıf 403 engel olarak kalmaya devam etsin; içerik uydurma YASAK.
3. **Gold-standard vaka paketi:** 100 çoklu-uzmanlık vakasını uzman değerlendirme şablonuna taşıyın (her vaka: kesin tanı alanı, beklenen uzmanlık zinciri, ölçülebilir doğruluk kriteri). "104.459 soru" başarı metriği olarak yazılmayacak.
4. **verified=0 muhasebesi:** kaynak envanter / çıkarım / yapılandırma sayılarını (218/209/9/9.646/18.762) raporlarda her zaman ayrı sütunlarda tutun; doğrulanmamış içerik klinik bilgi diye sunulmayacak.

## Ekip 30 — Voice/Clinical (PR #289)

1. **Şema 1.1 önerisi (sizin emriniz):** PLANNED/HISTORICAL DataState, FAMILY/OTHER konuşmacı, FDI ilişkisi, RISK_FLAG/EntryKind için geriye uyumlu master şema taslağı + round-trip testleri. Master `app/clinical_evidence_bundle.py`'yi değiştirirken şema sürümünü 1.1.0'a taşımayı ve 00 ile birlikte PR'lamayı unutmayın.
2. **Ölçüm dürüstlüğü:** 116 senaryo/232 koşu offline-mock kanıtıdır; canlı performans iddiasına dönüşmez. Sağlayıcı anahtarı yoksa "canlı koşu engelli (anahtar yok)" olarak raporlayın.
3. **Vision-side uyum:** benim bundle'ım artık `image["findings"]` alias'ı taşıyor — `ai_motor/vision_adapter.py` varsa aynı anahtarı okumaya güncelleyin; testlerinizi gerçek vision bundle çıktısıyla bir kez koşun.

---

**Release kapısı kabul:** hiçbir PR otomatik merge edilmez; main/production/Modal checkpoint'leri/migration/flag'ler değişmedi. 9 production checkpoint'e dokunulmadı.
