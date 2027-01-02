# MOTOR TURU 2 RAPORU — Tek Motora Üç Kategoriden Soru (2027-01-01)

**Sahip kuralı (Issue #290, 2027-01-01):** tek bir motor var; her çalışma o motora
sorulur, cevabı incelenir. Bu tur **yeni PR açılmadan** motor evi dalında
(`ai-motor/00-integration-coordinator-20261227`, PR #290) çalışıldı; kanıtlar aynı
dala commit edildi.

**Soru arayüzü:** `scripts/ask_motor.py` akışı birebir izlendi:
`route_question` → `knowledge_pack.retrieve_multi(primary, [soru], top_k=6)`
(Tek Bilgi Deposu `knowledge_unified`, 114.563 tekil cümle).

## 1. Yöntem

36 soru, üç kategoriden (batarya: `evaluation/motor_qa/battery_tur2.json`):

| Kategori | Adet | Kaynak |
|---|---|---|
| sesli_dialog | 12 | `ai_motor/fixtures/shadow_cases.json` sesli muayene gölge senaryolarının klinik çekirdeğinden türetilmiş sorular (S01–S20 temalı vakalar) |
| bilgi | 12 | 3 düz bilgi sorusu + 8 DUS soru gövdesi (sınav tüketicisi `examiner.py` gibi yalnız gövde) + 1 TYT paragraf sorusu (davranış kaydı için) |
| vaka | 12 | `evaluation/real_clinical_cases/cases_500.jsonl` içinden 12 farklı kümeden gerçek vaka anlatımı (birebir hasta dili) |

Değerlendirme GLM saha bilgisiyle yapıldı (DUS/TYT anahtarları repoda held-out;
sınav doğruluğu anahtarsız değerlendirmedir). Her hüküm: **isabet** (≥1 doğrudan
ilişkili birim) / **kısmi** (uzaktan veya eksik) / **yoksun** (alakasız).

## 2. Akış izi — motor baştan sona

1. **Yükleme:** `ensure_loaded()` — 3+1 uzmanlıkta 73.832 not birimi, ~7,8 sn,
   ağ çağrısı yok (tamamen repo içi deterministik).
2. **Yönlendirme:** `route_question` 5 sinyali birleştirir (kavram grafi,
   anahtar kelime, konu terimi, hastalık adı, klinik router) ve `RouteDecision`
   üretir (primary + hedefler + gerekçeler). Örnek — T2-S05: "Gebelikte dental
   radyografi çekilebilir mi?" → `oral_diagnosis_radiology:3,8` (anahtar: gebelik,
   radyografi), `occlusion:2,0`.
3. **Retrieval:** `retrieve_multi(primary, [soru], top_k=6)` — birim puanı =
   sözcük örtüşmesi + konsept bonusu + kaynak bonusu (+ anlamsal benzerlik ağırlığı);
   0,15 eşik; eşik altında kalırsa **en iyi 1 birim yine de döner** (fallback);
   boş slotları İngilizce literature havuzu (PubMed/dergi, >0,3) doldurur.
4. **Çıktı:** her birim `statement + kaynak dosyası + sayfa + evidence_tier`
   ile; çelişki adayları `detect_unit_contradictions` ile ayrıca kayda geçer.

Örnek tam iz — **T2-S05 (isabet)**: yönlendirme oral_diag_rad → 4 not birimi
+ 2 literadent referansı; cevapta "GEBELIK-ACOG-DENTAL: gerekli dental tedavi
gebeliğin her döneminde yapılabilir; elektif işlemler ikinci trimestera alınır"
+ "Gebelikte radyografi ve radyasyon güvenliği — PMID 38500900, Cureus 2024"
birimleri doğrudan soruyu kapsıyor.

## 3. Sonuç özeti (36 soru)

| Ölçüm | Değer |
|---|---|
| Doğrudan isabet | **7/36 (%19,4)** |
| Kısmen | 10/36 (%27,8) |
| Yoksun (alakasız içerik) | 19/36 (%52,8) |
| Yönlendirme doğru (değerlendirici görüşü) | 17/36 (%47,2) |
| Dürüst boşluk | **0/36** (hiç tetiklenmedi — Bkz. Bulgu 1) |
| Uydurma içerik | 0 — dönen her birim gerçek kaynakla |
| Çelişki adayı | 0 |
| Sağlayıcı (LLM) çağrısı | 0 — tamamen deterministik |
| Ortalama süre | 622,5 ms/soru |

**Kategori dağılımı:**

| Kategori | İabet | Kısmi | Yoksun | Yönlendirme doğru |
|---|---|---|---|---|
| sesli_dialog | 5/12 | 2/12 | 5/12 | 7/12 |
| bilgi | 0/12 | 4/12 | 8/12 | 6/12 |
| vaka | 2/12 | 4/12 | 6/12 | 4/12 |

İsabetler: S02 (bisfosfonat→kemik nekrozu), S05 (gebelik+ACOG, PMID'li),
S14 (KKB diş eti büyümesi), S18 (koronal sızıntı→yeniden enfeksiyon),
S20 (uyumsuz protez sorunları), V29 (diyabet implant için mutlak kontrendikasyon
değildir + risk çerçevesi), V32 (rezorpsiyonda kanal tedavisi).

## 4. Kayıt altına alınan davranışlar (bulgular)

**B1 — Dürüst boşluk app katmanında hiç tetiklenmiyor.**
`retrieve()` 0,15 eşiğini geçen birim yoksa bile en iyi 1 birimi yine de döndürür
(`knowledge_pack.py` retrieve, fallback satırı); kalan slotları İngilizce
literature havuzu doldurur. Sonuç: 36/36 soruda tam 6 birim döndü; diş dışı
**TYT atasözü sorusuna bile periodontoloji içeriği geldi (5,4 puanla)**.
`ask_motor.py`'nin "içerik yoksa yok der" vaadi bu katmanda fiilen çalışmıyor
(dürüst boşluk GENEL MOTOR `dental_rag/semantic_kb` katmanına özgü davranış).

**B2 — Yönlendirme sözlüğü boşlukları (hasta dili ve semptom kelimeleri).**
"Soğukla artan sızı" → periodontoloji (endodontics hedeflerde bile yok);
"kırık dolgu" → periodontoloji (restorative hiç değerlendirilmedi);
"oklüzal travma" → dental_anesthesiology; "imipenem" → general_dentistry
(farmakoloji hedefte değil); "lidokain maksimum doz" → oral_surgery
(dental_anesthesiology 2. sırada: 4,0'a karşı 7,0).

**B3 — Skor eşitliğinde sıralama kuralı hatalı alanı öne çıkarıyor.**
V30 (tekrarlayan çene tümörü): orthodontics 5,8 = oral_surgery 5,8 beraberliği;
sıralama kuralı ortho'yu öne geçirdi, vaka ortodontik kapanış birimleriyle
yanıtlandı.

**B4 — Bilgi var ama başka uzmanlıkta duruyor (yönlendirme doğru alana bakmıyor).**
Sondalarla kanıtlandı: lidokain dozu AAPD 2025 birimiyle **dental_anesthesiology'de
VAR** ("pediatrik 4,4 mg/kg, MRD 7 mg/kg"); fenitoin diş eti büyümesi
("Fenitoin, kalsiyum kanal blokerleri ve siklosporin") **oral_diag_rad'da VAR**;
varfarin senaryosu + "Diş Hekimi Uyarısı" birimleri **farmakolojide VAR**.

**B5 — Hasta dili ↔ klinik terim kopukluğu (sesli akışın kritik açığı).**
V35: "elektrik çarpması gibi şiddetli ağrı" anlatımı oral_diag'a gitti ama
"Tetik noktası trigeminal nevralji ataklarına neden olabilir" birimi kelime
örtüşmesi olmadığı için geri gelmedi; "trigeminal nevralji" kelimesi soruda
geçince aynı birim bulunuyor. Sesli muayenede hasta klinik terim kullanmaz.

**B6 — Soru bankası kirliliği bilgi birimi gibi.**
"Aşağıdakilerden hangisi ... değildir?" satırları (DOC-20251210-WA000.pdf,
"ezginin online kaosları" klasörü) bilgi birimi olarak depoda; B16 ve B18'de
bu satırlar gerçek bilgi yerine döndü.

**B7 — İngilizce literature dolgusu alakasız içerik veriyor.**
B21/B22'de notlar eşiği geçemedi; slotlar mucopolysaccharidosis kılavuzu, OFD
sendromu gibi **alakasız İngilizce referans** birimleriyle doldu.

**B8 — Bozuk/kaynaksız birim.** B19'da `source_file` boş, OCR bozuk bir birim
(tier=reference) cevap listesine girdi.

**B9 — Gerçek içerik eksikleri (sondalarla doğrulandı).** Kuru soket/alveolar
osteit mekanizma-tedavisi; imipenem'in Türkçe birimi; implant kontrendikasyon
listesi (implantology yalnız İngilizce bibliyografik başlık döndürdü).

**W1 — Kazanımlar (korunması gereken davranışlar).** Uydurma sıfır: her birim
gerçek ders notu/referans dosyası ve sayfasıyla; PMID'li referanslar (ACOG
gebelik, radyasyon güvenliği) kaliteli; 0 sağlayıcı çağrısı; deterministik ve
hızlı (622 ms); çelişki taraması her soruda çalıştı (0 aday).

## 5. Kök-neden dağılımı (19 yoksun cevabın sınıfı)

| Kök neden | Vaka sayısı |
|---|---|
| Yönlendirme (bilgi VAR, yanlış alana bakıldı / sözlük eksiği / eşitlik) | 8 |
| İçerik eksiği (bilgi depoda yok) | 5 |
| KB kalitesi (soru bankası / bozuk birim / İngilizce dolgu) | 4 |
| Hasta dili ↔ klinik terim eşleşmezliği | 2 |
| (isabet/kısmi olanlarda ayrıca yönlendirme sapması: S14, V25, V31, V34, V36) | — |

## 6. Öneriler (motor evi dalında, sahibin onayıyla — YENİ PR AÇILMAZ)

1. **Yönlendirme sözlüğüne semptom/hasta-dili girişleri:** "soğukta artan
   sızı"→endodontics, "dolgu kırıldı"→restorative, "kuru soket"→oral_surgery,
   "ilaç adı + doz"→pharmacology/dental_anesthesiology önceliği.
2. **Hasta dili eşlemesi:** şikayet zinciri (Genel Motor katmanındaki BULGU→
   konsept mekanizması) app katmanı sorgusuna bağlansın; V35 örneği.
3. **Dürüst boşluk app katmanına da gelsin:** retrieve() fallback'ini
   koşullandırın veya alan-kapsam kilidi ekleyin; diş dışı soruda TYT örneği
   gibi alakasız içerik yerine açık boşluk beyanı.
4. **Soru bankası birimlerini etiketle/filtrele:** unit_kind=soru_bankasi;
   retrieval'de cevap birimi olarak dönmesin (B16/B18).
5. **Literature dolgusuna kapsam kilidi:** İngilizce birim yalnız diş terimi
   eşleşince slot doldursun (B21/B22).
6. **Eşitlik kırıcı:** aynı skorda klinik ağırlıklı uzmanlık öne geçsin (V30).

## 7. Kanıt dosyaları

- `evaluation/motor_qa/battery_tur2.json` — 36 soruluk batarya (kaynaklarıyla)
- `evaluation/motor_qa/runs/tur2-sesli-bilgi-vaka-20270101.json` — ham koşu
  kaydı (yönlendirme kararları, birimler, kaynaklar, süreler)
- `evaluation/motor_qa/verdicts_tur2.json` — soru bazlı hükümler + sonda
  kanıtları + özet istatistikler
- `scripts/build_motor_battery_tur2.py` — batarya kurucu (belirleyici)
- `scripts/ask_motor_battery.py` — koşut (ask_motor akışını birebir izler)
- `scripts/analyze_motor_tur2.py` — hüküm/özet birleştirici

Sınırlar: 36 soruluk batarya temsildir, tam sayısal genelleme değildir; hükümler
değerlendirici (GLM) saha bilgisiyle verilmiştir, anahtarlar held-out'tur; motor
bu turda LLM polisaj katmanı olmaksızın, salt retrieval kaynağı olarak
ölçülmüştür (orkestre akışta bu birimler taslak katmanına bağlam gider).
