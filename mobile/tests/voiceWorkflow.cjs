require('./helpers/expoNativeStubs.cjs'); // Node 24 yerel ortam: expo ESM zinciri yerelde stub ile çözülür (CI Node 20 gerçek paketle geçer).
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),crypto=require('node:crypto'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
const sessionRenderKeyExports=require('./helpers/sessionRenderKeyModule.cjs');
assert.equal(typeof sessionRenderKeyExports.nextSessionRenderKey,'function','VoiceExamEntry VM tests must receive the real opaque-key export');
global.IS_REACT_ACT_ENVIRONMENT=true;
require.extensions['.ts']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,f);
const text=n=>typeof n==='string'?n:!n?'':(n.children||[]).map(text).join('');
const button=(t,label)=>t.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(c=>text(c)===label));
const settle=async()=>{for(let i=0;i<4;i++)await new Promise(resolve=>setImmediate(resolve));};

const recorderLifecycle=require('../src/voiceRecorderLifecycle.ts');
test('native voice audio-mode restoration reports failure instead of silently claiming success',async()=>{
 const calls=[];
 assert.equal(await recorderLifecycle.restoreVoiceAudioMode(async()=>{calls.push('restored')}),true);
 assert.deepEqual(calls,['restored']);
 assert.equal(await recorderLifecycle.restoreVoiceAudioMode(async()=>{throw Error('synthetic audio mode failure')}),false);
});
test('native voice recorder distinguishes normal chunk rotation from an unexpected microphone stop',()=>{
 assert.equal(recorderLifecycle.isUnexpectedVoiceRecorderStop(true,true,true,true),false,'a stop owned by rotation is expected');
 assert.equal(recorderLifecycle.isUnexpectedVoiceRecorderStop(true,true,true,false),true,'a stop outside rotation must pause the session');
 assert.equal(recorderLifecycle.isUnexpectedVoiceRecorderStop(true,false,true,false),false,'a clinician pause is not an interruption');
 assert.equal(recorderLifecycle.isUnexpectedVoiceRecorderStop(true,true,false,false),false,'a stale status without an active segment is ignored');
 const source=fs.readFileSync(require.resolve('../src/NativeVoiceRecorder.tsx'),'utf8');
 assert.match(source,/wasRecording\.current=false;\s*if\(!stopped\.current\)\{await recorder\.stop\(\)/,'rotation clears the previous recorder marker before Expo Audio publishes the stop');
 assert.match(source,/isUnexpectedVoiceRecorderStop\(wasRecording\.current,wanted\.current,Boolean\(active\.current\),gate\.current\)/);
});

test('voice draft accepts private imported audio only with a matching supported MIME',()=>{
 const api=require('../src/voiceSession.ts'),fresh=api.newVoiceDraft(1,8,1000);
 const imported={...fresh,segments:[{id:'import-1',uri:'file:///cache/voice-import-123.mp3',mime:'audio/mpeg',ready:true}]};
 assert.ok(api.parseVoiceDraft(JSON.stringify(imported),1,8,2000));
 assert.equal(api.isSafeVoiceSegmentUri('file:///cache/voice-import-123.mp3','audio/mpeg'),true);
 assert.equal(api.isSafeVoiceSegmentUri('file:///cache/voice-import-123.mp3','audio/wav'),false);
 assert.equal(api.isSafeVoiceSegmentUri('file:///cache/voice-import-123.wav'),false,'non-recorder files require an explicit MIME');
 assert.throws(()=>api.parseVoiceDraft(JSON.stringify({...imported,segments:[{...imported.segments[0],mime:'audio/wav'}]}),1,8,2000),/içeriği doğrulanamadı/);
 assert.throws(()=>api.parseVoiceDraft(JSON.stringify({...imported,segments:[{...imported.segments[0],uri:'file:///cache/../Documents/voice.mp3'}]}),1,8,2000),/içeriği doğrulanamadı/);
});

test('native recorder has no audio-file import flow; live microphone is the only capture path',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativeVoiceRecorder.tsx'),'utf8');
 for(const forbidden of [
  'DocumentPicker',
  'importAudioFile',
  'Ses dosyası seç',
  'voice-import-',
  'resolveVoiceAudioAsset',
  'validateVoiceAudioBytes',
  "type:'audio/*'"
 ])assert.ok(!source.includes(forbidden),'removed file-import artifact must stay out of the recorder: '+forbidden);
 for(const required of [
  "'Mikrofonu başlat'",
  "'Ⅱ  Duraklat'",
  "'Muayeneyi bitir'",
  "transcribeNativeRecording(token,patientId,segment.uri,segment.id,requestController.signal,segment.mime||'audio/mp4')",
  'validateVoiceAudioDuration(duration)',
  'const duration=await readPrivateVoiceAudioDuration(segment.uri,segment.mime)',
  'canAcceptVoiceAudioInput'
 ])assert.ok(source.includes(required),required);
});

test('native voice audio input follows the web 54k-character and 180KB pre-ASR budget',()=>{
 const api=require('../src/voiceSession.ts');
 assert.equal(api.canAcceptVoiceAudioInput('x'.repeat(53999)),true);
 assert.equal(api.canAcceptVoiceAudioInput('x'.repeat(54000)),false);
 assert.equal(api.canAcceptVoiceAudioInput('🙂'.repeat(26999)),true);
 assert.equal(api.canAcceptVoiceAudioInput('🙂'.repeat(27000)),false);
 assert.equal(api.voiceUtf8Bytes('🙂'.repeat(10)),40);
 assert.equal(api.VOICE_AUDIO_INPUT_BYTE_LIMIT,180000);
 assert.equal(api.canAcceptVoiceAudioInput(null),false);
});

