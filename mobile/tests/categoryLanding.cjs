require('./helpers/expoNativeStubs.cjs');
// Kategori ekranı tasarım testi: render edilen bileşen ağacından (toJSON) tasarım sözleşmesi doğrulanır.
// V61 referans tasarım: beyaz üst bar (geri ok + DENTAL AI logosu), açık mavi giriş kartı,
// çizgi ikonlu menü kartları (mavi/nane dönüşümlü), turkuaz chevron, iki katman dalga.
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React,target:ts.ScriptTarget.ES2020}}).outputText,f);
require.extensions['.ts']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,f);

// react CJS'e .default ekle (transpile 'react_1.default' üretiyor) + react-native-svg shim
const {Module}=require('node:module');
require.cache[require.resolve('react')].exports.default=React;
const svgHost={__esModule:true,Svg:p=>React.createElement('SvgView',p),Path:p=>React.createElement('SvgPath',p),Circle:p=>React.createElement('SvgPath',p),Rect:p=>React.createElement('SvgRect',p),Line:p=>React.createElement('SvgLine',p),Polyline:p=>React.createElement('SvgPath',p),Defs:p=>React.createElement('SvgDefs',p),LinearGradient:p=>React.createElement('SvgGrad',p),Stop:p=>React.createElement('SvgStop',p),default:p=>React.createElement('SvgView',p)};
const origResolve=Module._resolveFilename;
Module._resolveFilename=function(request,...rest){if(request==='react-native-svg')return request;return origResolve.call(this,request,...rest)};
require.cache['react-native-svg']={id:'react-native-svg',filename:'react-native-svg',loaded:true,exports:svgHost,children:[],paths:[]};

// App.tsx kaynağından CategoryFeature..Home aralığını al ve sarmala
const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
const start=app.indexOf('function CategoryFeature('),end=app.indexOf('function Home(');
assert.ok(start>0&&end>start,'App.tsx içinde kategori bileşenleri bulunamadı');
const section=app.slice(start,end);
const moduleSrc=`exports.factory=function(ctx){
 const {React,native,CategoryIcon,CategoryWaves,BrandTooth,BackArrowIcon,useNavigation}=ctx;
 const View=native.View,Text=native.Text,ScrollView=native.ScrollView,Pressable=native.Pressable;
 ${section}
 return {CategoryLanding,CategoryFeature};
};`;
const compiled=ts.transpileModule(moduleSrc,{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React,target:ts.ScriptTarget.ES2020}}).outputText;
const exports_={};vm.runInNewContext(compiled,{exports:exports_});
const icons=require('../src/categoryIcons.tsx');
const native={View:p=>React.createElement('View',p),Text:p=>React.createElement('Text',p),ScrollView:p=>React.createElement('ScrollView',p),Pressable:p=>React.createElement('Pressable',p)};
const {CategoryLanding}=exports_.factory({React,native,CategoryIcon:icons.CategoryIcon,CategoryWaves:icons.CategoryWaves,BrandTooth:icons.BrandTooth,BackArrowIcon:icons.BackArrowIcon,useNavigation:()=>({goBack(){},navigate(){}})});

const itemsKlinik=[
 {title:"Program",description:"Günlük planınızı ve yaklaşan etkinliklerinizi yönetin.",icon:"calendar",tint:"#CDE7FE",target:"Program"},
 {title:"Hastalar",description:"Hasta kayıtlarına ve hasta profillerine ulaşın.",icon:"people",tint:"#C7F3F3",target:"Patients"},
 {title:"Diş Şemaları",description:"Hasta seçerek mevcut diş şeması ve tedavi kayıtlarını açın.",icon:"tooth",tint:"#C7E4FE",target:"ToothChart"},
 {title:"Sesli Muayene",description:"Mevcut sesli muayene akışını başlatın.",icon:"mic",tint:"#C0F1F2",target:"VoiceExam"}];
