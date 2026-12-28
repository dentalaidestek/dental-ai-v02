# Yeni eğitim protokolü — "mantığı öğret, ezberletme" (2026-12-29)

Sahip emri: *"ezberletmek yerine mantığı öğret — sorgulayan sistemler istiyoruz."* Bu belge, 2026-12-29 tarihinde
teslim edilen yeni veri kaynaklarının (`apico_715`, `panoramic_apical_3926` PAI anotasyonları, `implant_system_300`)
bir sonraki eğitim turunda NASIL kullanılacağını ve doğruluk artışının NASIL KANITLANACAĞINI bağlar.

## 1. Ezber (memorization) nedir, bu projede nasıl ölçülür?

Bir vision modeli "ezberlemiş" demektir eğer başarıyı görüntü içeriğindeki radyografik bulgudan değil,
veri setine özgü artefaktlardan (kurum logosu, kontrast imzası, aynı cihaz gürültü deseni, hasta tekrarı) alıyorsa.
Kanıt yöntemi: **çapraz veri seti (out-of-distribution, OOD) değerlendirme** — A kurumunun verisiyle eğitilen model,
hiç görmediği B kurumunun verisinde ölçülür. OOD başarı = mantık; OOD çöküş = ezber.

## 2. Yeni veriyle eğitim sırası (guard'lar)

1. **Sabit sürüm (pinning):** Tüm yeni kaynaklar `cihanakak47` altında pinned Kaggle veri setleri olarak hazır:
   `dentalai-apico715`, `dentalai-apical3926-pai-annotations`, `dentalai-implant-system-300`. Kernel yalnız bu
   sürümleri çeker; canlı URL'den doğrudan çekim yok (specialists-eval v1'in 435<525 hatasının kök nedeni buydu —
   dataset mount/sürüm kayması; aynı hata tekrarlanamaz).
2. **Sızıntı denetimi (fail-closed):** Eğitim manifesti repodaki `manifest_leakage_audit.py` ile 564 kilitli holdout
   hash'ine karşı denetlenir; kesişim 0 değilse koşu hiç başlamaz. Yeni kaynakların sandbox taraflı ön denetimi
   zaten 0 (apico 0/2.444; implant 0/300). `panoramic_apical_3926` görüntü tarafı kernel içi denetlenir.
3. **Yeterlilik eşiği:** Her hedef için 15+15 (pozitif/negatif, hasta-ayrı) kilitli test malzemesi kanıtlanmadan o
   hedef için eğitim iddiası yazılmaz. `apico_715` sınıf1 (85 kutu / 68 dosya) PERIAPICAL_RADIOLUCENCY için eşiği
   ilk kez aşan aday — kilitli test uzatması SAHİP kararı (yeniden kilitleme).
4. **Hedef-bazlı dürüstlük:** ENDO_POST için 2.056 yeni RCT-dişi kutusu eğitim havuzunu büyütür; bu "ENDO_POST
   çözüldü" demek değildir — kilitli havuzda eski-yeni karşılaştırma (TP/FN/recall) yayınlanana dek hiçbir iddia yok.

## 3. "Mantığı öğret" uygulaması — beş somut mekanizma

1. **Ordinal şiddet başlığı (PAI):** `panoramic_apical_3926` PAI-3/4/5 etiketleriyle periapikal lezyon tespiti
   ikili (var/yok) değil ORDINAL (3<4<5) öğrenir. Radyolojide lezyon "var ama hafif" ile "var ama ileri" aynı
   klinik kararı vermez; sıralı öğrenme bu mantığı koda bağlar. Eğitim kaybına ordinal (soft-label) hedef,
   çıktıya olasılık kalibrasyonu (ör. expected PAI + güven aralığı).
2. **Çapraz kurum OOD matrisi:** Her yeni hedef için "şurada eğit, şurada sına" tablosu:
   - ENDO_POST: kaggle31+zenodo14 (eğitim) → `apico_715` sınıf0 (sınama) — farklı kurum, farklı ülke.
   - PERIAPICAL_RADIOLUCENCY: `panoramic_apical_3926` (eğitim) → `apico_715` sınıf1 + kilitli havuz (sınama).
   - IMPLANT: mevcut IMPLANT sınıfı (eğitim) → `implant_system_300` (sınama; marka başlığı ayrı çalışma).
   OOD skoru in-source skoruyla birlikte raporlanır; OOD çöküşü varsa model "ezberledi" sayılır ve ACCEPT yazılamaz.
3. **Sınıf dengesi + zor madde madenciliği:** Az sınıflı hedeflerde (TMJ, FRACTURE) veri yetersizliği dürüstçe
   DATA_INSUFFICIENT kalır; sentetik/uydurma etiket YOK. Eğitim turlarında hata kovalayan (hard-example mining)
   örnek ağırlığı kullanılır; model kolay örnekleri ezberleyip zorları atlamaz.
4. **Kalibrasyon raporu:** Her hedef için Brier skoru + eşiğe duyarlılık eğrisi. Doğruluk artışı iddiası yalnız
   kalibre skorla yapılır; ham softmax en yüksek skoru "güven" sayılmaz.
5. **LLM tarafında sorgulama (zaten entegre):** Challenger+Arbiter (PR #295) ve Peer-Challenge (PR #294) katmanları
   00 dalında kompozit çalışır (96f0970). Bilgi iddiaları yalnız KAYNAK ALINTISIYLA desteklenir (Ekip 20'nin
   `source_quote` doğrulaması tamamlanınca çapraz kontrol kapanır). Yeni literatür PMID kanıtları bu hattın ham
   malzemesidir: `evaluation/literature/empty_specialties_case_reports_20261229.md`.

## 4. Doğruluğun arttığına nasıl emin olunur? (kabul zinciri)

```
pinned veri + manifest → sızıntı denetimi (kesişim=0) → eğitim → sınıf-bazlı metrik
→ AYNI 564-hash kilitli havuzda eski-yeni karşılaştırma (compare_reports) → guard'lar geçtiyse yayın
```

- Eski-yeni karşılaştırma yalnız `specialists-eval-v1` v2 guard'ları (≥525 kilitli vaka, 4 hedef için 15+15 birebir,
  checkpoint SHA) geçtiğinde üretilebilir; v2 halen kuyrukta (2026-12-29 itibarıyla), metrik YOK.
- %90 hedefine yaklaşım yolu (dürüst sıra): (a) eval-v2 guard'larının geçmesi → RESIDUAL_ROOT/ORTHO/ENDO_POST/
  FRACTURE eski-yeni tablosu; (b) PERIAPICAL_RADIOLUCENCY kilitli test uzatması (sahip kararı) → yeni hedef
  kilitli havuza girer; (c) yeni veriyle specialists v3 eğitimi + OOD matrisi; (d) aynı kilitli havuzda tekrar ölçüm.

## 5. YASAK olanlar (değişmedi)

- Guard düşürerek yeniden koşmak; kilitli havuza bu kanaldan dokunmak; eşdeğer paralel kernel açmak.
- Veri yeterliliği kanıtı olmadan TRAIN→ACCEPT yazmak; OOD sınaması olmadan doğruluk artışı beyan etmek.
- PII taşıyan içerik; lisansı doğrulanmamış verinin ticari havuza girmesi.
