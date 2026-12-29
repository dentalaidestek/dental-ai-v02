# PAI-PRESENCE V2 + eval-v4/v5-tracka sonuçları (2026-12-29)

**Dal:** `ai-motor/10-kaggle-vision-20261227` · **Yazan:** Ekip 10 (Kaggle vision) · main'e dokunulmadı

## 1) Yeni eğitim FIRLATILDI: `dentalai-vision48-specialists-pai-v2` (v1, QUEUED)

**Gerekçe:** eval-v3'te `PERIAPICAL_RADIOLUCENCY` presence zayıf — eski-yeni 2/15 → 4/15
(TP), loc=0.0; OOD apico_715 sınıf1 38/68 (0.559). Mevcut ordinal model **tek kurum**
(apical3926). Bu eğitim İKİNCİ bir model üretir: `vision48_pai_presence_v2_best.pt`
— binary presence, ÇOK KURUMLU havuz. Ordinal model değişmedi (şiddet görevi sürer).

**Eğitim havuzu (4 kaynak; hepsi kutu-etiketli; kilit-dışı fail-closed hash):**

| Kaynak | Rol | Not |
| --- | --- | --- |
| apical3926 (pai_yolo, pinned) | temel | PAI 3/4/5 → presence düzleşmesi |
| apico_715 sınıf 1 | pozitif takviye | YALNIZ train bölmesi (test bölmesi OOD disiplini gereği eğitimde yok); 85 kutu |
| DENTEX 'periapical lesion' | pozitif + negatif | fully-labeled alt küme; etiketli-ama-periapical'sız görüntü negatif |
| kaggle31 'Periapical lesion' (sınıf 7) | in-distribution pozitif + negatif | kilitli 15+15 vaka bu kaynaktan → kilit hash'leri fail-closed DIŞLANIR |

**Lisans yetkisi (kullanıcı, 2026-12-29, birebir):** "Lisansların bir önemi yok hepsinin
iznini aldım ben de var izinler kullanabilirsiniz lisans gözetmeksizin" — DENTEX dahil
tüm kaynaklar eğitim amaçlı serbest; lane kaydı korunur.

**Guard'lar (fail-closed):** G1 dört kaynak >0 katkı + train/val'de pozitif VE negatif >0;
G2 hazırlanan havuz ∩ (lock v1 ∪ lock v2) = 0 — kopyalanan dosyalar DİSKTEN yeniden
hash edilir; G3 kaynak-bazlı manifest; G4 örneklem etiketleri dolu; G5 final val mAP50
> 0 değilse kernel ERROR ile biter (T_VAL_ZERO tekrarı imkânsız); G6 süre disiplini
(epochs = clamp(285k/havuz, 30, 45)).

**İtiş:** 2026-12-29T08:16Z, version 1, kernelId 155950449, GPU. Not: Kaggle "batch GPU
session count 2" limiti nedeniyle eval-v4/v5-tracka tamamlanana dek beklendi (otomatik
yeniden deneme betiğiyle), slot açılınca itildi.

## 2) eval-v4 COMPLETE — Tufts T-düzeltilmiş model (dürüst sonuç: hâlâ zayıf)

`cihanakak47/dentalai-vision48-specialists-eval-v4` COMPLETE (~08:05Z). Tufts-v2
yeniden eğitimi (G1-G4 PASS, val mAP50 0.055) kilitli havuzda conf=0.5'te HÂLÂ yetersiz:

| Hedef (lock v2, 15+15) | TP | TN | loc | Karar |
| --- | --- | --- | --- | --- |
| PERIAPICAL_RADIOPACITY | 0/15 | 15 | 0.0 | TRAIN |
| JAW_RADIOPAQUE_LESION | 0/15 | 15 | 0.0 | TRAIN |
| JAW_RADIOLUCENT_LESION | 0/15 | 15 | 0.0 | TRAIN |

Yorum: Tufts kaynak havuzu (742 görüntü) bu 3 hedef için yetersiz; yeniden eğitim val'de
sıfır-olmayan sinyal üretti (mAP50 0.055) ama conf=0.5 kilitli havuz eşiğine ulaşmıyor.
T_VAL_ZERO düzeltmesi GEÇERLİ (sessiz sıfır tekrar etmedi); kalan sorun veri hacmi.
OOD apico bölümü bu koşuda BLOCKED kaydedildi (apico veri seti bu kernel'e bağlanmadı —
dürüst kayıt; PAI OOD zaten eval-v3'te yayımlandı).

## 3) eval-v5-tracka COMPLETE — İLK PANORAMİK SPECIALIST ACCEPT

`cihanakak47/dentalai-vision48-specialists-eval-v5-tracka` COMPLETE (~08:04Z).
Track A v4 (apico_715 takviyeli `vision48_core31v3_best.pt`, SHA
`664a7d54…7975bc`) kilitli havuzda (570 vaka / 564 hash; v2 koşusuyla 549 paylaşımlı,
havuz özdeşlik denetimi 4/4 hedef PASS):

| Hedef (15+15) | Eski (V4.2 baz) | Track A v4 | Karar |
| --- | --- | --- | --- |
| RESIDUAL_ROOT | TP 0, loc 0.0 | **TP 13, TN 14, FP 1, loc 0.867** | **ACCEPT** |
| ORTHODONTIC_APPLIANCE | TP 0, loc 0.0 | TP 9, TN 15, loc 0.60 | TRAIN |
| ENDO_POST | TP 0, loc 0.0 | TP 7, TN 15, loc 0.40 | TRAIN |
| TOOTH_FRACTURE | TP 0, loc 0.0 | TP 0, TN 15, loc 0.0 | TRAIN |

**Kilometre taşı:** RESIDUAL_ROOT projede **ilk panoramik specialist ACCEPT'ü** aldı
(eşik: TP≥13, TN≥13, loc≥0.8). Toplam 80 hedef tablosunda ACCEPT: 2 (RESIDUAL_ROOT +
önceki intraoral TOOTH_DISCOLORATION), TRAIN 15, TEST_DATA_INSUFFICIENT 62.
Sızıntı denetimi: `LEAKAGE_FREE_MANIFEST_COMPLETE` (3.434 train hash ∩ 564 kilit = 0;
manifest SHA doğrulandı). TOOTH_FRACTURE iyileşmedi — kaggle31 sınıf 14 takviyesi
yetersiz; PAI-presence modeliyle aynı yaklaşım (çok-kurumlu takviye) sonraki aday.

## 4) Sırada ne var

- PAI-v2 eğitimi (QUEUED, ~5-6 saat bütçe) → tamamlandığında manifest + guard
  doğrulaması → `vision48_pai_presence_v2_best.pt` için kilitli havuz eski-yeni
  karşılaştırması (eval-v6) hazırlanacak.
- Kullanıcının doğruluk hedefi için zayıf hedeflere çok-kurumlu takviye deseni
  (bu kez PAI) uygulanıyor; aynı desen TOOTH_FRACTURE / T hedefleri için tekrar
  değerlendirilecek.
