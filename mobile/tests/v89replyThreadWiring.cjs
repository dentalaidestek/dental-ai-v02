
// V89 sözleşmeleri: Instagram tarzı yanıt görünürlüğü bağlantısı.
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs');
const social=fs.readFileSync(require.resolve('../src/SocialScreens.tsx'),'utf8');

test('CommentThread bütçe tabanlı görünürlük kullanır (sabit sayı değil)',()=>{
 assert.ok(social.includes('expandVisible({'),'expandVisible çağrısı olmalı');
 assert.ok(social.includes('estimateReplyRowHeight('),'satır yüksekliği tahmini olmalı');
 assert.ok(social.includes('budgetForWindow('),'bütçe ekran boyutundan türetilmeli');
 assert.ok(social.includes('replies.slice(0, visibleCount)'),'görünen sayıda kırpma olmalı');
});

test("'Daha fazlasını gör (N)' satır içi düğmesi var (Instagram davranışı)",()=>{
 assert.ok(social.includes('Daha fazlasını gör ('),'kalan sayı düğmesi olmalı');
 assert.ok(social.includes('replies.length - visibleCount'),'kalan sayı doğru hesaplanmalı');
 assert.ok(social.includes('Daha fazla yanıt yükle'),'sunucu sayfası düğmesi kalmalı');
});

test('sunucudan gelen sayfa bütçeye göre kırpılır — hepsi birden render edilmez',()=>{
 // more(): expandVisible 0'dan hesaplanır (fetched sayfa bütçeye sığan kadar)
 assert.ok(social.includes('visibleCount: 0,'),'more() sonrası görünürlük sıfırdan bütçeyle hesaplanmalı');
 assert.ok(social.includes('setVisibleCount(expanded.visibleCount);'),'expandVisible sonucu uygulanmalı');
});

test('iyimser yanıt (pendingReply) görünür sayıya eklenir — gizli kalmaz',()=>{
 assert.ok(social.includes('Math.max(v, merged.length)'),'yeni yanıt görünürlüğü aşmalı');
});

test('yanıt silinince görünürlük kısılır (taşma yok)',()=>{
 assert.ok(social.includes('Math.min(k, nextReplies.length)'),'silinmede görünürlük kısılmalı');
});
