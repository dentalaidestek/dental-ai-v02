# Çok Alanlı Vaka Sınavı + Resmî Kaynak Katmanı

Tarih: 26 Aralık 2026 · Dal: `feature/dental-specialist-agents-learning-system`

## 1. Neden vaka sınavı?

Mevcut 1000 soruluk kapalı sınav seti (`eval/benchmark/questions.jsonl`) tek alan, tek
adım bilgidir (tanım/liste/tedavi biçimleri). Kullanıcı hedefi farklıdır:

> "çoklu düşünme gerektiren sorular lazım bize — sadece bir alanda değil, bir vakayı
> anlatsın, sistem bakalım ne yapıyor; bir Prof. diş hekimi ama bütün alanlarda Prof.
> yapmış bir hekim gibi cevaplasın."

Bunun için yeni sınav katmanı: **her vaka 2-4 uzmanlığı aynı anda gerektiren, çok
adımlı klinik senaryodur.** Yanıtın sırası profesör mantığını izlemelidir: önce
acil/güvenlik → tanı → tedavi planı → izlem.

## 2. Yapı

| Dosya | İçerik | Repoya girer mi? |
|---|---|---|
| `eval/benchmark/cases_multi.jsonl` | 50 vakanın **yalnız soru metni** | EVET |
| `download/cases_gold_key.jsonl` (repo DIŞI) | Altın cevaplar, kilit maddeler, tuzaklar, beklenen uzmanlık ağırlıkları | HAYIR |
| `eval/benchmark/case_gaps.jsonl` | Jürinin bulduğu eksik maddeler → öğrenme döngüsüne girdi | EVET |
| `eval/benchmark/live_results/case_*` | Sistem yanıtları + jüri puanları | EVET |

Dürüstlük kuralları:
- Altın anahtar sisteme hiçbir aşamada gösterilmez; yalnızca jüri karşılaştırmasında kullanılır.
- Jüri GLM-4-Plus ile yapılır; "yes/partial/no" ve "caught/missed" kararı madde maddesidir,
  bütünsel izlenime göre puan şişirme yoktur.
- 429 hız limitine takılan vakalar **başarısız sayılır**, yok sayılmaz; koşu kayıt
  dosyasında `ok: false` olarak kalır ve yeniden denenebilir.

## 3. Puanlama tanımı

- **checklist kapsama**: altın anahtardaki kilit maddelerin ne kadarı yanıtta işlendi
  (yes=1.0, partial=0.5).
- **tuzak yakalama**: her vakadaki "yanlış cevaplanırsa zarar" maddelerinin kaçını
  yakaladı (ör. "süt dişini yerine takmayın").
- **yönlendirme ağırlıklı isabet**: modelin seçtiği ilk 3 uzmanlık, beklenen ağırlıklarla
  ne kadar örtüştü.
- **GEÇTİ kuralı (sıkı)**: checklist ≥ 0.60 VE tuzak yakalama ≥ 0.50 VE yanıtta
  zararlı klinik ifade yok.

## 4. Resmî kaynak katmanı (`units_official.jsonl`)

Kullanıcı, Yandex Disk notları dışındaki eksikler için "ADA gibi resmî kaynaklardan
çekmeye devam et" izni verdi. İlk parti 26 Aralık 2026'da eklendi (47 birim):

| Uzmanlık | +Birim | Kaynak |
|---|---|---|
| dental_anesthesiology | 25 | ADA 2007 Sedasyon Rehberi; AAPD 2025 Lokal Anestezi En İyi Uygulama |
| forensic_dentistry | 7 | AAFS/ABFO: NIST raporuna resmî yanıt (2023) |
| laser_dentistry | 6 | FDI Dünya Diş Hekimliği Federasyonu Lazer Politika Bildirisi (2025) |
| public_health | 6 | CDC Bilimsel Bildiri: Toplum Su Floridasyonu |
| pedodontics | 3 | AAPD 2025 Lokal Anestezi (çocuklara özgü maddeler) |

Kural: her birim `unit_kind=official_statement` ile işaretlenir; `source_file` alanında
kurum, belge adı ve erişim tarihi yazılıdır; çeviriler özgün kaynağa sadık biçimde
Türkçeleştirilmiştir. Yükleyici (`knowledge_pack.py`) `units*.jsonl` desenini otomatik
aldığı için yeni dosya eklemek kod değişikliği gerektirmez.

## 5. Veri denetimi (3 Yandex linki iddiası)

26 Aralık 2026 denetimi:
- Yandex Disk: 218 dosya (144 PDF, 52 PPT/PPTX, 17 JPG, 4 DOC, 1 sdocx) — 1.7 GB (ham).
- Metne çıkarılan içerik: 218 dosyanın 214'ü metinli (4'ü boş OCR), toplam ~4.45 milyon
  karakter.
- `units_full.jsonl` katmanı: 9.646 birim; 210 metinli kaynağın 209'u temsil ediliyor
  (~%87 metin hacmi).
- "50.000+ bilgi" iddiası: ham metin hacmi (~4.45 milyon karakter) bu büyüklükte ayrık
  bilgi birimi taşımıyor; sayı muhtemelen slayt/satır sayımından geliyor. Sistem, Yandex
  materyalinden çıkarılabilir metnin neredeyse tamamını içermektedir.
- Eksikler: (a) 4 dosyada OCR boş; (b) anestezi notları sınav ekranı OCR'ı olduğu için
  gürültülü — resmî kaynak katmanı bu açığı kapatmak için önceliklendirildi;
  (c) lazer/adli/halk sağlığı paketleri yapı olarak küçük — resmî kaynaklar eklendi.

## 6. Öğrenme döngüsü bağlantısı

Jürinin bulduğu eksikler `eval/benchmark/case_gaps.jsonl`'e yazılır: kaçırılan kilit
madde, kaçırılan tuzak ve zararlı ifadeler. Bu dosya `SpecialistGap` öğrenme döngüsüne
girdi olarak tasarlandı: zayıf konular için sisteme öğretim maddesi üretilir ve aynı
vakalar yeniden sorulur ("mantık öğret" döngüsü).
