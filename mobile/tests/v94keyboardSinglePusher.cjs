// V94 sözleşme testleri (V98 ile güncellenen klavye bölümü):
// (1) Klavye itmesi ARTIK ÖLÇÜLMÜŞTÜR (V98 — Instagram/WhatsApp yaklaşımı;
//     kullanıcı: 'günlerdir düzeltemiyorum, onlarda bu sorun yok'). Kök shim
//     (App.tsx RootKeyboardShim) sahipli olmayan ekranları useKeyboardOverlap
//     ile iter; sohbet ekranları (Danışmanlık, KlinikArkadaşım, Akademik AI)
//     kendi composer'larında ölçülmüş örtüşmeyle iter ve klavye sahipliğini
//     alır (çift itme imkansız — V93 zıplamasının kalıcı kapanışı).
// (2) Ölçüm tek kaynağı useKeyboardOverlap: kök yükseklik (onLayout) − klavye
//     screenY (keyboardDidShow). Kör yükseklik itmesi YOK.
// (3) Danışmanlıklar listesi: okunmamış sayacı KIRMIZI DAİRE rozeti (KlinikArkadaşım
//     ve Mesajlar sekmesiyle aynı #D92D20, 22px daire, 99+ tavan — V98 kullanıcı
//     isteği: 'mesaj kartının köşesinde aynı boyutta küçük kırmızı daire, sağ üst').
// (4) Danışmanlıklar listesi: ilk ekranda ~6 görüşme + metin biraz büyük
//     (avatar 46, paddingVertical 12, ad 16pt, meta 11pt, önizleme 14pt).
// (5) app.json versionCode 99 — Actions artifact adı dental-ai-beta-V99
//     ile eşleşir.
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const read=file=>fs.readFileSync(path.join(__dirname,'../src/'+file),'utf8');

test('Klavyeyi ölçülmüş örtüşme iter; kör yükseklik yok; çift itme engeli korunur (V98)',()=>{
  const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  assert.ok(app.includes('RootKeyboardShim'),'App.tsx kök shim içerir (sahiplik olmayan ekranlar için yedek itici)');
  assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'shim klavye açıkken kök padding uygular');
  assert.ok(app.includes('getKeyboardPushOwner()===""'),'V97: Stack sohbeti klavyenin sahibiyken shim itmez');
  assert.ok(app.includes('useKeyboardOverlap'),'V98: kök shim ölçülmüş örtüşme kancasını kullanır');
  const hook=read('useKeyboardOverlap.ts');
  assert.ok(/export function useKeyboardOverlap/.test(hook),'ölçüm kancası tek doğruluk kaynağı');
  assert.ok(hook.includes('measureInWindow')&&hook.includes('screenY'),'V99: örtüşme kökün MUTLAK alt kenarı (measureInWindow) ve klavye screenY ile ÖLÇÜLÜR');
  const modern=read('ModernScreens.tsx'),clinic=read('ClinicScreens.tsx'),composer=read('NativeAcademicComposer.tsx');
  assert.ok(modern.includes('setKeyboardPushOwner(chatOwner)'),'V97+: Danışmanlık sohbeti klavye sahipliği alınır');
  assert.ok(modern.includes('chatKbOpen?chatKbOverlap+chatNavInset:chatNavInset'),'V98 Danışmanlık: klavye açıkken ÖLÇÜLMÜŞ örtüşme, kapalıyken nav inset');
  assert.ok(clinic.includes('setKeyboardPushOwner(chatOwner)'),'V97+: Klinik sohbeti klavye sahipliği alınır');
  assert.ok(clinic.includes('kbOpen ? kbOverlap + navBottomInset : navBottomInset'),'V98 Klinik: klavye açıkken ÖLÇÜLMÜŞ örtüşme, kapalıyken nav inset');
  assert.ok(!composer.includes('useKeyboardOverlap')&&!composer.includes('useKeyboardInset'),'V98: akademik composer klavye dinlemez — inset ekranından prop ile gelir');
  assert.ok(composer.includes('bottomInset'),'V98: akademik composer bottomInset prop\'unu uygular (ekrandan ölçülmüş)');
});

test('Danışmanlıklar listesinde okunmamış sayacı kırmızı daire rozettir (V98 kullanıcı isteği)',()=>{
  const modern=read('ModernScreens.tsx');
  // 'mesaj bildirim sayacı mesaj kartının köşesinde aynı boyutta küçük bir kırmızı
  // daire içine alsın, sağ üst köşede dursun' — KlinikArkadaşım/ClinicScreens ve
  // Mesajlar sekmesiyle AYNI tasarım: #D92D20, 22px daire, beyaz 11pt, 99+ tavan.
  assert.ok(modern.includes('unreadBadge'),'rozet stili tanımlı olmalı');
  assert.ok(modern.includes('backgroundColor:"#D92D20"'),'rozet kırmızı olmalı (Mesajlar sekmesi + KlinikArkadaşım ile aynı)');
  assert.ok(modern.includes('"99+"'),'rozet 99+ tavanı uygulamalı (Instagram/WhatsApp standardı)');
  assert.ok(!modern.includes('fontWeight:"900"}}>{Number(item.unread_count'),'eski düz lacivert sayaç metni kalmadı');
});

test('Danışmanlıklar ~6 satır görünür; metin biraz büyük (V94)',()=>{
  const modern=read('ModernScreens.tsx');
  assert.ok(modern.includes('paddingVertical:12,marginBottom:8'),'satır padding 12 / satır arası 8');
  assert.ok(modern.includes('fontSize:16,lineHeight:22'),'ad 16pt');
  assert.ok(modern.includes('fontSize:11,lineHeight:15'),'meta 11pt');
  assert.ok(modern.includes('fontSize:14,lineHeight:18'),'önizleme 14pt');
  assert.ok(modern.includes('height:46,width:46,borderRadius:23'),'avatar 46px');
  assert.ok(!modern.includes('height:38,width:38,borderRadius:19'),'eski 38px avatar kalmadı');
});

test('app.json versionCode ≥94 (V102: mevcut sürüm damgası 102/0.2.25)',()=>{
  const conf=JSON.parse(fs.readFileSync(path.join(__dirname,'../app.json'),'utf8'));
  assert.ok(conf.expo.android.versionCode>=94,'versionCode en az 94 olmalı (V94 artifact dental-ai-beta-V94; V102=102)');
  assert.ok(['0.2.17','0.2.18','0.2.19','0.2.20','0.2.21','0.2.22','0.2.23','0.2.24','0.2.25'].includes(conf.expo.version),'sürüm etiketi 0.2.17 (V94) … 0.2.25 (V102)');
});
