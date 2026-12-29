const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');

// V101 kullanıcı sözleşmeleri:
// 1) 'Klinik görseli büyütünce sağa sola yukarı aşağı kaydırabileyim' — iç içe
//    ScrollView zinciri yerine PanResponder pan + −/＋ zoom.
// 2) 'Görseli Sil kısmını Analiz için seçin yanına hizala, aynı satıra' — tek satır.
// 3) 'Onun altına 0'dan yüze giden bir kontrast barı' — aydınlatma/karartma
//    sadece görsel katman: dosya, kayıt ve AI analizi asla değişmez.
// 4) 'Diş şemasında yön kaydedilmiyor, hep orta geliyor; iki yerde var, biri
//    yeter' — kayıtlı yüzeyler diş açılınca geri yüklenir; bağımsız editör gitti.
// 5) 'Fikir öner kısmından Instagram profili butonunu çıkar' — tek giriş Sosyal
//    Diş Hekimliği kategorisinde kalır.

const read=file=>fs.readFileSync(path.join(__dirname,file),'utf8');
const media=read('../src/NativePatientMedia.tsx');
const chart=read('../src/NativeToothChart.tsx');
const foto=read('../src/NativeFotoFikir.tsx');
const app=fs.readFileSync(path.join(__dirname,'../App.tsx'),'utf8');

test('V101 media viewer pans in every direction with clamp and zoom buttons keep bounds',()=>{
 assert.match(media,/onMoveShouldSetPanResponder:\(_event,gesture\)=>panRefs\.current\.zoom>1&&Math\.abs\(gesture\.dx\)\+Math\.abs\(gesture\.dy\)>4/,'zoom>1 iken tek parmak pan devralır; zoom=1 iken sayfa kaydırması bozulmaz');
 assert.match(media,/onPanResponderGrant:\(\)=>\{panStart\.current=\{x:panRefs\.current\.x,y:panRefs\.current\.y\}\}/,'pan başlangıcı mevcut konumdan ölçülür');
 assert.match(media,/setPan\(\{x:Math\.min\(maxX,Math\.max\(-maxX,panStart\.current\.x\+gesture\.dx\)\),y:Math\.min\(maxY,Math\.max\(-maxY,panStart\.current\.y\+gesture\.dy\)\)\}\)/,'pan kenarları asla aşamaz (clamp)');
 assert.match(media,/transform:\[\{translateX:pan\.x\},\{translateY:pan\.y\}\]/,'görüntü translate ile taşınır (iç içe ScrollView YOK)');
 assert.doesNotMatch(media,/nestedScrollEnabled/,'V77 ic ice ScrollView zinciri tamamen kaldirildi');
 assert.match(media,/const changeZoom=\(delta:number\)=>\{const next=Math\.min\(4,Math\.max\(1,zoom\+delta\)\)/,'zoom düğmeleri sınırlar içinde kalır');
 assert.match(media,/setPan\(previous=>\(\{x:Math\.min\(maxX,Math\.max\(-maxX,previous\.x\)\),y:Math\.min\(maxY,Math\.max\(-maxY,previous\.y\)\)\}\)\)\}/,'zoom düşünce pan otomatik yeni sınırlara çekilir; zoom 1 iken pan otomatik sifirlanir');
 assert.match(media,/overflow:'hidden',alignItems:'center',justifyContent:'center'\}\}><View style=\{\{width:frameWidth\*zoom/,'büyüyen görüntü çerçeve ortasından büyür (kamera hissi)');
});

test('V101 delete button sits on the same row as the analysis checkbox',()=>{
 const rowStart=media.indexOf("☐ Analiz için seç");
 const rowEnd=media.indexOf('</View>',media.indexOf('Görseli Sil',rowStart));
 const row=media.slice(media.lastIndexOf('<View style={{flexDirection:',rowStart),rowEnd);
 assert.ok(rowStart>0&&rowEnd>rowStart,'analysis checkbox label exists');
 assert.ok(row.includes('Görseli Sil'),'delete button must live in the same row as the analysis checkbox');
 assert.ok(row.includes('justifyContent:'),'row aligns its children');
 assert.match(media,/confirmDelete\(preview\.id\),readOnly\|\|busy\|\|uncertain/,'delete contract preserved');
});

