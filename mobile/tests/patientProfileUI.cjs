const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),React=require('react'),renderer=require('react-test-renderer');
const sessionRenderKeyExports=require('./helpers/sessionRenderKeyModule.cjs');
const useSessionRenderKeyExports=require('./helpers/useSessionRenderKeyModule.cjs');
global.IS_REACT_ACT_ENVIRONMENT=true;
// Evaluate transpiled CommonJS in THIS realm instead of a fresh vm context:
// arrays/objects the modules return then share prototypes with the test's
// assert.deepStrictEqual comparisons (cross-realm values fail strict deep
// equality), while require stubs and exported bindings still work exactly
// as before. No assertion or stub shape is changed here.
const loadModuleRealm=(code,exports,require=()=>{throw Error('unexpected require')})=>{vm.runInThisContext('(function(exports,require,module,__filename,__dirname){'+code+'\n})',{filename:'synthetic-module.js'})(exports,require,{exports},'synthetic-module.js','.')};
const presentationExports={};
const presentationCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/patientProfilePresentation.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
loadModuleRealm(presentationCode,presentationExports);
const deleteIntentExports={};
const deleteIntentCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/patientDeleteIntent.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
loadModuleRealm(deleteIntentCode,deleteIntentExports);
const patientTreatmentExports={};
const patientTreatmentCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/patientTreatmentPresentation.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
loadModuleRealm(patientTreatmentCode,patientTreatmentExports);
const historyExpansionExports={};
const historyExpansionCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/patientTreatmentHistoryExpansion.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
loadModuleRealm(historyExpansionCode,historyExpansionExports);
function component(api,file='NativePatientProfile',storage=new Map()){
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/'+file+'.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 const intentExports={};
 const intentCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/treatmentMutation.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
 loadModuleRealm(intentCode,intentExports);
 const secure={getItemAsync:async key=>storage.has(key)?storage.get(key):null,setItemAsync:async(key,value)=>storage.set(key,value),deleteItemAsync:async key=>storage.delete(key)};
 let sequence=0;const focusState={current:true};
 const alertCalls=[];
 // V70: profil Randevu/AI'ı useNavigation ile kendi içinde çözer; test,
 // navigate çağrılarını bu stub üzerinden doğrular.
 const navigateCalls=[];
 const navStub={navigate:(...args)=>navigateCalls.push(args)};
 const native={StyleSheet:{create:s=>s},AppState:{addEventListener:()=>({remove(){}})},Platform:{OS:'android'},Alert:{alert:(title,message,buttons)=>alertCalls.push({title,message,buttons})},...Object.fromEntries(['Modal','ActivityIndicator','KeyboardAvoidingView','Pressable','RefreshControl','ScrollView','Text','TextInput','View'].map(s=>[s,s])),ScrollView:props=>React.createElement('ScrollView',props,props.refreshControl,props.children)},exports={};
 const endpoints={getPatient:async()=>patient(8),getPatientTreatments:async()=>({items:[],next_cursor:null}),createTreatment:async()=>({ok:true,treatment_id:7,edit_revision:'d'.repeat(64),replayed:false}),updateTreatment:async()=>({ok:true,treatment_id:7,edit_revision:'d'.repeat(64),replayed:false}),...api};
 loadModuleRealm(code,exports,name=>name==='react'?{...React,default:React}:name==='react-native'?native:name==='@react-navigation/native'?{useIsFocused:()=>focusState.current,useNavigation:()=>navStub}:name==='./api'?endpoints:name==='./clinicalDate'?{clinicalDate:(y,m,d)=>`${y}-${String(m+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`,parseClinicalDate:value=>/^\d{4}-\d{2}-\d{2}$/.test(value)}:name==='./realtime'?{useRealtime:()=>({lastEvent:null})}:name==='expo-secure-store'?secure:name==='expo-crypto'?{randomUUID:()=>`synthetic-treatment-request-${String(++sequence).padStart(8,'0')}`}:name==='./socialDraft'?{chunkedDraftStore:raw=>raw}:name==='./treatmentMutation'?intentExports:name==='./patientDeleteIntent'?deleteIntentExports:name==='./patientTreatmentPresentation'?patientTreatmentExports:name==='./patientTreatmentHistoryExpansion'?historyExpansionExports:name==='./patientProfilePresentation'?presentationExports:name==='./useSessionRenderKey'?useSessionRenderKeyExports:name==='./sessionRenderKey'?sessionRenderKeyExports:{default:'Child'});
 const Original=exports.default;
 const Wrapped=props=>React.createElement(Original,{userId:1,...props});
 Wrapped.storage=storage;
 Wrapped.alertCalls=alertCalls;
 Wrapped.navigateCalls=navigateCalls;
 Wrapped.focusState=focusState;
 return Wrapped;
}
const actions=Object.fromEntries(['chart','analysis','appointment','expert','analysisResult','deleted'].map(k=>[k,()=>{}]));
const patient=id=>({patient:{id,first_name:'Synthetic'+id,last_name:'Test',anonymous_id:'SYN-'+id,chief_complaint:'Complaint',age:0},edit_revision:'a'.repeat(64),teeth:[],surfaces:[],treatments:[{id:1,treatment_name:'Root canal',material:'Synthetic material',result:'Synthetic result',doctor_note:'Synthetic note',edit_revision:'c'.repeat(64),created_at:'2026-11-18T10:00:00'}],media:[]});
const pagedPatient=(id,cursor)=>{const value=patient(id);value.treatments=[{id:1,treatment_name:'Root canal',edit_revision:'c'.repeat(64),created_at:'2026-11-18T10:00:00'},{id:2,treatment_name:'Second treatment',edit_revision:'d'.repeat(64),created_at:'2026-11-17T10:00:00'},{id:3,treatment_name:'Third treatment',edit_revision:'e'.repeat(64),created_at:'2026-11-16T10:00:00'}];value.treatments_next_cursor=cursor;return value};
const text=node=>typeof node==='string'?node:Array.isArray(node)?node.map(text).join(''):node?.children?node.children.map(text).join(''):'';
test('patient profile cache and async ownership use an opaque session key, not the bearer token',()=>{
 const source=fs.readFileSync(require.resolve('../src/NativePatientProfile.tsx'),'utf8');
 assert.match(source,/import useSessionRenderKey from ['"]\.\/useSessionRenderKey['"]/);
 assert.match(source,/const scope=useSessionRenderKey\(`\$\{userId\}:\$\{token\}:\$\{patientId\}`\);/);
 assert.match(source,/const profileRenderKey=scope;/);
 assert.doesNotMatch(source,/profileRenderIdentity/);
 assert.doesNotMatch(source,/const scope=`\$\{userId\}:\$\{token\}:\$\{patientId\}`/);
});
test('presentation model preserves zero age, safe identity fallbacks, and web action order',()=>{
 assert.equal(presentationExports.patientProfileName(' Ada ',' Kaya '),'Ada Kaya');
 assert.equal(presentationExports.patientProfileName(null,'  '),'İsimsiz Hasta');
 assert.equal(presentationExports.patientProfileInitials('Ada','Kaya'),'AK');
 assert.equal(presentationExports.patientProfileInitials(null,null),'H');
 assert.equal(presentationExports.patientProfileAgeLabel(0),'0 yaş');
 assert.equal(presentationExports.patientProfileAgeLabel(null),'Hasta kaydı');
 assert.deepEqual(presentationExports.patientProfileQuickActions().map(item=>item.key),['chart','analysis','appointment','treatment']);
});
test('three-way profile merge adopts unrelated server edits and reports same-field conflicts',()=>{
 const base={first_name:'Ada',last_name:'Kaya',phone:'05551112222',birth_date:'2000-01-01',tc_kimlik_no:'',address:'Ankara',chief_complaint:'Ağrı'};
 const draft={...base,first_name:'Cihan',chief_complaint:'Şişlik'};
 const latest={...base,last_name:'Yılmaz',phone:'05559998877',chief_complaint:'Kırık'};
 const merged=presentationExports.patientProfileMergeEditConflict(base,draft,latest);
 assert.equal(merged.values.first_name,'Cihan','local-only edits must remain in the draft');
 assert.equal(merged.values.last_name,'Yılmaz','remote-only edits must be adopted');
 assert.equal(merged.values.phone,'05559998877','unmodified local phone must not overwrite the remote phone');
 assert.equal(merged.values.address,'Ankara');
 assert.deepEqual(merged.conflicts.map(item=>item.field),['chief_complaint']);
 assert.equal(merged.conflicts[0].draftValue,'Şişlik');
 assert.equal(merged.conflicts[0].currentValue,'Kırık');
});

test('patient profile quick-action tiles are accessible; Randevu/AI navigate from the profile itself (V70)',async()=>{
 const calls=[];
 const routed={...actions,chart:()=>calls.push('chart')};
 const Profile=component({getPatient:async()=>patient(8)});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions:routed}))});
 const expected=['Diş Şeması','AI Analiz','Randevu','Tedavi'];
 const tiles=tree.root.findAllByType('Pressable').filter(node=>expected.includes(node.props.accessibilityLabel));
 assert.deepEqual(tiles.map(node=>node.props.accessibilityLabel),expected,'quick actions must preserve the web patient-detail order');
 for(const tile of tiles){
  assert.equal(tile.props.accessibilityRole,'button');
  assert.ok(tile.props.accessibilityHint);
  assert.equal(tile.props.disabled,false);
  const styles=Array.isArray(tile.props.style)?tile.props.style.flat(Infinity):[tile.props.style];
  assert.ok(styles.some(style=>style&&style.minHeight>=44),'every action tile must retain a 44pt touch target');
 }
 // V70: Randevu ve AI profilin içinde useNavigation ile çözülür. Hasta
 // profili PatientsEntry (tek ebeveyn) yolundan açıldığında App.tsx'in
 // 2 seviyeli root() tanımsız kalıyor ve düğmeler sessizce çalışmıyordu;
 // navigate eylemi kök stack'e kadar yukarı taşınır.
 await renderer.act(async()=>tiles[1].props.onPress());
 assert.deepEqual(Profile.navigateCalls.at(-1),['AppTabs',{screen:'AI',params:{patientId:8}}],'AI: AppTabs/AI patientId ile açılır');
 await renderer.act(async()=>tiles[2].props.onPress());
 assert.deepEqual(Profile.navigateCalls.at(-1),['Program',{patientId:8}],'Randevu: root stack Program patientId ile randevu formunu açar');
 // Diş Şeması App.tsx'in actions'ından yönlendirilmeye devam eder (kendisi zaten güvenli).
 await renderer.act(async()=>tiles[0].props.onPress());
 assert.deepEqual(calls,['chart'],'chart actions.chart ile çalışmaya devam eder');
 await renderer.act(async()=>tiles[3].props.onPress());
 assert.ok(text(tree.toJSON()).includes('Yeni tedavi kaydı'),'treatment tile must open the existing treatment editor');
 await renderer.act(async()=>tree.unmount());
});
test('mobile patient profile matches the web four-column action palette and compact hero',async()=>{
 const Profile=component({getPatient:async()=>patient(8)});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 const flatten=value=>Array.isArray(value)?value.flatMap(flatten):value&&typeof value==='object'?[value]:[];
 const labels=['Diş Şeması','AI Analiz','Randevu','Tedavi'];
 const colors=['#1769F5','#8B39E8','#FF4F60','#08B978'];
 const tiles=tree.root.findAllByType('Pressable').filter(node=>labels.includes(node.props.accessibilityLabel));
 assert.deepEqual(tiles.map(node=>node.props.accessibilityLabel),labels);
 for(let i=0;i<tiles.length;i++){
  const slot=flatten(tiles[i].parent.props.style);
  const tile=flatten(tiles[i].props.style);
  assert.ok(slot.some(style=>style.width==='25%'),'web mobile profile uses four equal quick-action columns');
  assert.ok(tile.some(style=>style.minHeight===70&&style.flexDirection==='column'),'quick actions use the compact 70pt stacked tile');
  assert.ok(tile.some(style=>style.backgroundColor===colors[i]),'quick action colors follow the web blue/purple/red/green order');
  assert.ok(!text(tiles[i]).includes(presentationExports.patientProfileQuickActions()[i].description),'native tiles do not add the web-absent description text');
 }
 const avatar=tree.root.findAllByType('View').find(node=>flatten(node.props.style).some(style=>style.width===50&&style.height===50&&style.borderRadius===25));
 assert.ok(avatar,'the mobile hero uses the web 50pt circular avatar');
 const chips=tree.root.findAllByType('View').filter(node=>flatten(node.props.style).some(style=>style.borderRadius===999&&style.backgroundColor==='#F8FAFC'));
 assert.ok(chips.length>=3,'age, phone and patient number render as separate metadata pills');
 const content=text(tree.toJSON());
 assert.ok(content.includes('0 yaş'));
 assert.ok(content.includes('SYN-8'));
 await renderer.act(async()=>tree.unmount());
});

