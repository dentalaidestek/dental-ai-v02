const staticConfig = require("./app.json");

// V98 — BİLDİRİM SİSTEMİ KORUMASI (kullanıcı talimatı: "bildirim sistemini zar
// zor kurdum; her yeni APK derlerken kontrol edilsin, kimse bozmasın/değiştir-
// mesin"). `expo prebuild` bu dosyayı HER APK derlemesinde değerlendirir
// (GitHub Actions, EAS, yerel — nerede derlenirse). Aşağıdaki guard bildirim
// zincirinin kritik sözleşmelerini doğrular; tek biri kırılırsa prebuild HATA
// verir ve APK DERLENMEZ — bozuk bildirimli APK sessizce üretilmez.
// Zincirin insan-okur notu: mobile/BILDIRIM_SISTEMI.md; test ikizi:
// mobile/tests/notificationGuard.cjs; sürüm kilidi: apply-v98 postinstall.
(function bildirimSistemiGuard() {
  const fs = require("fs");
  const read = (p) => { try { return fs.readFileSync(p, "utf8"); } catch { return ""; } };
  const check = (name, ok) => { if (!ok) throw new Error(
    "BILDIRIM SISTEMI GUARD (V98) — bildirim zinciri bozuk, APK DERLENMEZ: " + name +
    " | Kural listesi: mobile/BILDIRIM_SISTEMI.md"
  ); };
  let appJson = {};
  try { appJson = JSON.parse(read("app.json") || "{}"); } catch {}
  const expo = appJson.expo || {};
  check("app.json: expo-notifications eklentisi", Array.isArray(expo.plugins) && expo.plugins.includes("expo-notifications"));
  check("app.json: tr.dentalai.app paket adı", expo.android && expo.android.package === "tr.dentalai.app");
  check("app.json: googleServicesFile bağlı", expo.android && expo.android.googleServicesFile === "./google-services.json");
  check("app.json: klavye düzeni resize (V98 klavye sözleşmesi)", expo.android && expo.android.softwareKeyboardLayoutMode === "resize");
  check("google-services.json: tr.dentalai.app istemci kaydı", read("google-services.json").includes("tr.dentalai.app"));
  const nativePush = read("src/nativePush.ts");
  check("nativePush.ts: Expo token + ham FCM token + kanal + kayıt yaşam döngüsü",
    nativePush.includes("getExpoPushTokenAsync") && nativePush.includes("getDevicePushTokenAsync") &&
    nativePush.includes("setNotificationChannelAsync") && nativePush.includes("claimNativePushDeviceForSession") &&
    nativePush.includes("unregisterNativePushForLogout") && nativePush.includes("subscribeToNativePushResponses"));
  check("pushToken.ts: Expo token biçim doğrulaması", read("src/pushToken.ts").includes("EXPO_PUSH_TOKEN_PATTERN"));
  const appTsx = read("App.tsx");
  check("App.tsx: bildirim akışı bağlı (nativePush importu + izin girişi + yönlendirme kuyruğu)",
    appTsx.includes("./src/nativePush") && appTsx.includes("NotificationPermissionIntro") &&
    appTsx.includes("flushPendingNativeNotificationRoute"));
  check("app/mobile_push.py: push varsayılan AÇIK (V93 kilidi)", read("../app/mobile_push.py").includes('not in {"0", "false", "no", "off"}'));
  check("app/mobile_fcm.py: FCM v1 taşıyıcısı (V96)", read("../app/mobile_fcm.py").includes("projects/{project_id}/messages:send"));
  check("render.yaml: MOBILE_PUSH_ENABLED=\"1\" sabiti (V93)", /MOBILE_PUSH_ENABLED[\s\S]{0,120}value:\s*"1"/.test(read("../render.yaml")));
  check("BILDIRIM_SISTEMI.md: kalıcı sistem notu", read("BILDIRIM_SISTEMI.md").length > 0);
})();

module.exports = ({ config }) => {
  const projectId = String(process.env.EXPO_PUBLIC_EAS_PROJECT_ID || "").trim();
  const currentExtra = config.extra || staticConfig.expo.extra || {};
  const extra = { ...currentExtra };

  // The EAS project ID is public routing metadata, not a credential. Keep it
  // out of source control and inject it only in a configured build environment.
  if (projectId) {
    extra.eas = { ...(currentExtra.eas || {}), projectId };
  }

  // Android push (FCM) token alımı için Firebase yapılandırması gerekir.
  // google-services.json öncelikle CI secret'ından üretilir (GOOGLE_SERVICES_JSON_PATH
  // ile yol verilir); secret yoksa V93'ten itibaren repodaki mobile/google-services.json
  // kullanılır (istemci yapılandırması — APK'ya zaten gömülür, gizli sunucu anahtarı
  // içermez). Dosya da yoksa alan set edilmez: prebuild beklendiği gibi pluginsiz derler.
  let googleServicesPath = String(process.env.GOOGLE_SERVICES_JSON_PATH || "").trim();
  if (!googleServicesPath) {
    try {
      if (require("fs").existsSync("google-services.json")) {
        googleServicesPath = "google-services.json";
      }
    } catch {}
  }
  const android = { ...staticConfig.expo.android, ...(config.android || {}) };
  if (googleServicesPath) {
    android.googleServicesFile = googleServicesPath;
  }

  return { ...config, extra, android };
};