test('voice draft is account-patient bound, expires, and appends each segment only once',()=>{
 const api=require('../src/voiceSession.ts'),fresh=api.newVoiceDraft(1,8,1000),draft={...fresh,segments:[{id:'s1',uri:'file:///cache/audio.m4a',ready:true}]};
 assert.equal(api.canResumeVoiceDraft(fresh),true);
 assert.equal(api.canResumeVoiceDraft({...fresh,ended:true}),false,'a completed exam cannot be resumed');
 assert.equal(api.canResumeVoiceDraft({...fresh,segments:[{id:'pending',uri:'file:///cache/pending.m4a',ready:true}]}),false,'pending audio must be resolved before resume');
 assert.throws(()=>api.parseVoiceDraft(JSON.stringify(draft),2,8,2000),/hesabı/);assert.equal(api.parseVoiceDraft(JSON.stringify(draft),1,8,1000+86400001),null);
 const next=api.appendVoiceSegment(draft,'s1','Synthetic transcript');assert.equal(next.transcript,'Synthetic transcript');assert.equal(next.segments.length,0);assert.equal(api.appendVoiceSegment(next,'s1','Duplicate').transcript,'Synthetic transcript');
 const receipt=api.markVoiceSegmentTranscribed(draft,'s1','Synthetic transcript');assert.equal(receipt.transcript,'Synthetic transcript');assert.equal(receipt.segments[0].transcribed,true);assert.equal(receipt.segments[0].ready,false);assert.equal(api.markVoiceSegmentTranscribed(receipt,'s1','Duplicate').transcript,'Synthetic transcript');assert.throws(()=>api.removeVoiceSegment(draft,'s1'),/Yazıya çevrilmemiş/);const cleaned=api.removeVoiceSegment(receipt,'s1');assert.equal(cleaned.segments.length,0);assert.equal(api.removeVoiceSegment(cleaned,'s1').segments.length,0);assert.equal(api.parseVoiceDraft(JSON.stringify(receipt),1,8,2000).segments[0].transcribed,true);assert.throws(()=>api.parseVoiceDraft(JSON.stringify({...receipt,segments:[{...receipt.segments[0],ready:true}]}),1,8,2000),/içeriği/);
 let timed=api.addVoiceElapsed(api.newVoiceDraft(1,8,1000),1000,16000);timed=api.addVoiceElapsed(timed,30000,38000);assert.equal(timed.elapsedMs,23000);assert.equal(api.formatVoiceElapsed(timed.elapsedMs),'00:23');assert.equal(api.parseVoiceDraft(JSON.stringify(timed),1,8,38000).elapsedMs,23000);
 const legacy={...timed};delete legacy.elapsedMs;assert.equal(api.parseVoiceDraft(JSON.stringify(legacy),1,8,38000).elapsedMs,0);assert.equal(api.formatVoiceElapsed(65000),'01:05');assert.throws(()=>api.addVoiceElapsed(timed,200,100),/süresi/);assert.throws(()=>api.parseVoiceDraft(JSON.stringify({...timed,elapsedMs:-1}),1,8,38000),/içeriği/);
});
test('native audio transport sends binary recording with consent and validates receipt',async()=>{
 const exports={},calls=[];const source=ts.transpileModule(fs.readFileSync(require.resolve('../src/nativeVoiceAudio.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
 const filesystem={cacheDirectory:'file:///cache/',getInfoAsync:async()=>({exists:true,size:1024}),FileSystemUploadType:{BINARY_CONTENT:0},createUploadTask:(...args)=>{calls.push(args);return{uploadAsync:async()=>({status:200,body:JSON.stringify({ok:true,revision:'a'.repeat(64),transcript:'Synthetic speech'})}),cancelAsync:async()=>{}}}};
 vm.runInNewContext(source,{exports,setTimeout,clearTimeout,require:n=>n==='expo-file-system/legacy'?filesystem:n==='./voiceAudioImport'?require('../src/voiceAudioImport.ts'):n==='./api'?{ApiError:class extends Error{constructor(status,message){super(message);this.status=status}}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:{revalidateSession:async()=>{}}});
 const result=await exports.transcribeNativeRecording('token',8,'file:///cache/audio.m4a','voice-workflow-audio-00000001');assert.equal(result.transcript,'Synthetic speech');assert.equal(calls[0][2].headers['X-Voice-Consent'],'yes');assert.equal(calls[0][2].headers['Content-Type'],'audio/mp4');assert.equal(calls[0][2].headers.Cookie,'');assert.equal(calls[0][2].uploadType,0);
});

test('voice transcript segments use real line breaks for display and chunk boundaries',()=>{
 const api=require('../src/voiceSession.ts');
 const base={...api.newVoiceDraft(1,8,1000),transcript:'Önceki bölüm',segments:[{id:'segment-1',uri:'file:///cache/segment-1.m4a',ready:true}]};
 const appended=api.appendVoiceSegment(base,'segment-1','Yeni bölüm');
 assert.equal(appended.transcript,'Önceki bölüm\nYeni bölüm');
 assert.equal(appended.transcript.includes('\\n'),false);
 const receipt=api.markVoiceSegmentTranscribed(base,'segment-1','Yeni bölüm');
 assert.equal(receipt.transcript,'Önceki bölüm\nYeni bölüm');
 assert.equal(receipt.transcript.includes('\\n'),false);
 const chunks=api.splitVoiceTranscript('a'.repeat(7000)+'\n'+'b'.repeat(7000));
 assert.equal(chunks[0],'a'.repeat(7000)+'\n');
 assert.equal(chunks[1],'b'.repeat(7000));
});


test('interrupted recovery enforces the native audio byte range and preserves transcript',()=>{
 const api=require('../src/voiceSession.ts');
 const draft={...api.newVoiceDraft(1,8,1000),transcript:'Önceki metin',segments:[{id:'bounded',uri:'file:///cache/bounded.m4a',ready:false}]};
 const tooSmall=api.recoverInterruptedVoiceSegment(draft,'bounded',{exists:true,size:99});
 assert.equal(tooSmall.segments[0].ready,false);
 const tooLarge=api.recoverInterruptedVoiceSegment(draft,'bounded',{exists:true,size:8*1024*1024+1});
 assert.equal(tooLarge.segments[0].ready,false);
 const valid=api.recoverInterruptedVoiceSegment(draft,'bounded',{exists:true,size:100});
 assert.equal(valid.segments[0].ready,true);
 const missing=api.recoverInterruptedVoiceSegment(draft,'bounded',{exists:false});
 assert.equal(missing.segments.length,0);
 assert.equal(missing.transcript,'Önceki metin');
 assert.throws(()=>api.discardInterruptedVoiceSegment(valid,'bounded'),/Tamamlanmış/);
});


function nativeVoiceAudioModule(files,transcribe){
 const exports={};
 const filesystem={
  cacheDirectory:'file:///cache/',
  FileSystemUploadType:{BINARY_CONTENT:0},
  getInfoAsync:async uri=>files.get(uri)||{exists:false,size:0},
  deleteAsync:async uri=>files.set(uri,{exists:false,size:0}),
  createUploadTask:()=>({uploadAsync:async()=>({status:500,body:'{}'}),cancelAsync:async()=>{}})
 };
 const audio={createAudioPlayer:()=>({
  currentStatus:{isLoaded:true,duration:1},isLoaded:true,duration:1,
  addListener(_event,listener){queueMicrotask(()=>listener({isLoaded:true,duration:1}));return{remove(){}}},
  remove(){}
 })};
 const source=ts.transpileModule(fs.readFileSync(require.resolve('../src/nativeVoiceAudio.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
 vm.runInNewContext(source,{
  exports,Error,Promise,Number,RegExp,AbortController,setTimeout,clearTimeout,queueMicrotask,
  require:n=>n==='expo-file-system/legacy'?filesystem:n==='expo-audio'?audio:
   n==='./voiceAudioImport'?require('../src/voiceAudioImport.ts'):
   n==='./api'?{ApiError:class extends Error{constructor(status,message){super(message);this.status=status}}}:
   n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:
   n==='./sessionExpiry'?{revalidateSession:async()=>{}}:(()=>{throw Error('Unexpected nativeVoiceAudio dependency: '+n)})()
 });
 if(typeof transcribe==='function')exports.transcribeNativeRecording=transcribe;
 return exports;
}
test('orphaned recorder artifacts are removed only from a direct app-private cache child',async()=>{
 const files=new Map([['file:///cache/unexpected.tmp',{exists:true,size:80}],['file:///outside/unexpected.m4a',{exists:true,size:80}]]);
 const api=nativeVoiceAudioModule(files);
 assert.equal(api.isPrivateVoiceCacheChildUri('file:///cache/unexpected.tmp'),true);
 assert.equal(api.isPrivateVoiceCacheChildUri('file:///cache/nested/unexpected.tmp'),false);
 assert.equal(api.isPrivateVoiceCacheChildUri('file:///cache/../outside/unexpected.tmp'),false);
 assert.equal(api.isPrivateVoiceCacheChildUri('file:///outside/unexpected.m4a'),false);
 assert.equal(await api.removePrivateVoiceCacheChildFile('file:///cache/unexpected.tmp'),true);
 assert.equal(files.get('file:///cache/unexpected.tmp').exists,false);
 assert.equal(await api.removePrivateVoiceCacheChildFile('file:///outside/unexpected.m4a'),false);
 assert.equal(files.get('file:///outside/unexpected.m4a').exists,true,'outside paths are never passed to file deletion');
});

function recorderUI({saved=null,loadDraft=null,transcribe=async()=>({transcript:'Synthetic dictated speech',revision:'r'}),stopFailures=0,stopFailureStopsRecorder=false,stopGate=null,permissionGate=null,prepareFailureAt=0,audioModeFailureAt=0,unsafeUriAt=0,persistGate=null,restoredFileInfo={exists:true,size:1024}}={}){
 const exports={},store=new Map(),calls=[],modeCalls=[],timers=[],files=new Map(),alerts=[],state={isRecording:false,durationMillis:0,mediaServicesDidReset:false};
 
 if(saved){try{for(const segment of JSON.parse(saved).segments||[])files.set(segment.uri,{...restoredFileInfo})}catch{}}
 let audioUri='file:///cache/record-0.m4a',stopFailuresRemaining=stopFailures;
 const audio={get uri(){return audioUri},getStatus:()=>({...state}),prepareToRecordAsync:async options=>{if(!options?.extension)throw Error('iOS segment preparation must receive fresh recording options');const index=calls.filter(value=>value==='prepare').length+1;if(index===prepareFailureAt)throw Error('Synthetic prepare failure');audioUri=unsafeUriAt===index?'file:///outside/record-'+index+'.m4a':'file:///cache/record-'+index+'.m4a';files.set(audioUri,{exists:true,size:1024});calls.push('prepare')},record(){state.isRecording=true;calls.push('record')},stop:async()=>{calls.push('stop');if(stopGate)await stopGate();if(stopFailuresRemaining>0){stopFailuresRemaining--;if(stopFailureStopsRecorder)state.isRecording=false;throw Error('Synthetic stop failure')}state.isRecording=false}};
 let focusValue=true,focusSubs=new Set(),clockNow=Date.now(),nextInterval=0,appStateListener=null;const intervals=new Map(),appState={currentState:'active',addEventListener:(event,listener)=>{appStateListener=listener;return{remove(){if(appStateListener===listener)appStateListener=null}}}};
 const secure={getItemAsync:async key=>store.get(key)||null,setItemAsync:async(k,v)=>store.set(k,v),deleteItemAsync:async k=>store.delete(k)};
 const native={StyleSheet:{create:x=>x},Alert:{alert:(...args)=>alerts.push(args)},AppState:appState,...Object.fromEntries(['ActivityIndicator','Pressable','Text','TextInput','View'].map(x=>[x,x]))};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeVoiceRecorder.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,Date:{now:()=>clockNow},setInterval:fn=>{const id=++nextInterval;intervals.set(id,fn);return id},clearInterval:id=>intervals.delete(id),setTimeout:(fn,ms)=>ms===15000?(timers.push(fn),timers.length):setTimeout(fn,ms),clearTimeout:id=>{if(typeof id!=='number')clearTimeout(id)},AbortController,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='expo-audio'?{useAudioRecorder:()=>audio,useAudioRecorderState:()=>state,RecordingPresets:{HIGH_QUALITY:{extension:'.m4a',android:{outputFormat:'mpeg4',audioEncoder:'aac'},ios:{}}},requestRecordingPermissionsAsync:async()=>{if(permissionGate)await permissionGate();return{granted:true}},setAudioModeAsync:async mode=>{modeCalls.push(mode?.allowsRecording===true);if(modeCalls.length===audioModeFailureAt)throw Error('Synthetic audio mode restore failure')}}:n==='expo-file-system/legacy'?{cacheDirectory:'file:///cache/',deleteAsync:async uri=>files.set(uri,{exists:false,size:0}),getInfoAsync:async uri=>files.get(uri)||{exists:false,size:0}}:n==='expo-document-picker'?{getDocumentAsync:async()=>({canceled:true,assets:[]})}:n==='expo-secure-store'?secure:n==='expo-crypto'?{randomUUID:()=>crypto.randomUUID()} :n==='@react-navigation/native'?{useIsFocused:()=>{const [current,setCurrent]=React.useState(focusValue);React.useEffect(()=>{focusSubs.add(setCurrent);return()=>{focusSubs.delete(setCurrent)}},[]);return current},usePreventRemove(){}}:n==='./socialDraft'?{chunkedDraftStore:()=>({getItemAsync:async key=>loadDraft?loadDraft(key):saved,setItemAsync:async(k,v)=>{if(persistGate?.current)await persistGate.current;store.set('draft',v);store.set(k,v)},deleteItemAsync:async k=>store.delete(k)})}:n==='./voiceDraftScope'?require('../src/voiceDraftScope.ts'):n==='./voiceSession'?require('../src/voiceSession.ts'):n==='./nativeVoiceAudio'?nativeVoiceAudioModule(files,transcribe):n==='./voiceAudioImport'?require('../src/voiceAudioImport.ts'):n==='./voiceDeviceCheck'?require('../src/voiceDeviceCheck.ts'):n==='./voiceRecorderLifecycle'?require('../src/voiceRecorderLifecycle.ts'):(()=>{throw Error('Unexpected NativeVoiceRecorder dependency: '+n)})()});
 return{Component:exports.default,calls,modeCalls,store,timers,files,alerts,focus:value=>{focusValue=value;for(const notify of[...focusSubs])notify(value)},background:()=>{appState.currentState='background';appStateListener?.('background')},foreground:()=>{appState.currentState='active';appStateListener?.('active')},advance:ms=>{clockNow+=ms;for(const fn of intervals.values())fn()}};
}
test('native recorder disables new microphone input at the web transcript budget and offers no file input',async()=>{
 const h=recorderUI();let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{
  token:'A',userId:1,patientId:8,consent:true,value:'x'.repeat(54000),onTranscript(){},onFinished(){}
 })));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 const microphone=button(tree,'Mikrofonu başlat');
 assert.ok(microphone);assert.equal(microphone.props.disabled,true);
 assert.ok(!button(tree,'Ses dosyası seç'),'the audio-file import button is removed entirely');
 assert.ok(text(tree.toJSON()).includes('54.000 karakter / 180 KB'));
 await renderer.act(async()=>tree.unmount());
});

test('an empty recorded segment is discarded silently instead of raising an empty-file error',async()=>{
 const h=recorderUI();let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 const emptyFile=h.files.get('file:///cache/record-1.m4a');
 assert.ok(emptyFile,'rotation segment file is tracked');
 emptyFile.size=40;
 await renderer.act(async()=>{h.timers[0]();await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));});
 const rendered=text(tree.toJSON());
 assert.ok(!rendered.includes('boş'),'no empty-file error is shown');
 assert.ok(!button(tree,'Bekleyen sesleri yazıya çevir'),'the empty segment is not queued for ASR');
 const stored=[...h.store.values()].map(raw=>{try{return JSON.parse(raw)}catch{return null}}).filter(Boolean);
 const drafts=stored.filter(value=>Array.isArray(value.segments));
 assert.ok(drafts.length,'a voice draft was persisted');
 for(const draft of drafts)assert.ok(!draft.segments.some(segment=>segment.uri==='file:///cache/record-1.m4a'),'the empty segment was removed from the persisted draft');
 assert.ok(stored.filter(value=>value&&typeof value==='object').some(value=>JSON.stringify(value).includes('record-2.m4a')),'recording continued with a fresh segment after the empty one was dropped');
 await renderer.act(async()=>tree.unmount());
});

