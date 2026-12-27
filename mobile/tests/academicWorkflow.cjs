const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
const compile=file=>ts.transpileModule(fs.readFileSync(require.resolve(file),'utf8'),{fileName:file,compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020,jsx:ts.JsxEmit.React}}).outputText;
function api(request=async()=>({})){const exports={};vm.runInNewContext(compile('../src/academicApi.ts'),{exports,require:()=>({request})});return exports}
const text=n=>typeof n==='string'?n:!n?'':(n.children||[]).map(text).join('');
const button=(t,label)=>t.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(c=>text(c)===label));
function composerComponent(native){const exports={};vm.runInNewContext(compile('../src/NativeAcademicComposer.tsx'),{exports,require:n=>n==='react'?{...React,default:React}:native});return exports.default;}
const svgNamed={Path:'Path',Rect:'Rect',Line:'Line',Polyline:'Polyline',Circle:'Circle'};
const SvgShim=props=>React.createElement('Svg',props);
svgNamed.Svg=SvgShim;
const svgNative={...svgNamed,default:SvgShim};
function iconsModule(){return plainModule('../src/academicIcons.tsx',{react:{...React,default:React},'react-native-svg':svgNative})}
function actionsComponent(native){const exports={};vm.runInNewContext(compile('../src/NativeAcademicAnswerActions.tsx'),{exports,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='expo-clipboard'?{setStringAsync:async()=>{}}:n==='./academicApi'?{feedback:async()=>({ok:true,vote:'none'})}:n==='./academicAnswerActions'?plainModule('../src/academicAnswerActions.ts'):n==='./academicIcons'?iconsModule():n==='react-native-svg'?svgNative:{}});return exports.default}
function plainModule(file,requireMap={}){const exports={};vm.compileFunction(compile(file),['exports','require'])(exports,name=>requireMap[name]||{});return exports}
function answerTextComponent(native){return plainModule('../src/NativeAnswerText.tsx',{react:{...React,default:React},'react-native':native}).default}
const running={id:12,status:'RUNNING',stage:'Synthetic generation',question:'Synthetic question'};

test('academic cancellation uses the selected course and validates the run id',async()=>{const calls=[],a=api(async(...args)=>{calls.push(args);return{run:{...running,status:'CANCELLED',stage:'Kullanıcı tarafından iptal edildi',partial:'',error:'Bu çalışma iptal edildi.'}}});const result=await a.cancelRun('token',3,12);assert.equal(result.status,'CANCELLED');assert.equal(calls[0][0],'/academic/courses/3/runs/12/cancel');assert.equal(calls[0][1],'token');assert.equal(calls[0][2].method,'POST');await assert.rejects(a.cancelRun('token',3,0));});
test('academic file access rejects external and cross-course bearer destinations',()=>{const a=api();assert.equal(a.academicFilePath(1,'/notes/courses/1/ai/messages/2/pdf?part=1'),'/api/mobile/v1/academic/courses/1/messages/2/pdf?part=1');for(const p of ['https://evil.test','/api/mobile/v1/academic/courses/2/materials/1/file','/api/mobile/v1/academic/courses/1/materials/../file','/notes/courses/1/ai/messages/2/pdf?other=1'])assert.throws(()=>a.academicFilePath(1,p));});

const timelineItem=(id,overrides={})=>({id,role:'ASSISTANT',content:'Synthetic answer',created_at:'2026-11-19T10:00:00.000Z',quiz:null,quiz_stale:false,artifact:null,sources:[],vote:null,...overrides});
test('academic timeline accepts every live server datetime shape and canonicalizes for Hermes',async()=>{
 // Canlı sunucu tarihleri offset'siz naive UTC döner; Date.parse bu biçimlerde
 // Hermes'te NaN üretir. İstemci elle ayrıştırıp kanonik Z formuna çevirir.
 const mod=api();
 const shapes=[
  ['2026-11-29T01:32:35.519428','2026-11-29T01:32:35.519Z'],
  ['2026-11-29 01:32:35','2026-11-29T01:32:35.000Z'],
  ['2026-11-29T01:32:35.5','2026-11-29T01:32:35.500Z'],
  ['2026-11-29T01:32:35.519428+00:00','2026-11-29T01:32:35.519Z'],
  ['2026-11-29T01:32:35.519428+03:00','2026-11-28T22:32:35.519Z'],
  ['2026-11-29T01:32:35Z','2026-11-29T01:32:35.000Z'],
  ['2026-11-29T01:32','2026-11-29T01:32:00.000Z'],
 ];
 for(const [raw,expected] of shapes)assert.equal(mod.normalizeAcademicTimestamp(raw),expected,raw);
 assert.equal(mod.normalizeAcademicTimestamp('not-a-date'),null);
 assert.equal(mod.normalizeAcademicTimestamp(''),null);
 assert.equal(mod.normalizeAcademicTimestamp(null),null);
 assert.equal(mod.normalizeAcademicTimestamp('2026-13-40T99:99:99Z'),null);
 const items=[timelineItem(1,{created_at:'2026-11-29 01:32:35.519428'}),timelineItem(2,{created_at:'2026-11-29T01:33:00.519428+03:00'})];
 const page=await api(async()=>({items,next_before:null})).timeline('token',3);
 assert.equal(page.items[0].created_at,'2026-11-29T01:32:35.519Z');
 assert.equal(page.items[1].created_at,'2026-11-28T22:33:00.519Z');
 // Upload receipt ve learning tarihleri de aynı yol üzerinden doğrulanır.
 await assert.rejects(api(async()=>({course_id:3,request_key:'k'.repeat(20),material_id:1,name:'not.pdf',mime:'application/pdf',size:10,content_sha256:'a'.repeat(64),payload_hash:'b'.repeat(64),created_at:'hatalı'})).uploadReceipt('token',3,'k'.repeat(20)),'Akademik dosya kayıt fişi doğrulanamadı.');
});
test('timeline tolerates evidence-heavy messages by clamping sources instead of dropping the whole history',async()=>{
 const a=api(async()=>({items:[timelineItem(1,{sources:Array.from({length:130},(_,n)=>({material_id:(n%6)+1,display_name:'Orto not '+(n%6+1)+'.pdf',page_start:1,page_end:2,section_title:'Bölüm',content_kind:'TEXT'}))})],next_before:null}));
 const page=await a.timeline('token',3);
 assert.equal(page.items.length,1);
 assert.equal(page.items[0].sources.length,100,'sources are clamped to the display bound');
 assert.equal(page.items[0].sources[0].material_id,1);
 assert.equal(page.items[0].sources[99].material_id,4);
});
test('academic timeline validates bounded ordered pages and accepts nullable citation metadata',async()=>{
 const items=Array.from({length:50},(_,index)=>timelineItem(index+1));
 items[0]={...items[0],sources:[{title:null,page:null,page_start:null,page_end:null,url:null}]};
 const first=api(async path=>{assert.equal(path,'/academic/courses/3/timeline');return{items,next_before:1}});
 const page=await first.timeline('token',3);
 assert.equal(page.items.length,50);assert.equal(page.next_before,1);assert.equal(page.items[0].sources[0].title,null);
 const next=api(async path=>{assert.equal(path,'/academic/courses/3/timeline?before=60');return{items:Array.from({length:50},(_,index)=>timelineItem(index+10)),next_before:10}});
 assert.equal((await next.timeline('token',3,60)).next_before,10);
});
test('academic timeline rejects duplicate, unordered, oversized and cross-course records',async()=>{
 const valid=Array.from({length:50},(_,index)=>timelineItem(index+1));
 const cases=[
  valid.map((x,index)=>index===1?timelineItem(1):x),
  [...valid].reverse(),
  valid.map((x,index)=>index===0?{...x,content:'x'.repeat(500001)}:x),
  valid.map((x,index)=>index===0?{...x,created_at:'not-a-date'}:x),
  valid.map((x,index)=>index===0?{...x,artifact:{name:'private.pdf',url:'/api/mobile/v1/academic/courses/99/messages/12/pdf'}}:x),
  valid.map((x,index)=>index===0?{...x,quiz:{message_id:999,questions:[{number:1,stem:'Synthetic',options:['A','B','C','D','E'],result:null}]}}:x)
 ];
 for(const items of cases)await assert.rejects(api(async()=>({items,next_before:items[0]?.id??null})).timeline('token',3));
 await assert.rejects(api(async()=>({items:valid,next_before:0})).timeline('token',3));
});

