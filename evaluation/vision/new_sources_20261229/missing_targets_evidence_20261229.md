# Eksik hedefler — yeni veri kanıt tablosu (2026-12-29)

Görev referansı: #287 2026-12-28 ikinci teknik denetim §2 — *"Veri açığı kapatma — her hedef için veri teslim edin"* ve
sahip emri: *"mevcut sistemlerde eksik olan işlere … eksik olan işler için veriler bul; zaten bulunmuş işler değil."*

Aşama modeli (denetim §7): `DISCOVERED → PAGE_VERIFIED → FILE_DOWNLOADED → LICENSE_VERIFIED → ANNOTATION_AUDITED → HASHED → TRAIN_ELIGIBLE`.
Aşağıdaki satırlar yalnızca KANITLA ulaşılan aşamaları içerir.

## Kanıt tablosu

| Hedef | Kaynak (yeni) | Ham dosya indirildi mi | Görüntü | Pozitif anotasyon | Raw → canonical eşleme | Modality | Lisans | SHA-256 | Train/val/holdout kesişimi | Karar |
|---|---|---|---|---|---|---|---|---|---|---|
| PERIAPICAL_RADIOLUCENCY (endo başarısızlık) + ENDO_POST takviyesi | `apico_715` — Mendeley `9d8mcyp284` (Kaggle pinned: `cihanakak47/dentalai-apico715`) | EVET (zip 188.112.647 bayt, tek dosya) | 715 panoramik JPG (+1.729 kırpılmış tek-diş PNG + per-image CSV) | sınıf1 (apikoektomi gerekli) 85 kutu / 68 dosya; sınıf0 (RCT yapılmış diş) 2.056 kutu / 535 dosya | sınıf1 → PERIAPICAL_RADIOLUCENCY (endodontik başarısızlık kanıtı); sınıf0 → ENDO_POST | PANORAMIC | CC BY 4.0 (sayfada gözlendi) | zip SHA-256 API ile birebir | ∩ kilitli 564 holdout = **0/2.444 görüntü** | TRAIN_ELIGIBLE adayı; 68 hasta-ayrı pozitif ≥ 15+15 → PERIAPICAL_RADIOLUCENCY kilitli test uzatma ADAYI (yeniden kilitleme SAHİP kararı) |
| PAI 5 derece (şiddet derecelendirmesi) | `panoramic_apical_3926` PAI anotasyonları — Mendeley `kx52tk2ddj` v3 (Kaggle pinned: `cihanakak47/dentalai-apical3926-pai-annotations`) | EVET — 17.004/17.004 anotasyon XML'i (görüntüler 16.995 jpg / 8,31 GB — kernel içi indirme planlandı) | 3.926 panoramik kaynak (17.004 anotasyon dosyası) | 29.219 kutu, 3 ordinal sınıf: PAI-3 18.547 / PAI-4 7.597 / PAI-5 3.075 | PAI-3/4/5 → PERIAPICAL_RADIOLUCENCY + `PAI_SEVERITY_HELPER` (ordinal şiddet; 1-2 sağlıklı aralık anotasyonsuz) | PANORAMIC (periapikal bölge) | CC BY 4.0 (sayfa v3 canlı + dosya düzeyinde doğrulandı) | 17.004/17.004 XML SHA-256 birebir | Görüntü tarafı kernel içi yapıldığında 564-hash denetimiyle sınanacak (fail-closed) | İlk halka açık PAI-şiddet GT'si; görüntü çekimi + sızıntı denetimi sonrası TRAIN_ELIGIBLE |
| PERI_IMPLANT_BONE_LOSS / yeni kabiliyet: implant markası | `implant_system_300` — Mendeley `2ghjcpwphd` (Kaggle pinned: `cihanakak47/dentalai-implant-system-300`) | EVET — 607/607 dosya | 300 periapikal radyograf | 397 implant kutusu; 6 marka sınıfı: ITI 95, Astra 74, Bego 68, Bicon 62, MIS 56, Nobel 42 | marka kutusu → IMPLANT (mevcut canonical); PERI_IMPLANT_BONE_LOSS'a eşleme YOK | PERIAPICAL | CC BY 4.0 (sayfa + dosyalar) | 607/607 SHA-256 birebir | ∩ kilitli 564 holdout = **0/300** | YENİ KABİLİYET (implant sistemi tanıma) TRAIN_ELIGIBLE; PERI_IMPLANT_BONE_LOSS **hâlâ DATA_INSUFFICIENT** — kemik-seviyesi geometri GT'si yok (dürüst kayıt) |
| TMJ: CONDYLAR_FLATTENING / CONDYLAR_EROSION | araştırma yapıldı | HAYIR — halka açık kanıt yok | — | — | — | PANORAMIC | — | — | — | **DATA_INSUFFICIENT sürüyor**: Pekince 2025 (Diagnostics, 3.875 kondil görüntüsü) veri-beyanını halka açmamış; Mendeley `h9kj7xg4y4` yalnız 7 örnek PNG (GT değil); TMJ-OD3D (1.043 CBCT) modality uyumsuz + SciDB sayfası sandbox'tan 404. Roboflow TMJ projesi bot-koruma altında (sahip tarayıcı eylemi). |
| UNDERFILLED / OVERFILLED_ROOT_CANAL + BROKEN_ENDO_INSTRUMENT | araştırma yapıldı | HAYIR | — | — | — | — | — | — | — | **BEKLEMEDE**: RCT-PEARL (Zenodo 20284981) kısıtlı erişim — sahip onayı; Fırat Üniversitesi 830 pano/1.668 dolgu seti (5 etiket: adequate, deficient condensation, **short filling**, **separated instrument**, non-homogeneous) "minimal dataset" linki henüz doğrulanamadı (MDPI sayfası denetim sırasında kesildi). İz sürme listesi açık. |

## Kaggle sabitleme (pinned) durumu

Üç pinned veri seti `cihanakak47` hesabı altında oluşturuldu ve READY:
- `cihanakak47/dentalai-implant-system-300` (özel)
- `cihanakak47/dentalai-apico715` (özel)
- `cihanakak47/dentalai-apical3926-pai-annotations` (özel; 17.004 XML + manifest + denetim raporu)

Kanıt dosyaları: `implant_2ghjcpwphd_audit.json`, `apico_9d8mcyp284_audit.json`, `apical3926_pai_audit.json` (bu dizin).

## Dürüst sınırlar

- Görüntülerin tamamı henüz sandbox'a çekilmedi (8,31 GB); `panoramic_apical_3926` için görüntü taraflı sızıntı denetimi kernel içinde yapılacaktır — o denetim geçmeden TRAIN_ELIGIBLE yazılmaz.
- `implant_system_300` yeni bir hedef değil, mevcut IMPLANT kabiliyetini marka sınıflandırmasıyla zenginleştirir; PERI_IMPLANT_BONE_LOSS hedefi kapanmamıştır.
- Yeni eğitim koşusu yalnız manifest + sızıntı denetimi + pinned sürümlerle başlatılır; kuyrukta olan `dentalai-vision48-specialists-eval-v1` v2 bitmeden eşdeğer ikinci kernel açılmaz (denetim kuralı).
