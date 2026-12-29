# Canlı Koşu Raporu — LLM Backbone Açık/Kapalı Karşılaştırması

Tarih: 2026-12-26 · Branch: `feature/dental-specialist-agents-learning-system`
Yöntem: gerçek `answer_question` hattı, sağlayıcı köprüsü = GLM-4-Plus (z-ai),
sandbox yerel koşucu. **Cevap anahtarı sistemin hiçbir adımına verilmedi**;
yalnızca koşudan sonra jüri karşılaştırmasında kullanıldı (repo dışı dosya).

## 0. Koşu sırasında bulunan ve düzeltilen 3 hata (ölçüm → düzeltme → yeniden sınav)

| # | Bulgu (ölçümle) | Düzeltme | Test |
|---|---|---|---|
| 1 | `enriched_query` sorguları tek yığında birleştiriyordu → terim kapsama skoru sulanıyordu; altın birim top-12'den düşüyordu (B0002: sıra 10 → 0) | `retrieval_context_queries()` sorguları AYRI verir; `retrieve_multi()` sorunun kendi top-12'sini TAM GARANTİ eder, +8 ek slot model terimlerinin en iyi sıra birleşimine | 3 test |
| 2 | Model belirsiz sorularda `general_dentistry`'i BİRİNCİL seçiyordu (51 soruluk örneklemde 16 kez) — o ajanın bilgi paketi yok → soru kaynaksız kalıyordu | `route_from_understanding` somut uzmanlık varken yönlendirici ajanı asla birincil yapmaz + understand promptu açıkça söyler | 1 test |
| 3 | Bilgi paketi boş hedefler için de uzman taslağı (sağlayıcı çağrısı + süre) harcanıyordu; kaynaksız taslak halüsinasyon riski de taşıyor | bağlamı boş çıkan hedef, elde taslak varsa çağrılmaz (soru sahipsiz kalmaz: tüm hedefler boşsa ilk hedef yine çağrılır) | 1 test (+1 mevcut test güncellendi) |

Toplam test: **46 geçer** (41 mevcut + 5 yeni; 1 mevcut test yeni sözleşmeye göre paket tohumlamasıyla güncellendi).

## 1. Anlama + yönlendirme katmanı (n=51, uzmanlık başına 3 soru: hasta-dili/vaka/düz)

| Ölçüm | LLM backbone | Deterministik (aynı örneklem) | 1000 soruluk offline taban |
|---|---|---|---|
| Anlama çağrısı başarılı | 47/51 | — | — |
| **Yönlendirme top1** (anlama başarılılarda) | **%40,4** | %9,8 | %21,0 |
| **Yönlendirme top3** | **%57,4** | — | %26,4 |
| Uçtan uca erişim (yönlendiricinin uzmanlığıyla altın birim top-12) | **%27,7** | (top1 %9,8 ile) | %15,0 |
| Doğru uzmanlıkla erişim (zengin sorgu, çoklu arama) | %76,6 | %60,6 (düz soru, tam set) | %83,9 (düz soru) |
| Anlama gecikmesi | ort. 13,9 sn | 0 | 0 |

Düzeltme etkisi (aynı 51 soru): top1 %36,7 → **%40,4**; top3 %51,0 → **%57,4**;
uçtan uca %24,5 → **%27,7**; `general_dentistry` ölü yolu 16 → **1**.

