// V93 sözleşme testleri (V94 ile güncellenen klavye bölümü):
// (1) Klavye ölçümü paylaşılan useKeyboardInset kancasındadır (tek doğruluk
//     kaynağı; Dimensions pencere tahmini ve 150ms yarışı yok). V94: kanca
//     yalnızca AÇIK/KAPALI sinyalidir — itmeyi App.tsx RootKeyboardShim TEK
//     BAŞINA yapar; ekranlar klavye açıkken pad 0 uygular (V93'ün klavye
//     yüksekliği padding'i shim'in üstüne binip 'yukarı zıplama' yapıyordu).
//     Akademik composer kendi klavye padding'ini uygulamaz.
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

test('Klavye inset paylaşılan kancada; itici TEK: kök shim (V93→V94)',()=>{
  const hook=read('useKeyboardInset.ts');
  assert.ok(/export function useKeyboardInset/.test(hook),'paylaşınan kanca dosyası var');
  assert.ok(hook.includes('endCoordinates'),'kanca klavye eventının kendi yüksekliğini kullanır (tahmin yok)');
  assert.ok(hook.includes("Platform.OS !== 'android'"),'iOS KAV zaten itiyor; kanca yalnızca Android dinler');
  assert.ok(!hook.includes('Dimensions.get')&&!hook.includes('Dimensions.addEventListener'),'kancada pencere ölçümü yok');
  const modern=read('ModernScreens.tsx'),clinic=read('ClinicScreens.tsx'),composer=read('NativeAcademicComposer.tsx'),app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  assert.ok(app.includes('RootKeyboardShim'),'App.tsx kök shim var (V97: klavye SAHİBİ olmayan ekranları iter)');
  const owner=read('keyboardPushOwnership.ts');
  assert.ok(/export function setKeyboardPushOwner/.test(owner),'V97 klavye sahiplik modülü var');
  assert.ok(app.includes('getKeyboardPushOwner()===""'),'V97: shim yalnız sahipli ekran olmadığında iter');
  assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'kök padding klavye açıkken uygulanır');
  assert.ok(modern.includes('const chatKbPad=useKeyboardInset()'),'danışmanlık sohbeti paylaşılan kancayı kullanır (açık/kapalı sinyali)');
  assert.ok(clinic.includes('const kbPad = useKeyboardInset()'),'KlinikArkadaşım sohbeti paylaşılan kancayı kullanır (açık/kapalı sinyali)');
  assert.ok(!composer.includes('useKeyboardInset'),'V94: akademik composer klavye kancası KULLANMAZ — kök shim yeter');
  assert.ok(!composer.includes('paddingBottom:kbInset'),"V94: composer footer klavye padding alamaz (cifte itme koku)");
  assert.ok(modern.includes('setKeyboardPushOwner(chatOwner)'),'V97: danışmanlık sohbeti klavye sahipliğini alır');
  assert.ok(modern.includes('chatKbPad>0?chatKbPad:chatNavInset'),'V97: danışmanlık ekranı GERÇEK klavye yüksekliğiyle iter');
  assert.ok(clinic.includes('setKeyboardPushOwner(chatOwner)'),'V97: klinik sohbeti klavye sahipliğini alır');
  assert.ok(clinic.includes('kbPad > 0 ? kbPad : navBottomInset'),'V97: klinik sohbeti GERÇEK klavye yüksekliğiyle iter');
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
