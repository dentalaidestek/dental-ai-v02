// V96 sözleşme testleri:
// (1) Cihaz kaydı ham Android FCM anahtarını DA gönderir (device_push_token) —
//     Expo projesinde FCM kimlik bilgisi olmadığı için Expo aktarım hattı
//     Android'de InvalidCredentials ile ölüyor; doğrudan FCM v1 için ham anahtar
//     gerekir (backend FCM_SERVICE_ACCOUNT_JSON tanımlıysa kullanır).
// (2) ⋮ "Vaka seçenekleri" kutusu başlığın SAĞ ÜST köşesindedir (web
//     .case-room-menu > summary paritesi) — satır düzeni [sol blok flex:1 | ⋮],
//     tam genişlik düğme tetikleyicisi kalktı.
// (3) Bildirim gövde sözlüğü: mobil push metinleri notice_type sabit sözlüğünden
//     gelir (web _web_push_copy ile AYNI) — sözlük dışı metin genel satıra düşer
//     (backend test_mobile_push'ta; burada akış tarafı).
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const read=file=>fs.readFileSync(path.join(__dirname,'../src/'+file),'utf8');

test('Cihaz kaydı ham FCM anahtarını da gönderir (V96 doğrudan FCM)',()=>{
 const push=read('nativePush.ts'),api=read('modernApi.ts');
 assert.ok(push.includes('getDevicePushTokenAsync'),'ham cihaz anahtarı (FCM) expo anahtarından sonra istenir');
 assert.ok(push.includes('registration.deviceToken'),'kayıt çağrısı ham anahtarı taşır (otomatik ve açık akış)');
 assert.ok(/typeof raw === "string" && raw.length >= 40/.test(push),'ham anahtar biçim denetimi');
 assert.ok(api.includes('device_push_token=devicePushToken'),'gövdeye device_push_token yazılır');
 assert.ok(api.includes('platform==="android"&&devicePushToken'),'ham anahtar yalnızca Android gövdesine girer');
 assert.ok(/catch \{\n    deviceToken = undefined;/.test(push),'ham anahtar alınamazsa kayıt SESSİZCE devam eder (Expo yolu yaşar)');
});

test('⋮ Vaka seçenekleri kutusu başlığın sağ üst köşesinde (web paritesi)',()=>{
 const tools=read('NativeChatTools.tsx'),screens=read('ModernScreens.tsx');
 assert.ok(tools.includes('accessibilityLabel="Vaka seçenekleri"'),'⋮ kutusu aria-label web summary ile aynı');
 assert.ok(/width:38,height:38/.test(tools)&&tools.includes('borderRadius:10'),'⋮ 38×38 kare, 10 radius (web .case-room-menu>summary)');
 assert.ok(tools.includes('>⋮</Text>'),'tetikleyici glif ⋮');
 assert.ok(!tools.includes('title="Vaka seçenekleri ⋮"'),'tam genişlik düğme tetikleyicisi kalktı');
 // V97: 'Vaka Görüşmesi' başlığı kalktı (headerShown:false) — tek üst bar web
 // expert-room-head birebir: [geri oku | ad+rol/branş/bölge/durum flex:1 | ⋮].
 assert.ok(screens.includes('V97 (kullanıcı isteği: \'vaka görüşmesi yazan yer olmasın'),'V97 başlık yorumu');
 assert.ok(fs.readFileSync(require.resolve('../App.tsx'),'utf8').includes('name="ConsultationChat" options={{headerShown:false}}'),'V97: yerel başlık kapalı');
 const header=screens.slice(screens.indexOf('paddingHorizontal:10,paddingTop:6,paddingBottom:8,borderBottomWidth:1'),screens.indexOf('<ChatActions key={chatRenderKey}'));
 assert.ok(/flex:1,minWidth:0/.test(header),'sol blok flex:1 — ⋮ sağa itilir');
 assert.ok(/fontSize:16,fontWeight:"900"/.test(header),'V97: ad 16pt — bar daraltıldı');
 assert.ok(screens.includes('accessibilityLabel="Geri dön"'),'V97: geri oku üst barda');
 const after=screens.slice(screens.indexOf('<ChatActions key={chatRenderKey}'),screens.indexOf('<ChatActions key={chatRenderKey}')+400);
 assert.ok(after.includes('onDeleted={()=>navigation.goBack()}'),'ChatActions satırın son öğesi (sağ köşe)');
});

test('Sürüm damgası versionCode 101 (0.2.24)',()=>{
 const pkg=JSON.parse(fs.readFileSync(path.join(__dirname,'../app.json'),'utf8'));
 assert.equal(pkg.expo.android.versionCode,101);
 assert.equal(pkg.expo.version,'0.2.24');
 assert.equal(pkg.expo.android.googleServicesFile,'./google-services.json','V97: FCM istemci yapılandırması APK derlemesine girer');
 assert.equal(pkg.expo.android.softwareKeyboardLayoutMode,'resize','klavye düzeni resize kalmalı (V82 sözleşmesi)');
});
