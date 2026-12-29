# AI-MOTOR ÇÖZÜM MANTIĞI KAYIT DEFTERİ — 10 ÖRÜNTÜ (2026-12-29)

**Amaç:** Sahip emri — "çalışırken kullandığın düşünme ve çözüm bulma mantığını kayıt altına al
(~10 kez), sonra bu mantığı SİSTEMDE ara: senin gibi yapıyor mu, hızlıca bulmak için."
Bu belge Ekip 10 operatörünün (AI-MOTOR cron ajanı) bu oturumdaki GERÇEK çözümlerinden
çıkarılan 10 örüntüyü kaydeder; her örnekte (a) örüntü, (b) bu oturumdan somut vaka,
(c) sistemde aynı mantığın olup olmadığı (grep kanıtı) ve nerede eksik olduğu yazılıdır.
Amaç sonraki oturumların ve sistemin aynı mantığı otomatik uygulamasını sağlamaktır.

---

## Örüntü 1 — "İmkansız temiz sonuç" = sessiz veri düşüşü avcılığı

**Mantık:** Bir metrik ya imkansız derecede iyi ya da anlamsız derecede sıfırsa, önce modeli
suçlama; veri hattında sessizce düşen veri ara. Sayacın sıfırı kendisi kanıttır.

**Vaka (bu oturum):** specialists-v3 Track T, 80 epoch train loss 3.2e-05'e düştü ama val mAP=0.000.
Kernel manifestinde `per_class_images_train = {0:0, 1:0, 2:0}` gördüm: 172 pozitif görüntünün
HİÇBİRİ havuza girmemiş. Kod izlencesi: pozitifler etiket dosyasının UZANTISIZ stem'i ("1"),
gerçek dosya "1.JPG" → `is_file()` hep False → `continue` ile sessiz düşüş; negatifler uzantılı
geldiği için sağlam → 615 background-only görüntüyle eğitim. Semptom "val mAP=0" değil,
kök neden "uzantı çözümlemesi eksikliği"ydi. **Fix:** `fname_by_stem` indeksi + fail-closed guard.

**Sistemde var mı:** `tufts_v2_kernel_build.py` düzeltmesi var; GENEL kural (her eğitim hattında
"per-class==0 → dur") hâlâ yalnız bu kernelde. **Eksik:** diğer hatlarda (P, I, A) per-class
boşluk guard'ı ayrı ayrı eklenmeli.

## Örüntü 2 — Fail-closed guard: her değişmez (invariant) için SERT DUR

**Mantık:** Kritik ön koşullar ihlal edildiyse uyar + devam etme; TAMAMEN DUR. "Warn and
continue" birikmiş sessiz boşlukların anasıdır.

**Vaka:** Kernel `lock` dosyası hash sayısı 564/654 değilse `SystemExit` (v3 kernel line 522-523);
tufts-v2'de pozitif sıfırsa eğitim başlamadan durur (dry-run `per-class train {35,64,46}` PASS).

**Sistemde var mı:** `rg -n "FAIL-CLOSED|SystemExit" scripts/ evaluation/` → manifest_leakage_audit.py,
kernel kaynaklarında mevcut. **Eksik:** app katmanında (vision_service) karşılığı yalnız
`production_license_blockers()` RAPOR ediyor — "rapor eder ama çalışma zamanında engellemez"
(missing_data_and_blockers.md L0 notu). Çalışma zamanı kapısı eklenmeli.

## Örüntü 3 — Kimlik = SHA-256, dosya adı değil

**Mantık:** Dosya adları/stem'ler yalan söyleyebilir (uzantı, büyük-küçük harf, kopya). Tek
gerçek kimlik içerik hash'idir: kilitli havuz kesişimi, checkpoint doğrulaması, veri kopyası
tespiti — hepsi hash ile.

**Vaka:** Bugün: (a) 3 v3 checkpoint indirilip SHA-256 manifest ile birebir karşılaştırıldı —
3/3 PASS; (b) kilit v2 dosyasının kendisi hash'lendi (9620b081…) = manifest `v2_sha256`;
(c) tufts-v2 checkpoint (4203da31…) manifest ile eşleşti; (d) train manifestleri ∩ kilit=0
repo tarafında YENİDEN koşuldu (audit 5× LEAKAGE_FREE). Örüntü-1'deki stem/uzantı hatası da
tam bu disiplinin ihlal edilmesinin sonucuydu.

**Sistemde var mı:** `scripts/manifest_leakage_audit.py` + `kaggle_lockedpool_eval_v1_artifacts_sha256.json`
konvansiyonu köklü. **Eksik:** iyi durumda; korunmalı.

