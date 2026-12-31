# Specialist Knowledge Pack

Bu klasör, Dental AI uzmanlık ajanlarının repo-seviyesi akademik bilgi tabanıdır.
**Ham ders notları burada bulunmaz** (boyut ve telif); yalnızca kaynak referanslı
yapılandırılmış veri bulunur.

## Üretim hattı

`scripts/specialists/` altındaki offline hatt (`extract_notes.py → build_units_full.py`)
2026-12-25'te TAM KAPSAM çalıştırıldı: indirilen 218 not dosyasının 209'u çıkarıldı ve
**envanterdeki her alt başlık** (9.646) kaynak metniyle birlikte bilgi birimine
dönüştürüldü — örnekleme yok, LLM yok (deterministik `note_section` birimleri).

Kaynaklar:
- `disk.yandex.com.tr/d/2iPAZVj63exMWw` — "3. Sınıf DHF" (10 ders klasörü, öğretmen alt klasörleri)
- `disk.yandex.com.tr/d/a2d3W5IsFEO7ow` — "3. Sınıf" (alt klasör "ezgininolusturduguonlinekaosları": Anestezi, Cerrahi, Endo, Farma, Oral, Orto, Pato, Pedo, Perio, Protez, Resto)
- `disk.yandex.com.tr/d/ABd9eyE-_-bbWw` — "5. Sınıf" (Adli tıp, Cerrahi Hastalık, İlk yardım, Lazer, Toplum ağız ve diş sağlığı, Çene yüz cerrahisi)
- SharePoint "Notlar 4.sınıf ümo" — **ERİŞİLDİ (2026-12-31)**: anonim paylaşımla 91 dosya
  (82 PDF, 7 PPTX, 2 PPT; 2,28M karakter; taramalar Türkçe OCR ile) indirildi, çıkarıldı ve
  iki katmana işlendi: +7.778 `note_section` birimi (Katman 1, %98,9 metin kapsaması) ve
  +1.040 LLM tohumlu semantik birim (Katman 2, 52 dilimde atomik çıkarım).

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `manifest.json` | 309 kaynak dosyanın listesi (218 Yandex + 91 SharePoint): uzmanlık eşlemesi, tür, sayfa, karakter, sha1, çıkarım yöntemi, durum |
| `topic_inventory.json` | Konu envanteri (kompakt): her dosya için dosya-düzeyi satır + her alt başlık bir satır; `status`: extracted/structured/verified/failed |
| `coverage_matrix.json` | Bilgi Kapsam Matrisi (makine okunur): uzmanlık × konu hücreleri + özet |
| `coverage_matrix.md` | Aynı matris, insan okunur tablo |
| `specialties/<key>/units.jsonl` | LLM tohumlu özet bilgi birimleri (1.814 birim; unit_kind: definition/treatment/…) |
| `specialties/<key>/units_full.jsonl` | **TAM KAPSAM** deterministik birimler: envanterdeki her alt başlık için `note_section` birimi (dosya+bölüm+sayfa referanslı, 17.424 birim) |

Loader (`app/specialists/knowledge_pack.py`) `units*.jsonl` deseninin TÜM dosyalarını
yükler; iki katman birlikte 19.238 birim oluşturur.

## Kaynak önceliği (yanıt üretiminde)

1. Bu paketteki ders notu bilgi birimleri (`origin=notes`)
2. `dental_rag/knowledge_base/*` paylaşılan ADA kaynaklı kanıt (`origin=shared`)
3. Çalışma zamanı öğrenme hafızası (`origin=runtime`, `SpecialistKnowledgeUnit` tablosu)

Bilgi birimi sürümlemesi `SpecialistKnowledgeUnitVersion` tablosundadır; eski ifade
asla silinmez.

## Dürüst kapsam muhasebesi

- `structured` = 17.424 / 17.424 alt başlık (0 eksik; yalnız-başlıklı birimler ayrı sayılır —
  görsel slaytlar, gövde metni yok).
- `verified` = 0: doğrulama yalnızca denetim ajanının sınav döngüsüyle artar
  (admin: `POST /specialists/learning/run`).
- 9 dosya çıkarılamadı: 1 şifreli `.sdocx`, 7 okunaksız sınav fotoğrafı (JPG), 1 OCR
  vermeyen taranmış PDF. Liste `manifest.json` içinde.
- SharePoint "Notlar 4.sınıf ümo" klasörü 2026-12-31'de erişildi ve işlendi (91/91 dosya,
  0 çıkarım hatası); sistem alt başlıkların tamamı `verified` olmadan kendisini %100
  kapsamda göstermez.
- DB'ye aktarım: admin `POST /specialists/learning/import` (PACK_IMPORT işi) envanter
  satırlarını + her iki birim katmanını idempotent biçimde işler.


## LiteraDent Tedavi Yöntemleri kaynakçası (2026-12-28)

Kullanıcının sağladığı ekran görüntülerindeki 109 bibliyografik kayıt PubMed E-utilities, Crossref ve hedefli kaynak kontrolüyle sınıflandırıldı. **Yalnız 72 künyesi doğrulanan kayıt** `specialties/*/units_tedavi_referansi.jsonl` dosyalarında aktif bilgi paketine alınır. 17 kısmen doğrulanan ve 20 doğrulanamayan kayıt yalnızca `literadent_references/tedavi_referans_dogrulama.json` denetim dosyasında tutulur; knowledge-pack loader bunları retrieval'a yüklemez.

Bu doğrulama bibliyografik künye kontrolüdür; tek başına tedavi önerisinin klinik olarak doğrulandığı anlamına gelmez. Kaynaklar `reference` kanıt seviyesindedir ve hekim değerlendirmesinin yerini almaz.


### Public-health kaynak adayları — audit-only

Legacy PR #285 içindeki 47 public-health kaydı bağımsız bibliyografik doğrulama kanıtı taşımadığı için `specialties/public_health/units_references.jsonl` adıyla aktif bilgi paketine alınmadı. İçerik `literadent_references/public_health_candidates_unverified.jsonl` altında `UNVERIFIED`, `clinical_use=false`, `candidate_only=true` olarak saklanır. PubMed/Crossref doğrulaması ve klinik kapsam kontrolü tamamlanmadan retrieval'a taşınamaz.