const validWorkspace={course:{id:3,title:'Synthetic course',description:'Synthetic'},materials:[{id:2,name:'Synthetic.pdf',mime:'application/pdf',size:1024,index_status:'READY',url:'/api/mobile/v1/academic/courses/3/materials/2/file'}],max_file_bytes:157286400,max_upload_count:12,next_before:null};
test('academic library and workspace enforce descending bounded cursors and course-owned file paths',async()=>{
 const a=api(async path=>path.startsWith('/academic/library')?{items:[{id:4,title:'Synthetic course'}],next_before:null}:validWorkspace);
 assert.equal((await a.library('token')).items[0].id,4);
 assert.equal((await a.workspace('token',3)).materials[0].id,2);
 await assert.rejects(api(async()=>({items:[{id:4,title:'A'},{id:4,title:'B'}],next_before:null})).library('token'));
 await assert.rejects(api(async()=>({items:[{id:4,title:'A'}],next_before:4})).library('token'));
 await assert.rejects(api(async()=>({...validWorkspace,materials:[{...validWorkspace.materials[0],url:'/api/mobile/v1/academic/courses/9/materials/2/file'}]})).workspace('token',3));
 await assert.rejects(api(async()=>({...validWorkspace,max_file_bytes:500*1024*1024})).workspace('token',3));
 await assert.rejects(api(async()=>({...validWorkspace,next_before:2})).workspace('token',3));
});
test('academic quizzes, learning and indexed source pages reject malformed payloads',async()=>{
 const quiz={message_id:11,questions:[{number:1,stem:'Synthetic stem',options:['A','B','C','D','E'],result:null}]};
 const learning={learning:{practiced_facts:1,due_count:1,correct:1,wrong:0,weak_count:0,review:[{fact:'Synthetic fact',source:'Synthetic page 1',due:true,correct:1,wrong:0,needs_practice:false}]}};
 const source={filename:'Synthetic.pdf',page:2,status:'READY',ocr_text:'Synthetic OCR',chunks:[{id:7,title:null,text:'Synthetic chunk'}]};
 const a=api(async path=>path.endsWith('/quizzes')?{quizzes:[quiz]}:path.endsWith('/learning')?learning:source);
 assert.equal((await a.quizzes('token',3)).quizzes[0].message_id,11);
 assert.equal((await a.learning('token',3)).learning.review.length,1);
 assert.equal((await a.sourcePage('token',3,2,2)).chunks[0].title,null);
 await assert.rejects(api(async()=>({quizzes:[{...quiz,questions:[{...quiz.questions[0],number:0}]}]})).quizzes('token',3));
 await assert.rejects(api(async()=>({learning:{...learning.learning,review:[...learning.learning.review,...learning.learning.review,...learning.learning.review,...learning.learning.review,...learning.learning.review,...learning.learning.review,...learning.learning.review]}})).learning('token',3));
 await assert.rejects(api(async()=>({...source,page:3})).sourcePage('token',3,2,2));
 await assert.rejects(api(async()=>({...source,chunks:[{id:7,title:null,text:'x'.repeat(200001)}]})).sourcePage('token',3,2,2));
 await assert.rejects(api(async()=>({run:{...running,partial:{unexpected:true}}})).runStatus('token',3,12));
});
test('academic persisted intent is user and course bound and rejects malformed work',()=>{const a=api(),v={user:1,course:3,request_key:'synthetic-key-0001',message:'Synthetic question'};assert.equal(a.parseIntent(JSON.stringify(v),1,3).message,v.message);assert.throws(()=>a.parseIntent(JSON.stringify(v),2,3));assert.throws(()=>a.parseIntent(JSON.stringify(v),1,4));assert.throws(()=>a.parseIntent(JSON.stringify({...v,message:''}),1,3));assert.equal(a.validateRun({run:{...running,partial:null,error:null}}).id,12);assert.throws(()=>a.validateRun({run:{...running,status:'mystery'}}));});
function ui(overrides={},saved=null,timerApi={},hashFile=async()=>({size:100,content_sha256:'a'.repeat(64)})){const exports={},calls=[],courseCalls=[],removed=[],uploads=[],storage=new Map(),a=api();if(saved)storage.set('dai.academic.run.1.3',JSON.stringify(saved));const native={StyleSheet:{create:x=>x},Platform:{OS:'android'},Alert:{alert(){}},AppState:{currentState:'active',addEventListener:()=>({remove(){}})},...Object.fromEntries(['ActivityIndicator','Image','KeyboardAvoidingView','Modal','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};native.FlatList=props=>React.createElement('FlatList',props,props.ListHeaderComponent,...props.data.map((item,index)=>React.createElement(React.Fragment,{key:index},props.renderItem({item,index}))),props.ListFooterComponent,props.data.length?null:props.ListEmptyComponent);
const materialsWorkspace=()=>({course:{id:3,title:'Synthetic course'},materials:[{id:7,name:'Orto.pdf',mime:'application/pdf',size:2048,index_status:'ready',url:'/api/mobile/v1/academic/courses/3/materials/7/file'}],max_file_bytes:157286400,max_upload_count:12,next_before:null});
 const endpoint={...a,library:async()=>({items:[{id:3,title:'Synthetic course'}],next_before:null}),courseCreateReceipt:async()=>null,uploadReceipt:async()=>null,createCourse:async(_t,title,description,request_key)=>{courseCalls.push({title,description,request_key});return{course:{id:4,title,description},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null}},workspace:async()=>materialsWorkspace(),timeline:async()=>({items:[],next_before:null}),quizzes:async()=>({quizzes:[]}),indexStatus:async()=>({ready:true,state:'ready',total:1,completed:1,files:[]}),learning:async()=>({learning:{practiced_facts:0,due_count:0,correct:0,wrong:0,weak_count:0,review:[]}}),activeRun:async()=>null,receipt:async()=>null,createRun:async(_t,_c,intent)=>{calls.push(intent);return running},...overrides};
 const secure={getItemAsync:async k=>storage.get(k)||null,setItemAsync:async(k,v)=>storage.set(k,v),deleteItemAsync:async k=>storage.delete(k)};
 vm.runInNewContext(compile('../src/NativeAcademic.tsx'),{exports,setTimeout:timerApi.setTimeout||setTimeout,clearTimeout:timerApi.clearTimeout||clearTimeout,AbortController,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{useIsFocused:()=>true}:n==='expo-secure-store'?secure:n==='expo-clipboard'?{setStringAsync:async()=>{}}:n==='expo-crypto'?{randomUUID:()=> '00000000-0000-4000-8000-000000000001'}:n==='./socialDraft'?{chunkedDraftStore:()=>secure}:n==='./academicApi'?endpoint:n==='./NativeAcademicComposer'?{default:composerComponent(native)}:n==='./NativeAcademicAnswerActions'?{default:actionsComponent(native)}:n==='./academicIcons'?iconsModule():n==='react-native-svg'?svgNative:n==='expo-document-picker'?{getDocumentAsync:async()=>({canceled:true})}:n==='./nativeAcademicFiles'?{uploadAcademic:async(...args)=>{uploads.push(args)},removeAcademicCacheFile:async uri=>{removed.push(uri);return true}}:n==='./academicFileHash'?{hashAcademicCacheFile:hashFile}:n==='./academicUploadQueue'?plainModule('../src/academicUploadQueue.ts',{'./academicApi':a}):n==='./academicAnswerActions'?plainModule('../src/academicAnswerActions.ts'):n==='./useSessionRenderKey'?require('./helpers/useSessionRenderKeyModule.cjs'):n==='./useKeyboardOverlap'?{useKeyboardOverlap:()=>({overlap:0,open:false,rootRef:()=>{}})}:n==='./keyboardPushOwnership'?{setKeyboardPushOwner:()=>{},clearKeyboardPushOwner:()=>{},getKeyboardPushOwner:()=>''}:n==='./NativeAnswerText'?{default:answerTextComponent(native)}:{default:'NativeAcademicFile'}});return{Component:exports.default,calls,courseCalls,removed,uploads,storage,endpoint};}
async function openLibrary(h){let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1})));return tree}
async function open(h){const tree=await openLibrary(h);const course=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(c=>text(c)==='Synthetic course'));await renderer.act(async()=>course.props.onPress());return tree}
// Web ⋮ menüsü artık sekme çubuğunun sağındadır; ekran dışı eylemler oradan açılır.
async function openMenu(tree){await renderer.act(async()=>{tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Seçenekler').props.onPress()})}
test('native academic starts a durable job once despite rapid double tap',async()=>{const h=ui(),tree=await open(h);await renderer.act(async()=>tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Akademik soru').props.onChangeText('Synthetic question'));await renderer.act(async()=>{const b=button(tree,'Gönder');b.props.onPress();b.props.onPress();await new Promise(r=>setImmediate(r))});assert.equal(h.calls.length,1);assert.equal(h.calls[0].message,'Synthetic question');assert.ok(text(tree.toJSON()).includes('Çalışıyor'));assert.equal(button(tree,'Soru Hazırla').props.disabled,true);await renderer.act(async()=>tree.unmount())});
test('uncertain study creation reuses persisted UUID and exact question after reopen',async()=>{const saved={user:1,course:3,request_key:'synthetic-existing-key',message:'Original synthetic question'},calls=[],h=ui({createRun:async(_t,_c,intent)=>{calls.push(intent);return running}},saved),tree=await open(h);await renderer.act(async()=>button(tree,'Aynı Çalışmayı Sürdür').props.onPress());assert.equal(calls.length,1);assert.equal(calls[0].request_key,saved.request_key);assert.equal(calls[0].message,saved.message);assert.equal(h.storage.size,0);await renderer.act(async()=>tree.unmount())});
test('known server receipt restores the existing job without another generation',async()=>{const saved={user:1,course:3,request_key:'synthetic-existing-key',message:'Original synthetic question'},h=ui({receipt:async()=>running},saved),tree=await open(h);assert.equal(h.calls.length,0);assert.ok(text(tree.toJSON()).includes('Çalışıyor'));assert.equal(h.storage.size,0);await renderer.act(async()=>tree.unmount())});
test('source read failure blocks falsely acknowledged uncertain upload',async()=>{const h=ui(),tree=await open(h);h.storage.set('dai.academic.upload.1.3','Synthetic.pdf');h.endpoint.workspace=async()=>{throw Error('Synthetic network failure')};await openMenu(tree);await renderer.act(async()=>{button(tree,'Durumu Yenile').props.onPress();await new Promise(r=>setImmediate(r))});assert.ok(text(tree.toJSON()).includes('Synthetic network failure'));await renderer.act(async()=>tree.unmount())});
test('native quiz submits real numbering and locks answer after authoritative selection',async()=>{const q={message_id:11,questions:[{number:14,stem:'Synthetic stem',options:['A1','B2','C3','D4','E5'],result:null}]},calls=[],h=ui({timeline:async()=>({items:[{id:11,role:'ASSISTANT',content:'',created_at:'2030-01-01',quiz:q,sources:[]}],next_before:null}),quizzes:async()=>({quizzes:[q]}),answer:async(_t,_c,m,n,c)=>{calls.push([m,n,c]);q.questions[0].result={selected:c,correct:false,correct_choice:'B'};q.questions[0].rationale='Synthetic grounded explanation';return{quiz:q}}}),tree=await open(h);assert.ok(!text(tree.toJSON()).includes('Synthetic grounded explanation'));await renderer.act(async()=>tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityRole==='radio').props.onPress());assert.deepEqual(calls,[[11,14,'A']]);assert.ok(text(tree.toJSON()).includes('Synthetic grounded explanation'));assert.equal(tree.root.findAllByType('Pressable').filter(n=>n.props.accessibilityRole==='radio').every(n=>n.props.disabled),true);await renderer.act(async()=>tree.unmount())});
test('native academic upload requires a matching server receipt before local cleanup',async()=>{const exports={},calls=[],deleted=[],key='synthetic-upload-key-0001',receipt={course_id:3,request_key:key,material_id:11,name:'Synthetic.pdf',mime:'application/pdf',size:1000,content_sha256:'a'.repeat(64),payload_hash:'b'.repeat(64),created_at:'2026-11-19T10:00:00Z'};const fsapi={cacheDirectory:'file:///cache/',getInfoAsync:async()=>({exists:true,size:1000}),deleteAsync:async(uri,options)=>deleted.push([uri,options]),FileSystemUploadType:{MULTIPART:1},createUploadTask:(...args)=>{calls.push(args);args[3]({totalBytesSent:500,totalBytesExpectedToSend:1000});return{uploadAsync:async()=>({status:200,body:JSON.stringify({ok:true,receipt})}),cancelAsync:async()=>{}}}};vm.compileFunction(compile('../src/nativeAcademicFiles.ts'),['exports','require','setTimeout','clearTimeout'])(exports,n=>n==='expo-file-system/legacy'?fsapi:n==='./api'?{ApiError:class extends Error{}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:n==='./sessionExpiry'?{revalidateSession:async()=>{}}:{validateAcademicUploadReceipt:(value,course,requestKey,name,size,mime)=>{assert.equal(course,3);assert.equal(requestKey,key);assert.equal(value.material_id,11);assert.equal(name,'Synthetic.pdf');assert.equal(size,1000);assert.equal(mime,'application/pdf');return value}},setTimeout,clearTimeout);const progress=[];const result=await exports.uploadAcademic('token',3,{uri:'file:///cache/academic/random.pdf',name:'Synthetic.pdf',mimeType:'application/pdf'},key,'a'.repeat(64),157286400,v=>progress.push(v));assert.equal(result.material_id,11);assert.equal(calls[0][2].parameters.original_filename,'Synthetic.pdf');assert.equal(calls[0][2].parameters.request_key,key);assert.equal(calls[0][2].headers.Cookie,'');assert.equal(calls[0][2].fieldName,'files');assert.equal(progress[0],.5);assert.deepEqual(deleted,[['file:///cache/academic/random.pdf',{idempotent:true}]])});
test('unreadable cross-account saved work blocks new paid generation',async()=>{const h=ui({}, {user:9,course:3,request_key:'synthetic-existing-key',message:'Other synthetic question'}),tree=await open(h);assert.equal(button(tree,'Soru Hazırla').props.disabled,true);assert.equal(h.calls.length,0);await renderer.act(async()=>tree.unmount())});
test('native upload deadline rejects even when platform cancel cannot settle upload',async()=>{let expire,cancelled=0;const exports={};const filesystem={cacheDirectory:'file:///cache/',getInfoAsync:async()=>({exists:true,size:1000}),FileSystemUploadType:{MULTIPART:1},createUploadTask:()=>({uploadAsync:()=>new Promise(()=>{}),cancelAsync:async()=>{cancelled++}})};vm.compileFunction(compile('../src/nativeAcademicFiles.ts'),['exports','require','setTimeout','clearTimeout'])(exports,n=>n==='expo-file-system/legacy'?filesystem:n==='./api'?{ApiError:class extends Error{constructor(status,message){super(message);this.status=status}}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:n==='./sessionExpiry'?{revalidateSession:async()=>{}}:{validateAcademicUploadReceipt:()=>({material_id:1})},fn=>{expire=fn;return 1},clearTimeout);const pending=exports.uploadAcademic('A',3,{uri:'file:///cache/file.pdf',name:'Synthetic.pdf',mimeType:'application/pdf'},'synthetic-upload-key-0001','a'.repeat(64),150000,()=>{});await new Promise(r=>setImmediate(r));expire();await assert.rejects(pending,/sonucu belirsiz/);assert.equal(cancelled,1)});
test('academic markdown renders native headings and horizontally scrollable tables',async()=>{const exports={},native=Object.fromEntries(['ScrollView','Text','View'].map(x=>[x,x]));native.StyleSheet={create:x=>x};vm.runInNewContext(compile('../src/NativeAnswerText.tsx'),{exports,require:n=>n==='react'?{...React,default:React}:native});let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(exports.default,{value:'# Synthetic heading\n| Source | Page |\n|---|---|\n| Notes | 2 |\n<!--ACADEMIC_Q_CURSOR:1:2-->'})));assert.equal(tree.root.findByType('ScrollView').props.horizontal,true);assert.ok(text(tree.toJSON()).includes('Synthetic heading'));assert.ok(!text(tree.toJSON()).includes('ACADEMIC'));await renderer.act(async()=>tree.unmount())});
test('leaving during receipt lookup preserves intent and does not start a later paid request',async()=>{let release;const pending=new Promise(r=>release=r),h=ui({receipt:async()=>pending}),tree=await open(h);await renderer.act(async()=>tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Akademik soru').props.onChangeText('Synthetic delayed question'));await renderer.act(async()=>{button(tree,'Gönder').props.onPress();await new Promise(r=>setImmediate(r))});await openMenu(tree);await renderer.act(async()=>button(tree,'Derslerime Dön').props.onPress());await renderer.act(async()=>{release(null);await new Promise(r=>setImmediate(r))});assert.equal(h.calls.length,0);assert.ok(h.storage.has('dai.academic.run.1.3'));await renderer.act(async()=>tree.unmount())});


test('native Academic AI cancels only the active course run and shows the canonical result',async()=>{const calls=[],h=ui({activeRun:async()=>running,cancelRun:async(_t,c,id)=>{calls.push([c,id]);return{...running,status:'CANCELLED',stage:'Kullanıcı tarafından iptal edildi',partial:'',error:'Bu çalışma iptal edildi.'}}}),tree=await open(h);const stop=t=>t.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Bu işlemi durdur');assert.ok(stop(tree),'çalışma sürerken gönder düğmesi yuvarlak durdurma göstergesine dönüşür');await renderer.act(async()=>{stop(tree).props.onPress();await new Promise(r=>setImmediate(r))});assert.deepEqual(calls,[[3,12]]);assert.ok(text(tree.toJSON()).includes('İşlem durduruldu'),'durdurulan çalışma altında küçük pasif bir not ile açıklanır');assert.ok(!stop(tree));await renderer.act(async()=>tree.unmount())});

test('late RUNNING poll cannot overwrite a confirmed Academic AI cancellation',async()=>{let releaseStatus,markStarted;const pendingStatus=new Promise(r=>releaseStatus=r),started=new Promise(r=>markStarted=r),timers=[];let nextId=0;const timerApi={setTimeout(fn,delay){const item={id:++nextId,fn,delay,cancelled:false};timers.push(item);return item.id},clearTimeout(id){const item=timers.find(t=>t.id===id);if(item)item.cancelled=true}};const h=ui({activeRun:async()=>running,runStatus:async()=>{markStarted();return pendingStatus},cancelRun:async()=>({...running,status:'CANCELLED',stage:'Kullanıcı tarafından iptal edildi',partial:'',error:'Bu çalışma iptal edildi.'})},null,timerApi),tree=await open(h);await renderer.act(async()=>{await new Promise(r=>setImmediate(r))});const timer=timers.find(t=>!t.cancelled&&t.delay===5000);assert.ok(timer,'foreground poll should be scheduled');await renderer.act(async()=>{timer.fn();await started});const stop=t=>t.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Bu işlemi durdur');assert.ok(stop(tree));await renderer.act(async()=>{stop(tree).props.onPress();await new Promise(r=>setImmediate(r))});releaseStatus(running);await renderer.act(async()=>{await new Promise(r=>setImmediate(r))});assert.ok(text(tree.toJSON()).includes('İşlem durduruldu'));assert.ok(!text(tree.toJSON()).includes('Çalışıyor'));await renderer.act(async()=>tree.unmount())});


test('lost cancel response reconciles a server-confirmed cancellation without a false error',async()=>{const cancelled={...running,status:'CANCELLED',stage:'Kullanıcı tarafından iptal edildi',partial:'',error:'Bu çalışma iptal edildi.'},h=ui({activeRun:async()=>running,cancelRun:async()=>{throw Error('Synthetic lost response')},runStatus:async()=>cancelled}),tree=await open(h);const stop=t=>t.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Bu işlemi durdur');await renderer.act(async()=>{stop(tree).props.onPress();await new Promise(r=>setImmediate(r))});assert.ok(text(tree.toJSON()).includes('İşlem durduruldu'));assert.ok(!text(tree.toJSON()).includes('Synthetic lost response'));await renderer.act(async()=>tree.unmount())});


test('Academic chat composer stays outside the scrolling history and preserves drafts across tabs',async()=>{
 const h=ui(),tree=await open(h);
 const input=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Akademik soru');
 assert.ok(input);
 await renderer.act(async()=>input.props.onChangeText('Persistent synthetic draft'));
 let parent=input.parent,insideHistory=false;
 while(parent){if(parent.type==='FlatList')insideHistory=true;parent=parent.parent}
 assert.equal(insideHistory,false,'composer must be a sibling of the scrollable history');
 await renderer.act(async()=>button(tree,'Kaynaklar').props.onPress());
 assert.equal(tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Akademik soru'),false);
 await renderer.act(async()=>button(tree,'Çalışma').props.onPress());
 const restored=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Akademik soru');
 assert.equal(restored.props.value,'Persistent synthetic draft');
 await renderer.act(async()=>button(tree,'Sorular').props.onPress());
 assert.equal(tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Akademik soru'),false);
 await renderer.act(async()=>tree.unmount());
});

test('Academic index polling follows active per-file work, not aggregate partial state',()=>{
 const a=api();
 const failedPartial={ready:true,complete:false,state:'partial',completed:1,total:2,files:[
  {id:1,filename:'ready.pdf',state:'ready',usable:true},
  {id:2,filename:'failed.pdf',state:'failed',message:'Synthetic failure'}
 ]};
 assert.equal(a.indexNeedsPolling(failedPartial),false,'a ready+failed partial index must not poll forever');
 assert.equal(a.indexNeedsPolling({...failedPartial,files:[failedPartial.files[0],{id:2,filename:'updating.pdf',state:'updating'}]}),true);
 assert.equal(a.indexNeedsPolling({...failedPartial,files:[{id:1,filename:'preparing.pdf',state:'preparing'}]}),true);
 assert.equal(a.indexNeedsPolling({...failedPartial,complete:true,state:'ready'}),false);
 assert.throws(()=>a.validateIndexStatus({...failedPartial,files:[]}),/doğrulanamadı/);
});

test('native Academic polling is foreground-only, idle-free and slower than active run polling for indexing',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativeAcademic.tsx'),'utf8');
 assert.match(source,/A\.indexNeedsPolling\(index\)/);
 assert.match(source,/nextIndexAt=Date\.now\(\)\+15000/);
 assert.match(source,/\(!runBusy&&!indexPending\)/);
 assert.match(source,/runBusy\?5000:15000/);
 assert.match(source,/\[focused,foreground,ready,runBusy,indexPending\]/);
});


test('interrupted Academic run shows its safe checkpoint and retries only after an explicit action',async()=>{
 // Yeni akış: INTERRUPTED çalışma artık runs/active'tan dönmez; soru + kaydedilmiş
 // kısmi yanıt + kısa sonuç satırı zaman çizelgesinden kronolojik yerinde gelir.
 const interrupted={...running,status:'INTERRUPTED',partial:'Synthetic safe checkpoint',error:'Synthetic interruption'};
 const h=ui({activeRun:async()=>null,timeline:async()=>({items:[
  {id:21,role:'USER',content:interrupted.question,created_at:'2030-01-01',sources:[]},
  {id:22,role:'ASSISTANT',content:'Synthetic safe checkpoint',created_at:'2030-01-01',sources:[]},
  {id:23,role:'ASSISTANT',content:'Akademik AI bu işlemi tamamlayamadı.',created_at:'2030-01-01',kind:'interrupted',sources:[]}
 ],next_before:null})}),tree=await open(h);
 assert.ok(text(tree.toJSON()).includes('Synthetic safe checkpoint'));
 assert.ok(text(tree.toJSON()).includes('Akademik AI bu işlemi tamamlayamadı.'),'hata kullanıcı mesajının altında küçük pasif satırla açıklanır');
 const retry=tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Yeniden dene');
 assert.ok(retry);
 assert.equal(h.calls.length,0,'restoring an interrupted run must never auto-charge a retry');
 await renderer.act(async()=>{retry.props.onPress();await new Promise(r=>setImmediate(r))});
 assert.equal(h.calls.length,1);
 assert.equal(h.calls[0].message,interrupted.question);
 await renderer.act(async()=>tree.unmount());
});

test('failed Academic exchange keeps its chronological place when newer messages follow',async()=>{
 // Kullanıcının istediği ChatGPT davranışı: hata mesajı sorunun ALTINDA ve
 // kalıcıdır; sonraki mesajlar üstüne geldikçe yukarıda kalır, en sonda
 // sabitlenmez ve failBar yeniden görünmez.
 const failed={...running,status:'FAILED',error:'Synthetic failure'};
 const h=ui({activeRun:async()=>null,timeline:async()=>({items:[
  {id:31,role:'USER',content:failed.question,created_at:'2030-01-01',sources:[]},
  {id:32,role:'ASSISTANT',content:'Akademik AI bu işlemi tamamlayamadı.',created_at:'2030-01-01',kind:'failure',sources:[]},
  {id:33,role:'USER',content:'Synthetic follow-up question',created_at:'2030-01-02',sources:[]},
  {id:34,role:'ASSISTANT',content:'Synthetic follow-up answer',created_at:'2030-01-02',sources:[]}
 ],next_before:null})}),tree=await open(h);
 const body=text(tree.toJSON());
 assert.ok(body.includes('Akademik AI bu işlemi tamamlayamadı.'));
 const failureLine=tree.root.findAllByType('Text').find(n=>text(n)==='Akademik AI bu işlemi tamamlayamadı.');
 assert.ok(failureLine,'hata satırı soru balonunun altında görünür kalır');
 assert.equal(failureLine.props.style.color,'#B42318','hata satırı kırmızı ve belirgindir');
 assert.ok(body.includes('Synthetic follow-up answer'),'yeni mesajlar hata satırının üstünde sıralanır');
 assert.ok(body.indexOf('Akademik AI bu işlemi tamamlayamadı.')<body.indexOf('Synthetic follow-up answer'),'hata kronolojik yerinde, yeni yanıttan ÖNCE kalır');
 assert.ok(!tree.root.findAllByType('Pressable').some(n=>n.props.accessibilityLabel==='Bu işlemi durdur'),'sonuçlanmış çalışma için durdur düğmesi olmaz');
 const retry=tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Yeniden dene');
 assert.ok(retry,'kronolojik konumdaki hata satırından yeniden denenebilir');
 await renderer.act(async()=>{retry.props.onPress();await new Promise(r=>setImmediate(r))});
 assert.equal(h.calls[0].message,failed.question,'yeniden dene aynı soruyu gönderir');
 await renderer.act(async()=>tree.unmount());
});


test('Academic native entrypoints contain no TypeScript parser diagnostics',()=>{
 for(const file of ['../src/NativeAcademic.tsx','../src/academicApi.ts','../src/nativeAcademicFiles.ts']){
  const source=fs.readFileSync(require.resolve(file),'utf8');
  const result=ts.transpileModule(source,{fileName:file,reportDiagnostics:true,compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020,jsx:ts.JsxEmit.React}});
  const errors=(result.diagnostics||[]).filter(d=>d.category===ts.DiagnosticCategory.Error).map(d=>ts.flattenDiagnosticMessageText(d.messageText,' '));
  assert.deepEqual(errors,[],file+': '+errors.join('; '));
 }
});

test('optional learning and quiz outages do not block the core Academic workspace',async()=>{
 const h=ui({
  learning:async()=>{throw Error('Synthetic learning endpoint outage')},
  quizzes:async()=>{throw Error('Synthetic quiz endpoint outage')}
 });
 const tree=await open(h);
 // Optional learning/quiz outages must not lock the core ask flow. The send
 // control stays mounted; it is only passive while the question is empty
 // (component-level a11y contract in academicComposer.cjs), and it becomes
 // active as soon as the clinician types.
 assert.ok(button(tree,'Gönder'),'core send control must stay mounted during outages');
 assert.equal(button(tree,'Gönder').props.disabled,true);
 await renderer.act(async()=>{tree.root.findAllByType('TextInput')[0].props.onChangeText('Synthetic outage question')});
 assert.equal(button(tree,'Gönder').props.disabled,false);
 await openMenu(tree);
 assert.ok(button(tree,'Derslerime Dön'));
 assert.ok(text(tree.toJSON()).includes('Çalışma özeti şu anda yüklenemedi'));
 await renderer.act(async()=>tree.unmount());
});

test('index readiness outage leaves the course readable but prevents AI generation',async()=>{
 const h=ui({indexStatus:async()=>{throw Error('Synthetic index status outage')}});
 const tree=await open(h);
 // Web paritesi: besteci görünür kalır, gönderme pasiftir ve pasif düğmeye
 // dokununca nedenini ekranda bildirimle açıklar (composer gizlenmez).
 assert.ok(button(tree,'Gönder'),'composer stays mounted so the block is explainable');
 assert.equal(button(tree,'Gönder').props.accessibilityState.disabled,true,'send stays passive while sources are unresolved');
 await renderer.act(async()=>{button(tree,'Gönder').props.onPress();await new Promise(r=>setImmediate(r))});
 assert.ok(text(tree.toJSON()).includes('Kaynaklar hazır değil'),'blocked send explains itself on screen');
 assert.ok(text(tree.toJSON()).includes('Kaynak durumu yüklenemedi'));
 await openMenu(tree);
 assert.ok(button(tree,'Derslerime Dön'));
 await renderer.act(async()=>tree.unmount());
});

test('required workspace failure keeps Academic actions fail-closed',async()=>{
 const h=ui({workspace:async()=>{throw Error('Synthetic workspace outage')}});
 const tree=await open(h);
 assert.equal(button(tree,'Gönder').props.disabled,true);
 assert.ok(text(tree.toJSON()).includes('Synthetic workspace outage'));
 await renderer.act(async()=>tree.unmount());
});

test('timeline outage shows a plain-language advisory without leaking validation jargon',async()=>{
 const h=ui({timeline:async()=>{throw Error('Akademik sohbet kaydı doğrulanamadı.')}});
 const tree=await open(h);
 assert.ok(text(tree.toJSON()).includes('Çalışma geçmişi şu anda yüklenemedi. "Durumu Yenile" ile tekrar deneyin.'));
 assert.ok(!text(tree.toJSON()).includes('Akademik sohbet kaydı doğrulanamadı'));
 await renderer.act(async()=>tree.unmount());
});


test('course creation reconciliation selects only a new exact title and description match',()=>{
 const a=api(),intent={version:1,user:1,title:'Synthetic course',description:'Description',known_ids:[3,4]};
 const found=a.findCreatedCourse([
  {id:4,title:'Synthetic course',description:'Description'},
  {id:8,title:'Synthetic course',description:'Description'},
  {id:9,title:'Synthetic course',description:'Different'}
 ],intent);
 assert.equal(found.id,8);
 assert.equal(a.findCreatedCourse([{id:4,title:'Synthetic course',description:'Description'}],intent),null);
});

test('uncertain course creation cannot be manually unlocked into a duplicate create',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativeAcademic.tsx'),'utf8');
 assert.ok(source.includes('A.findCreatedCourse(v.items,uncertain)'));
 assert.ok(source.includes('disabled={busy||!!uncertain'));
 assert.doesNotMatch(source,/Listeyi Kontrol Ettim; Yeni Oluşturmaya İzin Ver/);
});

test('Academic upload receipt binds the exact owner course request key and SHA-256 payload',()=>{
 const a=api(),key='synthetic-upload-key-0001',receipt={course_id:3,request_key:key,material_id:11,name:'lecture.pdf',mime:'application/pdf',size:100,content_sha256:'a'.repeat(64),payload_hash:'b'.repeat(64),created_at:'2026-11-19T10:00:00Z'};
 assert.equal(a.validateAcademicUploadReceipt(receipt,3,key).material_id,11);
 assert.throws(()=>a.validateAcademicUploadReceipt(receipt,4,key));
 assert.throws(()=>a.validateAcademicUploadReceipt(receipt,3,'synthetic-other-key-0001'));
 assert.throws(()=>a.validateAcademicUploadReceipt({...receipt,content_sha256:'bad'},3,key));
 assert.throws(()=>a.validateAcademicUploadReceipt({...receipt,name:'other.pdf'},3,key,'lecture.pdf'));
 assert.throws(()=>a.validateAcademicUploadReceipt({...receipt,size:101},3,key,'lecture.pdf',100));
});

test('persisted Academic upload intents preserve legacy v2 and require a SHA-256 digest for v3',()=>{
 const a=api(),legacy={version:2,user:1,course:3,name:'lecture.pdf',mime:'application/pdf',uri:'file:///cache/lecture.pdf',size:100,request_key:'synthetic-upload-key-0001'},current={...legacy,version:3,content_sha256:'a'.repeat(64)};
 assert.equal(a.parseUploadIntent(JSON.stringify(legacy),1,3).version,2);
 assert.equal(a.parseUploadIntent(JSON.stringify(current),1,3).content_sha256,current.content_sha256);
 assert.throws(()=>a.parseUploadIntent(JSON.stringify(legacy),2,3));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify(legacy),1,4));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify({...legacy,request_key:'short'}),1,3));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify({...legacy,mime:'image/png'}),1,3));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify({...legacy,size:0}),1,3));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify({...legacy,version:1}),1,3));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify({...current,content_sha256:'bad'}),1,3));
 assert.throws(()=>a.parseUploadIntent(JSON.stringify({...current,size:null}),1,3));
});

test('Academic upload recovery queries the exact receipt and never guesses by filename or size',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativeAcademic.tsx'),'utf8');
 assert.ok(source.includes('A.uploadReceipt(token,course.id,pending.request_key)'));
 assert.ok(source.includes('reconcileFirst&&await reconcileUpload(pending)'));
 assert.ok(source.includes('bound.request_key,bound.content_sha256!'));
 assert.doesNotMatch(source,/findUploadedMaterial|uploadIntent\.known_ids|Sunucu Kaydını Doğrula|Aynı Anahtarla/);
 assert.ok(source.includes('label="Tekrar Dene"'));
});

