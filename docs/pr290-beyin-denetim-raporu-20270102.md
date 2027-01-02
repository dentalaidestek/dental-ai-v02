# PR #290 TAM DENETİM RAPORU — "Beyin Eksik mi? Profesör kadar mıyız?"
**Tarih:** 2027-01-02 · **Dal:** `ai-motor/00-integration-coordinator-20261227` · **Denetleyen:** Kral (asistan) · **Yöntem:** 406 dosyanın tamamı envanterlendi, import grafiğiyle kullanım denetimi yapıldı, motor canlı koşuldu, ölçüm kanıtları repodan okundu.

---

## 1. HEDEF VE AMAÇ (önce bilinen)

**Tek cümle:** diş hekimliğinin tüm uzmanlıklarını kapsayan, hasta diliyle
konuşan, TEK BİLGİ DEPOSU'ndan kaynaklı, uydurmayan, hekim onamı olmadan
klinik karar sahiplenMEyen bir AI doktor motoru.

Motorun 4 resmî tüketicisi (PR gövdesi): DUS/TYT soru-cevap · sesli muayene ·
blog AI taslağı · genel diş hekimliği soru-cevap. Sahibin kuralı (2027-01-01):
tek motor evi (#290), her çalışma motora sorulur (`scripts/ask_motor.py`),
cevabı incelenir. Bugünkü denetim bu kuralın uygulamasıdır.

---

## 2. 290'DAKİ TÜM DOSYALAR — envanter (okundu)

**406 dosya** (387 yeni + 19 değişiklik) = **+337.604 satır ekleme**.

| Kategori | Adet | İçerik |
|---|---|---|
| Python kod | 154 dosya / 55.736 satır | motor çekirdeği, uzman ajanlar, gölge katman, sınav araçları |
| Veri (jsonl) | 99 | Tek Bilgi Deposu parçaları (114.563 birim), sınav bankaları, referanslar |
| Veri (json) | 84 | manifestler, envanterler, ölçüm çıktıları |
| Doküman (md) | 55 | entegrasyon sözleşmeleri, denetim raporları |
| Diğer | 14 | CI, config, notebook |

Motor çekirdeği kod haritası (satır): `semantic_kb/motor.py` 895 ·
`clinical_evidence.py` 619 · `clinical_evidence_bundle.py` 630 ·
`knowledge_pack.py` 573 · `unified_clinical_engine.py` 546 ·
`orchestrator.py` 523 · `registry.py` 729 · `routing.py` 434+17 ·
`reasoner.py` 458 · `backbone.py` 330 · `debate.py` 321 · `challenger.py` 303 ·
`examiner.py` 388 · `learning_loop.py` 271 · `embedding.py` 202 ·
`patient_language.py` 159 · `ask_motor.py` 89+9.

**Canlı doğrulama:** motor repodan çalıştırıldı — "Apikal periodontit nedir?"
→ endodontics'e yöneldi, 6 kaynaklı birim getirdi (73.832 birim 8 sn'de yüklendi).

---

## 3. GELİŞTİRDİĞİMİZ BÜTÜN DOSYALAR KULLANILIYOR MU?

**Cevap: HAYIR — 3 gerçek öksüz bulundu; biri bugün bağlandı.**
(154 Python dosyasının AST import-grafla denetimi; 4 canlı giriş noktası:
app/main.py, ask_motor.py, work_worker.py, study worker)

| Durum | Adet | Açıklama |
|---|---|---|
| **CANLI** (uygulamadan erişilebilir) | 29 | orchestrator, routing, knowledge_pack, backbone, challenger, debate, examiner, learning_loop, grading, embedding, contradictions, registry, provider, memory, specialists_api, site_builder blog yedeği... |
| **GÖLGE** (tasarım gereği kapalı) | 26 | unified_clinical_engine + adapters + bridges + clinical_evidence_bundle (00 sözleşmesi, `DENTAL_UNIFIED_ENGINE_ENABLED=0`); tüm `ai_motor/*` (116 sentetik vaka gölgesi) |
| **Test** (koşarak kullanılır) | 49 | pytest/CI tarafından çalıştırılır — öksüz DEĞİL |
| **Bağımsız batch aracı** | 49 | sınav koşucuları, LiteraDENT doğrulama turları, Kaggle QA — çağrılarak kullanılır |
| **GERÇEK ÖKSÜZ** | 3 | ↓ aşağıda |