## Örüntü 4 — İddia edileni asla güvenme; yeniden hesapla

**Mantık:** Bir manifest, bir yorum, bir "COMPLETE" durumu — hepsi iddia. Kanıt: kaynağı indir,
lokalde yeniden hesapla, sonra yaz. (Bu, önceki turda guard 1'de 9 hatalı elle-yazılmış SHA'yı
gerçek hesapla düzelten otomatik eşlemeyi de doğurdu: elle yazma, makineyle doğrula.)

**Vaka:** Kernel status "COMPLETE" iddiası → çıktı API'sinden dosyaları indirdim, SHA'ları
lokalde yeniden hesapladım; elle yazdığım dokümandaki 9 sha değeri yanlış çıktı, script ile
düzenlenebilir — "doküman = hesap sonucu, hafıza değil" kuralı otomatik düzeltme scriptiyle
uygulandı.

**Sistemde var mı:** `kaggle_*_artifacts_sha256.json` dosyaları bu disiplini taşıyor;
`scripts/compute_artifact_shas.py` tarzı "üretici script" yaklaşımı repoya kalıcı olmalı.
**Eksik:** artefakt sha json'ları elle yazılırsa tekrar risk doğar; üretici script repo'da
olmalı (bugün scripts/'a eklendi).

## Örüntü 5 — Karar kuralı sabittir; kuralı düşürmek yok, sadece veriyi/artıyı büyütmek var

**Mantık:** "TP>=13, TN>=13, loc>=0.80, conf 0.5, IoU 0.3" bir sözleşmedir. Model geçemediyse
cevap "kuralı düşür" değil "TRAIN"dir (devam: daha çok/better veri, daha iyi eğitim). Geçemedi
diye kural yumuşatmak = sahte başarı üretmek.

**Vaka:** eval-v3: PAI yeni model TP 2→4 (gerçek ama yetersiz) → dürüst `decision: TRAIN`;
Tufts 3 hedef 0/15 → TRAIN. #287'ye "başarı" değil, ölçülmüş dürüst kuyruk yazıldı.

**Sistemde var mı:** eval kernelinde karar kuralı gömülü + "guard düşürmek YASAK" yorumları
her yerde. **İyi durumda.**

## Örüntü 6 — DATA_INSUFFICIENT: metriği yoksa YOKTUR, sessizce atlanmaz

**Mantık:** Yetersiz veriyle sınıf için metrik iddiası üretme; ama "yok" diye de gizleme —
DATA_INSUFFICIENT diye AÇIKÇA yaz, kapatmak için gereken kaynak boyutunu belirt.

**Vaka:** Track A'da TOOTH_FRACTURE 5, ROOT_RESORPTION 3, CYST 4, BONE_DEFECT 1 kutu →
bu sınıflar tabloda "iddia" değil "DATA_INSUFFICIENT" etiketiyle duruyor; hangi kaynak
kaç görüntü gerekir listesi missing_data_and_blockers.md'de.

**Sistemde var mı:** missing_data_and_blockers.md + sonuç raporlarındaki dürüst kapsam
bölümleri. **İyi durumda.**

## Örüntü 7 — Ezber vs mantık: OOD (çapraz kurum) bölmesi olmadan başarının anlamı yok

**Mantık:** In-source val iyi + OOD kötü = ezber. Model öğrendi mi, ezberledi mi sorusu
aynı veri seti içinde yanıtlanamaz; farklı kurumdan veri gerekir.

**Vaka:** PAI modeli in-source val case recall 230/392=0.587; apico_715 (başka kurum) OOD
38/68=0.559 → çöküş YOK → ezber imzası yok; loc 0.0 zayıflığı "close-up eğitim ↔ pano test"
farkı olarak dürüstçe not edildi.

**Sistemde var mı:** eval-v3/v4 OOD bölümü + "OOD çöküşü = ezber" yorumu gömülü.
**İyi durumda; her yeni model için OOD bölümü zorunlu kılınmalı.**

## Örüntü 8 — Yavaş boru hattına karşı hedefli erişim: tam indirme yerine sorgula-filtrele-indir

**Mantık:** Binlerce dosyalı bir çıktıyı sırayla indirmek zaman aşımına ölür. API'yi sayfala,
yalnız istenen dosyaların imzalı URL'sini al, onları indir; log uç durumlarını (geçersiz URL,
yanlış bulanık eşleşme) düzgün işle.

