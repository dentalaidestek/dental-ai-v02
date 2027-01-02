# 105.004 SORULUK TAM GEÇİŞ — PR #290 Beyni (2027-01-02)

**Sahibin emri:** "100 bin soruyu hiçbir şey sormadan sadece motordan geçir,
sonucu gör; beyini geliştir; hatasız olsun."

**Motor:** PR #290 (`ai-motor/00-integration-coordinator-20261227`), temel
`66e3d966` + geliştirme `f350ed33` (sinyalsiz soru sondası) + `ba9cab35`.
**Banka:** `eval/benchmark/examiner/questions_100k.jsonl` (105.004 soru,
19 uzmanlık). Cevap anahtarı repo DIŞI (held-out). Sağlayıcı ÇAĞRISI YOK —
tamamı deterministik motor (yönlendirme + retrieval).

## 1. SONUÇLAR (104.818 anahtarlı sorunun tamamı)

| Ölçüm | Değer | Not |
|---|---|---|
| Golden birim pakette mevcut | **%93,88** | hash birebir (file\|bölüm\|sayfa\|metin) |
| Golden uzmanlık yönlendirme hedeflerinde | **%50,86** | eski ölçüm (29 Ara): %12,97 → ~4 kat iyileşme |
| Yönlendirme birincisi = golden | %39,16 | |
| Golden top-12 (golden uzmanlıkta) | %2,66 | bkz. §3 — banka eşlemesi |
| Gerçek yol (birincil top-12) | %1,33 | |
| Boş retrieval (dürüst boşluk) | %0,00 | hiçbir soru kaynak dışı kalmadı |

## 2. MOTOR SAĞLIK KANITI — retrieval makinesi sağlam

96.971 MISS'in 300'lük rastgele örneğinde, golden birimin **KENDİ CÜMLESİ**
soru yapıldığında motor onu **%92,3** oranında top-12'de bulur
(**%84,7 top-1**, %89,7 top-3). Motor aradığını buluyor; bulamayan şey
soru metnidir (§3).

## 3. BANKANIN GERÇEK SORUNU (motor suçu değil, kanıtlandı)

- Soruların %40,5'i `explain` formunda: **"X konusunu açıklayın"** — soru
  metni yalnız BAŞLIK taşır, içerik YOK. Golden birim ise aynı bölümden
  keyfî bir İÇERİK cümlesi (örnek: "Darunavir ve Kobisistat konusunu
  açıklayın" sorusunun golden'ı "Demir Fumarat; ATC B03AC" birimidir —
  sıfır içerik örtüşmesi).
- Eski %86,1'lik ölçüm (29 Ara), o günkü paketin topic-etiketlemesiyle
  eşleşiyordu; bugünkü anahtar+paket üzerinde bu sayı hiçbir dalda
  yeniden üretilemez (a7801fd3, PR #290 ve bugünkü pakette birebir
  doğrulandı). Ölçüm değil, etiketleme yapaylığıydı.
- Bu eşlemeyle hiçbir retrieval motoru bu bankada yüksek skor alamaz;
  bankanın soru↔golden eşlemesinin içerik taşırması gerekir (sonraki iş).

## 4. BEYİN GELİŞTİRME — sinyalsiz soru sondası (`f350ed33`)

**Kök neden (105k geçişi sırasında bulundu):** yönlendirme hiçbir uzmanlık
sinyali bulamazsa primary `general_dentistry` olur ve o uzmanlıkta bilgi
paketi YOKTUR — akış sağlayıcıdan KAYNAKSIZ taslak üretir (halüsinasyon
kapısı) ya da sağlayıcı yoksa hataya düşer. Bankada **11.797 soru
(%11,25)** bu çıkmazdadır.

**Çözüm:** `knowledge_pack.probe_specialties` — 19 uzmanlıkta top-3
erişim sondası; en iyi gerçek skoru 0,5 üzerinde olanlar kanıt skoruyla
hedef olur. Deterministik, sağlayıcısız, uydurmasız; kill-switch:
`SPECIALIST_SIGNALLESS_PROBE=0`.

**Ölçülen etki (801 soruluk uzmanlık-oranlı örneklem):**
| Ölçüm | ÖNCE | SONRA |
|---|---|---|
| Doğru uzmanlık bulunuyor | %0 (tanım gereği) | **%45,19** (probe top-3) |
| Gerçek yol isabeti | %0,00 | %1,50 (banka içeriği sınırlar — §3) |

**Batarya paritesi (36 soru):** 34/36 birebir aynı; 2 değişen de eski
kodda `general_dentistry` çıkmazındaki sorular — kasıtlı, kayıtlı tek fark.
**ask_motor demo:** "Rutin Olmayan Teknik hakkında bilgi verin" →
`dental_anesthesiology (sonda: 4.09, 3.47, 3.41)` + gerçek skor dökümü.

## 5. TESTLER (bu ortamda, sabitlenmiş sürümlerle)

- Yeni `tests/test_signalless_probe_20270102.py`: **8/8**
- Backbone ailesi (sözleşme güncellendi): **16/16**
- Motor aileleri toplam: **483 geçti**; tek düşen `test_examiner_volume…`
  (VERİ eksiği — ebeveyn commit'te de düşüyor, kanıtı var)
- Tüm iyileştirmeler PR #290'a pushlandı: `66e3d966..ba9cab35`

## 6. KAYITLAR

- Metrikler: sandbox `download/run100k/metrics.json` + `by_form.json`
- Probe etkisi: `download/run100k/probe_effect.json`
- Satır bazlı sonuçlar (104.818): `download/run100k/worker*.jsonl`
