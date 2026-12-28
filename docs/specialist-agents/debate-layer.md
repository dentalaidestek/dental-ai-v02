# Sorgulama Katmanı (Multi-Agent Debate Layer)

Tarih: 2026-12-29 · Dal: `ai-motor/20-debate-layer-20261229` (taban: entegrasyon koordinatör dalı) · Modül: `app/specialists/debate.py`

## Sorun

Kullanıcı tespiti: "Sistemi sorgulayan bir hale getir — senin gibi ajanlar tartışsın:
durdun bir dakika şu olabilir, durun şu olabilir gibisinden."

Mevcut durumda cevabın kalitesini denetleyen iki mekanizma vardı, İKİSİ DE yetersizdi
"ilk akla gelen cevabı sorgulama" açısından:

| Mekanizma | Ne yapıyor | Ne yapamıyor |
| --- | --- | --- |
| `detect_contradictions` | FARKLI uzmanlıkların taslaklarını karşılaştırır | Tek uzmanlıklı sorularda (çoğunluk) karşılaştırılacak ikinci taraf yok — taslak sorgusuz geçer |
| `knowledge_pack.detect_unit_contradictions` | Kaynak birimler ARASINDA çelişki arar | Cevabın kendisini sorgulamaz; sadece kaynak havuzunu tarar |

Yani "dur bir dakika, ya şu olabilirse?" diyen bir rol sistemde hiç yoktu. Examiner
bu boşluğu yalnızca sınav tarafında kapatıyordu (bağımsız denetçi cevabı puanlar);
kullanıcıya giden cevap hattı korumasızdı.

## Çözüm: iki yeni ajan rolü

Cevap hattına (orchestrator, madde 3b) bayrak arkasında iki rol eklenir:

```
SORU → routing → uzman taslak(lar)ı
                        │
                        ▼
          ┌─────────────────────────────┐
          │ 1. SORGULAYICI (challenger)  │  birincil taslağın ana iddialarına
          │    "dur bir dakika..."       │  kanıt kökli ALTERNATİF hipotez/itiraz üretir
          └──────────────┬──────────────┘
                         ▼
          ┌─────────────────────────────┐
          │ 2. HAKEM (arbiter)          │  her itirazı kanıt bağlamıyla karşılaştırır:
          │    supported / refuted /    │  kanıt etiketi göstermek zorundadır
          │    unresolved               │
          └──────────────┬──────────────┘
                         ▼
   final cevap (sentez veya dikiş birleştirme, tartışma notlarıyla)
```

### Hükümler ve etkileri

| Hüküm | Anlamı | Yanıt metnine etkisi |
| --- | --- | --- |
| `supported` | İtiraz kanıtlı | İlgili iddia **nitelenir** (silinmez); alternatif kaynak etiketiyle sunulur |
| `refuted` | İtiraz dayanaksız | **Yok** — yalnızca denetim kaydına yazılır |
| `unresolved` | Kanıt karar vermiyor | Belirsizlik **uyarısı** olarak taşınır; gerçek gibi yazılmaz |

## Dürüstlük sözleşmesi (katmanın varlık sebebi)

1. **Tartışma cevaba yeni klinik FAKT eklemez.** Tek yönlüdür: mevcut iddiaları
   niteyler, alternatif sunar veya belirsizlik işaretler. Bilgi ekleme yasaktır —
   sentez promptu ve `answer_notes()` bu sözleşmeye göre yazılmıştır.
2. **Kanıtsız `supported` cevabı değiştiremez.** Hakem kaynak etiketi
   göstermediği her `supported` hükmü deterministik olarak `unresolved`a
   düşürülür (`_honesty_pass`). Model kendini haklı çıkarırken kanıt uyduramaz.
3. **Sessiz düşüş yasağı.** Hükmü hiç gelmeyen/bozuk gelen itiraz gizlice
   kaybolmaz; `unresolved` olarak uyarıya taşınır.
4. **`refuted` yanıt metnine girmez.** Çürütülen itirazlar cevabı şişirmez;
   yalnızca denetim kaydında (SpecialistConsultation.debate_json) yaşar.
5. **Orijinal iddia korunur.** Nitelenen iddia cevaptan silinmez — alternatifiyle
   birlikte sunulur (testle sabit: `test_orchestrator_debate_on_legacy_merge`).

