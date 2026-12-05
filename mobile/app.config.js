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
  // google-services.json kaynak denetimine girmez; derleme ortamı dosya yolunu
  // GOOGLE_SERVICES_JSON_PATH ile verir (CI iş akışı secret'tan üretir).
  // Dosya yoksa alan set edilmez: prebuild beklendiği gibi pluginsiz derler.
  const googleServicesPath = String(process.env.GOOGLE_SERVICES_JSON_PATH || "").trim();
  const android = { ...staticConfig.expo.android, ...(config.android || {}) };
  if (googleServicesPath) {
    android.googleServicesFile = googleServicesPath;
  }

  return { ...config, extra, android };
};
