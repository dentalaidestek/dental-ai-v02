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

- **V18 (versionCode 18, dal: fix/mobile-ai-flows-20261128)** — Foto Fikir yeniden akışlandı ve Instagram Profili ayrı ekrana taşındı. Foto Fikir: fikirler artık seçilebilir kartlar (çoklu seçim), "Görsel Oluştur (N)" seçilen her fikir için tek `generate-image` çağrısında bir görsel üretir (throttle dostu: 60 sn'de 3 çağrı sınırına takılmaz); üretilen görselin sağ üstündeki Kaydet ikonu `expo-media-library` ile doğrudan galeriye kaydeder (izin verilmezse paylaş sayfası yedeği) + "Tümünü kaydet"; karusel yolu net etiketlendi ("Karusel (slaytlı gönderi)") ve seçilen slayt sayısı gerçekten sayıdır — backend (`foto_fikir_slides`) promptu "tam olarak N kart" dayatır, model eksik dönerse tek ek çağrıyla farkı tamamlar (test: hardening `test_slide_count_topped_up_to_requested`). Instagram Profili: yeni `NativeInstagramProfile.tsx` (Hesap planı: bio + öne çıkanlar + ilk 9 gönderi planı; Gönderi fikirleri: konu/boş gündem üretimi) — her çıktı `expo-clipboard` ile kopyalanır; Sosyal kategorisine "Instagram Profili" öğesi eklendi, Foto Fikir içinden de bağlantı satırı var. Yeni bağımlılıklar: expo-media-library, expo-clipboard (CI prebuild bağlar).
- **V17 (versionCode 17, dal: fix/mobile-ai-flows-20261128)** — Ana ekran dört ana kategoriye gruplandı (Klinik / Sosyal Diş Hekimliği / Diş Yapay Zekâsı / Uzmandan Destek Al): `feature/mobile-web-parity-20261110` dalındaki dört kategori işi (5683a48a…31bf0905) bu dala merge edildi. Alt kısımlar (istatistik kutuları, Yaklaşan Program, Son Hastalar, Son Analizler), karşılama alanı ve mevcut hasta arama korunur; tüm mevcut ekranlar olduğu gibi kalır. Klinik > Diş Şemaları `PatientsEntry` üzerinden `{screen:'ToothChartBrowser'}` ile mevcut diş şeması hasta seçim akışını açar (`initialRouteName` + remount key); Sosyal > Foto Fikir/Dental Akış, Diş Yapay Zekâsı > Akademik AI/Dental AI ve Uzmandan Destek Al mevcut ExpertDirectory akışına gider. Sesli Muayene kartı rol + `voice_exam_enabled` koşuluyla Klinik kategorisinde. Ara parity derlemesi (versionCode 16, eski taban) yalnızca deneme sürümüydü; V17 tüm işlerin birleşik hâli.
- **V15 (versionCode 15, dal: fix/mobile-ai-flows-20261128)** — Hasta profilindeki destek kartı tamamen kaldırıldı (commit d040129): kart kullanıcı talebi olmadan eklenmişti, eski görünümde kart yoktu; alan bundan böyle DONDURULDU, bir daha değiştirilmeyecek. Destek girişi yalnızca Destek Taleplerim ekranında (NativeSupportRequests) — bundle tazelik kapısı 'Destek Talebi Oluştur' stringini buradan dayatır. Akademik AI sohbet görünümü web `notes_ai.html` ile birebir doğrulandı (commit c09a2f6 + bu commit): her yanıtın altındaki `N kaynak · yanıt menüsünden (⋮) inceleyin` satırı ve mesaj başına ⋮ butonu kaldırıldı (web mesajların altında kaynak GÖSTERMEZ); ⋮ menüsü web'deki gibi hızlı komutlar satırının sonunda (kaynak dosyaları + son yanıt atıfları + çalışma metni paylaşımı); hızlı komutlar web ile aynı üç buton (Özetle / Bana Öğret / Soru Hazırla — web'in 20 soruluk prompt'u); mesaj rolleri web metnine çekildi ('Sen' / 'Dental AI Akademik', zaman damgası yok — web'de de yok); boş sohbet karşılama web ile aynı ('Nasıl çalışalım?'); soru kartı ipucu ve geri bildirim cümleleri web ile aynı; "Notlarım" rehber metni web ile aynı (`… → Dental AI Akademik ile soru sor …`).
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