test('profile identity displays an unnamed fallback and does not hide age zero',async()=>{
 const base=patient(10);base.patient.first_name=null;base.patient.last_name=null;
 const Profile=component({getPatient:async()=>base});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:10,actions}))});
 const content=text(tree.toJSON());
 assert.ok(content.includes('İsimsiz Hasta'));
 assert.ok(content.includes('0 yaş'));
 await renderer.act(async()=>tree.unmount());
});
test('profile follows web section order, expands patient info, and preserves complete treatment details',async()=>{
 const Profile=component({getPatient:async()=>patient(8)});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 const content=text(tree.toJSON());
 assert.ok(content.includes('Synthetic8'));assert.ok(content.includes('Hasta Bilgileri'));assert.ok(content.includes('Tedavi Geçmişi'));
 const children=tree.root.findAllByType('Child');
 const mediaIndex=children.findIndex(node=>node.props.patientId===8&&typeof node.props.onAnalysis==='function');
 const historyIndex=children.findIndex(node=>node.props.patientId===8&&typeof node.props.onOpenAnalysis==='function');
 assert.ok(mediaIndex>=0,'web patient profile clinical-media section must be mounted natively');
 assert.ok(historyIndex>mediaIndex,'native profile must keep clinical media before analysis history like web');
 for(const value of ['Synthetic material','Synthetic result','Synthetic note'])assert.ok(content.includes(value));
 assert.equal(tree.root.findAllByType('TextInput').length,0,'patient information starts collapsed like web');
 const toggle=tree.root.findAllByType('Pressable').find(n=>n.props.accessibilityState?.expanded===false);
 await renderer.act(async()=>toggle.props.onPress());
 assert.ok(tree.root.findAllByType('TextInput').some(n=>n.props.accessibilityLabel==='Adres'));
 await renderer.act(async()=>tree.unmount());
});
test('same patient id cannot accept a late profile response from the previous account',async()=>{
 let resolveOld;
 const Profile=component({getPatient:async(token,id)=>token==='old-token'?new Promise(resolve=>{resolveOld=resolve}):{...patient(id),patient:{...patient(id).patient,first_name:'New account'}}});
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'old-token',userId:1,patientId:8,actions}));await Promise.resolve()});
 assert.equal(typeof resolveOld,'function','the previous account request must be pending');
 await renderer.act(async()=>{tree.update(React.createElement(Profile,{token:'new-token',userId:2,patientId:8,actions}));await Promise.resolve()});
 assert.ok(text(tree.toJSON()).includes('New account'),'the current account profile must load for the same patient id');
 const stale=patient(8);stale.patient.first_name='Old account';
 await renderer.act(async()=>{resolveOld(stale);await new Promise(resolve=>setImmediate(resolve))});
 assert.ok(text(tree.toJSON()).includes('New account'));
 assert.ok(!text(tree.toJSON()).includes('Old account'),'late previous-account data must not overwrite the current profile');
 await renderer.act(async()=>tree.unmount());
});
test('account switch invalidates the previous patient edit snapshot before a new profile resolves',async()=>{
 let resolve;const Profile=component({getPatient:async(token,id)=>id===8?patient(8):new Promise(r=>{resolve=r})});let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 const oldName=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>oldName.props.onChangeText('Old account draft'));
 await renderer.act(async()=>tree.update(React.createElement(Profile,{token:'two',userId:2,patientId:9,actions})));
 assert.ok(!text(tree.toJSON()).includes('Synthetic8'));
 const next={...patient(9),edit_revision:'d'.repeat(64)};
 await renderer.act(async()=>{resolve(next)});
 assert.ok(text(tree.toJSON()).includes('Synthetic9'));
 assert.ok(!text(tree.toJSON()).includes('Old account draft'),'a new account must never inherit the previous patient edit snapshot');
 await renderer.act(async()=>tree.unmount());
});

