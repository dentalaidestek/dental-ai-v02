require('./helpers/expoNativeStubs.cjs'); // Node 24 yerel ortam: expo ESM zinciri yerelde stub ile çözülür (CI Node 20 gerçek paketle geçer).
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ts=require('typescript');

require.extensions['.ts']=(module,filename)=>{
 const output=ts.transpileModule(fs.readFileSync(filename,'utf8'),{
  compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}
 }).outputText;
 module._compile(output,filename);
};

const compatibility=require('../src/apiCompatibility.ts');
const apiSource=fs.readFileSync(path.join(__dirname,'../src/api.ts'),'utf8');

function loadApi(status,body){
 const compiled=ts.transpileModule(apiSource,{
  fileName:'api.ts',
  compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}
 }).outputText;
 const exports={};
 const dependencies={
  './sessionExpiry':{reportSessionExpiry:()=>{},revalidateSession:async()=>{}},
  './apiBase':{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1',switchToFallbackBase:()=>false,isFallbackBaseActive:()=>false,activeBaseRoot:()=>'https://dentalai.tr',API_BASE:'https://dentalai.tr/api/mobile/v1',FALLBACK_API_BASE:'https://dental-ai-v02.onrender.com/api/mobile/v1'},
  './patientDirectoryPresentation':{normalizePatientDirectorySearch:value=>String(value).trim().replace(/\\s+/g,' ')},
  './dashboardPresentation':{isDashboardProgramEvent:()=>true},
  './apiCompatibility':compatibility,
 };
 vm.runInNewContext(compiled,{
  exports,
  require:name=>{
   if(!(name in dependencies)){if(name==='expo-secure-store')return{getItemAsync:async()=>null,setItemAsync:async()=>{},deleteItemAsync:async()=>{}};if(name==='expo-crypto')return{getRandomBytesAsync:async(n)=>new Uint8Array(Number(n)||32),randomUUID:()=>'00000000-0000-4000-8000-000000000000',digestStringAsync:async()=>'0'.repeat(64)};throw new Error('Unexpected API test dependency: '+name);}
   return dependencies[name];
  },
  fetch:async()=>({ok:status>=200&&status<300,status,text:async()=>JSON.stringify(body)}),
  AbortController,
  setTimeout,
  clearTimeout,
  URLSearchParams,
  encodeURIComponent,
  Number,
  Math,
  JSON,
  Array,
  Set,
  Map,
  Promise,
  Error,
  Date,
  RegExp,
  String,
  Object,
 });
 return exports;
}

test('bare FastAPI 404 is identified as a missing server route, not an app-update instruction',()=>{
 const error={status:404,message:compatibility.MISSING_API_ROUTE_MESSAGE};
 assert.equal(compatibility.isMissingApiRoute404(error),true);
 assert.match(compatibility.MISSING_API_ROUTE_MESSAGE,/şu anda kullanılamıyor/i);
 assert.doesNotMatch(compatibility.MISSING_API_ROUTE_MESSAGE,/uygulamayı güncelle/i);
});

test('resource-level 404 remains distinct from a missing route',()=>{
 assert.equal(compatibility.isMissingApiRoute404({status:404,message:'Hasta bulunamadı.'}),false);
 assert.equal(compatibility.isMissingApiRoute404({status:403,message:compatibility.MISSING_API_ROUTE_MESSAGE}),false);
 assert.equal(compatibility.isMissingApiRoute404({status:500,message:compatibility.MISSING_API_ROUTE_MESSAGE}),false);
});

test('request maps only a bare 404 Not Found response to the server compatibility hint',async()=>{
 const api=loadApi(404,{detail:'Not Found'});
 await assert.rejects(
  ()=>api.request('/patients/7/media/uploads/key','synthetic-token'),
  error=>error.status===404&&error.message===compatibility.MISSING_API_ROUTE_MESSAGE
 );
});

test('request preserves a specific patient-not-found response instead of labelling it a missing route',async()=>{
 const api=loadApi(404,{detail:'Hasta bulunamadı.'});
 await assert.rejects(
  ()=>api.request('/patients/7','synthetic-token'),
  error=>error.status===404&&error.message==='Hasta bulunamadı.'
 );
});

test('api client imports the shared route compatibility contract',()=>{
 assert.match(apiSource,/MISSING_API_ROUTE_MESSAGE/);
 assert.match(apiSource,/rawDetail===\"Not Found\"/);
});

function loadModernApi(status,body){
 const source=fs.readFileSync(path.join(__dirname,'../src/modernApi.ts'),'utf8');
 const compiled=ts.transpileModule(source,{
  fileName:'modernApi.ts',
  compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}
 }).outputText;
 const exports={};
 class ApiError extends Error{constructor(code,message){super(message);this.status=code}}
 const dependencies={
  './chatFiles':{validateChatFile:value=>value},
  './api':{ApiError,API_BASE:'https://dentalai.tr/api/mobile/v1'},
  './sessionExpiry':{revalidateSession:async()=>{}},
  './notificationState':{normalizeNotificationReadAt:value=>value},
  './apiCompatibility':compatibility,
 };
 vm.runInNewContext(compiled,{
  exports,
  require:name=>{
   if(!(name in dependencies))throw new Error('Unexpected modern API test dependency: '+name);
   return dependencies[name];
  },
  fetch:async()=>({ok:status>=200&&status<300,status,text:async()=>JSON.stringify(body)}),
  AbortController,
  setTimeout,
  clearTimeout,
  FormData:class FormData{},
  URLSearchParams,
  encodeURIComponent,
  Number,
  Math,
  JSON,
  Array,
  Set,
  Map,
  Promise,
  Error,
  Date,
  RegExp,
  String,
  Object,
 });
 return exports;
}

test('modern chat receipt client maps a bare 404 to the same server route compatibility hint',async()=>{
 const api=loadModernApi(404,{detail:'Not Found'});
 await assert.rejects(
  ()=>api.getConsultationMessageReceipt('synthetic-token',22,'abcdefghijklmnop'),
  error=>error.status===404&&error.message===compatibility.MISSING_API_ROUTE_MESSAGE
 );
});

test('modern chat receipt client preserves a case-specific 404',async()=>{
 const api=loadModernApi(404,{detail:'Görüşme bulunamadı.'});
 await assert.rejects(
  ()=>api.getConsultationMessageReceipt('synthetic-token',22,'abcdefghijklmnop'),
  error=>error.status===404&&error.message==='Görüşme bulunamadı.'
 );
});


test('tooth-chart focus maps a bare missing route to the shared server compatibility hint',async()=>{
 const api=loadApi(404,{detail:'Not Found'});
 await assert.rejects(
  ()=>api.getToothChartFocus('synthetic-token',8),
  error=>error.status===404&&error.message===compatibility.MISSING_API_ROUTE_MESSAGE
 );
});

test('modern clinical media maps a bare missing route but preserves a patient-scoped 404',async()=>{
 const missingRoute=loadModernApi(404,{detail:'Not Found'});
 await assert.rejects(
  ()=>missingRoute.getMedia('synthetic-token',8),
  error=>error.status===404&&error.message===compatibility.MISSING_API_ROUTE_MESSAGE
 );
 const missingPatient=loadModernApi(404,{detail:'Hasta bulunamadı.'});
 await assert.rejects(
  ()=>missingPatient.getMedia('synthetic-token',8),
  error=>error.status===404&&error.message==='Hasta bulunamadı.'
 );
});
