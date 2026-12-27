# Bilgi Tabanı Kaynak Denetimi — Sayıların Açık Ayrımı + OCR Engelleri — 2026-12-28

Koordinasyon talebi (issue #287, 27.12.2026 müdahale yorumu + iş takibi):
sayıları **kaynak envanteri / çıkarım / yapılandırma / doğrulama** eksenlerinde
açıkça ayır; doğrulanmamış içeriği klinik gerçek diye sunma; 9 OCR/erişim
hatasını tek tek sınıflandır; SharePoint 403 için çözüm ihtiyacını açık yaz;
içeriği olmayan başlığı uydurarak doldurma.

## 1) Sayıların dört eksenli dürüst ayrımı

| Eksen | Kalem | Sayı | Kayıt |
|---|---|---|---|
| **A. Kaynak envanteri** (indirilen/erişilen dosya) | 3 Yandex kökü toplam ham dosya | **218** | `specialists_knowledge/manifest.json` |
| | Kurumsal erişilemeyen (SharePoint "4. Sınıf", HTTP 403) | **1** | manifest'te YOK — indirilmiş sayılmaz, eksik kaynak olarak durur |
| **B. Çıkarım** (metni okunabilen) | Başarılı çıkarım | **209** | manifest `status=extracted` |
| | Çıkarım başarısız | **9** | manifest `status=failed` (bkz. §2 tablo) |
| **C. Yapılandırma** (bilgi birimi üretimi) | Konu envanter satırı (dosya başlıkları, depth 1) | 218 | `topic_inventory.json` |
| | Yapılandırılmış alt başlık satırı (depth 2) | **9.646** | `topic_inventory.json` `status=structured` |
| | Tekilleştirilmiş konu (dosya+konu-yolu, 279 yinelenme düşülmüş) | **9.367** | hesap yeniden üretilebilir: 9.646 − 279 |
| | Tohum birim (LLM tohumlu özet, `units.jsonl`) | **774** | `specialties/*/units.jsonl` |
| | Tam kapsam birim (`units_full.jsonl`, deterministik note_section) | **9.646** | `specialties/*/units_full.jsonl` |
| | LiteraDENT referans birimi (`units_references.jsonl`) | **8.263** | `specialties/*/units_references.jsonl` |
| | Resmi bildiri birimi (`units_official.jsonl`) | **47** | `specialties/*/units_official.jsonl` |
| | Tedavi bağı + yöntem katmanı (`units_tedavi/units_yontem.jsonl`) | 16 + 16 | toplam 32 |
| | **Birim satırı toplam** | **18.762** | 774+9.646+8.263+47+32; 104k üreticisinin kapsam denetimiyle birebir doğrulandı (18.762/18.762) |
| **D. Doğrulama** (sınav döngüsüyle verified) | `status=verified` birim | **0** | `SpecialistKnowledgeUnit.status` yalnızca sınav-öğretim-yeniden sınav döngüsüyle verified olur; **hiçbir birim bu süreçten geçmemiştir** |

**Bağlayıcı dürüstlük kuralı:** bu paket **eğitim/sınav amaçlı** bir bilgi
tabasıdır; hiçbir birim "öğrenilmiş/doğrulanmış klinik bilgi" olarak
sunulamaz. Klinik güven ekseninde kaynaklar seviyelenmiştir
(resmi 978 · sistematik 709 · düzey-1 18 · referans 6.610 · ders notu
10.447 — `eval/benchmark/grading_stats.json`,
`docs/specialist-agents/knowledge-grading-20261228.md`) ve yalnızca ders
notu seviyesinde kaynakla desteklenen klinik değerlendirme en fazla 0,65
güven taşır. "104.459 soru" ise 18.762 birimden kalıpla üretilmiş deterministik
bir sınav setidir — başarı metriği DEĞİLDİR (başarı metriği:
retrieval/routing isabet ölçümleri, bkz. `examiner/README.md`).

## 2) 9 çıkarım başarısızlığı — dosya bazında sınıflandırma ve çözüm ihtiyacı

Raw dosyalar repoya commit edilmediğinden (ağır dosya kuralı) bu ortamda
**yeniden işleme denemesi yapılamaz**; yeniden deneme, dosya sahibi raw
kaynakları sağladığında tek komutla mümkündür. `extract_notes.py` artık
Academic V2'nin `app.study_local_ocr` motorunu kullanır (adaptive, diş
sözlüklü, kalite yeniden denemesi — eskiden ham tesseract CLI idi; madde ④).

