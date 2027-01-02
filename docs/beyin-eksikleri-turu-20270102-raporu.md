# BEYİN-EKSİKLERİ TURU 7 — Doğrulama Raporu (2027-01-02)

**Dal:** `ai-motor/00-integration-coordinator-20261227` (tek motor evi, PR #290 — yeni PR AÇILMADI)
**Emir:** sahibin ChatGPT analizinden getirdiği maddeler 3–10'un tek tek doğrulanması, gerçek
eksiklerin MEVCUT dalda düzeltilmesi, kaliteli testlerle sınanması ve son olarak sorunun genel
motora (ask_motor) sorulup davranışın izlenmesi.

---

## 1. ÖNCE KONTROL: iddiaların doğrulaması (sistem okundu, kod satır satır incelendi)

| Madde | ChatGPT iddiası | Doğrulanan gerçek durum | Karar |
|---|---|---|---|
| 3. Kendi kendini onaylama | examiner soruyu da cevabı da kendisi üretiyor, kaynak etiketi modele kalıyor | **DOĞRU** — `mark_units_examined` sınav geçince draft→verified yapıyordu; `teach_gap` kaynağı bulamazsa ilk getirilen birime atıyordu; `_mark_topic_verified` self-test ile konuyu verified yapıyordu | **DÜZELTİLDİ** |
| 4. Retrieval şeffaflık | getirilen birimlerde score sıklıkla 0.0 | **DOĞRU** — notlar birimlerinde skor alanı HİÇ yazılmıyordu (yalnız literature/shared yazıyordu); sıralama bileşenleri görünmezdi | **DÜZELTİLDİ** |
| 5. Oturum hafızası | muayene geçmişi korunmuyor | **KISMEN** — istemci `history` (6 tur) taşınıyordu ama sayfa yenilenince/düşünce sıfırdan; **ek olarak gerçek bir BUG bulundu**: Klinik Arkadaşım ekranının template yolu yanlış kökü gösteriyordu → GET /klinik-arkadas 500 | **DÜZELTİLDİ** (BUG + sunucu tarafı süreklilik) |
| 6. Aktif soru sorma | eksik muayene bilgisi sorulmuyor | **DOĞRU** — böyle bir katman hiç yoktu | **YAPILDI** |
| 7. Çoklu uzman sorgulaması | alternatif hipotezler sistematik değil | **KISMEN** — challenger+debate modülleri VAR ama dağıtımda kapalıydı | **AÇILDI** (bütçe disipliniyle) |
| 8. Görsel-klinik bütünleştirme | röntgen adayları klinik kanıtla ilişkilendirilmiyor | **KISMEN** — bundle sözleşmesi + köprüler VAR ama canlı yanıt hattı görsel kanıt ALAMIYORDU | **KÖPRÜ KURULDU** (hekim-onay kapılı) |
| 9. Kontrollü sürekli öğrenme | hekim onaylı bilgi kalıcılaşmıyor | **DOĞRU** — 'verified' durumuna giden tek yol modelin kendi sınavıydı | **KAPI KURULDU** (approve API) |
| 10. Güven kalibrasyonu + eskime | belirsizlik ve kanıt eskimesi ölçülmüyor | **DOĞRU** — TIER_CONFIDENCE_CAPS vardı ama taslak güvenine HİÇ uygulanmıyordu; yıl analizi yoktu | **YAPILDI** |
| Tekn. tablo (BGE-M3, Neo4j...) | entegrasyon önerisi | **YERİNDE GEREKSİZ ŞİMDİ** — sahibin de onayı: "önce performans ölçülür, her bileşen ayrı kanıtlanır; gereksiz şey varsa boşuna uğraşılmaz" | **YAPILMADI (bilinçli)** |

## 2. BULUNAN EK GERÇEK SORUNLAR (analizde olmayan)

1. **Klinik Arkadaşım ekranı 500 veriyordu:** `klinik_arkadas_api.py` template dizinini repo kökünde
   arıyordu (`parents[1]`), dosya `app/templates/` içinde yaşıyordu. e2e yalnız POST /ask'ı
   sınadığı için kaçmıştı. → `parents[0]` düzeltildi + render testi kilitlendi.
2. **Yönlendirme eşitlik kırığı (V30):** oral_surgery 5.8 = orthodontics 5.8 eşitliği
   PYTHONHASHSEED'e göre ters dönüyordu — ölçümler süreçler arası tekrarlanamıyordu.
   → 9-basamak yuvarlama + alfabetik eşitlik kırıcı; 3 farklı hash seed'de aynı sonuç.
3. **retrieve_multi kopya riski:** skor alanı eşitliğe girdiğinden aynı birim farklı skorla
   kopya olarak bağlama girebilirdi → skor eşitlik dışına alındı.

## 3. YAPILAN DÜZELTMELER (hepsi tek dalda, yeni PR yok)

| # | Değişiklik | Dosya |
|---|---|---|
| 3a | Öğretilen birimin kaynak atıfı DETERMİNİSTİK köklenme denetiminden geçer; uydurma atıf YAŞAMAZ (kaynak boşalır + dürüst işaret) | `examiner.py`, yeni `grounding.py` |
| 3b | runtime (öğretilmiş) birim kendi sınavıyla ASLA verified olmaz; konu satırı self-test ile verified olmaz | `examiner.py` |
| 3c | Hekim onayı: `POST /specialists/units/approve` (admin) — onay sürüm geçmişine yazılır | `specialists_api.py`, `memory.py` |
| 4 | Retrieval gerçek skor + bileşen dökümü taşır (base/concept/origin/sem/density/role) | `knowledge_pack.py` |
| 5a | Ekran BUG'ı düzeltildi | `klinik_arkadas_api.py` |
| 5b | İstemci geçmişi yoksa sunucudaki son 3 danışma kaydından dialogue kurulur (kaynak bölümü soyulmuş, kullanıcı izole) | yeni `session_context.py` |
| 6 | Aktif soru sorma: şikayet sorularında eksik anamnes eksenleri (süre/yer/uyaran/sistemik) motor tarafından sorulur; bilgi soruları ASLA tetiklenmez; bayrakla kapatılabilir | yeni `active_questioner.py` |
| 7 | challenger + debate bayrakları render.yaml'da AÇIK (soru başına ≤2 ek çağrı bütçesiyle) | `render.yaml` |
| 8 | Canlı akışa hekim-onaylı görsel kanıt girişi: `answer_question(vision_evidence=...)` — model adayı RED, citation olamaz, etiketli bağlam + bulgu-terimi retrieval'ı | yeni `vision_context.py`, `orchestrator.py` |
| 9 | (3c ile aynı kapı) hekim onayı olmaksızın kalıcılaşma yok | `memory.py` |
| 10 | Güven kalibrasyonu: model beyanı kaynak katman tavanıyla sınırlanır (kanıtsız 0.30; çelişki ×0.70; bilgi-çelişkisi ×0.85); kanıt eskimesi: tedavi kararlarında tüm kaynaklar eskiyse uyarı (eşik 2015) | yeni `calibration.py`, `orchestrator.py` |
| — | ask_motor arayüzünde skor dökümü + eksik muayene soruları görünür | `ask_motor.py` |

## 4. TEST KANITLARI (hepsi bu ortamda koşuldu)

| Paket | Sonuç |
|---|---|
| YENİ kilit testler (maddeler 3,4,5,6,8,9,10) `tests/test_beyin_turu_20270102.py` | **23/23 geçti** |
| specialists core/hybrid/reuse/learning/fact/backbone/challenger/debate/followup/examiner + dil/klinik/routing/blog/foto | **255/256 geçti** |
| ai_motor sözleşme + güvenlik + gölge + vision motorları | **131/131 geçti** |
| unified engine + bridges + adapters + clinical evidence + vision bundle v1/v2 | **131/131 geçti** |
| vision entegrasyon + academic bridge + tedavi referans | **84/84 geçti** |
| **TOPLAM** | **624 geçti / 625** — tek hata: `test_examiner_volume_is_sufficient_for_pack_scale_not_per_unit_proof` (değişiklik ÖNCESİ de aynı: sınayıcı bankası 104.819 soru < 4×27.605 paket birimi — VERİ hacmi beklentisi, kod değil; soru üretimi sağlayıcı çağrısı gerektirir, bilinçli olarak bekleyen olarak bırakıldı) |

Giderilen önceden-var hatalar: debate sağlayıcı-çökme testi (takip-sorusu parçası netleştirmeye
düşüyordu — test güncellendi, 11/11), examiner öğretim fallback sözleşmesi (yeni dürüst atıf
sözleşmesine göre kilitlendi).

## 5. 36 SORULUK BATARYA — sıralama regresyonu YOK

`tur7-beyin-final-20270102.json` vs orijinal kod koşusu (aynı ortam, stash kıyas):

- **35/36 soruda uzmanlık + ilk-6 birim sıralaması BİREBİR aynı**
- 1 fark (T2-V30): kasıtlı — 5.8=5.8 eşitliği artık deterministik (oral_surgery; hash seed'e
  bağlı piyango kalktı). Klinik olarak da doğru yön (çene tümörü vakası cerrahiye).
- **Gerçek skor taşıma: 36/36** (önceden 0/36 — score=0.0 opaklığı bitti)
- Dürüst boşluk 0; ortalama ~930 ms; 0 sağlayıcı çağrısı (deterministik hat)

## 6. GENEL MOTORA SORU — davranış izi (kayıt: download/ask_motor_iz_turu7.txt)

1. "Apikal periodontit nedir, tedavisi nasıl olur?" → endodontics + 6 birim, gerçek skor + döküm.
2. "Lidokain maksimum güvenli dozu?" → dental_anesthesiology (tur-3 kilidi korunuyor), dil
   genişletmesi çalışıyor, AAPD altın birimi (4,4 mg/kg MRD 7 mg/kg) erişilebilir.
3. "Dişetim kanıyor ne yapmalıyım" → periodontology + motor 3 eksik-muayene sorusu sordu.
4. V35 trigeminal vakası → oral_diagnosis_radiology + genişleme, 14 birim.
5. "Antibiyotik almalı mıyım dişim ağrıyor" → pharmacology + 4 eksen sorusu (sistemik dahil —
   ilaç kararı tetikleyicisi doğru çalışıyor).

## 7. SINIRLAR (dürüst beyan)

- Görsel kanıt yalnız HEKİM-ONAYLI (clinician_confirmed) kabul eder; model adayı (model_verified)
  kilitli-test kanıtı gelene dek RED — bilinçli sınır korundu.
- BGE-M3/Neo4j vb. yeni teknolojiler BILINÇLI yapılmadı: önce mevcut bileşenlerin katkısı ayrı
  ölçülür (sahip kuralı: gereksiz iş yok).
- Sınav hacmi veri eksiği (madde 4'teki 4× paket kuralı) bekleyen: soru üretimi sağlayıcı
  çağrısı ister; bu turda kapsam dışı bırakıldı.
- Hasta-dosyası belleği (yapılandırılmış PII depolama) bilinçli olarak yapılmadı: bu motorun
  PII disiplini hasta kimliğini zaten dışarıda tutuyor; oturum sürekliliği danışma kaydı
  düzeyinde sağlandı.

*Hiçbir rakam tahmin değil: tümü bu ortamda koşulmuş ölçümlerdir.*