test('patient switch releases a pending mutation lock without leaking old account state',async()=>{
 let rejectOld;const calls=[];
 const Profile=component({
  getPatient:async(_token,id)=>patient(id),
  editPatient:async(token,id)=>{calls.push([token,id]);if(id===8)await new Promise((_resolve,reject)=>{rejectOld=reject})}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 let oldSave;
 await renderer.act(async()=>{const save=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Değişiklikleri Kaydet')));assert.ok(save);oldSave=save.props.onPress()});
 assert.deepEqual(calls,[['one',8]]);
 await renderer.act(async()=>{tree.update(React.createElement(Profile,{token:'two',patientId:9,actions}))});
 await press('Hasta Bilgileri');
 await press('Değişiklikleri Kaydet');
 assert.deepEqual(calls,[['one',8],['two',9]],'new patient must not inherit prior pending mutation lock');
 await renderer.act(async()=>{rejectOld(new Error('Old account failed'));await oldSave});
 assert.ok(text(tree.toJSON()).includes('Synthetic9'));
 assert.ok(!text(tree.toJSON()).includes('Old account failed'),'stale failure must not leak into the new patient');
 await renderer.act(async()=>tree.unmount());
});

test('definitive validation errors keep patient editing available for correction',async()=>{
 let calls=0;const Profile=component({getPatient:async()=>patient(8),editPatient:async()=>{calls++;if(calls===1)throw Object.assign(new Error('Geçersiz alan'),{status:422})}});let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');await press('Değişiklikleri Kaydet');
 assert.ok(text(tree.toJSON()).includes('Bilgileri düzeltip yeniden deneyin.'));
 const input=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');assert.ok(input.props.editable,'422 must not freeze the form');
 await press('Değişiklikleri Kaydet');assert.equal(calls,2,'corrected submission must be allowed');
 await renderer.act(async()=>tree.unmount());
});

test('ambiguous server failure prevents duplicate patient submission until reviewed',async()=>{
 let calls=0;const Profile=component({getPatient:async()=>patient(8),editPatient:async()=>{calls++;throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503})}});let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');await press('Değişiklikleri Kaydet');
 assert.ok(text(tree.toJSON()).includes('Tekrar göndermeden önce profili yenileyip kaydı kontrol edin.'));
 await press('Değişiklikleri Kaydet');assert.equal(calls,1,'uncertain server write must not be repeated automatically');
 await renderer.act(async()=>tree.unmount());
});

test('treatment validation 422 does not trap the clinician in uncertain state',async()=>{
 let calls=0;const Profile=component({getPatient:async()=>patient(8),createTreatment:async()=>{calls++;if(calls===1)throw Object.assign(new Error('Geçersiz tedavi'),{status:422})}});let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Yeni Tedavi');
 const input=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Tedavi adı *');assert.ok(input);
 await renderer.act(async()=>input.props.onChangeText('Synthetic treatment'));
 await press('Tedaviyi Kaydet');
 assert.ok(text(tree.toJSON()).includes('Bilgileri düzeltip yeniden deneyin.'));
 await press('Tedaviyi Kaydet');assert.equal(calls,2);
 await renderer.act(async()=>tree.unmount());
});

test('uncertain treatment creation survives remount and reuses the exact secure request key',async()=>{
 const storage=new Map(),calls=[];let first=true;
 const make=()=>component({
  getPatient:async()=>patient(8),
  createTreatment:async(_token,_id,payload,requestKey)=>{
   calls.push({payload,requestKey,stored:storage.has('dai.treatment.1.8')});
   if(first){first=false;throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503})}
   return {ok:true,treatment_id:9,edit_revision:'d'.repeat(64),replayed:true};
  }
 },'NativePatientProfile',storage);
 const press=async(tree,label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 let tree,Profile=make();
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press(tree,'Yeni Tedavi');
 const input=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Tedavi adı *');assert.ok(input);
 await renderer.act(async()=>input.props.onChangeText('Synthetic treatment'));
 await press(tree,'Tedaviyi Kaydet');
 assert.ok(storage.has('dai.treatment.1.8'),'intent must be encrypted and persisted before network mutation');
 assert.ok(calls[0].stored,'server request must never precede durable intent storage');
 assert.ok(text(tree.toJSON()).includes('Aynı işlem anahtarı güvenli taslakta korundu'));
 await renderer.act(async()=>tree.unmount());

 Profile=make();
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 assert.ok(text(tree.toJSON()).includes('Bekleyen Tedaviyi Doğrula'));
 await press(tree,'Bekleyen Tedaviyi Doğrula');
 assert.equal(calls.length,2);
 assert.equal(calls[0].requestKey,calls[1].requestKey,'restart must reuse the original request key');
 assert.ok(calls[1].stored);
 assert.ok(!storage.has('dai.treatment.1.8'),'confirmed receipt clears the secure intent');
 await renderer.act(async()=>tree.unmount());
});

test('stale patient revision merges drafts and requires an explicit choice for same-field conflicts',async()=>{
 let reads=0;const writes=[];
 const initial=patient(8);
 const latest={...patient(8),edit_revision:'b'.repeat(64),patient:{...patient(8).patient,first_name:'Latest',phone:'05559998877'}};
 const saved={...latest,edit_revision:'c'.repeat(64),patient:{...latest.patient,first_name:'Draft'}};
 const Profile=component({
  getPatient:async()=>{reads++;return reads===1?initial:reads===2?latest:saved},
  editPatient:async(_token,_id,payload)=>{writes.push(payload);if(writes.length===1)throw Object.assign(new Error('Hasta bilgileri başka bir oturumda güncellendi.'),{status:409});return {ok:true,patient:saved.patient,edit_revision:saved.edit_revision}}
 });
 let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 const first=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>first.props.onChangeText('Draft'));
 await press('Değişiklikleri Kaydet');
 assert.equal(writes[0].expected_revision,'a'.repeat(64));
 assert.ok(text(tree.toJSON()).includes('Güncel kayıtla taslağı birleştir'));
 await press('Güncel kayıtla taslağı birleştir');
 let name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 assert.equal(name.props.value,'Draft','the local draft must not be discarded');
 assert.ok(text(tree.toJSON()).includes('Taslağınız: Draft'));
 assert.ok(text(tree.toJSON()).includes('Güncel kayıt: Latest'));
 const save=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Değişiklikleri Kaydet')));
 assert.equal(save.props.disabled,true,'same-field conflicts must block saving');
 await press('Taslağımı koru');
 name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 assert.equal(name.props.value,'Draft');
 assert.ok(!text(tree.toJSON()).includes('Eşzamanlı alan değişiklikleri'));
 await press('Değişiklikleri Kaydet');
 assert.equal(writes[1].expected_revision,'b'.repeat(64),'retry must use the refreshed revision');
 assert.equal(writes[1].first_name,'Draft');
 assert.equal(writes[1].phone,'05559998877','unmodified fields must keep the concurrent server update');
 assert.ok(reads>=3,'successful save must reload the authoritative profile');
 await renderer.act(async()=>tree.unmount());
});