test('leaving Academic sources while hashing an uncertain upload never starts a later network retry',async()=>{
 let finishHash;
 const pending={version:3,user:1,course:3,name:'lecture.pdf',mime:'application/pdf',uri:'file:///cache/lecture.pdf',size:100,request_key:'synthetic-upload-key-0001',content_sha256:'a'.repeat(64)};
 const h=ui({uploadReceipt:async()=>null},null,{},()=>new Promise(resolve=>{finishHash=resolve}));
 h.storage.set('dai.academic.upload.1.3',JSON.stringify(pending));
 const tree=await open(h);
 await renderer.act(async()=>{await new Promise(r=>setImmediate(r))});
 await renderer.act(async()=>{button(tree,'Tekrar Dene').props.onPress();await new Promise(r=>setImmediate(r))});
 await openMenu(tree);
 await renderer.act(async()=>button(tree,'Derslerime Dön').props.onPress());
 finishHash({size:100,content_sha256:'a'.repeat(64)});
 await renderer.act(async()=>{await new Promise(r=>setImmediate(r))});
 assert.equal(h.uploads.length,0);
 assert.ok(h.storage.has('dai.academic.upload.1.3'));
 await renderer.act(async()=>tree.unmount());
});

test('Academic recovery preserves a same-name same-size local file when its content digest differs from the durable receipt',async()=>{
 const key='synthetic-upload-key-0001',receipt={course_id:3,request_key:key,material_id:11,name:'lecture.pdf',mime:'application/pdf',size:100,content_sha256:'b'.repeat(64),payload_hash:'c'.repeat(64),created_at:'2026-11-19T10:00:00Z'};
 const pending={version:3,user:1,course:3,name:'lecture.pdf',mime:'application/pdf',uri:'file:///cache/lecture.pdf',size:100,request_key:key,content_sha256:'b'.repeat(64)};
 const h=ui({uploadReceipt:async()=>receipt});
 h.storage.set('dai.academic.upload.1.3',JSON.stringify(pending));
 const tree=await open(h);
 await renderer.act(async()=>{await new Promise(r=>setImmediate(r))});
 assert.ok(h.storage.has('dai.academic.upload.1.3'));
 assert.deepEqual(h.removed,[]);
 assert.ok(text(tree.toJSON()).includes('Aynı ad ve boyuttaki yerel dosyanın içeriği'));
 await renderer.act(async()=>tree.unmount());
});

