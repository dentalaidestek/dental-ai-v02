# Klinik Vaka Değerlendirme Seti — 500 PubMed Bağlantılı Vaka Adayı (`evaluation/real_clinical_cases/`)

Branch `ai-motor/real-eval-cases-20261228` · base `origin/main` @ `adcfe0601b` (V102) · 2026-12-28

## Amaç

Birleşik Klinik Motor'un (ve uzman ajanlarının) vaka girdileriyle sınanması için hazırlanan 500 kayıtlık değerlendirme seti. Kayıtlar PubMed PMID bağlantıları taşır; kaynakların tamamı bu PR çalışmasında canlı olarak bağımsız doğrulanmamıştır. Sahibin kuralı:

> "PubMed gibi yerlerde paylaşılmış vakalardan test vakaları oluştur — kesinlikle
> tedavi yöntemi/teşhis kısmı girmeyecek; gerçek vakanın yaşı, cinsiyeti,
> endikasyonları, şikayeti, tespit edilmiş problemleri... şeklinde örneklerle.
> Aynı vakanın teşhis/tedavi kısmını da al ama onları testte kullanmayacağız;
> en son bizim sistemin bulduğu yanıt ile kıyaslayacağız. 500 tane o şekilde
> gerçek vaka olsun."

## Setin yapısı

Makale başlıkları tanıyı veya tedaviyi doğrudan ele verebildiği için test kayıtlarında kullanılmaz; her vaka yalnızca `Vaka R0001` gibi nötr bir etiket taşır. Kaynağın izlenebilirliği PMID, DOI, dergi, yıl ve PubMed URL'si ile korunur.


| Dosya | İçerik | Repoda mı |
|---|---|---|
| `cases_500.jsonl` | 500 PubMed bağlantılı vaka adayının TEST GİRDİSİ: `id`, `title`, `question` (Türkçe hasta anlatımı, `eval/benchmark/cases_multi.jsonl` ile aynı form), `patient` (yaş/cinsiyet), `input` (yapılandırılmış sunum: şikayet, öykü, klinik bulgular, görüntüleme bulguları, endikasyon, tıbbi öykü/ilaç/alerji), `source` (PMID/DOI/journal/yıl) | **EVET** |
| `stats.json` | Seçim istatistikleri: uzmanlık dağılımı, yaş/cinsiyet, MeSH sorgu dağılımı, vision kodu kapsamı, elenme nedenleri | **EVET** |
| `source_verification_status_20261228.json` | Yapısal kontrol durumu ve canlı PubMed doğrulamasının yeniden yapılmadığına ilişkin manifest | **EVET** |
| **Cevap anahtarı** (teşhis/tedavi/diferansiyel/uzmanlık/vision kodları) | `gold` kayıtları | **HAYIR — repoya asla işlenmez** (held-out disiplini; aşağıda) |

### Cevap anahtarı (gold) ve sızıntı sınırı

- Bu PR'da, repo branch'inde veya eklenen dosyalarda gold cevap anahtarı yoktur.
- Önceki açıklamada anahtarın ayrıca teslim edildiği ve `real_cases_gold_key.jsonl` adıyla tutulduğu yazıyordu; bu çalışmada böyle bir dosya veya teslim kanıtı bulunamadı. Bu nedenle ayrı teslim edildiği doğrulanmış kabul edilmez.
- PMID kaynağına dönülebilmesi, PubMed kaydının hâlen mevcut olduğunu veya özetin klinik gold olarak doğru olduğunu tek başına kanıtlamaz.
- Kullanım sırası: (1) `python scripts/run_real_clinical_cases.py` ile varsayılan 10 vaka için sağlayıcı çağrısı yapmayan kuru hazırlık yapılır; (2) sağlayıcı çağrısı ancak `--execute` ile açılır; (3) motor yanıtı yalnız ayrı, klinisyenlerce doğrulanmış gold anahtarla kıyaslanır.
- **PMID/DOI/dergi/kaynak URL'si ve özgün makale başlığı motor promptuna gönderilmez.** Gold anahtarı bu PR'da bulunmadığından doğruluk/duyarlılık/özgüllük puanı üretilemez.

