# Akademik kaynak yükleme 500'leri — kök neden ve çözüm (2026-12-19)

**Commit:** 239ca55 (main) · Commit öncesi canlı: 9c4aa1eb (V46)

## Belirti

Akademik AI'da kaynak yüklerken ilerleme çubuğu %100'e ulaşıyor, dosya sunucuya
varıyor (OCR + indeksleme çalışıyor), ancak ekranda kırmızı hata:

> Bu dosyanın yüklemesi tamamlanamadı: Isaretli_Sorular.pdf. Listeyi yenileyip
> tekrar deneyin.

Render loglarında (2026-12-18 21:15:52) gerçek traceback:

```
sqlalchemy.exc.ProgrammingError: (psycopg2.errors.UndefinedTable)
relation "studymaterialuploadreceipt" does not exist
LINE 2: FROM studymaterialuploadreceipt
[parameters: {'owner_user_id_1': 3, 'course_id_1': 14,
               'request_key_1': '007d68e6-b1de-4870-8dc0-2fb513a851e9'}]
```

## Kök neden

`StudyMaterialUploadReceipt` (kalıcı yükleme fişi) kod tabanında mevcut, ancak
tablo **hiçbir migration yolunda kurulmuyordu**:

- `init_db()` (create_all) yalnızca **taze** veritabanlarında çalışır; mevcut
  Render/Neon veritabanı revizyon merdiveninden (2–21) geçti.
- Revizyon merdiveni bu tablo için DDL içermiyor; `_ensure_*` uyumluluk
  yollarında da (admin MFA, mobile push, Foto Fikir) yoktu.
- `require_schema` nöbetçi listesinde de yoktu → boot sorunsuz geçiyor, hata
  yalnızca istek anında patlıyordu.
- V45'ten itibaren istemci her yüklemede `request_key` gönderiyor →
  `upload_study_materials` fiş SELECT'i (app/main.py) ve
  `GET /materials/receipt` uçları eksik tabloda `UndefinedTable` ile patlıyor
  → V46 catch-all 500 JSON → istemci kurtarma sorgusu da 500 → kırmızı hata.

Dosya/OCR/indeks kendisi sorunsuzdu; **salt fiş tablosu eksikti**. Lokal
pytest'ler create_all ile her tabloyu kurduğu için yeşil kalıyordu (15/15) —
hata yalnızca canlı Neon şemasında görünüyordu.

## Çözüm (repo desenine birebir uygun `_ensure_*` uyumluluk yolu)

- `_ensure_material_upload_receipt_table(engine)`: advisory lock 71048244 ile
  serileştirilmiş; tabloyu + `uq_studymaterialuploadreceipt_owner_course_key`
  benzersiz kısıtını + owner/course/material indekslerini `checkfirst` ile kurar.
- `require_schema()` açılışta çağırır (boot self-heal) ve `require_study`
  nöbetçi listesine `studymaterialuploadreceipt` eklendi (fail-closed: tablo
  yoksa boot, deploy health-check'te düşer).
- `apply()` (`python -m app.migrate` / Render `preDeployCommand`) her koşulda
  kurar.

## Doğrulama

- `tests/test_material_upload_receipt_migration.py`: legacy Render DB
  simülasyonu; ensure idempotent + kısıt/indeks kurulumu; boot heal; ve canlı
  akışın birebir üretimi — tablo yokken upload 500 JSON, migration sonrası
  **aynı aktarım kalıcı fişle 200**.
- Mobil akademik 15/15, anamnezis migration 14/14 yeşil (taban çizgisi korunur).
- Canlı: commit 239ca55 push → Render autoDeploy `dep-dcip7h142hec73e60jj0`
  **live** (build + preDeployCommand migrate + boot require_schema geçti) →
  `/readyz` 200. Boot nöbetçisi fiş tablosunu da denetlediği için deploy'un
  live olması, tablonun Neon'da kurulmuş olduğunun kanıtıdır.

## Kullanıcı için sonraki adım

Uygulamada (V45/V46 fark etmez — düzeltme sunucu tarafında) aynı derste
dosyayı yeniden yükleyin: kırmızı hata yerine kalıcı fişle başarı gelmesi
beklenir. "Tekrar Dene" düğmesi de artık fiş replay üzerinden başarıya bağlanır.
