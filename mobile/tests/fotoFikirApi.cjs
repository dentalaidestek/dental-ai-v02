// Foto Fikir hata normalize sözleşmeleri: kullanıcıya görünen her hata tek
// noktadan kısa ve dost Türkçe cümleye çevrilir; durum kodu, adres, ham JSON
// gibi teknik detaylar ekrana sızmaz (gerçek neden konsola yazılır).
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{test}=require('node:test');
const ts=require('typescript');
require.extensions['.ts']=(module,filename)=>module._compile(ts.transpileModule(fs.readFileSync(filename,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,filename);
// api.ts zinciri expo-secure-store / expo-crypto yerel modüllerini ister;
// node'da yüklenemezler, test köstebekleriyle karşılanır.
const Module=require('node:module');
const stubDir=path.join(__dirname,'helpers');
const nativeStubs={'expo-secure-store':path.join(stubDir,'fotoFikirSecureStoreStub.cjs'),'expo-crypto':path.join(stubDir,'fotoFikirCryptoStub.cjs')};
const origResolveFilename=Module._resolveFilename;
Module._resolveFilename=function(request,...args){return origResolveFilename.call(this,nativeStubs[request]||request,...args)};
const ffApi=require('../src/fotoFikirApi.ts');
const {ApiError}=require('../src/api.ts');

// Yasak: teknik terimler ve ham detaylar kullanıcıya asla gösterilmez.
const BANNED=/sunucu|endpoint|anahtar|\b404\b|http|\/api\/|\bAPI\b/i;
const SCOPES=['bootstrap','ideas','slides','mevzuat','generate','ig','reels','history','download'];

test('ffErrorCopy every scope returns short friendly Turkish copy with no technical leaks',()=>{
 for(const scope of SCOPES){
  const copy=ffApi.ffErrorCopy(scope);
  assert.ok(copy.length>10&&copy.length<80,scope+' copy length');
  assert.ok(copy.endsWith('deneyin.')||copy.includes('Lütfen'),scope+' copy invites a retry');
  assert.ok(!BANNED.test(copy),scope+' copy leaks technique: '+copy);
 }
 assert.equal(ffApi.ffErrorCopy('ideas'),'Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.');
 assert.equal(ffApi.ffErrorCopy('generate'),'Görsel şu anda oluşturulamadı. Lütfen tekrar deneyin.');
 assert.equal(ffApi.ffErrorCopy('download'),'Görsel indirilemedi. Lütfen tekrar deneyin.');
});

test('normalizeFFError keeps client validation copy and rewrites everything else',()=>{
 const user=ffApi.normalizeFFError('ideas',new ffApi.FFUserError(400,'Konu ipucu en fazla 200 karakter olabilir.'));
 assert.equal(user.message,'Konu ipucu en fazla 200 karakter olabilir.','validation copy is already friendly');
 assert.equal(user.status,400);
 for(const raw of [new Error('Sunucu hatası 500 {"detail":{"engine":"x"}}'),new TypeError('failed to fetch'),'string error',undefined]){
  const normalized=ffApi.normalizeFFError('slides',raw);
  assert.equal(normalized.message,'Slayt metinleri şu anda hazırlanamadı. Lütfen tekrar deneyin.');
  assert.ok(!BANNED.test(normalized.message),'normalized copy leaks technique: '+normalized.message);
 }
 const auth=ffApi.normalizeFFError('generate',new ApiError(401,'raw detail'));
 assert.equal(auth.message,'Oturum gerekli.');
 assert.equal(auth.status,401);
});

test('a server 500 with raw JSON detail becomes the scope copy end-to-end',async()=>{
 const original=global.fetch;
 global.fetch=async()=>new Response(JSON.stringify({detail:"{'engine':'mock-x','trace':'abc-123'}"}),{status:500});
 try{
  await assert.rejects(()=>ffApi.suggestFFIdeas('t','konu'),error=>{
   assert.equal(error.status,500);
   assert.equal(error.message,'Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.');
   assert.ok(!BANNED.test(error.message));
   assert.ok(!error.message.includes('engine'),'raw payload must not leak');
   return true;
  });
 }finally{global.fetch=original}
});

test('404 Not Found, non-JSON body and empty body all stay friendly for ideas',async()=>{
 const original=global.fetch;
 try{
  global.fetch=async()=>new Response(JSON.stringify({detail:'Not Found'}),{status:404});
  await assert.rejects(()=>ffApi.suggestFFIdeas('t','konu'),error=>{
   assert.equal(error.status,404);
   assert.equal(error.message,'Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.');
   assert.ok(!/404/.test(error.message),'status code must not leak');
   return true;
  });
  global.fetch=async()=>new Response('<html>bad gateway</html>',{status:502});
  await assert.rejects(()=>ffApi.suggestFFIdeas('t','konu'),error=>error.message==='Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.');
  global.fetch=async()=>new Response('',{status:200});
  await assert.rejects(()=>ffApi.suggestFFIdeas('t','konu'),error=>error.message==='Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.');
 }finally{global.fetch=original}
});

test('image generation failure surfaces the dedicated copy, never the raw detail',async()=>{
 const original=global.fetch;
 global.fetch=async()=>new Response(JSON.stringify({detail:'Yapılandırma eksik: provider key missing'}),{status:500});
 try{
  await assert.rejects(()=>ffApi.generateFFImages('t',{topic:'konu',styleId:'sade-klinik',slides:[{headline:'Başlık',body:'Metin'}],includeName:false}),error=>{
   assert.equal(error.message,'Görsel şu anda oluşturulamadı. Lütfen tekrar deneyin.');
   assert.ok(!BANNED.test(error.message),'generate copy leaks technique: '+error.message);
   return true;
  });
 }finally{global.fetch=original}
});

test('offline failure keeps the dedicated internet copy with a safe status',async()=>{
 const original=global.fetch;
 global.fetch=async()=>{throw new TypeError('Network request failed')};
 try{
  await assert.rejects(()=>ffApi.getFFHistory('t'),error=>{
   assert.equal(error.status,503);
   assert.equal(error.message,'İnternet bağlantısı kurulamadı. Bağlantınızı kontrol edip tekrar deneyin.');
   assert.ok(!BANNED.test(error.message));
   return true;
  });
 }finally{global.fetch=original}
});

test('client validation keeps its specific Turkish copy without any network call',()=>{
 const original=global.fetch;global.fetch=()=>{throw Error('unexpected network call')};
 try{
  assert.throws(()=>ffApi.prepareFFSlides('t','konu',2),/3 ile 8 arasında/);
  assert.throws(()=>ffApi.getFFReelsPlan('t',''),/Reels konusu gerekli/);
 }finally{global.fetch=original}
});
