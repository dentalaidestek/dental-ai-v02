
// V91 sözleşmeleri: Instagram tarzı OTOMATİK yanıt görünürlüğü — açılışta
// bütçeye sığan kadar yanıt kendiliğinden görünür (autoVisibleCount),
// gizli kalanlar 'Diğer yanıtları gör (N)' ile alan-kadar açılır (TEK TEK
// değil — expandVisible), sayfa bitince yenisi sonsuz akışla çekilir.
// Dev 'Daha fazla yanıt yükle' düğmesi ve kademeli 'Daha fazlasını gör
// (4→3→2→1)' YOKTUR (kullanıcı isteği, 26 Aralık SS'leri; V91-düzeltme:
// 'diğer yanıtları gör' düğmesi GERİ — 500 yanıt hepsi birden ekrana gelmez).
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs');
const social=fs.readFileSync(require.resolve('../src/SocialScreens.tsx'),'utf8');
// V91 düğme-yok doğrulamaları YORUMLARLA karışmamalı: kaynakta kalan tek
// 'Daha fazlasını gör' geçişleri tarihsel açıklama yorumlarıdır. Kod sözleşmesi
// yorum ayıklandıktan sonra denetlenir (string literal / JSX metni).
const socialCode=social.replace(/\/\*[\s\S]*?\*\//g,'').replace(/(^|[^:"'`])\/\/[^\n]*/g,'$1');
const stripComments=(src)=>src.replace(/\/\*[\s\S]*?\*\//g,'').replace(/(^|[^:"'`])\/\/[^\n]*/g,'$1');

test('CommentThread alan-bütçeli OTOMATIK görünürlük kullanır (sabit sayı değil)',()=>{
 assert.ok(social.includes('autoVisibleCount({'),'autoVisibleCount çağrısı olmalı');
 assert.ok(social.includes('estimateReplyRowHeight('),'satır yüksekliği tahmini olmalı');
 assert.ok(social.includes('budgetForWindow('),'bütçe ekran boyutundan türetilmeli');
 assert.ok(social.includes('replies.slice(0, visibleCount)'),'görünen sayıda kırpma olmalı');
});

test("'Diğer yanıtları gör (N)' GERİ — tek tek değil alan kadar; eski etiketler ve dev düğme YOK",()=>{
 // V91-düzeltme (kullanıcı: 'diğer yanıtları gör kısmını niye kaldırıyorsun
 // — 500 yanıt olsa hepsi ekranda mı duracak'): gizli kalanlar için düğme
 // ZORUNLU — yoksa gizli yanıtlara erişim tamamen kapanırdı (thread içinde
 // bağımsız kaydırma yok). Eski kademeli 'Daha fazlasını gör' etiketi ve
 // dev 'Daha fazla yanıt yükle' düğmesi YOKTUR; yeni düğme 'Diğer yanıtları
 // gör (N)' — basınca expandVisible BÜTÇE KADAR ekler (tek tek değil).
 // Denetim YORUM AYIKLANMIŞ kaynak üstünde: kalan geçişler tarihsel
 // açıklamalardır, kod sözleşmesi (string literal / JSX metni) aranır.
 assert.ok(!/>Daha fazlasını gör/.test(socialCode),'eski kademeli etiket kalmamalı');
 assert.ok(!/'Daha fazlasını gör \('/.test(socialCode),'eski template-literal metni kalmamalı');
 assert.ok(!/'Daha fazla yanıt yükle'/.test(socialCode),'dev yükleme düğmesi kalmamalı');
 assert.ok(!/"Daha fazla yanıt yükle"/.test(socialCode),'title biçiminde de kalmamalı');
 assert.ok(!/"Daha fazla yanıt göster"/.test(socialCode),'eski erişilebilirlik etiketi kalmamalı');
 assert.ok(social.includes('replies.length > visibleCount && ('),'gizli yanıt varken düğme görünmeli');
 assert.ok(social.includes('expandVisible({'),'basınca bütçe kadar açılmalı (tek tek değil)');
 assert.ok(social.includes('`Diğer yanıtları gör (${replies.length - visibleCount}) ⌄`'),'kalan sayacı gösteren düğme metni olmalı');
 assert.ok(social.includes('accessibilityLabel="Diğer yanıtları göster"'),'erişilebilirlik etiketi olmalı');
});

test('sonsuz akış: görünen doldu VE sayfa varsa more() kendiliğinden çekilir',()=>{
 // (a) kolu: open + !busy + next + visibleCount>=replies.length → more()
 assert.ok(social.includes('visibleCount >= replies.length'),'dolunca yeni sayfa tetiklenmeli');
 assert.match(social,/if \(!busy && next && visibleCount >= replies\.length\) \{\s*void more\(\);/,'sayfa otomatik çekilmeli');
 // (b) kolu: fetch edilen ama gizli kalan varsa bütçeyle yeniden hesap
 // (silme sonrası alttaki gizli yanıt yukarı kayar).
 assert.match(social,/if \(visibleCount < replies\.length\) \{/,'bollukta yeniden hesap kolu olmalı');
});

test('more() sayfayı bütçeye göre açar VE mevcut görünürlüğü asla küçültmez',()=>{
 // V91-düzeltme: fonksiyonel set + floor (prev) — sonsuz-akış yeni sayfa
 // çektiğinde açılmış satırlar kapanmaz (500 yanıt hepsi birden görünmez;
 // iyimser yanıt asla gizlenmez).
 assert.ok(social.includes('setVisibleCount((prev) => {'),'görünürlük fonksiyonel set ile uygulanmalı');
 assert.ok(social.includes('visibleCount: prev,'),'floor: önceki görünürlük korunmalı (asla küçülmez)');
 assert.ok(social.includes('expandedCount = merged.length;'),'hesap hatasında fallback: hepsi görünür (yanıt kaybolmaz)');
});

test('iyimser yanıt (pendingReply) görünür sayıya eklenir — gizli kalmaz',()=>{
 assert.ok(social.includes('Math.max(v, merged.length)'),'yeni yanıt görünürlüğü aşmalı');
});

test('yanıt silinince görünürlük kısılır (taşma yok)',()=>{
 assert.ok(social.includes('Math.min(k, nextReplies.length)'),'silinmede görünürlük kısılmalı');
});

test('kök yorum listesinde Diğer yorumlar düğmesi yok — onEndReached sonsuz akış',()=>{
 // Düğme VARSA 'title="Diğer yorumlar"' olarak koda girerdi; yorum ayıklanır.
 assert.ok(!/title="Diğer yorumlar"/.test(socialCode),'manuel sayfa düğmesi kaldırılmalı');
 assert.ok(social.includes('onEndReached={() => {'),'liste sonuna yaklaşınca otomatik yüklemeli');
 assert.ok(social.includes('onEndReachedThreshold={0.4}'),'yaklaşım eşiği tanımlı olmalı');
});

test('Danışmanlıklar: ＋ karesi yalnız Uzman Bul — İlan Bul menüsü kalktı',()=>{
 const modernRaw=fs.readFileSync(require.resolve('../src/ModernScreens.tsx'),'utf8');
 const modern=stripComments(modernRaw);
 // V90'daki 3 seçenekli Alert menü kalktı; ＋ doğrudan Uzman Dizini'ne gider.
 assert.ok(!modern.includes('Ne arıyorsun?'),'＋ menüsü kaldırılmalı');
 assert.ok(!modern.includes('"İlan Bul"'),'Danışmanlıklar ＋\'sında İlan Bul olmamalı');
 assert.match(modern,/accessibilityLabel="Uzman bul" onPress=\{\(\)=>navigation\.navigate\("ExpertDirectory"\)\}/,'＋ Uzman Dizini\'ne gitmeli');
 // Çöp kutusu (silinen görüşmeler) Filtreler satırına taşındı.
 const row=modern.slice(modern.indexOf('accessibilityLabel="Filtreler"'),modern.indexOf('{filtersOpen&&'));
 assert.ok(row.includes('DeletedChatsIconButton'),'çöp kutusu Filtreler satırında olmalı');
 // Arama satırı yalın kalmalı: arama + tek satır; ＋ ve çöp kutusu yok.
 const searchRow=modernRaw.slice(modernRaw.indexOf('Sohbetlerde ara'),modernRaw.indexOf('accessibilityLabel="Filtreler"'));
 assert.ok(!stripComments(searchRow).includes('DeletedChatsIconButton'),'arama satırında çöp kutusu olmamalı');
 assert.ok(!stripComments(searchRow).includes('＋'),'arama satırında ＋ olmamalı');
});

test('KlinikArkadaşım: Sohbette ara + ＋ yalnız İlan Bul (ClinicFriendHome)',()=>{
 const clinic=fs.readFileSync(require.resolve('../src/ClinicScreens.tsx'),'utf8');
 const list=clinic.slice(clinic.indexOf('export function ClinicChatList('),clinic.indexOf('export function ClinicChatCompose('));
 assert.ok(list.includes('Sohbette ara'),'arama kutusu olmalı');
 assert.ok(list.includes('accessibilityLabel="İlan bul"'),'＋ erişilebilirlik etiketi İlan bul olmalı');
 assert.ok(list.includes('navigation.navigate("ClinicFriendHome")'),'＋ ClinicFriendHome\'a gitmeli');
 assert.ok(!list.includes('ExpertDirectory'),'KlinikArkadaşım ＋\'sında uzman arama olmamalı');
 // Arama gerçekten filtreliyor: visibleConversations listede kullanılıyor.
 assert.ok(list.includes('visibleConversations.map'),'liste arama sonucuyla render edilmeli');
 assert.ok(list.includes('toLocaleLowerCase("tr-TR")'),'arama Türkçe yereli duyarlı olmalı');
});
