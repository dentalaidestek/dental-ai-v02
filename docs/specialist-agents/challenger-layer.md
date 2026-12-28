# Sorgulama Katmanı (Challenger + Arbiter Layer)

Tarih: 2026-12-29 · Dal: `ai-motor/20-debate-layer-20261229` (taban: entegrasyon koordinatör dalı `ai-motor/00-integration-coordinator-20261227`) · Modül: `app/specialists/challenger.py` · Bayrak: `SPECIALIST_CHALLENGER_ENABLED` (varsayılan 0)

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
   final cevap (sentez veya dikiş birleştirme, sorgulama notlarıyla)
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
   yalnızca denetim kaydında (`SpecialistConsultation.challenger_json`) yaşar.
5. **Orijinal iddia korunur.** Nitelenen iddia cevaptan silinmez — alternatifiyle
   birlikte sunulur (testle sabit: `test_orchestrator_challenger_on_legacy_merge`).

## Bütçe ve güvenlik

- Soru başına en fazla **2 sağlayıcı çağrısı** (`challenger:<specialty>` +
  `arbiter:<specialty>`). İtiraz çıkmazsa hakem çağrılmaz (1 çağrı); anahtar
  iddiası olmayan taslak sorgulanmaz (0 çağrı). Testle sabit:
  `test_run_challenger_budget_at_most_two_calls`.
- **`SPECIALIST_CHALLENGER_ENABLED=0` (varsayılan): davranış öncekiyle birebir
  aynıdır.** Katman hiç tetiklenmez; `test_orchestrator_challenger_off_behavior_unchanged`
  çağrı listesinin tek taslak çağrısından ibaret olduğunu doğrular.
- Katmanın herhangi bir adımı hata verirse orchestrator sorgulamasız akışa döner
  — soru sahipsiz kalmaz (`test_orchestrator_challenger_failure_falls_back_cleanly`).
- Kanıt bağlamı mevcut retrieval'den (knowledge_pack) gelir; ikinci bir
  altyapı kurulmaz, provider zinciri study_provider hedeflerini kullanır.

## Denetlenebilirlik

- Tam sorgulama kaydı (`claim/challenge/alternative/verdict/evidence/rationale`)
  `SpecialistConsultation.challenger_json` alanına yazılır (additive migration;
  PostgreSQL `ADD COLUMN IF NOT EXISTS`, SQLite `PRAGMA table_info` kontrolü —
  `app/main.py`).
- API görünümü (`public_answer()["challenger"]`): `enabled`, `considered`,
  `refuted` (sayı), `upheld` ve `unresolved` listeleri. `refuted` maddeleri
  burada yalnızca sayı olarak yer alır.
- Backbone sentezine sorgulama `upheld`+`unresolved` olarak girer; `refuted`
  payload'a hiç konmaz (`backbone.synthesize(challenger=...)`, geriye uyumlu:
  parametre verilmezse payload öncekiyle birebir aynıdır — testle sabit).

## İsimlendirme kararı: challenger ≠ peer-challenge (ÇAKIŞMA ÇÖZÜMÜ)

Bu teslim sırasında tespit edildi: 10-dalında (`ai-motor/10-kaggle-vision-20261227`
@ `c483207a`) aynı kullanıcı talimatından üretilmiş **farklı bir tartışma
katmanı** mevcut — "peer challenge round" (`SPECIALIST_DEBATE_ENABLED` bayrağı,
`app/specialists/debate.py`, `SpecialistConsultationDebate` tablosu). İki katman
aynı modül/test yollarını ve bayrak adını kullanıyordu; ikisi de koordinatör
dalına açıksa add/add çakışması kaçınılmazdı.

**Çözüm (bu daldaki kararla):** bu katman `challenger` kimliğine taşındı —
modül `challenger.py`, test `test_specialist_challenger.py`, bayrak
`SPECIALIST_CHALLENGER_ENABLED`, API alanı `challenger`, kalıcılık
`challenger_json`. İki katman artık **kompozit** çalışabilir:

| | Bu katman (challenger+arbiter) | 10-dal peer-challenge round |
| --- | --- | --- |
| Tetik | TÜM sorular (tek uzmanlıklı dahil — çoğunluk durumu) | Yalnız ≥2 taslaklı sorular |
| Kim sorguluyor | Bağımsız sorgulayıcı ajan → hakem hüküm verir | Uzmanlar birbirini sorgular; itiraz edilen ajan kendini savunur |
| Arabuluculuk | Var (hakem + deterministik dürüstlük geçişi) | Yok (kabul/ret/revize itiraz edilen ajanın kararı) |
| Bayrak | `SPECIALIST_CHALLENGER_ENABLED` | `SPECIALIST_DEBATE_ENABLED` |
| Kalıcılık | `SpecialistConsultation.challenger_json` (sütun) | `SpecialistConsultationDebate` (tablo) |
| Yanıt bölümü | "Sorgulama ve alternatifler" | "Uzmanlar arası itiraz turu" |

Tek katman istenirse seçim sahibindir; iki katman birlikte açılırsa cevapta iki
bağımsız bölüm görünür (bütçe: challenger ≤2 + peer ≤6 çağrı).

## Neden cevap hattı (karar gerekçesi)

Kullanıcı talimatı "en iyisi hangisinde onu yap" idi. Değerlendirilen adaylar:

1. **Cevap hattı (orchestrator)** — SEÇİLDİ. Kullanıcının okuduğu klinik cevabın
   üretildiği tek yol; en sık hata yüzeyi (halüsinasyon/kaynak karışıklığı burada
   kullanıcıya görünür) ve sistemin tamamını kapsıyor.
2. **Examiner (`evaluate_answer`)** — reddedildi. Zaten bağımsız denetçi
   değerlendirmesi var; ikinci tartışma katmanı aynı denetimi iki katmana
   çıkarır, kullanıcı görmesine katkı sıfır.
3. **Öğrenci öğrenme akışı (StudyReview)** — reddedildi. Öğrenci hataları
   zaten examiner sınıflandırıyor; tartışma burada pedagojik değer katmaz.

## Testler

`tests/test_specialist_challenger.py` (11 test, stub'lanmış sağlayıcı — network yok):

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
SPECIALIST_CHALLENGER_ENABLED=1   # varsayılan 0
```

Maliyet notu (dürüst): açıkken soru başına +1 ila +2 sağlayıcı çağrısı
(itiraz yoksa +1, itiraz varsa +2). Birim maliyet modeli için bkz.
`cost-report-20261228.md`.

Ölçüm dürüstlüğü: bu katman tartışma kaydı üretir; **yanıt kalitesinin arttığına
dair ölçüm iddiası YOKTUR** — canlı isteklerde latency, itiraz üretim oranı,
hüküm dağılımı ölçülmedikçe iyileşme beyan edilmez.