test('native recorder restores global audio mode when a chunk rotation cannot start the next segment',async()=>{
 const h=recorderUI({prepareFailureAt:2});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 assert.deepEqual(h.modeCalls,[true]);
 await renderer.act(async()=>{h.timers[0]();await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(h.modeCalls.at(-1),false,'a failed rotation must leave Expo Audio out of recording mode');
 assert.ok(text(tree.toJSON()).includes('Synthetic prepare failure'));
 await renderer.act(async()=>tree.unmount());
});

test('background during the prepared-before-record persistence window stops and removes the unstarted segment',async()=>{
 let release;
 const persistGate={current:null};
 const h=recorderUI({persistGate});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 persistGate.current=new Promise(resolve=>{release=resolve});
 await renderer.act(async()=>{button(tree,'Mikrofonu başlat').props.onPress();await new Promise(resolve=>setImmediate(resolve));});
 assert.ok(h.calls.includes('prepare'));
 assert.equal(h.calls.includes('record'),false,'the pending draft write must finish before recording starts');
 h.background();
 release();
 await renderer.act(async()=>{await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));});
 assert.ok(h.calls.includes('stop'),'the prepared recorder must be stopped even though record() never ran');
 assert.equal(h.files.get('file:///cache/record-1.m4a').exists,false,'the unstarted cache file is removed after recorder stop');
 assert.equal(JSON.parse(h.store.get('draft')).segments.length,0,'the interrupted unstarted segment is not left in the draft');
 assert.equal(h.modeCalls.at(-1),false,'playback routing is restored only after the prepared recorder stops');
 await renderer.act(async()=>tree.unmount());
});

test('an unsafe recorder URI stops capture, stays local, and offers a retryable next attempt',async()=>{
 const h=recorderUI({unsafeUriAt:1});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>{button(tree,'Mikrofonu başlat').props.onPress();await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));});
 assert.ok(h.calls.includes('stop'),'prepared recorder is stopped after URI validation fails');
 assert.equal(h.calls.includes('record'),false,'unvalidated audio is never recorded or sent for ASR');
 assert.equal(h.files.get('file:///outside/record-1.m4a').exists,true,'an outside-cache path is never deleted');
 assert.equal(h.modeCalls.at(-1),false,'audio mode is restored after a successful stop');
 const start=button(tree,'Mikrofonu başlat');
 assert.equal(start.props.disabled,false,'a failed URI handshake no longer permanently locks recording; the next attempt is safe and retryable');
 const before=h.calls.filter(value=>value==='prepare').length;
 await renderer.act(async()=>{button(tree,'Taslağı ve yerel sesleri sil').props.onPress();});
 const confirmation=h.alerts.at(-1);
 assert.ok(confirmation,'draft clearing must ask for explicit destructive confirmation');
 assert.equal(confirmation[0],'Muayene taslağı silinsin mi?');
 const destructive=confirmation[2]?.find(option=>option.text==='Sil');
 assert.ok(destructive,'the destructive confirmation action is present');
 await renderer.act(async()=>{destructive.onPress();await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(h.files.get('file:///outside/record-1.m4a').exists,true,'clear does not cross the private-cache boundary');
 assert.ok(text(tree.toJSON()).includes('Güvenlik nedeniyle yeni kayıt engellendi'));
 assert.equal(h.calls.filter(value=>value==='prepare').length,before);
 await renderer.act(async()=>tree.unmount());
});

test('native voice shows a warning when the platform refuses audio-mode restoration',async()=>{
 const h=recorderUI({prepareFailureAt:2,audioModeFailureAt:2});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 await renderer.act(async()=>{h.timers[0]();await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(h.modeCalls.at(-1),false);
 assert.ok(text(tree.toJSON()).includes('ses yönlendirmesi geri yüklenemedi'));
 await renderer.act(async()=>tree.unmount());
});

test('unmount after recording stops the recorder and restores the app playback route',async()=>{
 const h=recorderUI();let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 assert.equal(h.modeCalls.at(-1),true);
 await renderer.act(async()=>tree.unmount());
 assert.equal(h.calls.at(-1),'stop');
 assert.equal(h.modeCalls.at(-1),false);
});

test('native microphone pauses/resumes and only finishes clinical handoff after ASR',async()=>{
 const h=recorderUI(),transcripts=[],finished=[];let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript:v=>transcripts.push(v),onFinished:v=>finished.push(v)})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());assert.ok(h.calls.includes('record'));assert.equal(finished.length,0);
 await renderer.act(async()=>button(tree,'Ⅱ  Duraklat').props.onPress());assert.ok(h.calls.includes('stop'));assert.equal(finished.length,0);assert.equal(transcripts.at(-1),'Synthetic dictated speech');
 await renderer.act(async()=>button(tree,'▶  Devam et').props.onPress());assert.equal(h.calls.filter(x=>x==='record').length,2);await renderer.act(async()=>button(tree,'Muayeneyi bitir').props.onPress());assert.equal(finished.length,1);assert.ok(finished[0].includes('Synthetic dictated speech'));await renderer.act(async()=>tree.unmount());
});
test('a completed native voice examination stays closed after transcript edits and blocks duplicate AI handoff',async()=>{
 const asrCalls=[],finished=[];
 const h=recorderUI({transcribe:async(...args)=>{asrCalls.push(args);return{transcript:'Final dictated segment',revision:'r'}}});
 let tree;
 const props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished:value=>finished.push(value)};
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 await renderer.act(async()=>button(tree,'Muayeneyi bitir').props.onPress());
 assert.equal(asrCalls.length,1);
 assert.equal(finished.length,1);
 assert.equal(JSON.parse(h.store.get('draft')).ended,true);
 const resume=button(tree,'Muayene tamamlandı');
 const finishButton=button(tree,'Muayeneyi bitir');
 assert.ok(resume);
 assert.equal(resume.props.disabled,true);
 assert.equal(finishButton.props.disabled,true);
 await renderer.act(async()=>{resume.props.onPress();finishButton.props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(h.calls.filter(value=>value==='record').length,1);
 assert.equal(asrCalls.length,1);
 assert.equal(finished.length,1);
 await renderer.act(async()=>tree.update(React.createElement(h.Component,{...props,value:'Düzenlenmiş görüşme metni'})));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 const saved=JSON.parse(h.store.get('draft'));
 assert.equal(saved.transcript,'Düzenlenmiş görüşme metni');
 assert.equal(saved.ended,true,'editing text must not reopen a completed microphone session');
 assert.equal(button(tree,'Muayene tamamlandı').props.disabled,true);
 await renderer.act(async()=>tree.unmount());
});

test('native microphone elapsed time accumulates across recording chunks and pauses',async()=>{
 const h=recorderUI(),finished=[];let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished:v=>finished.push(v)})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());await renderer.act(async()=>h.advance(4200));await renderer.act(async()=>button(tree,'Ⅱ  Duraklat').props.onPress());assert.equal(JSON.parse(h.store.get('draft')).elapsedMs,4200);assert.ok(text(tree.toJSON()).includes('00:04'));
 await renderer.act(async()=>button(tree,'▶  Devam et').props.onPress());await renderer.act(async()=>h.advance(2300));await renderer.act(async()=>button(tree,'Muayeneyi bitir').props.onPress());assert.equal(JSON.parse(h.store.get('draft')).elapsedMs,6500);assert.ok(text(tree.toJSON()).includes('00:06'));assert.equal(finished.length,1);await renderer.act(async()=>tree.unmount());
});

