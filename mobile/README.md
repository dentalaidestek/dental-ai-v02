# Dental AI Android / iOS native beta

React Native + Expo + TypeScript; no WebView. Uses the existing mobile API,
session records, patient data, analysis jobs and social/moderation tables.
AI providers and model routing are unchanged.

## Develop and verify

```sh
cd mobile
npm ci
npm test
npx expo start
npx expo export --platform android --platform ios
```

Tabs: Ana Sayfa, Dental Akış, AI Analiz, Hastalar, Profil. Program, academic
questions, consultation/messages and notifications remain available through the
home/profile stacks. Native voice and academic document upload are not implemented.

## Internal Android APK

```sh
npx expo prebuild --platform android --no-install
cd android
./gradlew assembleRelease -PreactNativeArchitectures=arm64-v8a --no-daemon --max-workers=2
```

This embeds JS and uses the generated development signing key, for internal
testing only. CI uploads the APK as `dental-ai-beta-arm64`. It targets ARM64
phones; do not distribute it as a production store-signed app.

The new native Dental Akış authorization and expert-photo endpoint require
the backend changes in the same PR. Until the backend is approved and deployed,
the existing production social API rejects the app's Bearer requests. Main and
production were not changed by this work.

## EAS and stores

```sh
eas build --platform android --profile preview
eas build --platform android --profile production
eas build --platform ios --profile simulator
eas build --platform ios --profile production
```

EAS project association and store signing credentials must come from the owner's
accounts. No invented project UUID or credential is checked in. iOS Metro export
does not produce a signed IPA or prove TestFlight/device compatibility.

See [audit](../docs/mobile-beta-2026-11-10.md) and
[release gates](../docs/mobile-store-readiness-2026-11-10.md) for tested scope,
deferred features, device acceptance and health/privacy obligations.

## Beta derleme notları

- **V14 (versionCode 14, dal: fix/mobile-ai-flows-20261128)** — Hasta profilindeki destek girişi eski haline alındı; kaldırma işlemi kullanıcı talebi olmadan yapılmıştı ve "kullanıcı talebi" nitelemesi düzeltildi. Yasal destek metinleri (mobil + web) bu akışa geri döndü; bundle tazelik kapısı 'Destek Talebi Oluştur' stringini yeniden dayatır.
- **V13 (versionCode 13, dal: fix/mobile-ai-flows-20261128)** — Foto Fikir motor uyarısı "sunucuda hazır değil / anahtar eksik" teknik terimlerinden arındırıldı (kullanıcı diline çekildi); bundle tazelik kontrolüne iki yasak terim eklendi; render.yaml'de ANTHROPIC_API_KEY beyan edildi (Foto Fikir fikir motorunun Render panelinde görünür olması için).

- **V10 (versionCode 10, dal: fix/mobile-ai-flows-20261128)** — Ekranlara JSX metni
  olarak karışan `de333bef (...)` açıklama satırları kaldırıldı; Görüntü Değerlendirmesi'
  nde seçili bulgu arka plan yenilemelerinde korunuyor ve görüntü boyutu `Image.onLoad`
  vermediğinde `Image.getSizeWithHeaders` yedeğiyle bulgu kutuları çiziliyor; Akademik
  çalışma geçmişi 100+ kaynaklı kayıtlarda da listeleniyor (kaynaklar 100'e kırpılır);
  Foto Fikir'de Marka Kiti bölümü tamamen kaldırıldı, açılış hatasında "Tekrar dene"
  artık bootstrap'ı yeniden çağırıyor. Tam paket 1234/1234 test yeşil.
- **V9 (versionCode 9, 8119dcc8)** — Akademik AI web-parite arayüzü, Hermes tarih
  ayrıştırma kök çözümü, bildirim izni girişte otomatik, google-services.json
  secret kablosu.