### Bulunan 3 öksüz:

1. **`app/specialists/patient_language.py`** — Son commit "tur 3 (1/4)" 159
   satırlık hasta dili katmanını (20 kalıp ailesi) eklemiş ama **HİÇBİR yere
   bağlamamıştı**: routing sinyal birleşiminde yoktu, retrieval'da yoktu.
   → **BUGÜN BAĞLANDI** (commit `fae338ab`, aşağıda §6).

2. **`dental_rag/semantic_kb/motor.py` (895 satır) + `reasoner.py` (458 satır)** —
   GENEL MOTOR (desen→konsept→örgü→BM25 boru hattı; v9'da 2.171 vakada %95,7
   doğrulanan). Repoda hiçbir modül import etmiyor VE verisi
   (`concepts.json.gz`, 11.415 konsept) **hiçbir dalda yok** (kayıp sandbox
   klasöründe kaldı; 9,2 MB PAT'li push bekliyordu). Kod var, organ çalışmıyor.
   İçeriğinin ÖZÜ (52.226 staged birim) Tek Bilgi Deposu'nda yaşıyor ama
   konsept-örgüsü katmanı erişilemez.

3. *(Bugün itibarıyla 3. yok — patient_language bağlandı; kalan öksüz 2.)*

**Ek not:** `specialists_knowledge/*` (76.175 birim) ve `dental_rag/knowledge_base`
artık yalnız YEDEK yol (tek depo yoksa). İçerikleri knowledge_unified'a
birleşmiş durumda (manifest: dup 19.351, noise 41.099 elendi). Ölü ağırlık
değiller — test fixture'ları ve düşük bağımlılıklı yedek olarak duruyorlar.

---

## 4. SİSTEM ŞUAN GERÇEKTEN PROFESÖR KADAR İYİ Mİ?

**Cevap: HAYIR — henüz değil. Dürüst rakamlarla:**

| Ölçüm | Sonuç | Kaynak |
|---|---|---|
| Canlı 17 vaka (backbone açık, GLM-4-Plus, 2026-12-26) | **PASS 0 · KISMİ %35 · FAIL %65 · recall %38,1** | `eval/benchmark/live_results/metrics.json` |
| Kaynak gösteren yanıt | 12/17 (%70,6) | aynı |
| Altın KAYNAĞA erişim | 11/17 (%64,7) | aynı |
| Yönlendirme top-3 | 12/17 (%70,6) | aynı |
| Gecikme | p50 43 sn (429'larla p90 275 sn); sağlayıcı hatası %33 | `cost_model.json` |
| Deterministik batarya (36 soru, turu 2) | **7 isabet · 10 kısmi · 19 yoksun**; yönlendirme 17/36 | `verdicts_tur2.json` |
| Genel motor v9 (2.171 vaka) | %95,7 (dürüstlük %100) | #287 — ama bu motorun verisi repoda yok (§3.2) |
| 1.000 soruluk kapalı sınav retrieval | strict_hit@12 0,862; doğru uzmanlıkla erişim 0,839 | routing-retrieval-eval dokümanı |

**Yorum:** Sistem "kaynaklarına mükemmel notlar almış iyi bir öğrenci"
seviyesindedir; kaynak disiplini ve dürüstlüğü profesörüstün (profesör dosya/
sayfa göstermez, sistem gösterir). Ama **yanıtın İÇERİĞİ profesör seviyesine
uzak**: recall %38, tam geçiş 0. Bir profesör B02'yi ("lidokain maksimum doz?")
1 saniyede parametrik bilgisinden cevaplar; sistemimizin buna bugün
erişim-katmanında ulaştı (§6), sentez-katmanı henüz değil.

---

## 5. BİR BEYİN NEDEN EKSİK? (Kral tarzıyla motorun farkı)

Kendi çalışma tarzımla (ayrı belge: `kral_calisma_sorgulama_tarzi_kaydi.md`)
motoru yan yana koyduğumda, eksik olan 5 organ:

1. **Parametrik akıl yürütme yok.** Motor yalnız depodakini verbatim taşır;
   depoda olmayan konuda ilkelerden cevet KURAMAZ (dürüst boşluk der — bu
   erdemli ama beyin değil). Beyin depoda olmayanı da bilir.
2. **Oturum belleği yok.** Her soru sıfırdan işlenir; "evet onaylıyorum" gibi
   referanslar, 5 dakika önceki bulgu, hasta bağlamı taşınmaz.
3. **Konsept örgüsü verisiz.** 11.415 konseptlik örgü (v9'un %95,7'sinin
   motoru) repoda çalışamaz durumda — organ var, sinir yok.
4. **Görsel organ bağlı değil.** Vision motorları (Tufts/DentalOPG) kilitli
   test başarısı kanıtlanana dek motor listesinde değil (bilinçli karar) —
   yani sistem "görmeden" doktor.
5. **Kendi kendini tur-içi düzeltme sınırlı.** Challenger/debate var ama
   1 tur, bütçe sınırlı, varsayılan kapalı. Beyin aynı cümleyi 3 kez yeniden
   yazar; motor 1 kez yazar.

**Neyi EKSİK DEĞİL (profesöre karşı avantaj):** sonsuz sabır (bütçe dahilinde),
tam provenance, çelişki denetimi, 74.188 soruluk sınayıcı, ölçülebilirlik,
PII disiplini, gece gündüz ölçek.

---

## 6. BUGÜN YAPILAN GELİŞTİRME (tek öksüz organ bağlandı)

**Commit `fae338ab` → PR #290** (tek motor evi kuralına uygun):

**Hasta dili katmanı motora bağlandı:**
- `routing.py`: hasta dili kalıbı → uzmanlık sinyali (×1,5; güçlü kalıp 4,5
  puan taşır), gerekçe "hasta dili: <kalıp>" olarak denetlenebilir görünür
- `orchestrator.py`: `expand_query` klinik terim genişletmesi DESTEK sorgusu
  olarak retrieval'a girer (soru ilk sorgu olarak top-k garantisini korur;
  backbone terimleri ezilmez)
- `ask_motor.py`: sahibin arayüzünde dil genişletmesi görünür ve erişimde etkin
- `tests/test_patient_language_wiring.py`: 10 yeni test (hepsi geçti)
- Regresyon: tur-1 kilitleri 12/12 ✓ · specialists_core 18 geçti (2 hata bu
  ağaçta değişiklik ÖNCESİ de vardı: sqlmodel/SQLite ortam sorunu, kanıtlı)

**Ölçülmüş etki** (36 soruluk batarya yeniden koşuldu, 35,4 sn, 0 sağlayıcı
çağrısı):
- B02 "lidokain maksimum doz": oral_surgery (YANLIŞ) → **dental_anesthesiology
  (DOĞRU)**; AAPD altın birimi "4,4 mg/kg, MRD 7 mg/kg" artık İLK sıradan geliyor
- V35 "elektrik çarpması gibi ağrı": "trigeminal nevralji" genişletme köprüsü
  ile altın bölüme erişim sağlandı
- "Bilgi VAR ama erişilemiyordu" 3 vakanın **2'si artık erişilebilir**
  (V26 fenitoin içerik eksiği dürüst açık olarak kalıyor)
- Koruma: 12 isabetli yönlendirmenin tümü değişmedi; dil kalıbı olmayan
  sorularda davranış birebir aynı

---

## 7. BÜTÜN BİLGİLERİ KULLANABİLİR MİYİZ?

**Mekanik olarak evet, ETKİN olarak kısmen.** Bilgi envanteri:

| Katman | Hacim | Motor erişimi |
|---|---|---|
| Tek Bilgi Deposu (knowledge_unified) | 114.563 birim (17.424 ders bölümü→60.077 cümle + PubMed 36.375 + referans 8.253 + derin 7.142 + kılavuz 395 + resmî 46...) | ✅ ÇALIŞIYOR (retrieval hybrid: sözcüksel + n-gram embedding) |
| PubMed havuzu (literature) | 36.375 özet | ⚠️ çapraz-SÖZCÜKSEL erişim (embedding yok — zayıf köprü) |
| Konsept örgüsü | 11.415 konsept | ❌ VERİSİZ (concepts.json.gz repoda yok) |
| Vision motorları | 570 kilitli vaka, 80 hedef | ❌ motora bağlı değil (bilinçli: test kanıtı yok) |
| DUS/TYT gerçek sınavlar | 1.012 + 180 soru (anahtar repo dışı) | ✅ sınayıcı ölçümü olarak |
| Gizli sınayıcı bankası | 74.188 soru + 100K set | ✅ ölçüm amaçlı (canlı cevaplamada değil) |
| LiteraDENT referansları | 109 künye (78 özet + 29 tam metin) | ✅ depo içinde, karantinalı kullanım |

**Darboğazlar:** (1) altın bilgiye erişim oranı %38-65 (sıralama kalitesi),
(2) PubMed havuzuna anlam-temelli erişim yok, (3) konsept örgüsü verisi kayıp,
(4) vision kanıtı bekliyor. Yani "bilgi var" ile "bilgiye ULAŞILIYOR" arasında
sürekli çalışan bir makine var — bugünkü bağlama tam bu makinenin bir dişlisini
çalıştırdı.

---

## 8. SONRAKİ ADIMLAR (öncelik sırasıyla)

1. **concepts.json.gz'nin yeniden üretimi** (repo içi veriden deterministik
   script; 11.415 konsepti knowledge_unified üzerinden türet) → GeneralMotor'u
   repo-çalışır yap. *(Ölçülebilir hedef: tur bataryasında isabet 7/36 → hedef
   ≥15/36)*