test('pending ASR failure retains recording and never triggers clinical handoff',async()=>{
 const h=recorderUI({transcribe:async()=>{throw Error('Synthetic ASR failure')}}),finished=[];let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished:v=>finished.push(v)})));await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());await renderer.act(async()=>button(tree,'Muayeneyi bitir').props.onPress());assert.equal(finished.length,0);assert.equal(JSON.parse(h.store.get('draft')).segments.length,1);assert.ok(text(tree.toJSON()).includes('Synthetic ASR failure'));await renderer.act(async()=>tree.unmount());
});


test('backgrounding aborts a pending native ASR upload and replays the same receipt key on resume',async()=>{
 const saved=JSON.stringify({version:1,userId:1,patientId:8,transcript:'Önceki metin',segments:[{id:'stable-background-segment',uri:'file:///cache/background.m4a',ready:true}],updatedAt:Date.now(),ended:false,audioStarted:true,elapsedMs:12000});
 const calls=[],signals=[],finished=[];
 const h=recorderUI({saved,transcribe:async(...args)=>{
  calls.push(args);signals.push(args[4]);
  if(calls.length===1)return await new Promise((resolve,reject)=>args[4].addEventListener('abort',()=>{const error=new Error('Aborted by background');error.name='AbortError';reject(error)},{once:true}));
  return{transcript:'Arka plan sonrası güvenli tekrar',revision:'r'};
 }});
 let tree;const props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished:value=>finished.push(value)};
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 await renderer.act(async()=>{button(tree,'Bekleyen sesleri yazıya çevir').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(calls.length,1);
 await renderer.act(async()=>{h.background();await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(signals[0].aborted,true);
 let draft=JSON.parse(h.store.get('draft'));
 assert.equal(draft.segments[0].id,'stable-background-segment');
 assert.equal(draft.transcript,'Önceki metin');
 assert.equal(finished.length,0);
 await renderer.act(async()=>{h.foreground();await new Promise(resolve=>setImmediate(resolve))});
 await renderer.act(async()=>{button(tree,'Bekleyen sesleri yazıya çevir').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(calls.length,2);
 assert.equal(calls[0][3],'stable-background-segment');
 assert.equal(calls[1][3],'stable-background-segment');
 draft=JSON.parse(h.store.get('draft'));
 assert.equal(draft.segments.length,0);
 assert.equal(draft.transcript,'Önceki metin\nArka plan sonrası güvenli tekrar');
 assert.equal(finished.length,0);
 await renderer.act(async()=>tree.unmount());
});


test('leaving the native voice screen aborts a paused-session ASR upload without losing its key',async()=>{
 const saved=JSON.stringify({version:1,userId:1,patientId:8,transcript:'Önceki bölüm',segments:[{id:'stable-blur-segment',uri:'file:///cache/blur.m4a',ready:true}],updatedAt:Date.now(),ended:false,audioStarted:true,elapsedMs:18000});
 const calls=[],signals=[];
 const h=recorderUI({saved,transcribe:async(...args)=>{
  calls.push(args);signals.push(args[4]);
  if(calls.length===1)return await new Promise((resolve,reject)=>args[4].addEventListener('abort',()=>{const error=new Error('Aborted on blur');error.name='AbortError';reject(error)},{once:true}));
  return{transcript:'Ekrana dönünce tamamlandı',revision:'r'};
 }});
 let tree;const props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}};
 const element=React.createElement(h.Component,props);
 await renderer.act(async()=>tree=renderer.create(element));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 await renderer.act(async()=>{button(tree,'Bekleyen sesleri yazıya çevir').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(calls.length,1);
 await renderer.act(async()=>{h.focus(false);tree.update(element);await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(signals[0].aborted,true);
 let draft=JSON.parse(h.store.get('draft'));
 assert.equal(draft.segments[0].id,'stable-blur-segment');
 assert.equal(draft.transcript,'Önceki bölüm');
 await renderer.act(async()=>{h.focus(true);tree.update(element);await new Promise(resolve=>setImmediate(resolve))});
 await renderer.act(async()=>{button(tree,'Bekleyen sesleri yazıya çevir').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(calls.length,2);
 assert.equal(calls[0][3],'stable-blur-segment');
 assert.equal(calls[1][3],'stable-blur-segment');
 draft=JSON.parse(h.store.get('draft'));
 assert.equal(draft.segments.length,0);
 assert.equal(draft.transcript,'Önceki bölüm\nEkrana dönünce tamamlandı');
 await renderer.act(async()=>tree.unmount());
});

test('native recorder stops and keeps its local segment when consent is unchecked',async()=>{const calls=[],h=recorderUI({transcribe:async()=>{calls.push('upload');return{transcript:'not expected',revision:'r'}}}),props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}};let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());await renderer.act(async()=>tree.update(React.createElement(h.Component,{...props,consent:false})));await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));const draft=JSON.parse(h.store.get('draft'));assert.equal(h.calls.filter(x=>x==='stop').length,1);assert.equal(calls.length,0);assert.equal(draft.segments.length,1);assert.equal(draft.segments[0].ready,true);await renderer.act(async()=>tree.unmount());});

test('native consent withdrawal aborts an in-flight upload and keeps the same local segment',async()=>{const saved=JSON.stringify({version:1,userId:1,patientId:8,transcript:'Önceki metin',segments:[{id:'same-local-segment',uri:'file:///cache/same-local-segment.m4a',ready:true}],updatedAt:Date.now(),ended:false,audioStarted:true,elapsedMs:15000}),signals=[],h=recorderUI({saved,transcribe:async(...args)=>{signals.push(args[4]);return await new Promise((resolve,reject)=>args[4].addEventListener('abort',()=>{const e=new Error('aborted');e.name='AbortError';reject(e)},{once:true}))}}),props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}};let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));await renderer.act(async()=>{button(tree,'Bekleyen sesleri yazıya çevir').props.onPress();await new Promise(resolve=>setImmediate(resolve))});assert.equal(signals.length,1);await renderer.act(async()=>tree.update(React.createElement(h.Component,{...props,consent:false})));await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));assert.equal(signals[0].aborted,true);assert.equal(JSON.parse(h.store.get('draft')).segments[0].id,'same-local-segment');await renderer.act(async()=>tree.unmount());});

test('native opt-out during finish cut prevents the queued ASR drain',async()=>{let releaseStop;const calls=[],finished=[],h=recorderUI({stopGate:()=>new Promise(resolve=>{releaseStop=resolve}),transcribe:async()=>{calls.push('ASR');return{transcript:'not sent',revision:'r'}}}),props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished:value=>finished.push(value)};let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());await renderer.act(async()=>{button(tree,'Muayeneyi bitir').props.onPress();await new Promise(resolve=>setImmediate(resolve))});assert.equal(typeof releaseStop,'function');await renderer.act(async()=>tree.update(React.createElement(h.Component,{...props,consent:false})));releaseStop();await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));const draft=JSON.parse(h.store.get('draft'));assert.equal(calls.length,0);assert.equal(draft.segments[0].ready,true);assert.equal(finished.length,0);await renderer.act(async()=>tree.unmount());});

test('native consent withdrawal while permission is pending never starts the microphone',async()=>{let releasePermission;const h=recorderUI({permissionGate:()=>new Promise(resolve=>{releasePermission=resolve})}),props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}};let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));await renderer.act(async()=>{button(tree,'Mikrofonu başlat').props.onPress();await new Promise(resolve=>setImmediate(resolve))});assert.equal(typeof releasePermission,'function');await renderer.act(async()=>tree.update(React.createElement(h.Component,{...props,consent:false})));releasePermission();await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));assert.equal(h.calls.filter(x=>x==='prepare').length,0);assert.equal(h.calls.filter(x=>x==='record').length,0);assert.equal(JSON.parse(h.store.get('draft')).segments.length,0);await renderer.act(async()=>tree.unmount());});

function approvalUI(apply,storage=new Map()){
 const exports={},secure={getItemAsync:async key=>storage.get(key)||null,setItemAsync:async(k,v)=>storage.set(k,v),deleteItemAsync:async k=>storage.delete(k)},native={StyleSheet:{create:x=>x},...Object.fromEntries(['ActivityIndicator','Pressable','Text','TextInput','View'].map(x=>[x,x]))};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeVoiceApproval.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{usePreventRemove(){}}:n==='expo-secure-store'?secure:n==='expo-crypto'?{randomUUID:()=> '00000000-0000-4000-8000-000000000001'}:n.startsWith('./sessionRenderKey')?sessionRenderKeyExports:n==='./socialDraft'?require('../src/socialDraft.ts'):n==='./NativeDateField'?{default:'NativeDateField'}:n==='./NativeTimeField'?{default:'NativeTimeField'}:n==='./programModel'?require('../src/programModel.ts'):n==='./voiceEvidencePresentation'?require('../src/voiceEvidencePresentation.ts'):n==='./voiceApi'?{...require('../src/voiceApi.ts'),applyVoiceReview:apply}:(()=>{throw Error('Unexpected NativeVoiceApproval dependency: '+n)})()});return{Component:exports.default,storage};
}
const review={ok:true,revision:'a'.repeat(64),review:{fields:{chief_complaint:{value:'Synthetic approved complaint',quote:'Synthetic quote'},allergies:{value:'Unselected allergy',quote:'Synthetic quote'}},teeth:[{tooth:'36',status:'CARIES',quote:'Synthetic'}]}};
test('clinician approval selects explicit fields and retries exact persisted intent after uncertain response',async()=>{
 const calls=[],h=approvalUI(async(_token,_patient,payload)=>{calls.push(payload);if(calls.length===1)throw Object.assign(new Error('Uncertain write'),{status:503});return{ok:true,analysis_id:17}});let tree;const props={token:'A',userId:1,patientId:8,review,labels:{chief_complaint:'Şikâyet',allergies:'Alerji'}};
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));assert.equal(button(tree,'Seçili Bilgileri Kaydet').props.disabled,true);
 const boxes=tree.root.findAllByType('Pressable').filter(n=>n.props.accessibilityRole==='checkbox');await renderer.act(async()=>{boxes[0].props.onPress();boxes.at(-1).props.onPress()});await renderer.act(async()=>button(tree,'Seçili Bilgileri Kaydet').props.onPress());assert.equal(calls.length,1);assert.deepEqual(Object.keys(calls[0].fields),['chief_complaint']);assert.equal(calls[0].teeth.length,0);await renderer.act(async()=>tree.unmount());
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{...props,review:{...review,revision:'b'.repeat(64)}})));await renderer.act(async()=>button(tree,'Bekleyen Kaydı Doğrula').props.onPress());assert.equal(calls[0].request_key,calls[1].request_key);assert.equal(calls[1].revision,'a'.repeat(64));assert.ok(text(tree.toJSON()).includes('#17'));assert.equal(h.storage.size,0);await renderer.act(async()=>tree.unmount());
});
test('secure voice text can survive restart beyond the default social draft chunk limit',async()=>{
 const {chunkedDraftStore}=require('../src/socialDraft.ts'),map=new Map(),raw={getItemAsync:async k=>map.get(k)||null,setItemAsync:async(k,v)=>map.set(k,v),deleteItemAsync:async k=>map.delete(k)},store=chunkedDraftStore(raw,()=> 'revision',300),value='Synthetic voice text '.repeat(3300);
 await store.setItemAsync('voice',value);assert.equal(await store.getItemAsync('voice'),value);assert.ok([...map.values()].every(v=>Buffer.byteLength(v,'utf8')<2048));await store.deleteItemAsync('voice');assert.equal(map.size,0);
});