## Bütçe ve güvenlik

- Soru başına en fazla **2 sağlayıcı çağrısı** (1 sorgulayıcı + 1 hakem).
  İtiraz çıkmazsa hakem çağrılmaz (1 çağrı); anahtar iddiası olmayan taslak
  sorgulanmaz (0 çağrı). Testle sabit: `test_run_debate_budget_at_most_two_calls`.
- **`SPECIALIST_DEBATE_ENABLED=0` (varsayılan): davranış öncekiyle birebir
  aynıdır.** Katman hiç tetiklenmez; `test_orchestrator_debate_off_behavior_unchanged`
  çağrı listesinin tek taslak çağrısından ibaret olduğunu doğrular.
- Katmanın herhangi bir adımı hata verirse orchestrator tartışmasız akışa döner
  — soru sahipsiz kalmaz (`test_orchestrator_debate_failure_falls_back_cleanly`).
- Kanıt bağlamı mevcut retrieval'den (knowledge_pack) gelir; ikinci bir
  altyapı kurulmaz, provider zinciri study_provider hedeflerini kullanır
  (`purpose=debate-challenge:<specialty>`, `debate-arbiter:<specialty>`).

## Denetlenebilirlik

- Tam tartışma kaydı (`claim/challenge/alternative/verdict/evidence/rationale`)
  `SpecialistConsultation.debate_json` alanına yazılır (additive migration;
  PostgreSQL `ADD COLUMN IF NOT EXISTS`, SQLite `PRAGMA table_info` kontrolü —
  `app/main.py`).
- API görünümü (`public_answer()["debate"]`): `enabled`, `considered`,
  `refuted` (sayı), `upheld` ve `unresolved` listeleri. `refuted` maddeleri
  burada yalnızca sayı olarak yer alır.
- Backbone sentezine tartışma `upheld`+`unresolved` olarak girer; `refuted`
  payload'a hiç konmaz (`backbone.synthesize(debate=...)`, geriye uyumlu:
  parametre verilmezse payload öncekiyle birebir aynıdır — testle sabit).

## Neden cevap hattı (karar gerekçesi)

Kullanıcı talimatı "en iyisi hangisinde onu yap" idi. Değerlendirilen adaylar:

1. **Cevap hattı (orchestrator)** — SEÇİLDİ. Kullanıcının okuduğu klinik cevabın
   üretildiği tek yol; en sık hata yüzeyi (halüsinasyon/kaynak karışıklığı
   burada kullanıcıya görünür) ve sistemin tamamını kapsıyor.
2. **Examiner (`evaluate_answer`)** — reddedildi. Zaten bağımsız denetçi
   değerlendirmesi var; ikinci tartışma katmanı aynı denetimi iki katmana
   çıkarır, kullanıcı görmesine katkı sıfır.
3. **Öğrenci öğrenme akışı (StudyReview)** — reddedildi. Öğrenci hataları
   zaten examiner sınıflandırıyor; tartışma burada pedagojik değer katmaz.

## Testler

`tests/test_specialist_debate.py` (11 test, stub'lanmış sağlayıcı — network yok):

- flag kapalı = birebir eski davranış, tek taslak çağrısı
- sözleşme ayrıştırma: boş iddia düşer, ≤4 itiraz, severity normalizasyonu
- dürüstlük geçişi: kanıtsız supported → unresolved; bozuk hüküm → unresolved
- bütçe: 2 çağrı üst sınırı, itiraz yoksa 1, anahtar iddia yoksa 0
- metin etkisi: niteleme + kanıt etiketi + uyarı girer, refuted girmez,
  orijinal iddia silinmez
- entegrasyon: legacy merge ve backbone sentez yolları, denetim kaydı kalıcılığı,
  hata durumunda temiz geri dönüş, API görünümü

## Etkinleştirme

```
SPECIALIST_DEBATE_ENABLED=1   # varsayılan 0
```

Maliyet notu (dürüst): açıkken soru başına +1 ila +2 sağlayıcı çağrısı
(itiraz yoksa +1, itiraz varsa +2). Birim maliyet modeli için bkz.
`cost-report-20261228.md`.