test('Academic upload receipt lookup is owner course and request-key scoped',async()=>{
 const key='synthetic-upload-key-0001',receipt={course_id:3,request_key:key,material_id:11,name:'lecture.pdf',mime:'application/pdf',size:100,content_sha256:'a'.repeat(64),payload_hash:'b'.repeat(64),created_at:'2026-11-19T10:00:00Z'},calls=[];
 const a=api(async(...args)=>{calls.push(args);return{receipt}});
 assert.equal((await a.uploadReceipt('token',3,key)).material_id,11);
 assert.equal(calls[0][0],'/academic/courses/3/materials/receipt?request_key='+encodeURIComponent(key));
 assert.equal(calls[0][1],'token');
 assert.equal(await api(async()=>({receipt:null})).uploadReceipt('token',3,key),null);
 await assert.rejects(api(async()=>({receipt:{...receipt,course_id:4}})).uploadReceipt('token',3,key));
});


test('persisted Academic course creation intent is account-bound',()=>{
 const a=api(),intent={version:1,user:1,title:'Synthetic course',description:'',known_ids:[3,4]};
 assert.equal(a.parseCourseCreateIntent(JSON.stringify(intent),1).title,intent.title);
 assert.throws(()=>a.parseCourseCreateIntent(JSON.stringify(intent),2));
 assert.throws(()=>a.parseCourseCreateIntent(JSON.stringify({...intent,known_ids:['3']}),1));
});

