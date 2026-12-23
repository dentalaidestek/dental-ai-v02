// Ana sayfa ⋮ penceresi bilgi sayfaları + profil destek kartı sözleşmeleri.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const src=f=>fs.readFileSync(require.resolve('../src/'+f),'utf8');
const app=fs.readFileSync(require('node:path').join(__dirname,'../App.tsx'),'utf8');
const legal=src('legalContent.ts');
const profile=src('NativePatientProfile.tsx');
const account=src('NativeAccount.tsx');
const infoPage=fs.readFileSync(require('node:path').join(__dirname,'../../app/templates/info_page.html'),'utf8');
const legalTexts=fs.readFileSync(require('node:path').join(__dirname,'../../app/legal_texts.py'),'utf8');

test('home three-dot window hosts the about/contact/rules/privacy pages',()=>{
 for(const entry of ['["Hakkımızda",()=>setInfoDoc(LEGAL_DOCS.about)]','["İletişim",()=>setInfoDoc(LEGAL_DOCS.contact)]','["Kullanım ve Topluluk Kuralları",()=>setInfoDoc(LEGAL_DOCS.rules)]','["Gizlilik",()=>setInfoDoc(LEGAL_DOCS.privacy)]'])
  assert.ok(app.includes(entry),'menu entry missing: '+entry);
 assert.match(app,/\{infoDoc&&<View style=\{\{position:"absolute"/);
 assert.match(app,/accessibilityLabel="Sayfayı kapat"/);
});

test('legal content mirrors the shipped web documents',()=>{
 for(const key of ['about','contact','rules','privacy'])
  assert.match(legal,new RegExp(`key:"${key}",title:"`));
 assert.match(legal,/destek@dentalai\.tr/);
 // Community rules must cover the requested conduct rules.
 for(const keyword of ['Hakaret','küfür','Taciz','Spam','yaptırım','Sorun Bildir'])
  assert.ok(legal.includes(keyword),'rules content must mention '+keyword);
});

test('patient profile hosts the quick actions grid; destek entry lives only in Destek Taleplerim',()=>{
 // 435950e1: quick actions grid is back on the patient profile.
 assert.ok(profile.includes('HIZLI İŞLEMLER'));
 // V70: Randevu/AI artık profilin içinde useNavigation ile çözülür —
 // PatientsEntry (tek ebeveyn) yolunda App.tsx'in 2 seviyeli root() tanımsız
 // olduğundan düğmeler sessizce çalışmıyordu (kullanıcı logu kök nedeni).
 assert.match(profile,/const actionHandlers=\{chart:actions\.chart,analysis:analysisAction,appointment:appointmentAction,treatment:newTreatment\};/);
 // V15 (d040129): hasta profilindeki destek kartı tamamen kaldırıldı — alan
 // donduruldu; destek girişi yalnızca Destek Taleplerim ekranında (V14 testi
 // bu geri almadan sonra güncellenmemişti ve fix dalında da kırmızıydı).
 assert.ok(!profile.includes('Destek Talebi Oluştur'),'patient profile must not host the destek entry (V15, d040129)');
 assert.match(app,/support:\(\)=>root\(\)\?\.navigate\("SupportRequests"\)/);
 assert.match(app,/\["Destek Taleplerim",\(\)=>nav\.navigate\("SupportRequests"\)\]/);
 assert.match(app,/title="Destek Talepleri" sub="Yardım ve destek" onPress=\{\(\)=>nav\.navigate\("SupportRequests"\)\}/);
});

test('web legal index and contact page expose the new documents',()=>{
 for(const href of ['/legal/community','/legal/about','/legal/contact'])
  assert.ok(infoPage.includes('href="'+href+'"'),'info page link missing: '+href);
 assert.ok(infoPage.includes('destek@dentalai.tr'));
 assert.ok(legalTexts.includes('"community"')&&legalTexts.includes('"about"')&&legalTexts.includes('"contact"'));
});


test('profile tab quick nav offers the support requests entry',()=>{
 assert.ok(app.includes('<Quick icon="messages" title="Destek Talepleri" sub="Yardım ve destek" onPress={()=>nav.navigate("SupportRequests")}/>'));
 // Account screen quick access still exposes the expert support route.
 assert.ok(account.includes("button('Uzmandan Destek Al',onExperts)"));
});
