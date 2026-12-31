# INTEGRATION REGISTRY v2 — Görsel Hattı + Bilgi Tabanı TEK KAYIT
Üretim: entegrasyon motoru v2 `2026-12-31T21:47:52Z` · A zinciri kanıtı: `integration_registry_v1.json` (commit 730ba9d6) · B zinciri kanıtı: `specialists_knowledge/manifest.json + birlesik_sayilar.json + coverage_matrix.md` (semantic-knowledge-20261229 dalı) + bağımsız satır sayımı (units_bağımsız_sayım.json).

## ZİNCİR B — BİLGİ TABANI (senin eklediğin klasörlerden işlenen)
### Kaynak → çıktı akışı
**3 Yandex Disk klasörü** (218 dosya, 209 çıkarılan, 217 konu; SharePoint '4. Sınıf' klasörü 403 = GAP) → **9,646 units_full bilgi birimi** (her alt başlık için kaynak metnin tamamı — deterministik, örneklemesiz, LLM'siz) + 774 özet birim + 47 resmî belge birimi.

### LiteraDent referans katmanı (https://literadent.com — sha pin'li HTML)
| Katman | Kayıt sayısı | Bağımsız sayım |
|---|---|---|
| Hastalık dizini (522 dental + 1,592 sistemik) | **2,114** | hastalik_dizini.jsonl |
| Hastalık madde/cümle | **42,109** | (madde düzeyinde dayanak 18,943 = %45; açık erişim tam metinden doğrulanmış 4,035) |
| Hastalık künye | **3,678** (16 tekrar birleştirildi) | hastalik_kunyeler.jsonl (2.4MB) |
| Benzersiz kaynak (9,345 Europe PMC + 7 mevzuat + 1) | **9,353** | açık erişim 3,285 |
| İlaç eşleme | **2,227** | ilac_esleme.jsonl |
| İlaç ürün belgesi (KÜB 923 + openFDA 1,029 + EMA 264 + HC 289) | **2,505** | 4 resmî otorite |
| Hastalık↔ilaç bağı (K1/K2/K3) | **1,785** (928 benzersiz ilaç) | 16 birim |
| Tedavi referansı (109: 72 DOĞRULANDI / 17 KISMEN / 20 OLAMADI) | **109** | dosyada 72 (DOĞRULANDI dilimi) ✓ |
| Yöntem birimi | **16** | ✓ |
| K3 dış otorite | MeSH/MED-RT/RxNorm/openFDA | 958 hastalık → 7,190 ilişki; 18,322 RxNorm kavram |

### 19 uzmanlık units katmanı — bağımsız yeniden sayım (72 dosya, 14.3 MB indirildi, satır satır)
units_full **9,646** (manifest iddiası 9,646 — **birebir ✓**) · units_references **8,263** + yontem 16 = 8,279 (manifest 8,279 — **birebir ✓**) · units 774 · official 47 · tedavi 16 ✓ · tedavi_referansi 72 ✓ · **jsonl toplam 18,834 kayıt**.

En büyük katkılar: surgical_disease 4,513 referans + 166 full · orthodontics 2,201 full · oral_diagnosis_radiology 1,706 full + 352 referans · restorative 1,019 · protetik 786 · farmakoloji 668 full + 2,383 referans · pedodonti 623 · periodontoloji 604.

### dental_rag (main dal)
122 kılavuz kartı (17 uzmanlık: ADA/ESE/AAOMS/WHO/AAE…) + semantic modüller: academic_semantic_retrieval.py, dental_knowledge_graph.py, dental_knowledge_relations.py, dental_semantics.py

## ZİNCİR A — GÖRSEL EĞİTİM HATTI (v1'den: hepsi guard'lı)
- **PAI-v2**: 6,088 benzersiz görüntü (apical3926 3,924 poz/21,833 kutu; DENTEX 115/555; kaggle31 800/700; apico 55) — val mAP50 0.3141, G1-G5 PASS, checkpoint 1fd1a22b…
- **core31-v5 Track A**: 6,132 manifest görüntüsü (2,222 poz + 222 neg + 404 + 110; vzrad2 2,692 yeni) — val mAP50 0.5299, checkpoint 4e1893d1…
- **Kilitler**: v1 564 ⊂ v2 654 (bağımsız yeniden hesap ✓, sızıntı 0) · **Eval**: eval-v6 (4 hedef × 30 vaka, v5-core 3/4 hedefte zayıf — başarı beyanı YOK) + eval-pai-presence-v2 (30 vaka, TP 2→0 GERILEME — başarı beyanı YOK)
- **pai-v3**: v5 stage 1-4 OK → stage 5 pl916 FAIL-CLOSED (eğitim başlamadı, metrik yok)

## NET SAYI — işlenen gerçek bilgi
| Katman | Sayı |
|---|---|
| Görsel eğitim havuzları (2 model, guard'lı) | **12,220** (6,088 + 6,132 — farklı hedefler, iki ayrı havuz) |
| Bilgi tabanı deterministik birim (units_full) | **9,646** |
| Bilgi tabanı özet + resmî birim | **821** (774 + 47) |
| Referans birimler (8,263 + 16 + 16 + 72) | **8,367** |
| LiteraDent web kaynak katmanı (2,114 kayıt / 3,678 künye / 2,227 eşleme / 42,109 madde) | **50,128** kayıt-madde düzeyi |
| İlaç ürün belgesi | **2,505** |
| Kilitli eval vakaları (4 hedef × 30 + 30) | **150 vaka** |

**Manifest uyum denetimi: 4/4 birebir ✓** (units_full, units_references, tedavi, yöntem; tedavi referansı 72=DOĞRULANDI dilimi).
