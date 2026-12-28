# Uzmanlar Arası İtiraz Turu (Peer Challenge / Debate Round)

Tarih: 28 Aralık 2026 · Dal: `ai-motor/10-kaggle-vision-20261227`

## 1. Kullanıcı spesifikasyonu

> "Sistemi sorgulayan bir hale getir; senin gibi ajanlar tartışsın — 'dur bir
> dakika, şu da olabilir' tarzında."

Uzmanlar birbirinin sonucunu sorgulamalı; alternatif tanı/yaklaşım önerileri
"dur bir dakika şu olabilir" biçiminde gündeme gelmeli; itiraz edilen ajan
savunmalı veya iddiasını revize etmelidir.

## 2. Akış (orkestratöre eklenen adım)

```
routing → uzman taslakları → (YENİ: itiraz turu → savunma turu)
       → çelişki denetimi → sentez/birleştirme (+ Tartışma notları bölümü)
       → SpecialistConsultation + SpecialistConsultationDebate kaydı
```

1. **İtiraz turu** (`debate.run_challenge_round`): her uzman, DİĞER
   uzmanların ana iddialarını (`key_points`) görür; kendi bilgi paketi
   bağlamından dayanağı olan itirazlarını üretir. Türler: `alternative`
   (alternatif tanı/yaklaşım), `missing` (gözden kaçan değerlendirme),
   `risk` (risk/komplikasyon uyarısı), `method` (yöntem/eşik itirazı).
   Ajan başına 1 sağlayıcı çağrısı; itiraz sayısı
   `SPECIALIST_DEBATE_MAX_OBJECTIONS` (varsayılan 3, üst sınır 6) ile sınırlı.
2. **Savunma/revize turu** (`debate.run_response_round`): itiraz alan her
   uzman tek çağrıyla yanıt verir: `accepted` / `rejected` / `refined`
   (+ revize iddia). İtiraz eşleştirmesi itiraz metniyle yapılır (tam veya
   önek eşleşmesi); var olmayan itiraza yanıt taşınmaz.
3. **Özet** (`debate.append_debate_section`): final cevaba "Uzmanlar arası
   itiraz turu" bölümü eklenir; backbone sentezinde payload
   `peer_challenge_round` anahtarıyla taşınır (sentez kendi bölümünü
   ürettiyse tekrar eklenmez).

## 3. Mühendislik sınırları (mevcut sistem ilkeleriyle uyum)

- **Bayrak:** `SPECIALIST_DEBATE_ENABLED=0` (varsayılan). Kapalıyken veya
  tek taslakta davranış öncekiyle birebir aynıdır; hiç sağlayıcı çağrısı
  yapılmaz.
- **Bütçe:** en fazla `len(drafts)` itiraz çağrısı + `len(itiraz edilen)`
  savunma çağrısı (max_targets=3 ile en fazla 6). Tüm çağrılar
  `purpose=debate-challenge:{uzmanlık}` / `debate-respond:{uzmanlık}`
  etiketiyle bütçe kaydına işlenir.
- **Kaynak disiplini:** itirazın dayanağı yalnızca İTİRAZ EDEN ajanın
  retrieval allowlist'indeki dosya/bölüm/sayfa üçlüsü kabul edilir
  (orkestratör kaynak filtresiyle aynı kural). Allowlist dışı veya hedefi
  geçersiz itiraz sessizce atılır.
- **Dürüst düşüş:** tur içindeki herhangi bir sağlayıcı/JSON hatası
  tartışmayı sessizce düşürür; cevabın üretilmesi asla engellenmez.
- **Kalıcı kayıt:** `SpecialistConsultationDebate` (additive tablo;
  `_ensure_specialist_agents_tables` otomatik oluşturur, revision bump yok).
  `public_answer` sadeleştirilmiş `debate` görünümü taşır.

## 4. Ölçüm dürüstlüğü

Bu katman bir **tartışma kaydı** üretir; yanıt kalitesinin arttığına dair
ölçüm iddiası taşımaz. Canlı isteklerde (latency, itiraz üretim oranı,
kabul/ret dağılımı) ayrıca ölçülmedikçe hiçbir iyileşme beyan edilmez.

## 5. Testler

`tests/test_specialist_debate.py` (11 test, sağlayıcı stub'lı, network yok):

- bayrak varsayılan kapalı + <2 taslakta tur çalışmaz,
- hedef/kaynak/tür filtreleri (geçersiz hedef, allowlist dışı kaynak, geçersiz kind),
- savunma turu: kabul/ret/revize ayrıştırma, önek eşleşmesi, sahte itiraz reddi,
- özet bölümü: ekleme, tekrar etmeme, kamu görünümü sadeleştirmesi,
- orkestrasyon: bayrak açıkken bölüm + kalıcı kayıt; sağlayıcı çökerse
  cevap sahipsiz kalmaz (`on_no_objections`).

Yerel çalıştırma (pinned bağımlılıklarla): 11/11 geçti. Geniş uzman
paketinde 3 test bu ortamda değişiklik öncesi de fail ediyordu (paket
kökü farkına bağlı kaynak bölümü hatası; bu katmandan bağımsız, doğrulandı).