## Üretim yöntemi

1. **Toplama** — PubMed E-utilities, 10+13 diş-hekimliği MeSH/tam-metin sorgusu
   (`Case Reports[ptyp]` + English; diş hastalıkları, periodontal, ağız hastalıkları,
   çene hastalıkları, dental travma, diş anomalileri, TME, peri-implantitis, ortodonti,
   çene kistleri, dental anestezi, implantoloji, pedodonti, okluzyon, tükürük,
   orofasiyal ağrı, malzeme + geniş tarih aralıkları). 5.000+ tekil PMID tarandı;
   yaş+cinsiyet+ağız-diş içeriği filtresiyle **1.510 aday**.
2. **Yapılandırma** — iki aşamalı üretim (dürüst kayıt): ilk oturumda z-ai
   GLM-4-Plus batch çıkarımı kullanıldı; API hız limitine (429) takılması ve oturum
   geri dönüşümüyle ara verinin kaybı üzerine tam üretim, **agent tabanlı GLM
   hattıyla** tamamlandı (glm-5.3; 50 batch × 30 vaka; her batch'te zorunlu
   kendinden-sonralı sızıntı denetimi ve gerekirse hasta-dili yeniden yazım turu).
   Vaka başına üretilenler: girdi alanları (Türkçe, sızıntı yasaklı), `question`
   (Türkçe birinci-ağız hasta anlatımı), gold (teşhis/tedavi/diferansiyel/sonuç/
   uzmanlık/vision kodları). 1.510/1.510 aday işlendi.
3. **Doğrulama ve seçim** — kurallar (merkezi doğrulayıcı, tüm 1.510 kayıt üzerinde):
   - `ok=true` + yaş + cinsiyet + şikayet + en az 60 karakter soru + dolu gold;
   - **girdi-teşhis/tedavi sızıntısı yasak**: gold'un ayırt edici tokenları (≥6 karakter,
     Türkçe aksan katlamasıyla normalize) girdi ve soruda geçemez; anatomi/konum/
     niteleyici ve hastanın kendi bildiği durumlar (travma, gömülü diş, çekilme öyküsü,
     miniscrew vb.) beyaz listededir; ayrıca yüksek riskli tanı leksikonu (granulom,
     ameloblastom, sarkom, ankiloz, rezorpsiyon, periimplantitis vb.) hem girdi hem
     gold'da geçerse vaka düşer;
   - sızıntı taşan girdiler için LLM onarım turu: girdi yalnız gözlem diline yeniden
     yazılır, aynı denetimden tekrar geçmek zorundadır;
   - izinli uzmanlık anahtarları (22 + alias) ve izinli vision kodları (80) dışındakiler elenir;
   - aynı (yaş, cinsiyet, teşhis) üçlüsünden en fazla 3; aynı teşhisten en fazla 10;
   - uzmanlık başına en fazla 60 (dağılım dengesi); PMID tekil.
4. **Sonuç** — 1.510 çıkarıldı → 1.290 kural-geçer (**%85,4**; 191 `ok=false` haklı ret:
   veteriner vakaları, tek-hastalı seri olmayan raporlar, cinsiyeti hiç yazılmayan
   raporlar vb.) → uzmanlık başına 60 sınırı sonrası 756 kullanılabilir → **500 vaka
   seçildi** (istatistikler `stats.json`). 19 uzmanlık temsil ediliyor (en yüksek
   oral_surgery/endodontics/periodontology 60 sınırında; dental_materials,
   dental_public_health ve forensic_dentistry PubMed Case Reports havuzunda
   yeterli gerçek vaka bulunamadığından boştur — uydurulmadı).

## Dürüst sınırlar

