// V99 sözleşme testleri — kullanıcı taleplerinin ta kendisi:
// (1) KLAVYE KÖK NEDENİ KAPANDI (kullanıcı SS 27.12 10:07: 'Dental AI
//     Yöneticisi' sohbetinde 'Mesaj yaz' alanı klavyenin ALTINDA kalmıştı;
//     yorum sayfası SS 10:12 ise güzel çalışıyordu). V98'in formülü
//     rootHeight (onLayout — SafeAreaView üst paylı, İÇ ölçüm) − kb.screenY
//     (MUTLAK pencere koordinatı) İKİ FARKLI koordinat uzayını karıştırıyordu
//     → örtüşme tam status-bar kadarki EKSİK → composer klavyenin altında.
//     V99: useKeyboardOverlap kökün MUTLAK pencere alt kenarını
//     measureInWindow ile ölçer (overlap = kökAltKenarı_mutlak − screenY;
//     koordinat uzayı karışması imkansız) + ekrranlar klavye açıkken
//     ölçülmüş örtüşme + nav inset (beğenilen yorum sayfası SS 10:12
//     formülü: klavye yüksekliği + bottomInset) uygular.
// (2) ROZET (V98, korunur): kırmızı daire #D92D20, 22px, sağ üst, 99+ tavan.
// (3) BİLDİRİM KORUMASI: tests/notificationGuard.cjs + app.config.js prebuild
//     guard + postinstall (artık doğrudan guard testi) + BILDIRIM_SISTEMI.md.
// (4) DENTAL AKIŞ ÜST BARI (kullanıcı: 'attığım örnek görseldeki ile birebir
//     yapacaksın'): tek satır başlık (← + Dental Akış + Uzmanları keşfet ↗),
//     stack başlığı KAPALI, düz altı-çizgili sekmeler, Filtreler satırında
//     sıkıştırılmış branş çipleri.
// (5) Sürüm damgası versionCode 99 / 0.2.22 (artifact: dental-ai-beta-V99).
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const root=path.join(__dirname,'..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');

test('Klavye örtüşmesi tek koordinat uzayında ölçülür (measureInWindow — V99 kök neden kapanışı)',()=>{
  const hook=read('src/useKeyboardOverlap.ts');
  assert.ok(/export function useKeyboardOverlap/.test(hook),'kanca dışa açılıyor');
  assert.ok(hook.includes("Keyboard.addListener('keyboardDidShow'"),'keyboardDidShow dinlenir');
  assert.ok(hook.includes("Keyboard.addListener('keyboardDidHide'"),'keyboardDidHide dinlenir');
  assert.ok(hook.includes('screenY'),'klavyenin screenY değeri okunur (örtüşme ölçümü)');
  assert.ok(hook.includes('measureInWindow'),'kökün MUTLAK pencere konumu measureInWindow ile ölçülür');
  assert.ok(hook.includes('rootRef'),'kök View ref ile bağlanır (KAV onLayout yutma sorunu yok)');
  assert.ok(!/rootHeight\s*-\s*kb\.screenY/.test(hook),'V98 koordinat-karışıklığı formülü (iç onLayout yüksekliği − mutlak screenY) kalmadı');
  assert.ok(/Platform\.OS\s*!==\s*'android'/.test(hook),'iOS KAV padding ile iter; kanca Android dışında uyur');
  assert.ok(/setTimeout\(measure,\s*160\)|setTimeout\(\(\)=>\{[\s\S]{0,500}measure\(\);[\s\S]{0,120}\},\s*160\)/.test(hook),'adjustResize geç oturmasına karşı gecikmeli ikinci ölçüm (V83 kanıtı)');
  // V99 GÜVENLİK AĞI: ölçüm eksik kalırsa kanıtlanmış yorum-paneli formülü
  assert.ok(hook.includes('windowShrunk')&&hook.includes('overlap<kb.height-24'),
    'pencere klavyeyle küçülmediyse ve ölçülen örtüşme klavye yüksekliğinden azsa TAM klavye yüksekliğine düşer (SS 10:12 yorum paneli formülü — V98 az-itme hatası tekrar edemez)');
  assert.ok(hook.includes('Dimensions')&&hook.includes('windowHeight()'),'pencere küçülmesi Dimensions ile algılanır (adjustResize çift itme korunur)');
});

