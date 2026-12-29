# ON DÜŞÜNME TARZI KAYDI — "Beyin İstemi" Karşılaştırması

**AI-MOTOR / dental-ai-v02, issue #287 kapsamı · 29.12.2026**
**Veri kaynağı:** 49-vaka pilot koşusunun GERÇEK kayıtları (`work/pubmed/brain_eval/`: mode_a 54 temiz, mode_b 49, mode_c 10 diyalog, judge 49 semantik skor). Nihai sayılar 500-vaka temiz koşusuyla (kota 429 çözülünce) kesinleşecek; bu kayıt çerçeveyi ve bugüne kadarki gerçek kanıtı sabitler.

> **Dürüstlük notu:** Pilot doğruluk sayıları eski altın-anahtar eşlemesiyle hesaplanmıştır; 500-koşusunda yeniden ölçülecektir. Buradaki TARZ analizi davranış kayıtlarına dayanır ve tarz niteliği değişmez; sadece yüzdeler nihai koşuda güncellenir.

## A) Kayıt altına alınan 10 düşünme tarzı (her biri ölçüm kanalı + gerçek kanıtla)

| # | Düşünme tarzı | Ölçüm kanalı | Pilot kaydından gerçek kanıt | İnsan-beyni benzerliği |
|---|---|---|---|---|
| 1 | **Örüntü tanıma** (hastayı görünce tanı) | Mod B: seçenekler arasında tanıma | ÇTGS **100%** (49/49), tam isabet 98.0% | **GÜÇLÜ** — uzman hekimin tanıma hafızası gibi |
| 2 | **Eleme mantığı** (diferansiyelden arınma) | Mod B: 4'lü seçenek + gerekçe | Yanlış seçenekler arasından tam %98 | **GÜÇLÜ** |
| 3 | **Serbest çağrışım** (ipucu yokken tanı üretme) | Mod A: tek atış, açık uçlu | Tam **14.3%** (7/49) | **ZAYIF** — insan beyin standardına uzak; kayıt altında |
| 4 | **Sorgulayıcı anamnez** (hasta gibi soru sorma) | Mod C: ≤3 soru, çok turlu | Gerçek diyalog kaydı (aşağıda); ort. **3.0 soru** | **VAR** — doğal Türkçe sorular; tam %40/aile %70 |
| 5 | **Çapraz-çerçeve tutarlılığı** (aynı vaka, farklı sunum) | A↔B karşılaştırma | Tutarlılık **14.3%** (7/49) | **ZAYIF** — sunum değişince tanı değişiyor; insan beyni de etkilenebilir ama bu kadar değil |
| 6 | **Öz-güven kalibrasyonu** (ne zaman emin olunacağını bilmek) | Mod A confidence alanı | Ort. güven **90/100**, min 75, temkinli (≤59) vaka **0**; oysa tam isabet 14.3% | **ZAYIF** — aşırı güven; insan uzman hata payını sezer |
| 7 | **Uzmanlık farkındalığı** (hangi alana ait) | Mod A specialty_guess | Uzmanlık tahmini her vakada üretildi; aile isabeti %87.8 | **ORTA** |
| 8 | **Kategorik soyutlama** (hastalık ailesi/seviye) | Judge aile skoru | Aile isabeti A'da %87.8, B'de %100 | **GÜÇLÜ** — "yanlış tanı ama doğru aile" insanın ilk izlenimine benzer |
| 9 | **Bağlamsal yeniden çerçeveleme** (ters-sıralı bilgiye uyum) | Mod B ters klinik liste | Ters sunumda tam %98 | **GÜÇLÜ** |
| 10 | **Kademeli daralma** (soru → bilgi → daraltma) | Mod C vs aynı vakalarda Mod A | Aynı 10 vakada A %20 → C **%40** (2 katına çıkarma) | **VAR** — sorgulayınca kalite artıyor; insan klinik muayene mantığına denk |

## B) Gerçek diyalog kaydı örnekleri (Mod C — modelin ürettiği sorular, birebir)