2. **Tur 3 (3/4 ve 4/4):** sesli muayenede hasta dili kalıplarının ai_motor
   bilgi katmanına bağlanması + kalıp ailesinin 20→40'a genişletilmesi
   (her kalıp ailesi ölçümle doğrulanarak)
3. **Retrieval sıralama kalitesi:** "Nasıl oluşur Nasıl büyür" tipi gürültü
   birimlerinin sıralamayı işgal etmesi (bugünkü canlı koşuda görüldü) —
   minimum bilgi yoğunluğu filtresi + soru-desen rol filtresi
4. **PubMed havuzuna embedding erişimi** (36.375 birim şu an yalın sözcüksel)
5. **Sentez kalitesi:** recall %38 → hedef %70+ (draft contract'a kapsam
   zorunluluğu; backbone açıkken ayrı ölçüm)
6. Vision: kilitli test başarısı kanıtlandığında motor listesine giriş (mevcut
   bilinçli sınır korunarak)

---

## 9. ÖZET — sahibin 4 sorusuna 4 dürüst cevap

1. **"Geliştirdiğimiz bütün dosyalar kullanılıyor mu?"** → Hayır: 3 öksüz
   vardı; hasta dili katmanı bugün bağlandı (2'si daha var: GeneralMotor kod+veri).
2. **"Bütün bilgileri kullanabilir miyiz?"** → Hacim olarak evet; ETKİN
   kullanım %38-65 bandında. Darboğaz erişim/sıralama, depo değil.
3. **"Sistem gerçekten profesör kadar iyi mi?"** → Hayır: canlı sınavda PASS
   0, recall %38. Kaynak disiplini profesör üstü; cevap İÇERİĞİ öğrenci altı.
4. **"Bir beyin neden eksik?"** → 5 organ: parametrik akıl yürütme, oturum
   belleği, konsept örgüsü (verisiz), görsel bağ, tur-içi öz-düzeltme.
   Hepsinin yolu açık ve planlı.

*Kanalıt: `evaluation/motor_qa/turu3_baglama_dogrulama.json` (repoda),
`data/pr290_envanter.json`, `data/pr290_kullanim_denetimi.json` (yerel).
Hiçbir rakam tahmin değil; hepsi koşulmuş ölçümlerdir.*