test('Üç problem alanı da ölçülmüş örtüşme + nav inset ile iter (Danışmanlık + Klinik + Akademik)',()=>{
  const modern=read('src/ModernScreens.tsx'),clinic=read('src/ClinicScreens.tsx'),academic=read('src/NativeAcademic.tsx'),composer=read('src/NativeAcademicComposer.tsx');
  // Danışmanlıklar sohbeti
  assert.ok(modern.includes('=useKeyboardOverlap()'),'Danışmanlık sohbeti kancayı kullanır');
  assert.ok(modern.includes('chatKbOpen?chatKbOverlap+chatNavInset:chatNavInset'),'klavye açıkken ölçülmüş örtüşme + nav inset (yorum sayfası formülü), kapalıyken nav inset');
  assert.ok(modern.includes('marginBottom:chatPad')&&modern.includes('ref={onChatRootRef}'),'composer pad + kök ref bağlı');
  // KlinikArkadaşım sohbeti
  assert.ok(clinic.includes('= useKeyboardOverlap()'),'Klinik sohbeti kancayı kullanır');
  assert.ok(clinic.includes('kbOpen ? kbOverlap + navBottomInset : navBottomInset'),'klavye açıkken ölçülmüş örtüşme + nav inset, kapalıyken nav inset');
  assert.ok(clinic.includes('marginBottom: composePad')&&clinic.includes('ref={onChatRootRef}'),'composer pad + kök ref bağlı');
  // Akademik AI
  assert.ok(academic.includes('=useKeyboardOverlap()'),'Akademik ders ekranı kancayı kullanır');
  assert.ok(academic.includes('courseKbOpen?courseKbOverlap+courseNavInset:courseNavInset'),'klavye açıkken ölçülmüş örtüşme + nav inset, kapalıyken nav inset');
  assert.ok(academic.includes('bottomInset={composePad}')&&academic.includes('ref={onCourseRootRef}'),'footer inset + kök ref bağlı');
  assert.ok(composer.includes('bottomInset')&&/paddingBottom:footerPad/.test(composer),'composer footer ölçülmüş inset uygular');
  // Çift itme engeli: composer'lar klavye dinlemez, ekran iter
  assert.ok(!composer.includes('useKeyboardOverlap'),'akademik composer klavye KANCA kullanmaz');
});

test('Kök shim ölçülmüş örtüşmeyle iter; sahiplik sözleşmesi korunur (App.tsx)',()=>{
  const app=read('App.tsx');
  assert.ok(app.includes('const kb=useKeyboardOverlap()'),'kök shim kancayı kullanır');
  assert.ok(app.includes('getKeyboardPushOwner()===""'),'sahipli ekran varken shim itmez (çift itme engeli)');
  assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'klavye açıkken kök padding uygulanır');
  assert.ok(app.includes('ref={kb.rootRef}'),'kök shim mutlak konumunu ref ile ölçer (measureInWindow)');
});

test('Dental Akış üst barı referans görselle birebir (V99)',()=>{
  const app=read('App.tsx'),social=read('src/SocialScreens.tsx');
  // Stack başlığı kapandı — tek başlık akışın kendi satırı
  assert.ok(app.includes('name="DentalFlow" options={{headerShown:false}}'),'DentalFlow stack başlığı kapalı (çift başlık yok)');
  // Tek satır başlık: ← geri + Dental Akış + Uzmanları keşfet ↗
  assert.ok(social.includes('flowTitleRow'),'tek satır başlık düzeni var');
  assert.ok(social.includes('flowBackArrow'),'← geri oku başlık satırında');
  assert.ok(social.includes('flowDiscoverAction'),'Uzmanları keşfet ↗ başlık satırının sağında (ayrı satır değil)');
  // Düz sekmeler: altı çizgili, hap değil
  assert.ok(social.includes('flowTabsRow')&&social.includes('flowTabActive'),'düz sekme satırı + aktif alt çizgi');
  assert.ok(!social.includes('style={[s.tab, mode === m'),'eski hap (pill) sekme stili kalmadı');
  // Filtreler satırı: tune ikonu + etiket + aynı satırda sıkıştırılmış çipler
  assert.ok(social.includes('function TuneGlyph'),'ayar (tune) ikonu bileşeni var');
  assert.ok(/<TuneGlyph \/>\s*<Text style=\{s\.flowFiltersLabel\}>Filtreler<\/Text>/.test(social),'Filtreler satırı ikon + etiketle başlar');
  assert.ok(social.includes('flowFiltersRow')&&social.includes('flowFiltersChips'),'çipler Filtreler satırına sıkıştı (aynı satır, yatay kaydırma)');
  assert.ok(social.includes('paddingVertical: 4')&&social.includes('fontSize: 11, fontWeight: "700"'),'çipler sıkıştırıldı (küçük padding + küçük metin)');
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
  const cfg=read('app.config.js');
  assert.ok(cfg.includes('bildirimSistemiGuard')&&cfg.includes('APK DERLENMEZ'),
    'app.config.js prebuild guard: her APK derlemesi (expo prebuild — Actions/EAS/yerel) zinciri doğrular, kırıksa durur');
  const pkg=JSON.parse(read('package.json'));
  assert.equal(pkg.scripts.postinstall,'node tests/notificationGuard.cjs',
    'postinstall: her npm ci (her derleme) bildirim zinciri sözleşmesini DOĞRUDAN sınar (V99: kaynak ağacı artık repoda — yama yükleyiciye gerek yok)');
  assert.ok(!fs.existsSync(path.join(root,'scripts/apply-v98-patch.js')),'V98 yama yükleyici kaldırıldı (kaynaklar mainde)');
});

test('Sürüm damgası V101: app.json 101 / 0.2.24 ve package.json 0.2.24',()=>{
  const appJson=JSON.parse(read('app.json'));
  assert.equal(appJson.expo.android.versionCode,101);
  assert.equal(appJson.expo.version,'0.2.24');
  const pkg=JSON.parse(read('package.json'));
  assert.equal(pkg.version,'0.2.24');
});
