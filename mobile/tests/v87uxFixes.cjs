// V87 sözleşme testleri:
// (1) Tedavi hızlı işlem butonuna basınca tedavi formu açılır VE sayfa
//     otomatik tedavi bölümüne kayar (scrollTo çağrısı). V75'in
//     measureLayout zinciri bazı cihazlarda sessizce başarısız oluyordu;
//     V87 formun kendi onLayout'i kaydırmayı güvence altına alır.
// (2) Danışmanlık + KlinikArkadaşım sohbetlerinde klavye açılınca composer
//     klavyenin ÜSTÜNE itilir. V93: klavye ölçümü paylaşılan useKeyboardInset
//     kancasındadır (tek doğruluk kaynağı): klavye event'ının kendi
//     yüksekliği kullanılır; ekran başına Dimensions pencere tahmini kalktı.
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
global.IS_REACT_ACT_ENVIRONMENT=true;
const fs=require('fs'),vm=require('vm'),ts=require('typescript'),React=require('react'),renderer=require('react-test-renderer');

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
const sessionRenderKeyExports=require('./helpers/sessionRenderKeyModule.cjs');
const useSessionRenderKeyExports=require('./helpers/useSessionRenderKeyModule.cjs');
const intentExports={};
const intentCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/treatmentMutation.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
loadModuleRealm(intentCode,intentExports);

const scrollCalls=[];
const ScrollViewMock=React.forwardRef((props,ref)=>{
  React.useImperativeHandle(ref,()=>({scrollTo:(opts)=>scrollCalls.push(opts)}));
  return React.createElement('ScrollView',props,props.refreshControl,props.children);
});

function component(api,file='NativePatientProfile',storage=new Map()){
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/'+file+'.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 let sequence=0;const focusState={current:true};
 const alertCalls=[];
 const native={StyleSheet:{create:s=>s},AppState:{addEventListener:()=>({remove(){}})},Platform:{OS:'android'},findNodeHandle:()=>42,Alert:{alert:(title,message,buttons)=>alertCalls.push({title,message,buttons})},
  ...Object.fromEntries(['Modal','ActivityIndicator','KeyboardAvoidingView','Pressable','RefreshControl','Text','TextInput','View'].map(s=>[s,s])),
  ScrollView:ScrollViewMock},exports={};
 const secure={getItemAsync:async key=>storage.has(key)?storage.get(key):null,setItemAsync:async(key,value)=>storage.set(key,value),deleteItemAsync:async key=>storage.delete(key)};
 const endpoints={getPatient:async()=>({patient:{id:8,first_name:'Ada',last_name:'Kaya',anonymous_id:'SYN-8',chief_complaint:'Ağrı',age:30},edit_revision:'a'.repeat(64),teeth:[],surfaces:[],treatments:[],media:[]}),getPatientTreatments:async()=>({items:[],next_cursor:null}),createTreatment:async()=>({ok:true,treatment_id:7,edit_revision:'d'.repeat(64),replayed:false}),updateTreatment:async()=>({ok:true,treatment_id:7,edit_revision:'d'.repeat(64),replayed:false}),...api};
 loadModuleRealm(code,exports,name=>name==='react'?{...React,default:React}:name==='react-native'?native:name==='@react-navigation/native'?{useIsFocused:()=>focusState.current}:name==='./api'?endpoints:name==='./clinicalDate'?{clinicalDate:(y,m,d)=>`${y}-${String(m+1).padStart(2,'0')}-${String(d+1).padStart(2,'0')}`,parseClinicalDate:value=>/^\d{4}-\d{2}-\d{2}$/.test(value)}:name==='./realtime'?{useRealtime:()=>({lastEvent:null})}:name==='expo-secure-store'?secure:name==='expo-crypto'?{randomUUID:()=>`synthetic-treatment-request-${String(++sequence).padStart(8,'0')}`}:name==='./socialDraft'?{chunkedDraftStore:raw=>raw}:name==='./treatmentMutation'?intentExports:name==='./patientDeleteIntent'?deleteIntentExports:name==='./patientTreatmentPresentation'?patientTreatmentExports:name==='./patientTreatmentHistoryExpansion'?historyExpansionExports:name==='./patientProfilePresentation'?presentationExports:name==='./useSessionRenderKey'?useSessionRenderKeyExports:name==='./sessionRenderKey'?sessionRenderKeyExports:{default:'Child'});
 const Original=exports.default;
 const Wrapped=props=>React.createElement(Original,{userId:1,...props});
 Wrapped.storage=storage;
 Wrapped.alertCalls=alertCalls;
 Wrapped.focusState=focusState;
 return Wrapped;
}
const actions=Object.fromEntries(['chart','analysis','appointment','expert','analysisResult','deleted'].map(k=>[k,()=>{}]));
const text=node=>typeof node==='string'?node:Array.isArray(node)?node.map(text).join(''):(node&&node.children?node.children.map(text).join(''):'');

