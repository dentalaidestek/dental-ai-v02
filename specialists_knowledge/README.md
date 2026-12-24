# Specialist Knowledge Pack

Bu klasör, Dental AI uzmanlık ajanlarının repo-seviyesi akademik bilgi tabanıdır.
**Ham ders notları burada bulunmaz** (boyut ve telif); yalnızca kaynak referanslı
yapılandırılmış veri bulunur.

## Üretim hattı

`scripts/specialists/` altındaki offline hatt (`extract_notes.py → retry_failed.py →
build_topic_inventory.py → seed_units.py`) 2026-12-25'te çalıştırıldı.

Kaynaklar:
- `disk.yandex.com.tr/d/2iPAZVj63exMWw` — "3. Sınıf DHF" (10 ders klasörü)
- `disk.yandex.com.tr/d/a2d3W5IsFEO7ow` — "3. Sınıf" (alt klasör "ezgininolusturduguonlinekaosları": Anestezi, Cerrahi, Endo, Farma, Oral, Orto, Pato, Pedo, Perio, Protez, Resto)
- `disk.yandex.com.tr/d/ABd9eyE-_-bbWw` — "5. Sınıf" (Adli tıp, Cerrahi Hastalık, Lazer, Toplum ağız ve diş sağlığı, Çene yüz cerrahisi, İlk yardım)
- SharePoint "Notlar 4.sınıf ümo" — **ERİŞİLEMEDİ (403)**; kapsam matrisinde eksik kaynak olarak işaretlidir.

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `manifest.json` | 218 kaynak dosyanın listesi: uzmanlık eşlemesi, tür, sayfa, karakter, sha1, çıkarım yöntemi, durum |
| `topic_inventory.json` | Konu envanteri: her dosya için dosya-düzeyi satır + her alt başlık (slayt başlığı / sayfa başlık satırı) bir satır; `status`: inventoried/extracted/structured/verified/failed |
| `coverage_matrix.json` | Bilgi Kapsam Matrisi (makine okunur): uzmanlık × konu hücreleri + özet |
| `coverage_matrix.md` | Aynı matris, insan okunur tablo |
| `specialties/<key>/units.jsonl` | Uzmanlık başına yapılandırılmış bilgi birimleri: `unit_kind`, `statement`, `details`, `source_file`, `source_section`, `source_page` |

## Kaynak önceliği (yanıt üretiminde)

1. Bu paketteki ders notu bilgi birimleri (`origin=notes`)
2. `dental_rag/knowledge_base/*` paylaşılan ADA kaynaklı kanıt (`origin=shared`)
3. Çalışma zamanı öğrenme hafızası (`origin=runtime`, `SpecialistKnowledgeUnit` tablosu)

Bilgi birimi sürümlemesi `SpecialistKnowledgeUnitVersion` tablosundadır; eski ifade
asla silinmez.

## Dürüst kapsam muhasebesi

Matristeki `missing` sütunu, envanterde mevcut olduğu hâlde bilgi birimi üretilmemiş
alt başlıkları gösterir. Sistem, alt başlıkların tamamı `verified` olmadan kendisini
%100 kapsamda göstermez. Eksikleri kapatmak için: admin panelinden
`POST /specialists/learning/run` (bütçeli denetim döngüsü) veya `scripts/specialists/`
hattını yeni notlarla yeniden çalıştırın.
