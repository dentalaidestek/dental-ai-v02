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