test('uncertain Academic course creation survives restart and opens only after a new matching server row',async()=>{
 const h=ui({
  library:async()=>({items:[],next_before:null}),
  createCourse:async()=>{throw Error('Synthetic lost create response')}
 });
 let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1})));
 await renderer.act(async()=>button(tree,'+ Ders Ekle').props.onPress());
 await renderer.act(async()=>tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ders adı').props.onChangeText('Recovered title'));
 await renderer.act(async()=>{button(tree,'Dersi Oluştur').props.onPress();await new Promise(r=>setImmediate(r))});
 const key='dai.academic.course-create.1';
 assert.ok(h.storage.has(key));
 assert.equal(button(tree,'Dersi Oluştur').props.disabled,true);
 await renderer.act(async()=>tree.unmount());

 let reopened;
 await renderer.act(async()=>reopened=renderer.create(React.createElement(h.Component,{token:'A',userId:1})));
 assert.ok(h.storage.has(key));
 assert.equal(button(reopened,'Dersi Oluştur').props.disabled,true);
 h.endpoint.library=async()=>({items:[{id:91,title:'Recovered title',description:''}],next_before:null});
 await renderer.act(async()=>{button(reopened,'Ders Listesini Yeniden Kontrol Et').props.onPress();await new Promise(r=>setImmediate(r))});
 assert.equal(h.storage.has(key),false);
 await renderer.act(async()=>reopened.unmount());
});

