const staticConfig = require("./app.json");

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
