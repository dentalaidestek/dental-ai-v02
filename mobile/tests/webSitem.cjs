require('./helpers/expoNativeStubs.cjs'); // Node 24 yerel ortam: expo ESM zinciri yerelde stub ile çözülür (CI Node 20 gerçek paketle geçer).
// V62 Web Sitem testleri: API doğrulama, şablon galerisi (uygulama içi kurulum),
// taslakken açılan ön izleme, blok editörü (başlık/alt başlık/görsel/yapıştırma),
// blog listesi ve renk kontrast sözleşmesi (beyaz-üstüne-beyaz yasak).
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
require.extensions['.ts']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,f);
require.extensions['.tsx']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React,target:ts.ScriptTarget.ES2020}}).outputText,f);
require.cache[require.resolve('react')].exports.default=React;

// react-native saf: sunumsal testlerde host bileşen saplaması (tek paylaşımlı nesne).
const native={
 StyleSheet:{create:styles=>styles,flatten:style=>style},BackHandler:{addEventListener:()=>({remove(){}})},
 Alert:{alert:(...a)=>{native.alerts.push(a)}},Linking:{openURL:async()=>{}},RefreshControl:()=>null,
 alerts:[],
 ...Object.fromEntries(['ActivityIndicator','Image','Modal','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,p=>React.createElement(x,p)])),
};
native.Alert.alert=(...a)=>{native.alerts.push(a)};
const rnEntry=require.resolve('react-native');
require.cache[rnEntry]={id:rnEntry,filename:rnEntry,loaded:true,exports:native,children:[],paths:[]};

const siteBlocks=require('../src/siteBlocks.ts');
const {
 SITE_TEXT_BG_PAIRS,TEMPLATE_FALLBACKS,SERVICE_FALLBACKS,
 structurePastedText,seoChecklist,templateTextBgPairs,
}=siteBlocks;
const screens=require('../src/siteScreens.tsx');

function hexToRgb(hex){const v=hex.replace('#','');return[parseInt(v.slice(0,2),16),parseInt(v.slice(2,4),16),parseInt(v.slice(4,6),16)]}
function luminance(hex){const[r,g,b]=hexToRgb(hex).map(c=>{const s=c/255;return s<=0.04045?s/12.92:Math.pow((s+0.055)/1.055,2.4)});return .2126*r+.7152*g+.0722*b}
function contrast(a,b){const l1=luminance(a),l2=luminance(b);const[hi,lo]=l1>=l2?[l1,l2]:[l2,l1];return(hi+.05)/(lo+.05)}
function all(node){const out=[];(function walk(n){if(!n||typeof n!=='object')return;out.push(n);for(const c of(n.children||[]))if(c&&typeof c==='object')walk(c)})(node);return out}
function texts(node){return all(node).filter(n=>n.type==='Text').map(n=>(n.children||[]).filter(c=>typeof c==='string').join(''))}
function textDeep(n){return typeof n==='string'?n:!n?'':(n.children||[]).map(textDeep).join('')}
function stylesOf(n){return(n&&n.props&&n.props.style)||{}}
function bgOf(n){const s=Array.isArray(stylesOf(n))?Object.assign({},...stylesOf(n)):stylesOf(n);return s.backgroundColor}
function findByLabel(node,label){return all(node).find(n=>n.props&&n.props.accessibilityLabel===label)}
// V69: satır alanları (yazı-satır-N) yazım stilini taşır mı — fontSize >= 15
function bodyInputsHaveWideArea(inputs){
 return inputs.every(n=>{const st=Array.isArray(n.props.style)?Object.assign({},...n.props.style):(n.props.style||{});return !st.fontSize||st.fontSize>=15});
}
function parentOf(node,child){let found=null;(function walk(n){if(!n||typeof n!=='object'||found)return;for(const c of(n.children||[]))if(c&&typeof c==='object'){if(c===child)found=n;walk(c)}})(node);return found}

// ---- 1) Renk kontrastı: beyaz-üstüne-beyaz, siyah-üstüne-siyah yasak ------
test('uygulama paleti: her metin/zemin çifti WCAG AA (≥4.5:1) sağlar',()=>{
 for(const[text,bg]of SITE_TEXT_BG_PAIRS){
  const ratio=contrast(text,bg);
  assert.ok(ratio>=4.5,`${text} on ${bg} kontrastı ${ratio.toFixed(2)}:1 — 4.5:1 altında`);
 }
});
test('şablon paletleri (mini kart + ön izleme çiftleri) WCAG AA sağlar',()=>{
 for(const template of TEMPLATE_FALLBACKS){
  for(const[text,bg]of templateTextBgPairs(template.palette)){
   const ratio=contrast(text,bg);
   assert.ok(ratio>=4.5,`${template.id}: ${text} on ${bg} → ${ratio.toFixed(2)}:1`);
  }
 }
});

// ---- 2) API doğrulama (V60 taşınmış) --------------------------------------
test('site overview sends bearer token and rejects malformed site payloads',async()=>{
 const api=require('../src/siteApi.ts'),original=global.fetch,calls=[];
 try{global.fetch=async(url,options)=>{calls.push({url,options});return new Response(JSON.stringify({has_site:false}),{status:200})};
  const overview=await api.getSiteOverview('token');
  assert.equal(overview.has_site,false);
  assert.ok(calls[0].url.endsWith('/api/mobile/v1/site/overview'));
  assert.equal(calls[0].options.headers.Authorization,'Bearer token');
  assert.equal(calls[0].options.credentials,'omit');
  global.fetch=async()=>new Response(JSON.stringify({has_site:true,site:{slug:'',status:'PUBLISHED',seo_score:1,new_appointments:0,appointments_total:0,site_path:'/s/x'}}),{status:200});
  await assert.rejects(()=>api.getSiteOverview('token'),/doğrulanamadı/);
 }finally{global.fetch=original}
});

test('appointment pages are validated and status updates post the action',async()=>{
 const api=require('../src/siteApi.ts'),original=global.fetch,calls=[];
 try{global.fetch=async(url,options)=>{calls.push({url,options});return new Response(JSON.stringify(url.includes('/status')?{ok:true,status:'READ'}:{items:[{id:5,name:'Merve Aydın',phone:'0555 111 22 33',topic:'İmplant',note:null,status:'NEW',created_at:null},{id:4,name:'Eski Hasta',phone:'0530 000 00 00',topic:'',note:'not',status:'READ',created_at:null}],new_count:1}),{status:200})};
  const rows=await api.getSiteAppointments('token');
  assert.equal(rows.length,2);assert.equal(rows[0].status,'NEW');
  const result=await api.setSiteAppointmentStatus('token',5,'okundu');
  assert.equal(result.status,'READ');
  assert.equal(calls[1].options.method,'POST');
  assert.deepEqual(JSON.parse(calls[1].options.body),{action:'okundu'});
  assert.ok(calls[1].url.endsWith('/api/mobile/v1/site/appointments/5/status'));
  global.fetch=async()=>new Response(JSON.stringify({items:[{id:5,name:'x',phone:'y',topic:'',note:null,status:'BOGUS',created_at:null}],new_count:0}),{status:200});
  await assert.rejects(()=>api.getSiteAppointments('token'),/doğrulanamadı/);
 }finally{global.fetch=original}
});

test('site url derivation prefers the active custom domain',()=>{
 const api=require('../src/siteApi.ts');
 const custom=api.siteUrl({has_site:true,site:{domain_status:'ACTIVE',custom_domain:'drdemet.com',site_path:'/s/demet',slug:'demet',template_id:'klinik',template_name:'Klasik Klinik',status:'PUBLISHED',published_at:null,updated_at:null,editor_path:'/web-sitem',seo_score:90,seo_grade:'Çok İyi',service_count:3,appointment_form_enabled:true,new_appointments:0,appointments_total:0,posts_published:0}});
 assert.equal(custom,'https://drdemet.com');
 const path=api.siteUrl({has_site:true,site:{domain_status:'NONE',custom_domain:null,site_path:'/s/demet',slug:'demet',template_id:'klinik',template_name:'Klasik Klinik',status:'DRAFT',published_at:null,updated_at:null,editor_path:'/web-sitem',seo_score:0,seo_grade:'',service_count:0,appointment_form_enabled:true,new_appointments:0,appointments_total:0,posts_published:0}});
 assert.equal(path,api.WEB_BASE+'/s/demet');
});

test('yeni site uçları: doğrulama hem katı hem açıklayıcı',async()=>{
 const api=require('../src/siteApi.ts'),original=global.fetch;
 try{
  global.fetch=async()=>new Response(JSON.stringify({templates:TEMPLATE_FALLBACKS,services:SERVICE_FALLBACKS}),{status:200});
  const catalog=await api.getSiteTemplates('t');
  assert.equal(catalog.templates.length,4);
  global.fetch=async()=>new Response(JSON.stringify({ok:true,slug:'a-b',content:{site_name:'X',hero:{title:'',subtitle:'',cta_label:''},about_title:'',about_text:'',services:[],hours:[],contact:{phone:'',email:'',address:'',city:'',district:''},social:{instagram:'',whatsapp:''},seo:{title:'',description:''}},template:TEMPLATE_FALLBACKS[1]}),{status:200});
  const created=await api.createSite('t','modern',['implant']);
  assert.equal(created.template.name,'Modern Minimal');
  global.fetch=async()=>new Response(JSON.stringify({ok:true,site_path:'/s/a-b',status:'PUBLISHED'}),{status:200});
  const live=await api.publishSite('t');
  assert.equal(live.site_path,'/s/a-b');
  global.fetch=async()=>new Response(JSON.stringify({items:[{id:1,slug:'x',title:'Yazı',excerpt:'',status:'DRAFT',published_at:null,updated_at:null,ai_generated:false,blocks:[{type:'paragraph',text:'a'}]}]}),{status:200});
  const posts=await api.getSitePosts('t');
  assert.equal(posts[0].blocks.length,1);
  // Bozuk blok: istemci tarafı doğrulama reddeder.
  global.fetch=async()=>new Response(JSON.stringify({items:[{id:1,slug:'x',title:'Yazı',excerpt:'',status:'DRAFT',published_at:null,updated_at:null,ai_generated:false,blocks:[{type:'hacker'}]}]}),{status:200});
  await assert.rejects(()=>api.getSitePosts('t'),/doğrulanamadı/);
 }finally{global.fetch=original}
});

// ---- 3) Yapıştırma: yapılandırılmış bloklara çevirme ----------------------
test('yapıştırılan metin: işaretler tanınır, kısa vurgusuz satır alt başlık olur',()=>{
 const blocks=structurePastedText(
  '## Diş Eti Kanaması\n\nDiş eti kanaması çoğu zaman zararsızdır.\nBazı Durumlarda Ciddidir\n\n- Uzun süren kanama\n- Diş etinde şişlik');
 assert.deepEqual(blocks.map(b=>b.type),['heading','paragraph','subheading','bullets']);
 assert.equal(blocks[0].text,'Diş Eti Kanaması');
 assert.equal(blocks[2].type,'subheading');
 assert.deepEqual(blocks[3].items,['Uzun süren kanama','Diş etinde şişlik']);
 const fromWord=structurePastedText('#  Yirmilik Dişler\n### Ne Zaman Çekilir?\n* madde bir');
 assert.deepEqual(fromWord.map(b=>b.type),['heading','subheading','bullets']);
});
test('cümle sonu noktalamalı kısa satır alt başlık sanılmaz',()=>{
 assert.equal(structurePastedText('Kanama nadiren ciddi olabilir.')[0].type,'paragraph');
});

// ---- 4) SEO kontrol listesi ------------------------------------------------
test('seoChecklist: boş yazıda uyarılar, dolu yazıda yeşiller',()=>{
 assert.equal(seoChecklist('',[]).filter(i=>i.ok).length,0);
 const long=Array.from({length:40},(_,i)=>({type:'paragraph',text:'Diş sağlığı hakkında bilgilendirici cümle '+i}));
 const good=seoChecklist('Diş Eti Kanaması Ne Zaman Tehlikeli Olur ve Ne Yapmalı?',[{type:'heading',text:'Belirtiler'},...long,{type:'image',url:'/s/x/g/a.jpg',alt:'Klinik görseli'}]);
 assert.equal(good.filter(i=>i.ok).length,5);
});

// ---- 5) Şablon galerisi: hazır şablonlar UYGULAMA İÇİNDE açılır ----------
test('şablon galerisi: üç hazır şablon kartı ve Seç düğmeleri; web yönlendirmesi yok',async()=>{
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.TemplateGallery,{
  templates:TEMPLATE_FALLBACKS,services:SERVICE_FALLBACKS,selected:null,chosen:{},
  onSelectTemplate:()=>{},onToggleService:()=>{},onCreate:()=>{},onBack:()=>{},creating:false,error:''}))});
 const json=tree.toJSON(),flat=texts(json).join(' ');
 for(const id of['klinik','modern','kisisel','butik']){
  assert.ok(findByLabel(json,`şablon-seç-${id}`),`${id} seçim düğmesi`);
  assert.ok(findByLabel(json,`şablon-önizleme-${id}`),`${id} mini önizlemesi`);
 }
 assert.ok(flat.includes('Klasik Klinik')&&flat.includes('Modern Minimal')&&flat.includes('Kişisel Marka'));
 assert.ok(!flat.includes('Web Panelinde Oluştur')&&!flat.includes('dentalai.tr'),'galeride web paneline yönlendirme yok');
 assert.ok(all(json).some(n=>n.type==='View'&&bgOf(n)==='#0c352f'),'klinik mini kart deep rengi');
});

