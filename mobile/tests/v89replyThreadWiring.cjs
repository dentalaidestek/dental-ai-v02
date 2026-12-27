
// V89→V92 sözleşmeleri: Instagram tarzı yanıt görünürlüğü bağlantısı.
// V89 kademeli ('Daha fazlasını gör (N)') düğme dönemiydi; V91 (kullanıcı
// isteği) görünür sayıyı bölüme sığana OTOMATİK yaptı. V91-düzeltme: gizli
// kalanlar 'Diğer yanıtları gör (N)' ile açılır (tek tek değil). V92:
// asgari 3 adım (birer birer AÇILMAZ), 30'lu sayfa + prefetch ('geç
// açılıyor' bitti), thread sonunda 'Yanıtları gizle' (Instagram).
// Bu dosya V92'yi doğrular; modül davranış testleri v89replyVisibility.cjs'te
// (autoVisibleCount + MIN_STEP_VISIBLE + REPLY_PAGE_LIMIT) yaşamaya devam eder.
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

test('V92: eski kademeli etiket ve dev yükleme düğmesi YOK — akış otomatik',()=>{
 // Düğme VARSA JSX metni/string literal olarak koda girer; yorumlar sayılmaz.
 // ('Daha fazlasını gör' ESKİ etiket; yeni düğme 'Diğer yanıtları gör (N)'.)
 assert.ok(!/>Daha fazlasını gör/.test(socialCode),'kademeli düğme kaldırılmalı');
 assert.ok(!/'Daha fazla yanıt yükle'/.test(socialCode),'yükleme düğmesi kaldırılmalı');
 assert.ok(social.includes('visibleCount >= replies.length'),'dolunca sayfa tetiklenmeli');
 // V92 hız sözleşmeleri: 30'lu sayfa, son-2-satır prefetch, asgari-3 etiketi.
 assert.ok(social.includes('REPLY_PAGE_LIMIT'),'sayfa boyutu REPLY_PAGE_LIMIT (30) olmalı');
 assert.ok(social.includes('replies.length - visibleCount <= 2'),'son-2-satır prefetch kolu olmalı');
 assert.ok(social.includes('accessibilityLabel="Yanıtları gizle"'),'thread sonunda gizleme düğmesi olmalı');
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