const itemsSosyal=[
 {title:"KlinikArkadaşım",description:"İş ilanları, ortaklık fırsatları ve mesleki ağ.",icon:"briefcase",tint:"#CDE7FE",target:"ClinicFriendHome"},
 {title:"Foto Fikir",description:"Mevcut içerik stüdyosunu açın.",icon:"camera",tint:"#C7F3F3",target:"FotoFikir"},
 {title:"Instagram Profili",description:"Bio, öne çıkanlar ve 9 gönderilik hesap planı üretin.",icon:"instagram",tint:"#C7E4FE",target:"InstagramProfile"},
 {title:"Dental Akış",description:"Mesleki paylaşımları ve uzman topluluğunu keşfedin.",icon:"feed",tint:"#C0F1F2",target:"DentalFlow"}];

const textOf=n=>{if(!n||typeof n!=='object')return'';let s='';for(const c of(n.children||[])){if(typeof c==='string')s+=c;else if(c&&typeof c==='object')s+=textOf(c)}return s};
const styles=n=>(n&&n.props&&n.props.style)||{};
function findAll(node,type){const out=[];(function walk(n){if(!n||typeof n!=='object')return;if(n.type===type)out.push(n);for(const c of(n.children||[]))if(c&&typeof c==='object')walk(c)})(node);return out}
function all(node){const out=[];(function walk(n){if(!n||typeof n!=='object')return;out.push(n);for(const c of(n.children||[]))if(c&&typeof c==='object')walk(c)})(node);return out}

test('kategori ekranı: üst bar, giriş kartı, kartlar ve dalgalar referans tasarımı birebir taşır',async()=>{
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(CategoryLanding,{title:'Klinik',introIcon:'building',items:itemsKlinik}))});
 const json=tree.toJSON();
 const nodes=all(json);
 const flat=JSON.stringify(json);

 // 1) Beyaz üst bar + geri ok + DENTAL AI logosu
 const header=nodes.find(n=>n.type==='View'&&styles(n).backgroundColor==='#FFFFFF');
 assert.ok(header,'beyaz üst bar var');
 const headerTexts=header?textOf(header):'';
 assert.ok(headerTexts.includes('DENTAL'),'DENTAL logosu üst barda');
 assert.ok(nodes.some(n=>n.type==='SvgView'&&textOf(n)===''),'üst barda SVG öğesi (geri ok + diş logosu)');
 assert.ok(flat.includes('#001743'),'DENTAL lacivert rengi');
 assert.ok(flat.includes('#01ACC6'),'AI turkuaz rengi');

 // 2) Giriş kartı: #F4F7FE zemin + #BAF1F2 ikon kutusu + başlık + açıklama
 const intro=nodes.find(n=>n.type==='View'&&styles(n).backgroundColor==='#F4F7FE');
 assert.ok(intro,'#F4F7FE giriş kartı');
 assert.ok(intro&&JSON.stringify(intro).includes('#BAF1F2'),'giriş kartında nane ikon kutusu');
 assert.ok(intro&&textOf(intro).includes('Klinik'),'giriş kartında başlık');
 assert.ok(intro&&textOf(intro).includes('bölümündeki özelliklerden birini seç.'),'giriş kartında açıklama');
 assert.ok(intro&&textOf(intro).includes('Klinik bölümündeki özelliklerden birini seç.'),'tam açıklama metni');

 // 3) 4 menü kartı: beyaz zemin, #DDE3F0 kenarlık, dönüşümlü mavi/nane ikon kutuları, turkuaz chevron
 const cards=nodes.filter(n=>n.type==='Pressable'&&styles(n).backgroundColor==='#FFFFFF'&&styles(n).borderColor==='#DDE3F0');
 assert.equal(cards.length,4,'tam 4 menü kartı');
 assert.deepEqual(cards.map(c=>JSON.stringify(c).includes('#CDE7FE')?'mavi':JSON.stringify(c).includes('#C7F3F3')?'nane':'?').slice(0,2),['mavi','nane'],'ikon kutuları mavi/nane dönüşümlü');
 const titles=cards.map(c=>textOf(c));
 for(const expected of ['Program','Hastalar','Diş Şemaları','Sesli Muayene'])assert.ok(titles.some(t=>t.includes(expected)),`kart başlığı: ${expected}`);
 for(const c of cards){
  const st=styles(c);
  assert.equal(st.borderRadius,14);assert.equal(st.minHeight,92);
  assert.ok(JSON.stringify(c).includes('#0FA3C2'),'turkuaz chevron');
  assert.ok((c.children||[]).some(ch=>ch.type==='View'&&styles(ch).width===56&&styles(ch).height===56),'56dp ikon kutusu');
 }
 // 4) Çizgi ikonlar: her kartta SvgView (emoji değil)
 for(const c of cards)assert.ok((c.children||[]).some(ch=>ch.type==='View'&&ch.children&&ch.children.some(g=>g.type==='SvgView')),'SVG çizgi ikon mevcut');
 // 5) İki katman dalga: #F4F7FE + #E9F1FE dolgu yolları
 const waveSvg=nodes.find(n=>n.type==='SvgView'&&JSON.stringify(n).includes('#E9F1FE'));
 assert.ok(waveSvg&&JSON.stringify(waveSvg).includes('#F4F7FE'),'iki katman dalga (#F4F7FE + #E9F1FE)');
 // 6) Sayfa zemini
 assert.ok(flat.includes('#FCFCFD'),'sayfa zemini #FCFCFD');
 await renderer.act(async()=>{tree.unmount()});
});

