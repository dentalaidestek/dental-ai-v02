// V93 sözleşme testleri (V98 ile güncellenen klavye bölümü):
// (1) Klavye ölçümü paylaşılan useKeyboardOverlap kancasındadır (tek doğruluk
//     kaynağı). V98 (Instagram/WhatsApp yaklaşımı): kanca kök görünümün
//     klavyeyle GERÇEK örtüşmesini hesaplar (rootHeight − klavye screenY) —
//     kör yükseklik itmesi yok. Böylece Android 15 edge-to-edge'de (pencere
//     küçülmez) composer tam klavyenin üstünde, adjustResize'li cihazlarda ise
//     örtüşme ~0 çıkar ve çift itme (V93 'yukarı zıplama') imkansız olur.
//     Akademik composer artık ekranından ölçülmüş bottomInset alır (V98).
// (2) Gönderi gövdesi, yorum satırı ve paylaşım önizlemesinde uzun basma
//     seçimi kapatıldı (selectable={false}); gönderi kopyalama ⋯ menüsündeki
//     'Kopyala' üzerinden (yorum satırı V88 sözleşmesiyle aynı).
// (3) Web Sitem ekranı odak-yenilemesi yerine SITE_UPDATED realtime olayıyla
//     yenilenir; ilk açılışta bir kez yüklenir.
// (4) Hasta profilinde görsel eklenince/silince yalnız medya galerisi
//     yenilenir; profilin tam-yenileme tetikleyicilerinden PATIENT_MEDIA_*
//     kalktı (NativePatientMedia kendi olaylarını zaten dinliyor).
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const read=file=>fs.readFileSync(path.join(__dirname,'../src/'+file),'utf8');

test('Klavye örtüşmesi paylaşılan kancada ölçülür; sohbetler kendisi iter (V93→V98)',()=>{
  const hook=read('useKeyboardOverlap.ts');
  assert.ok(/export function useKeyboardOverlap/.test(hook),'paylaşılan kanca dosyası var');
  assert.ok(hook.includes('endCoordinates'),'kanca klavye eventının kendi verisini kullanır (tahmin yok)');
  assert.ok(/Platform\.OS\s*!==\s*'android'/.test(hook),'iOS KAV zaten itiyor; kanca yalnızca Android dinler');
  assert.ok(!hook.includes('Dimensions.addEventListener'),'kancada resize tahmini dinleyicisi yok (V93 tahmin kalktı)');
  // V99 güvenlik ağı: Dimensions YALNIZCA pencere-küçülme algısı için okunur
  // (edge-to-edge ekranda ölçüm eksik kalırsa kanıtlanmış tam klavye formülüne
  // düşmek için); itme gücü ölçümden (measureInWindow) gelir, pencereden değil.
  assert.ok(/function windowHeight\(\)[\s\S]{0,500}Dimensions\.get\('window'\)/.test(hook),'V99: pencere yüksekliği yalnız algı amacıyla okunur (güvenlik ağı)');
  assert.ok(hook.includes('screenY'),'V98: kanca klavyenin screenY değerini okur (örtüşme ölçümü — kör itme değil)');
  assert.ok(hook.includes('measureInWindow')&&hook.includes('rootRef'),'V99: kanca kökün MUTLAK konumunu measureInWindow ile ölçer (ref ile bağlanır)');
  const modern=read('ModernScreens.tsx'),clinic=read('ClinicScreens.tsx'),academic=read('NativeAcademic.tsx'),composer=read('NativeAcademicComposer.tsx'),app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  assert.ok(app.includes('RootKeyboardShim'),'App.tsx kök shim var (sahiplik olmayan ekranlar için yedek itici)');
  const owner=read('keyboardPushOwnership.ts');
  assert.ok(/export function setKeyboardPushOwner/.test(owner),'V97 klavye sahiplik modülü var');
  assert.ok(app.includes('getKeyboardPushOwner()===""'),'V97: shim yalnız sahipli ekran olmadığında iter');
  assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'kök padding klavye açıkken uygulanır');
  assert.ok(app.includes('useKeyboardOverlap'),'App.tsx kök shim ölçülmüş örtüşme kancasını kullanır (V98)');
  assert.ok(modern.includes('useKeyboardOverlap'),'danışmanlık sohbeti ölçülmüş örtüşme kancasını kullanır (V98)');
  assert.ok(clinic.includes('useKeyboardOverlap'),'KlinikArkadaşım sohbeti ölçülmüş örtüşme kancasını kullanır (V98)');
  assert.ok(academic.includes('useKeyboardOverlap'),'Akademik AI dersi ölçülmüş örtüşme kancasını kullanır (V98)');
  assert.ok(!composer.includes('useKeyboardOverlap')&&!composer.includes('useKeyboardInset'),'V98: akademik composer klavye dinleMEZ — inset ekranından prop olarak gelir (tek kaynak)');
  assert.ok(composer.includes('bottomInset'),'V98: akademik composer bottomInset prop\'unu uygular');
  assert.ok(modern.includes('setKeyboardPushOwner(chatOwner)'),'V97: danışmanlık sohbeti klavye sahipliğini alır');
  assert.ok(modern.includes('chatKbOpen?chatKbOverlap+chatNavInset:chatNavInset'),'V98: danışmanlık ekranı ÖLÇÜLMÜŞ örtüşmeyle iter, değilse nav inset');
  assert.ok(modern.includes('ref={onChatRootRef}'),'V99: danışmanlık kök görünümü ölçüm için ref bağlar (measureInWindow)');
  assert.ok(clinic.includes('setKeyboardPushOwner(chatOwner)'),'V97: klinik sohbeti klavye sahipliğini alır');
  assert.ok(clinic.includes('kbOpen ? kbOverlap + navBottomInset : navBottomInset'),'V98: klinik ekranı ÖLÇÜLMÜŞ örtüşmeyle iter, değilse nav inset');
  assert.ok(clinic.includes('ref={onChatRootRef}'),'V99: klinik kök görünümü ölçüm için ref bağlar (measureInWindow)');
  assert.ok(academic.includes('courseKbOpen?courseKbOverlap+courseNavInset:courseNavInset'),'V98: akademik ders ekranı ÖLÇÜLMÜŞ örtüşmeyle iter, değilse nav inset');
  assert.ok(academic.includes('bottomInset={composePad}'),'V98: akademik composer footer\'a ölçülmüş inset taşınır');
  assert.ok(!modern.includes('Dimensions.addEventListener')&&!clinic.includes('Dimensions.addEventListener'),'V93: ekranlarda resize tahmini kalmadı');
});

