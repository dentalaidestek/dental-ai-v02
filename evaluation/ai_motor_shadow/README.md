# AI-MOTOR shadow run artifacts

Bu dizin, gölge değerlendirme koşularının artefaktlarını tutar.

- `sample_run_report.json` — dev harness ile üretilmiş ÖRNEK koşu raporu
  (116 sentetik vaka, 2 yol). Sağlayıcı uçları harness içinde sentetik mock ile
  değiştirilmiştir; rapor içindeki not bunu açıkça belirtir. Gerçek sağlayıcı
  ölçümü değildir.
- `runs/` — yerel koşu çıktıları (gitignore'lanmıştır; hasta verisi asla
  buraya yazılmaz, girdi yalnız sentetik kayıt defterinden gelir).

Koşum: `SHADOW_CLINICAL_ENABLED=1 python scripts/run_shadow_sample.py [limit]`

Gölge sonuçları kullanıcıya gösterilmez; hasta kaydına ve diş şemasına
yazılmaz. Bütün vakalar sentetik draft'tır; insan hekim onayı yoktur ve iddia
edilmez.