test('restored voice text is not overwritten by an initially empty parent field',async()=>{
 const saved={version:1,userId:1,patientId:8,transcript:'Restored synthetic speech',segments:[],updatedAt:Date.now(),ended:true,elapsedMs:65000},h=recorderUI({saved:JSON.stringify(saved)}),values=[];let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:false,value:'',onTranscript:v=>values.push(v),onFinished(){}})));assert.equal(values.at(-1),'Restored synthetic speech');assert.ok(text(tree.toJSON()).includes('01:05'));assert.equal(button(tree,'Taslağı ve yerel sesleri sil').props.disabled,false);await renderer.act(async()=>tree.unmount());
});
test('voice appointment is explicit and uses clinician-selected date and time',async()=>{
 const calls=[],h=approvalUI(async(_t,_p,payload)=>{calls.push(payload);return{ok:true,analysis_id:19}});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,review:{...review,review:{fields:{},appointment:{quote:'Synthetic proposed appointment'}}},labels:{}})));
 const boxes=tree.root.findAllByType('Pressable').filter(n=>n.props.accessibilityRole==='checkbox');await renderer.act(async()=>boxes[0].props.onPress());await renderer.act(async()=>tree.root.findByType('NativeDateField').props.onChange('2030-01-08'));const confirmation=tree.root.findAllByType('Pressable').filter(n=>n.props.accessibilityRole==='checkbox').at(-1);await renderer.act(async()=>confirmation.props.onPress());await renderer.act(async()=>button(tree,'Seçili Bilgileri Kaydet').props.onPress());assert.equal(calls.length,1);assert.equal(calls[0].appointment.start_at,'2030-01-08T09:00');assert.equal(calls[0].appointment.end_at,'2030-01-08T09:30');await renderer.act(async()=>tree.unmount());
});

test('ASR failure during live chunk rotation stops the next microphone chunk',async()=>{
 const h=recorderUI({transcribe:async()=>{throw Error('Synthetic ASR outage')}});let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());await renderer.act(async()=>{h.timers[0]();await new Promise(r=>setImmediate(r))});assert.equal(h.calls.filter(x=>x==='record').length,2);assert.equal(h.calls.filter(x=>x==='stop').length,2);assert.equal(JSON.parse(h.store.get('draft')).segments.length,2);await renderer.act(async()=>tree.unmount());
});

test('exam entry never extracts during live transcription and persists the checkpoint under its restored exam session',async()=>{
 const exports={},calls=[],finalCalls=[],sessionId='11111111-1111-4111-8111-111111111111',checkpointKey='dai.voice.extraction.1.8.'+sessionId,activeKey='dai.voice.extraction.active.1.8',native={StyleSheet:{create:x=>x},Alert:{alert(){}},...Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/VoiceExamEntry.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 const secure=new Map();vm.runInNewContext(code,{exports,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{usePreventRemove(){}}:n==='expo-secure-store'?{getItemAsync:async key=>secure.get(key)||null,setItemAsync:async(key,value)=>secure.set(key,value),deleteItemAsync:async key=>secure.delete(key)}:n==='expo-crypto'?{randomUUID:()=>sessionId,CryptoDigestAlgorithm:{SHA256:'SHA-256'},digestStringAsync:async(_algorithm,value)=>'a'.repeat(64)}:n.startsWith('./sessionRenderKey')?sessionRenderKeyExports:n==='./socialDraft'?require('../src/socialDraft.ts'):n==='./voiceSession'?require('../src/voiceSession.ts'):n==='./api'?{getPatient:async()=>({patient:{id:8,anonymous_id:'Synthetic patient'}})}:n==='./voiceApi'?{getVoiceHistory:async()=>({ok:true,revision:'b'.repeat(64),fields:{},notice:''}),extractVoice:async(...args)=>{calls.push(args);await args[3].onCheckpoint({cursor:1,revision:'b'.repeat(64),review:{fields:{}}});return review},finalizeVoice:async(...args)=>{finalCalls.push(args);return finalCalls.length===1?{revision:'a'.repeat(64),final:{source_fingerprint:'b'.repeat(64),review_status:{source_retryable:true},summary:'Synthetic final'}}:{revision:'a'.repeat(64),final:{not_modified:true,source_fingerprint:'b'.repeat(64),review_status:{source_retryable:true}}}}}:n==='./voiceEvidencePresentation'?{voiceEvidencePresentation:()=>({label:'Evidence',quote:'',hasEvidence:false,edited:false,fromHistory:false,notice:'Evidence unavailable'})}:{default:n.slice(2)}});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(exports.default,{token:'A',userId:1,initialPatientId:8})));await renderer.act(async()=>{await settle()});assert.ok(tree.root.findByType('NativeVoiceRecorder'),'a supplied patient route opens the examination directly like the web session URL');await renderer.act(async()=>tree.root.findAllByType('Pressable').find(x=>x.props.accessibilityRole==='checkbox').props.onPress());
 await renderer.act(async()=>{tree.root.findByType('NativeVoiceRecorder').props.onSessionState({started:true,finished:false,sessionId});tree.root.findByType('NativeVoiceRecorder').props.onTranscript('Synthetic speech')});assert.equal(calls.length,0);assert.equal(button(tree,'Muayeneyi Bitir ve Metni Çözümle').props.disabled,true);
 await renderer.act(async()=>{const recorder=tree.root.findByType('NativeVoiceRecorder');recorder.props.onSessionState({started:true,finished:true,sessionId});recorder.props.onFinished('Synthetic speech',sessionId)});assert.equal(calls.length,1);assert.equal(calls[0][2],'Synthetic speech');assert.equal(calls[0][3].sessionId,sessionId);assert.equal(calls[0][3].transcriptHash,'a'.repeat(64));assert.equal(secure.has(activeKey),true);assert.equal(secure.has(checkpointKey),true);await renderer.act(async()=>{await settle()});assert.equal(finalCalls.length,1);assert.equal(finalCalls[0][2].conversation_text,'Synthetic speech');assert.equal(finalCalls[0][2].source_fingerprint,undefined);assert.equal(finalCalls[0][3],'a'.repeat(64));
 assert.ok(button(tree,'Eksik kaynakları yeniden dene'));
 const retryButton=button(tree,'Eksik kaynakları yeniden dene');assert.equal(retryButton.props.disabled,false);await renderer.act(async()=>{await retryButton.props.onPress()});
 assert.equal(finalCalls.length,2);assert.equal(finalCalls[1][2].source_fingerprint,'b'.repeat(64));assert.equal(finalCalls[1][3],'a'.repeat(64));
 assert.ok(text(tree.toJSON()).includes('Synthetic final'),'a not-modified source retry must preserve the previous full review');
 await renderer.act(async()=>tree.unmount());
});

test('native audio timeout rejects even if the platform upload never settles',async()=>{
 const exports={};let expire,cancelled=0;const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/nativeVoiceAudio.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
 vm.runInNewContext(code,{exports,Error,setTimeout:fn=>{expire=fn;return 1},clearTimeout(){},require:n=>n==='expo-file-system/legacy'?{cacheDirectory:'file:///cache/',getInfoAsync:async()=>({exists:true,size:1024}),FileSystemUploadType:{BINARY_CONTENT:0},createUploadTask:()=>({uploadAsync:()=>new Promise(()=>{}),cancelAsync:async()=>{cancelled++}})}:n==='./voiceAudioImport'?require('../src/voiceAudioImport.ts'):n==='./api'?{ApiError:class extends Error{constructor(status,message){super(message);this.status=status}}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:{revalidateSession:async()=>{}}});const result=exports.transcribeNativeRecording('A',8,'file:///cache/record.m4a','voice-workflow-timeout-00000001');await new Promise(r=>setImmediate(r));expire();await assert.rejects(result,/yerel kayıt/);assert.equal(cancelled,1);
});
test('unreadable approval intent blocks a new clinical write',async()=>{
 const map=new Map([['dai.voice.apply.1.8','not valid JSON']]),h=approvalUI(async()=>{throw Error('must not send')},map);let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,review,labels:{}})));assert.equal(button(tree,'Seçili Bilgileri Kaydet').props.disabled,true);assert.ok(text(tree.toJSON()).includes('Hasta geçmişini kontrol edin'));await renderer.act(async()=>tree.unmount());
});

test('leaving the focused screen stops microphone and retains the pending clip',async()=>{
 const calls=[],h=recorderUI({transcribe:async()=>{calls.push('ASR');return{transcript:'Synthetic',revision:'r'}}});const props={token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}};let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,props)));await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());await renderer.act(async()=>{h.focus(false);tree.update(React.createElement(h.Component,props));await new Promise(r=>setImmediate(r))});assert.equal(h.calls.filter(x=>x==='stop').length,1);assert.equal(calls.length,0);assert.equal(JSON.parse(h.store.get('draft')).segments.length,1);await renderer.act(async()=>tree.unmount());
});


