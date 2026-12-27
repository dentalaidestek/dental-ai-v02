// V98 sözleşme testleri — kullanıcı taleplerinin ta kendisi:
// (1) KLAVYE (kullanıcı: 'Instagram WhatsApp gibi yerlerde bu sorun yok,
//     araştır onlarda nasılsa bizde de öyle olsun — mobilde Akademik AI,
//     Danışmanlıklar, KlinikArkadaşım kısımlarında bu hata hâlâ devam ediyor').
//     Instagram/WhatsApp native'de IME inset'i ÖLÇER; web'de visualViewport
//     ÖLÇER. Bizim karşılığımız: useKeyboardOverlap — kök yükseklik (onLayout)
//     − klavye screenY (keyboardDidShow). Edge-to-edge'de tam klavye
//     yüksekliği (composer TAM klavyenin üstünde), adjustResize'ta ~0
//     (pencere zaten küçüldü — V93 'yukarı fırlama' da imkansız). Akademik AI
//     bu sürümde zincire katıldı (V94–V97'de yalnız kök shim'e yaslanıyordu ve
//     kök padding Stack fragment'lerine ulaşmıyordu).
// (2) ROZET (kullanıcı: 'mesaj bildirim sayacı mesaj kartının köşesinde aynı
//     boyutta küçük bir kırmızı daire içine alsın, sağ üst köşede dursun,
//     görseldeki gibi değil'). KlinikArkadaşım (ClinicScreens unreadBadge) ve
//     Mesajlar sekmesi (#D92D20, 99+ tavan) ile AYNI tasarım.
// (3) BİLDİRİM KORUMASI: tests/notificationGuard.cjs + app.config.js prebuild
//     guard + postinstall + mobile/BILDIRIM_SISTEMI.md sistem notu.
// (4) Sürüm damgası versionCode 98 / 0.2.21 (artifact: dental-ai-beta-V98).
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const root=path.join(__dirname,'..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');

test('Ölçülmüş klavye örtüşmesi kancası (Instagram/WhatsApp yaklaşımı)',()=>{
  const hook=read('src/useKeyboardOverlap.ts');
  assert.ok(/export function useKeyboardOverlap/.test(hook),'kanca dışa açılıyor');
  assert.ok(hook.includes("Keyboard.addListener('keyboardDidShow'"),'keyboardDidShow dinlenir');
  assert.ok(hook.includes("Keyboard.addListener('keyboardDidHide'"),'keyboardDidHide dinlenir');
  assert.ok(hook.includes('screenY'),'klavyenin screenY değeri okunur (örtüşme ölçümü)');
  assert.ok(hook.includes('onRootLayout'),'kök yükseklik onLayout ile ölçülür');
  assert.ok(/rootHeight-kb\.screenY|rootHeight - kb\.screenY/.test(hook),'örtüşme = kök yükseklik − klavye screenY formülü korunur');
  assert.ok(hook.includes("Platform.OS !== 'android'"),'iOS KAV padding ile iter; kanca Android dışında uyur');
  assert.ok(!hook.includes('Dimensions.get')&&!hook.includes('Dimensions.addEventListener'),'Dimensions tahmini yok');
});

