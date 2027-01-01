# Vision48 Entegrasyon Motoru — bitişik motor + görünüm kütüphanesi (2026-12-30)

Bu not, mevcut Vision48 mimarisine eklenen üç modülü ve kablolamayı anlatır.
Hiçbir mevcut motor değiştirilmedi; katkı tamamen eklemedir (additive).

## Ne eklendi

| Modül | Görev |
| --- | --- |
| `vision_service/motors/bitisik_motoru.py` | **Bitişik bulgu motoru**: 48 bulgunun tamamını kaynak alan 116 birlikte-görülme kuralı. Yayınlanmış bulgular + helper sinyalleri + (varsa) zayıf adaylar üzerinde yerel kanıt arar; kanıt varsa `bitisik_adaylari`, kanıtsız YUKSEK öncelik için `izleme_listesi` üretir. |
| `vision_service/motors/gorunum_kutuphanesi.py` | **Görünüm şekilleri kütüphanesi**: 48 bulgu için 101 radyografik görünüm varyantı (dansite, yerleşim, kontur, boyut, ayırt edici özellik) + gözlenen adayın diş kutusuna göre bölge/boyut özellikleriyle deterministik örnek kıyası (`gorunum_kiyasi`). |
| `vision_service/motors/entegrasyon_motoru.py` | **Entegrasyon motoru**: pipeline çıktısını alır; bulgu başına görünüm kıyası + bitişik analiz + FDI diş bazlı birleşik özet + Türkçe özet üretir. `entegrasyon_ekle` fail-open kabuk, `panorama_entegre_analiz` lazy-import sarmalayıcı. |

## Kablolama

- `vision_service/app.py` → `POST /analyze` yanıtı artık `entegrasyon` anahtarı
  içerir: `return entegrasyon_ekle(analyze_panorama(path))`. Entegrasyon
  paketi oluşturulamazsa temel sonuç değişmeden `entegrasyon_uyari` döner.
- `mobile_analysis_api.py` tarafı henüz değişmedi; istenirse `entegrasyon`
  anahtarı birebir taşınabilir (ek anahtar, sözleşme kırıcı değil).
- Diğer çağrılar için: `panorama_entegre_analiz(image_path)` tek satırda
  pipeline + entegrasyon çalıştırır (pipeline importu lazy'dir; motor
  modülleri ağır bağımlılık olmadan import edilebilir ve test edilebilir).

## Fail-safe politikası (testlerle sabit)

- Bitişik adaylar: `candidate_only=True`, `display_eligible=False`,
  `validation_status=CANDIDATE_NOT_VALIDATED`. Görüntüde bulgu olarak
  gösterilmez.
- İzleme listesi bulgu değildir; klinisyen notudur.
- Güven skorları eklenmez/toplanmaz/değiştirilmez; kaynak kayıtlar aynen taşınır.
- Katalog dışı `finding_code` tahmin edilmez; `bilinmeyen_kayitlar` içinde
  denetime ayrılır, diğer bulgular işlenmeye devam eder.
- Görünüm kıyası bilgi öncelidir (radyoloji pratiğinde tanımlı paternler);
  doğrulama iddiası değildir. Ölçülemeyen özellikler tahmin edilmez,
  `eksik_ozellikler` içinde raporlanır.

## Kendi verimizden gözlenen oranlar

Tablodaki `YUKSEK`/`ORTA` etiketleri bilgi önceliğidir; sayısal oran iddiası
taşımaz. Sayısal birlikte-görülme oranları yalnız kendi vaka verimizden üretilir:

```python
from vision_service.motors.bitisik_motoru import (
    bos_eslesme_istatistigi, vaka_eslesme_ekle, gozlenen_eslesme,
)
ist = bos_eslesme_istatistigi()
for vaka_bulgulari in gecmis_vakalar:
    vaka_eslesme_ekle(ist, vaka_bulgulari)   # payda: kaynak bulgunun görüldüğü vakalar
gozlenen_eslesme(ist, "ROOT_CANAL_TREATED", "PERIAPICAL_RADIOLUCENCY")
# -> {"vaka_sayisi": n, "birlikte_gorulen": k, "gozlenen_oran": k/n}
```

Kapsam doğrulaması kuralın `kapsam` alanına göre yapılır: `FDI_AYNI` aynı
dişte, `FDI_KOMSU` komşu FDI'de (aynı kadranda pozisyon ±1), `BOLGE` aynı
kadranda.

## Testler

- `tests/test_bitisik_motoru.py` — tablo bütünlüğü (48/48 kaynak), kapsam/FDI
  komşuluk mantığı, kanıt türleri, fail-safe bayrakları, istatistik paydası.
- `tests/test_gorunum_kutuphanesi.py` — 48/48 kapsam, bölge/boyut algısı,
  eksik özellik dürüstlüğü, determinizm, fail-closed davranışı.
- `tests/test_entegrasyon_motoru.py` — paket yapısı, giriş dict'inin
  değişmemesi, katalog dışı kayıt denetimi, diş bazlı özet, fail-open kabuk.

Yerel çalıştırma: `python3 -m unittest tests.test_bitisik_motoru
tests.test_gorunum_kutuphanesi tests.test_entegrasyon_motoru` (ağır bağımlılık
gerekmez).

## Bilinen sınırlar

- Bitişik adaylar yalnız zayıf aday + helper sinyal kanıtlarıyla üretilir;
  pipeline bugünkü çıktısında zayıf adayları dışa aktarmadığı için `/analyze`
  yanıtında kanıt kaynağı helper sinyalleridir. `zayif_adaylar` parametresi
  iç akıştan beslenmeye hazır.
- Görünüm kıyası diş kutusuna göre bölge/boyut ölçer; dansite ölçümü
  (`patch_stats`) sonraki adım olarak eklenebilir.
- Doğrulama durumları `validation_matrix.py` / `readiness.py` üzerinden
  ayrı izlenir; bu modüllerin eklenmesi hiçbir bulgunun doğrulanmış
  statüsünü değiştirmez.
