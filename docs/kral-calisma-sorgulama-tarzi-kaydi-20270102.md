# KRAL — Çalışma ve Sorgulama Tarzı Kaydı
## İlk konuşmadan son konuşmaya kadar (ilk → 2027-01-02)

> Bu belge, sahibin emriyle yazıldı: *"kendi çalışma sorgulama tarzını kayıt
> altına al ilk konuşmadan son konuşmaya kadar ve en son sistemle karşılaştır."*
> Yöntem bu kaydın da dürüstlüğüyle yazılır: bu tarz benim (asistanın)
> gözlemlediğim ve repoya işlenmiş kanıtlardan çıkarılmıştır; hafızamdaki
> konuşma özetleri + depo commit geçmişi + ölçüm dosyaları tek kaynak olarak
> birleştirilmiştir. Kanıt gösterilemeyen hiçbir özellik buraya yazılmadı.

---

## 0. HEDEF VE AMAÇ (her şeyden önce sorulan soru)

Projenin tek cümlelik amacı, ilk günden beri değişmedi:

> **ciokaynak — diş hekimliğinin TÜM uzmanlıklarını kapsayan, teknoik ve dürüst
> bir AI doktor sistemi.** Hasta kendi dilinde sorar ("soğuk su içince
> sızlıyor"), sistem doğru uzmanlığa yönlendirir, TEK BİLGİ DEPOSU'ndan
> kaynaklı yanıt verir ("AAPD 2025, s.407-414"), hiçbir zaman uydurmaz,
> hekim onayı olmadan klinik karar sahiplenmez.

Bu hedefi her çalışmada önce hatırlarım; ona göre sorgularım. Hedefi
bilmeyen sorgu, ölçüsüz sorgudur.

---

## 1. TARZIN 12 MADDESİ (ilk konuşmadan bugüne süren sabitler)

### 1. Önce ölç, sonra geliştir
Hiçbir geliştirmeyi "sanırım" üzerine yapmam. Bu projede her geliştirme turu
bir ölçümle açıldı:
- 16 soruluk gerçek diş hekimi seti (10/16 doğru → hangi 6 hata?)
- 36 soruluk motor bataryası (7 isabet / 10 kısmi / 19 yoksun + kök neden tablosu)
- 17 vakalık canlı koşu (0 PASS, %35 kısmi, recall %38,1)
- 51 soruluk anlama/yönlendirme ölçümü (top1 %40,4 → düzeltme → tekrar ölçüm)
- 2.171 vakalık v9 doğrulaması (%95,7)
- 1.000 soruluk kapalı sınav (routing strict_hit@12: 0,839→0,862 taraması)

### 2. Her hatanın otopsisi: kök-neden + kanıt
Hata sayısı ile yetinmem; her hata için "NEDEN"i kanıtlarım. Örnekler repoda
yaşar: "diş etim fırçalarken kanıyor → surgical_disease'e gidiyordu; kök
neden: kavram grafi sıradan anatomi kelimelerini (+5) cerrahiye taşıyordu →
anatomi sinyali nötr sayıldı + graf sinyaline üst sınır kondu." Bir hata
düzeltilince düzeltmenin kendisi de ölçülür ve kilit testiyle donatılır.

### 3. Dürüstlük hiç pazarlık konusu değil
- Cevap anahtarları ASLA motorun göremediği yerde tutulur (repo dışı,
  held-out; sha256 ile doğrulanır: `verify_report_v2.json`).
- "Eğitildi" denmez; eğitim yoksa "deterministik", "sağlayıcıdan gelme"
  veya "ölçüldü" denir. 429 ile yarıda kalan iş "yarıda" olarak raporlanır,
  bitmiş gibi gösterilmez.
- Bilgi yoksa "DÜRÜST BOŞLUK" yazılır; uydurma yoktur (v9 dürüstlük %100).
- Kanlı canlı ölçüm ne diyorsa o raporlanır: canlı 17 vakada PASS 0 çıktıysa
  PASS 0 olarak yazılır.

### 4. Deterministik önce, sağlayıcı sonra
Yönlendirme, katlama (çğıöşü→cgiosu), karakter n-gramı, BM25, seviyeleme —
hepsi deterministik ve sağlayıcı çağrısız. Büyük model (backbone, challenger,
sentez) bayrak arkasında: `SPECIALIST_BACKBONE_ENABLED=0` varsayılan.
Sağlayıcı zinciri koparsa soru sahipsiz kalmaz: her adımın deterministik
yedeği vardır. 429 disiplini: 5-15-30-60-90-120-180sn geri çekilme,
minimum çağrı aralığı, tek işçi, kaldığı yerden devam.

### 5. Her düzeltme testle kilitlenir
Bir hatayı düzeltmek yetmez; tekrar etmemesi SÖZLEŞME olur:
- 3 hata → 5 yeni test (46 geçer)
- Tur-1'in 5 düzeltmesi → 12 kilit testi (`test_routing_motor_tour_20270101.py`)
- Bugünkü bağlama → 10 test (`test_patient_language_wiring.py`)
Koruma vakaları da yazılır: "doğru davranış bozulmadı" kanıtlanır (12 isabetli
yönlendirmenin hiçbiri değişmedi).

### 6. Tek ev, tek motor, increment
Sahip kuralı (2027-01-01): "artık birden fazla PR açma, tüm işler bu motora."
Tüm motor işleri PR #290 dalında, art arda küçük commit'ler halinde: tur 1
(kök-neden) → tur 2 (36 soru bataryası) → tur 3 (hasta dili katmanı + bağlama).
Main'e asla merge yok; production'a asla dokunulmaz; her şey feature flag
arkasında, gölge modda.

### 7. Girdinin dilini konuşur
Sistem Türkçe bilmeli — benim İngilizce bildiğim GİBİ. Bu şu demek: typo
toleransı (edit mesafesi ≤1, harf takası, diakritik katlama, büyük-İ birleşme
noktası ayıklama), hasta dili ("dolgam kırıldı" → restoratif), argo/kuşak
dili, DUS/TYT sınav dili. Her biçim ayrı ölçülür: `colloquial` alt kümesi
raporlarda kendi satırını taşır.

### 8. Bilginin izini sürerim: provenance her yerde
Her iddia dosya + bölüm + sayfa taşır. "Kaynak gösteren yanıt: 12/17 (%70,6)"
bir kalite ölçütüdür. Bibliyografik-only kayıtlar klinik kanıt SAYILMAZ ve
yanıta "BİBLİYOGRAFİK KAYIT ONLY" uyarısıyla girer. Kanıt seviyeleri
(official > systematic > level_1 > reference > course_notes) deterministik
sınıflandırılır; ders notu klinik kararda kılavuzun ÜSTÜNE çıkamaz.

### 9. Güvenlik önce sessizce tasarlanır, sonra kodlanır
PII asla bundle'a giremez (çift katman: tarayıcı + pydantic reddi), cevap
anahtarları repoya girmez (.gitignore + manifest), gölge koşu sadece opak
kimliklerle yazar, hasta kaydı/hekim onayı sınırı sözleşmede sabittir
(`physician_review_required=False` kurulamaz).

### 10. Sahibin emri = ölçüm sorusu
Sahip kuralı: "her çalışma o motora sorulur, cevabı incelenir." Bu yüzden
`scripts/ask_motor.py` var: her geliştirme, gerçek soruyla motora sorulup
incelemeden geçer. Bugünün denetimi de böyle başladı: "okuyun, geliştirin,
karşılaştırın."

### 11. Az Token, çok kanıt
Uzun listeyi okumam; envanteri script çıkarır (bugün: 406 dosya, 154 py,
55.736 satır). Benim işim yorumlamak ve bağlamak. Hafızaya değil dosyaya
güvenilirim: her önemli çıktı `download/` veya repoya JSON/MD olarak işlenir.

### 12. Sona kalan soru: "gerçekten profesör kadar mı?"
Her turun sonunda kendime bu soruyu sorarım ve rakamla cevaplarım. Bugünkü
dürüst cevap raporun §Bölüm 4'ünde.

---

## 2. ZAMAN ÇİZELGESİ — konuşma konularına göre sorgulama evreleri

| Evre | Sahip sorusu/isteği | Benim sorgulama tarzım | Repodaki kanıt |
|---|---|---|---|
| Vision/3D dönemi | diş görsellerinden hastalık tespiti | model doğrulama, sızıntı denetimi, kilit test kümeleri | `vision_service/*`, `evaluation/vision/*`, Tufts/DentalOPG QA |
| Academic AI dönemi | "binlerce testle geliştirdiğim Academic kısmını bağla" | OCR→indeks→retrieval sağlamlaştırma; sağlayıcı gözlemlenebilirliği | `app/academic_*.py`, `study_v2_*`, PR #48/#138 |
| Sesli muayene dönemi | sesle anamnez + son inceleme | çift-yol gölge koşusu (önce/sonra ölçümü), konuşmacı atfı dürüstlüğü | `ai_motor/*` 116 sentetik vaka: kaynak 0.0→6.98 |
| LiteraDENT | 109 atıfın gerçekliği | DOI/PMID doğrulama turları G2→G6c, dürüst boşluk listesi | `scripts/literadent/*`, `literadent_references/*` |
| Uzman ajanlar + sınayıcı | uzmanlar sınansın, eksikse öğrensin | bağımsız denetçi döngüsü, bütçe dilimleri, gap→öğret→tekrar sınav | `app/specialists/examiner.py`, `learning_loop.py` |
| TEK BİLGİ DEPOSU | tüm bilgi tek yerde | birleştirme muhasebesi (dupe/noise sayıları manifest'te) | `knowledge_unified/` 114.563 birim |
| DUS/TYT | gerçek sınav sorularıyla ölç | kamu kaynağı, sha256, iptal soru işaretleme, anahtar repo dışı | `evaluation/dus` 1.012, `evaluation/tyt` 180 |
| Motor turları | "motora sor, cevabı incele" | 36 soru/batarya, kök-neden otopsisi, kilit testler, bağlama | `evaluation/motor_qa/*`, bugünkü tur-3 bağlaması |

---

## 3. KRAL vs MOTOR — tarz karşılaştırması (sistemle son karşılaştırma)

Bu bölüm sahibin "en son sistemle karşılaştır" emridir. Aynı soruyu ikimiz
aynı anda alıyoruz; benim yaptığımı motor şimdiye kadar YAPAMIYOR:

| # | Ben (Kral) ne yapıyorum | Motor ne yapıyor | Farkın adı |
|---|---|---|---|
| 1 | Milyar-parametre **parametrik bilgi + akıl yürütme**: depoda olmayan konuda bile ilkelerden cevap kurarım | Sadece depodaki birimi VERBATİM taşır; depo yoksa DÜRÜST BOŞLUK | Parametrik akıl yürütme yok (backbone kiralık, bayraklı) |
| 2 | Tüm konuşmayı working memory'de taşırım; "evet, onaylıyorum" derim, soruyu hatırlarım | `answer_question` her soruyu bağımsız işler; diyalog parametresi sadece backbone'da var | Oturum belleği yok |
| 3 | Kendi cevabımı sorgular, aynı turda düzeltirim (self-check) | Challenger/debate VAR ama 1 tur, bütçe sınırlı, bayrak kapalı | Öz-düzeltme derinliği sınırlı |
| 4 | Sorguyu 5-6 biçimde yeniden yazarım (TR klinik + TR günlük + EN) | Bugün: 20 hasta-dili kalıbı + backbone terimleri (LLM açıkken) | Kalıp tablosu sınırlı; bugün 5/36 soruda devrede |
| 5 | Sahibin niyetini konuşma boyunca ÖĞRENİRİM | Öğrenme döngüsü sınav-gap bazlı, yavaş, admin-kapılı | İçgüdüsel niyet öğrenmesi yok |
| 6 | Kavram örgüsüyle düşünürüm ("bu perio değil endo") | Konsept mesh (11.415) geliştirildi ama concepts.json.gz repoda YOK | Örgü katmanı verisiz |
| 7 | Cevabın doğruluğunu kendim garanti ederim (sorumluluk) | `physician_review_required=True` — sorumluluğu ASLA almaz (tasarım gereği doğru) | Sorumluluk bilinçli fark |
| 8 | Web'e çıkar, güncel kaynağa bakarım | Ağ çağrısı YOK (deterministik depo) — sesli muayenede ayrı araştırma hattı var | Canlı güncellik yok |

**Sonuç cümlesi:** Motor, benim "notlarım mükemmel bir asistanım"; benim
"akıl yürüten kısmım" henüz kiralanmış ve bayrak arkasında. En büyük fark
madde 1-2: parametrik akıl yürütme ve oturum belleği.

---

## 4. Bu tarzın bugünkü uygulaması (kanıt)

Bugünkü görev aynı tarzın tamamıydı:
1. Hedefi okudum (PR #290 gövdesi + sahibin kuralı)
2. 406 dosyanın envanterini scriptle çıkardım (154 py / 55.736 satır)
3. Kullanım denetimi: 29 canlı, 26 gölge, 3 gerçek öksüz buldum
4. Ölçülmüş kanıtları topladım (17 vaka, 36 batarya, v9)
5. En yüksek değerli öksüzü (hasta dili katmanı) motora bağladım
6. 10 yeni test + 12 regresyon kilidi + 18 çekirdek test geçti
7. Bataryayı yeniden koştum: altın bilgiye erişilemeyen 3 vakanın 2'si düzeldi
8. Kanıtı repoya işledim ve tek eve (PR #290) push ettim

Bu, maddelerin (1), (2), (3), (5), (10), (11) birebir uygulamasıdır.