test('realtime refresh during an open patient draft does not silently advance its edit revision',async()=>{
 let reads=0;const writes=[];
 const initial=patient(8);initial.patient.phone='05551112222';initial.patient.address='Ankara';
 const latest={...patient(8),edit_revision:'b'.repeat(64),patient:{...initial.patient,phone:'05559998877',address:'İzmir'}};
 const saved={...latest,edit_revision:'c'.repeat(64),patient:{...latest.patient,first_name:'Local draft'}};
 const Profile=component({
  getPatient:async()=>{reads++;return reads===1?initial:reads<4?latest:saved},
  editPatient:async(_token,_id,payload)=>{writes.push(payload);return {ok:true,patient:saved.patient,edit_revision:saved.edit_revision}}
 });
 let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 const name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>name.props.onChangeText('Local draft'));
 const refresh=tree.root.findByType('RefreshControl');
 await renderer.act(async()=>refresh.props.onRefresh());
 assert.ok(text(tree.toJSON()).includes('Güncel kayıtla taslağı birleştir'));
 assert.equal(tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad').props.value,'Local draft');
 await press('Güncel kayıtla taslağı birleştir');
 assert.equal(tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad').props.value,'Local draft');
 assert.equal(tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Telefon').props.value,'05559998877');
 await press('Değişiklikleri Kaydet');
 assert.equal(writes[0].expected_revision,'b'.repeat(64));
 assert.equal(writes[0].phone,'05559998877');
 assert.equal(writes[0].address,'İzmir');
 await renderer.act(async()=>tree.unmount());
});


test('secure intent cleanup failure blocks subsequent treatment writes',async()=>{
 const storage=new Map();storage.delete=()=>{throw new Error('synthetic keychain failure')};
 let calls=0;const Profile=component({getPatient:async()=>patient(8),createTreatment:async()=>{calls++;throw Object.assign(new Error('Validation rejected'),{status:422})}},'NativePatientProfile',storage);let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Yeni Tedavi');
 const input=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Tedavi adı *');assert.ok(input);
 await renderer.act(async()=>input.props.onChangeText('Synthetic treatment'));
 await press('Tedaviyi Kaydet');
 assert.ok(storage.has('dai.treatment.1.8'));
 assert.ok(text(tree.toJSON()).includes('güvenli taslak temizlenemedi'));
 await press('Bekleyen Tedaviyi Doğrula');
 assert.equal(calls,1,'a blocked secure draft must not produce another server mutation');
 await renderer.act(async()=>tree.unmount());
});

test('patient profile edit validation matches the web form and mobile API contract',()=>{
 const validate=presentationExports.patientProfileEditError;
 assert.equal(validate({first_name:' Ada ',last_name:' Kaya ',phone:''}),null);
 assert.equal(validate({first_name:'Ada',last_name:'Kaya',phone:'05123456789'}),null);
 assert.equal(validate({first_name:' ',last_name:'Kaya',phone:''}),'Ad ve soyad zorunludur.');
 for(const phone of ['5','0512345678','04123456789','05abcdefgh','051234567890']){
  assert.equal(validate({first_name:'Ada',last_name:'Kaya',phone}),'Telefon numarası 05 ile başlamalı ve toplam 11 rakam olmalıdır.');
 }
 assert.equal(validate({first_name:'Ada',last_name:'Kaya',phone:'   '}),null);
});

test('invalid native patient phone is blocked before mutation and valid Turkish mobile number saves',async()=>{
 const writes=[];
 const Profile=component({
  getPatient:async()=>patient(8),
  editPatient:async(_token,_id,payload)=>{writes.push(payload);return {ok:true,patient:patient(8).patient,edit_revision:'b'.repeat(64)}}
 });
 let tree;
 const press=async(label)=>{
  const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));
  assert.ok(item,'missing '+label);
  await renderer.act(async()=>item.props.onPress());
 };
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 let phone=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Telefon');
 assert.ok(phone);
 assert.equal(phone.props.maxLength,11,'native phone field must mirror the web form length');
 await renderer.act(async()=>phone.props.onChangeText('0512345678'));
 await press('Değişiklikleri Kaydet');
 assert.equal(writes.length,0,'invalid phone must not reach the mobile API');
 assert.ok(text(tree.toJSON()).includes('Telefon numarası 05 ile başlamalı'));
 phone=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Telefon');
 await renderer.act(async()=>phone.props.onChangeText('05123456789'));
 await press('Değişiklikleri Kaydet');
 assert.equal(writes.length,1);
 assert.equal(writes[0].phone,'05123456789');
 assert.equal(writes[0].expected_revision,'a'.repeat(64));
 await renderer.act(async()=>tree.unmount());
});

test('patient edit reconciliation compares every web-editable field after trim/null normalization',()=>{
 const matches=presentationExports.patientProfileEditMatches;
 const draft={first_name:' Ada ',last_name:' Kaya ',phone:' 05123456789 ',birth_date:'2000-02-29',tc_kimlik_no:' 12345678901 ',address:' Ankara ',chief_complaint:' Ağrı '};
 const current={first_name:'Ada',last_name:'Kaya',phone:'05123456789',birth_date:'2000-02-29',tc_kimlik_no:'12345678901',address:'Ankara',chief_complaint:'Ağrı'};
 assert.equal(matches(draft,current),true);
 assert.equal(matches({...draft,address:'İzmir'},current),false,'address must participate in reconciliation');
 assert.equal(matches({...draft,chief_complaint:'Başka şikâyet'},current),false,'chief complaint must participate in reconciliation');
 assert.equal(matches({...draft,birth_date:'2000-02-28'},current),false,'birth date must participate in reconciliation');
});

test('patient deletion gate requires all profile and treatment intents to be known and settled',()=>{
 const can=presentationExports.patientProfileCanDeletePatient;
 const ready={busy:false,uncertain:false,profileEditReady:true,treatmentIntentReady:true,treatmentIntentBlocked:false,hasPendingTreatment:false,deleteIntentReady:true,deleteIntentBlocked:false,hasPendingDelete:false};
 assert.equal(can(ready),true);
 for(const patch of [
  {busy:true},{uncertain:true},{profileEditReady:false},{treatmentIntentReady:false},
  {treatmentIntentBlocked:true},{hasPendingTreatment:true},
   {deleteIntentReady:false},{deleteIntentBlocked:true},{hasPendingDelete:true}
 ]) assert.equal(can({...ready,...patch}),false,JSON.stringify(patch));
});

test('pending or unreadable secure treatment intent disables patient deletion',async()=>{
 const pending={userId:1,patientId:8,operation:'CREATE',treatmentId:null,requestKey:'synthetic-treatment-request-0001',expectedRevision:null,payload:{treatment_name:'Synthetic treatment',tooth_number:'',treatment_date:'',material:'',doctor_note:'',result:''}};
 for(const raw of [JSON.stringify(pending),'not-json']){
  const storage=new Map([['dai.treatment.1.8',raw]]);
  const Profile=component({getPatient:async()=>patient(8)},'NativePatientProfile',storage);let tree;
  await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
  const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
  await renderer.act(async()=>info.props.onPress());
  const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
  assert.ok(remove,'web-equivalent patient delete action remains visible');
  assert.equal(remove.props.disabled,true,'unresolved or unreadable clinical intent must fail closed');
  const newTreatment=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Yeni Tedavi')));
  assert.equal(newTreatment.props.disabled,true,'new clinical mutations must wait for secure intent recovery');
  assert.ok(text(tree.toJSON()).includes('güvenli durum kontrolü tamamlanana kadar devre dışıdır'));
  await renderer.act(async()=>tree.unmount());
 }
});

test('ambiguous patient edit stays locked until a successful server read reconciles the draft',async()=>{
 let reads=0;
 const saved={...patient(8),patient:{...patient(8).patient,first_name:'Saved'},edit_revision:'b'.repeat(64)};
 const Profile=component({
  getPatient:async()=>reads++===0?patient(8):saved,
  editPatient:async()=>{throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503})}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 const name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>name.props.onChangeText('Saved'));
 await press('Değişiklikleri Kaydet');
 assert.ok(text(tree.toJSON()).includes('Sunucu yanıtı belirsiz'));
 assert.ok(text(tree.toJSON()).includes('Sunucudaki profil kaydını karşılaştır'));
 let remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,true,'an ambiguous profile write blocks deletion');
 await press('Sunucudaki profil kaydını karşılaştır');
 assert.ok(text(tree.toJSON()).includes('Hasta bilgileri sunucuda doğrulandı'));
 assert.ok(!text(tree.toJSON()).includes('Sunucudaki profil kaydını karşılaştır'));
 await press('Hasta Bilgileri');
 remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,false,'a successful read that matches every field resolves the uncertain write');
 await renderer.act(async()=>tree.unmount());
});