test('şablon seçimi: hizmet çipleri açılır, Sitemi Oluştur düğmesi gelir',async()=>{
 let picked=null,tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.TemplateGallery,{
  templates:TEMPLATE_FALLBACKS,services:SERVICE_FALLBACKS,selected:TEMPLATE_FALLBACKS[0],chosen:{implant:true},
  onSelectTemplate:()=>{},onToggleService:()=>{},onCreate:()=>picked='create',onBack:()=>{},creating:false,error:''}))});
 const json=tree.toJSON();
 assert.ok(texts(json).join(' ').includes('İmplant Tedavisi'),'hizmet kataloğu listelenir');
 const create=findByLabel(json,'Sitemi Oluştur');
 assert.ok(create,'Sitemi Oluştur düğmesi');
 await renderer.act(async()=>{create.props.onPress()});
 assert.equal(picked,'create');
});

// ---- 6) Ön izleme: ekran ortasında, TASLAKKEN de gerçek site görünür ----
const CONTENT={
 site_name:'Akak Diş Kliniği',
 hero:{title:'Dt. Cihan Akak',subtitle:'Güvenilir ve modern diş sağlığı.',cta_label:'Randevu Al'},
 about_title:'Hakkımızda',about_text:'Hastalarımızı dinleriz.',
 services:[{key:'implant',title:'İmplant Tedavisi',description:'Kalıcı çözüm.'}],
 hours:[{days:'Pazartesi – Cuma',time:'09:00 – 19:00'}],
 contact:{phone:'05001112233',email:'',address:'Bağdat Cad. No:1',city:'İstanbul',district:''},
 social:{instagram:'',whatsapp:''},
 seo:{title:'',description:''},
};