test('Gönderi/yorum/paylaşım metninde uzun basma seçimi kapalı; kopyalama menüde (V93)',()=>{
  const social=read('SocialScreens.tsx');
  assert.ok(!/<Text selectable /.test(social),'uzun basma seçimi (boolean selectable) kalmadı');
  const off=(social.match(/<Text selectable=\{false\}/g)||[]).length;
  assert.equal(off,3,'üç nokta kapatılmalı: yorum satırı, gönderi gövdesi, paylaşım önizlemesi');
  const menu=social.slice(social.indexOf('Gönderi işlemleri'));
  assert.ok(menu.includes('"Kopyala"'),'gönderi ⋯ menüsünde Kopyala olmalı');
  assert.ok(menu.includes('Gönderi metni panoya kopyalandı.'),'kopyalama onayı gönderi metni için');
});

test('Web Sitem SITE_UPDATED realtime ile yenilenir; odak-yenileme kalktı (V93)',()=>{
  const src=read('NativeWebSitem.tsx');
  assert.ok(src.includes("type==='SITE_UPDATED'"),'SITE_UPDATED realtime olayı yüklemeyi tetikler');
  assert.ok(src.includes('useEffect(()=>{void load()},[load])'),'ilk açılış yüklemesi yalnız [load] ile');
  assert.ok(!src.includes('useEffect(()=>{void load()},[load,focused])'),'odak başına tam yenileme V93 ile kalktı');
});

test('Hasta profili PATIENT_MEDIA olaylarında tam yenileme yapmaz (V93)',()=>{
  const src=read('NativePatientProfile.tsx');
  const line=src.split('\n').find(l=>l.includes("TREATMENT_UPDATED'].includes(type)"));
  assert.ok(line,'realtime tam-yenileme tetikleyici satırı bulunmalı');
  assert.ok(!line.includes('PATIENT_MEDIA_CREATED')&&!line.includes('PATIENT_MEDIA_DELETED'),'medya olayları profili tam yenilemez — yalnız medya galerisi tazelenir');
  const media=read('NativePatientMedia.tsx');
  assert.ok(media.includes("['PATIENT_MEDIA_CREATED','PATIENT_MEDIA_DELETED'].includes"),'medya galerisi kendi olaylarını dinliyor (sözleşme korundu)');
});