test('uncertain patient edit reconciliation merges remote-only fields before retry',async()=>{
 let reads=0;const writes=[];
 const initial=patient(8);initial.patient.phone='05551112222';initial.patient.address='Ankara';
 const latest={...patient(8),edit_revision:'b'.repeat(64),patient:{...initial.patient,phone:'05559998877',address:'İzmir'}};
 const saved={...latest,edit_revision:'c'.repeat(64),patient:{...latest.patient,first_name:'Local draft'}};
 const Profile=component({
  getPatient:async()=>{reads++;return reads===1?initial:reads===2?latest:saved},
  editPatient:async(_token,_id,payload)=>{writes.push(payload);if(writes.length===1)throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503});return {ok:true,patient:saved.patient,edit_revision:saved.edit_revision}}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');
 const name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>name.props.onChangeText('Local draft'));
 await press('Değişiklikleri Kaydet');
 await press('Sunucudaki profil kaydını karşılaştır');
 assert.equal(tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad').props.value,'Local draft');
 assert.equal(tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Telefon').props.value,'05559998877');
 assert.equal(tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Adres').props.value,'İzmir');
 assert.ok(text(tree.toJSON()).includes('güncel sunucu alanlarıyla birleştirildi'));
 await press('Değişiklikleri Kaydet');
 assert.equal(writes[1].expected_revision,'b'.repeat(64));
 assert.equal(writes[1].first_name,'Local draft');
 assert.equal(writes[1].phone,'05559998877');
 assert.equal(writes[1].address,'İzmir');
 await renderer.act(async()=>tree.unmount());
});

test('failed patient edit reconciliation preserves uncertainty and keeps deletion disabled',async()=>{
 let reads=0;
 const Profile=component({
  getPatient:async()=>{reads++;if(reads===1)return patient(8);throw new Error('Offline')},
  editPatient:async()=>{throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503})}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');await press('Değişiklikleri Kaydet');
 await press('Sunucudaki profil kaydını karşılaştır');
 assert.ok(text(tree.toJSON()).includes('Belirsizlik korunuyor'));
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,true);
 await renderer.act(async()=>tree.unmount());
});

test('restored treatment intent blocks profile edits until its exact receipt is reconciled',async()=>{
 const pending={userId:1,patientId:8,operation:'CREATE',treatmentId:null,requestKey:'synthetic-treatment-request-0001',expectedRevision:null,payload:{treatment_name:'Synthetic treatment',tooth_number:'',treatment_date:'',material:'',doctor_note:'',result:''}};
 const storage=new Map([['dai.treatment.1.8',JSON.stringify(pending)]]);
 let writes=0;
 const Profile=component({getPatient:async()=>patient(8),editPatient:async()=>{writes++}},'NativePatientProfile',storage);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const save=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Değişiklikleri Kaydet')));
 assert.equal(save.props.disabled,true);
 const inputs=tree.root.findAllByType('TextInput');
 assert.ok(inputs.every(input=>input.props.editable===false),'profile fields stay read-only while treatment receipt is unresolved');
 const newTreatment=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Yeni Tedavi')));
 assert.equal(newTreatment.props.disabled,true);
 assert.equal(writes,0);
 await renderer.act(async()=>tree.unmount());
});

test('ambiguous profile edit cannot start a treatment mutation until profile reconciliation',async()=>{
 let treatmentWrites=0;
 const Profile=component({
  getPatient:async()=>patient(8),
  editPatient:async()=>{throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503})},
  createTreatment:async()=>{treatmentWrites++;return {ok:true,treatment_id:9,edit_revision:'e'.repeat(64),replayed:false}}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');await press('Değişiklikleri Kaydet');
 await press('Yeni Tedavi');
 assert.equal(treatmentWrites,0,'profile uncertainty must not be cleared by a treatment receipt');
 assert.ok(text(tree.toJSON()).includes('Önce bekleyen profil veya tedavi işlemini sunucuyla doğrulayın.'));
 await renderer.act(async()=>tree.unmount());
});

test('second patient-delete confirmation is discarded after account or patient scope changes',async()=>{
 let deletes=0;
 const Profile=component({
  getPatient:async(_token,id)=>patient(id),
  deletePatient:async()=>{deletes++;return {ok:true,patient_id:8}}
 });let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,false);
 await renderer.act(async()=>remove.props.onPress());
 assert.equal(Profile.alertCalls.length,1);
 await renderer.act(async()=>Profile.alertCalls[0].buttons[1].onPress());
 assert.equal(Profile.alertCalls.length,2,'first confirmation opens the second destructive confirmation');
 await renderer.act(async()=>tree.update(React.createElement(Profile,{token:'two',patientId:9,actions})));
 await renderer.act(async()=>Profile.alertCalls[1].buttons[1].onPress());
 assert.equal(deletes,0,'a stale alert must not delete the previous account or patient');
 await renderer.act(async()=>tree.unmount());
});

test('second patient-delete confirmation is discarded after the profile loses focus',async()=>{
 let deletes=0;
 const Profile=component({getPatient:async()=>patient(8),deletePatient:async()=>{deletes++;return {ok:true,patient_id:8}}});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 await renderer.act(async()=>remove.props.onPress());
 await renderer.act(async()=>Profile.alertCalls[0].buttons[1].onPress());
 assert.equal(Profile.alertCalls.length,2);
 Profile.focusState.current=false;
 await renderer.act(async()=>tree.update(React.createElement(Profile,{token:'one',patientId:8,actions})));
 await renderer.act(async()=>Profile.alertCalls[1].buttons[1].onPress());
 assert.equal(deletes,0,'a destructive alert cannot execute after the profile loses focus');
 await renderer.act(async()=>tree.unmount());
});

test('patient profile refuses a response whose patient id differs from the requested route',async()=>{
 const Profile=component({getPatient:async()=>patient(9)});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 const content=text(tree.toJSON());
 assert.ok(content.includes('Sunucu farklı bir hasta kaydı döndürdü.'));
 assert.ok(!content.includes('Synthetic9'),'another patient response must never render in this profile');
 await renderer.act(async()=>tree.unmount());
});

test('mismatched patient identity cannot resolve an ambiguous edit or enable deletion',async()=>{
 let reads=0;
 const Profile=component({
  getPatient:async()=>reads++===0?patient(8):patient(9),
  editPatient:async()=>{throw Object.assign(new Error('Sunucu yanıtı belirsiz'),{status:503})}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress())};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 await press('Hasta Bilgileri');await press('Değişiklikleri Kaydet');
 await press('Sunucudaki profil kaydını karşılaştır');
 assert.ok(text(tree.toJSON()).includes('Belirsizlik korunuyor'));
 assert.ok(text(tree.toJSON()).includes('Sunucu farklı bir hasta kaydı döndürdü.'));
 assert.ok(!text(tree.toJSON()).includes('Synthetic9'));
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,true);
 await renderer.act(async()=>tree.unmount());
});

test('patient delete intent parser is bound to one account and patient',()=>{
 const created=deleteIntentExports.createPatientDeleteIntent(1,8,'synthetic-patient-delete-0001');
 assert.equal(created.version,1);
 assert.equal(created.userId,1);
 assert.equal(created.patientId,8);
 assert.equal(created.requestKey,'synthetic-patient-delete-0001');
 assert.equal(deleteIntentExports.patientDeleteIntentStorageKey(1,8),'dai.patient-delete.v1.1.8');
 assert.throws(()=>deleteIntentExports.parsePatientDeleteIntent(JSON.stringify(created),2,8));
 assert.throws(()=>deleteIntentExports.parsePatientDeleteIntent(JSON.stringify(created),1,9));
 assert.throws(()=>deleteIntentExports.parsePatientDeleteIntent('not-json',1,8));
 assert.throws(()=>deleteIntentExports.createPatientDeleteIntent(1,8,'short'));
});