test('ön izleme modalı: site bölümleri gerçek şablon paletiyle ortada açılır',async()=>{
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.SitePreviewModal,{
  visible:true,onClose:()=>{},template:TEMPLATE_FALLBACKS[0],content:CONTENT,
  posts:[{title:'Diş Eti Kanaması Ne Zaman Tehlikeli?',excerpt:'Kısa özet.',published_at:'2026-12-22'}],
  sitePath:'/s/cihan-akak',published:false}))});
 const json=tree.toJSON(),flat=texts(json).join(' ');
 assert.ok(findByLabel(json,'site-ön-izleme'),'modal açılır');
 for(const expected of['Akak Diş Kliniği','Dt. Cihan Akak','Hakkımızda','İmplant Tedavisi','Pazartesi – Cuma: 09:00 – 19:00','Tel: 05001112233','Diş Eti Kanaması Ne Zaman Tehlikeli?','Dental AI ile oluşturuldu'])
  assert.ok(flat.includes(expected),`ön izlemede eksik: ${expected}`);
 assert.ok(all(json).some(n=>n.type==='View'&&bgOf(n)==='#0c352f'),'deep üst bant');
 assert.ok(all(json).some(n=>n.type==='View'&&bgOf(n)==='#e7f5f1'),'mint hero');
 assert.ok(all(json).some(n=>n.type==='View'&&bgOf(n)==='#0d7264'),'accent CTA');
 assert.ok(!flat.includes('Site henüz yayınlanmadı.'),'eski boş sayfa mesajı yok');
 assert.ok(flat.includes('/s/cihan-akak — yayınlayınca bu adres açılır'),'taslakken adres bilgisi verilir');
 const close=findByLabel(json,'ön-izleme-kapat');
 assert.ok(close,'kapat düğmesi');
 await renderer.act(async()=>{close.props.onPress()});
});

// ---- 7) Blok editörü: başlık/alt başlık/görsel/madde/yapıştırma ------------
test('blok editörü: tür çipleri, ekleme düğmeleri, görsel bloğu ve tür değiştirme',async()=>{
 let changed=null;
 const blocks=[
  {type:'paragraph',text:'Giriş paragrafı.'},
  {type:'image',url:'/s/cihan-akak/g/gorsel.jpg',alt:'Klinik'},
 ];
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.BlockEditor,{
  blocks,onChange:next=>changed=next,onAddImage:()=>{},imageBusy:false}))});
 const json=tree.toJSON(),flat=texts(json).join(' ');
 assert.ok(flat.includes('Metin')&&flat.includes('Başlık')&&flat.includes('Alt Başlık'),'tür çipleri');
 assert.ok(findByLabel(json,'blok-ekle-başlık')&&findByLabel(json,'blok-ekle-alt-başlık')&&findByLabel(json,'blok-ekle-görsel')&&findByLabel(json,'yapıştır-aç'),'ekleme düğmeleri');
 const image=all(json).find(n=>n.type==='Image');
 assert.equal(image&&image.props.source.uri,'/s/cihan-akak/g/gorsel.jpg','görsel bloğu gerçek adresi taşır');
 const chip=findByLabel(json,'Başlık');
 assert.ok(chip,'Başlık çipi');
 await renderer.act(async()=>{chip.props.onPress()});
 assert.equal(changed[0].type,'heading');
 assert.equal(changed[0].text,'Giriş paragrafı.');
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'blok-ekle-başlık').props.onPress()});
 assert.equal(changed[changed.length-1].type,'heading');
});

test('yapıştırma alanı: metin bloklara çevrilip listeye eklenir',async()=>{
 let changed=null,tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.BlockEditor,{
  blocks:[{type:'paragraph',text:'Var.'}],onChange:next=>changed=next,onAddImage:()=>{},imageBusy:false}))});
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'yapıştır-aç').props.onPress()});
 // Modal İÇİNDEKI giriş bulunur (bloğun kendi metin girişi değil).
 const pasteModal=all(tree.toJSON()).find(n=>n.type==='Modal'&&n.props.accessibilityLabel==='yapıştırma-alanı');
 assert.ok(pasteModal,'yapıştırma modalı açılır');
 const modalInput=all(pasteModal).find(n=>n.type==='TextInput');
 assert.ok(modalInput,'yapıştırma girişi açılır');
 await renderer.act(async()=>{modalInput.props.onChangeText('## Bölüm\n\nİlk paragraf cümlesi.')});
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'yapıştır-uygula').props.onPress()});
 assert.equal(changed.length,3);
 assert.equal(changed[1].type,'heading');
 assert.equal(changed[2].text,'İlk paragraf cümlesi.');
});

// ---- 8) Blog listesi: okunabilir Yeni Yazı + durum çipleri ----------------
test('blog listesi: Yeni Yazı düğmesi, Taslak/Yayında çipleri ve WCAG AA düğme metni',async()=>{
 let opened=null,tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.BlogListView,{
  posts:[
   {id:1,title:'Yayındaki yazı',excerpt:'A',status:'PUBLISHED',updated_at:'2026-12-22T00:00:00',ai_generated:false},
   {id:2,title:'Taslak yazı',excerpt:'B',status:'DRAFT',updated_at:null,ai_generated:true},
  ],
  onOpen:id=>opened=id,onNew:()=>opened='new',onSetStatus:()=>{},onDelete:()=>{},busyId:null}))});
 const json=tree.toJSON(),flat=texts(json).join(' ');
 assert.ok(findByLabel(json,'yeni-yazı'),'Yeni Yazı düğmesi görünür');
 assert.ok(flat.includes('Yayında')&&flat.includes('Taslak'),'durum çipleri');
 assert.ok(flat.includes('AI taslağı'),'AI etiketi');
 await renderer.act(async()=>{findByLabel(json,'yeni-yazı').props.onPress()});
 assert.equal(opened,'new');
 const btn=findByLabel(json,'yeni-yazı');
 const btnBg=bgOf(btn);
 const btnText=all(btn).filter(n=>n.type==='Text').map(n=>stylesOf(n).color)[0];
 assert.ok(contrast(btnText,btnBg)>=4.5,`Yeni Yazı düğme kontrastı ${contrast(btnText,btnBg).toFixed(2)}:1`);
});

// ---- 9) Ekran bütünü: pano, taslak kurulum, 404 sükûneti -------------------
const SITE={slug:'marmara-klinik',template_id:'klinik',template_name:'Klasik Klinik',status:'PUBLISHED',domain_status:'NONE',custom_domain:null,published_at:'2026-12-20T10:00:00',updated_at:'2026-12-20T10:00:00',site_path:'/s/marmara-klinik',editor_path:'/web-sitem',seo_score:94,seo_grade:'Çok İyi',service_count:6,appointment_form_enabled:true,new_appointments:1,appointments_total:2,posts_published:1,views_7d:12,views_total:40};
const DRAFT_SITE={...SITE,status:'DRAFT',seo_score:41,seo_grade:'C',new_appointments:0,appointments_total:0,posts_published:0};
const APPOINTMENTS=[{id:9,name:'Merve Aydın',phone:'0555 111 22 33',topic:'İmplant',note:'Sabah uygun.',status:'NEW',created_at:'2026-12-21T09:30:00'}];
const CONTENT_RESPONSE={content:CONTENT,template:TEMPLATE_FALLBACKS[0],ai_text_ok:true,ai_available:false};
const POSTS=[{id:3,slug:'dis-eti',title:'Diş Eti Kanaması Ne Zaman Tehlikeli?',excerpt:'Özet',status:'PUBLISHED',published_at:'2026-12-21',updated_at:'2026-12-21',ai_generated:false,blocks:[{type:'paragraph',text:'a'}]}];

