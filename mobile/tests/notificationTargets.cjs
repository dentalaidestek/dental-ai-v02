const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const ts=require('typescript');
require.extensions['.ts']=(module,filename)=>module._compile(ts.transpileModule(fs.readFileSync(filename,'utf8'),{fileName:filename,compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,filename);
const {resolveNativeNotificationTarget:resolve,resolveExpoPushTarget:resolvePush,socialNoticeOpensComments:opensComments}=require('../src/notificationTarget.ts');

test('canonical web consultation case links open the native case chat',()=>{
 for(const url of ['/expert-support/cases/42','/expert-support/cases/42/','/expert-support/cases/42?tab=messages','/expert-support/cases/42/messages','/consultations/42','/expert/consultations/42/messages','/cases/42'])
  assert.deepEqual(resolve(url),{kind:'navigate',route:{screen:'ConsultationChat',params:{id:42}}});
});

test('web consultation inbox links open the native inbox',()=>{
 assert.deepEqual(resolve('/consultations'),{kind:'navigate',route:{screen:'Consultations'}});
 assert.deepEqual(resolve('/expert/consultations?filter=active'),{kind:'navigate',route:{screen:'Consultations'}});
});

test('web expert directory and owned profile links map to their native screens',()=>{
 assert.deepEqual(resolve('/expert-support'),{kind:'navigate',route:{screen:'ExpertDirectory'}});
 assert.deepEqual(resolve('/expert-support/profile'),{kind:'navigate',route:{screen:'ExpertManagement'}});
});

test('web program reminder links open the native program',()=>{
 assert.deepEqual(resolve('/program'),{kind:'navigate',route:{screen:'Program'}});
 assert.deepEqual(resolve('/program?view=week'),{kind:'navigate',route:{screen:'Program'}});
});

test('patient links retain the selected patient identity in the nested native stack',()=>{
 assert.deepEqual(resolve('/patients/23'),{kind:'navigate',route:{screen:'Patients',params:{screen:'PatientDetail',params:{id:23}}}});
});

test('missing target URLs remain actionable as read-only notifications',()=>{
 assert.deepEqual(resolve(null),{kind:'none'});
 assert.deepEqual(resolve('   '),{kind:'none'});
});

test('unsupported routes are explicit instead of opening an unrelated screen',()=>{
 assert.deepEqual(resolve('/support-request'),{kind:'navigate',route:{screen:'SupportRequests',params:{}}});
 assert.deepEqual(resolve('/admin'),{kind:'unsupported',path:'/admin'});
});

test('external, protocol-relative and control-character targets are rejected',()=>{
 for(const url of ['https://evil.example','//evil.example/path','/\\evil.example','/program\u0000'])
  assert.equal(resolve(url).kind,'unsupported');
});

test('malformed or oversized identifiers never become navigation params',()=>{
 for(const url of ['/expert-support/cases/0','/expert-support/cases/9007199254740992','/patients/abc','/patients/999999999999999999999'])
  assert.equal(resolve(url).kind,'unsupported');
});

test('notification screen resolves the web route before marking it read',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../src/ModernScreens.tsx'),'utf8');
 const start=source.indexOf('async function open(item:any){');
 const end=source.indexOf('\n }',start);
 const open=source.slice(start,end);
 assert.ok(open.indexOf('resolveNativeNotificationTarget(item.target_url)')>=0);
 assert.ok(open.indexOf('target.kind==="unsupported"')<open.indexOf('markNotificationRead(token,item.id)'));
 assert.ok(open.includes('Bu bildirimin hedef sayfası mobil uygulamada yok'));
});

test('support notification links retain a validated ticket id for native conversation detail',()=>{
 for(const url of ['/support-request?ticket_id=42','/support-request/?from=notice&ticket_id=42','/support-request?ticket_id=%34%32#conversation'])
  assert.deepEqual(resolve(url),{kind:'navigate',route:{screen:'SupportRequests',params:{ticketId:42}}});
 assert.deepEqual(resolve('/support-request?from=notice'),{kind:'navigate',route:{screen:'SupportRequests',params:{}}});
});

test('malformed support ticket identifiers never become native navigation parameters',()=>{
 for(const url of ['/support-request?ticket_id=0','/support-request?ticket_id=abc','/support-request?ticket_id=9007199254740992','/support-request?ticket_id=%ZZ'])
  assert.deepEqual(resolve(url),{kind:'unsupported',path:'/support-request'});
});

test('Expo notification payloads navigate only to allowlisted native screens',()=>{
 assert.deepEqual(resolvePush({kind:'notification',notice_id:42}),{
  kind:'navigate',route:{screen:'Notifications',params:{noticeId:42}}
 });
 assert.deepEqual(resolvePush({kind:'consultation',case_id:73}),{
  kind:'navigate',route:{screen:'ConsultationChat',params:{id:73}}
 });
});

test('malformed, zero, unsafe and unknown Expo push payloads never navigate',()=>{
 for(const value of [
  null,[], 'https://evil.example',
  {kind:'notification',notice_id:0},
  {kind:'notification',notice_id:'9007199254740992'},
  {kind:'consultation',case_id:-1},
  {kind:'consultation',case_id:'abc'},
  {kind:'patient',patient_id:23},
 ]) assert.equal(resolvePush(value).kind,'unsupported');
});

test('push notification deep links request the exact owner-scoped notice before opening it',()=>{
 const api=fs.readFileSync(path.join(__dirname,'../src/modernApi.ts'),'utf8');
 const screens=fs.readFileSync(path.join(__dirname,'../src/ModernScreens.tsx'),'utf8');
 const backend=fs.readFileSync(path.join(__dirname,'../../app/mobile_api.py'),'utf8');
 assert.ok(api.includes('getNotifications=async(t:string,noticeId?:number)'));
 assert.ok(api.includes('"?notice_id="+encodeURIComponent(noticeId)'));
 assert.ok(screens.includes('getNotifications(token,noticeId)'));
 assert.ok(screens.includes('initialNoticeId'));
 assert.ok(backend.includes('AdminNotice.id == notice_id'));
 assert.ok(backend.includes('AdminNotice.user_id == user.id'));
});

test('V90: sosyal beğeni/yorum bildirim hedefi uzman profilini ve gönderiyi açar',()=>{
 // Backend beğeni/yorum bildirimlerinde target_url bu biçimdedir
 // (expert_social_api.py): /expert-support/expert/{author_id}?post={post_id}
 for(const url of ['/expert-support/expert/7?post=42','/expert-support/expert/7/?post=42'])
  assert.deepEqual(resolve(url),{kind:'navigate',route:{screen:'ExpertProfile',params:{id:7,postId:42}}});
 assert.deepEqual(resolve('/expert-support/expert/7'),{kind:'navigate',route:{screen:'ExpertProfile',params:{id:7}}});
 // Bozuk/oversized kimlikler parametre olamaz.
 for(const url of ['/expert-support/expert/abc?post=42','/expert-support/expert/0?post=42','/expert-support/expert/9007199254740992?post=42','/expert-support/expert/7?post=abc','/expert-support/expert/7?post=0'])
  assert.equal(resolve(url).kind,'unsupported');
});

test('V90: yorum bildirimi yorum panelini açar; beğeni bildirimi yalnız gönderiyi gösterir',()=>{
 assert.equal(opensComments('SOCIAL_COMMENT'),true,'gönderi yorumu paneli açar');
 assert.equal(opensComments('social_comment_reply'),true,'yorum yanıtı paneli açar');
 assert.equal(opensComments('SOCIAL_POST_LIKE'),false,'gönderi beğenisi yalnız gönderiyi gösterir');
 assert.equal(opensComments('SOCIAL_COMMENT_LIKE'),false,'yorum beğenisi yalnız gönderiyi gösterir');
 assert.equal(opensComments(undefined),false);
 assert.equal(opensComments(42),false);
 assert.equal(opensComments(''),false);
});