test('sosyal kategorisi: 4 kart, doğru ikon adları ve metinler',async()=>{
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(CategoryLanding,{title:'Sosyal Diş Hekimliği',introIcon:'community',items:itemsSosyal}))});
 const json=tree.toJSON();
 const cards=nodes=>nodes.filter(n=>n.type==='Pressable'&&styles(n).backgroundColor==='#FFFFFF');
 const texts=all(json).map(textOf).join('|');
 for(const expected of ['KlinikArkadaşım','Foto Fikir','Instagram Profili','Dental Akış','Sosyal Diş Hekimliği bölümündeki özelliklerden birini seç.'])
  assert.ok(texts.includes(expected),`metin: ${expected}`);
 assert.equal(cards(all(json)).length,4,'tam 4 kart');
 await renderer.act(async()=>{tree=unmount()});
});

test('diş yapay zekâsı kategorisi: Web Sitem kartı Akademik AI ve Dental AI kartlarının altında',()=>{
 // Kullanıcı sözleşmesi: Web Sitem girişi Diş Yapay Zekâsı kategori sayfasında,
 // Akademik AI ve Dental AI kartlarının altındaki üçüncü kart; küre çizgi ikonu
 // ve WebSitem yığınına giden hedef ile.
 const start=app.indexOf('name="DentalAICategory"');
 assert.ok(start>0,'App.tsx içinde DentalAICategory ekranı kayıtlı');
 const slice=app.slice(start,app.indexOf('name="PatientsEntry"'));
 const academic=slice.indexOf('title:"Akademik AI"');
 const dental=slice.indexOf('title:"Dental AI"');
 const web=slice.indexOf('title:"Web Sitem"');
 assert.ok(academic>=0,'Akademik AI kartı tanımlı');
 assert.ok(dental>=0,'Dental AI kartı tanımlı');
 assert.ok(web>=0,'Web Sitem kartı tanımlı');
 assert.ok(academic<dental&&dental<web,'Web Sitem kartı Akademik AI ve Dental AI kartlarının altında');
 assert.ok(slice.includes('target:"WebSitem"'),'Web Sitem kartı WebSitem ekranını açar');
 assert.ok(slice.includes('icon:"globe"'),'Web Sitem kartında küre çizgi ikonu (emoji değil)');
 assert.ok(app.includes('<Stack.Screen name="WebSitem"'),'WebSitem yığını kayıtlı kalmaya devam eder');
});
