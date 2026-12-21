require('./helpers/expoNativeStubs.cjs'); // Node 24 yerel ortam: expo ESM zinciri yerelde stub ile çözülür (CI Node 20 gerçek paketle geçer).
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
require.extensions['.ts']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,f);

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

const text=n=>typeof n==='string'?n:!n?'':(n.children||[]).map(text).join('');
const native={StyleSheet:{create:x=>x},Alert:{alert:(...a)=>{}},Linking:{openURL:async()=>{}},RefreshControl:()=>null,...Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','View'].map(x=>[x,x]))};
function ui(api){
 const exports={};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeWebSitem.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,setTimeout,clearTimeout,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{useIsFocused:()=>true}:n==='./api'?{ApiError:require('../src/api.ts').ApiError}:n==='./siteApi'?api:{}});
 return exports.default;
}
const SITE={slug:'marmara-klinik',template_id:'klinik',template_name:'Klasik Klinik',status:'PUBLISHED',domain_status:'NONE',custom_domain:null,published_at:'2026-12-20T10:00:00',updated_at:'2026-12-20T10:00:00',site_path:'/s/marmara-klinik',editor_path:'/web-sitem',seo_score:94,seo_grade:'Çok İyi',service_count:6,appointment_form_enabled:true,new_appointments:1,appointments_total:2,posts_published:1};
const APPOINTMENTS=[{id:9,name:'Merve Aydın',phone:'0555 111 22 33',topic:'İmplant',note:'Sabah uygun.',status:'NEW',created_at:'2026-12-21T09:30:00'}];

test('web sitem screen renders site status and completes appointment reads',async()=>{
 const calls=[];let listCount=0;
 const api={...require('../src/siteApi.ts'),getSiteOverview:async()=>({has_site:true,site:SITE}),getSiteAppointments:async()=>{listCount++;return listCount===1?APPOINTMENTS:[]},setSiteAppointmentStatus:async(_t,id,action)=>{calls.push(action+':'+id);return{ok:true,status:'READ'}}};
 const Component=ui(api);let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(Component,{token:'A'})));
 const rendered=text(tree.toJSON());
 assert.ok(rendered.includes('Klasik Klinik'));
 assert.ok(rendered.includes('Yayında'));
 assert.ok(rendered.includes('94/100'));
 assert.ok(rendered.includes('Merve Aydın'));
 assert.ok(rendered.includes('1 yeni'));
 await renderer.act(async()=>tree.root.findAllByType('Pressable').find(n=>n.findAllByType(native.Text).some(c=>text(c)==='Okundu')).props.onPress());
 assert.deepEqual(calls,['okundu:9']);
 const siteButton=tree.root.findAllByType('Pressable').find(n=>n.findAllByType(native.Text).some(c=>text(c)==='Siteyi Aç'));
 assert.ok(siteButton);
 await renderer.act(async()=>siteButton.props.onPress());
 await renderer.act(async()=>tree.unmount());
});

test('web sitem screen guides users without a site and stays calm on missing backend',async()=>{
 const api={...require('../src/siteApi.ts'),getSiteOverview:async()=>({has_site:false})};
 const Component=ui(api);let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(Component,{token:'A'})));
 assert.ok(text(tree.toJSON()).includes('Henüz bir web siteniz yok'));
 await renderer.act(async()=>tree.unmount());
 // Sunucuda site uçları yoksa (FastAPI boş 404) bilgi kartı gösterilir, hata kutusu değil;
 // backend hazır olduğunda ekran yenilemeyle kendiliğinden canlanır.
 const {ApiError}=require('../src/api.ts');
 const missing={...require('../src/siteApi.ts'),getSiteOverview:()=>Promise.reject(new ApiError(404,'Not Found'))};
 const Component2=ui(missing);let tree2;
 await renderer.act(async()=>tree2=renderer.create(React.createElement(Component2,{token:'A'})));
 assert.ok(text(tree2.toJSON()).includes('Bu özellük şu anda kullanılamıyor'));
 await renderer.act(async()=>tree2.unmount());
});