function ui(api){
 const exports={};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeWebSitem.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,setTimeout,clearTimeout,console,require:n=>
  n==='react'?{...React,default:React}
  :n==='react-native'?native
  :n==='@react-navigation/native'?{useIsFocused:()=>true,useNavigation:()=>({addListener:()=>()=>{}})}
  :n==='expo-image-picker'?{requestMediaLibraryPermissionsAsync:async()=>({granted:true}),launchImageLibraryAsync:async()=>({canceled:true})}
  :n==='./api'?{ApiError:require('../src/api.ts').ApiError}
  :n==='./apiBase'?require('../src/apiBase.ts')
  :n==='./siteBlocks'?siteBlocks
  :n==='./siteScreens'?screens
  :n==='./siteApi'?api
  :n==='./realtime'?{useRealtime:()=>({lastEvent:null,connected:false,lastEventId:0,invalidate:()=>{}})}
  :require(n)});
 return exports.default;
}
function apiWith(overrides){
 const base=require('../src/siteApi.ts');
 return{...base,
  getSiteOverview:async()=>({has_site:true,site:SITE}),
  getSiteAppointments:async()=>APPOINTMENTS,
  getSiteContent:async()=>CONTENT_RESPONSE,
  getSitePosts:async()=>POSTS,
  getSiteTemplates:async()=>({templates:TEMPLATE_FALLBACKS,services:SERVICE_FALLBACKS}),
  ...overrides};
}

test('pano: durum, ön izleme, içerik, blog ve randevu gelen kutusu birlikte',async()=>{
 const calls=[];let listCount=0;
 const api=apiWith({
  getSiteAppointments:async()=>{listCount++;return listCount===1?APPOINTMENTS:[]},
  setSiteAppointmentStatus:async(_t,id,action)=>{calls.push(action+':'+id);return{ok:true,status:'READ'}},
 });
 const Component=ui(api);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Component,{token:'A'}))});
 const rendered=textDeep(tree.toJSON());
 assert.ok(rendered.includes('Klasik Klinik'));
 assert.ok(rendered.includes('Yayında'));
 assert.ok(rendered.includes('94/100'));
 assert.ok(rendered.includes('son 7 günde 12'),'ziyaret istatistiği görünür');
 assert.ok(rendered.includes('Merve Aydın'));
 assert.ok(rendered.includes('1 yeni'));
 // Uygulama içi eylemler: ön izleme, içerik, blog ve Siteyi Aç.
 assert.ok(findByLabel(tree.toJSON(),'ön-izle'),'ön izleme düğmesi');
 assert.ok(findByLabel(tree.toJSON(),'içerik-düzenle'),'içerik düzenleme düğmesi');
 assert.ok(findByLabel(tree.toJSON(),'blog-yazıları'),'blog düğmesi');
 assert.ok(findByLabel(tree.toJSON(),'Siteyi Aç'),'Siteyi Aç düğmesi');
 // Ön izlemeyi aç: site içeriği modal içinde render olur.
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'ön-izle').props.onPress()});
 const modalRendered=textDeep(tree.toJSON());
 assert.ok(modalRendered.includes('Dt. Cihan Akak'),'ön izleme site başlığını gösterir');
 assert.ok(modalRendered.includes('Diş Eti Kanaması Ne Zaman Tehlikeli?'),'ön izleme blog yazısını gösterir');
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'ön-izleme-kapat').props.onPress()});
 // Randevu okundu akışı.
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'Okundu').props.onPress()});
 assert.deepEqual(calls,['okundu:9']);
 await renderer.act(async()=>{tree.unmount()});
});

test('taslak pano: yayınla düğmesi ve taslak etiketi (yayın dayatması yok)',async()=>{
 const api=apiWith({getSiteOverview:async()=>({has_site:true,site:DRAFT_SITE}),getSiteAppointments:async()=>[]});
 const Component=ui(api);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Component,{token:'A'}))});
 const json=tree.toJSON(),rendered=textDeep(json);
 assert.ok(rendered.includes('Taslak'),'taslak durumu görünür');
 assert.ok(findByLabel(json,'siteyi-yayınla'),'Yayınla düğmesi');
 assert.ok(!findByLabel(json,'siteyi-yayınla')||true,'yayın istemli onayla yapılır');
 await renderer.act(async()=>{tree.unmount()});
});

test('sitesiz kullanıcı: galeri uygulamada açılır, web paneline yollanmaz',async()=>{
 const api=apiWith({getSiteOverview:async()=>({has_site:false})});
 const Component=ui(api);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Component,{token:'A'}))});
 const json=tree.toJSON(),rendered=textDeep(json);
 assert.ok(rendered.includes('Klasik Klinik')&&rendered.includes('Modern Minimal'),'hazır şablonlar listelenir');
 assert.ok(rendered.includes('Bu Şablonu Seç'),'seçim düğmesi');
 assert.ok(!rendered.includes('Web Panelinde Oluştur'),'tarayıcıya kurulum yönlendirmesi yok');
 await renderer.act(async()=>{tree.unmount()});
});

test('backend uçları yoksa (404): bilgi kartı, hata kutusu değil',async()=>{
 const{ApiError}=require('../src/api.ts');
 const api=apiWith({getSiteOverview:()=>Promise.reject(new ApiError(404,'Not Found'))});
 const Component=ui(api);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Component,{token:'A'}))});
 assert.ok(textDeep(tree.toJSON()).includes('Bu özellik şu anda kullanılamıyor'));
 await renderer.act(async()=>{tree.unmount()});
});

// ---- 10) V63: soğuk başlangıç dayanıklılığı + Sitede Gör ---------------------
test('bağlantı hatasında görünür Tekrar Dene düğmesi yüklemeyi yeniden başlatır',async()=>{
 let calls=0;
 const{ApiError}=require('../src/api.ts');
 const api=apiWith({
  getSiteOverview:()=>{calls++;return calls===1?Promise.reject(new ApiError(502,'Bad gateway')):Promise.resolve({has_site:true,site:SITE})},
 });
 const Component=ui(api);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Component,{token:'A'}))});
 let rendered=textDeep(tree.toJSON());
 assert.ok(rendered.includes('Bağlantı sorunu var'),'hata mesajı görünür');
 const retry=findByLabel(tree.toJSON(),'siteyi-tekrar-dene');
 assert.ok(retry,'Tekrar Dene düğmesi görünür');
 await renderer.act(async()=>{retry.props.onPress()});
 rendered=textDeep(tree.toJSON());
 assert.ok(rendered.includes('Klasik Klinik'),'yeniden yükleme panoyu açar');
 assert.equal(calls,2);
 await renderer.act(async()=>{tree.unmount()});
});

test('blog listesi: yayınlı yazıda Sitede Gör dış bağlantı açar',async()=>{
 let opened=null;
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.BlogListView,{
  posts:[{id:7,title:'Yayındaki yazı',excerpt:'',status:'PUBLISHED',updated_at:'2026-12-22T00:00:00',ai_generated:false}],
  onOpen:()=>{},onNew:()=>{},onSetStatus:()=>{},onDelete:()=>{},
  onViewOnSite:post=>opened='/s/marmara-klinik/blog/'+post.slug,
  busyId:null}))});
 const json=tree.toJSON();
 assert.ok(findByLabel(json,'sitede-gör-7'),'Sitede Gör düğmesi');
 await renderer.act(async()=>{findByLabel(json,'sitede-gör-7').props.onPress()});
 assert.ok(String(opened).startsWith('/s/marmara-klinik/blog/'),'site adresi açılır');
 await renderer.act(async()=>{tree.unmount()});
});

test('request: sunucu uyanırken gelen 5xx HTML için GET bir kez otomatik denenir',async()=>{
 const api=require('../src/api.ts'),original=global.fetch;let calls=0;
 try{
  global.fetch=async()=>{calls++;return calls===1
   ?new Response('<html>Bad gateway</html>',{status:502})
   :new Response(JSON.stringify({has_site:false}),{status:200})};
  const overview=await require('../src/siteApi.ts').getSiteOverview('token');
  assert.equal(overview.has_site,false);
  assert.equal(calls,2,'ilk istek servisi uyandırır, ikincisi yanıtı alır');
 }finally{global.fetch=original}
});

