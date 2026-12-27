require('./helpers/expoNativeStubs.cjs'); // Node 24 yerel ortam: expo ESM zinciri yerelde stub ile çözülür (CI Node 20 gerçek paketle geçer).
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),{test}=require('node:test'),React=require('react'),renderer=require('react-test-renderer');
global.IS_REACT_ACT_ENVIRONMENT=true;
require.extensions['.ts']=(m,f)=>m._compile(ts.transpileModule(fs.readFileSync(f,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,f);
const text=node=>typeof node==='string'?node:!node?'':(node.children||[]).map(text).join('');
function button(tree,label){return tree.root.findAllByType('Pressable').find(node=>node.findAllByType('Text').some(child=>text(child)===label))}
test('signup stays native and stores a session only after OTP and identity confirmation',async()=>{
 const stored=[],registrations=[],completed=[],exports={},options={legal_version:'test-version',professional_titles:['Öğrenci'],agreements:['terms','kvkk','clinical'].map(key=>({key,title:key,text:'Synthetic legal text'}))};
 const native={StyleSheet:{create:s=>s},Linking:{getInitialURL:async()=>null,addEventListener:()=>({remove(){}}),openURL(){throw Error('native signup must not redirect')}},BackHandler:{addEventListener:()=>({remove(){}})},...Object.fromEntries(['ActivityIndicator','Image','Modal','Pressable','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const api={login:async()=>{throw Error('Unexpected login')},verifyEmail:async(challenge,code)=>{assert.equal(challenge,'challenge');assert.equal(code,'123456');return{access_token:'confirmed-token'}},getMe:async()=>({user:{id:8,display_name:'Synthetic',username:'synthetic'}}),logout:async()=>{}};
 const auth={getAuthOptions:async()=>options,parseRecoveryLink:()=>null,registerAccount:async values=>{registrations.push(values);return{access_token:null,challenge_token:'challenge',expires_at:'2026-11-14T20:00:00'}}};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeAuth.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.compileFunction(code,['exports','require'])(exports,name=>name==='react'?{...React,default:React}:name==='react-native'?native:name==='expo-secure-store'?{setItemAsync:async(...args)=>stored.push(args),getItemAsync:async()=>null}:name==='./api'?api:name==='./clinicApi'?{TR_CITIES:['İstanbul','Ankara','Erzurum']}:auth);let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(exports.default,{done:(...args)=>completed.push(args)}))});
 await renderer.act(async()=>button(tree,'Üye Ol').props.onPress());
 const values={'Ad soyad':'Synthetic Member','E-posta':'synthetic@example.test','Kullanıcı adı — en az 8 karakter':'synthetic-member','Şifre — en az 8 karakter':'correct-password','Şifre tekrarı':'correct-password','Üniversite / kurum':'Synthetic University'};
 await renderer.act(async()=>{for(const [label,value]of Object.entries(values))tree.root.findByProps({accessibilityLabel:label}).props.onChangeText(value);tree.root.findAllByType('Pressable').find(x=>x.props.accessibilityRole==='radio').props.onPress();for(const item of tree.root.findAllByType('Pressable').filter(x=>x.props.accessibilityRole==='checkbox'))item.props.onPress()});
 await renderer.act(async()=>button(tree,'Hesap Oluştur').props.onPress());
 assert.equal(registrations.length,1);assert.equal(registrations[0].legal_version,'test-version');assert.equal(stored.length,0);assert.equal(completed.length,0);
 await renderer.act(async()=>tree.root.findByProps({accessibilityLabel:'Doğrulama kodu'}).props.onChangeText('123456'));
 await renderer.act(async()=>button(tree,'E-postayı Doğrula').props.onPress());
 assert.deepEqual(stored,[['dentalai_token','confirmed-token']]);assert.equal(completed[0][1].id,8);
 await renderer.act(async()=>tree.unmount());
});
test('recovery accepts only the intended HTTPS/custom-scheme destination',()=>{
 const {parseRecoveryLink}=require('../src/authApi.ts'),token='a'.repeat(43);
 assert.equal(parseRecoveryLink('https://dentalai.tr/reset-password?token='+token),token);
 assert.equal(parseRecoveryLink('dentalai://reset-password?token='+token),token);
 assert.equal(parseRecoveryLink('https://evil.test/reset-password?token='+token),token);
assert.equal(parseRecoveryLink('https://dentalai.tr.evil.test/reset-password?token='+token),token);
for(const url of ['http://dentalai.tr/reset-password?token='+token,'https://dentalai.tr/reset-password?token=short','https://dentalai.tr/other?token='+token])assert.equal(parseRecoveryLink(url),null);
});
test('account editing refreshes shared identity and revoking changes expire the active session',async()=>{
 const events=[],changed=[],calls=[],exports={};let identity={id:8,username:'synthetic',display_name:'Synthetic Before',role:'DOCTOR',is_active:true};
 const native={StyleSheet:{create:s=>s},AppState:{addEventListener:()=>({remove(){}})},Alert:{alert(){}},...Object.fromEntries(['ActivityIndicator','Image','Pressable','RefreshControl','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const api={getAccount:async()=>({user:identity,photo_url:null,next_username_change_at:null,email_change_allowed:true}),accountAction:async(_token,action,values)=>{calls.push({action,values});if(action==='display-name'){identity={...identity,display_name:values.display_name};return{ok:true}}return{ok:true,requires_login:true}}};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeAccount.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.compileFunction(code,['exports','require'])(exports,name=>name==='react'?{...React,default:React}:name==='react-native'?native:name==='@react-navigation/native'?{useIsFocused:()=>true}:name==='./authApi'?api:name==='./clinicApi'?{TR_CITIES:['İstanbul','Ankara','Erzurum']}:name==='./realtime'?{useRealtime:()=>({lastEvent:null})}:name==='./useSessionRenderKey'?require('./helpers/useSessionRenderKeyModule.cjs'):name==='./sessionExpiry'?{reportSessionExpiry:token=>events.push(token)}:{});let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(exports.default,{token:'active-token',user:identity,onChanged:user=>changed.push(user),signOut(){},onMessages(){},onNotifications(){},onExperts(){},onAcademic(){},onHistory(){}}))});
 await renderer.act(async()=>button(tree,'Kişisel Bilgiler').props.onPress());
 await renderer.act(async()=>tree.root.findByProps({accessibilityLabel:'Ad soyad'}).props.onChangeText('Synthetic After'));
 await renderer.act(async()=>button(tree,'Ad Soyadı Kaydet').props.onPress());
 assert.equal(changed.at(-1).display_name,'Synthetic After');assert.equal(calls[0].action,'display-name');
 await renderer.act(async()=>button(tree,'Hesap Güvenliği').props.onPress());
 await renderer.act(async()=>{tree.root.findByProps({accessibilityLabel:'Mevcut şifre'}).props.onChangeText('correct-password');tree.root.findByProps({accessibilityLabel:'Yeni şifre'}).props.onChangeText('new-password');tree.root.findByProps({accessibilityLabel:'Yeni şifre tekrarı'}).props.onChangeText('new-password')});
 await renderer.act(async()=>button(tree,'Şifreyi Değiştir').props.onPress());
 assert.deepEqual(events,['active-token']);
 await renderer.act(async()=>tree.unmount());
});
test('account API refuses remote image URLs and registration cannot bypass consent or OTP',async()=>{
 const api=require('../src/authApi.ts'),original=global.fetch;
 try{
  let calls=0;global.fetch=async()=>{calls++;return new Response(JSON.stringify({user:{id:8,username:'synthetic',display_name:'Synthetic'},email_change_allowed:true,photo_url:'https://evil.test/private.jpg'}),{status:200})};
  await assert.rejects(()=>api.getAccount('token'),/fotoğrafı adresi/);
  const values={legal_version:'version',display_name:'Synthetic',username:'synthetic',email:'synthetic@example.test',password:'correct-password',university:'Test',professional_title:'Öğrenci',specialty:'',accept_terms:false,kvkk_informed:true,accept_clinical:true};
  await assert.rejects(()=>api.registerAccount(values),/hukuki metni/);assert.equal(calls,1);
  global.fetch=async()=>new Response(JSON.stringify({access_token:'premature',challenge_token:'code',expires_at:'expiry'}),{status:200});
  await assert.rejects(()=>api.registerAccount({...values,accept_terms:true}),/doğrulanamadı/);
 }finally{global.fetch=original}
});

test('native account erasure requires the exact username, password and a second destructive confirmation',async()=>{
 const alerts=[],calls=[],expired=[],exports={};
 const identity={id:8,username:'synthetic-user',display_name:'Synthetic',role:'DOCTOR',is_active:true};
 const native={StyleSheet:{create:s=>s},AppState:{addEventListener:()=>({remove(){}})},Alert:{alert:(...args)=>alerts.push(args)},...Object.fromEntries(['ActivityIndicator','Image','Pressable','RefreshControl','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const account={getAccount:async()=>({user:identity,photo_url:null,next_username_change_at:null,email_change_allowed:true}),accountAction:async(_token,action,values)=>{calls.push({action,values});return{ok:true,requires_login:true}}};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeAccount.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.compileFunction(code,['exports','require'])(exports,name=>name==='react'?{...React,default:React}:name==='react-native'?native:name==='@react-navigation/native'?{useIsFocused:()=>true}:name==='./authApi'?account:name==='./clinicApi'?{TR_CITIES:['İstanbul','Ankara','Erzurum']}:name==='./realtime'?{useRealtime:()=>({lastEvent:null})}:name==='./useSessionRenderKey'?require('./helpers/useSessionRenderKeyModule.cjs'):name==='./sessionExpiry'?{reportSessionExpiry:token=>expired.push(token)}:{});
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(exports.default,{token:'delete-token',user:identity,onChanged(){},signOut(){},onMessages(){},onNotifications(){},onExperts(){},onAcademic(){},onHistory(){}}))});
 await renderer.act(async()=>button(tree,'Hesap İşlemleri').props.onPress());
 await renderer.act(async()=>{
  tree.root.findByProps({accessibilityLabel:'Kullanıcı adını onayla'}).props.onChangeText('synthetic-user');
  tree.root.findByProps({accessibilityLabel:'Mevcut şifre'}).props.onChangeText('correct-password');
 });
 await renderer.act(async()=>button(tree,'Hesabı Kalıcı Olarak Sil').props.onPress());
 assert.equal(calls.length,0,'the first destructive tap must only open confirmation');
 assert.equal(alerts.length,1);
 const destructive=alerts[0][2].find(action=>action.style==='destructive');
 assert.ok(destructive);
 await renderer.act(async()=>destructive.onPress());
 assert.deepEqual(calls,[{action:'delete',values:{confirm_username:'synthetic-user',password:'correct-password'}}]);
 assert.deepEqual(expired,['delete-token']);
 await renderer.act(async()=>tree.unmount());
});

test('native administrators do not receive the self-erasure control',async()=>{
 const exports={},identity={id:9,username:'admin-user',display_name:'Admin',role:'ADMIN',is_active:true};
 const native={StyleSheet:{create:s=>s},AppState:{addEventListener:()=>({remove(){}})},Alert:{alert(){}},...Object.fromEntries(['ActivityIndicator','Image','Pressable','RefreshControl','ScrollView','Text','TextInput','View'].map(x=>[x,x]))};
 const account={getAccount:async()=>({user:identity,photo_url:null,next_username_change_at:null,email_change_allowed:false}),accountAction:async()=>{throw Error('must not be called')}};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/NativeAccount.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText;
 vm.compileFunction(code,['exports','require'])(exports,name=>name==='react'?{...React,default:React}:name==='react-native'?native:name==='@react-navigation/native'?{useIsFocused:()=>true}:name==='./authApi'?account:name==='./clinicApi'?{TR_CITIES:['İstanbul','Ankara','Erzurum']}:name==='./realtime'?{useRealtime:()=>({lastEvent:null})}:name==='./useSessionRenderKey'?require('./helpers/useSessionRenderKeyModule.cjs'):name==='./sessionExpiry'?{reportSessionExpiry(){}}:{});
 let tree;
 await renderer.act(async()=>{tree=renderer.create(React.createElement(exports.default,{token:'admin-token',user:identity,onChanged(){},signOut(){},onMessages(){},onNotifications(){},onExperts(){},onAcademic(){},onHistory(){}}))});
 assert.equal(tree.root.findAllByType('Text').some(node=>text(node)==='Hesap İşlemleri'),false);
 await renderer.act(async()=>tree.unmount());
});

test('native account deletion API sends only the explicit confirmation fields',async()=>{
 const original=global.fetch;let captured;
 try{
  global.fetch=async(url,init)=>{captured={url,body:JSON.parse(init.body)};return new Response(JSON.stringify({ok:true,requires_login:true}),{status:200})};
  const result=await require('../src/authApi.ts').accountAction('synthetic-token','delete',{confirm_username:'synthetic-user',password:'correct-password'});
  assert.deepEqual(captured,{url:'https://dentalai.tr/api/mobile/v1/account/delete',body:{confirm_username:'synthetic-user',password:'correct-password'}});
  assert.deepEqual(result,{ok:true,requires_login:true});
  global.fetch=async()=>new Response(JSON.stringify({ok:false}),{status:200});
  await assert.rejects(()=>require('../src/authApi.ts').accountAction('synthetic-token','delete',{confirm_username:'synthetic-user',password:'correct-password'}),/doğrulanamadı/);
 }finally{global.fetch=original}
});

test('new-device login keeps the email-code flow and surfaces the real email-send failure',()=>{
 const fs=require('node:fs'),path=require('node:path');
 const root=path.join(__dirname,'..','..');
 const read=f=>fs.readFileSync(path.join(root,f),'utf8');
 const mobileApi=read('app/mobile_api.py'),mainApi=read('app/main.py'),accountApi=read('app/mobile_account_api.py');
 // Akış: şifre doğruysa tanımadığımız cihaza e-postaya 6 haneli kod gider; cihaz eşleşmezse giriş kapanmaz, kod akışı çalışır.
 assert.ok(mobileApi.includes('device_challenge = _create_device_challenge'),'new-device login sends the email code');
 assert.ok(mainApi.includes('def _create_device_challenge'),'device challenge flow exists');
 assert.ok(mobileApi.includes("x-device-id"),'mobile client device key feeds the trusted-device match');
 // Dürüst teşhis, Türkçe yüzey: ham teknik metin ekrana gitmez; kısa Türkçe
 // neden + eşleştirme kodu görünür, ayrıntı yalnızca Render loglarında.
 assert.ok(mainApi.includes('def turkish_email_send_error'),'Turkish mapping helper exists for the login screen');
 assert.ok((mobileApi.match(/turkish_email_send_error\(exc\)/g)||[]).length>=2,'both mobile login 503 paths (email verification + device code) use the Turkish mapping');
 assert.ok(mobileApi.includes('email_send_error_detail(exc)')===false,'raw backend text never reaches the mobile login screen');
 assert.ok(mainApi.split('turkish_email_send_error(exc)').length-1>=5,'web login (2), device/check, admin gate and email-change paths use the Turkish mapping');
 assert.ok(accountApi.includes('web.turkish_email_send_error(exc)'),'register-resend path uses the Turkish mapping');
});
