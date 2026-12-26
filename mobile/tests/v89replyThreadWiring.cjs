
// V89→V91 sözleşmeleri: Instagram tarzı yanıt görünürlüğü bağlantısı.
// V89 kademeli ('Daha fazlasını gör (N)') düğme dönemiydi; V91 (kullanıcı
// isteği) görünür sayıyı bölüme sığana OTOMATİK yaptı. V91-düzeltme: gizli
// kalanlar 'Diğer yanıtları gör (N)' ile alan-kadar açılır (tek tek değil);
// dev 'Daha fazla yanıt yükle' düğmesi kalktı.
// Bu dosya şimdi V91'i doğrular; V89 modül davranış testleri
// v89replyVisibility.cjs'te (autoVisibleCount eklenerek) yaşamaya devam eder.
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs');
const social=fs.readFileSync(require.resolve('../src/SocialScreens.tsx'),'utf8');
// Düğme-yok denetimi yorum ayıklanmış kaynak üstünde (kalan geçişler
// tarihsel açıklama yorumları; kod sözleşmesi string literal'de aranır).
const socialCode=social.replace(/\/\*[\s\S]*?\*\//g,'').replace(/(^|[^:"'`])\/\/[^\n]*/g,'$1');

test('CommentThread alan-bütçeli görünürlük kullanır (sabit sayı değil)',()=>{
 assert.ok(social.includes('autoVisibleCount({'),'autoVisibleCount çağrısı olmalı');
 assert.ok(social.includes('estimateReplyRowHeight('),'satır yüksekliği tahmini olmalı');
 assert.ok(social.includes('budgetForWindow('),'bütçe ekran boyutundan türetilmeli');
 assert.ok(social.includes('replies.slice(0, visibleCount)'),'görünen sayıda kırpma olmalı');
});

test('V91: eski kademeli etiket ve dev yükleme düğmesi YOK — akış otomatik',()=>{
 // Düğme VARSA JSX metni/string literal olarak koda girer; yorumlar sayılmaz.
 // ('Daha fazlasını gör' ESKİ etiket; yeni düğme 'Diğer yanıtları gör (N)'.)
 assert.ok(!/>Daha fazlasını gör/.test(socialCode),'kademeli düğme kaldırılmalı');
 assert.ok(!/'Daha fazla yanıt yükle'/.test(socialCode),'yükleme düğmesi kaldırılmalı');
 assert.ok(social.includes('visibleCount >= replies.length'),'dolunca sayfa tetiklenmeli');
});

test('more() sayfayı bütçeye göre açar VE görünürlüğü asla küçültmez',()=>{
 // V91-düzeltme: floor (prev) — yeni sayfa gelse de açılmış satırlar kapanmaz.
 assert.ok(social.includes('setVisibleCount((prev) => {'),'görünürlük fonksiyonel set ile uygulanmalı');
 assert.ok(social.includes('visibleCount: prev,'),'floor: önceki görünürlük korunmalı');
 assert.ok(social.includes('expandedCount = merged.length;'),'hesap hatasında fallback: fetch edilenlerin tümü (yanıt kaybolmaz)');
});

test('iyimser yanıt (pendingReply) görünür sayıya eklenir — gizli kalmaz',()=>{
 assert.ok(social.includes('Math.max(v, merged.length)'),'yeni yanıt görünürlüğü aşmalı');
});

test('yanıt silinince görünürlük kısılır (taşma yok)',()=>{
 assert.ok(social.includes('Math.min(k, nextReplies.length)'),'silinmede görünürlük kısılmalı');
});
