# Bilgi Kapsam Matrisi (Knowledge Coverage Matrix)

Oluşturulma: 2026-12-25 · Kaynaklar: 3 Yandex Disk klasörü · SharePoint '4. Sınıf' klasörü ERİŞİLEMEDİ (403).

`units_full.jsonl` (unit_kind=note_section): envanterdeki **her alt başlık** için kaynak metninin tamamıyla deterministik bilgi birimi — örnekleme yok, LLM yok. LLM tohumlu özet birimler `units.jsonl` içinde ayrıca korunur.

Durumlar: `inventoried` = başlık envanterde · `structured` = note_section birimi üretildi · `verified` = sınavla doğrulandı · `missing` = birimi olmayan alt başlık.

Sistem, alt başlıkların tamamı `verified` olmadan kendisini yüzde yüz kapsamda GÖSTERMEZ.

| Uzmanlık | Dosya | Çıkarılan | Konu | Alt başlık | Yapılandırılmış | Doğrulanan | Eksik | units_full |
|---|---|---|---|---|---|---|---|---|
| Dental Anesteziyoloji | 2 | 2 | 1 | 48 | 48 | 0 | 0 | 48 |
| İlk Yardım ve Acil Yaklaşım | 14 | 11 | 14 | 177 | 177 | 0 | 0 | 177 |
| Endodonti | 5 | 5 | 5 | 291 | 291 | 0 | 0 | 291 |
| Adli Tıp ve Adli Diş Hekimliği | 14 | 9 | 14 | 45 | 45 | 0 | 0 | 45 |
| Lazer Diş Hekimliği | 2 | 2 | 2 | 32 | 32 | 0 | 0 | 32 |
| Çene Hareketleri ve Oklüzyon | 11 | 11 | 11 | 365 | 365 | 0 | 0 | 365 |
| Oral Diagnoz ve Radyoloji | 30 | 30 | 30 | 1706 | 1706 | 0 | 0 | 1706 |
| Ağız Patolojisi (Patoloji) | 5 | 5 | 5 | 484 | 484 | 0 | 0 | 484 |
| Ağız, Diş ve Çene Cerrahisi | 16 | 16 | 16 | 352 | 352 | 0 | 0 | 352 |
| Ortodonti | 15 | 15 | 15 | 2201 | 2201 | 0 | 0 | 2201 |
| Pedodonti | 15 | 14 | 15 | 623 | 623 | 0 | 0 | 623 |
| Periodontoloji | 21 | 21 | 21 | 604 | 604 | 0 | 0 | 604 |
| Farmakoloji | 13 | 13 | 13 | 668 | 668 | 0 | 0 | 668 |
| Protetik Diş Tedavisi | 27 | 27 | 27 | 786 | 786 | 0 | 0 | 786 |
| Toplum Ağız ve Diş Sağlığı | 1 | 1 | 1 | 79 | 79 | 0 | 0 | 79 |
| Restoratif Diş Tedavisi | 21 | 21 | 21 | 1019 | 1019 | 0 | 0 | 1019 |
| Cerrahi Hastalık (Genel Cerrahi Temelleri) | 6 | 6 | 6 | 166 | 166 | 0 | 0 | 166 |
| **TOPLAM** | **218** | **209** | **217** | **9646** | **9646** | **0** | **0** | **9646** |