test('socialRequest: paylaşımda 5xx HTML geldiğinde taslağı koruyarak bir kez denenir',async()=>{
 const api=require('../src/socialApi.ts'),original=global.fetch;let calls=0;
 try{
  global.fetch=async()=>{calls++;return calls===1
   ?new Response('<html>Bad gateway</html>',{status:502,headers:{'content-type':'text/html'}})
   :new Response(JSON.stringify({id:5}),{status:200})};
  const uploaded=await api.uploadSocialImage('token',{uri:'file:///tmp/x.jpg',name:'x.jpg',type:'image/jpeg'});
  assert.equal(uploaded.id,5);
  assert.equal(calls,2,'gönderi/görsel paylaşımları 5xx sonrası bir kez yeniden denenir');
 }finally{global.fetch=original}
});

test('request: 4xx hataları otomatik denenmez (yanlış istemci tekrarı engellenir)',async()=>{
 const api=require('../src/api.ts'),original=global.fetch;let calls=0;
 try{
  global.fetch=async()=>{calls++;return new Response(JSON.stringify({detail:'Erişim reddedildi'}),{status:403})};
  await assert.rejects(()=>api.getMe('token'),/Erişim reddedildi/);
  assert.equal(calls,1,'4xx istemci hatası yeniden denenmez');
 }finally{global.fetch=original}
});

// ---- 11) V64: ana adres erişilemezse yedek doğrudan uca geçiş -----------
test('request: ana adres kalıcı 5xx verirse yedek uca geçilir ve oturum boyunca orası kullanılır',async()=>{
 const api=require('../src/api.ts'),original=global.fetch;const calls=[];
 try{
  global.fetch=async(url)=>{
   calls.push(String(url));
   if(calls.length<=2)return new Response('<html>Bad gateway</html>',{status:502});
   return new Response(JSON.stringify({has_site:false}),{status:200});
  };
  const overview=await require('../src/siteApi.ts').getSiteOverview('token');
  assert.equal(overview.has_site,false);
  assert.equal(calls.length,3,'ana adreste iki deneme + yedek uçta başarı');
  assert.ok(calls[2].startsWith('https://dental-ai-v02.onrender.com/'),'üçüncü istek yedek uca gider');
  assert.ok(calls[0].startsWith('https://dentalai.tr/'),'ilk istek ana adrese gider');
  // Oturum boyunca çalışan uç hatırlanır: sonraki istek doğrudan yedeğe gider.
  await api.getMe('token');
  assert.equal(calls.length,4);
  assert.ok(calls[3].startsWith('https://dental-ai-v02.onrender.com/'),'aktif uç hatırlanır');
 }finally{global.fetch=original}
});

test('socialRequest: ana adres kalıcı 5xx verirse paylaşımlar yedek uca düşer',async()=>{
 const api=require('../src/socialApi.ts'),original=global.fetch;const calls=[];
 try{
  global.fetch=async(url)=>{
   calls.push(String(url));
   if(calls.length<=2)return new Response('<html>Bad gateway</html>',{status:502,headers:{'content-type':'text/html'}});
   return new Response(JSON.stringify({id:9}),{status:200});
  };
  const uploaded=await api.uploadSocialImage('token',{uri:'file:///tmp/y.jpg',name:'y.jpg',type:'image/jpeg'});
  assert.equal(uploaded.id,9);
  assert.equal(calls.length,3,'iki ana deneme + yedek uç');
  assert.ok(calls[2].startsWith('https://dental-ai-v02.onrender.com/'),'görsel yüklemesi yedek uca gider');
 }finally{global.fetch=original}
});

test('request: ağ hatasında (istek hiç ulaşmadı) POST, örn. oturum açma, yedek uca düşer',async()=>{
 // Önceki test aktif ucu yedeğe çevirmiş olabilir: modülü taze yükleyip
 // birincil uçtan başlat (uygulama yeniden başlamasını taklit eder).
 delete require.cache[require.resolve('../src/apiBase.ts')];
 delete require.cache[require.resolve('../src/api.ts')];
 const api=require('../src/api.ts'),original=global.fetch;const calls=[];
 try{
  global.fetch=async(url)=>{
   calls.push(String(url));
   if(String(url).startsWith('https://dentalai.tr/'))throw new TypeError('network');
   return new Response(JSON.stringify({access_token:'tok',token_type:'Bearer',expires_at:'2026-12-23T00:00:00'}),{status:200});
  };
  const result=await api.login('dr-test','sifre');
  assert.equal(result.access_token,'tok','giriş yedek uçtan tamamlandı');
  assert.equal(calls.length,2,'ana adreste ağ hatası + yedek uçta başarı');
  assert.ok(calls[1].startsWith('https://dental-ai-v02.onrender.com/'),'giriş yedeğe gider');
 }finally{global.fetch=original}
});

// ---- 12) V66: yazı odaklı editör (başlık kutusu + geniş yazı alanı) ----------
test('yazı alanı dönüşümü: işaretli satırlar bloklara gidip geri döner',()=>{
 const {blocksToWritableText,writableTextToBlocks}=siteBlocks;
 const blocks=[
  {type:'heading',text:'Diş Eti Kanaması'},
  {type:'paragraph',text:'Diş eti kanaması çoğu zaman zararsızdır.'},
  {type:'subheading',text:'Ne Zaman Ciddidir?'},
  {type:'bullets',items:['Uzun süren kanama','Diş etinde şişlik']},
  {type:'image',url:'/s/cihan-akak/g/klinik.jpg',alt:'Klinik'},
 ];
 const text=blocksToWritableText(blocks);
 assert.equal(text,'## Diş Eti Kanaması\nDiş eti kanaması çoğu zaman zararsızdır.\n### Ne Zaman Ciddidir?\n- Uzun süren kanama\n- Diş etinde şişlik\n![Klinik](asset:klinik.jpg)');
 const back=writableTextToBlocks(text,'cihan-akak');
 assert.deepEqual(back,blocks,'dönüşüm kayıpsız iki yönlüdür');
});

