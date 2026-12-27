# BİLDİRİM SİSTEMİ — DOKUNULMAYACAK ZİNCİR (V99 notu)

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

## Yeni APK derlerken ZORUNLU kontrol (V99 — iki katman)

Kullanıcı talimatı: "her yeni APK derlerken kontrol edilsin, kimse bozmasın."
Koruma bir workflow adımı DEĞİL, derlemenin KENDİSİNE gömülüdür (GitHub App'inin
workflow dosyalarına yazma izni yoktur; bu yüzden koruma Actions, EAS ve yerel
derlemelerin HEPSİNİ kapsayan katmanlara kondu):

1. **Derleme-zamanı guard (en güçlü):** `mobile/app.config.js` içindeki
   `bildirimSistemiGuard` bloğu, `expo prebuild` bu dosyayı her değerlendirişte
   (yani HER APK derlemesinde) zincirin kritik sözleşmelerini doğrular; tek
   biri kırılırsa prebuild HATA verir ve **APK DERLENMEZ**.
2. **Kurulum-zamanı kontrol:** `mobile/package.json` → `"postinstall":
   "node tests/notificationGuard.cjs"` — her `npm ci` (her Actions/EAS/yerel
   derleme) bildirim zinciri sözleşme testini DOĞRUDAN çalıştırır; test kızırsa
   kurulum/derleme DURUR. (V98'de kaynak ağacı `.patches` yamasından kuruluyordu;
   V99'dan itibaren kaynak AGAÇTADIR — yama yükleyicisi ve `.patches/`
   kaldırıldı, postinstall artık yalnızca zinciri sınar.)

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
  `notificationGuard` testlerinin yeşil geçmesidir.

## V99 ek: canlı doğrulama (kullanıcı talimatının işletme ayağı)

- **Yönetim Merkezi → "Bildirim Zinciri (cihaz push)"** paneli zincirin her
  halkasını CANLI gösterir (FCM servis hesabı durumu + env adı, MOBILE_PUSH_ENABLED,
  EXPO_ACCESS_TOKEN, kayıtlı cihazlar + ham FCM anahtarı var mı, son teslimler
  taşıyıcı/durum/hata ile). **"Uçtan Uca Test"** butonu gerçek üretim yoluyla
  (rezervasyon → taşıyıcı → teslim defteri) yöneticinin kendi cihazlarına test
  bildirimi gönderir ve sonucu satır satır basar. Hangi halka kırıksa panel
  kırmızı gösterir — görünmez hata kalmaz.
- **V99 kök onarım:** cihaz yeniden kaydolurken ham FCM anahtarı
  GETİREMEDİYSE (geçici Firebase başlatma hatası vb.) önceki anahtar ARTIK
  SİLİNMEZ (`app/mobile_api.py` — aynı kurulumdan anahtar taşınır; farklı
  kurulumdan asla devralınmaz). V97→V98 geçişinde bildirimlerin ölüm
  mekanizması buydu: anahtarsız yeniden kayıt kayıtlı anahtarı silip Android'i
  ölü Expo taşıyıcısına düşürüyordu.
- **DAĞITIM TUZAĞI (27.12.2026 dersi):** Render hesabı FREE plandadır —
  aylık derleme dakikası kotası TÜKENDİĞİNDE her push'un build'u her iki
  serviste de ANINDA `build_failed` olur (kodla ilgisi yok; eski commit bile
  düşer) ve backend değişiklikleri CANLIYA GİTMEZ. Canlı servis çalışmaya
  devam eder. Çözüm: Render panelinden kotayı/plânı kontrol edip manuel
  deploy tetiklemek. "Backend'e gitti" varsayımı DEĞİL — deploy'un "live"
  durumu panelle DOĞRULANMALI.

## İlgili: klavye sistemi (V99, aynı türevli kural)

Klavye çözümü `mobile/src/useKeyboardOverlap.ts` kancasındadır (V99: kökün
MUTLAK pencere alt kenarı `measureInWindow` ile ölçülür; örtüşme = kök alt
kenarı − klavye screenY — V98'in koordinat-uzayı karışıklığı [SafeAreaView üst
paylı iç yükseklik ↔ mutlak screenY] kapandı; sohbetler ayrıca nav bottom
inset nefes payı alır). `app.json` → `softwareKeyboardLayoutMode: "resize"`
bu sistemin ön koşuludur; o da notificationGuard testiyle birlikte korunur.
Kök itme `App.tsx` `RootKeyboardShim`, sohbet itmesi `ModernScreens.tsx` /
`ClinicScreens.tsx` / `NativeAcademic.tsx` içindedir.