| # | Dosya | Uzmanlık | Tür | tesseract-CLI sonucu | Kök neden sınıfı | Yeniden deneme beklentisi | Çözüm sahibi |
|---|---|---|---|---|---|---|---|
| 1 | `3. Sınıf DHF/Pedodonti/Fatih Hoca/09-SEDASYON VE GENEL ANESTEZİ2 …sdocx` | pedodontics | sdocx | 0 kar — zip'te document.xml yok | **Şifreli kap** (Yandex OOXML türevi, parola korumalı) | OCR ile çözülemez; parola gerekir | **Engel**: parola sahibi (dosyayı paylaşan) |
| 2 | `5. Sınıf/Adli tıp/Çıkmış/25 1. Vize/IMG-20251117-WA0006.jpg` | forensic_dentistry | JPG | 0 kar | **Görüntü kalitesi** (WhatsApp sıkıştırma + el yazısı) | study_local_ocr kalite yeniden denemesiyle KISMEN mümkün | Ekip 20 (raw gelirse) |
| 3 | `…WA0007.jpg` | forensic_dentistry | JPG | 13 kar | Görüntü kalitesi | KISMEN mümkün | Ekip 20 (raw gelirse) |
| 4 | `…WA0010.jpg` | forensic_dentistry | JPG | 18 kar | Görüntü kalitesi | KISMEN mümkün | Ekip 20 (raw gelirse) |
| 5 | `…WA0011.jpg` | forensic_dentistry | JPG | 0 kar | Görüntü kalitesi | KISMEN mümkün | Ekip 20 (raw gelirse) |
| 6 | `…WA0012.jpg` | forensic_dentistry | JPG | 0 kar | Görüntü kalitesi | KISMEN mümkün | Ekip 20 (raw gelirse) |
| 7 | `5. Sınıf/İlk yardım /Çıkmış/2.Vize/İlk Yardım_2.Vize_04.jpg` | emergency_first_aid | JPG | 120 kar (eşik 200 altı) | **Eşik altı kısmi çıktı** (fotoğraf soru kağıdı, karışık yerleşim) | Yüksek — yeni motor iki sütun/eğik yazı algılar | Ekip 20 (raw gelirse) |
| 8 | `…Vize_05.jpg` | emergency_first_aid | JPG | 124 kar (eşik altı) | Eşik altı kısmi çıktı | Yüksek | Ekip 20 (raw gelirse) |
| 9 | `5. Sınıf/İlk yardım /Çıkmış/2023 1.vize.pdf` | emergency_first_aid | PDF (tarama) | pdf-ocr 4 sayfa → 0 kar | **Metin katmanı yok + tarama kalitesi** | Yüksek — dpi/piksel sınırları yeni motorda daha geniş | Ekip 20 (raw gelirse) |

**Yeniden deneme komutu** (raw sağlandığında; çıktı `extracted/`'a yazılır,
manifest yenilenir):
```bash
python scripts/specialists/extract_notes.py   # artık study_local_ocr motoruyla
python scripts/specialists/retry_failed.py    # yalnız başarısızları yeniden dener
```

### Kurumsal erişim engeli (envanter DIŞI — tablodan ayrı)

| Kaynak | Durum | Çözüm ihtiyacı |
|---|---|---|
| SharePoint "4. Sınıf" klasörü | HTTP 403 (kurumsal oturum gerekir) — **indirilmedi, pakete hiçbir katkısı yok** | **Engel**: kurumsal SharePoint yetkilisi erişim vermeli veya klasör içeriğini dışa aktarıp paylaşmalı. Sahibi: insan sahip. Uydurma veri ÜRETİLMEDİ. |

## 3) Uzmanlık bazında paket kapsamı (17'si ders notu paketli)

`coverage_matrix.md` + `grading_stats.json` birleşik özet: 19 uzmanlıkta birim
var; `general_dentistry` bilinçli paketsiz (diğer 19'un üst kümesi rolünde);
`dental_materials` ve `implantology` ders notu envanteri zayıf
(materials 15, implantology 1 ders-notu birimi — ağırlık LiteraDENT
referanslarında). Bu iki uzmanlık için yönlendirme sinyali konu-terim
envanterinden değil yalnız kavram paketi + anahtar kelimelerden gelir
(`routing-retrieval-eval-20261227.md`).

**Bu tablo hiçbir içeriği tamamlanmış/önemli saymaz:** 9 dosya eksik kalır,
SharePoint sınıfı tümüyle eksik kalır, verified=0'dır.


## 28.12.2026 aktif paket düzeltmesi

- 18.762, 72 yeni tedavi referansı eklenmeden önceki baseline birim sayısıdır.
- 109 tedavi atfının 72'si kaynak kontrolünden geçti ve aktif pakete alındı;
  17 kısmi + 20 doğrulanamayan atıf aktif pakete alınmadı.
- Güncel aktif paket: **18.834 birim**.
- Bu 72 kaynak atfının "verified" olması klinik olguların hekim onayı aldığı
  anlamına gelmez. `SpecialistKnowledgeUnit.status=verified` hâlâ **0**.
- 104.459 soruluk baseline ve 105.004 soruluk v3 seti güncel aktif paketin
  coverage kanıtı değildir; aktif paket benchmark'ı yeniden üretilmelidir.


## Hastalık adı yönlendirme kapsamı — fail-closed

`hastalik_dizini.jsonl` içindeki 2.114 satırın 1.903'ü tam kapsam (`kapsama=✅`),
167'si kısmi (`🟡`), 33'ü turuncu/eksik (`🟠`), 11'i işaretsizdir. Routing
sinyali yalnızca **1.903 tam kapsam** satırını kullanır; kısmi/eksik/işaretsiz
211 satır yönlendirme ağırlığına alınmaz. Bu bir uzmanlık yönlendirme sinyalidir,
klinik doğrulama veya tanı kanıtı değildir.
