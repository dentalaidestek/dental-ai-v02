# LLM Backbone — Milyar-Parametre Akıl Yürütme Çekirdeği

Tarih: 2026-12-25 · Durum: feature branch'te, `SPECIALIST_BACKBONE_ENABLED` ile açılır.

## 1. Neden bu belge var?

Kullanıcı tespiti: *"Bizim soru anlama kısmı vardı, orayı binlerce testle geliştirmeye
çalışmıştık ama sonuç olarak yetersiz kaldı. Claude milyarlarca parametreyle
geliştirildi, benimki de öyle olmalı."*

Bu belge (a) büyük dil modellerinin GERÇEK çalışma mantığını özetler, (b) bu
mantığın bu repoya nasıl taşındığını belgeler, (c) neyin mümkün/neyin mümkün
olmadığını dürüstçe muhasebeleştirir.

## 2. Büyük model nasıl çalışır (GLM/Claude/GPT ailesi)

Bir büyük dil modeli bir **veritabanı değildir**. Transformer tabanlı bir sinir
ağıdır; milyarlarca **parametre** (öğrenilmiş ağırlık) içerir. Parametreler
eğitim sırasında dev metin kütleleri üzerinden istatistiksel desenleri
öğrenerek şekillenir. Bir soru geldiğinde:

1. **Dikkat mekanizması**: girdideki her token, diğer her tokene "bakar"
   (yüzlerce dikkat katmanı boyunca). Anlama, bu bütünsel bakıştan **üretilir** —
   kural eşleştirmesinden değil.
2. **İki bellek**:
   - *Parametrik bellek*: eğitimden gelen genel bilgi — geniş ama kayıplı ve
     güncellenmesi (yeniden eğitim) milyonlarca dolara mal olur.
   - *Bağlam belleği* (dikkat penceresi): şu an prompt'ta verilen her şey —
     tam, kayıpsız, ama pencereyle sınırlı.
3. **Üretim**: yanıt token token üretilir; her token, önceki her şeye koşulludur.

**Kural kümeleri neden yetersiz kalır**: kurallar olası durumları SAYAR
(981 satırlık şema + binlerce test = binlerce yama); kullanıcılar sonsuz yeni
ifade üretir. Parametreler ise DESENLERİ genelleştir — görmediği ifade
biçimlerini de anlar. Bu, "binlerce test ama yetersiz" deneyiminin teknik açıklamasıdır.

## 3. Parametre muhasebesi (dürüst)

| İddia | Gerçek |
|---|---|
| "Sistemimiz kendi milyar-parametre modeliyle düşünsün" | Kendi modelini eğitmek GPU kümesi + petabayt veri + milyon $ gerektirir; bir uygulama için doğru yol DEĞİL. |
| Doğru mimari | Eğitilmiş büyük modeli sağlayıcı zincirinden **kiralama** (study_provider: GLM/Claude/GPT hedef zinciri) + ona **tam bilgi bağlamı** verme + sınav döngüsüyle geri besleme. |
| "Milyar parametre" eşdeğeri | Anlama/planlama/sentez her adımda büyük modelden geçer (backbone); kural katmanı yalnızca doğrulama + yedek + bütçe. |
| "Her şeyi bilsin" | Parametrik bellek (genel tıp bilgisi) + 10.420 birimlik bilgi paketi (verbatim ders-notu bağlamı) birlikte. Tek başına hiçbiri yetmez. |

Sektördeki her ciddi yapay zekâ ürünü (Cursor, Perplexity, vb.) tam bu mimariyle
çalışır: büyük model = beyin, dış bilgi = bağlam, geri besleme = kalite.

## 4. Mimari eşleme: benim çalışma mantığım → bu repo

| GLM (bu asistan) | dental-ai-v02 |
|---|---|
| Milyar parametre (donmuş ağırlıklar) | Sağlayıcı zincirinden büyük model (`study_provider` "complex" hedef zinciri) |
| Dikkat: her token her tokene bakar | Backbone `understand()`: soru TEK geçişte bütünsel yorumlanır; kural ön-filtreleme yok |
| Parametrik bellek | Modelin kendi tıp/dil eğitimi |
| Bağlam penceresi | 10.420 birimlik bilgi paketi (verbatim not metinleri) + retrieval_queries ile zenginleştirilmiş erişim |
| Çok adımlı akıl yürütme | understand → draft(uzman başına) → çelişki denetimi → synthesize zinciri |
| Eğitim geri beslemesi (RLHF vb.) | Examiner sınav döngüsü: hata → SpecialistGap → öğretim → yeniden test |
| Üretim sırasında halüsinasyon kontrolü | Kaynak sözleşmesi: her iddia etiketli; pakette olmayan iddia caveat olarak işaretlenir |

## 5. Kod katmanı

```
app/specialists/backbone.py          # LLM-first çekirdek (bu belgeyle birlikte)
  understand()                       #   tek çağrıda: intent + uzmanlık sıralaması + arama sorguları
  route_from_understanding()         #   LLM yorumu → RouteDecision (yalnızca doğrular)
  synthesize()                       #   taslaklar → tek tutarlı yanıt (kaynaklar korunur)
  backbone_enabled()                 #   SPECIALIST_BACKBONE_ENABLED (varsayılan 0)
app/specialists/orchestrator.py      # answer_question: backbone açıkken LLM-first,
                                     # her başarısızlıkta deterministik yedeğe düşer
tests/test_specialist_backbone.py    # 11 test: sözleşme, yönlendirme, yedek, geri düşüş
```

### Bütçe ve kapotans

Bir soru en fazla **2 ek** sağlayıcı çağrısı harcar: `backbone:understand`,
`backbone:synthesize`. Tüm çağrılar `provider_budget` rezervasyonuyla;
`SPECIALIST_MAX_PROVIDER_CALLS_PER_RUN` üst sınırı aşılamaz.

### Açma/kapama

```bash
SPECIALIST_AGENTS_ENABLED=1            # ajan hattı (mevcut)
SPECIALIST_BACKBONE_ENABLED=1          # LLM-first akıl yürütme (yeni, varsayılan kapalı)
```

Kapalıyken davranış öncekiyle birebir aynıdır (35 test: 24 mevcut + 11 yeni).

### Gözlemlenebilirlik

`POST /specialists/ask` yanıtı artık `reasoning` alanı taşır (eklentisel):
`{"mode": "llm" | "deterministic" | "deterministic_fallback", "model": "...",
"intent": "..."}` — hangi "beynin" cevapladığı her istekte görünür.

## 6. Bilinmeyenler / sonraki adımlar

- `understand()` şu an tek soruyu yorumlar; çok turlu konuşma bağlamı
  (`dialogue` parametresi) hazır ama `/specialists/ask` henüz göndermiyor.
- Sentez kalitesi gerçek sağlayıcıyla ölçülecek; stub testler yalnızca sözleşme
  ve geri düşüş davranışını doğrular.
- Examiner döngüsünün backbone'a "zayıf konu" geri beslemesi (routing öncesi
  prompt zenginleştirme) tasarlanmalı.