test('native course creation persists a stable request key and retries the exact payload',async()=>{
 const calls=[];let attempts=0;
 const h=ui({
  createCourse:async(_t,title,description,key)=>{
   calls.push({title,description,key});
   if(attempts++===0)throw Error('Synthetic lost response');
   return{course:{id:4,title,description},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null};
  },
  courseCreateReceipt:async()=>null
 });
 const tree=await openLibrary(h);
 await renderer.act(async()=>button(tree,'+ Ders Ekle').props.onPress());
 const fields=tree.root.findAllByType('TextInput');
 await renderer.act(async()=>fields.find(n=>n.props.placeholder==='Örn. Çene Oklüzyon').props.onChangeText('Synthetic receipt course'));
 await renderer.act(async()=>fields.find(n=>n.props.placeholder==='Örn. 3. sınıf güz dönemi').props.onChangeText('Synthetic description'));
 await renderer.act(async()=>{button(tree,'Dersi Oluştur').props.onPress();await new Promise(r=>setImmediate(r))});
 const saved=JSON.parse(h.storage.get('dai.academic.course-create.1'));
 assert.equal(saved.version,2);
 assert.match(saved.request_key,/^[-_a-zA-Z0-9]{16,80}$/);
 assert.equal(calls.length,1);
 await renderer.act(async()=>{button(tree,'Aynı isteği güvenle yeniden dene').props.onPress();await new Promise(r=>setImmediate(r))});
 assert.equal(calls.length,2);
 assert.deepEqual(calls[1],calls[0]);
 assert.equal(h.storage.has('dai.academic.course-create.1'),false);
 await renderer.act(async()=>tree.unmount());
});

test('native course creation resolves a lost response from the server receipt without another POST',async()=>{
 let committed=null,posts=0,receiptReads=0;
 const h=ui({
  createCourse:async(_t,title,description)=>{
   posts++;
   committed={course:{id:44,title,description},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null};
   throw Error('Synthetic response lost after commit');
  },
  courseCreateReceipt:async()=>{receiptReads++;return committed}
 });
 const tree=await openLibrary(h);
 await renderer.act(async()=>button(tree,'+ Ders Ekle').props.onPress());
 const field=tree.root.findAllByType('TextInput').find(n=>n.props.placeholder==='Örn. Çene Oklüzyon');
 await renderer.act(async()=>field.props.onChangeText('Synthetic committed course'));
 await renderer.act(async()=>{button(tree,'Dersi Oluştur').props.onPress();await new Promise(r=>setImmediate(r))});
 assert.equal(posts,1);
 assert.ok(h.storage.has('dai.academic.course-create.1'));
 await renderer.act(async()=>{button(tree,'Ders Durumunu Kontrol Et').props.onPress();await new Promise(r=>setImmediate(r))});
 assert.equal(receiptReads,1);
 assert.equal(posts,1);
 assert.equal(h.storage.has('dai.academic.course-create.1'),false);
 await renderer.act(async()=>tree.unmount());
});

test('course create intents accept legacy records but require a stable key for new records',()=>{
 const a=api(),legacy={version:1,user:1,title:'Synthetic legacy course',description:'',known_ids:[1]},current={version:2,user:1,title:'Synthetic new course',description:'',known_ids:[],request_key:'synthetic-course-key-0001'};
 assert.equal(a.parseCourseCreateIntent(JSON.stringify(legacy),1).version,1);
 assert.equal(a.parseCourseCreateIntent(JSON.stringify(current),1).request_key,current.request_key);
 assert.throws(()=>a.parseCourseCreateIntent(JSON.stringify({...current,request_key:undefined}),1));
 assert.throws(()=>a.parseCourseCreateIntent(JSON.stringify({...current,request_key:'short'}),1));
 assert.throws(()=>a.parseCourseCreateIntent(JSON.stringify(current),2));
});

test('course create client sends the key and receipt lookup stays on the private native route',async()=>{
 const calls=[],workspace={course:{id:9,title:'Synthetic course'},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null};
 const a=api(async(...args)=>{calls.push(args);return calls.length===1?workspace:{workspace:null}});
 const created=await a.createCourse('private-token','Synthetic course','Synthetic description','synthetic-course-key-0001');
 assert.equal(created.course.id,9);
 assert.equal(calls[0][0],'/academic/library');
 assert.equal(calls[0][1],'private-token');
 assert.deepEqual(JSON.parse(calls[0][2].body),{title:'Synthetic course',description:'Synthetic description',request_key:'synthetic-course-key-0001'});
 assert.equal(await a.courseCreateReceipt('private-token','synthetic-course-key-0001'),null);
 assert.equal(calls[1][0],'/academic/library/receipt?request_key=synthetic-course-key-0001');
 assert.equal(calls[1][1],'private-token');
 await assert.rejects(a.courseCreateReceipt('private-token','short'));
 await assert.rejects(a.createCourse('private-token','Synthetic course','','short'));
 const malformed=api(async()=>({workspace:{course:{id:9,title:'Synthetic course'}}}));
 await assert.rejects(malformed.courseCreateReceipt('private-token','synthetic-course-key-0001'));
});



test('queued run shows a single stage label and a plain in-progress notice',async()=>{
 const h=ui({activeRun:async()=>({id:12,status:'QUEUED',stage:'QUEUED',question:'Synthetic question'})}),tree=await open(h);
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Çalışıyor'),'kuyrukta değil çalışılıyor görünür — kullanıcının kendi işi yapılır');
 assert.ok(!shown.includes('Sırada'),'başka işlem varmış algısı yaratan Sırada etiketi gösterilmez');
 assert.ok(!shown.includes('Çalışıyor · Çalışıyor'),'duplicate wording must collapse to one label');
 assert.ok(shown.includes('İşlem devam ediyor'));
 assert.ok(!shown.includes('Çalışma sunucuda sürer'));
 await renderer.act(async()=>tree.unmount());
});

