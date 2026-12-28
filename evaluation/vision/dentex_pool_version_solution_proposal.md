# DENTEX havuz kimliği sürüm farkı — çözüm önerisi (SAHİP TALİMATI maddesinin teslimi)

**Talimat:** "Altı görüntülük DENTEX havuz sürüm farkını çözüm önerisiyle belgeleyin. Veri
sürümü/pool kimliği sabitlenmeden bu altı vaka için çapraz koşu karşılaştırması veya 'sıfır
drift' iddiası kullanmayın. Kilitli test setini değiştirmek koordinatör/sahip kararı olmadan
yapılmayacak." (Sahip Talimatı, 28.12.2026, Ekip 10)

## 1. Sorun ve kök neden (kanıtlı)

- V4.2 kilitli havuzu (564 hash, filed lock SHA-256 `6eec3372…`) ile V4.3 v2 yeniden kurulan
  havuz arasında **6 hash farkı**: 558/564 ortak, identity_ratio 0.9894
  (`kaggle_v43_v2_pool_identity_audit.json`).
- **Kök neden:** DENTEX verisi Kaggle'da en az iki farklı dataset varyantı altında bağlı:
  V4.2 kuruluşu `truthisneverlinear/dentex-challenge-2023` varyantını kullandı
  (`quadrant_enumeration` + `unlabelled` klasörleri); v2 yeniden kuruluş `dentex-challenge-2023`
  varyantına düştü (`quadrant` + `quadrant-enumeration-disease`). İki varyantın dosya takımları
  farklı; havuz kurucu dosya seçtikçe aynı hedef sınıf (DEEP_CARIES pozitif) için farklı
  görüntüler seçti: orijinalde train_596/603/490/97/397/682, v2'de train_694/691/371 + 3.
  Dosya ADLARI aynı şablonda ama içerik → SHA-256 farklı.
- DENTEX'in lisans durumu katalogda `research_only` (Zenodo CC-BY-4.0 ile HuggingFace aynası
  CC BY-NC-SA 4.0 çakışması — `training/source_catalog.py` `dentex_zenodo_2023` girdisi);
  bu öneri lisans şeridini değiştirmez.

## 2. Patlama yarıçapı — BUGÜN yeni doğrulandı (ek kanıt)

`evaluation/vision/dentex_drift_blast_radius_check.json` (bu teslimle birlikte):

- Lockedpool eval v1'in **180 vaka kaydının tamamı** tarandı: 12 drift hash'in (6 orijinal +
  6 v2 ikamesi) **hiçbiri** karşılaştırılan 4 hedefin (RESIDUAL_ROOT, ORTHODONTIC_APPLIANCE,
  ENDO_POST, TOOTH_FRACTURE) kilitli havuzunda geçmiyor → **bu koşudaki eski-yeni
  karşılaştırması drift'ten etkilenmez.**
- Drift yalnızca **PANORAMIC:CARIES** hedefinin havuzuna dokunur (6 DEEP_CARIES pozitif
  ikamesi); bu hedef lockedpool eval'da NO_SPECIALIST_MODEL kapsam dışıydı ve karşılaştırılmadı.
- Buna rağmen sahibin kuralı aynen geçerli: bu 6 vaka için çapraz koşu karşılaştırması veya
  "sıfır drift" iddiası KULLANILMAZ (bu doküman bu altı vaka için hiçbir karşılaştırma
  sunmaz); CARIES hedefi için ileri tarihli karşılaştırma yalnız sürüm sabitleme sonrası yapılır.

## 3. Çözüm seçenekleri

### Seçenek A — ÖNERİLEN: pinlenmiş dosya listesi + fail-closed kimlik denetimi
- **Somut esas hazır:** `evaluation/vision/dentex_pinned_cases.json` — V4.2 orijinal
  artifact'ındaki 6 DENTEX vakanın tam yolu + SHA-256'si + varyant kimliği
  (`truthisneverlinear/dentex-challenge-2023`) repoya sabitlendi.
- Havuz kurucu notebook'a pin denetimi eklenir: her pinned dosya bulunmalı + SHA-256 eşleşmeli;
  aksi halde `HOLDOUT_PIN_MISMATCH` ile koşu durur (fail-closed).
- Her kuruluşta havuz kimlik raporu zorunlu: `identity_ratio < 1.0` → **HARD FAIL** (uyarı değil).
- Etki: orijinal varyant erişilebilir kaldığı sürece V4.2 ile birebir aynı havuz her kuruluşta
  yeniden üretilir; 6 vakanın orijinalleri geri döner.
- Maliyet: notebook'a ~15 satır guard + 1 JSON + 1 regression testi (pin bozuk → fail).

### Seçenek B — yeniden kilitleme (SAHİP KARARI GEREKTİRİR)
- v2 varyantının 6 ikamesi kabul edilir; gerekçesiyle yeni 564-hash kilit dosyası (yeni
  SHA-256) dosyalanır; gelecekteki tüm karşılaştırmalar yeni kilide göre.
- Bedeli: V4.2 tarihsel metrikleriyle karşılaştırılabilirlik kısmen bozulur (özellikle CARIES);
  sahibin açık onayı şart (kural: kilitli test seti değişikliği koordinatör/sahip kararı).

### Seçenek C — A'nın üzerinde sistemik genişletme
- Havuzun 19 dataset kaynağının her biri için Kaggle dataset sürüm numarası + içerik SHA-256
  manifesti pinlenir; kaynak kataloğunda veri sürümü alanı doldurulur. Sahibin kabul
  kriterindeki "veri sürümü sabitleme kanıtı" maddesini sistematif karşılar.

## 4. Öneri

- **A hemen uygulanabilir** (dal üzerinde; hiçbir kilit dosyası değiştirmez — yalnızca
  orijinale dönüşü garanti eder). **B ve C sahibin kararıdır.**
- Hangi seçenek seçilirse seçilsin `identity_ratio < 1.0 → HARD FAIL` guard'ı kalıcı olur;
  böylece sessiz drift bir daha oluşamaz.

## 5. Kanıt seti (bu dizin)

- `dentex_drift_blast_radius_check.json` — 180 vaka ∩ 12 drift hash = 0 (bugün doğrulandı)
- `dentex_pinned_cases.json` — Seçenek A'nın somut pin dosyası (6 vaka, SHA-256'li)
- `kaggle_v43_v2_pool_identity_audit.json` — 6+6 hash + vaka detayları (önceden dosyalanmış)
