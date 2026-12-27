// V88 sözleşme testleri:
// (1) YANIT AKIŞI (kullanıcı: 'yanıtım yorum gibi gitti, sonra kayboldu;
//     yanıt sayısı anında güncellenmedi'): yanıtlar üst düzey yorum
//     listesine ASLA eklenmez; kök sunucunun döndürdüğü parent_id'den
//     çözülür (draft.link'ten değil); PUBLISHED yanıt pendingReply ile
//     ilgili thread içinde ANINDA görünür; kök satırının reply_count'u
//     +1 artar. PENDING yanıt iyimser gösterilmez (denetim sonrası).
// (2) ALT GEZİNME ÇUBUĞU (kullanıcı: 'mesaj kutusu telefonun alt çubuğu
//     altında eziliyor'): App.tsx kök shim'i klavye kapalıyken de bottom
//     inset kadar padding uygular (useSafeAreaInsets → max(kbPad, inset)).
// (3) Yorum menüsünde 'Metni kopyala' (kullanıcı isteği: 'kopyala yazması yeterli').
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('path');

const social=fs.readFileSync(require.resolve('../src/SocialScreens.tsx'),'utf8');
const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');

test('yanıt üst düzey listeye eklenmez — yalnız PUBLISHED üst yorumlar',()=>{
 // send bloğundaki anında-ekleme: parent_id === null şartına bağlı
 const sendAt=social.indexOf('async function send() {');
 const sendBlock=social.slice(sendAt,social.indexOf('function beginReply'));
 assert.ok(sendBlock.includes('if (createdParentId === null)'),'üst listeye ekleme yalnız kök yorumda olmalı');
 assert.ok(sendBlock.includes('setItems((v) => (v.some((x) => x.id === created.id) ? v : [...v, created]))'),'kök yorum anında listeye eklenmeli');
 // V87 hatası geri gelmesin: koşulsuz setItems ekleme yasak
 assert.ok(!/\]\)\);\s*\/\/\s*Kök yorumun yanıt sayacı/.test(sendBlock),'koşulsuz yanıt ekleme kalmamalı');
});

test('kök kimliği sunucunun parent_id alanından çözülür (draft.link değil)',()=>{
 const sendAt=social.indexOf('async function send() {');
 const sendBlock=social.slice(sendAt,social.indexOf('function beginReply'));
 assert.ok(sendBlock.includes('created.parent_id'),'kök sunucu parent_id üzerinden alınmalı');
 assert.ok(!sendBlock.includes('replyParent'),'draft.link tabanlı kök çıkarımı olmamalı (V87 hatası)');
 assert.ok(sendBlock.includes('autoOpenRef.current = rootId'),'autoOpen kökü işaret etmeli');
});

test('PUBLISHED yanıt pendingReply ile thread içinde anında görünür',()=>{
 assert.ok(social.includes('pendingReply?.')||social.includes('pendingReply &&'),"'pendingReply prop'u olmalı'");
 const effectAt=social.indexOf('pendingReply &&');
 const effect=social.slice(effectAt-200,effectAt+700);
 assert.ok(effect.includes('status === "PUBLISHED"'),'iyimser yanıt yalnız PUBLISHED olmalı');
 assert.ok(effect.includes('setOpen(true)'),'thread otomatik açılmalı');
 assert.ok(effect.includes('setReplies'),'yanıt thread listesine eklenmeli');
 assert.ok(social.includes("created.status === 'PUBLISHED') setPendingReply(created)"),'send yalnız PUBLISHED yanıt için pendingReply set etmeli');
});

test('V89: kök shim klavye-yalnızdır; nav inset COMPOSER seviyesindedir (V88 kök yaklaşımı kanıtla çürütüldü)',()=>{
 // V88'deki kök-level bottom inset Stack native fragment'e güvenilir
 // aktarılmıyordu (kullanıcı SS'si V88 sonrası da ezik). V89'da kök shim
 // V82 sözleşmesine döndü (klavye AÇIKKEN padding), nav çubuğu inset'i
 // composer'ın kendi wrapper'ında uygulanır.
 assert.ok(!app.includes('useSafeAreaBottomInset'),'kökte inset hook olmamalı (Stack güvenilmez)');
 assert.ok(app.includes('kbPad?{paddingBottom:kbPad}'),'kök padding yalnız klavye açıkken');
 const modern=fs.readFileSync(require.resolve('../src/ModernScreens.tsx'),'utf8');
 assert.ok(modern.includes('chatNavInset'),'Vaka Görüşmesi nav inset almalı');
 assert.ok(modern.includes('marginBottom:chatPad'),'Vaka Görüşmesi composer pad uygulanmalı');
 const clinic=fs.readFileSync(require.resolve('../src/ClinicScreens.tsx'),'utf8');
 assert.ok(clinic.includes('navBottomInset'),'KlinikArkadaşım nav inset almalı');
 assert.ok(clinic.includes('marginBottom: composePad'),'KlinikArkadaşım composer pad uygulanmalı');
 // V98: Stack sohbetlerinde itme EKRANDA, ÖLÇÜLMÜŞ klavye örtüşmesiyle
 // (useKeyboardOverlap: rootHeight − klavye screenY; klavye sahipliği alınır,
 // kök shim bu ekranlarda kendini geri çeker). Android 15 edge-to-edge'de tam
 // klavye yüksekliği, adjustResize'li cihazlarda ~0 (çift itme imkansız).
 assert.ok(modern.includes('chatKbOpen?chatKbOverlap+chatNavInset:chatNavInset'),'V98: klavye açıkken ölçülmüş örtüşme, değilse nav inset');
 assert.ok(clinic.includes('kbOpen ? kbOverlap + navBottomInset : navBottomInset'),'V98: klavye açıkken ölçülmüş örtüşme, değilse nav inset');
});

test("yorum menüsünde 'Metni kopyala' vardır (yanıtı tek başına saklama)",()=>{
 assert.ok(social.includes('"Kopyala"'),'menüde Kopyala olmalı (kısa etiket)');
 assert.ok(social.includes('setStringAsync'),'expo-clipboard setStringAsync kullanılmalı');
 assert.ok(social.includes('expo-clipboard'),'expo-clipboard kullanılmalı (RN Clipboard deprecated)');
 // Android 3 buton kısıtına uyum: ana menüde Sil YOKSA kopyala ana menüde;
 // Sil VARSA kopyala Sil onay adasındadır.
 assert.ok(social.includes('...(!item.owned && !canDeleteOthers'),'Sil yoksa kopyala ana menüde');
 assert.ok(social.includes('Yorum silinsin mi?'),'Sil onay adası olmalı');
 const confirmAt=social.indexOf('Yorum silinsin mi?');
 const confirmBlock=social.slice(confirmAt,confirmAt+1200);
 assert.ok(confirmBlock.includes('"Kopyala"'),'Sil onayında kopyala sunulmalı (sahibi senaryosu)');
 assert.ok(confirmBlock.includes('destructive'),'Sil butonu destructive olmalı');
});
