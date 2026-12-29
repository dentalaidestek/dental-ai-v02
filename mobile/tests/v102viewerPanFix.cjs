const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');

// V102 KÖK NEDEN SÖZLEŞMESİ: V101'de pan çerçevesi sayfanın ScrollView'u İÇİNDEYDİ;
// Android'de ScrollView sürükleme jestini kendine alıyordu ve PanResponder hiç
// devreye giremiyordu — kullanıcı V100'de ÇALIŞAN aşağı/yukarı kaydırmayı da kaybetti
// ('önceden aşağı yukarı gidiyordu, sana sağa sola da gitsin dedik, ikisini de bozmuşsun').
// V102: çerçeve + zoom satırı ScrollView DIŞINDA kendi sabit alanında; zoom>1 iken
// dokunuşta responder alınır → dört yönlü pan gerçekten çalışır.

const media=fs.readFileSync(path.join(__dirname,'../src/NativePatientMedia.tsx'),'utf8');

test('V102 pan frame lives OUTSIDE the page ScrollView so the gesture can never be stolen',()=>{
 const fixedWrap=media.indexOf("alignItems:'center',width:'100%',paddingHorizontal:16,paddingTop:4");
 const frameIndex=media.indexOf('imagePanResponder.panHandlers');
 const zoomRow=media.indexOf('changeZoom(.5))');
 const pageScroll=media.indexOf("contentContainerStyle={{paddingHorizontal:16,paddingBottom:30,alignItems:'center'}}");
 assert.ok(fixedWrap>0,'çerçeve + zoom satırı için ScrollView DIŞI sabit kap bulunmalı');
 assert.ok(frameIndex>fixedWrap,'çerçeve bu sabit kap içinde açılmalı');
 assert.ok(zoomRow>0&&zoomRow<pageScroll,'zoom satırı çerçeveyle birlikte ScrollView DIŞINDA kalmalı');
 assert.ok(frameIndex>0&&pageScroll>0,'çerçeve ve meta ScrollView işaretleri mevcut olmalı');
 assert.ok(frameIndex<pageScroll,'KÖK DÜZELTME: pan çerçevesi meta ScrollView\'undan ÖNCE açılmalı — ScrollView içindeyken Android sürüklemeyi çalar ve pan HİÇBİR yönde çalışmaz (V101 hatası tam olarak buydu)');
 assert.equal((media.match(/contentContainerStyle=\{\{paddingHorizontal:16,paddingBottom:30,alignItems:'center'\}\}/g)||[]).length,1,'meta ScrollView tam bir kez açılmalı (kapanış korunur, açılış çerçeveden sonraya taşındı)');
});

test('V102 frame claims the responder at touch-down when zoomed',()=>{
 assert.match(media,/onStartShouldSetPanResponder:\(\)=>panRefs\.current\.zoom>1/,'zoom>1 iken dokunuş ANINDA responder alınır — jest kaçırılamaz (zoom=1 iken talep edilmez)');
});

test('V102 metadata and the exposure bar keep scrolling in their own ScrollView',()=>{
 const pageScroll=media.indexOf("contentContainerStyle={{paddingHorizontal:16,paddingBottom:30,alignItems:'center'}}");
 const meta=media.indexOf("{preview.media_type==='RADIOGRAPH'?'Röntgen':'Klinik fotoğraf'}");
 const exposure=media.indexOf('Görsel aydınlatma ölçüsü');
 assert.ok(meta>pageScroll,'meta bilgisi kayan kısımda kalmalı');
 assert.ok(exposure>pageScroll,'aydınlatma barı kayan kısımda kalmalı (kendi dokunma responder\'ı vardır, kaydırma çalmaz)');
});
