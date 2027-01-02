# Bilgi Kapsam Matrisi (Knowledge Coverage Matrix)

Oluşturulma: 2026-12-31 · Kaynaklar: 3 Yandex Disk klasörü + SharePoint 'Notlar 4.sınıf ümo' klasörü (91 dosya, anonim paylaşımla erişildi).

`units_full.jsonl` (unit_kind=note_section): envanterdeki **her alt başlık** için kaynak metninin tamamıyla deterministik bilgi birimi — örnekleme yok, LLM yok. LLM tohumlu özet birimler `units.jsonl` içinde ayrıca korunur.

Durumlar: `inventoried` = başlık envanterde · `structured` = note_section birimi üretildi · `verified` = sınavla doğrulandı · `missing` = birimi olmayan alt başlık.

Sistem, alt başlıkların tamamı `verified` olmadan kendisini yüzde yüz kapsamda GÖSTERMEZ.

| Uzmanlık | Dosya | Çıkarılan | Konu | Alt başlık | Yapılandırılmış | Doğrulanan | Eksik | units_full |
|---|---|---|---|---|---|---|---|---|
| Dental Anesteziyoloji | 16 | 16 | 15 | 506 | 506 | 0 | 0 | 506 |
| İlk Yardım ve Acil Yaklaşım | 14 | 11 | 11 | 177 | 177 | 0 | 0 | 177 |
| Endodonti | 8 | 8 | 8 | 498 | 498 | 0 | 0 | 498 |
| Adli Tıp ve Adli Diş Hekimliği | 14 | 9 | 9 | 45 | 45 | 0 | 0 | 45 |
| Lazer Diş Hekimliği | 2 | 2 | 2 | 32 | 32 | 0 | 0 | 32 |
| Çene Hareketleri ve Oklüzyon | 11 | 11 | 11 | 365 | 365 | 0 | 0 | 365 |
| Oral Diagnoz ve Radyoloji | 34 | 34 | 34 | 2799 | 2799 | 0 | 0 | 2799 |
| Ağız Patolojisi (Patoloji) | 9 | 9 | 9 | 1004 | 1004 | 0 | 0 | 1004 |
| Ağız, Diş ve Çene Cerrahisi | 22 | 22 | 22 | 756 | 756 | 0 | 0 | 756 |
| Ortodonti | 18 | 18 | 18 | 3058 | 3058 | 0 | 0 | 3058 |
| Pedodonti | 23 | 22 | 22 | 2027 | 2027 | 0 | 0 | 2027 |
| Periodontoloji | 38 | 38 | 38 | 1445 | 1445 | 0 | 0 | 1445 |
| Farmakoloji | 13 | 13 | 13 | 668 | 668 | 0 | 0 | 668 |
| Protetik Diş Tedavisi | 44 | 44 | 44 | 1957 | 1957 | 0 | 0 | 1957 |
| Toplum Ağız ve Diş Sağlığı | 1 | 1 | 1 | 79 | 79 | 0 | 0 | 79 |
| Restoratif Diş Tedavisi | 26 | 26 | 26 | 1414 | 1414 | 0 | 0 | 1414 |
| Cerrahi Hastalık (Genel Cerrahi Temelleri) | 16 | 16 | 16 | 594 | 594 | 0 | 0 | 594 |
