// V89 replyVisibility — DAVRANIŞ testleri: modül transpile edilip GERÇEKTEN
// çalıştırılır (kaynak regex'i değil). Kullanıcının tarif ettiği Instagram
// davranışı: "bazen 8 yanıt gözüküyor bazen 3 — bölüme sığabilen sayı
// yanıt uzunluğuna göre değişiyor; kalanlar 'daha fazlasını gör'".
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const ts=require('typescript');
const fs=require('fs'),path=require('path'),vm=require('vm');

const src=fs.readFileSync(path.join(__dirname,'..','src','replyVisibility.ts'),'utf8');
const js=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
const sandbox={exports:{}};
vm.runInNewContext(js,sandbox,{filename:'replyVisibility.js'});
const R=sandbox.exports;

test('kısa yanıtlardan ~8 sığar (Instagram SS paritesi: 8 yanıt)',()=>{
 const budget=R.budgetForWindow(720); // ~420-32=388
 // 388/52 ≈ 7.46 → 7 kısa yanıt (satır baz 52) sığar
 const heights=Array.from({length:20},()=>R.estimateReplyRowHeight(10)); // kısa
 const out=R.expandVisible({visibleCount:0,totalCount:20,heights,budget});
 assert.ok(out.visibleCount>=6&&out.visibleCount<=8,`kısa: ${out.visibleCount} (beklenen 6-8)`);
 assert.equal(out.hiddenCount,20-out.visibleCount);
});

test('uzun yanıtlardan 3-4 sığar (Instagram SS paritesi: 3 yanıt)',()=>{
 const budget=R.budgetForWindow(720);
 const heights=Array.from({length:20},()=>R.estimateReplyRowHeight(120)); // ~3 satır metin
 const out=R.expandVisible({visibleCount:0,totalCount:20,heights,budget});
 assert.ok(out.visibleCount>=3&&out.visibleCount<=5,`uzun: ${out.visibleCount} (beklenen 3-5)`);
});

test('kısa > uzun: bütçe aynı, sığan sayı metne göre değişir (özgün istek)',()=>{
 const budget=R.budgetForWindow(720);
 const short=R.expandVisible({visibleCount:0,totalCount:50,heights:Array.from({length:50},()=>R.estimateReplyRowHeight(8)),budget}).visibleCount;
 const long=R.expandVisible({visibleCount:0,totalCount:50,heights:Array.from({length:50},()=>R.estimateReplyRowHeight(150)),budget}).visibleCount;
 assert.ok(short>long,`kısa(${short}) > uzun(${long}) olmalı`);
});

test("'Daha fazlasını gör' kademeli: her basışta bütçe kadar eklenir, sayaç azalır",()=>{
 const budget=R.budgetForWindow(720);
 const heights=Array.from({length:30},()=>R.estimateReplyRowHeight(20));
 let v=R.expandVisible({visibleCount:0,totalCount:30,heights,budget});
 const first=v.visibleCount;
 assert.ok(first<30,'ilk turda hepsi görünmemeli');
 assert.equal(v.hiddenCount,30-first);
 const second=R.expandVisible({visibleCount:first,totalCount:30,heights,budget});
 assert.ok(second.visibleCount>first,'her basışta artmalı');
 assert.equal(second.hiddenCount,30-second.visibleCount);
 // son tur: hepsi görünür, hidden 0
 let cur=second.visibleCount,guard=0;
 while(cur<30&&guard++<10){cur=R.expandVisible({visibleCount:cur,totalCount:30,heights,budget}).visibleCount}
 assert.equal(cur,30);
 assert.equal(R.expandVisible({visibleCount:cur,totalCount:30,heights,budget}).hiddenCount,0);
});

test('toplam azsa: hepsi görünür, hidden 0 (2 yanıtlık thread)',()=>{
 const out=R.expandVisible({visibleCount:0,totalCount:2,heights:[52,60],budget:R.budgetForWindow(720)});
 assert.equal(out.visibleCount,2);
 assert.equal(out.hiddenCount,0);
});

test('clampToFetched: görünen fetch edileni aşamaz',()=>{
 assert.equal(R.clampToFetched(12,10),10);
 assert.equal(R.clampToFetched(8,10),8);
 assert.equal(R.clampToFetched(0,0),0);
});

test('bütçe ekran boyutuna göre: tablette en az telefon kadar sığar',()=>{
 const phone=R.budgetForWindow(720),tablet=R.budgetForWindow(1100);
 assert.ok(tablet>=phone,`tablet(${tablet}) >= telefon(${phone})`);
});

test('estimateReplyRowHeight: uzun metin daha yüksek satır',()=>{
 const s=R.estimateReplyRowHeight(10),l=R.estimateReplyRowHeight(200);
 assert.ok(l>s,'uzun metin daha yüksek olmalı');
 assert.ok(R.estimateReplyRowHeight(5,{hasReplyTo:true})>R.estimateReplyRowHeight(5),'Yanıt→ satırı yükseklik ekler');
});

test('boş/garip girdiler: patlamaz, tutarlı döner',()=>{
 // vm sandbox'ı farklı Object.prototype kullanır — deepStrictEqual prototip
 // karşılaştırır; bu yüzden ALAN BAZLI doğrulama (amaç da bu).
 const empty=R.expandVisible({visibleCount:0,totalCount:0,heights:[],budget:100});
 assert.equal(empty.visibleCount,0);assert.equal(empty.hiddenCount,0);
 assert.equal(R.expandVisible({visibleCount:0,totalCount:5,heights:[],budget:1000}).visibleCount,5);
 assert.ok(R.budgetForWindow(0)>=420-32,'min bütçe korunur');
});