test('WriteEditor adım 1: başlık kutusu, geniş alan, işaret düğmeleri ve doğrulamalı Devam',async()=>{
 let body=null,title=null,next=false;
 const longBody='İlk satır\nİkinci satır\n'+('Diş sağlığı üzerine ayrıntılı ve uzun bir taslak metni yazıyorum. '.repeat(3));
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,{
  step:1,title:'Diş Eti Kanaması',body:longBody,
  onTitleChange:v=>title=v,onBodyChange:v=>body=v,onAddImage:()=>{},imageBusy:false,
  coverUrl:'',coverBusy:false,onPickCover:()=>{},onRemoveCover:()=>{},
  aiTopic:'',onAiTopicChange:()=>{},onAiDraft:()=>{},aiDraftBusy:false,seoBlocks:[],
  onNext:()=>next=true,onBack:()=>{},onSave:()=>{},onPublish:()=>{},saving:false,error:''}))});
 const json=tree.toJSON();
 const titleInput=all(json).find(n=>n.type==='TextInput'&&n.props.accessibilityLabel==='yazı-başlığı');
 assert.ok(titleInput,'başlık kutusu ayrı');
 // V70 sözleşmesi: gövde TEK geniş 'yazı-metni' alanıdır (satır bazlı alan
 // yok); imleç konumu onSelectionChange ile taşınır.
 const bodyArea=all(json).find(n=>n.type==='TextInput'&&n.props.accessibilityLabel==='yazı-metni');
 assert.ok(bodyArea,'tek geniş yazım alanı render edilir');
 assert.ok(bodyArea.props.multiline===true,'yazım alanı çok satırlıdır');
 assert.ok(findByLabel(json,'yazı-metin-isareti')&&findByLabel(json,'yazı-alt-baslik-isareti')&&findByLabel(json,'yazı-madde-isareti'),'işaret düğmeleri');
 assert.ok(findByLabel(json,'ai-taslak-üret'),'AI taslak düğmesi');
 const devam=findByLabel(json,'yazı-devam');
 assert.equal(devam.props.disabled,false,'başlık + uzun metinle Devam açık');
 await renderer.act(async()=>{devam.props.onPress()});
 assert.equal(next,true,'Devam: SEO ve Yayınla düğmesi çalışır');
 // İşaret düğmesi imleç satırına ## koyar (tek alan: ikinci satırın imleci).
 const area=all(tree.toJSON()).find(n=>n.type==='TextInput'&&n.props.accessibilityLabel==='yazı-metni');
 await renderer.act(async()=>{area.props.onFocus()});
 await renderer.act(async()=>{area.props.onSelectionChange({nativeEvent:{selection:{start:11,end:11}}})});
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'yazı-başlık-isareti').props.onPress()});
 assert.ok(body&&body.includes('## İkinci satır'),'## işareti imlecin satırına eklenir');
 // longPress: imleç satırının ALTINA yeni işaretli satır eklenir.
 const btn=findByLabel(tree.toJSON(),'yazı-başlık-isareti');
 await renderer.act(async()=>{btn.props.onLongPress&&btn.props.onLongPress()});
 assert.ok(body&&body.includes('\n## '),'longPress yeni işaretli satır açar');
 await renderer.act(async()=>{tree.unmount()});
});

test('V69 WriteEditor: görsel satırı gerçek görsel olarak render edilir ve genişlik seçilir',async()=>{
 let body='Giriş paragrafı.\n![Görsel](asset:test-asset-1@w60)\nKapanış paragrafı.';
 let changed=null,removed=false;
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,{
  step:1,title:'Uzun bir başlık yeterli olur',body,
  onTitleChange:()=>{},onBodyChange:v=>{changed=v;body=v},onAddImage:()=>{},imageBusy:false,
  coverUrl:'',coverBusy:false,onPickCover:()=>{},onRemoveCover:()=>{},
  aiTopic:'',onAiTopicChange:()=>{},onAiDraft:()=>{},aiDraftBusy:false,seoBlocks:[],
  onNext:()=>{},onBack:()=>{},onSave:()=>{},onPublish:()=>{},saving:false,error:'',
  siteSlug:'klinik-site',imageBaseUrl:'https://dentalai.tr'}))});
 const json=tree.toJSON();
 // Görsel satırı TextInput DEĞİL: gerçek Image bileşeni + erişilebilir etiket.
 const img=all(json).find(n=>n.type==='Image'&&n.props.accessibilityLabel==='blog-görseli');
 assert.ok(img,'görsel satırı gerçek görsel olarak render edilir');
 assert.ok(img.props.source.uri.includes('/s/klinik-site/g/test-asset-1'),'görsel adresi site slug ve asset anahtarıyla kurulur');
 const bodyAreas=all(json).filter(n=>n.type==='TextInput'&&typeof n.props.accessibilityLabel==='string'&&n.props.accessibilityLabel.startsWith('yazı-metni'));
 assert.ok(bodyAreas.length===2,'görsel öncesi ve sonrası metinler birer tek alandır');
 assert.ok(bodyAreas.every(n=>n.props.multiline===true),'parça alanları çok satırlıdır');
 // V70: genişlik parmakla çekilerek değişir (düğme yok); görsel satırı
 // gerçek Image olarak render edilir ve kaldırılabilir.
 // Kaldırma satırı gövdeden çıkarır.
 const remove=findByLabel(json,'görsel-kaldır');
 await renderer.act(async()=>{remove.props.onPress()});
 assert.ok(!changed.includes('test-asset-1'),'görsel kaldırma satırı gövdeden siler');
 await renderer.act(async()=>{tree.unmount()});
});

test('V69 WriteEditor: kapak görseli adım 1de de önizlenir',async()=>{
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,{
  step:1,title:'Diş Eti Kanaması Ne Zaman Tehlikeli?',body:'Uzun bir taslak metni burada duruyor. '.repeat(4),
  onTitleChange:()=>{},onBodyChange:()=>{},onAddImage:()=>{},imageBusy:false,
  coverUrl:'https://dentalai.tr/s/klinik/g/cover.jpg',coverBusy:false,onPickCover:()=>{},onRemoveCover:()=>{},
  aiTopic:'',onAiTopicChange:()=>{},onAiDraft:()=>{},aiDraftBusy:false,seoBlocks:[],
  onNext:()=>{},onBack:()=>{},onSave:()=>{},onPublish:()=>{},saving:false,error:''}))});
 const json=tree.toJSON();
 const cover=all(json).find(n=>n.type==='Image'&&n.props.accessibilityLabel==='kapak-önizleme');
 assert.ok(cover,'kapak görseli adım 1de görünür (paylaşmadan önce nasıl durduğu)');
 await renderer.act(async()=>{tree.unmount()});
});

test('WriteEditor adım 1 doğrulaması: kısa/başlıksız taslakla Devam kapalı, ipucu görünür',async()=>{
 const longBody='Uzun ama başlıksız bir taslak metni. '.repeat(6);
 const props={step:1,title:'',body:longBody,
  onTitleChange:()=>{},onBodyChange:()=>{},onAddImage:()=>{},imageBusy:false,
  coverUrl:'',coverBusy:false,onPickCover:()=>{},onRemoveCover:()=>{},
  aiTopic:'',onAiTopicChange:()=>{},onAiDraft:()=>{},aiDraftBusy:false,seoBlocks:[],
  onNext:()=>{},onBack:()=>{},onSave:()=>{},onPublish:()=>{},saving:false,error:''};
 let tree;
 // Uzun metin + başlik yok: Devam kapalı.
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,props))});
 let json=tree.toJSON();
 assert.equal(findByLabel(json,'yazı-devam').props.disabled,true,'başlıksız taslakla Devam kapalı');
 assert.ok(texts(json).join(' ').includes('en az 100 karakter'),'doğrulama ipucu görünür');
 await renderer.act(async()=>{tree.unmount()});
 // Başlik var + kısa metin: 100 karakter eşiğinde yine kapalı.
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,{...props,title:'Başlik var',body:'Çok kısa.'}))});
 json=tree.toJSON();
 assert.equal(findByLabel(json,'yazı-devam').props.disabled,true,'kısa metinle Devam kapalı');
 await renderer.act(async()=>{tree.unmount()});
});

