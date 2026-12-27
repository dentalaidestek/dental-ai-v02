const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const ts=require('typescript');
const directoryPresentation={};
const directorySource=fs.readFileSync(require.resolve('../src/patientDirectoryPresentation.ts'),'utf8');
const directoryCode=ts.transpileModule(directorySource,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
vm.runInNewContext(directoryCode,{exports:directoryPresentation});
const compatibility={};
const compatibilitySource=fs.readFileSync(require.resolve('../src/apiCompatibility.ts'),'utf8');
const compatibilityCode=ts.transpileModule(compatibilitySource,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
vm.runInNewContext(compatibilityCode,{exports:compatibility,Error,String,Object});
const dashboardPresentation={};
const dashboardSource=fs.readFileSync(require.resolve('../src/dashboardPresentation.ts'),'utf8');
const dashboardCode=ts.transpileModule(dashboardSource,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
vm.runInNewContext(dashboardCode,{exports:dashboardPresentation});

function loadApi(fetchImpl){
 const source=fs.readFileSync(require.resolve('../src/api.ts'),'utf8');
 const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
 const exports={};
 vm.runInNewContext(code,{
  exports,
  require:name=>{
   if(name==='./sessionExpiry')return{reportSessionExpiry(){},revalidateSession:async()=>{}};
   if(name==='./apiBase')return{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1',switchToFallbackBase:()=>false,isFallbackBaseActive:()=>false,activeBaseRoot:()=>'https://dentalai.tr',API_BASE:'https://dentalai.tr/api/mobile/v1',FALLBACK_API_BASE:'https://dental-ai-v02.onrender.com/api/mobile/v1'};
   if(name==='./patientDirectoryPresentation')return directoryPresentation;
   if(name==='./dashboardPresentation')return dashboardPresentation;
   if(name==='./apiCompatibility')return compatibility;
   if(name==='expo-secure-store')return{getItemAsync:async()=>null,setItemAsync:async()=>{},deleteItemAsync:async()=>{}};
   if(name==='expo-crypto')return{getRandomBytesAsync:async(n)=>new Uint8Array(Number(n)||32),randomUUID:()=>'00000000-0000-4000-8000-000000000000',digestStringAsync:async()=>'0'.repeat(64)};
   throw Error('unexpected import '+name);
  },
  fetch:fetchImpl,
  AbortController,
  setTimeout,
  clearTimeout
 });
 return exports;
}
function response(payload,status=200){
 return{ok:status>=200&&status<300,status,text:async()=>JSON.stringify(payload)};
}

test('tooth-chart focus requests the authenticated patient endpoint and accepts valid primary FDI',async()=>{
 let observed;
 const api=loadApi(async(url,options)=>{observed={url,options};return response({latest_analysis_tooth:'55'});});
 assert.equal(await api.getToothChartFocus('synthetic-token',8),'55');
 assert.equal(observed.url,'https://dentalai.tr/api/mobile/v1/patients/8/tooth-chart/focus');
 assert.equal(observed.options.headers.Authorization,'Bearer synthetic-token');
 assert.equal(observed.options.credentials,'omit');
});

test('tooth-chart focus rejects invalid patient ids before making a request',async()=>{
 let calls=0;
 const api=loadApi(async()=>{calls++;return response({latest_analysis_tooth:null});});
 await assert.rejects(api.getToothChartFocus('synthetic-token',0),/Geçersiz hasta kimliği/);
 await assert.rejects(api.getToothChartFocus('synthetic-token',8.5),/Geçersiz hasta kimliği/);
 assert.equal(calls,0);
});

test('tooth-chart focus rejects malformed or non-FDI server values',async()=>{
 const api=loadApi(async()=>response({latest_analysis_tooth:'99'}));
 await assert.rejects(api.getToothChartFocus('synthetic-token',8),error=>error.status===502&&/başlangıç dişi/.test(error.message));
});

test('tooth-chart focus accepts an explicit no-analysis response',async()=>{
 const api=loadApi(async()=>response({latest_analysis_tooth:null}));
 assert.equal(await api.getToothChartFocus('synthetic-token',8),null);
});
