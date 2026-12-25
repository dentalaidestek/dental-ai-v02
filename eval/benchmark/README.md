# Kapalı Sınav Seti — 1000 Soru (Held-Out Benchmark)

Tarih: 2026-12-26 · Üretici: `scripts/eval/build_benchmark.py` (seed=2026, deterministik)

## Amaç

Kullanıcı kuralı: *"Bin tane farklı soru (farklı uzmanlık, farklı vaka), cevaplarını
Yandex Disk notlarından ÖNCEDEN bul ama sisteme cevapları VERME; sistem cevapladıktan
sonra karşılaştır — yeterli mi?"*

Bu klasördeki `questions.jsonl` **1000 soru** içerir. Cevap anahtarı
(`answer_key.jsonl`) **repoya işlenmez**; yalnızca değerlendiricinin elinde tutulur.
Sorular sisteme gönderilir, anahtar asla gönderilmez.

## Setin yapısı

| Özellik | Değer |
|---|---|
| Soru | 1000 (ID: B0001–B1000, hepsi benzersiz) |
| Uzmanlık | 17 (paket birimi olanların tümü; her birinden ≥ 25) |
| Kaynak | Her soru tek bir not biriminden; cevap anahtarı o birimin **verbatim** metni |
| Soru formu | 12 form: tanım, sınıflama, endikasyon, kontrendikasyon, komplikasyon, tedavi, teşhis, neden, belirti, doz, liste, açıkla |
| Vaka çerçevesi | ~150 soru (aktör notun kendi metninden: çocuk/gebe/yaşlı/erişkin) |
| Hasta dili | ~40 soru güvenli eş anlamlılarla sadeleştirilmiş ("radyografi"→"röntgen", "karies"→"çürük", "molar"→"azı dişi"...) |

## Held-out disiplini

1. Cevap anahtarı repoya İŞLENMEZ (`tests/test_benchmark_integrity.py::test_answer_key_never_committed_to_repo`
   bunu denetler) — anahtar yalnızca değerlendiricinin dosya sisteminde tutulur.
2. Sorular dosyasında cevap/evidence alanı yoktur (`test_no_answer_leakage_in_questions`).
3. Anahtar, sistemin okuduğu hiçbir yolda (`specialists_knowledge/`, DB, RAG kökü) durmaz.

## Nasıl çalıştırılır

### 1) Offline yeterlilik ölçümü (provider gerekmez)

```bash
python scripts/eval/run_benchmark.py --mode offline \
  --key /gizli/yol/answer_key.jsonl --out metrics.json
```

Ölçer: doğru uzmanlıkla arama yapıldığında kaynak birimin üst-k çıkarımı
(hit@1/3/12, MRR; strict = tam birim, lenient = dosya+bölüm) ve deterministik
yönlendirme doğruluğu (top1/top3).

### 2) Canlı sınama (dağıtık sistem + provider gerekir)

```bash
# Sistemde: SPECIALIST_AGENTS_ENABLED=1 ve SPECIALIST_BACKBONE_ENABLED=1
python scripts/eval/run_benchmark.py --mode live \
  --base-url https://<uygulama> --token-file token.txt \
  --sample 100 --out answers.jsonl --sleep 1.5
# Not: /specialists/ask günlük limiti vardır (SPECIALIST_ASK_DAILY_LIMIT, varsayılan 40).
# 1000 soru için limiti yükseltin veya --offset ile parça parça koşun.
```

### 3) Jüri karşılaştırması (anahtar vs sistem yanıtları)

```bash
python scripts/eval/run_benchmark.py --mode judge \
  --key /gizli/yol/answer_key.jsonl --answers answers.jsonl --out judged.jsonl
```

Deterministik skor: içerik-F1 (stopword süzülmüş) + kaynak gösterimi
(dosya/bölüm adı geçiyor mu). Sınır: F1 ≥ 0.30 PASS, ≥ 0.15 PARTIAL, altı FAIL.

## Bu setin bilinen sınırları (dürüst not)

- Başlık-tabanlı üretim: bir kısım soruda başlık parçası okunabilirliği düşük
  ("Gıdayı çoğunlukla kavramını tanımlayın" gibi). Bu, not PDF'lerinin
  bölümlendirme yapısından gelir; oranı ~%5-10'dur ve canlı sınama sonuçlarını
  sistematik olarak lehte çevirmez.
- Cevap anahtarı = not metni olduğu için "yanıt notta yok ama doğru" durumları
  PARTIAL/FAIL görünebilir; jüri raporu bunu ayrı sütunda (cited) raporlar.
- Uzmanlık etiketi klasör kökenlidir; bazı sorular meşru biçimde çok-uzmanlıklıdır
  (yönlendirme metriği bu yüzden ihtiyatlı yorumlanmalı).

## Canlı koşu sonuçları (2026-12-26)

LLM backbone açık/kapalı karşılaştırmalı canlı koşu ve 3 sözleşme düzeltmesi:
[`live_results/report.md`](live_results/report.md) (n=51 anlama + n=17 uçtan
uca; sağlayıcı: GLM-4-Plus). Anahtar bu koşuda da sisteme verilmedi.