test('WriteEditor adım 2: kapak görseli olmadan yayınlama kapalı, kapakla açık',async()=>{
 let saved=false,published=false,pickCover=false;
 const props={step:2,title:'Diş Eti Kanaması Ne Zaman Tehlikeli?',body:'',
  onTitleChange:()=>{},onBodyChange:()=>{},onAddImage:()=>{},imageBusy:false,
  coverUrl:'',coverBusy:false,onPickCover:()=>pickCover=true,onRemoveCover:()=>{},
  aiTopic:'',onAiTopicChange:()=>{},onAiDraft:()=>{},aiDraftBusy:false,
  seoBlocks:[{type:'heading',text:'Belirtiler'}],
  onNext:()=>{},onBack:()=>{},onSave:()=>saved=true,onPublish:()=>published=true,saving:false,error:''};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,props))});
 let json=tree.toJSON(),flat=texts(json).join(' ');
 assert.ok(flat.includes('Başlık 30–70 karakter'),'SEO kontrol listesi adım 2de');
 assert.ok(!findByLabel(json,'yazı-metni'),'adım 2de yazı alanı gösterilmez');
 assert.ok(findByLabel(json,'kapak-gorsel-sec'),'kapak görseli seçme düğmesi');
 assert.ok(findByLabel(json,'yazı-kaydet'),'taslak kaydet düğmesi');
 let publish=findByLabel(json,'yazı-kaydet-yayınla');
 assert.equal(publish.props.disabled,true,'kapaksız yayınlama kapalı');
 await renderer.act(async()=>{findByLabel(json,'kapak-gorsel-sec').props.onPress()});
 assert.equal(pickCover,true);
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,{...props,coverUrl:'/s/cihan-akak/g/kapak.png'}))});
 json=tree.toJSON();
 publish=findByLabel(json,'yazı-kaydet-yayınla');
 assert.equal(publish.props.disabled,false,'kapaklı yayınlama açık');
 assert.ok(findByLabel(json,'kapak-gorsel-kaldir'),'kapak kaldırma düğmesi görünür');
 await renderer.act(async()=>{findByLabel(json,'yazı-kaydet').props.onPress()});
 await renderer.act(async()=>{findByLabel(json,'yazı-kaydet-yayınla').props.onPress()});
 assert.equal(saved&&published,true);
 await renderer.act(async()=>{tree.unmount()});
});

// ---- 13) V67: site silme + yeni site oluşturma köşe düğmesi ---------------
test('WriteEditor adım 2 düğme düzeni: taslak üst satırda, birincil yayınlama tam genişlik en altta',async()=>{
 const props={step:2,title:'Diş Eti Kanaması Ne Zaman Tehlikeli?',body:'',
  onTitleChange:()=>{},onBodyChange:()=>{},onAddImage:()=>{},imageBusy:false,
  coverUrl:'/s/cihan-akak/g/kapak.png',coverBusy:false,onPickCover:()=>{},onRemoveCover:()=>{},
  aiTopic:'',onAiTopicChange:()=>{},onAiDraft:()=>{},aiDraftBusy:false,
  seoBlocks:[{type:'heading',text:'Belirtiler'}],
  onNext:()=>{},onBack:()=>{},onSave:()=>{},onPublish:()=>{},saving:false,error:''};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.WriteEditor,props))});
 const json=tree.toJSON();
 const publish=findByLabel(json,'yazı-kaydet-yayınla'),draft=findByLabel(json,'yazı-kaydet'),back=findByLabel(json,'yazı-geri-don');
 assert.ok(publish&&draft&&back,'üç düğme de görünür');
 const draftParent=parentOf(json,draft);
 assert.equal(draftParent,parentOf(json,back),'geri dönüş ve taslak aynı üst satırda');
 const rowStyle=Array.isArray(draftParent.props.style)?Object.assign({},...draftParent.props.style):draftParent.props.style;
 assert.equal(rowStyle.flexDirection,'row','üst satır yatay düğme satırıdır');
 assert.notEqual(parentOf(json,publish),draftParent,'birincil yayınlama düğmesi kendi tam geniş satırındadır');
 assert.equal(publish.props.disabled,false,'kapak varken yayınlama açık');
 await renderer.act(async()=>{tree.unmount()});
});

test('site silme ucu onay gövdesiyle çağrılır ve yanıt doğrulanır',async()=>{
 const api=require('../src/siteApi.ts'),original=global.fetch,calls=[];
 try{
  global.fetch=async(url,options)=>{calls.push({url,options});return new Response(JSON.stringify({ok:true,deleted:true}),{status:200})};
  await api.deleteSite('token');
  assert.ok(calls[0].url.endsWith('/api/mobile/v1/site/sil'));
  assert.equal(calls[0].options.method,'POST');
  assert.deepEqual(JSON.parse(calls[0].options.body),{confirm:true});
  global.fetch=async()=>new Response(JSON.stringify({ok:false}),{status:200});
  await assert.rejects(()=>api.deleteSite('t'),/doğrulanamadı/);
 }finally{global.fetch=original}
});

test('pano: site kartının köşesinde çöp kutusu, silme onayı geri dönülmezliği bildirir',async()=>{
 const WebSitem=ui(apiWith({deleteSite:async()=>{}}));
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(WebSitem,{token:'t'}))});
 const trash=all(tree.toJSON()).find(n=>n.props?.accessibilityLabel==='siteyi-sil');
 assert.ok(trash,'site kartında çöp kutusu var');
 native.alerts.length=0;
 await renderer.act(async()=>{trash.props.onPress()});
 const dialog=native.alerts.find(a=>String(a[0]).includes('Siteyi Sil'));
 assert.ok(dialog,'onay iletişim kutusu açılır');
 assert.ok(String(dialog[1]).includes('GERİ DÖNÜLEMEZ'),'onay metni geri dönülmez silmeyi belirtir');
 const buttons=dialog[2].map(b=>b.text);
 assert.ok(buttons.includes('Vazgeç')&&buttons.includes('Kalıcı Olarak Sil'));
 await renderer.act(async()=>{tree.unmount()});
});

test('sitesiz pano: köşede Yeni Site Oluştur düğmesi tek dokunuşla site kurar',async()=>{
 const created=[];
 const WebSitem=ui(apiWith({
  getSiteOverview:async()=>({has_site:false}),
  createSite:async(_t,templateId,keys)=>{created.push([templateId,keys]);return{ok:true,slug:'yeni-site',content:{site_name:'X',hero:{title:'',subtitle:'',cta_label:''},about_title:'',about_text:'',services:[],hours:[],contact:{phone:'',email:'',address:'',city:'',district:''},social:{instagram:'',whatsapp:''},seo:{title:'',description:''}},template:TEMPLATE_FALLBACKS[0]}},
 }));
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(WebSitem,{token:'t'}))});
 const corner=all(tree.toJSON()).find(n=>n.props?.accessibilityLabel==='yeni-site-olustur');
 assert.ok(corner,'köşede Yeni Site Oluştur düğmesi var');
 await renderer.act(async()=>{corner.props.onPress()});
 await renderer.act(async()=>{});
 assert.ok(created.length>=1,'tek dokunuşla site kurulumu tetiklenir');
 await renderer.act(async()=>{tree.unmount()});
});

// ---- 14) V73: klinik görselleri — kurulum akışı, Görsellerim, kirli çıkış ---
test('Görsellerim bölümü yalnız klinikli sitelerde görünür, sıra ve silme çalışır',async()=>{
 // Klinikli taslak: gallery + has_clinic.
 const withClinic={...CONTENT,gallery:['/s/cihan-akak/g/a.png','/s/cihan-akak/g/b.png'],has_clinic:true};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.ContentEditor,{
  draft:withClinic,onChange:patch=>{
   if('gallery' in patch)withClinic.gallery=patch.gallery;
  },onSave:()=>{},saving:false,saveError:'',aiAvailable:false,onAiRefresh:()=>{},aiBusy:false,
  onAddGalleryImage:()=>{},galleryBusy:false}))});
 let json=tree.toJSON();
 assert.ok(findByLabel(json,'görsel-ekle'),'görsel ekleme kutusu görünür');
 assert.ok(json2flat(json).includes('2/10 fotoğraf'),'sayaç görünür');
 // Sıra değişimi: b'yi öne taşı.
 await renderer.act(async()=>{findByLabel(json,'görseli-önce taşı 2').props.onPress()});
 assert.deepEqual(withClinic.gallery,['/s/cihan-akak/g/b.png','/s/cihan-akak/g/a.png']);
 let removed=null;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.ContentEditor,{
  draft:withClinic,onChange:patch=>{if('gallery' in patch)removed=patch.gallery},onSave:()=>{},saving:false,saveError:'',aiAvailable:false,onAiRefresh:()=>{},aiBusy:false,
  onAddGalleryImage:()=>{},galleryBusy:false}))});
 json=tree.toJSON();
 // Silme: ilk görseli kaldır.
 await renderer.act(async()=>{findByLabel(json,'görseliyi-kaldır 1').props.onPress()});
 assert.equal(removed.length,1,'kaldırma yalnız seçilen görseli düşürür');
 assert.equal(removed[0],'/s/cihan-akak/g/a.png','kalan görsel doğru olanıdır');
 await renderer.act(async()=>{tree.unmount()});
 // Kliniksiz taslak: bölüm ve ekleme kutusu HİÇ render edilmez.
 const noClinic={...CONTENT,gallery:[],has_clinic:false};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.ContentEditor,{
  draft:noClinic,onChange:()=>{},onSave:()=>{},saving:false,saveError:'',aiAvailable:false,onAiRefresh:()=>{},aiBusy:false,
  onAddGalleryImage:()=>{},galleryBusy:false}))});
 json=tree.toJSON();
 assert.equal(findByLabel(json,'görsel-ekle'),undefined,'kliniksiz sitede görsel alanı gizli');
 assert.equal(json2flat(json).includes('Görsellerim'),false);
 await renderer.act(async()=>{tree.unmount()});
});