test('voice entry mirrors the web new-patient path and reuses its key after an uncertain response',async()=>{
 const exports={},calls=[],secure=new Map();
 const native={StyleSheet:{create:x=>x},Alert:{alert(){}},Linking:{openURL:async()=>{}},...Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/VoiceExamEntry.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{usePreventRemove(){}}:n==='expo-secure-store'?{getItemAsync:async key=>secure.get(key)||null,setItemAsync:async(key,value)=>secure.set(key,value),deleteItemAsync:async key=>secure.delete(key)}:n==='expo-crypto'?{randomUUID:()=> '00000000-0000-4000-8000-000000000000'}:n==='./api'?{getPatient:async()=>({patient:{id:8,anonymous_id:'Synthetic patient'}})}:n.startsWith('./sessionRenderKey')?sessionRenderKeyExports:n==='./socialDraft'?require('../src/socialDraft.ts'):n==='./voiceApi'?{getVoiceHistory:async()=>({ok:true,revision:'b'.repeat(64),fields:{},notice:''}),createAnonymousVoicePatient:async(token,key)=>{calls.push({token,key});if(calls.length===1)throw Error('Synthetic lost response');return{patient:{id:42,anonymous_id:'SES-0123456789ABCDEF',first_name:null,last_name:null}}},extractVoice:async()=>review,finalizeVoice:async()=>({final:{}})}:n==='./voiceEvidencePresentation'?{voiceEvidencePresentation:()=>({label:'Evidence',quote:'',hasEvidence:false,edited:false,fromHistory:false,notice:'Evidence unavailable'})}:{default:n.slice(2)}});
 let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(exports.default,{token:'A',userId:1})));
 assert.ok(button(tree,'Yeni hasta ile devam et →'));
 await renderer.act(async()=>{button(tree,'Yeni hasta ile devam et →').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 const storedKey=secure.get('dai.voice.patient.create.1');
 assert.equal(storedKey,'0'.repeat(32));assert.equal(calls.length,1);
 await renderer.act(async()=>{button(tree,'Yeni hasta ile devam et →').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(calls.length,2);assert.equal(calls[0].key,calls[1].key);
 assert.equal(secure.has('dai.voice.patient.create.1'),false);
 assert.equal(tree.root.findAllByType('NativeVoiceRecorder').length,1);
 assert.ok(text(tree.toJSON()).includes('SES-0123456789ABCDEF'));
 await renderer.act(async()=>tree.unmount());
});

test('native voice transcript matches the web 72k/216KB chunk contract without splitting Unicode',()=>{
 const api=require('../src/voiceSession.ts'),web=require('../../app/static/voice-finish-draft.js'),source=('Çürük 36 yüzeyinde ağrı 🦷. Hasta bugün geldi.\n').repeat(1400);
 const chunks=api.splitVoiceTranscript(source);assert.deepEqual(chunks,web.splitTranscript(source));
 assert.ok(chunks.length>1);assert.equal(chunks.join(''),source);
 for(const chunk of chunks){assert.ok(chunk.length<=12000);assert.ok(api.voiceUtf8Bytes(chunk)<=36000);assert.ok(!/[\uD800-\uDBFF]$/.test(chunk));}
 assert.equal(api.voiceUtf8Bytes('🦷'),4);
 const draft={...api.newVoiceDraft(1,8),segments:[{id:'long',uri:'file:///cache/long.m4a',ready:true}]};
 const appended=api.appendVoiceSegment(draft,'long','a'.repeat(19000));assert.equal(appended.transcript.length,19000);
 const full={...draft,transcript:'a'.repeat(72000)};
 assert.throws(()=>api.appendVoiceSegment(full,'long','b'),/72.000/);
 const cjk='漢'.repeat(72000),webDraft=new web.FinishDraft();assert.equal(api.voiceUtf8Bytes(cjk),216000);assert.equal(api.splitVoiceTranscript(cjk).join(''),cjk);webDraft.set(cjk);assert.deepEqual(api.splitVoiceTranscript(cjk),web.splitTranscript(cjk));assert.throws(()=>api.splitVoiceTranscript('ç'.repeat(72001)),/72.000/);
});

test('voice extraction checkpoint is scoped to account, patient, transcript, exam session and expiry',()=>{
 const api=require('../src/voiceSession.ts'),hash='a'.repeat(64),sessionId='11111111-1111-4111-8111-111111111111',otherSession='22222222-2222-4222-8222-222222222222';
 const checkpoint={version:1,userId:1,patientId:8,sessionId,transcriptHash:hash,cursor:2,revision:'b'.repeat(64),review:{fields:{}},updatedAt:100000},raw=JSON.stringify(checkpoint);
 assert.equal(api.newVoiceDraft(1,8,100000,sessionId).sessionId,sessionId);
 assert.deepEqual(api.parseVoiceExtractionCheckpoint(raw,1,8,hash,3,sessionId,100001),checkpoint);
 assert.equal(api.parseVoiceExtractionCheckpoint(raw,1,8,hash,3,otherSession,100001),null);
 assert.equal(api.parseVoiceExtractionCheckpoint(JSON.stringify({...checkpoint,sessionId:undefined}),1,8,hash,3,sessionId,100001),null);
 assert.equal(api.parseVoiceExtractionCheckpoint(raw,2,8,hash,3,sessionId,100001),null);
 assert.equal(api.parseVoiceExtractionCheckpoint(raw,1,9,hash,3,sessionId,100001),null);
 assert.equal(api.parseVoiceExtractionCheckpoint(raw,1,8,'c'.repeat(64),3,sessionId,100001),null);
 assert.equal(api.parseVoiceExtractionCheckpoint(raw,1,8,hash,3,sessionId,100000+86400001),null);
});

test('native extraction processes web-sized chunks sequentially and resumes after the last saved chunk',async()=>{
 const exports={},calls=[],revision='a'.repeat(64),code=ts.transpileModule(fs.readFileSync(require.resolve('../src/voiceApi.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
 const fakeFetch=async(url,init)=>{
  const body=JSON.parse(init.body);calls.push({url,body});
  const prior=body.context?.fields?.chief_complaint?.value||'';
  const value=prior?(prior+' | part'+calls.length):'part'+calls.length;
  const payload={ok:true,revision,review:{fields:{chief_complaint:{value,quote:'evidence '+calls.length}},teeth:[],communication:[{category:'PATIENT_RESPONSE',quote:'communication '+calls.length,observation:'observation '+calls.length,suggestion:'suggestion'}],decision_barriers:[{category:'COST',quote:'barrier '+calls.length,observation:'barrier observation'}],follow_up_questions:[{quote:'same quote',question:'same question',reason:'reason',priority:'CLARIFY_NOW',resolved:false}],uncertain:'uncertain '+calls.length,literature_topics:[],source_requests:[]}};
  return{status:200,ok:true,text:async()=>JSON.stringify(payload)};
 };
 vm.runInNewContext(code,{exports,fetch:fakeFetch,setTimeout,clearTimeout,AbortController,Error,require:n=>n==='./sessionExpiry'?{revalidateSession:async()=>{}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:n==='./voiceSession'?require('../src/voiceSession.ts'):{}});
 const transcript='a'.repeat(25000);let saved;
 await assert.rejects(exports.extractVoice('token',8,transcript,{onCheckpoint:async value=>{saved=value;if(value.cursor===1)throw Error('Synthetic interruption')}}),/Synthetic interruption/);
 assert.equal(calls.length,1);assert.equal(saved.cursor,1);saved.review.follow_up_questions[0].resolved=true;
 const result=await exports.extractVoice('token',8,transcript,{resume:saved,onCheckpoint:async value=>{saved=value}});
 assert.equal(calls.length,3);assert.equal(calls[1].body.context.fields.chief_complaint.value,'part1');
 assert.equal(result.review.fields.chief_complaint.value,'part1 | part2 | part3');assert.equal(saved.cursor,3);
 assert.equal(result.review.communication.length,3);assert.equal(result.review.decision_barriers.length,3);assert.equal(result.review.follow_up_questions.length,1);assert.equal(result.review.follow_up_questions[0].resolved,true);assert.equal(result.review.uncertainties.length,3);
});

test('native extraction refuses to merge chunks across a patient revision change',async()=>{
 const exports={},calls=[],first='a'.repeat(64),changed='b'.repeat(64),code=ts.transpileModule(fs.readFileSync(require.resolve('../src/voiceApi.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
 const fakeFetch=async(_url,init)=>{const body=JSON.parse(init.body);calls.push(body);const payload={ok:true,revision:calls.length===1?first:changed,review:{fields:{chief_complaint:{value:'Synthetic complaint '+calls.length,quote:'Synthetic evidence'}},teeth:[],communication:[],decision_barriers:[],follow_up_questions:[],literature_topics:[],source_requests:[]}};return{status:200,ok:true,text:async()=>JSON.stringify(payload)}};
 vm.runInNewContext(code,{exports,fetch:fakeFetch,setTimeout,clearTimeout,AbortController,Error,require:n=>n==='./sessionExpiry'?{revalidateSession:async()=>{}}:n==='./apiBase'?{currentApiBase:()=>'https://dentalai.tr/api/mobile/v1'}:n==='./voiceSession'?require('../src/voiceSession.ts'):{}});
 let checkpoint;await assert.rejects(exports.extractVoice('token',8,'a'.repeat(25000),{onCheckpoint:async value=>{checkpoint=value}}),/Hasta dosyası görüşme sırasında değişti/);
 assert.equal(calls.length,2);assert.equal(checkpoint.cursor,1);assert.equal(checkpoint.revision,first);
});

test('voice entry deletes a stale secure extraction checkpoint before retry after patient revision conflict',async()=>{
 const exports={},secure=new Map(),calls=[],native={StyleSheet:{create:x=>x},Alert:{alert(){}},Linking:{openURL:async()=>{}},...Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/VoiceExamEntry.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{usePreventRemove(){}}:n==='expo-secure-store'?{getItemAsync:async key=>secure.get(key)||null,setItemAsync:async(key,value)=>secure.set(key,value),deleteItemAsync:async key=>secure.delete(key)}:n==='expo-crypto'?{randomUUID:()=> 'checkpoint-id',CryptoDigestAlgorithm:{SHA256:'SHA-256'},digestStringAsync:async()=> 'a'.repeat(64)}:n.startsWith('./sessionRenderKey')?sessionRenderKeyExports:n==='./socialDraft'?require('../src/socialDraft.ts'):n==='./voiceSession'?require('../src/voiceSession.ts'):n==='./api'?{getPatient:async()=>({patient:{id:8,anonymous_id:'Synthetic patient'}})}:n==='./voiceApi'?{getVoiceHistory:async()=>({ok:true,revision:'b'.repeat(64),fields:{},notice:''}),extractVoice:async(...args)=>{calls.push(args);if(calls.length===1){await args[3].onCheckpoint({cursor:1,revision:'b'.repeat(64),review:{fields:{}}});throw Error('Hasta dosyası görüşme sırasında değişti.')}assert.equal(args[3].resume,undefined);return review},finalizeVoice:async()=>({revision:'a'.repeat(64),final:{source_fingerprint:'b'.repeat(64),review_status:{source_retryable:false},summary:'Synthetic final'}})}:n==='./voiceEvidencePresentation'?{voiceEvidencePresentation:()=>({label:'Evidence',quote:'',hasEvidence:false,edited:false,fromHistory:false,notice:'Evidence unavailable'})}:{default:n.slice(2)}});
 let tree;await renderer.act(async()=>tree=renderer.create(React.createElement(exports.default,{token:'A',userId:1,initialPatientId:8})));
 await renderer.act(async()=>{await settle()});
 assert.ok(tree.root.findByType('NativeVoiceRecorder'),'the supplied patient route skips the redundant selection step');
 await renderer.act(async()=>tree.root.findAllByType('Pressable').find(x=>x.props.accessibilityRole==='checkbox').props.onPress());
 const recorder=tree.root.findByType('NativeVoiceRecorder');
 await renderer.act(async()=>{recorder.props.onTranscript('Synthetic speech');recorder.props.onFinished('Synthetic speech');await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(calls.length,1);assert.ok(secure.has('dai.voice.extraction.1.8'));
 await renderer.act(async()=>button(tree,'Muayeneyi Bitir ve Metni Çözümle').props.onPress());
 assert.equal(calls.length,2);assert.equal(calls[1][3].resume,undefined);assert.equal(secure.has('dai.voice.extraction.1.8'),false);
 await renderer.act(async()=>tree.unmount());
});


test('native voice history is loaded privately, requires patient confirmation, and preserves conflicts',async()=>{
 const exports={},secure=new Map(),historyCalls=[],extractCalls=[],finalCalls=[];
 const native={StyleSheet:{create:x=>x},Alert:{alert(){}},Linking:{openURL:async()=>{}},...Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/VoiceExamEntry.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.runInNewContext(code,{exports,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{usePreventRemove(){}}:n==='expo-secure-store'?{getItemAsync:async key=>secure.get(key)||null,setItemAsync:async(key,value)=>secure.set(key,value),deleteItemAsync:async key=>secure.delete(key)}:n==='expo-crypto'?{randomUUID:()=> 'voice-history-checkpoint',CryptoDigestAlgorithm:{SHA256:'SHA-256'},digestStringAsync:async()=> 'a'.repeat(64)}:n.startsWith('./sessionRenderKey')?sessionRenderKeyExports:n==='./socialDraft'?require('../src/socialDraft.ts'):n==='./voiceSession'?require('../src/voiceSession.ts'):n==='./api'?{getPatient:async()=>({patient:{id:8,anonymous_id:'Synthetic patient',first_name:'Synthetic',last_name:'Patient'}})}:n==='./voiceApi'?{
  getVoiceHistory:async(token,patientId)=>{historyCalls.push({token,patientId});return{ok:true,revision:'b'.repeat(64),notice:'Önceki hekim onaylı kayıtlar; hastayla doğrulayın.',fields:{medical_history:{value:'Astım beyanı',quote:'',analysis_id:17},medications:{value:'Düzenli ilaç beyanı',quote:'',analysis_id:17}}}},
  extractVoice:async(token,patientId,transcript)=>{extractCalls.push({token,patientId,transcript});return{ok:true,revision:'c'.repeat(64),review:{fields:{medical_history:{value:'Bu görüşmede astım olmadığını söyledi',quote:'Güncel beyan'}},teeth:[],communication:[],decision_barriers:[],follow_up_questions:[],literature_topics:[],source_requests:[],uncertain:''}}},finalizeVoice:async(...args)=>{finalCalls.push(args);return{revision:'c'.repeat(64),final:{source_fingerprint:'d'.repeat(64),review_status:{source_retryable:false},summary:'Synthetic final'}}}
}:n==='./voiceEvidencePresentation'?{voiceEvidencePresentation:()=>({label:'Evidence',quote:'',hasEvidence:false,edited:false,fromHistory:false,notice:'Evidence unavailable'})}:{default:n.slice(2)}});
 let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(exports.default,{token:'A',userId:1,initialPatientId:8})));
 await renderer.act(async()=>{await settle()});
 assert.ok(tree.root.findByType('NativeVoiceRecorder'),'the supplied patient route skips the redundant selection step');
 await renderer.act(async()=>{button(tree,'Önceki kayıtları göster').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 // The read-only safety rozet fetches once on exam entry, the manual button once more.
 assert.deepEqual(historyCalls,[{token:'A',patientId:8},{token:'A',patientId:8}]);
 assert.ok(text(tree.toJSON()).includes('Astım beyanı'));
 const historyCheck=tree.root.findAllByType('Pressable').find(node=>node.props.accessibilityRole==='checkbox'&&text(node).includes('Bu bilgileri hastayla doğruladım.'));
 assert.ok(historyCheck);
 await renderer.act(async()=>historyCheck.props.onPress());
 await renderer.act(async()=>button(tree,'Doğruladığım bilgileri muayeneye ekle').props.onPress());
 let consentCheck=tree.root.findAllByType('Pressable').find(node=>node.props.accessibilityRole==='checkbox'&&text(node).includes('Hastayı bilgilendirdim.'));
 assert.ok(consentCheck);
 const recorder=tree.root.findByType('NativeVoiceRecorder');
 await renderer.act(async()=>consentCheck.props.onPress());
 assert.equal(tree.root.findByType('NativeVoiceRecorder').props.consent,true,'recording starts only after explicit consent');
 await renderer.act(async()=>tree.root.findByType('NativeVoiceRecorder').props.onBusyChanged(true));
 consentCheck=tree.root.findAllByType('Pressable').find(node=>node.props.accessibilityRole==='checkbox'&&text(node).includes('Hastayı bilgilendirdim.'));
 assert.equal(consentCheck.props.disabled,false,'consent remains withdrawable while native recording/ASR is busy');
 assert.equal(consentCheck.props.accessibilityState.disabled,false,'screen readers must expose the active consent control as enabled');
 await renderer.act(async()=>consentCheck.props.onPress());
 assert.equal(tree.root.findByType('NativeVoiceRecorder').props.consent,false);
 await renderer.act(async()=>tree.root.findByType('NativeVoiceRecorder').props.onFinished('Must not be processed after opt-out', '33333333-3333-4333-8333-333333333333'));
 assert.equal(extractCalls.length,0,'a stale finish callback cannot start extraction after consent withdrawal');
 consentCheck=tree.root.findAllByType('Pressable').find(node=>node.props.accessibilityRole==='checkbox'&&text(node).includes('Hastayı bilgilendirdim.'));
 await renderer.act(async()=>consentCheck.props.onPress());
 assert.equal(tree.root.findByType('NativeVoiceRecorder').props.consent,true);
 await renderer.act(async()=>tree.root.findByType('NativeVoiceRecorder').props.onBusyChanged(false));
 const activeRecorder=tree.root.findByType('NativeVoiceRecorder');
 await renderer.act(async()=>{activeRecorder.props.onTranscript('Güncel sentetik muayene metni');activeRecorder.props.onFinished('Güncel sentetik muayene metni');await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(extractCalls.length,1);assert.equal(finalCalls.length,1);assert.equal(finalCalls[0][2].conversation_text,'Güncel sentetik muayene metni');
 const rendered=text(tree.toJSON());
 assert.ok(rendered.includes('Düzenli ilaç beyanı'));
 assert.ok(rendered.includes('Bu görüşmede astım olmadığını söyledi'));
 assert.ok(rendered.includes('önceki kayıt'));
 assert.ok(rendered.includes('Önceki ve güncel beyanlar çelişiyorsa ayrıca gösterilir'));
 await renderer.act(async()=>tree.unmount());
});



test('app restart recovers a bounded interrupted private recording with its original request key',async()=>{
 const saved=JSON.stringify({version:1,userId:1,patientId:8,transcript:'Önceki konuşma',segments:[{id:'stable-interrupted-segment',uri:'file:///cache/interrupted.m4a',ready:false}],updatedAt:Date.now(),ended:false,audioStarted:true,elapsedMs:4200});
 const calls=[],transcripts=[],h=recorderUI({saved,transcribe:async(...args)=>{calls.push(args);return{transcript:'Kurtarılan bölüm',revision:'r'}}});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript:value=>transcripts.push(value),onFinished(){}})));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 assert.ok(button(tree,'Bekleyen sesleri yazıya çevir'));
 await renderer.act(async()=>button(tree,'Bekleyen sesleri yazıya çevir').props.onPress());
 assert.equal(calls.length,1);assert.equal(calls[0][3],'stable-interrupted-segment');
 assert.equal(transcripts.at(-1),'Önceki konuşma\nKurtarılan bölüm');
 assert.equal(JSON.parse(h.store.get('draft')).segments.length,0);
 await renderer.act(async()=>tree.unmount());
});

test('missing interrupted audio removes only its receipt and preserves earlier transcript',async()=>{
 const saved=JSON.stringify({version:1,userId:1,patientId:8,transcript:'Korunacak önceki metin',segments:[{id:'missing-segment',uri:'file:///cache/missing.m4a',ready:false}],updatedAt:Date.now(),ended:false,audioStarted:true,elapsedMs:1200});
 const h=recorderUI({saved,restoredFileInfo:{exists:false,size:0}}),transcripts=[];let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript:value=>transcripts.push(value),onFinished(){}})));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 assert.equal(JSON.parse(h.store.get('draft')).segments.length,0);
 assert.equal(JSON.parse(h.store.get('draft')).transcript,'Korunacak önceki metin');
 assert.equal(transcripts.at(-1),'Korunacak önceki metin');
 await renderer.act(async()=>tree.unmount());
});


test('a recorder that stopped before returning an error exposes safe finalization without a second stop',async()=>{
 const asr=[],h=recorderUI({stopFailures:1,stopFailureStopsRecorder:true,transcribe:async(...args)=>{asr.push(args);return{transcript:'Güvenli biçimde tamamlandı',revision:'r'}}});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 await renderer.act(async()=>button(tree,'Ⅱ  Duraklat').props.onPress());
 assert.ok(button(tree,'Yarım bölümü yazıya çevir'));
 await renderer.act(async()=>button(tree,'Yarım bölümü yazıya çevir').props.onPress());
 assert.equal(h.calls.filter(value=>value==='stop').length,1);
 assert.equal(asr.length,1);
 assert.equal(JSON.parse(h.store.get('draft')).segments.length,0);
 assert.ok(JSON.parse(h.store.get('draft')).transcript.includes('Güvenli biçimde tamamlandı'));
 await renderer.act(async()=>tree.unmount());
});

test('failed recorder stop keeps the same segment active until a later stop and ASR succeed',async()=>{
 const asr=[],h=recorderUI({stopFailures:1,transcribe:async(...args)=>{asr.push(args);return{transcript:'Durdurulduktan sonra yazıldı',revision:'r'}}});let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript(){},onFinished(){}})));
 await renderer.act(async()=>button(tree,'Mikrofonu başlat').props.onPress());
 await renderer.act(async()=>button(tree,'Ⅱ  Duraklat').props.onPress());
 assert.equal(h.calls.filter(value=>value==='stop').length,1);assert.ok(text(tree.toJSON()).includes('Synthetic stop failure'));
 await renderer.act(async()=>button(tree,'Ⅱ  Duraklat').props.onPress());
 assert.equal(h.calls.filter(value=>value==='stop').length,2);assert.equal(asr.length,1);
 assert.equal(JSON.parse(h.store.get('draft')).segments.length,0);
 assert.ok(JSON.parse(h.store.get('draft')).transcript.includes('Durdurulduktan sonra yazıldı'));
 await renderer.act(async()=>tree.unmount());
});

test('native voice recorder exposes the web session microphone, timer, meter and transcript preview',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativeVoiceRecorder.tsx'),'utf8');
 assert.match(source,/SESLİ MUAYENE/);
 assert.match(source,/Mikrofonu başlat/);
 assert.match(source,/Duraklat/);
 assert.match(source,/Muayeneyi bitir/);
 assert.match(source,/formatVoiceElapsed\(elapsedMs\)/);
 assert.match(source,/accessibilityRole="progressbar"/);
 assert.match(source,/WAVE_BARS\.map/);
 assert.match(source,/SON ALINAN KONUŞMA METNİ/);
 assert.match(source,/isMeteringEnabled:true/);
 assert.match(source,/voiceDeviceSignalLevel\(status\.metering\)/);
 assert.match(source,/\{view\.audioStarted&&<View style=\{\[s\.micCircle/,'the microphone focal point appears only after recording has started');
 assert.match(source,/\{recording&&<View accessibilityRole="progressbar"/,'the live level meter is shown only while recording');
 assert.match(source,/micCircle:\{width:76,height:76/,'the native microphone stays compact');
 assert.match(source,/controls:\{flexDirection:'column'/,'primary voice actions remain full-width and vertically ordered');
 assert.match(source,/button:\{width:'100%',minHeight:48/);
});

function deferred(){let resolve;const promise=new Promise(r=>{resolve=r});return{promise,resolve}}
test('late voice draft restore from a previous patient cannot overwrite the active owner-patient scope',async()=>{
 const oldRead=deferred(),now=Date.now();
 const oldDraft=JSON.stringify({version:1,userId:1,patientId:8,transcript:'OLD ACCOUNT TRANSCRIPT',segments:[],updatedAt:now,ended:false,audioStarted:true,elapsedMs:1000});
 const newDraft=JSON.stringify({version:1,userId:2,patientId:8,transcript:'NEW ACCOUNT TRANSCRIPT',segments:[],updatedAt:now,ended:false,audioStarted:true,elapsedMs:2000});
 const h=recorderUI({loadDraft:key=>key==='dai.voice.1.8'?oldRead.promise:Promise.resolve(newDraft)}),oldCalls=[],newCalls=[];
 let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(h.Component,{token:'A',userId:1,patientId:8,consent:true,value:'',onTranscript:v=>oldCalls.push(v),onFinished(){}})));
 await renderer.act(async()=>tree.update(React.createElement(h.Component,{token:'B',userId:2,patientId:8,consent:true,value:'',onTranscript:v=>newCalls.push(v),onFinished(){}})));
 await renderer.act(async()=>new Promise(resolve=>setImmediate(resolve)));
 assert.deepEqual(newCalls,['NEW ACCOUNT TRANSCRIPT']);
 await renderer.act(async()=>{oldRead.resolve(oldDraft);await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve))});
 assert.deepEqual(newCalls,['NEW ACCOUNT TRANSCRIPT']);
 assert.equal(oldCalls.length,0);
 assert.equal(JSON.parse(h.store.get('dai.voice.2.8')).transcript,'NEW ACCOUNT TRANSCRIPT');
 await renderer.act(async()=>tree.unmount());
});

test('native final-review failure preserves the extracted draft and retries without re-extraction',async()=>{
 const exports={},extractCalls=[],finalCalls=[],sessionId='33333333-3333-4333-8333-333333333333',secure=new Map();
 const native={StyleSheet:{create:x=>x},Alert:{alert(){}},Linking:{openURL:async()=>{}},...Object.fromEntries(['ActivityIndicator','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/VoiceExamEntry.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 let finalAttempt=0;
 vm.runInNewContext(code,{exports,Error,require:n=>n==='react'?{...React,default:React}:n==='react-native'?native:n==='@react-navigation/native'?{usePreventRemove(){}}:n==='expo-secure-store'?{getItemAsync:async key=>secure.get(key)||null,setItemAsync:async(key,value)=>secure.set(key,value),deleteItemAsync:async key=>secure.delete(key)}:n==='expo-crypto'?{randomUUID:()=>sessionId,CryptoDigestAlgorithm:{SHA256:'SHA-256'},digestStringAsync:async()=> 'a'.repeat(64)}:n.startsWith('./sessionRenderKey')?sessionRenderKeyExports:n==='./socialDraft'?require('../src/socialDraft.ts'):n==='./voiceSession'?require('../src/voiceSession.ts'):n==='./api'?{getPatient:async()=>({patient:{id:8,anonymous_id:'Synthetic patient'}})}:n==='./voiceApi'?{
  getVoiceHistory:async()=>({ok:true,revision:'b'.repeat(64),fields:{},notice:''}),
  extractVoice:async(...args)=>{extractCalls.push(args);await args[3].onCheckpoint({cursor:1,revision:'b'.repeat(64),review:{fields:{}}});return review},
  finalizeVoice:async(...args)=>{finalCalls.push(args);if(++finalAttempt===1)throw Error('Synthetic source timeout');return{revision:'a'.repeat(64),final:{source_fingerprint:'b'.repeat(64),review_status:{source_retryable:false},summary:'Recovered final'}}}
}:n==='./voiceEvidencePresentation'?{voiceEvidencePresentation:()=>({label:'Evidence',quote:'',hasEvidence:false,edited:false,fromHistory:false,notice:'Evidence unavailable'})}:{default:n.slice(2)}});
 let tree;
 await renderer.act(async()=>tree=renderer.create(React.createElement(exports.default,{token:'A',userId:1,initialPatientId:8})));
 await renderer.act(async()=>{await settle()});
 assert.ok(tree.root.findByType('NativeVoiceRecorder'),'the supplied patient route skips the redundant selection step');
 await renderer.act(async()=>tree.root.findAllByType('Pressable').find(x=>x.props.accessibilityRole==='checkbox').props.onPress());
 const recorder=tree.root.findByType('NativeVoiceRecorder');
 await renderer.act(async()=>{recorder.props.onSessionState({started:true,finished:true,sessionId});recorder.props.onTranscript('Retry transcript');recorder.props.onFinished('Retry transcript',sessionId);await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(extractCalls.length,1);
 assert.equal(finalCalls.length,1);
 assert.ok(text(tree.toJSON()).includes('Synthetic source timeout'));
 await renderer.act(async()=>{button(tree,'Klinik değerlendirmeyi yeniden çalıştır').props.onPress();await new Promise(resolve=>setImmediate(resolve))});
 assert.equal(extractCalls.length,1,'retry must not repeat completed extraction chunks');
 assert.equal(finalCalls.length,2);
 assert.equal(finalCalls[0][2].conversation_text,'Retry transcript');
 assert.equal(finalCalls[1][2].conversation_text,'Retry transcript');
 assert.equal(JSON.stringify(finalCalls[0][2]),JSON.stringify(finalCalls[1][2]));
 assert.ok(text(tree.toJSON()).includes('Recovered final'));
 await renderer.act(async()=>tree.unmount());
});
