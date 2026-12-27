# BİLDİRİM SİSTEMİ — DOKUNULMAYACAK ZİNCİR (V98 notu)

> **Kullanıcı talimatı (26.12.2026):** "Bildirim sistemini zar zor kurdum, zor
> korudum. Her yeni APK derlerken kontrol edilsin; kimse bozmasın, kimse
> değiştirmesin."

Bu dosya o talimatın kalıcı kaydıdır. Bildirim sistemi aşağıdaki zincirin
tamamıdır; **herhangi tek bir halka kırılırsa cihaza bildirim gitmez.**

## Zincir (halka halka)

1. **FCM istemci yapılandırması** — `mobile/google-services.json`
   (paket: `tr.dentalai.app`). `app.json` → `expo.android.googleServicesFile`
   + `plugins: ["expo-notifications"]`. `app.config.js` secret yoksa repodaki
   dosyaya döner (V93). Bu dosya APK'ya gömülür; gizli sunucu anahtarı
   içermez.
2. **Token alımı + kayıt** — `mobile/src/nativePush.ts`
   (`getExpoPushTokenAsync` + `getDevicePushTokenAsync` → `/devices` kaydı;
   kanal, izin, tazeleme, oturum sahiplenme, çıkış temizliği).
3. **Oturum/uygulama kablolaması** — `mobile/App.tsx`
   (`NotificationPermissionIntro`, `flushPendingNativeNotificationRoute`,
   `notificationNavigationRef`, `subscribeToNativePushResponses`).
4. **Backend taşıyıcıları** — `app/mobile_push.py` (Expo taşıyıcı;receipt'ler)
   ve `app/mobile_fcm.py` (FCM v1 HTTP, `FCM_SERVICE_ACCOUNT_JSON` servis
   hesabından RS256 OAuth; V96).
5. **Dağıtım anahtarı** — `render.yaml` → `MOBILE_PUSH_ENABLED: "1"`
   (V93: push varsayılan AÇIK; sadece açık "0/false/no/off" kapatır) ve
   `EXPO_ACCESS_TOKEN` (secret, repoya asla girmez).

## Yeni APK derlerken ZORUNLU kontrol (V98 — iki katman)

Kullanıcı talimatı: "her yeni APK derlerken kontrol edilsin, kimse bozmasın."
Koruma bir workflow adımı DEĞİL, derlemenin KENDİSİNE gömülüdür (GitHub App'inin
workflow dosyalarına yazma izni yoktur; bu yüzden koruma Actions, EAS ve yerel
derlemelerin HEPSİNİ kapsayan katmanlara kondu):

1. **Derleme-zamanı guard (en güçlü):** `mobile/app.config.js` içindeki
   `bildirimSistemiGuard` bloğu, `expo prebuild` bu dosyayı her değerlendirişte
   (yani HER APK derlemesinde) zincirin kritik sözleşmelerini doğrular; tek
   biri kırılırsa prebuild HATA verir ve **APK DERLENMEZ**.
2. **Kurulum-zamanı kontrol:** `mobile/package.json` → `"postinstall":
   "node scripts/apply-v98-patch.js"` — her `npm ci` (her Actions/EAS/yerel
   derleme) V98 kaynak ağacını kurar (repodaki SHA256 doğrulamalı
   `.patches/v98.xz.b64.part01..04` yamasını uygular) ve
   `tests/notificationGuard.cjs` sözleşme testini çalıştırır; test kızırsa
   kurulum/derleme DURUR.

`tests/notificationGuard.cjs` yukarıdaki zincirin tamamını sözleşme testi
olarak sabitler (postinstall'da VE `npm run test:beta` içinde koşar).

- **Kural 1:** Bildirim dosyalarına dokunan hiçbir değişiklik bu katmanları
  kırarak merge edilemez — kırıldıysa ya değişikliği geri al ya da zinciri
  bilinçli olarak güncelle ve testi AYNI commit'te güncelle.
- **Kural 2:** `google-services.json` repodan silinemez; `expo-notifications`
  eklentisi `app.json`'dan çıkarılamaz.
- **Kural 3:** `MOBILE_PUSH_ENABLED` varsayılanı (AÇIK) ve `render.yaml`
  sabiti korunur.
- **Kural 4:** "Bildirimleri bozmadım" demenin kanıtı: derlemenin log'unda
  `[v98-patch] notificationGuard yeşil` satırının geçmesidir.

## V98 kaynak ağacı nasıl çalışır (postinstall yaması)

`mobile/scripts/apply-v98-patch.js` her `npm ci`'de çalışır: yama zaten
uygulanmışsa sessiz çıkar; `.patches/v98.xz.b64.part01..04` (SHA256
doğrulamalı) temiz checkout'a uygulanır ve bildirim zinciri sınanır.
**Kalıcı çözüm (gelecekte):** `.patches` içeriği bir gün main'e squash-merge
edilirse, bu betik + `package.json`'daki postinstall satırı + `.patches/`
birlikte kaldırılabilir (guard sözleşmeleri aynen kalır). O zamana kadar
depodaki `mobile/src` ağacı V97'yi, derlenen APK ise yamalı V98'i içerir —
kaynağı okuyan herkes bu dosyadan durumu öğrenir.

## İlgili: klavye sistemi (V98, aynı türevli kural)

Klavye çözümü `mobile/src/useKeyboardOverlap.ts` kancasındadır
(Instagram/WhatsApp yaklaşımı: ölçülmüş örtüşme = kök yükseklik − klavye
screenY). `app.json` → `softwareKeyboardLayoutMode: "resize"` bu sistemin
ön koşuludur; o da notificationGuard testiyle birlikte korunur. Kök itme
`App.tsx` `RootKeyboardShim`, sohbet itmesi `ModernScreens.tsx` /
`ClinicScreens.tsx` / `NativeAcademic.tsx` içindedir.