test('native patient delete persists its request key before the server mutation and clears it after success',async()=>{
 const storage=new Map(),calls=[],deleted=[];
 const routed={...actions,deleted:()=>deleted.push(true)};
 const Profile=component({
  getPatient:async()=>patient(8),
  deletePatient:async(_token,id,key)=>{calls.push({id,key,stored:storage.has('dai.patient-delete.v1.1.8')});return{ok:true,patient_id:id,already_deleted:false};}
 },'NativePatientProfile',storage);
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions:routed}));await Promise.resolve();await Promise.resolve()});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,false);
 await renderer.act(async()=>remove.props.onPress());
 await renderer.act(async()=>Profile.alertCalls[0].buttons[1].onPress());
 await renderer.act(async()=>{Profile.alertCalls[1].buttons[1].onPress();await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(calls.length,1);
 assert.equal(calls[0].id,8);
 assert.equal(calls[0].stored,true,'the durable intent must exist before DELETE');
 assert.match(calls[0].key,/^synthetic-treatment-request-/);
 assert.equal(storage.has('dai.patient-delete.v1.1.8'),false);
 assert.deepEqual(deleted,[true]);
 await renderer.act(async()=>tree.unmount());
});

test('ambiguous patient delete replays the exact same key after restoring the durable intent',async()=>{
 const storage=new Map(),calls=[],deleted=[];let attempt=0;
 const routed={...actions,deleted:()=>deleted.push(true)};
 const Profile=component({
  getPatient:async()=>patient(8),
  deletePatient:async(_token,id,key)=>{
   calls.push({id,key,stored:storage.has('dai.patient-delete.v1.1.8')});
   if(attempt++===0)throw Object.assign(new Error('Yanıt kayboldu'),{status:503});
   return{ok:true,patient_id:id,already_deleted:true};
  }
 },'NativePatientProfile',storage);
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions:routed}));await Promise.resolve();await Promise.resolve()});
 const press=async(label)=>{const node=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(node,'missing '+label);await renderer.act(async()=>node.props.onPress())};
 await press('Hasta Bilgileri');
 await press('Hasta Kaydını Sil');
 await renderer.act(async()=>Profile.alertCalls[0].buttons[1].onPress());
 await renderer.act(async()=>{Profile.alertCalls[1].buttons[1].onPress();await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(calls.length,1);
 assert.equal(storage.has('dai.patient-delete.v1.1.8'),true,'ambiguous result must retain the request key');
 await press('Bekleyen Silme İşlemini Doğrula');
 await renderer.act(async()=>Profile.alertCalls[2].buttons[1].onPress());
 await renderer.act(async()=>{Profile.alertCalls[3].buttons[1].onPress();await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(calls.length,2);
 assert.equal(calls[0].key,calls[1].key,'recovery must replay the exact original request key');
 assert.equal(calls[1].stored,true);
 assert.equal(storage.has('dai.patient-delete.v1.1.8'),false);
 assert.deepEqual(deleted,[true]);
 await renderer.act(async()=>tree.unmount());
});

test('corrupt patient delete intent fails closed and never creates a replacement request',async()=>{
 const storage=new Map([['dai.patient-delete.v1.1.8','']]);let deletes=0;
 const Profile=component({getPatient:async()=>patient(8),deletePatient:async()=>{deletes++;return{ok:true,patient_id:8,already_deleted:false}}},'NativePatientProfile',storage);
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,true);
 assert.ok(text(tree.toJSON()).includes('Güvenli hasta silme kaydı okunamadı'));
 assert.equal(deletes,0);
 await renderer.act(async()=>tree.unmount());
});

test('patient delete does not send a request when SecureStore cannot persist the intent',async()=>{
 const storage=new Map();const originalSet=storage.set.bind(storage);
 storage.set=(key,value)=>{if(String(key).startsWith('dai.patient-delete.'))throw new Error('synthetic secure storage failure');return originalSet(key,value)};
 let deletes=0;
 const Profile=component({getPatient:async()=>patient(8),deletePatient:async()=>{deletes++;return{ok:true,patient_id:8,already_deleted:false}}},'NativePatientProfile',storage);
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 await renderer.act(async()=>remove.props.onPress());
 await renderer.act(async()=>Profile.alertCalls[0].buttons[1].onPress());
 await renderer.act(async()=>{Profile.alertCalls[1].buttons[1].onPress();await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(deletes,0,'DELETE must not be sent before the idempotency key is durable');
 assert.ok(text(tree.toJSON()).includes('Sunucuya istek gönderilmedi'));
 await renderer.act(async()=>tree.unmount());
});

test('missing or no-longer-owned patient exits the stale profile route safely',async()=>{
 const deleted=[];
 const routed={...actions,deleted:()=>deleted.push(true)};
 const Profile=component({getPatient:async()=>{throw Object.assign(new Error('Hasta bulunamadı.'),{status:404})}});
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions:routed}));await Promise.resolve();await Promise.resolve()});
 assert.deepEqual(deleted,[true],'a 404 must not leave a deleted patient profile in a permanent retry state');
 await renderer.act(async()=>tree.unmount());
});

test('pending patient deletion makes nested clinical media and analysis surfaces read-only',async()=>{
 const storage=new Map([['dai.patient-delete.v1.1.8',JSON.stringify(deleteIntentExports.createPatientDeleteIntent(1,8,'synthetic-patient-delete-0005')]]]);
 const Profile=component({getPatient:async()=>patient(8)},'NativePatientProfile',storage);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const children=tree.root.findAllByType('Child');
 const media=children.find(node=>node.props.patientId===8&&typeof node.props.onAnalysis==='function');
 const history=children.find(node=>node.props.patientId===8&&typeof node.props.onOpenAnalysis==='function');
 assert.ok(media);
 assert.equal(media.props.readOnly,true,'clinical media uploads/deletes and new analysis must be read-only');
 assert.ok(history);
 assert.equal(history.props.onNew,undefined,'new analysis entry must be hidden while deletion is unresolved');
 const voice=tree.root.findAllByType('Pressable').find(node=>node.findAllByType('Text').some(t=>text(t.children).trim()==='Sesli Muayene'));
 assert.equal(voice,undefined,'voice examination entry belongs to the dedicated home screen, not the patient profile');
 await renderer.act(async()=>tree.unmount());
});



test('patient profile loads older treatment records in bounded pages and can collapse them again',async()=>{
 const base=pagedPatient(8,'A'.repeat(32)),cursor='A'.repeat(32),calls=[];
 base.treatments=[
  {id:1,treatment_name:'Initial treatment 1',edit_revision:'1'.repeat(64),created_at:'2026-11-18T10:00:00'},
  {id:2,treatment_name:'Initial treatment 2',edit_revision:'2'.repeat(64),created_at:'2026-11-17T10:00:00'},
  {id:3,treatment_name:'Initial treatment 3',edit_revision:'3'.repeat(64),created_at:'2026-11-16T10:00:00'}
 ];
 base.treatments_next_cursor=cursor;
 const Profile=component({
  getPatient:async()=>base,
  getPatientTreatments:async(token,id,before)=>{
   calls.push({token,id,before});
   return {items:[
    {id:4,treatment_name:'Paged treatment 4',edit_revision:'4'.repeat(64),created_at:'2026-11-18T10:00:00'},
    {id:5,treatment_name:'Paged treatment 5',edit_revision:'5'.repeat(64),created_at:'2026-11-18T09:00:00'}
   ],next_cursor:null};
  }
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>{item.props.onPress();await new Promise(resolve=>setImmediate(resolve))});};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'owner-token',patientId:8,actions}))});
 assert.ok(text(tree.toJSON()).includes('Initial treatment 3'));
 assert.equal(text(tree.toJSON()).includes('Paged treatment 4'),false,'older records must not be downloaded or rendered initially');
 await press('Diğer tedavileri göster');
 assert.deepEqual(calls,[{token:'owner-token',id:8,before:cursor}]);
 assert.ok(text(tree.toJSON()).includes('Paged treatment 4'));
 assert.ok(text(tree.toJSON()).includes('Paged treatment 5'));
 await press('Tedavileri gizle');
 assert.equal(text(tree.toJSON()).includes('Paged treatment 4'),false);
 await press('Diğer tedavileri göster');
 assert.ok(text(tree.toJSON()).includes('Paged treatment 4'));
 assert.equal(calls.length,1,'already fetched pages are shown locally without a duplicate API read');
 await renderer.act(async()=>tree.unmount());
});

