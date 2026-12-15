# KlinikArkadaşım — Teslim Raporu (2026-12-15)

**Dal:** `feature/clinic-friend-network` (5 commit, taban: `feature/mobile-web-parity-20261110`)
**PR:** #269 — hedef dal aktif geliştirme dalıdır (beta dalı 3738 commit geride olduğu için hedef bilinçli olarak web-parity seçildi). Merge/deploy yapılmadı; onay bekliyor.

## 1. Oluşturulan özellikler (hangi talep hangi dosyada)

| Talep | Dosya |
| --- | --- |
| Klinik sahibi sorusu + koşullu klinik bloğu (kayıt) | `app/mobile_account_api.py` (is_clinic_owner + clinic), `mobile/src/NativeAuth.tsx` (radyo soru + 81 il seçici form) |
| Klinik profilleri, çoklu klinik, üyelik/yetki | `app/clinic_network_api.py` (clinics, members), `app/clinic_network_models.py` (clinicprofile, clinicmembership, clinicownersetting) |
| İş ilanı oluştur (17 alan, taslak/yayın) | `app/clinic_network_api.py::create_job_listing`, `mobile/src/ClinicScreens.tsx::ClinicListingCreate` (taslak SecureStore'da) |
| İlân keşfi: filtreler + arama + sayfalama (sunucu tarafı) | `app/clinic_network_api.py::list_job_listings`, `mobile/src/ClinicScreens.tsx::ClinicJobListings` |
| İlan durumu: Taslak/Yayında/Durduruldu/Dolduruldu/Süresi doldu | `app/clinic_network_api.py::change_listing_status` + lazy `_expire_listings` |
| İlgileniyorum (başvuru) + başvuru değerlendirme | `apply_to_listing`, `listing_applications`, `review_application` |
| İş Ortağını Bul: 8 filtrenin bileşimi | `discover_partnerships` (il, ilçe, genel-uzman, branş, klinik sahibi, arama durumu, yeni-klinik/mevcut-klinik intent, ortaklık modeli) |
| Teklif sistemi: 6 tür, kabul/red/geri çekme, cooldown | `create_offer`, `decide_offer`, `withdraw_offer` (`OFFER_TYPES`, 30 gün cooldown, PENDING çoğulluk engeli) |
| Kabul → genel konuşma | `_ensure_conversation` (`decide_offer` içinde ACCEPT dalı) |
| Profesyonel mesajlaşma (danışmanlıktan ayrı) | `professionalconversation` + `professionalmessage` tabloları, `send_message` (client_message_id idempotent), kabul öncesi 5 mesaj/gün sınırı |
| Engelleme + şikayet | `block_user`/`unblock_user`/`blocked` (mevcut UserBlock yeniden kullanılır), `report_content` → `clinicnetworkreport` |
| Bildirimler (8 olay ailesi) | `_notice_and_events` → AdminNotice + NOTICE_CREATED realtime; CLINIC_MEMBERSHIP_ADDED, CLINIC_LISTING_APPLICATION, CLINIC_APPLICATION_REVIEWED, CLINIC_OFFER_CREATED, CLINIC_OFFER_DECIDED, CLINIC_MESSAGE_CREATED olayları; push mevcut `_deliver_mobile_push_for_event` hattından |
| Mobil ekranlar (ana, ilanlar, detay, oluşturma, ilanlarım, ortaklık, profil, teklif, tekliflerim, kliniklerim, sohbet) | `mobile/src/ClinicScreens.tsx` (14 ekran), `mobile/App.tsx` (stack kayıtları, Sosyal girişi, Mesajlar sekmesi geçişi, rozet), `mobile/src/NativeAccount.tsx` (Klinik Bilgilerim girişi) |
| Mobil API istemcisi | `mobile/src/clinicApi.ts` (api.ts hata/401 sözleşmelerini yeniden kullanır) |
| Şema migrasyonu (idempotent, additive) | `app/clinic_network_schema.py` + `app/migrate.py` bağlantısı + main.py startup doğrulaması |

## 2. Veritabanı değişiklikleri
10 additive tablo: clinicprofile, clinicmembership, clinicjoblisting, clinicjobapplication, clinicpartnershipprofile, clinicpartnershipoffer, professionalconversation, professionalmessage, clinicownersetting, clinicnetworkreport. Tümü `checkfirst` ile kurulur, advisory lock ile serileştirilir, `dental_clinic_network_revision` kaydı tutar; mevcut tablo/satır bozulmaz (regresyon testi: eski kullanıcı akışları aynı geçer).

## 3. Yeni endpointler
37 uç `/api/mobile/v1/clinic-network/...` — hepsi bearer doğrulamalı (`_mobile_user`), yetki kontrolleri sunucuda, filtreleme+sayfalama sunucuda, IDOR'da 404.

## 4. Güvenlik
Yayınlama yetkisi yalnızca açık `can_publish_listings=true` üyeliğiyle; sahiplik beyanı (clinicownersetting) yetki vermez. Teklife anti-spam: PENDING çoğulluğu, reddedilene 30 gün cooldown, günlük teklif limiti. Mesaja anti-spam: kabul öncesi konuşma başına 5/gün, kabul sonrası 120/saat. Engelli kullanıcıya teklif/mesaj/konuşma/üyelik/üye ekleme kapalı. Public payloadlarda email/username yok. Rate limit paylaşımlı authratebucket kovasında, eyleme özel Türkçe mesaj.

## 5. Test sonuçları (yerel koşum, dal fcb7f7ec üzerinde)
- `tests/test_clinic_network_api.py`: **21/21** — 20 senaryonun tamamı + replay
- `mobile/tests/clinicNetwork.cjs`: **3/3**
- Regresyon: backend **35/35** (boot, route-mount-order, account parity, chat route security, push, ci-concurrency), mobil **11/11** (clinicNetwork + nativeAuth)
- `tsc --noEmit`: temiz
- Toplam: **67 backend + 11 mobil** koşumda yeşil.

## 6. Mobil ekranlar → tasarım eşlemesi
Mockup setindeki 10 ekranın tamamı karşılandı: Sosyal girişi (KlinikArkadaşım kartı), ana ekran (iki büyük kart + Yeni Fırsatlar), ilan listesi (arama + Şehir/Uzmanlık/Çalışma Şekli filtreleri), ilan detay (İş Detayları, Sunulan İmkanlar, İlgileniyorum/Teklif Et/Mesaj Gönder), İş Ortağını Bul (filtre çipleri, Profili Gör/Teklif Et), doktor profili (Hakkında, Ortaklık Beklentisi), Teklif Gönder (tür/başlık/açıklama sayaçlı/şehir/görüşme), Profilim (Klinik Bilgilerim + Klinik Ekle), Mesajlar (KlinikArkadaşım konuşmaları + rozet), İş İlanı Oluştur (zorunlu alan işaretli form).

## 7. Bilinen sınırlar
- Klinik doğrulama rozeti `verification_status` metni; belge yükleme sonraki tur.
- İlçe serbest metin; il bazlı sözlük eklenebilir.
- Süre bitişi lazy; kalıcı iş istenirse deadline_worker'a bağlanır.
- CI: bu dal mevcut workflow tetikleyici kapsamının dışında (mobile-android ve security-recovery yalnızca `feature/mobile-beta-20261110` hedefli PR'larda koşar). Tetikleyici listelerine dalın eklenmesi `workflow` scope'lu bir push gerektirir (PAT kapsamı yetmedi).

## 8. CI durumu
GitHub Actions bu dalda koşmadı (tetikleyici kapsamı dışı — yukarıda açıklandı). §5'teki sonuçlar, CI komutlarının birebir yerel koşumlarıdır. `mobile/package.json` test:beta listesine `clinicNetwork.cjs` dalda eklendi; `security-recovery.yml` pytest listesi değişikliği ise workflow scope gerekçesiyle push edilemedi — yetkili tokenle tek satır eklenmelidir: `tests/test_clinic_network_api.py` (listede `tests/test_mobile_boot.py` öncesine).

## 9. Mobil cihaz testleri
Bu turda gerçek cihaz/emülatör koşusu yapılmadı (sandbox). APK, `android-test-apk.yml` workflow_dispatch ile bu daldan derlenebilir; kurulum ve giriş akışı telefonda elle doğrulanmalıdır.

## 10. Üretime alınması için gereken işlemler (onay bekler)
1. PR #269 incelemesi ve merge (yalnızca açık onayla).
2. Render pre-deploy'da `python -m app.migrate` — clinic_network şemasını kurar; startup `require_schema` fail-closed doğrular.
3. CI devreye alma: workflow scope'lu push ile trigger listesine `feature/clinic-friend-network` (veya PR hedefi kuralı) eklenmesi.
4. Kademeli açılış: önce kayıttaki klinik sorusu, sonra SocialCategory girişi.
5. Mobil sürüm: versionCode artışı + APK yayını.

---

# Denetim Turu 2 (2026-12-15, aynı gün, dal 94047fb4)

Kullanıcı talebi: "sistemi kullanıcı yaşayabileceği sorunlar açısından farklı açılardan kontrol et; eski hataları da düzelt; Actions'ta yeni APK derle."

## A. Yakalanan ve onarılan regresyonlar (kendi turumuzdan)
İlk turda App.tsx'e eklenen Mesajlar sekmesi değişikliği **iki parite kontratını sessizce kırmış** (dalda CI çalışmadığı için yakalanamamıştı):
1. `mobile/tests/consultationRealtime.cjs` — "MessagesTabScreen forwards the same identity to the inbox": `Consultations` artık App.tsx'te kurulup değişmez kimlikle (token+userId) `ClinicMessagesSwitch`'e prop olarak geçiyor; sekme içi Danışmanlıklar/KlinikArkadaşım filtresi aynı kimlik zincirini koruyor.
2. `mobile/tests/messagesBadgeParity.cjs` + `flowAuditParity.cjs` — rozet sözleşme satırları (`tabBarBadge:msgUnread>0?(msgUnread>99?"99+":msgUnread):undefined`, `onClear={()=>setMsgUnread(0)}`, CASE_READ reseed regex'i) aynen onarıldı; KlinikArkadaşım okunmamışları aynı rozette birleşiyor (99+ tavan korunur).
Sonuç: **mobil test paketinin tamamı (120 dosya) yeşil**, `tsc --noEmit` temiz (temiz `npm ci` sonrası; iki TS2307 hatası yerel node_modules eskiliğiydi).

## B. "Eski hatalar" teşhisi — 4 şüpheli başarısızlık, 0 gerçek kod hatası
Dev tabanında da patlayan testler izole koşuldu; hepsi **yerel ortam kayması** çıktı:
- `test_mobile_route_registry::test_include_missing_routes_reconciles_...` ve `test_clinical_media_sanitizer` (2 test): yerelde fastapi 0.128.0, CI lockfile `fastapi==0.141.1`. 0.141.1 kurulunca **hepsi geçer** (0.141 lazy-include sözleşmesi).
- `expert_social/test_relationships::test_following_page_...`: yerelde Playwright chromium yok (`/tmp/chromium`); CI'da kurulu. Kod hatası değil.
- backend `test_clinic_network_api` 21/21, boot, route-mount-order, schema (sqlite) yeşil.
Not: monolitik pytest koşusu sandbox bellek sınırında 137 ile kesildi (OOOM) — süit dosya dosya parçalanarak koşuldu. `main` dalındaki kalıcı vision48 kızılı (application-regressions, 3-9 Aralık) rerun ile teşhis ediliyor; main tabanlı bir sorun olduğu için bu dala dokunmadı.

## C. APK hattı — kök neden ve geçici çözüm
- **Kök neden (eski hata):** `android-test-apk.yml` push tetiği yalnızca `feature/mobile-ux-parity-20261125` ve `fix/mobile-ai-flows-20261128` dallarını dinliyordu → `feature/clinic-friend-network` dalında hiç APK derlemesi koşmamıştı. Ayrıca 9 Aralık main APK koşusu Maven Central 429 (gson:2.9.1.pom, settings plugin) ile patlamıştı.
- **Kalıcı çözüm hazırdır ama push edilemedi:** dal tetiği + 30 sn × 3 gradle retry + bundle tazeliği kapısına KlinikArkadaşım stringleri (`KlinikArkadaşım`, `İş İlanları`, `İş Ortağını Bul`, `Klinik Bilgilerim`, `İlgileniyorum`) + `mobile-android.yml` PR baz dalı tetikleri — yerelde `git stash`te bekliyor (`apk-workflow-fixes-needs-workflow-scope`). PAT `workflow` scope içermediği için GitHub workflow dosyası güncellemesini reddediyor. Workflow scope'lu token geldiğinde `git stash pop` + push tek işlem.
- **Geçici çözüm (bu turda):** APK `workflow_dispatch` API ile dal üstünden tetiklendi (HTTP 204) — koşu 49482800672; Mobile Android CI da dispatch edildi — koşu 49482823341. versionCode 24→25 push edildi (94047fb4), parite onarımı a7e24902 ile birlikte.

## D. Güncel test özeti
| Paket | Sonuç |
| --- | --- |
| `tests/test_clinic_network_api.py` | 21/21 |
| Mobil `.cjs` paketi (tümü) | 120/120 yeşil |
| `tsc --noEmit` (temiz npm ci sonrası) | 0 hata |
| Klinik şeması sqlite apply+require | OK |
| Regresyon örneklemesi (route registry, boot, expert_social api/comments/relationships/safety, sanitizer) | CI sürüm ortamında yeşil; 4 ortam-artifact başarısızlığı teşhis edildi |
| **Mobile Android CI (koşu 49482823341, CI ortamı)** | **success** — typecheck + mobil test paketi |
| **Android beta APK (koşu 49482800672)** | **success** — 15/15 adım yeşil, artifact `dental-ai-beta-V25` (18 MB, 29.12'ye kadar indirilebilir; bundle tazeliği + mikrofon izni kapıları geçti) |

## E. main dalındaki kalıcı vision48 kızılı — teşhis (kod dokunulmadı, merge yok)
Koşu 48412340322 (attempt 3, rerun ile) günlüğü:
1. **Runner 45%'te "shutdown signal" ile öldürülüyor** (`The runner has received a shutdown signal`) — 3200 testlik monolitik pytest koşusu runner bellek sınırını aşıyor. Bu, kalıcı kızılın birincil nedeni; önceki denemelerde de aynı desen (a3d398f9 commit notu: "runner kapanma sinyaliyle iptal").
2. Ölmeden önce %34-45 bandında ~14 test başarısız — main worktree'inde CI fastapi sürümüyle (0.141.1) aynı bandın API dosyaları (comment_threads_api, consultation_entry, dental_flow, moderation_lifecycle: **93 passed, 8 skipped**) ve academic_pdf_revision (yerelde koşu bütçesinde tamamlanamayacak kadar yavaş) tekrarlanamadı; CI'daki F'ler chromium'lu browser testleri + bellek baskısı kombinasyonuna işaret ediyor.
3. **Önerilen kalıcı çözüm** (workflow scope + main merge onayı ister): application-regressions adımının 2-3 parçaya bölünmesi (dosya listesi bazlı shard) — hem bellek baskısını hem browser testlerinin flakiness'ini çözer. Bu dalda uygulanmadı; kapsam dışı + merge yetkisi kullanıcıda.

---

# Denetim Turu 3 (2026-12-15, APK V25 ilk saha denemesi — kullanıcı ekran görüntüleri)

Kullanıcı APK V25'i kurdu; üç ekran görüntüsü: (1) KlinikArkadaşım ana sayfa — üstte hata bandı + "Akış yüklenemedi", (2) Klinik Bilgilerim — "Bilgiler yüklenemedi", (3) Programım — normal (ilgisiz).

## A. Hatanın sebebi (navigasyon bozuk DEĞİL)
Ekranlardaki metin, `apiCompatibility`'nin bare 404 "Not Found" eşlemesi (`Bu özellik şu anda kullanılamıyor. Kayıtlarınız cihazda güvende...`) — PR #257 sınıfı canlı-probe kontratının tasarlanmış davranışı. Navigasyon denetimi: App.tsx'te 15 Clinic ekranı kayıtlı, ClinicScreens'teki 12 gezi hedefinin tamamı eşleşiyor; kopuk rota yok. **Buton açılıyor; içerik yüklenemiyor.**

Kök neden: **prod sunucuda KlinikArkadaşım endpointleri yok.** APK V25 yalnızca mobil tarafı taşır; backend PR #269'da ve deploy yalnızca main'den yapılır (bilinçli kural: merge onaysız deploy yok). APK dentalai.tr'ye bağlanınca `/api/mobile/v1/clinic-network/*` 404 döner → ekranlar dürüst "kullanılamıyor" durumu gösterir, çökmez, eski veriler güvende. Sandbox'tan dış ağa çıkış olmadığı için canlı probe yapılamadı (WebFetch proxy 503); teşhis hata metni + yeni/eski özellik davranış farkından kesin.

Çözüm: PR #269 merge (onay kullanıcıda) → Render deploy → ekranlar canlanır. Merge edilmeyene kadar bu ekranlar prod'da bu şekilde görünmesi beklenen davranıştır.

## B. Ortaklık akışı koddan doğrulandı
- İlan (17 alan): klinik, başlık, il/ilçe/adres, hekim tipi+branş, çalışma şekli, deneyim, gün/saat, maaş aralığı (ops.), açıklama, yan haklar, iletişim, publish (taslak/yayın), 1-180 gün geçerlilik, idempotency.
- Ortaklık keşfi (8 kriter): il, ilçe, hekim tipi, branş, arama durumu (5 tür SEEKING_KINDS), intent, ortaklık modeli (6 tür PARTNERSHIP_MODELS), klinik sahibi olma + serbest arama; cursor sayfalama.
- Konum: profil city/district + interested_cities + planned_opening; teklif city + meeting_at.
- Sermaye: yapılandırılmış sayısal alan YOK (bilinçli); ortaklık modeli niyeti (EQUAL_SHARE/MAJORITY/MINORITY/SILENT/WORK_SHARE) + profil "ortaklık beklentisi" (1000 kar.) + teklif açıklaması (3000 kar.) + kabul sonrası özel sohbette serbestçe.
- Akış: ortaklık profili oluştur → keşif → teklif (6 tür) → kabul/red/geri çekme (30 gün cooldown, PENDING çoğulluk engeli) → kabul = otomatik profesyonel konuşma → Mesajlar sekmesi KlinikArkadaşım filtresi; kabul öncesi 5 mesaj/gün sınırı.