test('run options sheet lists usable sources and the working text',async()=>{
 const partial={...running,partial:'Synthetic partial answer'};
 const h=ui({activeRun:async()=>partial,indexStatus:async()=>({ready:true,state:'ready',total:2,completed:1,files:[{id:1,filename:'Orto notu.pdf',state:'ready'},{id:2,filename:'Deneme.pdf',state:'preparing'}]})}),tree=await open(h);
 await renderer.act(async()=>{tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Seçenekler').props.onPress()});
 let shown=text(tree.toJSON());
 assert.ok(shown.includes('Kullanılabilir Kaynaklar'));
 assert.ok(shown.includes('Orto notu.pdf'));
 assert.ok(shown.includes('Vazgeç'));
 await renderer.act(async()=>button(tree,'Çalışma Metnini Kopyala').props.onPress());
 assert.ok(text(tree.toJSON()).includes('Synthetic partial answer'));
 await renderer.act(async()=>button(tree,'Vazgeç').props.onPress());
 assert.ok(!text(tree.toJSON()).includes('Kullanılabilir Kaynaklar'),'sheet closes without leaving residue');
 await renderer.act(async()=>tree.unmount());
});

test('answer options sheet lists citations and the full answer text',async()=>{
 const h=ui({timeline:async()=>({items:[{id:11,role:'ASSISTANT',content:'Synthetic answer body',created_at:'2026-11-29T10:00:00Z',quiz:null,quiz_stale:false,artifact:null,sources:[{display_name:'Orto ders notu.pdf',page:3}],vote:null}],next_before:null})}),tree=await open(h);
 await renderer.act(async()=>{tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Seçenekler').props.onPress()});
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Kullanılabilir Kaynaklar'));
 assert.ok(shown.includes('Orto ders notu.pdf'));
 await renderer.act(async()=>button(tree,'Çalışma Metnini Kopyala').props.onPress());
 assert.ok(text(tree.toJSON()).includes('Synthetic answer body'));
 await renderer.act(async()=>tree.unmount());
});

test('sourceless course shows guidance instead of study panels',async()=>{
 const h=ui({workspace:async()=>({course:{id:3,title:'Synthetic course'},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null})}),tree=await open(h);
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Bu dersin kaynağı yok'));
 assert.ok(button(tree,'Kaynak Yükle'));
 assert.ok(!tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Akademik soru'),'composer must be hidden without materials');
 assert.ok(!shown.includes('Özetle'));
 assert.ok(!shown.includes('Çalışma Durumum'));
 await renderer.act(async()=>tree.unmount());
});

test('library screen mirrors the web notes screen copy',async()=>{
 const h=ui({library:async()=>({items:[],next_before:null})}),tree=await openLibrary(h);
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Notlarım'));
 assert.ok(tree.root.findAllByType('TextInput').some(n=>n.props.placeholder==='Ders ara...'),'search placeholder mirrors the web copy');
 assert.ok(shown.includes('İlk dersini oluştur'));
 assert.ok(shown.includes('PDF, slayt fotoğrafı veya el yazısı notlarını derslerin altında topla.'));
 await renderer.act(async()=>tree.unmount());
});

test('academic screens avoid server jargon in user-facing copy',async()=>{
 const h=ui({activeRun:async()=>running}),tree=await open(h);
 const shown=text(tree.toJSON()).toLowerCase();
 for(const word of ['sunucu','fiş','makbuz','anahtar'])assert.ok(!shown.includes(word),word);
 assert.ok(!/\bapi\b|\b404\b/.test(shown));
 await renderer.act(async()=>tree.unmount());
});

test('freshly created course opens the guidance screen directly without flashing the chat',async()=>{
 const h=ui({createCourse:async(_t,title,description,key)=>({course:{id:5,title},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null}),workspace:async()=>({course:{id:5,title:'Synthetic fresh course'},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null})});
 const tree=await openLibrary(h);
 await renderer.act(async()=>button(tree,'+ Ders Ekle').props.onPress());
 const fields=tree.root.findAllByType('TextInput');
 await renderer.act(async()=>fields.find(n=>n.props.placeholder==='Örn. Çene Oklüzyon').props.onChangeText('Synthetic fresh course'));
 await renderer.act(async()=>{button(tree,'Dersi Oluştur').props.onPress();await new Promise(r=>setImmediate(r))});
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Ders oluşturuldu. Şimdi kaynak yükleyin'));
 assert.ok(button(tree,'Kaynak Yükle'));
 assert.ok(!tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Akademik soru'),'fresh course must open the resource screen, not the chat');
 assert.ok(!shown.includes('Özetle'));
 await renderer.act(async()=>tree.unmount());
});

test('fresh course with uploaded files stays on the resource screen while sources verify',async()=>{
 const h=ui({createCourse:async()=>({course:{id:6,title:'Synthetic verify'},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null}),workspace:async()=>({course:{id:6,title:'Synthetic verify'},materials:[{id:9,name:'Not.pdf',mime:'application/pdf',size:1024,index_status:'ready',url:'/api/mobile/v1/academic/courses/6/materials/9/file'}],max_file_bytes:157286400,max_upload_count:12,next_before:null}),indexStatus:async()=>({ready:false,state:'PREPARING',total:1,completed:0,files:[{id:9,filename:'Not.pdf',state:'PREPARING',usable:false}]})});
 const tree=await openLibrary(h);
 await renderer.act(async()=>button(tree,'+ Ders Ekle').props.onPress());
 const fields=tree.root.findAllByType('TextInput');
 await renderer.act(async()=>fields.find(n=>n.props.placeholder==='Örn. Çene Oklüzyon').props.onChangeText('Synthetic verify course'));
 await renderer.act(async()=>{button(tree,'Dersi Oluştur').props.onPress();await new Promise(r=>setImmediate(r))});
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Kaynaklar doğrulanıyor'));
 assert.ok(shown.includes('Kaynak durumu: Hazırlanıyor'));
 assert.ok(!tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Akademik soru'),'chat must stay hidden until sources verify');
 assert.ok(!shown.includes('Özetle'));
 await renderer.act(async()=>tree.unmount());
});

test('resource screen gate: fixed tab bar, sourceless course opens on resources, blocked send explains itself',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativeAcademic.tsx'),'utf8');
 assert.ok(source.includes('function ProgressBar('));
 assert.ok(!source.includes('Aktarım: %'),'upload progress is a real bar now, not a spinner caption');
 assert.ok(source.includes("useState<'chat'|'sources'|'quiz'>(fresh?'sources':'chat')"),'fresh course must open directly on the resource tab, not the chat');
 assert.ok(source.includes('Kaynaklar hazır değil. Durumu "Kaynaklar" sekmesinden kontrol edin.'),'blocked send surfaces the web-parity notice on tap');
 assert.ok(source.includes('onBlocked={setNotice}'),'passive send shows an on-screen notification instead of failing silently');
 assert.ok(source.includes('Bu dersin kaynağı yok'),'sourceless course guidance stays');
 assert.ok(source.includes('Ders yükleniyor…'),'loading state replaces the pre-ready chat render');
});

test('upload recovers from an unreadable acknowledgement when the durable receipt matches',async()=>{
 const exports={},deleted=[],key='synthetic-upload-key-0002',receipt={course_id:3,request_key:key,material_id:12,name:'Synthetic.pdf',mime:'application/pdf',size:1000,content_sha256:'a'.repeat(64),payload_hash:'b'.repeat(64),created_at:'2026-11-19T10:00:00Z'};
 const fsapi={cacheDirectory:'file:///cache/',getInfoAsync:async()=>({exists:true,size:1000}),deleteAsync:async(uri,options)=>deleted.push([uri,options]),FileSystemUploadType:{MULTIPART:1},createUploadTask:()=>({uploadAsync:async()=>({status:502,body:'<html>gateway error</html>'}),cancelAsync:async()=>{}})};
 vm.compileFunction(compile('../src/nativeAcademicFiles.ts'),['exports','require','setTimeout','clearTimeout'])(exports,n=>n==='expo-file-system/legacy'?fsapi:n==='./api'?{ApiError:class extends Error{}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:n==='./sessionExpiry'?{revalidateSession:async()=>{}}:{validateAcademicUploadReceipt:value=>value,uploadReceipt:async()=>receipt},setTimeout,clearTimeout);
 const result=await exports.uploadAcademic('token',3,{uri:'file:///cache/academic/random.pdf',name:'Synthetic.pdf',mimeType:'application/pdf'},key,'a'.repeat(64),157286400,()=>{});
 assert.equal(result.material_id,12);
 assert.deepEqual(deleted,[['file:///cache/academic/random.pdf',{idempotent:true}]]);
});

test('existing resource-less course opens the resource screen without a loading flash',async()=>{
 const h=ui({library:async()=>({items:[{id:3,title:'Synthetic course',material_count:0}],next_before:null}),workspace:async()=>({course:{id:3,title:'Synthetic course'},materials:[],max_file_bytes:157286400,max_upload_count:12,next_before:null})});
 const tree=await open(h);
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Bu dersin kaynağı yok'));
 assert.ok(!shown.includes('Ders yükleniyor…'),'resource-less course must skip the loading flash');
 assert.ok(!tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Akademik soru'));
 await renderer.act(async()=>tree.unmount());
});

test('upload without a matching durable receipt still fails honestly for an unreadable acknowledgement',async()=>{
 const exports={},deleted=[];
 const fsapi={cacheDirectory:'file:///cache/',getInfoAsync:async()=>({exists:true,size:1000}),deleteAsync:async(uri,options)=>deleted.push([uri,options]),FileSystemUploadType:{MULTIPART:1},createUploadTask:()=>({uploadAsync:async()=>({status:502,body:'<html>gateway error</html>'}),cancelAsync:async()=>{}})};
 vm.compileFunction(compile('../src/nativeAcademicFiles.ts'),['exports','require','setTimeout','clearTimeout'])(exports,n=>n==='expo-file-system/legacy'?fsapi:n==='./api'?{ApiError:class extends Error{}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:n==='./sessionExpiry'?{revalidateSession:async()=>{}}:{validateAcademicUploadReceipt:value=>value,uploadReceipt:async()=>null},setTimeout,clearTimeout);
 await assert.rejects(exports.uploadAcademic('token',3,{uri:'file:///cache/academic/random.pdf',name:'Synthetic.pdf',mimeType:'application/pdf'},'synthetic-upload-key-0003','a'.repeat(64),157286400,()=>{}),/Aktarım sonucu doğrulanamadı/);
 assert.deepEqual(deleted,[],'local file must survive a failed verification');
});
// ===== V50 sözleşmeleri: 409 UX, DONE tek-commit inişi, timeline dayanıklılığı, alt satır aksiyonlar =====

test('V50: 409 kaynak-hazır-değil reddi kalıcı bekleyen-çalışma kartı doğurmaz',async()=>{
 const saved={user:1,course:3,request_key:'synthetic-existing-key',message:'Original synthetic question'};
 const h=ui({createRun:async()=>{const e=new Error('Ders notları henüz hazır değil.');e.status=409;throw e},receipt:async()=>null},saved);
 const tree=await open(h);
 try{
  assert.ok(text(tree.toJSON()).includes('Bekleyen bir çalışma var'),'reddedilmemiş intent önce kartla görünür');
  await renderer.act(async()=>{button(tree,'Aynı Çalışmayı Sürdür').props.onPress();await new Promise(r=>setImmediate(r))});
  await renderer.act(async()=>{await new Promise(r=>setImmediate(r))});
  const shown=text(tree.toJSON());
  assert.ok(!shown.includes('Bekleyen bir çalışma var'),'409 sonrası korkutucu kart kalmaz');
  assert.equal(h.storage.size,0,'sunucu tarafından reddedilen istek yerel depoda kalmaz');
  assert.ok(shown.includes('Ders notları henüz hazır değil.'),'nedeni bildirimle sakin biçimde açıklanır');
 }finally{await renderer.act(async()=>tree.unmount())}
});

test('V50: DONE çalışma timeline önce çekilip tek geçişte iner; soru ve yanıt ekrandan kaybolmaz',async()=>{
 const doneRun={id:12,status:'DONE',stage:'Tamamlandı',question:'Synthetic question',partial:''};
 const order=[];
 const timers=[];let nextId=0;
 const timerApi={setTimeout(fn,delay){const item={id:++nextId,fn,delay,cancelled:false};timers.push(item);return item.id},clearTimeout(id){const item=timers.find(t=>t.id===id);if(item)item.cancelled=true}};
 const h=ui({
  activeRun:async()=>({...doneRun,status:'QUEUED',stage:'Sırada'}),
  runStatus:async()=>{order.push('runStatus');return doneRun},
  timeline:async()=>{order.push('timeline');return{items:[{id:100,role:'USER',content:'Synthetic question',created_at:'2026-11-19T10:00:00Z',quiz:null,sources:[]},{id:101,role:'ASSISTANT',content:'Synthetic final answer',created_at:'2026-11-19T10:00:05Z',quiz:null,sources:[]}],next_before:null}}
 },null,timerApi);
 const tree=await open(h);
 try{
  assert.ok(text(tree.toJSON()).includes('Çalışıyor'),'çalışma başlangıçta çalışılıyor görünür — sunucunun Türkçe Sırada stage alanı da eşlenir');
  const timer=timers.find(t=>!t.cancelled&&t.delay===5000);
  assert.ok(timer,'foreground poll scheduled');
  order.length=0;
  await renderer.act(async()=>{timer.fn();await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r))});
  const shown=text(tree.toJSON());
  assert.ok(shown.includes('Synthetic final answer'),'yanıt sohbete iner');
  assert.equal((shown.match(/Synthetic question/g)||[]).length,1,'soru balonu tek kere görünür — kaybolup geri gelmez');
  assert.ok(order.indexOf('runStatus')<order.indexOf('timeline'),'timeline run kabulünden ÖNCE çekilir (tek commit)');
 }finally{await renderer.act(async()=>tree.unmount())}
});

test('V50: geçici timeline hatası eski mesajları ekrandan silmez',async()=>{
 const h=ui({timeline:async()=>({items:[{id:200,role:'ASSISTANT',content:'Synthetic kept answer',created_at:'2026-11-19T10:00:00Z',quiz:null,sources:[]}],next_before:null})});
 const tree=await open(h);
 try{
  assert.ok(text(tree.toJSON()).includes('Synthetic kept answer'));
  h.endpoint.timeline=async()=>{throw Error('Synthetic timeline outage')};
  await openMenu(tree);
  await renderer.act(async()=>{button(tree,'Durumu Yenile').props.onPress();await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r))});
  const shown=text(tree.toJSON());
  assert.ok(shown.includes('Synthetic kept answer'),'geçici timeline hatası geçmişi silmez');
  assert.ok(shown.includes('Çalışma geçmişi şu anda yüklenemedi'),'uyarı açıkça görünür');
 }finally{await renderer.act(async()=>tree.unmount())}
});

test('V51: yanıt aksiyonları mesajın altında çıplak outline ikon satırıdır (TikTok/asistan tarzı)',async()=>{
 const h=ui({timeline:async()=>({items:[{id:300,role:'ASSISTANT',content:'Synthetic row answer',created_at:'2026-11-19T10:00:00Z',quiz:null,sources:[]}],next_before:null})});
 const tree=await open(h);
 try{
  const like=tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Beğen');
  assert.ok(like,'beğen düğmesi var');
  for(const label of ['Beğen','Beğenme','Kopyala','Yanıtı paylaş'])assert.ok(tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel===label),label+' var');
  const row=tree.root.findAllByType('View').find(v=>v.props.style&&v.props.style.flexDirection==='row'&&v.props.style.marginTop===6&&v.props.style.gap===14);
  assert.ok(row,'aksiyon satırı yataydır ve balonun altındadır (dikey ray yok)');
  // Emoji değil, ince çizgili SVG ikon: 20 px çizim, dolgu yok, TikTok/asistan görünümü.
  const svg=like.findAllByType('Svg')[0];
  assert.ok(svg,'beğen düğmesi SVG outline ikon çizer');
  assert.equal(svg.props.width,20,'ikon küçüktür');
  assert.equal(svg.props.strokeWidth,1.7,'ince çizgi (outline) tarzı');
  assert.equal(svg.props.fill,'none',' seçili olmayan ikon dolgusuzdur');
  assert.ok(like.findAllByType('Path').length>=1,'başparmak çizimi path ile üretilir');
  // Renkli emoji kalmadı: düğmenin kendi çocuğunda Text yok.
  assert.equal(like.findAllByType('Text').length,0,'emoji metni kalmadı');
 }finally{await renderer.act(async()=>tree.unmount())}
});

test('V50: tek seferlik poll hatası hata kutusu göstermez; ardışık iki hata sonra gösterir ve toparlanınca temizlenir',async()=>{
 const run={id:12,status:'RUNNING',stage:'Synthetic generation',question:'Synthetic question'};
 let failNext=0;
 const timers=[];let nextId=0;
 const timerApi={setTimeout(fn,delay){const item={id:++nextId,fn,delay,cancelled:false};timers.push(item);return item.id},clearTimeout(id){const item=timers.find(t=>t.id===id);if(item)item.cancelled=true}};
 const h=ui({activeRun:async()=>run,runStatus:async()=>{if(failNext>0){failNext--;throw Error('Synthetic transient network')}return run}},null,timerApi);
 const tree=await open(h);
 const fire=async n=>{for(let i=0;i<n;i++){const timer=timers.find(t=>!t.cancelled&&t.delay>=5000);if(!timer)break;await renderer.act(async()=>{timer.fn();await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r))})}};
 try{
  await fire(1);
  assert.ok(!text(tree.toJSON()).includes('Synthetic transient network'),'tek seferlik ağ sıçraması hata kutusu yapmaz');
  failNext=2;
  await fire(2);
  assert.ok(text(tree.toJSON()).includes('Synthetic transient network'),'ardışık hatalar kullanıcıya görünür');
  await fire(1);
  assert.ok(!text(tree.toJSON()).includes('Synthetic transient network'),'toparlanınca hata kutusu temizlenir');
 }finally{await renderer.act(async()=>tree.unmount())}
});

test('V59: gönder anında balona iner — POST bitmeden soru ekranda, input boşalır',async()=>{
 // createRun bir kapıda bekletilir: POST hâlâ sunucuda sürüyorken (run henüz
 // kabul edilmeden) ekrandaki optimistik durumu güvenle doğrulamak için.
 let openGate;const gate=new Promise(r=>openGate=r);
 let started;const startedPromise=new Promise(r=>started=r);
 const h=ui({receipt:async()=>null,
  timeline:async()=>({items:[
   {id:71,role:'USER',content:'Synthetic instant question',created_at:'2030-01-01',sources:[]},
   {id:72,role:'ASSISTANT',content:'Synthetic final answer',created_at:'2030-01-01',sources:[]}
  ],next_before:null}),
  createRun:async()=>{started();await gate;return running}}),tree=await open(h);
 const input=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Akademik soru');
 await renderer.act(async()=>{input.props.onChangeText('Synthetic instant question');await new Promise(r=>setImmediate(r))});
 await renderer.act(async()=>{button(tree,'Gönder').props.onPress();await startedPromise});
 const shown=text(tree.toJSON());
 assert.ok(shown.includes('Synthetic instant question'),'soru POST bitmeden kendi balonuna iner');
 assert.ok(shown.includes('Çalışma başlatılıyor…'),'çalışmanın başladığı anında görünür');
 assert.ok(!shown.includes('Sırada'),'Sırada etiketi hiç görünmez');
 assert.equal(input.props.value,'','input anında boşalır; mesaj ekranda takılıp kalmaz');
 await renderer.act(async()=>{openGate();await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r))});
 const settled=text(tree.toJSON());
 assert.ok(settled.includes('Synthetic instant question'),'soru balonu kalıcı olarak ekranda kalır');
 assert.ok(settled.includes('Synthetic final answer'),'yanıt sohbete iner');
 await renderer.act(async()=>tree.unmount());
});