test('Tedavi hızlı işlem butonu formu açar VE sayfayı tedavi bölümüne kaydırır (V87 onLayout güvencesi)',async()=>{
 scrollCalls.length=0;
 const Profile=component({});
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Profile,{token:'one',patientId:8,actions}))});
 // Profil yüklenmesi async — birkaç act turu.
 for(let i=0;i<4;i++){await new Promise(r=>setTimeout(r,30));await renderer.act(async()=>{});}
 const candidates=tree.root.findAll(node=>node.props&&node.props.accessibilityLabel==='Tedavi');
 const tile=candidates.filter(node=>typeof node.props.onPress==='function').pop();
 assert.ok(tile,'Tedavi hızlı işlem butonu bulunmalı');
 await renderer.act(async()=>tile.props.onPress());
 assert.ok(text(tree.toJSON()).includes('Yeni tedavi kaydı'),'tedavi formu açılmalı');
 // Gerçek cihazda RN form mount olduğunda onLayout'ı çağırır (y=...);
 // test ortamında aynı olayı biz tetikleriz — V87 güvence yolunu doğrular.
 const formNode=tree.root.findAll(node=>node.props&&typeof node.props.onLayout==='function'&&node.props.onLayout.name==='onTreatmentFormLayout').pop()
   ||tree.root.findAll(node=>node.props&&typeof node.props.onLayout==='function'&&String(node.props.onLayout).includes('nativeEvent')).pop();
 assert.ok(formNode,'tedavi formunun onLayout propu bulunmalı');
 // Form açıldıktan sonra ölçüm gelmişse (y>0) kaydırma çağrılır.
 await renderer.act(async()=>{try{formNode.props.onLayout({nativeEvent:{layout:{y:1200,height:300}}})}catch{}});
 for(let i=0;i<3;i++){await new Promise(r=>setTimeout(r,30));await renderer.act(async()=>{});}
 // V87 sözleşme: Tedavi butonuna basınca en az bir scrollTo çağrısı olur
 // (onLayout tetiği veya measureLayout zinciri — hangisi önce ölçerse).
 assert.ok(scrollCalls.length>0,`scrollTo çağrılmalı; çağrı sayısı: ${scrollCalls.length}`);
 const ys=scrollCalls.map(c=>c.y);
 assert.ok(ys.every(y=>typeof y==='number'&&y>=0),'scrollTo y sayısal olmalı');
 await renderer.act(async()=>tree.unmount());
});

test('Danışmanlık sohbetinde klavye açılınca composer klavyenin üstüne itilir (V93 paylaşılan kanca)',()=>{
 const modern=fs.readFileSync(require.resolve('../src/ModernScreens.tsx'),'utf8');
 const hook=fs.readFileSync(require.resolve('../src/useKeyboardInset.ts'),'utf8');
 // V93: klavye ölçümü paylaşılan useKeyboardInset kancasında — ekran pencere
 // ölçümü yapmaz (Dimensions tahmini ve 150ms yarışı kaldırıldı).
 assert.ok(modern.includes('useKeyboardInset'),'ModernScreens paylaşılan klavye kancasını kullanmalı');
 assert.ok(hook.includes("Keyboard.addListener('keyboardDidShow'"),'kanca keyboardDidShow dinlemeli');
 assert.ok(hook.includes("Keyboard.addListener('keyboardDidHide'"),'kanca keyboardDidHide dinlemeli');
 assert.ok(/endCoordinates\.height/.test(hook),'kanca klavye eventının kendi yüksekliğini kullanmalı (tahmin yok)');
 assert.ok(!modern.includes('Dimensions.addEventListener'),'V93: ModernScreens Dimensions tahminini bırakmalı');
 // V89: marginBottom chatPad korunur; V94: klavye açıkken pad 0 (kök shim tek itici)
 assert.ok(modern.includes('marginBottom:chatPad'),'composer marginBottom eksik (V89 chatPad)');
 assert.ok(modern.includes('chatKbPad>0?0:chatNavInset'),'V94: klavye açıkken 0 (shim iter), değilse nav inset');
 assert.ok(!modern.includes('chatKbPad>0?chatKbPad:chatNavInset'),'V94: eski çifte itme (klavye yüksekliği) kalmadı');
});

test('KlinikArkadaşım sohbetinde aynı paylaşılan klavye kancası vardır',()=>{
 const clinic=fs.readFileSync(require.resolve('../src/ClinicScreens.tsx'),'utf8');
 const hook=fs.readFileSync(require.resolve('../src/useKeyboardInset.ts'),'utf8');
 assert.ok(clinic.includes('useKeyboardInset'),'ClinicScreens paylaşılan klavye kancasını kullanmalı');
 assert.ok(hook.includes("Keyboard.addListener('keyboardDidShow'"),'kanca keyboardDidShow dinlemeli');
 assert.ok(hook.includes("Keyboard.addListener('keyboardDidHide'"),'kanca keyboardDidHide dinlemeli');
 assert.ok(!clinic.includes('Dimensions.addEventListener'),'V93: ClinicScreens Dimensions tahminini bırakmalı');
 // V89: marginBottom composePad korunur; V94: klavye açıkken pad 0 (kök shim tek itici)
 assert.ok(clinic.includes('marginBottom: composePad'),'composer marginBottom eksik (V89 composePad)');
 assert.ok(clinic.includes('kbPad > 0 ? 0 : navBottomInset'),'V94: klavye açıkken 0 (shim iter), değilse nav inset');
 assert.ok(!clinic.includes('kbPad > 0 ? kbPad : navBottomInset'),'V94: eski çifte itme (klavye yüksekliği) kalmadı');
});