test('treatment page errors preserve the first page and retry the same cursor',async()=>{
 const cursor='B'.repeat(32),base=pagedPatient(8,cursor),calls=[];
 let fail=true;
 const Profile=component({
  getPatient:async()=>base,
  getPatientTreatments:async(_token,_id,before)=>{calls.push(before);if(fail)throw Error('Sentetik çevrimdışı hata');return {items:[{id:9,treatment_name:'Recovered treatment',edit_revision:'9'.repeat(64),created_at:'2026-11-18T10:00:00'}],next_cursor:null}}
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>{item.props.onPress();await new Promise(resolve=>setImmediate(resolve))});};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'owner-token',patientId:8,actions}))});
 await press('Diğer tedavileri göster');
 assert.ok(text(tree.toJSON()).includes('Sentetik çevrimdışı hata'));
 assert.ok(text(tree.toJSON()).includes('Root canal'),'verified first-page treatment must remain visible');
 assert.equal(text(tree.toJSON()).includes('Recovered treatment'),false);
 fail=false;
 await press('Tekrar dene');
 assert.deepEqual(calls,[cursor,cursor]);
 assert.ok(text(tree.toJSON()).includes('Recovered treatment'));
 await renderer.act(async()=>tree.unmount());
});

test('duplicate treatment page rows are rejected without replacing verified clinical history',async()=>{
 const cursor='C'.repeat(32),base=pagedPatient(8,cursor);
 const Profile=component({getPatient:async()=>base,getPatientTreatments:async()=>({items:[{id:1,treatment_name:'Stale duplicate',edit_revision:'a'.repeat(64),created_at:'2026-11-18T10:00:00'}],next_cursor:null})});let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>{item.props.onPress();await new Promise(resolve=>setImmediate(resolve))});};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'owner-token',patientId:8,actions}))});
 await press('Diğer tedavileri göster');
 assert.ok(text(tree.toJSON()).includes('tekrarlanan kayıt algılandı'));
 assert.ok(text(tree.toJSON()).includes('Root canal'));
 assert.equal(text(tree.toJSON()).includes('Stale duplicate'),false);
 await renderer.act(async()=>tree.unmount());
});

test('late treatment page from a previous patient cannot leak into the next account',async()=>{
 const cursor='D'.repeat(32);let resolveOld;
 const Profile=component({
  getPatient:async(_token,id)=>id===8?pagedPatient(id,cursor):patient(id),
  getPatientTreatments:async()=>new Promise(resolve=>{resolveOld=resolve})
 });let tree;
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress());};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'old-token',patientId:8,actions}))});
 await press('Diğer tedavileri göster');
 assert.equal(typeof resolveOld,'function');
 await renderer.act(async()=>{tree.update(React.createElement(Profile,{token:'new-token',patientId:9,actions}));await new Promise(resolve=>setImmediate(resolve))});
 await renderer.act(async()=>{resolveOld({items:[{id:99,treatment_name:'Private old patient treatment',edit_revision:'9'.repeat(64),created_at:'2026-11-18T10:00:00'}],next_cursor:null});await new Promise(resolve=>setImmediate(resolve))});
 const rendered=text(tree.toJSON());
 assert.ok(rendered.includes('Synthetic9'));
 assert.equal(rendered.includes('Private old patient treatment'),false);
 await renderer.act(async()=>tree.unmount());
});

test('rapid double tap on treatment pagination sends only one request',async()=>{
 const cursor='E'.repeat(32),base=pagedPatient(8,cursor);
 let resolvePage,calls=0;
 const Profile=component({getPatient:async()=>base,getPatientTreatments:async()=>{calls++;return new Promise(resolve=>{resolvePage=resolve})}});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'owner-token',patientId:8,actions}))});
 const button=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Diğer tedavileri göster')));
 assert.ok(button);
 await renderer.act(async()=>{button.props.onPress();button.props.onPress();});
 assert.equal(calls,1);
 await renderer.act(async()=>{resolvePage({items:[],next_cursor:null});await new Promise(resolve=>setImmediate(resolve))});
 await renderer.act(async()=>tree.unmount());
});

test('voice examination is grouped under Clinic and retains its dedicated stack route',async()=>{
  const Profile=component({getPatient:async()=>patient(8)});let tree;
  await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
  const voiceEntry=tree.root.findAllByType('Pressable').find(node=>node.findAllByType('Text').some(t=>text(t.children).trim()==='Sesli Muayene'));
  assert.equal(voiceEntry,undefined,'patient detail must not duplicate the separate voice-exam entry');
  const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  assert.match(app,/\{title:"Sesli Muayene"[\s\S]*?target:"VoiceExam"\}/,'voice examination must be listed inside the Clinic category');
  assert.match(app,/const open=\(target:CategoryFeatureTarget\)=>\{[\s\S]*?nav\.navigate\(target\);/,'category feature entries must forward to their existing stack route');
  assert.match(app,/Stack\.Screen name="VoiceExam"/,'the existing voice examination screen must remain registered');
  await renderer.act(async()=>tree.unmount());
});

test('home groups the existing feature destinations into exactly four category cards',()=>{
  const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  const start=app.indexOf('function Home('),end=app.indexOf('\nfunction NewPatient(',start);
  assert.ok(start>=0&&end>start,'Home component boundaries must remain discoverable');
  const home=app.slice(start,end);
  for(const title of ['Klinik','Sosyal Diş Hekimliği','Diş Yapay Zekâsı','Uzmandan Destek Al']){
    assert.equal((home.match(new RegExp('HomeFeature title="'+title+'"','g'))||[]).length,1,title+' must appear exactly once on Home');
  }
  for(const title of ['Program','Hastalar','Diş Şemaları','Sesli Muayene']){
    assert.doesNotMatch(home,new RegExp('HomeFeature title="'+title+'"'),'Clinic feature '+title+' must be nested, not a fifth Home card');
  }
  const groups=[
    ['ClinicCategory',['target:"Program"','target:"Patients"','target:"ToothChart"','target:"VoiceExam"']],
    ['SocialCategory',['target:"FotoFikir"','target:"DentalFlow"']],
    ['DentalAICategory',['target:"Academic"','target:"AI"']]
  ];
  for(const [screen,targets] of groups){
    const pos=app.indexOf('name="'+screen+'"');
    assert.ok(pos>=0,'missing category screen '+screen);
    const next=app.indexOf('<Stack.Screen name=',pos+1);
    const block=app.slice(pos,next<0?app.length:next);
    for(const target of targets)assert.ok(block.includes(target),screen+' must include '+target);
  }
  assert.match(app,/onPress=\{\(\)=>nav\.navigate\("ExpertDirectory"\)\}/,'expert support must open the existing directory directly');
  assert.match(app,/nav\.navigate\("PatientsEntry",\{screen:"ToothChartBrowser"\}\)/,'tooth-chart navigation must keep the existing patient selection flow');
  assert.ok(app.includes('<PatientStack key={route.params?.screen||"patients"} token={token} userId={user.id} initialRouteName={route.params?.screen}/>'),'patient features must reuse PatientStack and honor the requested start screen');
  assert.match(app,/function PatientStack\(\{token,userId,initialRouteName\}/,'PatientStack must accept an initial route for category entry navigation');
  assert.match(app,/Stack\.Navigator initialRouteName=\{initialRouteName\}/,'the nested patient navigator must start at the screen requested by the category entry');
  assert.ok(app.includes('<PatientStack token={token} userId={user.id}/>'),'the Patients tab keeps its default patient-list start screen');
  assert.match(app,/name="DentalAIEntry"[\s\S]*?<AI token=\{token\} userId=\{user\.id\} patientId=\{route\.params\?\.patientId\}\/>/,'Dental AI must reuse the existing AI screen and patient parameter');
});

test('home dashboard data, lower sections and realtime refresh remain in place after category grouping',()=>{
  const app=fs.readFileSync(require.resolve('../App.tsx'),'utf8');
  const start=app.indexOf('function Home('),end=app.indexOf('\nfunction NewPatient(',start);
  const home=app.slice(start,end);
  for(const value of ['getDashboard(token)','getAnalysisHistory(token)','recent_patients','upcoming_events','recent_analyses','Son Hastalar','Son Analizler','PROGRAM_CREATED','PATIENT_CREATED','ANALYSIS_CREATED','l="Hasta"','l="Analiz"','l="Yaklaşan"']){
    assert.ok(home.includes(value),'Home must preserve '+value);
  }
});


test('patient deletion requires a resolved profile-edit snapshot',()=>{
 const ready={busy:false,uncertain:false,profileEditReady:true,treatmentIntentReady:true,treatmentIntentBlocked:false,hasPendingTreatment:false,deleteIntentReady:true,deleteIntentBlocked:false,hasPendingDelete:false};
 assert.equal(presentationExports.patientProfileCanDeletePatient(ready),true);
 assert.equal(presentationExports.patientProfileCanDeletePatient({...ready,profileEditReady:false}),false,'unsaved or conflicted profile edits must fail closed');
 assert.equal(presentationExports.patientProfileCanDeletePatient({...ready,profileEditReady:true,hasPendingTreatment:true}),false);
});

test('unsaved patient profile edits disable destructive deletion without sending a request',async()=>{
 let deletes=0;
 const Profile=component({getPatient:async()=>patient(8),deletePatient:async()=>{deletes++;return{ok:true,patient_id:8,already_deleted:false}}});
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>name.props.onChangeText('Unsaved profile name'));
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,true,'an unsaved profile draft must block patient deletion');
 assert.ok(text(tree.toJSON()).includes('Kaydedilmemiş hasta bilgileri var'));
 assert.equal(deletes,0);
 await renderer.act(async()=>tree.unmount());
});