**Yanlış yönlendirme analizi (31 soru):** çoğunluğu (a) OCR-gürültülü başlık
soruları ("E eş e e mma nedir?"), (b) tıbben savunulabilir alternatifler
(ör. "çiğneme yüzü ilişkisi" → oklüzyon; altın etiket ortodonti; "hipertansif
kriz" → ilk yardım; altın etiket cerrahi hastalık), (c) çok-uzmanlıklı sorular.
Klasör-kökenli altın etiket tek başına yönlendirme doğruluğunun alt sınırıdır.

## 2. Uçtan uca yanıt kalitesi (n=17, uzmanlık başına 1 hasta-dili öncelikli soru)

| Ölçüm | Değer |
|---|---|
| Yanıt üretildi | 17/17 (0 cevapsız) |
| LLM modu | 16/17 (%94; 1'i 429 penceresinde deterministik yedeğe düştü — yedek akış çalıştı) |
| **Altın KAYNAK sistemin eriştiği taslaklarda** | **11/17 (%64,7)** |
| **Altın uzmanlık top-3 yönlendirmede** | **12/17 (%70,6)** |
| **Kaynak gösteren yanıt** (dosya/bölüm adı) | **12/17 (%70,6)** |
| Jüri içerik-F1 (kelimesi kelimesine) | PASS 0 · PARTIAL 6 · FAIL 11 · ortalama F1 0,07 |
| **Erim (recall): altın metin terimlerinin yanıtta kapsanması** | **ortalama %38,1** |
| Gecikme | p50 43 sn · p90 275 sn (429 geri çekilmeleriyle; temiz akış 30-60 sn/soru) |
| Sağlayıcı bütçesi | 223 başarılı çağrı (~574K prompt + ~125K üretim token) |

### Jüri F1 neden düşük — dürüst açıklama (örneklerle)

`content_f1` yanıt ile altın birimin **kelimesi kelimesine** örtüşmesini ölçer.
LLM yanıtları not içeriğini yeniden ifade ettiği için ölçüm kaliteyi olduğundan
düşük gösterir:

- **B0346** (oral patoloji): yanıt "LTB4, C5a, kallikrein — nötrofiller üzerinde
  güçlü kemotaktik ajanlar" diyor; altın birimin birebir içeriği. Sistem altın
  KAYNAĞI bulmuş ve göstermiş (golden_src=doğru, cited=doğru). Jüri F1: 0,018 → FAIL.
- **B0212** (radyoloji): MRG tanımı doğru, gerçek dosya/bölüm/sayfa ile kaynaklı.
  Altın kesinlikle farklı bir madde alt kümesi → F1 0,036.
- **B0029** (ilk yardım): klinik olarak doğru, adım adım, sayfa kaynaklı yanıt →
  F1 0,12 (PARTIAL sınırında).
- **B0116** (adli): soru OCR gürültüsü ("Akl rasealygs medemiyi"); sistem terimin
  bilgi tabanında olmadığını dürüstçe söyledi, uydurma YAPMADI → F1 0,003. Bu
  davranış doğrudur; puanı düşük görünür.

Buna karşılık **gerçek başarısızlıklar** da var ve gizlenmiyor: B0395
(antiepileptik + yarık dudak etyolojisi) pedodonti/farmakolojiye yönlendi,
altın kaynak hiç erişilmedi → yanıt genel çerçeve verdi, notun özgün
içeriğinden yoksun. Bu profil yönlendirme hatası + erişim isabetinin
birleşik sonucudur (bkz. §1 zayıflıklar).

### Hasta dili alt kümesi (n=11)

Erim %36,7 · kaynak gösterimi %54,5 · doğru uzmanlıkla erişim (anlama
örnekleminden, n=11): top1 %55 (deterministik %30). Kullanıcının "soru anlama
yetersizdi" tespiti hâlâ en zayıf halka olarak doğrulanıyor — ama LLM backbone
deterministik katmanın belirgin önündedir.

## 3. Hüküm (dürüst)

1. **Anlama/yönlendirme:** anahtar-kelime katmanından (top1 %9,8-21) LLM
   backbone'a (top1 %40,4, örneklem zor keskinlerle) belirgin iyileşme; ölü
   yollar giderildi. **Yeterli mi? Tek başına hayır** — top3 %57,4; etiket-uç
   sorular ve OCR gürültüsü sınır çekiyor.
2. **Bilgiye ulaşma:** doğru uzmanlıkla arama altın birimi %76,6 (zengin sorgu
   + garanti birleşim) buluyor; kalan ~%23 terim-örtüşmesi erişiminin
   çözemediği başlık-tabanlı/OCR birimleri → sonraki adım: embedding tabanlı
   ikincil erişim.
3. **Yanıt kalitesi:** pratik ölçütlerde (kaynak bulma, gösterme, erim,
   halüsinasyonsuz bilinmeyen handling) sistem notlardan yanıt üretiyor;
   kelimesi kelimesine F1 jürisi bu modda kaliteyi olduğundan düşük ölçüyor
   (jüri ölçütünün kendisi not-verbatim olduğu için). 1000 sorunun tamamında
   jürinin güncellenmesi (rubric tabanlı LLM jüri, `run_benchmark.py --judge llm`)
   tam ölçek yargı için gerekli.
4. **Hız:** temiz akışta soru başına 30-60 sn (anlama 1 + taslak 1-3 + sentez 1
   çağrı); sağlayıcı hız-limit pencereleri p90'ı 275 sn'e taşıdı. Üretim
   dağıtımında sağlayıcı kapasitesi hızın sınırıdır, mimari değil.

## 4. Sonraki adımlar (sınavdan çıkan somut liste)

1. Erişim için Türkçe diş hekimliği embedding modeli (terim-örtüşmesinin
   kaçırdığı ~%23 için) — `SpecialistGap` listesi zaten ölçümle doldurulabilir.
2. 1000 soruluk TAM canlı koşu (limitler yüksek dağıtımda) + rubric tabanlı
   LLM jüri; uzmanlık bazlı zayıf konu listesi → examiner öğrenme döngüsüne.
3. Çok turlu konuşma bağlamının `/specialists/ask`'ten `understand(dialogue)`'a
   taşınması (kullanıcının "konuşur gibi sor" ihtiyacı).
4. Veri katmanı: implantoloji / dental materyaller / genel diş hekimliği için
   ders notu KAYNAĞI yok (Yandex Disk 218/218 dosya işlendi; bu üç alanda
   not mevcut değil) — yeni kaynak eklenirse `ingest → units_full → pack`
   hattı hazır.

## 5. Bu klasördeki dosyalar

| Dosya | İçerik | Anahtar ALANLARI (expected_verbatim/evidence_full/source) |
|---|---|---|
| `understand_sample51.jsonl` | 51 soruluk anlama/yönlendirme/erişim ölçümleri | yok (yalnız soru + sistem çıktıları) |
| `answers_sample17.jsonl` | 17 uçtan uca yanıt + jüri skorları | yok — not: yanıtlar ders notundan alıntı yapabilir (sistemin görevi budur); koşudan SONRA üretilmişlerdir, sistemin girdisi değildirler |
| `metrics.json` | tüm toplamalar | yok |
| `calls.log` | sağlayıcı çağrı muhasebesi (süre/token) | yok |

Cevap anahtarı (`answer_key.jsonl`) repoya işlenmez; bütünlük testi
`tests/test_benchmark_integrity.py` bunu denetler.
