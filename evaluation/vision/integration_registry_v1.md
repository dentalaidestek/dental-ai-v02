# INTEGRATION REGISTRY v1 — Net Sayılar ve Birleşiklik Durumu
Üretim: entegrasyon motoru `2026-12-31T21:35:20Z` · Tüm sayılar kanıt dosyalarından okundu (uydurma yok).

## 1) NET SAYI: ne kadar veri işlendi?
| Havuz | Kapsam | Sayı | Kanıt |
|---|---|---|---|
| PAI-v2 eğitim havuzu | train 5175 (poz 4108 / neg 1067) + val 913 (poz 725 / neg 188) | **6088 benzersiz görüntü** | pai_v2_manifest_summary |
| core31-v5 Track A manifest | train 2222+222, valid 404, test 110 | **6132 manifest görüntüsü** | v5_training_manifest + leakage_audit |

Kaynak bazlı işlenen (guard'lı): apical3926 3924 poz (21833 kutu) · apico_715 55 poz · DENTEX 115 poz / 555 neg (157 PL kutu) · kaggle31 800 poz / 700 neg · vzrad2 934 dosyaya merge + 2692 yeni görüntü · pl916 0 (çözülemedi).

**"100 binlerce" düzeltmesi:** Guard'lı kanıtlarda yüz binlerce işlenmiş görüntü YOK. En büyük ham 'available' rakamı kaggle31: 2286 poz + 11299 neg = 13585 (bunların yalnız 1500 tanesi havuza alındı). İşlenmiş ve guard'lı iki havuz binlik mertebede.

## 2) Kilit havuzları (bağımsız yeniden hesap)
| Kilit | İddia | Yerinde hesap | Dosya sha eşleşme |
|---|---|---|---|
| lock_v1_564 (ARŞİV) | 564 | 564 | True |
| lock_v2_654 (AKTİF) | 654 | 654 | True |

v1∩v2 = 564 (v1, v2'nin alt kümesi: True) · birleşim 654 · apical3926 manifest 3865 hash kesişimi: v1=0, v2=0 (LEAKAGE_FREE iddiasıyla uyumlu).

## 3) Modeller (checkpoint sha pin'li)
| Model | Checkpoint | val mAP50 | Guard | Kilitli havuz davranışı |
|---|---|---|---|---|
| PAI presence v2 | 1fd1a22b2858567d… | 0.3141 | G1-G5 PASS | 30 kilitli vakada TP 0 / eski V4.3 TP 2 — **GERILEME**, başarı beyanı YOK |
| core31 v5 Track A | 4e1893d1cc981506… | 0.5299 | G1-G5 PASS | ENDO_POST TP 5 (eski core31v3: 7) — v5-core 3/4 hedefte daha zayıf, başarı beyanı YOK |

## 4) pai-v3 hattı (5 kaynak PANORAMIC PAI)
v1-v4 error (fail-closed doğru çalıştı) → **v5: stage 1-4 OK** (apical3926 3924 poz; apico 55; DENTEX 115 poz/555 neg — COCO düzeltmesi işledi; kaggle31 800 poz/700 neg) → **stage 5 FAIL-CLOSED: pl916 'periapical' sınıfı çözülemedi**. Eğitim başlamadı, metrik yayınlanmadı.

## 5) Birleşik mi, dağınık mı?
**Motor öncesi: DAĞINIKTI** — 2 ayrı eğitim havuzu, 2 kilit dosyası, 3 ayrı eval kanıt seti, 5+ ayrı manifest; ortak disiplin (kilit v2 + guard'lar) birleşikti ama tek kayıt yoktu.
**Motor sonrası: BİRLEŞİK** — bu dosya + integration_registry_v1.json tek kayıtta: modeller (sha pin'li), kilitler (bağımsız yeniden hesap), eval zincirleri (eski-yeni), pai-v3 hata zinciri (diag kanıtlı), kaynak muhasebesi.