test('V59: yeniden dene önceki denemenin soru ve hata satırını ekrandan kaldırır',async()=>{
 const h=ui({activeRun:async()=>null,receipt:async()=>null,
  timeline:async()=>({items:[
   {id:41,role:'USER',content:'Evet anlat',created_at:'2030-01-01',sources:[]},
   {id:42,role:'ASSISTANT',content:'Akademik AI bu işlemi tamamlayamadı.',created_at:'2030-01-01',kind:'failure',sources:[]}
  ],next_before:null})}),tree=await open(h);
 let shown=text(tree.toJSON());
 assert.ok(shown.includes('Evet anlat'));
 assert.ok(shown.includes('Akademik AI bu işlemi tamamlayamadı.'));
 const retry=tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Yeniden dene');
 assert.ok(retry);
 await renderer.act(async()=>{retry.props.onPress();await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r))});
 shown=text(tree.toJSON());
 assert.ok(!shown.includes('Akademik AI bu işlemi tamamlayamadı.'),'eski hata satırı yeni denemeyle ekrandan kalkar');
 assert.ok(!shown.includes('Evet anlat'),'eski soru balonu da kalkar — aynı soru alt alta birikmez');
 assert.ok(shown.includes('Synthetic question'),'yeni deneme canlı çalışma balonuyla görünür');
 await renderer.act(async()=>tree.unmount());
});

test('V59: yeniden denenen çalışma yine başarısız olursa tek hata çifti görünür',async()=>{
 let attempt=0;
 const h=ui({activeRun:async()=>null,receipt:async()=>null,
  timeline:async()=>{attempt++;return{items:attempt<2?[
   {id:41,role:'USER',content:'Evet anlat',created_at:'2030-01-01',sources:[]},
   {id:42,role:'ASSISTANT',content:'Akademik AI bu işlemi tamamlayamadı.',created_at:'2030-01-01',kind:'failure',sources:[]}
  ]:[
   {id:41,role:'USER',content:'Evet anlat',created_at:'2030-01-01',sources:[]},
   {id:42,role:'ASSISTANT',content:'Akademik AI bu işlemi tamamlayamadı.',created_at:'2030-01-01',kind:'failure',sources:[]},
   {id:43,role:'USER',content:'Evet anlat',created_at:'2030-01-02',sources:[]},
   {id:44,role:'ASSISTANT',content:'Akademik AI bu işlemi tamamlayamadı.',created_at:'2030-01-02',kind:'failure',sources:[]}
  ],next_before:null}},
  createRun:async()=>({id:13,status:'FAILED',stage:'Başarısız',question:'Evet anlat',error:'Synthetic failure'})}),tree=await open(h);
 let shown=text(tree.toJSON());
 assert.equal((shown.match(/Evet anlat/g)||[]).length,1,'başlangıçta tek deneme çifti vardır');
 assert.equal((shown.match(/Akademik AI bu işlemi tamamlayamadı\./g)||[]).length,1);
 const retry=tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityLabel==='Yeniden dene');
 await renderer.act(async()=>{retry.props.onPress();await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r))});
 shown=text(tree.toJSON());
 assert.equal((shown.match(/Evet anlat/g)||[]).length,1,'yeniden deneme sonrası yalnız tek soru balonu görünür');
 assert.equal((shown.match(/Akademik AI bu işlemi tamamlayamadı\./g)||[]).length,1,'hata satırı alt alta iki kez yazılmaz');
 await renderer.act(async()=>tree.unmount());
});
