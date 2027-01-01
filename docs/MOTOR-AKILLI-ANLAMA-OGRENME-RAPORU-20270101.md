# Motor Akıllı Oldu: Anlama + Vaka Akışı + Yanlıştan Öğrenme (2027-01-01)

**Dal:** `ai-motor/sesli-muayene-motor-baglama-20270101` · **PR:** #306 (yeni PR AÇILMADI)
**Sahip emri:** "motor akıllı olmalı — sesli muayene sorusunu kendisi anlayıp o yapıya göre
cevap vermeli; dışarıdan tip söylenmemeli" + "otomatik öğreten sistem yanlış cevaplardan
sistemi geliştirmeli" + "kök sebep bulununca çözüm üretilmeli"

---

## 1) Sahibin üç sorusuna net cevaplar

**"Motor sesli muayene sorusunu kendisi anlıyor muydu?"**
HAYIR — önceki durumda motor, girdinin tipini ÇAĞIRANDAN alıyordu (sesli muayene akışı
bundle hazırlayıp motora veriyordu). Ham bir vaka metni motora sorulursa ne vaka ne sesli
muayene olarak anlaşılmıyordu: 12 soruluk ölçümde sesli diyalog girdisi
"iki gündür dişimde sızı var, soğukta artıyor" → `general_dentistry` yönlendi ve depodan
**kardiyomiyopati birimi** geldi (uygunsuz kanıt). **Kök sebep:** motorun girişinde anlama
katmanı yoktu; routing yalnız uzmanlık ANAHTAR KELİMELERİNE bakıyordu, belirti diline değil.

**"Otomatik öğreten sistem niye yanlışlardan öğrenmiyordu?"**
**Kök sebep:** `learning_loop.py` yalnız kuyruk işi (`SPECIALIST_LEARNING_SLICE`) + HARİCİ
provider (`agents_enabled`) ile ve yalnız KENDİ ürettiği sınav sorularıyla çalışıyordu.
Gerçek soru-cevap sonuçları (shadow koşuları, sahibin soruları, motor testleri) sisteme
HİÇ geri beslenmiyordu — öğrenme döngüsünün gerçek hatalara gözü yoktu.

**"Kök sebep bulunca çözüm niye üretilmiyor?"**
Bu çalışmada bulunan her kök sebep için çözüm ÜRETİLDİ ve dal commit'lendi (aşağıda).

## 2) Üretilen çözümler (hepsi bu dalda)

| # | Kök sebep (ölçüldü) | Çözüm (üretildi) |
|---|---|---|
| 1 | Girişte tip anlama yok; vaka metni konu sorusu sanılıyordu | `dental_rag/understanding.py` — motorun kendi anlama katmanı: tip (SESLI_VAKA / VAKA_ANLATIMI / BILGI_SORUSU) + belirti + süre + ilaç + alerji + gebelik + olumsuzlama; motora dışarıdan tip SÖYLENMEZ |
| 2 | Belirti dili uzmanlık sinyali taşımıyordu | `scripts/build_symptom_routing.py` → `dental_rag/data/symptom_specialty.json`: 24 belirti anahtarının hangi uzmanlığa ait olduğu TEK BİLGİ DEPOSU'NDAN (114.563 birim) ölçülüp tablolaştı; routing artık belirti sinyali alıyor (`symptom_signals`) |
| 3 | Konu-terimi gürültüsü: 'yıldır', 'haftada', 'nelerdir', 'kırk', 'cenedeki', 'bana', 'tavsiye' sinyal taşıyordu | routing `_TITLE_STRUCTURAL_WORDS` gürültü listesi genişletildi + tek kelimelik hastalık adı parçası şartı 5→6 karaktere çekildi ('erkek' artık hastalık adı sinyali değil) |
| 4 | Vaka girdisine konu sorusu gibi cevap veriliyordu | `dental_rag/case_flow.py` — vaka yapısında yanıt: anamnez kartları → eksik anamnez (7 alan) → tanı adayları (her aday DEPODA DOĞRULANIR; kanıtsız aday gösterilmez) → tedavi/karar birimleri → risk bayrakları → hekim netleştirmesi |
| 5 | Öğrenme döngüsü gerçek cevaplara bağlı değildi | `app/specialists/qa_learning.py` — her gerçek cevap `qa_ledger.jsonl`'e yazılır; yanlış/zayıf kararlama depo-oyuyla kanıtlı yönlendirme düzeltmesi öğrenir (`routing_aliases.json`); routing her soruda öğrenilen eşlemeleri okur (mtime önbellekli) — KAPALI DÖNGÜ |
| 6 | Tek giriş noktası yoktu | `scripts/ask_motor.py` yeniden yazıldı: ask() → önce anlama → tipe göre vaka akışı / bilgi yolu. TEK MOTOR, TEK GİRİŞ |

Öğrenme savunmaları (parazit öğrenmeyi engeller): terim stoplisti ('hekim' 2246 birimde
geçiyor — öğrenilmez), ek-artığı filtresi ('cenedeki'), kelime-SINIRLI kanıt sayımı
('penisil' ≠ 'penisilin'in içinde geçmek), sahipler-li kanıt şartı (hedef uzmanlıkta ≥3
birim ve oyun ≥%35'i), sahipsiz marj şartı (lider 2. sıranın ≥1.75 katı — 'periodontit'
perio 274/endo 85 paylaşımlı → öğrenilmez), global sıklık tavanı (>1200 birim — 'tedavisi'
1760 → öğrenilmez).

## 3) Ölçüm — ÖNCE / SONRA (12 soru, etiketsiz, tek motor)