test('patient deletion rechecks the open web-aligned profile against the latest server snapshot',async()=>{
 let reads=0,deletes=0;
 const latest=patient(8);latest.patient.first_name='Remote update';
 const storage=new Map();
 const Profile=component({
  getPatient:async()=>++reads===1?patient(8):latest,
  deletePatient:async()=>{deletes++;return{ok:true,patient_id:8,already_deleted:false}}
 },'NativePatientProfile',storage);
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const info=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Bilgileri')));
 await renderer.act(async()=>info.props.onPress());
 const remove=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Hasta Kaydını Sil')));
 assert.equal(remove.props.disabled,false,'a clean profile may begin the explicit delete confirmation');
 await renderer.act(async()=>remove.props.onPress());
 await renderer.act(async()=>Profile.alertCalls[0].buttons[1].onPress());
 await renderer.act(async()=>{Profile.alertCalls[1].buttons[1].onPress();await new Promise(resolve=>setImmediate(resolve));});
 assert.equal(reads,2,'the latest server profile must be fetched immediately before a new delete intent');
 assert.equal(deletes,0,'a changed server snapshot must stop deletion before the API call');
 assert.equal(storage.has('dai.patient-delete.v1.1.8'),false,'no delete receipt may be created from a stale profile view');
 assert.ok(text(tree.toJSON()).includes('Silme durduruldu'));
 assert.ok(text(tree.toJSON()).includes('Remote update'));
 await renderer.act(async()=>tree.unmount());
});


test('native patient edit controls match the web patient_detail field contract',async()=>{
 const fields=presentationExports.patientProfileEditFields();
 const nativeKeys=fields.map(field=>field.key);
 const web=fs.readFileSync(require.resolve('../../app/templates/patient_detail.html'),'utf8');
 const form=web.split('<form class="patient-info-edit-form"',2)[1]?.split('</form>',1)[0]||'';
 const webKeys=[...form.matchAll(/<(input|textarea)\b([^>]*)>/gi)]
  .filter(([,tag,attributes])=>tag.toLowerCase()==='textarea'||! /\btype\s*=\s*["']hidden["']/i.test(attributes))
  .map(([,tag,attributes])=>attributes.match(/\bname\s*=\s*["']([^"']+)['"]/i)?.[1])
  .filter(Boolean);
 assert.ok(!webKeys.includes('expected_revision'),'hidden optimistic revision is not an editable profile field');
 assert.deepEqual(nativeKeys,webKeys,'native editable fields and ordering must match the canonical web form');
 assert.deepEqual(fields.map(field=>field.label),['Ad','Soyad','Telefon','TC Kimlik No','Doğum Tarihi','Adres','Başvuru şikâyeti']);
 assert.equal(fields.find(field=>field.key==='phone').keyboardType,'phone-pad');
 assert.equal(fields.find(field=>field.key==='tc_kimlik_no').maxLength,11);
 assert.equal(fields.find(field=>field.key==='address').multiline,true);
 assert.equal(fields.find(field=>field.key==='chief_complaint').multiline,true);

 const Profile=component({getPatient:async()=>patient(8)});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'profile-parity',patientId:8,actions}))});
 const info=tree.root.findAllByType('Pressable').find(node=>node.findAllByType('Text').some(child=>text(child.children).includes('Hasta Bilgileri')));
 assert.ok(info);
 await renderer.act(async()=>info.props.onPress());
 const inputs=tree.root.findAllByType('TextInput');
 const labels=inputs.map(input=>input.props.accessibilityLabel);
 assert.deepEqual(labels,['Ad','Soyad','Telefon','TC Kimlik No','Adres','Başvuru şikâyeti']);
 assert.ok(tree.root.findAllByType('Child').some(node=>node.props.label==='Doğum Tarihi'),'birth date must use the native date control');
 assert.equal(inputs.find(input=>input.props.accessibilityLabel==='Telefon').props.keyboardType,'phone-pad');
 assert.equal(inputs.find(input=>input.props.accessibilityLabel==='TC Kimlik No').props.keyboardType,'number-pad');
 assert.equal(inputs.find(input=>input.props.accessibilityLabel==='Adres').props.multiline,true);
 assert.equal(inputs.find(input=>input.props.accessibilityLabel==='Başvuru şikâyeti').props.multiline,true);
 assert.ok(text(tree.toJSON()).includes('Yaş: 0 · Hasta No: SYN-8'));
 await renderer.act(async()=>tree.unmount());
});


test('native profile editing fails closed when the server revision is missing',async()=>{
 const missing=patient(8);delete missing.edit_revision;
 let writes=0,tree;
 const Profile=component({getPatient:async()=>missing,editPatient:async()=>{writes++;return{ok:true}}});
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'missing-revision',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress());return item};
 await press('Hasta Bilgileri');
 const save=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Değişiklikleri Kaydet')));
 assert.ok(save);assert.equal(save.props.disabled,true,'profile writes must not silently omit expected_revision');
 await renderer.act(async()=>save.props.onPress());
 assert.equal(writes,0);
 assert.ok(text(tree.toJSON()).includes('Hasta kayıt sürümü alınamadı'));
 assert.ok(tree.root.findAllByType('Pressable').some(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Profili yenile'))));
 await renderer.act(async()=>tree.unmount());
});

test('a known stale profile revision cannot be resubmitted before the three-way merge',async()=>{
 const initial=patient(8),latest=patient(8);latest.patient.phone='05559998877';latest.edit_revision='b'.repeat(64);
 let reads=0,writes=0,tree;
 const Profile=component({getPatient:async()=>++reads===1?initial:latest,editPatient:async()=>{writes++;throw Object.assign(new Error('Hasta bilgileri başka bir oturumda güncellendi.'),{status:409})}});
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'revision-conflict',patientId:8,actions}));await Promise.resolve();await Promise.resolve()});
 const press=async(label)=>{const item=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes(label)));assert.ok(item,'missing '+label);await renderer.act(async()=>item.props.onPress());return item};
 await press('Hasta Bilgileri');
 const name=tree.root.findAllByType('TextInput').find(n=>n.props.accessibilityLabel==='Ad');
 await renderer.act(async()=>name.props.onChangeText('Local draft'));
 await press('Değişiklikleri Kaydet');
 assert.equal(writes,1);
 const staleSave=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Değişiklikleri Kaydet')));
 assert.equal(staleSave.props.disabled,true,'a 409 must not leave a stale revision submit button active');
 await renderer.act(async()=>staleSave.props.onPress());
 assert.equal(writes,1,'repeated taps must not replay the known-stale revision');
 await press('Güncel kayıtla taslağı birleştir');
 assert.equal(reads,2);
 const mergedSave=tree.root.findAllByType('Pressable').find(n=>n.findAllByType('Text').some(t=>text(t.children).includes('Değişiklikleri Kaydet')));
 assert.equal(mergedSave.props.disabled,false,'the save becomes available after a conflict-free merge with the latest revision');
 await renderer.act(async()=>tree.unmount());
});
