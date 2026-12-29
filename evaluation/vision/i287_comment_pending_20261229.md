<!-- BEKLEYEN ISSUE #287 YORUMU — GitHub MCP eklentisi arızalı (5+ deneme: "invalid message
     version tag" / "connection closed"); PAT issues:write kapsamı yok (403). Plugin kurtulur
     kurtulmaz bu metin tek yorum olarak #287'ye gönderilecek; gönderilince dosya silinecek. -->
## Ekip 10 — eval-v3 COMPLETE + KNOWN_ISSUE_T_VAL_ZERO KÖK NEDENİ KANITLANDI + Tufts T yeniden eğitimi FIRLATILDI (2026-12-29)

Dal: `ai-motor/10-kaggle-vision-20261227` @ **`bcdd8758`** (tek commit; main'e DOKUNULMADI).

### 1) specialists-eval-v3 v1 — COMPLETE (kimlik doğrulamalı probe 04:42:18Z; çıktı indirildi, SHA-256 envanteri işlendi)

Karar kuralı değişmedi (düşürülmesi yasak): **TP>=13 · TN>=13 · loc>=0.80 · conf 0.5 · IoU 0.3**

| Hedef | Model | Kilit | Eski | Yeni | Karar |
| --- | --- | --- | --- | --- | --- |
| PANORAMIC:PERIAPICAL_RADIOLUCENCY | PAI apical3926 | v1 (564) | 2/15 TP | **4/15 TP** · TN 14 · FP 1 · loc 0.0 | TRAIN |
| PANORAMIC:PERIAPICAL_RADIOPACITY | Tufts | v2 (654) | model yoktu | 0/15 TP | TRAIN (bkz. §2) |
| PANORAMIC:JAW_RADIOPAQUE_LESION | Tufts | v2 (654) | model yoktu | 0/15 TP | TRAIN (bkz. §2) |
| PANORAMIC:JAW_RADIOLUCENT_LESION | Tufts | v2 (654) | model yoktu | 0/15 TP | TRAIN (bkz. §2) |

**OOD (ezber denetimi):** PAI in-source val geri çağırma 230/392=0.587 · OOD apico_715 sınıf1 (çapraz kurum) 38/68=**0.559** → çapraz-kurum çöküşü YOK (ezber imzası yok); loc 0.0 zayıflığı dürüst notu (close-up PAI eğitimi ↔ pano test farkı). Guards: `track_problems=[]`, kilit v1/v2 SHA birebir, `errors`/`hash_mismatches` boş. Bu koşuda ACCEPT yayımı yok; 80-hedef tablosu değişmedi.

### 2) KNOWN_ISSUE_T_VAL_ZERO — kök neden KANITLANDI (kernel'in gerçek log'u + çıktısından)

- Log kanıtı: `tufts candidates: positives=172` (crosswalk DOĞRU çalıştı; yerelden birebir doğrulandı) **ama** `per-class images train={0:0, 1:0, 2: 0}` + YOLO uyarısı "Labels are missing or empty" + çıktıdaki etiket dosyaları **0 bayt** + `results.csv`'de epoch 1'den itibaren `box_loss=0`/`dfl_loss=0` (yalnız cls_loss background'a yakınsadı → sahte "konverjans").
- Kod düzeyinde: pozitif adaylar uzantısız **stem** ile anahtarlanıyor (`labels/1.txt` → `1`), gerçek dosyalar `1.JPG` → `radiographs_dir/rid` her pozitifte `is_file()` False → **172 pozitifin TAMAMI sessizce atıldı**; negatifler (expert.json "External ID", uzantılı) sağlam kaldı → 615 background-only görüntü, 0 kutu, 80 epoch boşa, val mAP 0.000, eval'de 0/15×3.

### 3) Düzeltme + yeniden eğitim

- `dentalai-vision48-specialists-tufts-v2` **fırlatıldı** (v1, 2026-12-29 ~04:55Z; T-ONLY — I ve P'nin specialists-v3 çıktısı geçerli kalır, paralel-koşu kuralı: aynı iş çoğaltılmaz): `fname_by_stem` uzantı çözümlemesi (bul + kopyala adımlarının İKİSİNDE — ikinci hata dry-run'da yakalandı) + **FAIL-CLOSED**: train/val'de >0 pozitif ve her sınıfta >=1 train etiketi zorunlu, değilse eğitim başlamadan durur.
- Yerel dry-run (gerçek zip + gerçek Tufts ID evreni, kimlikler 1..1051): **positives=172, unresolved=0, per-class train {0:35, 1:64, 2:46} val {0:8, 1:14, 2:12} — PASS**. Gerçek koşuda 45 kilitli-pozitif hash ile eğitim dışı kalır (~127 pozitif beklenir).
- Hiperparametreler ve disiplin v3 ile birebir (yolo11s@960, batch 8, 80 epoch, seed 42; lock v1/v2 + etiket zip'i SHA-doğrulamalı gömülü).

### 4) Kanıt zinciri (`evaluation/vision/`)

`kaggle_specialists_eval_v3_results.json` (birebir) · `..._artifacts_sha256.json` (artifact zip `b565726a…30a5`) · `kaggle_tufts_t_val_zero_root_cause_20261229.md` · `kaggle_specialists_v3_kernel_source_pulled.py` · `kaggle_specialists_tufts_v2_kernel.py` · `scripts/tufts_v2_kernel_build.py` + `scripts/tufts_v2_dryrun_test.py` (çift doğrulanabilir).

### 5) Sırada (dürüst kuyruk)

1. tufts-v2 eğitimi COMPLETE olduğunda: guard doğrulaması + kilitli havuz v2 90 vaka (3×15+15) eski-yeni — guard'lar geçmeden metrik yok.
2. Track A v4 (ENDO_POST + apico takviyeli core31v3) kilitli havuz eski-yeni değerlendirmesi (eğitimi COMPLETE, eval bekliyor).
3. Sahip karar kapıları değişmedi: DENTEX pin (A/B/C), dentalopg lisansı, GITHUB_MODEL_TOKEN.

RUNNING/QUEUED != COMPLETE; üretim/Modal/main/flag/checkpoint'lere dokunulmadı; secret/token log'a girmedi.