test('Üç problem alanı da ölçülmüş örtüşmeyle iter (Danışmanlık + Klinik + Akademik)',()=>{
  const modern=read('src/ModernScreens.tsx'),clinic=read('src/ClinicScreens.tsx'),academic=read('src/NativeAcademic.tsx'),composer=read('src/NativeAcademicComposer.tsx');
  // Danışmanlıklar sohbeti
  assert.ok(modern.includes('=useKeyboardOverlap()'),'Danışmanlık sohbeti kancayı kullanır');
  assert.ok(modern.includes('chatKbOpen?chatKbOverlap:chatNavInset'),'klavye açıkken ölçülmüş örtüşme, kapalıyken nav inset');
  assert.ok(modern.includes('marginBottom:chatPad')&&modern.includes('onLayout={onChatRootLayout}'),'composer pad + kök ölçüm bağlı');
  // KlinikArkadaşım sohbeti
  assert.ok(clinic.includes('= useKeyboardOverlap()'),'Klinik sohbeti kancayı kullanır');
  assert.ok(clinic.includes('kbOpen ? kbOverlap : navBottomInset'),'klavye açıkken ölçülmüş örtüşme, kapalıyken nav inset');
  assert.ok(clinic.includes('marginBottom: composePad')&&clinic.includes('onLayout={onChatRootLayout}'),'composer pad + kök ölçüm bağlı');
  // Akademik AI (V98'de zincire katıldı — kullanıcı: 'akademik ai kısmında da bu hata devam ediyor')
  assert.ok(academic.includes('=useKeyboardOverlap()'),'Akademik ders ekranı kancayı kullanır');
  assert.ok(academic.includes('courseKbOpen?courseKbOverlap:courseNavInset'),'klavye açıkken ölçülmüş örtüşme, kapalıyken nav inset');
  assert.ok(academic.includes('bottomInset={composePad}')&&academic.includes('onLayout={onCourseRootLayout}'),'footer inset + kök ölçüm bağlı');
  assert.ok(composer.includes('bottomInset')&&/paddingBottom:footerPad/.test(composer),'composer footer ölçülmüş inset uygular');
  // Çift itme engeli: composer'lar klavye dinlemez, ekran iter
  assert.ok(!composer.includes('useKeyboardOverlap'),'akademik composer klavye KANCA kullanmaz');
});

test('Kök shim ölçülmüş örtüşmeyle iter; sahiplik sözleşmesi korunur (App.tsx)',()=>{
  const app=read('App.tsx');
  assert.ok(app.includes('const kb=useKeyboardOverlap()'),'kök shim kancayı kullanır');
  assert.ok(app.includes('getKeyboardPushOwner()===""'),'sahipli ekran varken shim itmez (çift itme engeli)');
  assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'klavye açıkken kök padding uygulanır');
  assert.ok(app.includes('onLayout={kb.onRootLayout}'),'kök shim kendi yüksekliğini ölçer');
});

test('Danışmanlıklar liste rozeti: kırmızı daire, sağ üst, sabit boyut, 99+ tavan',()=>{
  const modern=read('src/ModernScreens.tsx');
  assert.ok(modern.includes('s.unreadBadge')&&modern.includes('s.unreadBadgeText'),'liste satırı daire rozet kullanır');
  const badge=modern.slice(modern.indexOf('unreadBadge:{'),modern.indexOf('unreadBadge:{')+160);
  assert.ok(badge.includes('"#D92D20"'),'kırmızı (Mesajlar sekmesi/KlinikArkadaşım ile aynı renk)');
  assert.ok(badge.includes('height:22')&&badge.includes('minWidth:22')&&badge.includes('borderRadius:11'),'sabit 22px daire (aynı boyut)');
  assert.ok(modern.includes('"99+"'),'99+ tavanı');
});

test('Bildirim sistemi koruması: guard testi + prebuild guard + postinstall + sistem notu',()=>{
  assert.ok(fs.existsSync(path.join(root,'tests/notificationGuard.cjs')),'guard testi var');
  assert.ok(fs.existsSync(path.join(root,'BILDIRIM_SISTEMI.md')),'kullanıcı talimatının kalıcı notu var');
  assert.ok(fs.existsSync(path.join(root,'scripts/apply-v98-patch.js')),'postinstall yama yükleyici var');
  const cfg=read('app.config.js');
  assert.ok(cfg.includes('bildirimSistemiGuard')&&cfg.includes('APK DERLENMEZ'),
    'app.config.js prebuild guard: her APK derlemesi (expo prebuild — Actions/EAS/yerel) zinciri doğrular, kırıksa durur');
  const pkg=JSON.parse(read('package.json'));
  assert.equal(pkg.scripts.postinstall,'node scripts/apply-v98-patch.js',
    'postinstall: her npm ci (her derleme) V98 kaynağını kurar ve bildirim zincirini sınar');
});

test('Sürüm damgası V98: app.json 98 / 0.2.21 ve package.json 0.2.21',()=>{
  const appJson=JSON.parse(read('app.json'));
  assert.equal(appJson.expo.android.versionCode,98);
  assert.equal(appJson.expo.version,'0.2.21');
  const pkg=JSON.parse(read('package.json'));
  assert.equal(pkg.version,'0.2.21');
});
