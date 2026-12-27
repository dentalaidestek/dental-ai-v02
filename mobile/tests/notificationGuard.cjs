// V98 — BİLDİRİM SİSTEMİ KORUMA TESTİ (kullanıcı talimatı: "bildirim sistemini
// zar zor kurdum — bunu sisteme not bırak, her yeni APK derlerken kontrol
// edilsin, kimse bozmasın/değiştirmesin").
//
// Bu dosya bildirim zincirinin tüm halkalarını SÖZLEŞME olarak sabitler:
//   cihaz FCM tokenı (google-services.json + expo-notifications)
//   → Expo push token kaydı + ham FCM token (nativePush.ts)
//   → oturum sahiplenme/çıkış temizliği (App.tsx wiring)
//   → backend Expo + FCM v1 taşıyıcıları (mobile_push.py / mobile_fcm.py)
//   → dağıtım anahtarı MOBILE_PUSH_ENABLED=1 (render.yaml)
//
// Zincire bilinçli bir değişiklik yapacaksan: hem ilgili dosyayı hem BU
// sözleşmeleri aynı commit'te güncelle; testi kırmak "yanlışlıkla bildirimi
// kırdım" demenin yerini tutar. Bu test her npm ci'de (postinstall —
// node tests/notificationGuard.cjs) VE npm run test:beta içinde koşar; kırılırsa
// kurulum/derleme DURUR — bozuk bildirimli APK sessizce dağılamaz.
// Ayrıca mobile/BILDIRIM_SISTEMI.md bu zincirin insan-okur notudur.
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const root=path.join(__dirname,'..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
const exists=p=>fs.existsSync(path.join(root,p));

test("Cihaz tarafı: FCM yapılandırması APK'ya gömülü kalır",()=>{
  const appJson=JSON.parse(read('app.json'));
  assert.ok(Array.isArray(appJson.expo.plugins)&&appJson.expo.plugins.includes('expo-notifications'),
    'app.json plugins içinde expo-notifications kalmalı (bildirim istemcisi)');
  assert.equal(appJson.expo.android.package,'tr.dentalai.app','APK paket adı tr.dentalai.app');
  assert.equal(appJson.expo.android.googleServicesFile,'./google-services.json',
    'googleServicesFile açıkça tanımlı olmalı (FCM istemci yapılandırması)');
  assert.equal(appJson.expo.android.softwareKeyboardLayoutMode,'resize',
    'softwareKeyboardLayoutMode resize kalmalı (V98 klavye sözleşmesi buna dayanır)');
  assert.ok(exists('google-services.json'),'mobile/google-services.json repoda durmalı (V93: secret yoksa bundan düşer)');
  const gs=JSON.parse(read('google-services.json'));
  const client=(gs.client||[]).find(c=>String(c.client_info?.android_client_info?.package_name||'')==='tr.dentalai.app');
  assert.ok(client,'google-services.json içinde tr.dentalai.app istemci kaydı olmalı');
  assert.ok(read('app.config.js').includes('google-services.json'),
    'app.config.js repodaki google-services.json geri dönüşünü korumalı (V93)');
});

test('Cihaz tarafı: token alımı + kayıt + oturum temizliği zinciri (nativePush.ts)',()=>{
  const np=read('src/nativePush.ts');
  assert.ok(np.includes('Notifications.setNotificationChannelAsync'),'Android bildirim kanalı oluşturulmalı');
  assert.ok(np.includes('Notifications.getExpoPushTokenAsync'),'Expo push token alınmalı');
  assert.ok(np.includes('Notifications.getDevicePushTokenAsync'),'Ham FCM device token da gönderilmeli (V96 doğrudan FCM taşıyıcısı)');
  assert.ok(np.includes('requestNativePushPermissionOnEntry'),'girişte izin akışı olmalı');
  assert.ok(np.includes('refreshNativePushRegistration'),'oturum/kullanıcı değişince kayıt tazelenmeli');
  assert.ok(np.includes('claimNativePushDeviceForSession'),'token cihaz+oturum sahiplenmesi korunmalı');
  assert.ok(np.includes('unregisterNativePushForLogout'),'çıkışta cihaz kaydı silinmeli (çift bildirim/parazit önlenir)');
  assert.ok(np.includes('subscribeToNativePushResponses'),'Expo receipt/yanıt aboneliği korunmalı');
  assert.ok(read('src/pushToken.ts').includes('EXPO_PUSH_TOKEN_PATTERN'),'Expo token biçim doğrulaması korunmalı');
  const app=read('App.tsx');
  assert.ok(app.includes('from"./src/nativePush"'),'App.tsx bildirim akışını nativePush\'tan bağlamalı');
  assert.ok(app.includes('NotificationPermissionIntro'),'bildirim izin girişi korunmalı');
  assert.ok(app.includes('flushPendingNativeNotificationRoute'),'bildirim yönlendirme kuyruğu korunmalı');
});

test('Backend: Expo + FCM v1 taşıyıcıları ve kilitli dağıtım anahtarı',()=>{
  const push=read('../app/mobile_push.py');
  assert.ok(push.includes('def is_enabled()'),'is_enabled kilidi olmalı');
  assert.ok(push.includes('MOBILE_PUSH_ENABLED'),'is_enabled MOBILE_PUSH_ENABLED okumalı');
  assert.ok(push.includes('not in {"0", "false", "no", "off"}'),
    'push varsayılan AÇIK olmalı (V93: tanımsız env değişkeni cihaza hiç bildirim götürmüyordu)');
  assert.ok(push.includes('def send_push_tokens'),'Expo taşıyıcısı gönderim fonksiyonu kalmalı');
  assert.ok(push.includes('def get_push_receipts'),'Expo receipt sorgulaması kalmalı');
  const fcm=read('../app/mobile_fcm.py');
  assert.ok(fcm.includes('projects/{project_id}/messages:send'),'FCM v1 HTTP taşıyıcısı kalmalı (V96)');
  assert.ok(fcm.includes('FCM_SERVICE_ACCOUNT_JSON'),'FCM servis hesabı ortam değişkeni sözleşmesi kalmalı');
  assert.ok(fcm.includes('def send_fcm_tokens'),'FCM doğrudan gönderim fonksiyonu kalmalı');
  assert.ok(fs.existsSync(path.join(root,'../app/mobile_push_receipts.py')),'receipt modülü kalmalı');
  const render=read('../render.yaml');
  assert.ok(render.includes('MOBILE_PUSH_ENABLED'),'render.yaml MOBILE_PUSH_ENABLED tanımlı olmalı');
  assert.ok(/MOBILE_PUSH_ENABLED[\s\S]{0,120}value:\s*"1"/.test(render),
    'MOBILE_PUSH_ENABLED="1" sabiti kalmalı (V93: blueprint sync kapalıysa bile push açık kalır)');
});

test('Her APK derlemesi bildirim zincirini derlemeden önce doğrular (app.config.js prebuild guard + postinstall)',()=>{
  // V99 mekanizması: (a) app.config.js içindeki bildirimSistemiGuard bloğu
  // `expo prebuild` tarafından HER APK derlemesinde değerlendirilir — zincir
  // kırıksa prebuild HATA verir, APK DERLENMEZ; (b) package.json postinstall
  // bu testi (notificationGuard) DOĞRUDAN çalıştırır. V98'de kaynak ağacı
  // .patches yamasından kuruluyordu; V99'dan itibaren kaynak AGAÇTA — yama
  // yükleyicisi kalktı, postinstall artık yalnızca zinciri sınar. GitHub
  // App'inin workflow dosyalarına yazma izni olmadığından koruma workflow
  // adımı yerine prebuild+postinstall katmanına gömüldü — Actions, EAS ve
  // yerel derlemeleri kapsar (workflow adımından DAHA geniş).
  const cfg=read('app.config.js');
  assert.ok(cfg.includes('bildirimSistemiGuard'),'app.config.js prebuild guard bloğu olmalı (expo prebuild = her APK derlemesi)');
  assert.ok(cfg.includes('APK DERLENMEZ'),'guard zincir kırıldığında açıkça derlemeyi durdurmalı');
  assert.ok(cfg.includes('google-services.json')&&cfg.includes('nativePush')&&cfg.includes('MOBILE_PUSH_ENABLED'),
    'guard bildirim zincirinin kritik dosyalarını kontrol etmeli');
  const pkg=JSON.parse(read('package.json'));
  assert.ok(pkg.scripts&&pkg.scripts.postinstall==='node tests/notificationGuard.cjs',
    'postinstall guard testini doğrudan koşmalı (her npm ci = her derleme: zincir sınanır; V99: kaynak ağaçta — yama yok)');
  assert.ok(fs.existsSync(path.join(root,'src/useKeyboardOverlap.ts')),'V99 kaynak ağacı repoda (yama yükleyicisine gerek yok)');
});