// V91: autoVisibleCount — kademeli düğmenin yerini alan otomatik görünürlük.
// Kullanıcı isteği: "ilk açılan pencere alanı kadar kaç yorum sığıyorsa o
// kadar açsın" — düğme basmadan, thread açılınca doğrudan.

test('autoVisibleCount: kısa yanıtlardan bütçe kadar otomatik görünür (düğmesiz)',()=>{
 const budget=R.budgetForWindow(720);
 const heights=Array.from({length:20},()=>R.estimateReplyRowHeight(10));
 const out=R.autoVisibleCount({totalCount:20,heights,budget});
 assert.ok(out.visibleCount>=6&&out.visibleCount<=8,`kısa: ${out.visibleCount} (beklenen 6-8)`);
 assert.equal(out.hiddenCount,20-out.visibleCount);
});

test('autoVisibleCount: uzun yanıtta 3-4 sığar — metin uzunluğu belirler',()=>{
 const budget=R.budgetForWindow(720);
 const long=R.autoVisibleCount({totalCount:20,heights:Array.from({length:20},()=>R.estimateReplyRowHeight(120)),budget});
 const short=R.autoVisibleCount({totalCount:20,heights:Array.from({length:20},()=>R.estimateReplyRowHeight(8)),budget});
 assert.ok(long.visibleCount>=3&&long.visibleCount<=5,`uzun: ${long.visibleCount} (beklenen 3-5)`);
 assert.ok(short.visibleCount>long.visibleCount,'kısa > uzun (Instagram davranışı korunur)');
});

test('autoVisibleCount: girdiden gelen görünürlüğü asla AZALTMAZ (hiç kapatma yok)',()=>{
 const budget=R.budgetForWindow(720);
 const heights=Array.from({length:20},()=>R.estimateReplyRowHeight(10));
 // Elle açılmış 12 satır, bütçe 7 sığar → 12 kalır (Instagram: kapanmaz).
 const out=R.autoVisibleCount({totalCount:20,heights,budget,visibleCount:12});
 assert.equal(out.visibleCount,12);
 assert.equal(out.hiddenCount,8);
});

test('autoVisibleCount: toplam azsa hepsi görünür (2 yanıtlık thread)',()=>{
 const out=R.autoVisibleCount({totalCount:2,heights:[52,60],budget:R.budgetForWindow(720)});
 assert.equal(out.visibleCount,2);assert.equal(out.hiddenCount,0);
});

test('autoVisibleCount: boş ve garip girdilerde patlamaz',()=>{
 assert.equal(R.autoVisibleCount({totalCount:0,heights:[],budget:100}).visibleCount,0);
 assert.equal(R.autoVisibleCount({totalCount:5,heights:[],budget:1000}).visibleCount,5);
 assert.equal(R.autoVisibleCount({totalCount:5,heights:[],budget:100}).visibleCount,5);
});

// V92 (kullanıcı, 26 Aralık SS'leri): 'birer birer açılmaz — en az 3';
// 'geç açılıyor — 30'lu sayfa'. Modül sözleşmeleri:
test('V92 MIN_STEP_VISIBLE=3: uzun yanıtlarda bile her basışta EN AZ 3 açılır',()=>{
 const budget=R.budgetForWindow(720);
 // ÇOK uzun yanıtlar: bütçe başına 1 satır düşer — ama asgari adım 3.
 const heights=Array.from({length:20},()=>R.estimateReplyRowHeight(400));
 let v=R.expandVisible({visibleCount:0,totalCount:20,heights,budget}).visibleCount;
 assert.ok(v>=3,`ilk basışta en az 3 olmalı (aldı: ${v})`);
 v=R.expandVisible({visibleCount:v,totalCount:20,heights,budget}).visibleCount;
 assert.ok(v>=6,`ikinci basışta toplam en az 6 olmalı (aldı: ${v})`);
});
test('V92 MIN_STEP_VISIBLE: kalan 3 veya daha azsa HEPSİ açılır',()=>{
 const budget=R.budgetForWindow(720);
 const heights=Array.from({length:8},()=>R.estimateReplyRowHeight(400));
 // 5 görünür, 3 kalan → basış hepsini açmalı (7-8).
 const v=R.expandVisible({visibleCount:5,totalCount:8,heights,budget}).visibleCount;
 assert.equal(v,8);
});
test('V92 REPLY_PAGE_LIMIT=30: sayfa boyutu 30 (sunucu tavanı 50 altında)',()=>{
 assert.equal(R.REPLY_PAGE_LIMIT,30);
 assert.ok(R.REPLY_PAGE_LIMIT<=50,'sunucu limiti 50 — aşmamalı');
});
test('V92 autoVisibleCount: çok uzun yanıtlarda bile açılışta ASGARİ 3 görünür',()=>{
 const budget=R.budgetForWindow(720);
 const heights=Array.from({length:10},()=>R.estimateReplyRowHeight(600));
 const out=R.autoVisibleCount({totalCount:10,heights,budget});
 assert.ok(out.visibleCount>=3,`açılışta en az 3 (aldı: ${out.visibleCount})`);
 assert.equal(out.hiddenCount,10-out.visibleCount);
});
test('V92 autoVisibleCount: kalan 2 yanıtlık thread hepsi görünür (asgari 3 aşmamalı)',()=>{
 const out=R.autoVisibleCount({totalCount:2,heights:[52,52],budget:R.budgetForWindow(720)});
 assert.equal(out.visibleCount,2);
 assert.equal(out.hiddenCount,0);
});