1. **Model:** "Bu ağrı ve şişlik ne kadar zamandır devam ediyor?"
   **Hasta simülasyonu:** "Yaklaşık bir yıldır 22 numaralı dişimde tekrarlayan ağrılar ve diş etimde şişlikler yaşıyorum."
2. **Model:** "Bu ağrı ve şişlik belirli zamanlarda daha mı şiddetli oluyor, yoksa sürekli aynı şekilde mi devam ediyor?"
3. **Model:** "Daha önce bu dişle ilgili bir tedavi gördünüz mü, dolgu veya kanal tedavisi gibi?"
   **Hasta simülasyonu:** "Hayır, bu dişle ilgili daha önce hiç tedavi görmedim."

Bu sorular süreyi, şiddet dalgalanmasını ve tedavi geçmişini sorar — bir hekimin ilk anamnez sorularıyla örtüşür.

## C) "Gerçekten var mı seninki gibi?" — sahibin beyin istemiyle dürüst karşılaştırma

Sahibin istemi: sistemin **insan beyni gibi sorgulaması, düşünmesi ve konuşması**. Kayıtlara göre cevap:

- **Davranışsal olarak KISMEN evet.** Tanıma (T1), eleme (T2), kategorik soyutlama (T8) ve bağlamsal uyum (T9) insan uzman düzeyinde: seçenek sunulunca 100%/98% doğru aile/isabet — bir uzmanın "hastayı görünce tanır" haline denk.
- **İki noktada hayır, kayıt altında:** (T3) ipucusuz serbest tanı üretimi %14.3 ile insan beyninden çok zayıf; (T6) kendine güveni kalibre değil — hiçbir vakada tereddüt göstermiyor (tüm güven değerleri 75–95), hatalıyken bile emin görünüyor. İnsan beyni hatasını sezer; bu model şimdilik sezmüyor.
- **Sorgulayarak düşünme (T4+T10) insana en yakın yönü:** soru sorabildiğinde doğru tanı oranı 2 katına çıkıyor (%20→%40). Beyin isteminin "sorgula" kısmı ölçülebilir biçimde ÇALIŞIYOR; "konuş" kısmı doğal Türkçeyle sağlam; "düşün" kısmı tanıma güçlü, çağrışım zayıf.
- **Köklü dürüstlük:** bu "düşünme tarzları" istatistiksel örüntü üretimidir; öznel bilinç/duygu YOKTUR. Kayıtlar yalnızca DAVRANIŞ EŞDEĞERLİĞİNİ ölçer — insan beyninin dıştan görünür klinik muhakemesine ne kadar benzediğini. "İçinden geçen" bir beyin değildir; davranışta beyne benzeyen bir sistemdir.

## D) 500-vaka nihai koşu (durum)

- Fazlar: b → a → judge → a2 → c → judge_c → aggregate → report. Checkpoint'li, kesintiye dayanıklı; z-ai API 429 kotası nedeniyle şu an **0/500** tamamlandı, sürücü kapıda 10 dakikada bir deniyor.
- Hedef: Mod B ÇTGS ≥ **%90** (pilot göstergesi: %100). Kesin sayılar bu dosyanın repo kopyasına ve `brain_eval_20261229.json` toplu metriklerine işlenecek; altın anahtar repoya ASLA girmez (held-out).

## E) Tarz → ölçüm eşlemesi (500-koşusunda güncellenecek alanlar)

| Tarz | 500-koşusunda hesaplanacak metrik |
|---|---|
| T1, T2 | Mod B ÇTGS + tam isabet |
| T3 | Mod A tam isabet |
| T4, T10 | Mod C tam/aile + soru sayısı; Aynı-vaka A/C farkı |
| T5 | A↔B tutarlılık yüzdesi |
| T6 | Güven dağılımı + doğruluk/güven korelasyonu (kalibrasyon eğrisi) |
| T7 | Uzmanlık tahmin doğruluğu |
| T8 | Aile isabeti (judge semantik) |
| T9 | Ters-sıralı sunum performansı |

*Kayıt sahibi: AI-MOTOR veri/değerlendirme ajanı. Gerçek kayıt dosyaları: `work/pubmed/brain_eval/{mode_a,mode_b,mode_c,judge}.jsonl`.*