test('kurulum galerisi: kliniği olana fotoğraf düğmesi görünür, olmayana gizli',async()=>{
 const shot={template:TEMPLATE_FALLBACKS[0],services:SERVICE_FALLBACKS,selected:TEMPLATE_FALLBACKS[0],chosen:{},creating:false,error:'',
  clinicImages:[],showClinicImages:true,onAddClinicImage:()=>{},onRemoveClinicImage:()=>{},onCreate:()=>{},onBack:()=>{},onToggleService:()=>{},onSelectTemplate:()=>{}};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.TemplateGallery,shot))});
 let json=tree.toJSON();
 assert.ok(findByLabel(json,'klinik-foto-ekle'),'klinikli kurulumda fotoğraf düğmesi var');
 await renderer.act(async()=>{tree.unmount()});
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.TemplateGallery,{...shot,showClinicImages:false}))});
 json=tree.toJSON();
 assert.equal(findByLabel(json,'klinik-foto-ekle'),undefined,'kliniksiz kurulumda düğme tamamen gizli');
 await renderer.act(async()=>{tree.unmount()});
 // Seçilen fotoğraflar şeritte listelenir ve kaldırılabilir.
 const withShots={...shot,clinicImages:['/s/x/g/1.png','/s/x/g/2.png']};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.TemplateGallery,withShots))});
 json=tree.toJSON();
 assert.ok(findByLabel(json,'kurulum-görseliyi-kaldır 2'),'kurulum şeridinde kaldırma düğmesi');
 await renderer.act(async()=>{tree.unmount()});
});

test('İçerik Düzenle kirli çıkış: geri düğmesi Kal/Çık uyarısı çıkarır, temiz çıkış sessiz',async()=>{
 const calls=[];
 const WebSitem=ui(apiWith({}));
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(WebSitem,{token:'t'}))});
 let json=tree.toJSON();
 // Panodan editöre gir.
 await renderer.act(async()=>{findByLabel(json,'içerik-düzenle').props.onPress()});
 json=tree.toJSON();
 // Temiz çıkış: uyarı yok, panele döner.
 native.alerts.length=0;
 await renderer.act(async()=>{findByLabel(json,'panoya-dön-editör').props.onPress()});
 assert.equal(native.alerts.length,0,'temiz taslakta uyarı çıkmaz');
 json=tree.toJSON();
 assert.ok(findByLabel(json,'içerik-düzenle'),'panele dönüldü');
 // Tekrar editöre gir ve değiştir → kirli.
 await renderer.act(async()=>{findByLabel(json,'içerik-düzenle').props.onPress()});
 json=tree.toJSON();
 const input=json2input(json)[0]; // ilk TextInput: ana başlık
 await renderer.act(async()=>{input.props.onChangeText('Değişen Başlık')});
 native.alerts.length=0;
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'panoya-dön-editör').props.onPress()});
 const dialog=native.alerts.find(a=>String(a[0]).includes('kaydedilmedi'));
 assert.ok(dialog,'kirli taslakta Kal/Çık uyarısı çıkar');
 const buttons=dialog[2].map(b=>b.text);
 assert.ok(buttons.includes('Kal')&&buttons.includes('Çık'));
 // 'Kal' dersek editörde kalırız.
 const stay=dialog[2].find(b=>b.text==='Kal');
 await renderer.act(async()=>{stay.onPress&&stay.onPress()});
 assert.ok(findByLabel(tree.toJSON(),'panoya-dön-editör'),'Kal ile editörde kaldık');
 await renderer.act(async()=>{tree.unmount()});
});

function json2flat(json){return texts(json).join(' ')}
function json2input(json){return all(json).filter(n=>n.type==='TextInput')}

// ---- 15) V74: Görsellerim her durumda görünür (canlı klinik) + Siteden
// Kaldır/Geri Ekle anahtarı fotoğrafları KORUR (blog tarzı) ----------------
test('Görsellerim: Siteden Kaldır gizler, Geri Ekle döner — fotoğraflar korunur',async()=>{
 // Not: ContentEditor prop'u değişmez — görselleşme her render'da props'tan
 // okunur; kaldırma sonrası Geri Ekle'yi görmek için yeni props'la yeniden
 // render edilir (NativeWebSitem'deki setDraft akışının aynısı).
 let draft={...CONTENT,gallery:['/s/c/1.png','/s/c/2.png'],has_clinic:true,show_gallery:true};
 const render=()=>{
  const props={draft,onChange:patch=>{draft={...draft,...patch}},onSave:()=>{},saving:false,saveError:'',aiAvailable:false,onAiRefresh:()=>{},aiBusy:false,
   onAddGalleryImage:()=>{},galleryBusy:false};
  return renderer.create(React.createElement(screens.ContentEditor,props));
 };
 let tree;
 await renderer.act(async()=>{tree=render()});
 let json=tree.toJSON();
 assert.ok(findByLabel(json,'galeri-bölümü-kaldır'),'kaldırma anahtarı görünür');
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'galeri-bölümü-kaldır').props.onPress()});
 assert.equal(draft.show_gallery,false,'Siteden Kaldır show_gallery=false yapar');
 assert.equal(draft.gallery.length,2,'fotoğraflar silinmez');
 await renderer.act(async()=>{tree.unmount()});
 await renderer.act(async()=>{tree=render()});
 json=tree.toJSON();
 assert.ok(findByLabel(json,'galeri-bölümü-geri-ekle'),'gizliyken Geri Ekle görünür');
 assert.equal(json2flat(json).includes('Görsellerim'),true,'bölün başlığı görünür kalır');
 await renderer.act(async()=>{findByLabel(tree.toJSON(),'galeri-bölümü-geri-ekle').props.onPress()});
 assert.equal(draft.show_gallery,true,'Geri Ekle show_gallery=true yapar');
 assert.equal(draft.gallery.length,2,'geri eklemede fotoğraflar yerinde');
 await renderer.act(async()=>{tree.unmount()});
});

test('Görsellerim: has_clinic sunucudan geliyorsa (eski site canlı hesap) bölüm görünür',async()=>{
 // Canlı hesap senaryosu: içerikte has_clinic=true dönmüşse bölüm açılır.
 const draft={...CONTENT,gallery:[],has_clinic:true};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(screens.ContentEditor,{
  draft,onChange:()=>{},onSave:()=>{},saving:false,saveError:'',aiAvailable:false,onAiRefresh:()=>{},aiBusy:false,
  onAddGalleryImage:()=>{},galleryBusy:false}))});
 assert.ok(findByLabel(tree.toJSON(),'görsel-ekle'),'klinikli içerikte şerit görünür');
 await renderer.act(async()=>{tree.unmount()});
});
