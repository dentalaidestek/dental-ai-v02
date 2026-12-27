// Foto Fikir mobile-web parity contracts: the _ff_auth Bearer bridge, the
// native API client (10 endpoints + first-party image source), the studio
// screen copy and its App.tsx registration fixed by the parity task.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{test}=require('node:test');
const ts=require('typescript');
require.extensions['.ts']=(module,filename)=>module._compile(ts.transpileModule(fs.readFileSync(filename,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,filename);
// api.ts zinciri expo-secure-store / expo-crypto yerel modüllerini ister;
// node'da yüklenemedikleri için test köstebekleriyle karşılanır.
const Module=require('node:module');
const nativeStubs={'expo-secure-store':path.join(__dirname,'helpers/fotoFikirSecureStoreStub.cjs'),'expo-crypto':path.join(__dirname,'helpers/fotoFikirCryptoStub.cjs')};
const origResolveFilename=Module._resolveFilename;
Module._resolveFilename=function(request,...args){return origResolveFilename.call(this,nativeStubs[request]||request,...args)};
const root=path.join(__dirname,'../..');
const src={
 api:fs.readFileSync(root+'/app/foto_fikir_api.py','utf8'),
 ffApi:fs.readFileSync(root+'/mobile/src/fotoFikirApi.ts','utf8'),
 screen:fs.readFileSync(root+'/mobile/src/NativeFotoFikir.tsx','utf8'),
 app:fs.readFileSync(root+'/mobile/App.tsx','utf8'),
};
const ffEndpoints=['','/ideas','/slides','/mevzuat-check','/generate-image','/ig-profile','/reels','/history'];

test('backend _ff_auth keeps the cookie-first web path and adds the mobile Bearer bridge',()=>{
 const body=src.api.slice(src.api.indexOf('def _ff_auth'),src.api.indexOf('@contextmanager'));
 const cookieAt=body.indexOf('request.cookies.get("dental_ai_session")'),authAt=body.indexOf('request.headers.get("authorization")');
 assert.ok(cookieAt>=0&&authAt>cookieAt,'cookie path must be evaluated before the authorization header');
 assert.ok(body.includes('scheme.lower() != "bearer"'),'case-insensitive Bearer prefix');
 assert.ok(body.includes('HTTPAuthorizationCredentials'),'lazy credentials object');
 assert.ok(body.includes('_mobile_user'),'same token mechanism as the mobile v1 routers');
 assert.ok(body.includes('from app import mobile_api as mobile_module'));
 assert.ok(body.includes('"Oturum gerekli."'),'same Turkish 401 copy for invalid or expired Bearer');
});

test('fotoFikirApi.ts declares all eight /api/foto-fikir endpoint callers (brand-kit removed from the mobile client)',()=>{
 assert.ok(src.ffApi.includes('const FF_BASE = FF_SITE + "/api/foto-fikir"'));
 const callers=['getFFBootstrap','suggestFFIdeas','prepareFFSlides','checkFFMevzuat','generateFFImages','getFFIgProfile','getFFReelsPlan','getFFHistory'];
 for(const removed of ['uploadFFBrandKit','generateFFBrandScene','brand-kit'])assert.ok(!src.ffApi.includes(removed),'brand-kit client code must stay removed: '+removed);
 for(const name of callers)assert.ok(new RegExp('export const '+name+' =|export const '+name+'=|export async function '+name).test(src.ffApi),name);
 for(const endpoint of ffEndpoints)assert.ok(src.ffApi.includes('"'+endpoint+'"'),endpoint);
});

test('ffImageSource attaches the Bearer header only to first-party /uploads/foto_fikir paths',()=>{
 assert.ok(src.ffApi.includes('path.startsWith("/uploads/foto_fikir/")'));
 assert.ok(src.ffApi.includes('headers: { Authorization: "Bearer " + token }'));
 const ffApi=require('../src/fotoFikirApi.ts');
 const first=ffApi.ffImageSource('secret','/uploads/foto_fikir/3/ff_x.png');
 assert.equal(first.uri,'https://dentalai.tr/uploads/foto_fikir/3/ff_x.png');
 assert.equal(first.headers.Authorization,'Bearer secret');
 const other=ffApi.ffImageSource('secret','https://cdn.example.com/x.png');
 assert.equal(other.uri,'https://cdn.example.com/x.png');
 assert.equal(other.headers,undefined,'never leak the session token to external hosts');
});

test('ffRequest sends the Bearer header with JSON content-type on POST bodies',async()=>{
 const ffApi=require('../src/fotoFikirApi.ts');
 const original=global.fetch;const calls=[];
 global.fetch=async(url,init)=>{calls.push({url,init});return new Response(JSON.stringify({hooks:['a'],senaryo:[],capcut_adimlari:[]}),{status:200})};
 try{
  await ffApi.getFFReelsPlan('secret','kahve ağartma');
  assert.match(calls[0].url,/\/api\/foto-fikir\/reels$/);
  assert.equal(calls[0].init.headers.Authorization,'Bearer secret');
  assert.equal(calls[0].init.headers['Content-Type'],'application/json');
 }finally{global.fetch=original}
});

test('ffRequest maps a 401 to the Turkish copy and runs the session revalidation probe',async()=>{
 const ffApi=require('../src/fotoFikirApi.ts');
 const original=global.fetch;const token='expired-'+Date.now();const calls=[];
 global.fetch=async(url)=>{calls.push(String(url));return new Response(JSON.stringify({detail:'Oturum gerekli.'}),{status:401})};
 try{
  await assert.rejects(()=>ffApi.getFFHistory(token),error=>error.status===401&&error.message==='Oturum gerekli.');
  assert.ok(calls.some(url=>url.endsWith('/api/foto-fikir/history')));
  assert.ok(calls.some(url=>url.endsWith('/api/mobile/v1/me')),'401 triggers the shared session revalidation flow');
 }finally{global.fetch=original}
});

test('client validation mirrors the backend rules with Turkish copy and no network call',async()=>{
 const ffApi=require('../src/fotoFikirApi.ts');
 const original=global.fetch;global.fetch=()=>{throw Error('unexpected network call')};
 try{
  assert.throws(()=>ffApi.prepareFFSlides('t','konu',2),/3 ile 8 arasında/);
  assert.throws(()=>ffApi.checkFFMevzuat('t',['a','b','c','d','e','f','g','h','i','j','k','l','m']),/1 ile 12 arası/);
  assert.throws(()=>ffApi.prepareFFSlides('t','konu',9),/3 ile 8 arasında/);
  assert.throws(()=>ffApi.getFFReelsPlan('t',''),/Reels konusu gerekli/);
  await assert.rejects(async()=>ffApi.generateFFImages('t',{topic:'',styleId:'sade-klinik',slides:[],includeName:false}),/Konu ve en az bir slayt metni gerekli/);
 }finally{global.fetch=original}
});

test('generate-image waits on the long 600s deadline before the 408 timeout',async t=>{
 const ffApi=require('../src/fotoFikirApi.ts');
 const original=global.fetch;
 t.mock.timers.enable({apis:['setTimeout']});
 global.fetch=(_url,options)=>new Promise((_,reject)=>options.signal.addEventListener('abort',()=>reject(new Error('aborted'))));
 try{
  const pending=assert.rejects(()=>ffApi.generateFFImages('t',{topic:'konu',styleId:'sade-klinik',slides:[{headline:'Başlık',body:'Metin'}],includeName:false}),error=>error.status===408);
  t.mock.timers.tick(600000);
  await pending;
 }finally{global.fetch=original;t.mock.timers.reset()}
});

test('the studio screen keeps the quota header and the fikir → görünüm → görseller flow',()=>{
 assert.ok(src.screen.includes('Bu ay {quota?quota.used:0}/{quota?quota.limit:30} görsel'));
 assert.ok(src.screen.includes('Örnek çıktı (mock) modu etkin'),'mock warning when payload.mock');
 assert.ok(!/sunucu/i.test(src.screen)&&!src.screen.includes('anahtar'),'no technical wording on screen');
 for(const step of ['1. Fikir','2. Görünüm','3. Görseller'])assert.ok(src.screen.includes(step),step);
 assert.ok(src.screen.includes('{stepChip(1,"Fikir")}{stepChip(2,"Görünüm")}{stepChip(3,"Görseller")}'),'exactly three step chips: Fikir, Görünüm, Görseller');
 // Kullanıcı akışı: fikri seç → görünümde stili seç → en sonda "Görseli
 // Oluştur" → sonuçta "Fikir adımına dön". Karusel metin hazırlığı mobilde
 // yok; web şablonunda duruyor.
 assert.ok(!src.screen.includes('Konu adımına dön'),'confusing back-to-topic button removed');
 assert.ok(!src.screen.includes('Karusel (slaytlı gönderi)'),'carousel prep card is not on the mobile screen');
 assert.ok(!src.screen.includes('Slayt metinlerini hazırla')&&!src.screen.includes('Mevzuat kontrolü yap'),'slide/mevzuat prep UI stays on web only');
 const produceAt=src.screen.indexOf('"Görseli Oluştur"}'),resultsAt=src.screen.indexOf('step===3&&<View style={card}>');
 assert.ok(produceAt>=0&&resultsAt>produceAt,'the create button lives at the end of the style step, before the results step');
 const styleGridAt=src.screen.indexOf('Görsel stili');
 assert.ok(styleGridAt>=0&&styleGridAt<produceAt,'style selection comes before the create button');
 assert.ok(src.screen.includes('Fikir adımına dön'),'results step offers the return-to-ideas action');
 assert.ok(src.screen.includes('kaydırmalı galeride listelenir'),'multi-select explains the swipeable outcome in one sentence');
 assert.ok(src.screen.includes('Devam: Görsel üretimi'),'idea step continues to the look step');
 assert.ok(src.screen.includes('Görselin sağ alt köşesine adım yazılsın'));
 assert.ok(src.screen.includes('useState(true)'),'adım yazma varsayılan açık');
 assert.ok(src.screen.includes('Fikir öner')&&src.screen.includes('Görseli Oluştur'));
 assert.ok(src.screen.includes('normalizeFFError('),'screen errors flow through the central normalize');
 assert.ok(src.screen.includes('setIdeaAudit(r.creative_audit||null)'),'idea audit panel is rendered from the ideas response');
 assert.ok(src.screen.includes('function produce(){if(pickedCount>0)return void generateFromIdeas();return void generate()}'),'one produce entry picks the ideas or topic path automatically');
});

test('backend image pipeline wires Claude art direction and the gemini→openai chain',()=>{
 assert.ok(src.api.includes('def _ff_openai_image'),'second image provider exists');
 assert.ok(src.api.includes('def _ff_render_image'),'provider chain entry exists');
 assert.ok(src.api.includes('if _ff_has_gemini():\n        try:\n            return _ff_gemini_image(prompt)'),'gemini first');
 assert.ok(src.api.includes('attempts.append("Gemini: " + str(exc))')&&src.api.includes('attempts.append("OpenAI: " + str(exc))'),'a broken provider does not sink the call; the chain falls across providers');
 assert.ok(src.api.includes('"engine": {"text": _ff_has_claude(), "image": _ff_has_image_engine(), "mock": _ff_mock()}'),'bootstrap engine flag covers both providers');
 assert.ok(src.api.includes('mock = _ff_mock() or not _ff_has_image_engine()'),'mock decision covers both providers');
 assert.ok(src.api.includes('art = _ff_claude_art_direction(topic, style, slides)'),'claude art direction is fetched in the generate path');
 assert.ok(src.api.includes('pool.submit(_ff_render_image, prompt)'),'slides render through the provider chain');
 assert.ok(src.api.includes('Sanat yönetimi: '),'art note is appended to the director prompt');
 assert.ok(src.api.includes('provider_note = _ff_clean(detail, 300)'),'first real provider reason is captured per request');
 assert.ok(src.api.includes('"provider_note": provider_note'),'the real reason reaches the client payload');
 assert.ok(src.api.includes('Sağlayıcı ayrıntısı: '),'total-failure note carries the provider detail');
 assert.ok(src.api.includes('responseModalities": modalities')&&src.api.includes('(["IMAGE"], ["TEXT", "IMAGE"])'),'gemini modalities are retried per model');
 assert.ok(src.api.includes('body_text = exc.read()'),'http error bodies are logged and surfaced');
});

test('the studio screen shows the real provider reason when generation fails',()=>{
 assert.ok(src.screen.includes('result.uyari||'),'the server uyari (with provider detail) is shown instead of a hardcoded line');
 assert.ok(src.screen.includes('Sağlayıcı ayrıntısı: '+'+result.provider_note')||src.screen.includes('?" Sağlayıcı ayrıntısı: "+result.provider_note'),'partial failures surface the provider note too');
 assert.ok(src.ffApi.includes('provider_note?: string'),'api type carries the provider note');
});

test('step two saves every generated image to the device gallery with a top-right save pill',()=>{
 assert.ok(src.screen.includes('expo-file-system/legacy')&&src.screen.includes('expo-sharing'),'download stack imported');
 assert.ok(src.screen.includes('expo-media-library'),'gallery save module imported');
 assert.ok(src.screen.includes('MediaLibrary.saveToLibraryAsync'),'image goes straight to the device gallery');
 assert.ok(src.screen.includes('MediaLibrary.requestPermissionsAsync'),'gallery permission asked before saving');
 assert.ok(src.screen.includes('Galeriye kaydedildi'),'success copy after the gallery save');
 assert.ok(src.screen.includes('accessibilityLabel="Görseli indir"'),'save pill is the per-image download action');
 assert.ok(src.screen.includes('İndiriliyor…'),'busy label on the save pill');
 assert.ok(src.screen.includes('dlOk[index]?"Kaydedildi":"İndir"'),'save pill sits on the image top-right');
 assert.ok(src.screen.includes('Tümünü kaydet'),'bulk save action next to the gallery title');
 assert.ok(src.screen.includes('FileSystem.downloadAsync'),'cache download with the authorized headers');
 assert.ok(src.screen.includes('FileSystem.writeAsStringAsync'),'base64 fallback writer');
 assert.ok(src.screen.includes('Sharing.shareAsync'),'share/save sheet stays as the fallback when the gallery permission is denied');
 assert.ok(src.screen.includes('ffErrorCopy("download")'),'friendly download error copy comes from the api module');
 assert.ok(src.ffApi.includes('Görsel indirilemedi. Lütfen tekrar deneyin.'),'download copy text');
});

test('ideas are selectable cards that drive one image per idea in a single call',()=>{
 assert.ok(src.screen.includes('accessibilityRole="checkbox"')&&src.screen.includes('accessibilityState={{checked:picked}}'),'idea cards are checkboxes');
 assert.ok(src.screen.includes('Görseli Oluştur'),'selected ideas go straight to image creation');
 assert.ok(src.screen.includes('generateFromIdeas'),'per-idea generation path exists');
 assert.ok(src.screen.includes('slides:picked.map(idea=>({headline:idea.title'),'each selected idea becomes one image in the single generate call');
 assert.ok(src.screen.includes('slideList:FFSlide[]=[{headline:topic.trim().slice(0,120),body:""}]'),'a written topic alone renders as one image');
});

test('Instagram Profili stays its own screen from the social category; the studio duplicate is removed (V101)',()=>{
 const igScreen=fs.readFileSync(root+'/mobile/src/NativeInstagramProfile.tsx','utf8');
 assert.ok(src.app.includes('import NativeInstagramProfile from"./src/NativeInstagramProfile"'),'screen imported');
 assert.ok(src.app.includes('name="InstagramProfile" options={{title:"Instagram Profili"}}'),'route registered');
 assert.ok(src.app.includes('target:"InstagramProfile"'),'social category entry exists');
 // V101 (kullanıcı: 'fikir öner kısmından Instagram profili butonunu çıkar,
 // zaten sosyal diş hekimliği kısmında var'): stüdyodaki kopya kart kaldırıldı.
 assert.ok(!src.app.includes('onInstagram='),'studio no longer wires a duplicate Instagram entry');
 assert.ok(!src.screen.includes('Instagram Profili'),'studio screen must not render the Instagram card');
 for(const label of ['Hesap planı','Gönderi fikirleri','Profil planı üret','Fikir üret','Kopyala','Kopyalandı','Bio önerisi','İlk 9 gönderi planı'])
  assert.ok(igScreen.includes(label),label);
 assert.ok(igScreen.includes('accessibilityLabel="Bio önerisini kopyala"'),'bio copy is accessible');
 const emoji=/[\u{1F300}-\u{1FAFF}\u{1F000}-\u{1F02F}\u{2600}-\u{26FF}\u{2700}-\u{27BF}\u{FE0F}\u{2190}-\u{21FF}]/u;
 assert.ok(!emoji.test(igScreen),'emoji in NativeInstagramProfile.tsx');
});

test('fotoFikirApi.ts keeps one central friendly error copy with no technical leaks',()=>{
 assert.ok(src.ffApi.includes('Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.'),'ideas copy');
 assert.ok(src.ffApi.includes('Görsel şu anda oluşturulamadı. Lütfen tekrar deneyin.'),'generate copy');
 assert.ok(src.ffApi.includes('"Oturum gerekli."'),'401 copy unchanged');
 assert.ok(src.ffApi.includes('export function normalizeFFError'),'central normalize entry point');
 assert.ok(src.ffApi.includes('export class FFUserError'),'client validation errors stay friendly');
 for(const banned of ['Sunucu','sunucu','(404)','endpoint'])assert.ok(!src.ffApi.includes(banned),'no leak in the api module: '+banned);
});

test('the screen wires seven endpoint callers and the Instagram screen wires the plan callers',()=>{
 const igScreen=fs.readFileSync(root+'/mobile/src/NativeInstagramProfile.tsx','utf8');
 for(const name of ['getFFBootstrap','suggestFFIdeas','generateFFImages','getFFReelsPlan','getFFHistory'])
  assert.ok(src.screen.includes(name),name);
 for(const name of ['prepareFFSlides','checkFFMevzuat'])
  assert.ok(new RegExp('export (async )?(const |function )'+name).test(src.ffApi),'slide/mevzuat callers stay in the api client for web parity: '+name);
 for(const name of ['getFFIgProfile','suggestFFIdeas','Clipboard.setStringAsync'])
  assert.ok(igScreen.includes(name),'Instagram screen caller: '+name);
 assert.ok(src.screen.includes('ffImageSource(token,')&&src.screen.includes('<Image source={ffImageSource(token,'),'gallery uses the Bearer-header image pattern');
 assert.ok(src.screen.includes('Yönetmenlik: {row.shot}'),'reels shot row');
 assert.ok(src.screen.includes('Görseli aç'),'history preview entry');
});

test('App.tsx registers the FotoFikir screen and the social category entry with the dashboard card art',()=>{
 assert.ok(src.app.includes('import NativeFotoFikir from"./src/NativeFotoFikir"'));
 assert.ok(src.app.includes('name="FotoFikir" options={{title:"Foto Fikir — İçerik stüdyosu"}}'));
 const screenAt=src.app.indexOf('name="FotoFikir"');
 assert.ok(screenAt>src.app.indexOf('name="Academic"'),'registered next to the Academic screen');
 assert.ok(src.app.slice(screenAt-80,screenAt).includes('SessionScope scope={`${token}:${user.id}:foto-fikir`}')||src.app.includes('SessionScope scope={`${token}:${user.id}:foto-fikir`}'));
 // Dört kategorili ana ekran (V17): Foto Fikir girişi Sosyal Diş Hekimliği
 // kategorisi içindedir, eski tek-kart VisualFeature girişi kalkmıştır.
 assert.ok(src.app.includes('{title:"Foto Fikir",description:"Mevcut içerik stüdyosunu açın.",asset:"/static/dashboard/dental_ai_foto_fikir_card.webp",tint:"#EEF4FD",target:"FotoFikir"}'));
 assert.ok(src.app.includes('target:"InstagramProfile"'),'Instagram Profili sits next to Foto Fikir in the social category');
 assert.ok(!src.app.includes('title="Foto Fikir — İçerik stüdyosu" description='),'stale single-card home entry removed');
 assert.ok(src.app.includes('asset.startsWith("/")?"https://dentalai.tr"+asset'),'backwards-compatible full-URL asset support');
});

test('the new Foto Fikir TS/TSX files carry no emoji and keep Turkish labels',()=>{
 const emoji=/[\u{1F300}-\u{1FAFF}\u{1F000}-\u{1F02F}\u{2600}-\u{26FF}\u{2700}-\u{27BF}\u{FE0F}\u{2190}-\u{21FF}]/u;
 assert.ok(!emoji.test(src.ffApi),'emoji in fotoFikirApi.ts');
 assert.ok(!emoji.test(src.screen),'emoji in NativeFotoFikir.tsx');
 for(const label of ['Foto Fikir','Reels Çekim Planı','Son İşlemler','Kancalar','Senaryo','Kurgu adımları (CapCut)'])
  assert.ok(src.screen.includes(label),label);
 assert.ok(!src.screen.includes('Instagram Profili'),'V101: Instagram Profili kartı stüdyodan kaldırıldı (tek giriş Sosyal Diş Hekimliği kategorisinde)');
 for(const removed of ['Marka Kiti','Sahne görseli üret','Fotoğraf seç ve yükle'])assert.ok(!src.screen.includes(removed),'brand-kit screen code must stay removed: '+removed);
});

test('response types gain role, style_recommendation, tips, uretim_ms and skipped fields',()=>{
 for(const token of ['role?: string | null','FFStyleRecommendation','style_recommendation?: FFStyleRecommendation','suggestion?: FFStyleRecommendation','tips?: string[]','uretim_ms?: number','skipped?: number'])
  assert.ok(src.ffApi.includes(token),token);
 assert.ok(src.ffApi.includes('uretim_ms?: number; skipped?: number'),'generate-image result carries uretim_ms and skipped');
 assert.ok(src.ffApi.includes('if (slides.length > 8) throw new FFUserError(400, "En fazla 8 slayt gönderilebilir.");'),'client mirrors the 9-slide backend edge');
});

test('the studio screen shows tips, the style suggestion and the ready note with uretim_ms',()=>{
 assert.ok(src.screen.includes('Önerilen stil: '),'style recommendation line');
 assert.ok(src.screen.includes('setStyleId(recommendation.style_id)'),'tapping the suggestion selects the style');
 assert.ok(src.screen.includes('görsel hazır')&&src.screen.includes('result.uretim_ms'),'ready note carries uretim_ms');
 assert.ok(src.screen.includes('result.uretim_ms/1000'),'seconds format in the ready note');
 // Dürüst üç durum: hazır / eksik / üretilemedi; eksik veya başarısız istek
 // aynı ekranda Tekrar dene / Eksikleri yeniden üret butonu sunar.
 assert.ok(src.screen.includes('Görseller üretilemedi')&&src.screen.includes('Eksikleri yeniden üret'),'honest failure and partial-retry copy');
 assert.ok(src.screen.includes('genNoteKind')&&src.screen.includes('async function retryGenerate('),'result note is tri-state with a retry path');
 assert.ok(src.screen.includes('setGenTips(result.tips||[])'),'generation tips rendered');
 assert.ok(src.screen.includes('setIdeaTips(r.tips||[])'),'idea tips rendered');
 assert.ok(src.screen.includes('reels.tips||[]'),'reels tips rendered');
});
