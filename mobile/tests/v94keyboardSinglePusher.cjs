// V94 sözleşme testleri:
// (1) Klavyeyi yalnızca App.tsx RootKeyboardShim iter (V82 sözleşmesi — tek
//     itici; Android 15 edge-to-edge + Expo 54'te pencere klavye için
//     küçülmez, V82 teşhisi). Ekran bazlı klavye yüksekliği padding'i
//     shim'in ÜSTÜNE biner; V93'te bu ikili itme "mesaj kutusu yukarı
//     zıplıyor" hatasının asıl köküydü.
// (2) Danışmanlık sohbeti (ModernScreens) ve KlinikArkadaşım sohbeti
//     (ClinicScreens): klavye AÇIKKEN pad 0 (shim iter), KAPALIYKEN pad =
//     nav çubuğu inset (V89 sözleşmesi geri geldi).
// (3) Akademik composer kendi klavye padding UYGULAMAZ (footer 8px kalır).
// (4) Danışmanlıklar listesi: ilk ekranda ~6 görüşme + metin biraz büyük
//     (avatar 46, paddingVertical 12, ad 16pt, meta 11pt, önizleme 14pt) —
//     kullanıcı isteği: "görünüm olarak 6 tane gözükecek, mesajlarda biraz
//     büyütecektik".
// (5) app.json versionCode 94 — Actions artifact adı dental-ai-beta-V94
//     ile eşleşir.
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const read=file=>fs.readFileSync(path.join(__dirname,'../src/'+file),'utf8');

test('Klavyeyi yalnızca kök shim iter; ekranlar üstüne ek itme yapmaz (V94)',()=>{
  const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  assert.ok(app.includes('RootKeyboardShim'),'App.tsx kök shim içerir (V97: sahipli olmayan ekranlar için)');
  assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'shim klavye açıkken kök padding uygular');
  assert.ok(app.includes('getKeyboardPushOwner()===""'),'V97: Stack sohbeti klavyenin sahibiyken shim itmez');
  const modern=read('ModernScreens.tsx'),clinic=read('ClinicScreens.tsx'),composer=read('NativeAcademicComposer.tsx');
  // V97: kullanıcı cihazında V94 pad-0 sözleşmesi composer'ı klavyenin altında
  // bıraktı (V89: kök padding Stack'e güvenilir ulaşmaz). Stack sohbetleri tekrar
  // KENDİ iter (gerçek yükseklik) + klavye sahipliği alır; shim çift itmez.
  assert.ok(modern.includes('chatKbPad>0?chatKbPad:chatNavInset'),'V97 Danışmanlık: klavye açıkken GERÇEK yükseklik, kapalıyken nav inset');
  assert.ok(modern.includes('setKeyboardPushOwner(chatOwner)'),'V97 Danışmanlık: klavye sahipliği alınır');
  assert.ok(clinic.includes('kbPad > 0 ? kbPad : navBottomInset'),'V97 Klinik: klavye açıkken GERÇEK yükseklik, kapalıyken nav inset');
  assert.ok(clinic.includes('setKeyboardPushOwner(chatOwner)'),'V97 Klinik: klavye sahipliği alınır');
  assert.ok(!composer.includes('useKeyboardInset'),'Akademik composer klavye kancası kullanmaz (kök shim yeter)');
  assert.ok(!composer.includes('paddingBottom:kbInset'),'Akademik composer footer klavye padding alamaz');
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

test('app.json versionCode ≥94 (V94+: mevcut sürüm damgası V97 ile 97/0.2.20)',()=>{
  const conf=JSON.parse(fs.readFileSync(path.join(__dirname,'../app.json'),'utf8'));
  assert.ok(conf.expo.android.versionCode>=94,'versionCode en az 94 olmalı (V94 artifact dental-ai-beta-V94; V95=95)');
  assert.ok(['0.2.17','0.2.18','0.2.19','0.2.20'].includes(conf.expo.version),'sürüm etiketi 0.2.17 (V94), 0.2.18 (V95), 0.2.19 (V96) veya 0.2.20 (V97)');
});
