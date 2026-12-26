const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
const source=fs.readFileSync(path.join(__dirname,'../src/NativeAcademicComposer.tsx'),'utf8');
const compiled=ts.transpileModule(source,{fileName:'NativeAcademicComposer.tsx',compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020,jsx:ts.JsxEmit.React}}).outputText;
const composerExports={};
const native={ActivityIndicator:'ActivityIndicator',Pressable:'Pressable',Text:'Text',TextInput:'TextInput',View:'View',StyleSheet:{create:value=>value}};
vm.runInNewContext(compiled,{exports:composerExports,require:name=>name==='react'?{...React,default:React}:name==='./useKeyboardInset'?{useKeyboardInset:()=>0}:native});
const Composer=composerExports.default;

test('Academic composer enforces the web 8000-character limit and exposes accessible send controls',async()=>{
 let value='';const changes=[];
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Composer,{value,onChangeText:next=>{value=next;changes.push(next)},onSend:()=>{},disabled:false}))});
 const input=tree.root.findByType('TextInput'),send=tree.root.findByType('Pressable');
 assert.equal(input.props.accessibilityLabel,'Akademik soru');
 assert.equal(input.props.maxLength,8000);
 assert.equal(input.props.multiline,true);
 assert.equal(input.props.editable,true);
 assert.equal(send.props.accessibilityRole,'button');
 assert.equal(send.props.accessibilityLabel,'Akademik soruyu gönder');
 assert.equal(send.props.disabled,true);
 await renderer.act(async()=>input.props.onChangeText('Notlarımdan açıkla'));
 assert.deepEqual(changes,['Notlarımdan açıkla']);
 await renderer.act(async()=>tree.update(React.createElement(Composer,{value,onChangeText:next=>{value=next},onSend:()=>{},disabled:false})));
 assert.equal(tree.root.findByType('Pressable').props.disabled,false);
 await renderer.act(async()=>tree.unmount());
});

test('Academic composer sends only a non-empty enabled draft',async()=>{
 let sent=0,tree;
 const props={value:'  ',onChangeText:()=>{},onSend:()=>{sent++},disabled:false};
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Composer,props))});
 const send=tree.root.findByType('Pressable');
 assert.equal(send.props.disabled,true);
 await renderer.act(async()=>tree.update(React.createElement(Composer,{...props,value:'Konu özeti'})));
 const enabled=tree.root.findByType('Pressable');
 assert.equal(enabled.props.disabled,false);
 await renderer.act(async()=>enabled.props.onPress());
 assert.equal(sent,1);
 await renderer.act(async()=>tree.update(React.createElement(Composer,{...props,value:'Konu özeti',disabled:true})));
 const locked=tree.root.findByType('Pressable');
 assert.equal(locked.props.disabled,true);
 assert.equal(tree.root.findByType('TextInput').props.editable,false);
 await renderer.act(async()=>locked.props.onPress());
 assert.equal(sent,1);
 await renderer.act(async()=>tree.unmount());
});

test('Blocked Academic composer stays pressable and surfaces the notice instead of sending',async()=>{
 let sent=0,blocked=[];
 const props={value:'Kaynaklar hazır değilken deneme',onChangeText:()=>{},onSend:()=>{sent++},disabled:false,blockedNotice:'Kaynaklar hazır değil. Durumu "Kaynaklar" sekmesinden kontrol edin.',onBlocked:notice=>{blocked.push(notice)}};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Composer,props))});
 const input=tree.root.findByType('TextInput'),send=tree.root.findByType('Pressable');
 // Web paritesi: girdi yazılabilir kalır, gönder pasiftir ama dokunma alır.
 assert.equal(input.props.editable,true);
 assert.equal(send.props.disabled,false);
 assert.equal(send.props.accessibilityState.disabled,true);
 await renderer.act(async()=>send.props.onPress());
 assert.equal(sent,0,'a blocked composer must never send');
 assert.deepEqual(blocked,['Kaynaklar hazır değil. Durumu "Kaynaklar" sekmesinden kontrol edin.']);
 // Engel kalktığında aynı taslak gönderilebilir hâle gelir.
 await renderer.act(async()=>tree.update(React.createElement(Composer,{...props,blockedNotice:'',onBlocked:undefined})));
 const open=tree.root.findByType('Pressable');
 assert.equal(open.props.disabled,false);
 await renderer.act(async()=>open.props.onPress());
 assert.equal(sent,1);
 assert.deepEqual(blocked,['Kaynaklar hazır değil. Durumu "Kaynaklar" sekmesinden kontrol edin.']);
 await renderer.act(async()=>tree.unmount());
});

test('Running Academic composer turns the send button into a round stop control',async()=>{
 let stopped=0,sent=0;
 const props={value:'Devam eden çalışma',onChangeText:()=>{},onSend:()=>{sent++},running:true,stopping:false,onStop:()=>{stopped++}};
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(Composer,props))});
 const stop=tree.root.findByType('Pressable');
 // ChatGPT tarzı: yuvarlak yükleniyor göstergesi; dokununca çalışma durur.
 assert.equal(stop.props.accessibilityLabel,'Bu işlemi durdur');
 assert.equal(stop.props.accessibilityState.disabled,false);
 assert.equal(stop.props.disabled,false);
 await renderer.act(async()=>stop.props.onPress());
 assert.equal(stopped,1);
 assert.equal(sent,0,'running composer must never send');
 // Durdurma onayı beklenirken düğme kilitlenir.
 await renderer.act(async()=>tree.update(React.createElement(Composer,{...props,stopping:true})));
 const waiting=tree.root.findByType('Pressable');
 assert.equal(waiting.props.disabled,true);
 await renderer.act(async()=>waiting.props.onPress());
 assert.equal(stopped,1);
 await renderer.act(async()=>tree.unmount());
});