**Vaka:** `kaggle kernels output` 300-600 sn'de öldü → kernels/output API sayfalaması +
SADECE manifest/checkpoint/results/args indiren script; 5 dk'da 6 kanıt dosyası.
İki gerçek hata yakalandı: (a) `log` alanı URL değilmiş (InvalidSchema) → atla; (b) bulanık
yol eşleşmesi yanlış dosyaya map'ledi → "yol farkı" yazdırıp kesin eşleşme yap.

**Sistemde var mı:** scripts/ altında indirme yardımcıları her seferinde yeniden yazılıyor.
**Eksik:** scripts/kernel_output_fetch.py kalıcı yardımcı olmalı (sayfala + hedef listesi indir).

## Örüntü 9 — Kimlik bilgisi hijyeni: yaz-kullan-SİL, log'a asla

**Mantık:** Token/PAT geçicidir: /tmp'ye yaz, 600 yetkiyle kullan (askpass/env), iş bitince sil;
çıktılarda asla yansıtma.

**Vaka:** PAT → /tmp/pat (chmod 600) → GIT_ASKPASS=/tmp/askpass.sh ile push → push sonrası
`rm -f /tmp/pat`; REST yorumunda Bearer header kullan, cevabı (201) logla, tokenı loglama.
Not: PAT bu sohbette düz metin geçtiği için görev sonunda ROTASYON önerisi kullanıcıya iletildi.

**Sistemde var mı:** Örüntü operatör disiplininde; repoda token depolamıyor (doğru).
**Eksik:** push yapan scriptlerde askpass kalıcılaşmalı; ayrıca PAT rotasyonu kuyruğa alınmalı.

## Örüntü 10 — Tamamlanan işi tekrar koşurma; paralel kuyruk disiplini

**Mantık:** Aynı iş iki kez koşmaz: P hattı eval-v3'te yayınlandıysa eval-v4 yalnız T'yi
ölçer; kaynak ararken katalogda VAR OLAN kaynak için arama yapmak değil, EKSİK sınıflar için
arama yap.

**Vaka:** eval-v4 build scripti: "v4 yalnızca DÜZELTİLMİŞ T modelini değerlendirir (P eval-v3
v1'de yayımlandı — tekrar koşulmaz)"; veri aramasında 66 kaynaklı katalogdaki sinyallere
bakıp yalnız boşlukları (peri-implant, TMJ pano) hedefledim; vzrad2-v6 keşfi "yeni mı" diye
değil "kataloğun hangi sınıf boşluğunu doldurur mu" diye değerlendirildi (Mandibular Canal,
Retained root CC BY 4.0 ile).

**Sistemde var mı:** Konvansyon launch/sonuç dosyalarında yazılı; otomatik kuyruk yok.
**Eksik:** "bu iş daha önce koşulmuş mu" kontrolü manuel; ileride koşu kayıt defteri
(kaggle_run_history_report.json var!) otomatik sorgulanmalı.

---

## Sistem karşılaştırma özeti (hızlı tespit tablosu)

| # | Örüntü | Sistemde var mı | Nerede / Eksik |
|---|---|---|---|
| 1 | Sessiz düşüş avcılığı | KISMEN | tufts_v2 kernelde var; diğer hatlarda per-class==0 guard yok |
| 2 | Fail-closed guard | EVET (eğitim/eval) | app katmanında çalışma zamanı kapısı yok (yalnız rapor) |
| 3 | Hash kimlik | EVET | manifest_leakage_audit + artefakt sha konvansiyonu |
| 4 | Yeniden hesapla | EVET (konvansiyon) | üretici scriptler scripts/ altında kalıcı olmalı |
| 5 | Karar kuralı sabit | EVET | eval kernelinde karar kuralı gömülü |
| 6 | DATA_INSUFFICIENT dürüstlük | EVET | rapor + blocker dosyaları |
| 7 | OOD/ezber ölçümü | EVET | eval-v3/v4 OOD bölümü |
| 8 | Hedefli indirme | KISMEN | kalıcı scripts/kernel_output_fetch.py eksik |
| 9 | Kimlik hijyeni | KISMEN | operatör disiplini; PAT rotasyonu bekliyor |
| 10 | Tekrar koşurma yasağı | KISMEN | koşu geçmişi dosyası var, otomatik kontrol yok |

**Sonuç:** Sistem 10 örüntünün 7'sinde benimle AYNI mantığı uyguluyor (3,4,5,6,7 + kısmen 1,2);
en kritik üç boşluk: (1) per-class boşluk guard'ının tüm eğitim hatlarına genellenmesi,
(2) app katmanında lisans fail-closed kapısı, (8/9/10) operatör yardımcılarının repoda
kalıcı araçlara dönüşmesi. Bu üçü bir sonraki turun somut iş listesidir.
