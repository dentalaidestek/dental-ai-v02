# Gerçek Klinik Vaka Değerlendirme Seti — 500 PubMed Vakası (`evaluation/real_clinical_cases/`)

Branch `ai-motor/real-eval-cases-20261228` · base `origin/main` @ `adcfe0601b` (V102) · 2026-12-28

## Amaç

Birleşik Klinik Motor'un (ve Ekip 20 uzman ajanlarının) **gerçek yayımlanmış vakalarla**
ölçülmesi için sahip emriyle üretilen değerlendirme seti. Sahibin kuralı:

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
| `cases_500.jsonl` | 500 gerçek vakanın TEST GİRDİSİ: `id`, `title`, `question` (Türkçe hasta anlatımı, `eval/benchmark/cases_multi.jsonl` ile aynı form), `patient` (yaş/cinsiyet), `input` (yapılandırılmış sunum: şikayet, öykü, klinik bulgular, görüntüleme bulguları, endikasyon, tıbbi öykü/ilaç/alerji), `source` (PMID/DOI/journal/yıl) | **EVET** |
| `stats.json` | Seçim istatistikleri: uzmanlık dağılımı, yaş/cinsiyet, MeSH sorgu dağılımı, vision kodu kapsamı, elenme nedenleri | **EVET** |
| **Cevap anahtarı** (teşhis/tedavi/diferansiyel/uzmanlık/vision kodları) | `gold` kayıtları | **HAYIR — repoya asla işlenmez** (held-out disiplini; aşağıda) |

### Cevap anahtarı (gold) nerede?

- `eval/benchmark` held-out disipliniyle birebir: **anahtar repoya commit edilmez**
  (`tests/test_real_clinical_cases.py::test_gold_key_never_committed_to_repo` bunu denetler).
- Anahtar sahibine ayrı olarak teslim edilir (`real_cases_gold_key.jsonl`, değerlendiricide
  tutulur) ve her kayıt PMID'sini taşıdığı için kaynaktan her zaman geri getirilebilir:
  `source.url` → PubMed sayfası.
- Kullanım sırası: (1) `python scripts/run_real_clinical_cases.py` ile varsayılan
  10 vaka için sıfır-provider-çağrılı kuru hazırlık yapılır; (2) motor sağlayıcıları
  açıkça etkinleştirildikten sonra `--execute` seçeneği gerçek uzman orkestratörünü
  çağırır; (3) üretilen yanıtlar, ayrı ve hekimce doğrulanmış gold anahtarla kıyaslanır.
  **PMID/DOI/dergi/kaynak metaverisi ve tanı sızdırabilecek özgün makale başlığı
  motor promptuna gönderilmez.** Gold anahtarı bu PR'da bulunmadığından bu PR tek
  başına doğruluk/duyarlılık/özgüllük puanı üretmez.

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

## 2026-12-29 canlı doğrulama turu (sahip emri: "bilgiler tek tek açılıp işlensin ve sınansın")

- **1.510/1.510 aday kayıt tek tek açılıp işlendi** (50 batch ajanı + onarım turları;
  0 işlenmemiş). Kural motoru: 1.290 geçerli, sızıntı 0
  (retler: 191 haklı `ok=false` + 29 cinsiyetsiz).
- **500/500 seçili vakanın PubMed kaynağı canlı doğrulandı** (NCBI E-utilities,
  her PMID tek tek): PMID mevcut, dergi 500/500, yıl 500/500, başlık 495 otomatik +
  5 kısa başlık birebir önek eşleşmesi → kanıt:
  `source_verification_20261229.json`.
- **Bilgi havuzu kayıt-bazlı denetimi**: `study-1000` (1.000 kayıt / 18.967 bilgi
  parçası) dahil 9 dosya / **53.841 bilgi parçası tek tek denetlendi** — 0 boş
  kayıt, 0 eksik id → `tests/academic_v2/knowledge_audit_20261229.json`.
- **Kaynak kataloğu bağlantı turu** (10-kaggle dalındaki 62 kaynaklı katalog
  temelinde): 46/62 HTTP ile açıldı; 9'u tam-sayfa ikinci turda içerik düzeyinde
  doğrulandı; 3 gerçek bulgu (Mendeley `3p6rbrp8yb` ölü → canlı yedek
  `kx52tk2ddj`; Roboflow `apex-detection-resorption` kaldırılmış olabilir;
  MMOral HF artifact'ı 100-pano alt küme) →
  `../vision/source_link_probe_20261229.json`.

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
