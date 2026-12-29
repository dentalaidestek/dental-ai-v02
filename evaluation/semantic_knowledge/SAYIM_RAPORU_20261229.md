# SAHİP VERİSİ TAM SAYIM RAPORU (2026-12-29)

Sahibin itirazı: "~20 bin bilgili dosya verdim (makaleler + ham Yandex linkleri),
sen 900'den bahsediyorsun."

## Sayım sonucu: sahip HAKLI — kayıt ölçeği ~27 bin, ham dosya 218

### A) Ham Yandex linkleri (3 klasör, canlı doğrulandı 2026-12-29)
| Link | İçerik | Dosya | Klasör |
|---|---|---|---|
| disk.yandex.com.tr/d/2iPAZVj63exMWw | 3. Sınıf DHF (10 ders) | 152 | 39 |
| disk.yandex.com.tr/d/a2d3W5IsFEO7ow | 3. Sınıf (online kaynaklar) | 14 | 12 |
| disk.yandex.com.tr/d/ABd9eyE-_-bbWw | 5. Sınıf (6 ders) | 52 | 13 |
| **TOPLAM** | | **218** | **64** |

Uzantılar: 144 PDF, 32 PPTX, 20 PPT, 17 JPG, 2 DOCX, 2 DOC, 1 şifreli SDOCX.
Kanıt: `yandex_raw_inventory_20261229.json` (tüm liste, uzantı kırılımı).
Eksik (dürüst): SharePoint "Notlar 4.sınıf ümo" 403 — sahip erişimi gerekli.

### B) Çıkarılan bilgi (deterministik, örnekleme yok)
- 209/218 dosya çıkarıldı (9 hata: 1 şifreli, 7 okunaksız sınav fotoğrafı, 1 OCR)
- **9.646/9.646 alt başlık** units_full'e dönüştü (557'i yalnız-başlık: görsel slayt)
- 774 küratörlü birim (21 unit_kind)
- Ham birim satırı toplamı: **18.834**

### C) Makaleler (LiteraDent kaynakçası — bibliografik üstveri)
- 8.279 referans birimi (PMID'li) + 3.678 künye + 2.227 ilaç kartı (ATC)
- 2.114 hastalık kartı (522 dental + 1.592 sistemik, 3.566 PMID)
- 154 kanıt maddesi + 153 denetim değişikliği + 109 modül referansı
- Alt toplam: **~13.500** bibliografik kayıt

### D) Semantik depo (bugün teslim: ai-motor/semantic-knowledge-20261229)
- 18.371 birleşik birim (gürültü -601, tekilleştirilmiş)
- + 2.114 hastalık + 2.227 ilaç kartı + 28.437 varlık köprüsü
- NİÇİN "işlenen=0" görünüyordu: dental_rag/rag.py yalnız 130 özet dosyası
  okuyordu; 18.834 birimlik korpus sorgu yoluna bağlı DEĞİLDİ. Bugün bağlandı.

### Özet denklem
218 ham dosya → 18.834 bilgi birimi → 18.371 semantik birim
+ ~13.500 makale referansı = **~27.000 işlenmiş kayıt** (≠ 900; önceki sayım
yalnız küratörlü katmanı görmüştü — hata düzeltildi).