- **Kaynak, özet düzeyi**: yapılandırma vaka RAPORU ÖZETİNDEN yapıldı; tam metin
  ayrıntısı (ölçümler, takip tabloları) taşınmamıştır. Kaynak doğruluğu PMID ile
  doğrulanabilir.
- **Tek vaka raporlarının doğası**: bazı raporlar tanıyı sunumla iç içe anlatır; onarım
  turuna rağmen ayrılamayan vakalar elenmiştir (sayılar `stats.json.rejected` içinde).
- **Türkçe girdi**: `question` ve `input` alanları LLM çıkarımıyla üretildi (kaynak
  İngilizce). Hasta adı/soyadı/telefon gibi kimlik yoktur (PubMed vaka raporları
  zaten tanımsızdır; PII taraması yapıldı).
- Bu set **klinik doğrulama değil, sistem karşılaştırma setidir**; jüri kararı
  hekim onayı ister (release kapısı kuralı değişmez).

## Bütünlük testleri

```
python -m pytest -q tests/test_real_clinical_cases.py
```

Denetlenenler: tam 500 vaka; tekil id/PMID; zorunlu alanlar; vaka kayıtlarında
`gold/diagnosis/treatment` anahtarı YOK; repoda gold-benzeri dosya YOK; yaş 1-100;
cinsiyet M/F; PubMed kaynak URL'i.

## Kaynak ve üretim beyanlarının doğrulama durumu

- Önceki branch'te bulunan kaynak doğrulama manifesti `2026-12-29` tarihi taşıyordu. Bu tarih 2026-12-28 değerlendirme tarihinden ileride olduğu için manifest silindi; 500/500 canlı PubMed doğrulaması iddiası geri çekildi.
- Bu PR çalışmasında bağımsız yeniden yapılan yapısal kontroller: 500 kayıt, 500 tekil vaka ID'si, 500 tekil PMID, 500 nötr başlık, boş PMID yok ve `diagnosis/treatment/gold/answer_key` alanı yok.
- PMID'nin PubMed'de mevcut olması, dergi/yılın eşleşmesi ve makale özetinin kaynakla birebir doğrulanması henüz yeniden yapılmadı. Güncel durum: `source_verification_status_20261228.json`.
- 1.510 aday, 1.290 kural-geçer ve uzmanlık dağılımı gibi üretim sayıları önceki hazırlama sürecinin beyanlarıdır; ham NCBI cevapları, batch günlükleri ve klinik anotatör imzalı kayıtlar bu PR'a dahil değildir. Bu sayılar bağımsız doğrulama yerine üretici provenance bilgisi olarak okunmalıdır.

## Kullanım (Ekip 20 / 00 için)

- Gerçek motor koşucusu: `python scripts/run_real_clinical_cases.py --max-cases 10`
  kuru hazırlık; yapılandırılmış `input` alanları ve hasta sunumu güvenli prompta
  dönüştürülür. `--execute --max-cases 10` gerçek uzman orkestratör çağrısını
  etkinleştirir; 50'den fazla canlı vaka için ayrıca `--confirm-large-run` gerekir.
- Test seti kontrolü: `python -m pytest -q tests/test_real_clinical_cases.py tests/test_real_clinical_case_runner.py`.
- Bu koşucu, motor yanıtlarını, uzmanlık bazlı kaynakları ve
  `ClinicalEvidenceBundle` (iddia destek durumu, kaynak seviyesi, belirsizlikler,
  eksik bilgiler) çıktısını JSONL olarak dışarı yazar; no-op oturum nedeniyle
  değerlendirme DB'sine danışma kaydı yazmaz. Gold anahtar olmadan klinik
  doğruluk puanı veya eğitim başarısı hesaplanmaz.
- Çok modlu (vision+klinik) denemeler için gold'da `vision_finding_codes` beklenen
  kanonik kodları taşır (görsel kanıt yoksa boş — bu vakalarda görüntü dosyası yoktur;
  kodlar yalnızca özetde tarif edilen görüntüleme bulgularından türetilmiştir).