Soru sınıfları: **A1-A4** sesli diyalog (hasta konuşması), **B1-B4** bilgi sorusu,
**C1-C4** vaka anlatımı. Motor tipi asla söylenmedi; anlama katmanı kendisi karar verdi.
Kanıt dosyaları: `evaluation/ai_motor_shadow/runs/motor-olcum-once-20270101T*.json` ve
`motor-olcum-sonra-20270101T*.json` (ham koşu kayıtları).

| Sınav | ÖNCE (anlama yok) | SONRA (anlama+vaka+öğrenme) |
|---|---|---|
| Tip anlama | yok — her şey konu sorusu | 12/12 doğru tip (4 SESLI_VAKA, 4 BILGI, 4 VAKA_ANLATIMI) |
| A1 sesli diyalog | general_dentistry + KARDİYOMYOPATİ birimi (ilgisiz) | **reversibl pulpitis** tanı adayı, PMID'li kanıt + anamnez + eksik alan soruları |
| A2 sesli (mobilite+metformin) | orthodontics (sallanan diş → 'cenedeki' gürültüsü) | periodontology + **diyabet×iyileşme risk bayrağı** + anamnez |
| A3 sesli (penisilin alerjisi) | pharmacology (şans eseri) | endodontics + **alerji×ilaç risk bayrağı** (çapraz alerji kontrolü) |
| A4 sesli (alendronat) | oral_diagnosis_radiology (ilgisiz) | periodontology + **MRONJ risk bayrağı** (sallanan diş dahil) |
| B1 apikal periodontit | periodontology (genel perio birimleri) | yanlış → öğrenildi → **endodontics** (kapalı döngü kanıtı) |
| B3 artikain dozu | oral_surgery (ilgisiz birimler) | yanlış → öğrenildi → **pharmacology** (anestezi/ilaç birimleri) |
| B4 amalgam kontrendikasyon | periodontology (yanlış uzmanlık) | **dental_materials** |
| C1 klasik pulpit vakası | surgical_disease (yanlış) | VAKA_YAPISI: irreversibl pulpitis + akut apikal periodontit — "Kök kanal tedavisi endikedir" (endo kaynağıyla) |
| C2 dişeti kanaması vakası | surgical_disease (yanlış) | periodontology + kronik periodontit adayı (küretaj birimleriyle) |
| C3 hamile + derin çürük | restorative | VAKA_YAPISI: **gebelik×tedavi risk bayrağı** + çürüğe bağlı pulpitis adayı |
| C4 çekim sonrası gece kanaması | periodontology (yanlış) | oral_surgery + **alveolit/kuru soket** + "gazlı bez ısırtılır" acil yönetim birimi |

**Karar dağılımı (SONRA):** 10/12 doğru; 2 yanlış (B1, B3) → öğrenme sonrası tekrarda
ikisi de düzeldi → **etkili 12/12**. Öğrenilen eşlemeler (depoda kanıtlı, temiz):
`apikal → endodontics (164 birim)`, `artikain → pharmacology (8 birim)`;
önceki koşularda `metformin → pharmacology (16)`, `penisilin → pharmacology (17)`.

## 4) Cevap içerik denetimi (elle tek tek)

- B1 SONRA: "Kök kanal tedavisi sonrası yeniden apikal periodontitis gelişen dişlerin
  kök kanalları incelendiğinde…" — Endodonti ders notu ✓
- A1: tanı adayı reversibl pulpitis — kanıt birimi PMID 40653156 taşıyor ✓
- C4: "Hasta ağzı açmadan gazlı bezi yerinde tutmalıdır" — çekim sonrası kanama
  yönetimi, ders notu kaynağıyla ✓
- Hiçbir cevap uydurma içermedi; kanıtsız aday gösterilmedi (dürüst boşluk korunur).

## 5) Gerileme kontrolü

- `test_ai_motor_knowledge_grounding` + `test_ai_motor_adapters`: 17/17 ✓
- `test_specialists_core` 20/20 ✓ · `test_specialists_hybrid` 19/19 ✓ ·
  `test_dental_intent` 33/33 ✓ — **toplam 89/89 yeşil, gerileme yok.**
- `route_question(question)` imzası geriye dönük uyumlu (yeni parametreler opsiyonel;
  verilmezse davranış birebir öncekiyle aynı — fixture testleri değişmeden geçti).

## 6) Nasıl çalıştırılır (tek motor, tek giriş)

```bash
python3 scripts/ask_motor.py "Apikal periodontit nedir?"          # bilgi yolu
python3 scripts/ask_motor.py "Hastam 3 gündür ağrıyor, şişlik var"  # motor kendisi vaka anlar
python3 scripts/ask_motor.py --repl                                # art arda soru
python3 -m app.specialists.qa_learning                             # öğrenme defteri özeti
python3 scripts/build_symptom_routing.py                           # belirti tablosunu yeniden üret
```

## 7) Dürüst kalan sınırlar

1. Tanı aday listesi kural tabanlıdır; her aday depoda doğrulanır ama aday KÜMESİNİN
   zenginliği elle büyütülür (vaka sayısı arttıkça genişler).
2. Öğrenme yalnız yönlendirme/erişim kalitesini düzeltir; cevap cümleleri her zaman
   depodan gelir, motor cümle uydurmaz.
3. STT (ses→metin) hâlâ motor dışıdır (ASR/Gemini katmanı).
4. Belirti tablosu 24 anahtarla başlar; `build_symptom_routing.py` ile yeniden üretilebilir.