test('V101 exposure bar is hand-draggable, 0-100, and purely a visual layer',()=>{
 assert.match(media,/const \[pan,setPan\]=useState\(\{x:0,y:0\}\),\[exposure,setExposure\]=useState\(50\)/,'exposure defaults to the neutral 50');
 assert.match(media,/setExposure\(Math\.max\(0,Math\.min\(100,Math\.round\(\(pageX-origin\)\/width\*100\)\)\)\)/,'drag maps the finger to the 0-100 scale');
 assert.match(media,/onStartShouldSetPanResponder:\(\)=>true,\n  onMoveShouldSetPanResponder:\(\)=>true/,'the bar answers both taps and drags');
 assert.match(media,/backgroundColor:exposure<50\?'#000000':'#FFFFFF',opacity:exposure<50\?\(50-exposure\)\/50\*\.55:\(exposure-50\)\/50\*\.4/,'darken/black and lighten/white overlay has bounded opacity so the image never washes out');
 assert.match(media,/pointerEvents="none" style=\{\{position:'absolute',left:0,top:0,right:0,bottom:0/,'overlay never intercepts gestures');
 assert.match(media,/exposure!==50&&<View pointerEvents="none"/,'overlay only mounts when the bar moves away from neutral');
 assert.doesNotMatch(media,/setExposure\(.*upload|upload.*setExposure/,'exposure never triggers uploads');
 assert.match(media,/setPreview\(item\);setZoom\(1\);setPreviewOriginalReady\(false\);setPan\(\{x:0,y:0\}\);setExposure\(50\)/,'switching images resets pan and exposure');
 assert.match(media,/Aydınlatma \/ Karartma/,'the bar has a clear Turkish label');
 assert.match(media,/Sıfırla/,'the bar can be reset by hand');
 assert.match(media,/Görselin kendisi, kaydı ve AI analizi değişmez/,'the helper copy explains non-destructiveness');
});

test('V101 tooth chart rehydrates the saved direction and keeps a single surface editor',()=>{
 assert.match(chart,/const loadedToothSurfaces=\(detail:typeof d,tooth:string\):ToothSurfaceCode\[\]=>\(detail\?\.surfaces\|\|\[\]\)\.filter\(item=>item\.tooth_number===tooth\)\.map\(item=>item\.surface as ToothSurfaceCode\)/,'saved surface records load into the panel');
 assert.match(chart,/useEffect\(\(\)=>\{setSurfaces\(loadedToothSurfaces\(d,selected\)\)\},\[selected,patientId\]\)/,'reopening a tooth restores its saved direction');
 assert.match(chart,/setSurfaces\(loadedToothSurfaces\(d,tooth\)\)/,'manual tooth selection also starts from the saved records');
 assert.doesNotMatch(chart,/Yüzeyleri bağımsız düzenle/,'duplicate independent editor removed');
 assert.doesNotMatch(chart,/Yüzeyi Kaydet/,'duplicate save button removed');
 assert.equal((chart.match(/surfaceOptions\.map\(/g)||[]).length,1,'surface chips live in exactly ONE section');
 assert.match(chart,/surface=\{surfaces\[0\]\}/,'the caries mark follows the saved surface, not the default middle');
});

test('V101 Instagram stays in the social dentistry category and leaves the idea studio',()=>{
 assert.ok(app.includes('target:"InstagramProfile"'),'social category entry remains');
 assert.ok(app.includes('name="InstagramProfile" options={{title:"Instagram Profili"}}'),'screen route remains');
 assert.ok(!app.includes('onInstagram='),'studio no longer wires the duplicate entry');
 assert.ok(!foto.includes('Instagram Profili'),'studio card removed');
 assert.ok(!foto.includes('onInstagram'),'studio prop removed');
});
