// Foto Fikir mobil stüdyosu: net üç adımlı akış — 1 Konu (fikirler + karusel
// metinleri), 2 Görünüm (stil + adım yazma + üretim), 3 Görseller (sonuçlar,
// galeriye kaydetme). Her adım tek işi yapar; sonuçlar yalnızca 3. adımda
// gösterilir, böylece stil seçerken "görseller hazır" uyarısı karışmaz.
import React,{useCallback,useEffect,useRef,useState}from"react";
import{ActivityIndicator,Image,Modal,Pressable,ScrollView,Text,TextInput,View}from"react-native";
import*as FileSystem from"expo-file-system/legacy";
import*as MediaLibrary from"expo-media-library";
import*as Sharing from"expo-sharing";
import{
 ffImageSource,getFFBootstrap,suggestFFIdeas,prepareFFSlides,checkFFMevzuat,
 generateFFImages,
 getFFReelsPlan,getFFHistory,ffErrorCopy,normalizeFFError,
 type FFBootstrap,FFIdea,FFSlide,FFMevzuatResult,FFReelsPlan,FFReelsShot,FFJob,FFStyleRecommendation,FFCreativeAudit,
}from"./fotoFikirApi";

const C={navy:"#071B35",bg:"#F5F7FA",white:"#FFF",text:"#102033",muted:"#718096",line:"#E5EAF0",soft:"#EEF3F8",green:"#16803C",red:"#B42318"};
const card={backgroundColor:C.white,borderRadius:18,borderWidth:1,borderColor:C.line,padding:16,marginBottom:12} as any;
const FF_TONES=[["bilgilendirici","Bilgilendirici"],["samimi","Samimi"],["profesyonel","Profesyonel"],["eğitici","Eğitici"]];
const FF_LEVEL_COLORS:Record<string,{bg:string;fg:string}>={OK:{bg:"#ECFDF5",fg:"#047857"},DIKKAT:{bg:"#FFF7ED",fg:"#C2410C"},DİKKAT:{bg:"#FFF7ED",fg:"#C2410C"},KALDIR:{bg:"#FEF2F2",fg:"#B91C1C"}};
function Btn({title,onPress,disabled=false,primary=false}:{title:string;onPress:()=>void;disabled?:boolean;primary?:boolean}){return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.btn,primary&&{backgroundColor:C.navy},disabled&&{opacity:.5}]}><Text style={[s.btnT,primary&&{color:C.white}]}>{title}</Text></Pressable>}
function Chip({label,active,onPress}:{label:string;active:boolean;onPress:()=>void}){return <Pressable accessibilityRole="button" accessibilityState={{selected:active}} onPress={onPress} style={{paddingVertical:7,paddingHorizontal:12,borderRadius:16,borderWidth:1,borderColor:active?C.navy:C.line,backgroundColor:active?C.navy:C.white,marginRight:8,marginBottom:8}}><Text style={{color:active?C.white:C.navy,fontSize:12,fontWeight:"700"}}>{label}</Text></Pressable>}
function LevelBadge({level}:{level:string}){const v=FF_LEVEL_COLORS[level]||{bg:C.soft,fg:C.navy};return <Text style={{fontSize:10,fontWeight:"800",color:v.fg,backgroundColor:v.bg,paddingHorizontal:8,paddingVertical:4,borderRadius:10}}>{level==="DIKKAT"?"DİKKAT":level}</Text>}
function Section({title,open,onToggle,children}:{title:string;open:boolean;onToggle:()=>void;children:React.ReactNode}){return <View style={card}>
 <Pressable accessibilityRole="button" accessibilityState={{expanded:open}} onPress={onToggle} style={s.row}><Text style={s.title}>{title}</Text><Text style={{color:C.navy,fontWeight:"800"}}>{open?"⌃":"⌄"}</Text></Pressable>
 {open&&<View style={{marginTop:10}}>{children}</View>}
</View>;}

export default function NativeFotoFikir({token,onInstagram}:{token:string;onInstagram?:()=>void}){
 const activeToken=useRef(token);if(activeToken.current!==token)activeToken.current=token;
 const[boot,setBoot]=useState<FFBootstrap|null>(null),[bootErr,setBootErr]=useState("");const[bootRetry,setBootRetry]=useState(0);
 const[step,setStep]=useState(1);
 const[topic,setTopic]=useState(""),[ideas,setIdeas]=useState<FFIdea[]>([]),[ideaTips,setIdeaTips]=useState<string[]>([]),[ideaAudit,setIdeaAudit]=useState<FFCreativeAudit|null>(null);
 const[ideaPicked,setIdeaPicked]=useState<Record<number,boolean>>({});
 const[ideaBusy,setIdeaBusy]=useState(false),[slideBusy,setSlideBusy]=useState(false);
 const[slideCount,setSlideCount]=useState(5),[tone,setTone]=useState("bilgilendirici");
 const[slides,setSlides]=useState<FFSlide[]>([]);
 const[mevzuat,setMevzuat]=useState<Record<number,FFMevzuatResult>>({}),[disclaimer,setDisclaimer]=useState(""),[mevSummary,setMevSummary]=useState("");
 const[mevBusy,setMevBusy]=useState(false),[flowErr,setFlowErr]=useState("");
 const[styleId,setStyleId]=useState(""),[includeName,setIncludeName]=useState(true);
 const[genBusy,setGenBusy]=useState(false),[gallery,setGallery]=useState<Array<{path:string;caption:string}>>([]);
 const[genNote,setGenNote]=useState(""),[genNoteKind,setGenNoteKind]=useState<"ok"|"partial"|"fail">("ok"),[retryCount,setRetryCount]=useState(0),[genTips,setGenTips]=useState<string[]>([]),[recommendation,setRecommendation]=useState<FFStyleRecommendation|null>(null),[audit,setAudit]=useState<FFCreativeAudit|null>(null);
 // Son üretim isteği: kısmi/tam başarısızlıkta yalnızca eksik slaytlarla
 // 3. adımda yeniden denemek için saklanır; hazır olanlar için kota ikinci
 // kez yakılmaz.
 const lastGen=useRef<{topic:string;slides:FFSlide[];captions:string[];includeName:boolean}|null>(null);
 const[dlBusy,setDlBusy]=useState<Record<number,boolean>>({}),[dlErr,setDlErr]=useState<Record<number,string>>({}),[dlOk,setDlOk]=useState<Record<number,string>>({});
 const[reelsOpen,setReelsOpen]=useState(false),[reelsTopic,setReelsTopic]=useState(""),[reelsBusy,setReelsBusy]=useState(false),[reels,setReels]=useState<FFReelsPlan|null>(null),[reelsErr,setReelsErr]=useState("");
 const[histOpen,setHistOpen]=useState(false),[histBusy,setHistBusy]=useState(false),[histErr,setHistErr]=useState(""),[jobs,setJobs]=useState<FFJob[]>([]);
 const[preview,setPreview]=useState<string|null>(null);
 const[carouselWidth,setCarouselWidth]=useState(0),[slideIndex,setSlideIndex]=useState(0);
 useEffect(()=>{
  let alive=true;
  setBoot(null);setBootErr("");setIdeas([]);setIdeaTips([]);setIdeaAudit(null);setIdeaPicked({});setSlides([]);setMevzuat({});setMevSummary("");setGallery([]);setDlBusy({});setDlErr({});setDlOk({});setReels(null);setJobs([]);setStep(1);setStyleId("");setTopic("");setGenNote("");setGenNoteKind("ok");setRetryCount(0);setGenTips([]);setRecommendation(null);setAudit(null);setSlideIndex(0);lastGen.current=null;
  void(async()=>{try{
   const data=await getFFBootstrap(token);
   if(!alive||activeToken.current!==token)return;
   setBoot(data);setStyleId(data.styles[0]?.id||"");
  }catch(e){if(alive&&activeToken.current===token)setBootErr(normalizeFFError("bootstrap",e).message)}})();
  return()=>{alive=false};
 },[token,bootRetry]);
 const quota=boot?.quota;
 const pickedCount=ideas.filter((_,index)=>ideaPicked[index]).length;
 const refreshHistory=useCallback(async()=>{
  setHistBusy(true);setHistErr("");
  try{const r=await getFFHistory(token);if(activeToken.current===token)setJobs(r.jobs)}
  catch(e){if(activeToken.current===token)setHistErr(normalizeFFError("history",e).message)}
  finally{if(activeToken.current===token)setHistBusy(false)}
 },[token]);
 async function suggestIdeas(){if(ideaBusy)return;setIdeaBusy(true);setFlowErr("");
  try{const r=await suggestFFIdeas(token,topic);if(activeToken.current!==token)return;
   setIdeas(r.ideas||[]);setIdeaTips(r.tips||[]);setIdeaAudit(r.creative_audit||null);setIdeaPicked({})}
  catch(e){if(activeToken.current===token)setFlowErr(normalizeFFError("ideas",e).message)}
  finally{if(activeToken.current===token)setIdeaBusy(false)}}
 async function makeSlides(topicOverride?:string){if(slideBusy)return;setSlideBusy(true);setFlowErr("");
  // Konu boşsa seçili fikirlerden ilki slayt konusu olur; "Slayt metinlerini
  // hazırla" böylece fikir seçilmişken de çalışır.
  const chosen=(topicOverride??topic).trim()||ideas.find((_,index)=>ideaPicked[index])?.title.trim()||"";
  try{if(!chosen)throw new Error("Önce bir konu yazın veya fikir seçin.");
   const r=await prepareFFSlides(token,chosen,slideCount,tone);if(activeToken.current!==token)return;
   setSlides(r.slides||[]);setMevzuat({});setMevSummary("")}
  catch(e){if(activeToken.current===token)setFlowErr(normalizeFFError("slides",e).message)}
  finally{if(activeToken.current===token)setSlideBusy(false)}}
 async function runMevzuat(){if(mevBusy||!slides.length)return;setMevBusy(true);setFlowErr("");
  try{const r=await checkFFMevzuat(token,slides.map(slide=>(slide.headline+" "+slide.body).trim()));
   if(activeToken.current!==token)return;
   const map:Record<number,FFMevzuatResult>={};let removeCount=0,warnCount=0;
   for(const row of r.results||[]){map[row.index]=row;if(row.level==="KALDIR")removeCount++;else if(row.level==="DIKKAT")warnCount++}
   setMevzuat(map);setDisclaimer(r.disclaimer||"");
   const parts:string[]=[];
   if(removeCount)parts.push(removeCount+" metin kaldırılmalı");
   if(warnCount)parts.push(warnCount+" metin dikkat gerektiriyor");
   setMevSummary(parts.length?"Kontrol tamamlandı: "+parts.join(", ")+".":"Kontrol tamamlandı: sorun bulunmadı.")}
  catch(e){if(activeToken.current===token)setFlowErr(normalizeFFError("mevzuat",e).message)}
  finally{if(activeToken.current===token)setMevBusy(false)}}
 // Üretim sonucu her zaman 3. adıma taşır: stil seçimi (2) ile sonuç listesi
 // (3) hiçbir zaman aynı ekranda karşılaşmaz.
 type GenRequest={topic:string;slides:FFSlide[];captions:string[];includeName:boolean};
 function applyGenerateResult(previousLength:number,images:string[],styleLabel:string,request:GenRequest,result:any){
  const made=images.filter((p:string)=>typeof p==="string").length;
  const total=request.slides.length;
  const sn=typeof result.uretim_ms==="number"?" ("+(result.uretim_ms/1000).toFixed(1)+" sn)":"";
  // Eksik kartların indeks listesi üretim yanıtında gelir; bayat sürümde
  // indeks yoksa güvenli tarafta tüm istek yeniden denenir.
  const known=Array.isArray(result.failed_indices);
  const failed:number[]=(known&&result.failed_indices.length)?result.failed_indices:(result.skipped?request.slides.map((_:FFSlide,index:number)=>index):[]);
  const successIndices=request.slides.map((_:FFSlide,index:number)=>index).filter((index:number)=>!failed.includes(index));
  lastGen.current=failed.length?{topic:request.topic,slides:failed.map(index=>request.slides[index]).filter(Boolean),captions:failed.map(index=>request.captions[index]||"").filter(Boolean),includeName:request.includeName}:null;
  setGallery(previous=>[...previous,...images.filter((p:string)=>typeof p==="string").map((p:string,index:number)=>({path:p,caption:((successIndices[index]!==undefined?request.captions[successIndices[index]]:"")||"Görsel "+(previousLength+index+1))+(styleLabel?" — "+styleLabel:"")}))]);
  setSlideIndex(previousLength);
  setBoot(state=>state?{...state,quota:result.quota}:state);refreshHistory();
  setRecommendation(result.style_recommendation||result.suggestion||null);
  setGenTips(result.tips||[]);setAudit(result.creative_audit||null);
  setRetryCount(result.skipped||0);
  // Dürüst sonuç bildirimi: hazır/eksik/üretilemedi üç durumu; "hazır" yalnızca
  // üretilen görseller için söylenir, eksikse aynı ekranda buton sunulur.
  if(!made){setGenNoteKind("fail");setGenNote("Görseller üretilemedi"+sn+": görsel sağlayıcısı şu anda yanıt vermedi. Kota harcanmadı; tekrar deneyin.")}
  else if(result.skipped){setGenNoteKind("partial");setGenNote(made+"/"+total+" görsel hazır"+sn+" — "+result.skipped+" slayt üretilemedi. Eksikleri yeniden üretebilirsin.")}
  else{setGenNoteKind("ok");setGenNote(made+" görsel hazır"+sn+" ve galeriye eklendi.")}
  setStep(3);
 }
 async function generateFromIdeas(){
  if(genBusy)return;
  const picked=ideas.filter((_,index)=>ideaPicked[index]);
  if(!picked.length)return;
  setGenBusy(true);setFlowErr("");setGenNote("");
  const request:GenRequest={topic:topic.trim()||picked[0].title,slides:picked.map(idea=>({headline:idea.title.slice(0,120),body:((idea.angle||"")+" "+(idea.hook||"")).trim().slice(0,220)})),captions:picked.map(idea=>"Fikir: "+idea.title),includeName};
  try{
   const r=await generateFFImages(token,{topic:request.topic,styleId,slides:request.slides,includeName});
   if(activeToken.current!==token)return;
   applyGenerateResult(gallery.length,r.images||[],r.style||styleId,request,r);
  }catch(e){if(activeToken.current===token){setFlowErr(normalizeFFError("generate",e).message);lastGen.current=request;setRetryCount(request.slides.length);setGenNoteKind("fail");setGenNote("İstek tamamlanamadı; 'Tekrar dene' ile yeniden deneyin.")}}
  finally{if(activeToken.current===token)setGenBusy(false)}}
 async function generate(){if(genBusy)return;setGenBusy(true);setFlowErr("");setGenNote("");
  const request:GenRequest={topic,slides,captions:slides.map((_:FFSlide,index:number)=>"Slayt "+(index+1)),includeName};
  try{const r=await generateFFImages(token,{topic,styleId,slides,includeName});
   if(activeToken.current!==token)return;
   applyGenerateResult(gallery.length,r.images||[],r.style||styleId,request,r);
  }catch(e){if(activeToken.current===token){setFlowErr(normalizeFFError("generate",e).message);lastGen.current=request;setRetryCount(request.slides.length);setGenNoteKind("fail");setGenNote("İstek tamamlanamadı; 'Tekrar dene' ile yeniden deneyin.")}}
  finally{if(activeToken.current===token)setGenBusy(false)}}
 // Eksik slaytlar için yeniden üretim: yalnızca başarısız slaytlar istenir,
 // yeni görseller mevcut galerinin sonuna eklenir; hazır olanlar için ikinci
 // kez kota yakılmaz.
 async function retryGenerate(){
  if(genBusy)return;
  const request=lastGen.current;
  if(!request||!request.slides.length)return;
  setGenBusy(true);setFlowErr("");setGenNote("");
  try{
   const r=await generateFFImages(token,{topic:request.topic,styleId,slides:request.slides,includeName:request.includeName});
   if(activeToken.current!==token)return;
   applyGenerateResult(gallery.length,r.images||[],r.style||styleId,request,r);
  }catch(e){if(activeToken.current===token){setFlowErr(normalizeFFError("generate",e).message);setGenNoteKind("fail");setGenNote("İstek tamamlanamadı; 'Tekrar dene' ile yeniden deneyin.")}}
  finally{if(activeToken.current===token)setGenBusy(false)}}
 function produce(){if(pickedCount>0)return void generateFromIdeas();return void generate()}
 const canProduce=!!styleId&&!genBusy&&(pickedCount>0||!!slides.length||!!topic.trim());
 // Görsel başına kaydetme: dosya önbelleğe yetkili başlıkla iner; galeri izni
 // varsa MediaLibrary ile Galeri'ye yazılır, izin yoksa paylaş sayfası açılır
 // (kullanıcı oradan da kaydedebilir). Hata ekrana dost cümle olarak yansır.
 async function downloadImage(index:number,item:{path:string;caption:string},forceShare=false){
  if(dlBusy[index])return;
  setDlBusy(old=>({...old,[index]:true}));setDlErr(old=>({...old,[index]:""}));setDlOk(old=>({...old,[index]:""}));
  try{
   const source=ffImageSource(token,item.path);
   const uri=String(source.uri);
   const kind=uri.startsWith("data:")
    ?(/^data:image\/(png|jpe?g|webp)/i.exec(uri)?.[1]??"png").toLowerCase()
    :(/\.(png|jpe?g|webp)(?:[?#]|$)/i.exec(uri)?.[1]??"png").toLowerCase();
   const ext=kind==="jpeg"?"jpg":kind;
   const mime=ext==="jpg"?"image/jpeg":ext==="webp"?"image/webp":"image/png";
   const target=(FileSystem.cacheDirectory||"")+"foto-fikir-"+Date.now()+"-"+(index+1)+"."+ext;
   let fileUri:string;
   if(uri.startsWith("data:")){
    const comma=uri.indexOf(",");
    await FileSystem.writeAsStringAsync(target,comma>=0?uri.slice(comma+1):"",{encoding:FileSystem.EncodingType.Base64});
    fileUri=target;
   }else{
    const options=source.headers?{headers:source.headers}:{};
    const result=await FileSystem.downloadAsync(uri,target,options);
    if(result.status>=400)throw new Error("indirme başarısız");
    fileUri=result.uri;
   }
   let saved=false;
   if(!forceShare){
    try{
     const permission=await MediaLibrary.requestPermissionsAsync();
     if(permission?.granted){await MediaLibrary.saveToLibraryAsync(fileUri);saved=true}
    }catch{saved=false}
   }
   if(saved)setDlOk(old=>({...old,[index]:"Galeriye kaydedildi"}));
   else{
    if(!(await Sharing.isAvailableAsync()))throw new Error("paylaşım kullanılamıyor");
    await Sharing.shareAsync(fileUri,{mimeType:mime,dialogTitle:forceShare?"Görseli paylaş":"Görseli indir",UTI:"public.image"});
    setDlOk(old=>({...old,[index]:forceShare?"Paylaş sayfası açıldı.":"Paylaş sayfası açıldı; galeriye kaydetmeyi seçebilirsin."}));
   }
  }catch(e){
   if(activeToken.current===token)setDlErr(old=>({...old,[index]:ffErrorCopy("download")}));
  }finally{if(activeToken.current===token)setDlBusy(old=>({...old,[index]:false}))}
 }
 async function saveAllImages(){
  for(let index=0;index<gallery.length;index++){
   if(dlOk[index]||dlErr[index])continue;
   await downloadImage(index,gallery[index]);
  }
 }
 async function loadReels(){if(reelsBusy)return;setReelsBusy(true);setReelsErr("");
  try{const r=await getFFReelsPlan(token,reelsTopic);if(activeToken.current===token)setReels(r)}
  catch(e){if(activeToken.current===token)setReelsErr(normalizeFFError("reels",e).message)}
  finally{if(activeToken.current===token)setReelsBusy(false)}}
 const senaryoRows=((reels?.senaryo||[]) as Array<{aralik:string;metin:string;shot:FFReelsShot|string}>).map(row=>({...row,shot:typeof row.shot==="string"?row.shot:[row.shot.plan,row.shot.kamera,row.shot.hareket,row.shot.isik,row.shot.overlay,row.shot.ses_ritim].filter(value=>typeof value==="string"&&value.trim()).join(" · ")}));
 // Adım çipleri: geriye her zaman serbest; 3. adıma ileri yalnızca üretilmiş
 // görsel varken açılır. Böylece boş sonuç ekranı hiç görünmez.
 const stepChip=(number:number,title:string)=>(
  <Pressable key={number} accessibilityRole="button" accessibilityLabel={"Adım "+number+": "+title} onPress={()=>{if(step>number||(number===3&&gallery.length>0))setStep(number)}} style={{flexDirection:"row",alignItems:"center",gap:6,flex:1,paddingVertical:8,paddingHorizontal:10,borderRadius:12,borderWidth:1,borderColor:step===number?C.navy:C.line,backgroundColor:step===number?C.navy:C.white,opacity:step===number?1:step>number?1:number===3&&gallery.length>0?1:.55}}>
   <Text style={{fontSize:11,fontWeight:"800",color:step===number?C.white:C.navy}}>{number}</Text>
   <Text style={{fontSize:12,fontWeight:"700",color:step===number?C.white:C.text}} numberOfLines={1}>{title}</Text>
  </Pressable>);
 const slideReady=!!topic.trim()||pickedCount>0;
 const activeIndex=Math.min(slideIndex,Math.max(0,gallery.length-1));
 const previewKey=preview===null?-1:gallery.findIndex(g=>g.path===preview);
 const pickedTitles=ideas.filter((_,index)=>ideaPicked[index]).map(idea=>idea.title);
 return <ScrollView style={s.page} contentContainerStyle={s.pad}>
  <Text style={s.big}>Foto Fikir</Text>
  <Text style={s.muted}>{boot?.profile.display_name||"Hekim"} · Bu ay {quota?quota.used:0}/{quota?quota.limit:30} görsel</Text>
  <View style={{flexDirection:"row",gap:8,marginTop:12,marginBottom:12}}>{stepChip(1,"Konu")}{stepChip(2,"Görünüm")}{stepChip(3,"Görseller")}</View>
  {!!boot?.mock&&<View style={[card,{backgroundColor:"#FFF7ED",borderColor:"#F2C48D"}]}><Text style={{color:"#C2410C",fontSize:12,fontWeight:"700"}}>Örnek çıktı (mock) modu etkin: içerikler örnek olarak üretilir ve gerçek üretime göre farklılık gösterebilir.</Text></View>}
  {!!boot?.engine&&!boot.engine.mock&&(!boot.engine.text||!boot.engine.image)&&<View style={[card,{backgroundColor:"#FFF7ED",borderColor:"#F2C48D"}]}><Text style={{color:"#C2410C",fontSize:12,fontWeight:"700"}}>{!boot.engine.text&&!boot.engine.image?"İçerik motoru şu anda kapalı: öneriler ve görsel üretimi çalışmayabilir. Kısa süre sonra tekrar deneyin.":!boot.engine.text?"Fikir motoru şu anda kapalı: öneri alınamayabilir.":"Görsel motoru şu anda kapalı: görsel üretimi başarısız olabilir."}</Text></View>}
  {!!bootErr&&<View style={card}><Text style={{color:C.red}}>{bootErr}</Text><Btn title="Tekrar dene" onPress={()=>{setBootErr("");setBootRetry(v=>v+1)}}/></View>}
  {!!flowErr&&<View style={[card,{borderColor:"#F2C48D",backgroundColor:"#FFF7ED"}]}><Text style={{color:"#C2410C",fontSize:12,fontWeight:"700"}}>{flowErr}</Text></View>}
  {step===1&&<View style={card}>
   <Text style={s.title}>1. Konu</Text>
   <Text style={s.meta}>Paylaşım konunu yaz ya da sana fikir önerelim.</Text>
   <TextInput accessibilityLabel="Foto Fikir konusu" style={s.input} value={topic} onChangeText={setTopic} placeholder="Konu yazın (ör. diş fırçalama alışkanlıkları)" placeholderTextColor={C.muted} maxLength={200}/>
   <Btn title={ideaBusy?"Fikirler hazırlanıyor…":"Fikir öner"} disabled={ideaBusy} onPress={()=>void suggestIdeas()}/>
   {!!ideas.length&&<Text style={[s.meta,{fontWeight:"800",color:C.text,marginTop:12}]}>Fikirler — üretmek istediklerini seç:</Text>}
   {ideas.map((idea,index)=>{
    const picked=!!ideaPicked[index];
    return <Pressable key={index} accessibilityRole="checkbox" accessibilityState={{checked:picked}} accessibilityLabel={"Fikir seç: "+idea.title} onPress={()=>setIdeaPicked(old=>({...old,[index]:!old[index]}))} style={{borderRadius:14,borderWidth:1,borderColor:picked?C.navy:C.line,backgroundColor:picked?C.soft:C.white,padding:12,marginBottom:8,flexDirection:"row",gap:10,alignItems:"flex-start",marginTop:index?0:8}}>
     <View style={{width:22,height:22,borderRadius:7,borderWidth:2,borderColor:picked?C.navy:C.muted,backgroundColor:picked?C.navy:C.white,marginTop:2}}/>
     <View style={{flex:1}}>
      <Text style={{fontSize:14,fontWeight:"800",color:C.text}}>{idea.title}</Text>
      {!!idea.angle&&<Text style={s.meta}>{idea.angle}</Text>}
      {!!idea.hook&&<Text style={s.meta}>{"Giriş cümlesi: "+idea.hook}</Text>}
     </View>
    </Pressable>})}
   {!!pickedCount&&<Btn title={"Görsel Oluştur ("+pickedCount+" fikir)"} disabled={genBusy} primary onPress={()=>setStep(2)}/>}
   {!!pickedCount&&<Text style={s.meta}>Seçtiğin her fikir için bir görsel üretilir; stil seçtikten sonra sonuçlar 3. adımda listelenir.</Text>}
   {!!ideaAudit&&typeof ideaAudit.score==="number"&&<View style={{borderWidth:1,borderColor:C.line,borderRadius:13,backgroundColor:C.soft,padding:12,marginTop:10}}>
    <Text style={{fontSize:14,fontWeight:"900",color:C.navy}}>İçerik puanı: {ideaAudit.score}/{ideaAudit.max}{ideaAudit.level?" — "+ideaAudit.level:""}</Text>
    {!!ideaAudit.notes?.length&&<View style={{marginTop:4}}>{ideaAudit.notes.map((note,index)=><Text key={index} style={s.meta}>{"· "+note}</Text>)}</View>}
   </View>}
   {!!ideaTips.length&&<Text style={s.meta}>{ideaTips.join(" · ")}</Text>}
   <View style={{marginTop:14,borderTopWidth:1,borderTopColor:C.line,paddingTop:4}}>
    <Text style={s.title}>Karusel (slaytlı gönderi)</Text>
    <Text style={s.meta}>Tek görsel yerine Instagram kaydırmalı gönderi istersen: konunu yaz, kart sayısını seç, metinleri hazırla. Metinler 2. adımda görselleşir.</Text>
    <Text style={s.meta}>Slayt sayısı</Text>
    <View style={{flexDirection:"row",flexWrap:"wrap",marginTop:6}}>{[3,4,5,6,7,8].map(count=><Chip key={count} label={String(count)} active={slideCount===count} onPress={()=>setSlideCount(count)}/>)}</View>
    <Text style={s.meta}>Ton</Text>
    <View style={{flexDirection:"row",flexWrap:"wrap",marginTop:6}}>{FF_TONES.map(([value,label])=><Chip key={value} label={label} active={tone===value} onPress={()=>setTone(value)}/>)}</View>
    <Btn title={slideBusy?"Slaytlar hazırlanıyor…":"Slayt metinlerini hazırla"} disabled={slideBusy||!slideReady} onPress={()=>void makeSlides()}/>
    {!slideReady&&!slideBusy&&<Text style={s.meta}>Slayt metinleri için yukarıya bir konu yaz ya da "Fikir öner" ile seçim yap.</Text>}
    {!!slides.length&&<Btn title={slideBusy?"Slaytlar hazırlanıyor…":"Metinleri yenile"} disabled={slideBusy||!slideReady} onPress={()=>void makeSlides()}/>}
    {slides.map((slide,index)=><View key={index} style={{marginTop:10,borderTopWidth:index?1:0,borderTopColor:C.line,paddingTop:index?10:0}}>
     <View style={s.row}><Text style={s.meta}>{index+1}. kart</Text>{!!slide.role&&<Text style={{fontSize:10,fontWeight:"800",color:"#2B5CAD",backgroundColor:"#E8EEF9",paddingHorizontal:8,paddingVertical:4,borderRadius:10}}>Görev: {slide.role}</Text>}{mevzuat[index]&&<LevelBadge level={mevzuat[index].level}/>}</View>
     <TextInput accessibilityLabel={"Kart "+(index+1)+" başlığı"} style={s.input} value={slide.headline} onChangeText={v=>setSlides(old=>old.map((item,i)=>i===index?{...item,headline:v}:item))} maxLength={120} placeholder="Başlık" placeholderTextColor={C.muted}/>
     <TextInput accessibilityLabel={"Kart "+(index+1)+" metni"} style={[s.input,{height:90,textAlignVertical:"top"}]} multiline value={slide.body} onChangeText={v=>setSlides(old=>old.map((item,i)=>i===index?{...item,body:v}:item))} maxLength={220} placeholder="Gövde metni" placeholderTextColor={C.muted}/>
     <Text style={[s.meta,{textAlign:"right"}]}>{slide.body.length}/220</Text>
     {!!slide.note&&<Text style={s.meta}>{slide.note}</Text>}
     {mevzuat[index]&&<View style={{marginTop:6}}>
      {!!mevzuat[index].reason&&<Text style={{color:mevzuat[index].level==="KALDIR"?C.red:"#C2410C",fontSize:12}}>{mevzuat[index].reason}</Text>}
      {!!mevzuat[index].suggestion&&<Text style={s.meta}>Öneri: {mevzuat[index].suggestion}</Text>}
      {!!mevzuat[index].creative_alternative&&<Text style={{color:C.navy,fontSize:12,fontWeight:"700",marginTop:4}}>Yaratıcı alternatif: {mevzuat[index].creative_alternative}</Text>}
     </View>}
    </View>)}
    {!!slides.length&&<Btn title={mevBusy?"Mevzuat kontrolü yapılıyor…":"Mevzuat kontrolü yap"} disabled={mevBusy} onPress={()=>void runMevzuat()}/>}
    {!!mevSummary&&<Text style={{color:C.navy,fontSize:13,fontWeight:"700",marginTop:8}}>{mevSummary}</Text>}
    {!!disclaimer&&<Text style={[s.meta,{marginTop:6}]}>{disclaimer}</Text>}
    {!!slides.length&&<Btn title="Görünüme geç" primary onPress={()=>setStep(2)}/>}
   </View>
  </View>}
  {step===2&&<View style={card}>
   <Text style={s.title}>2. Görünüm</Text>
   <Text style={s.meta}>Görsellerin tarzını seç; hazır olunca üret.</Text>
   {pickedCount>0?<View style={{marginTop:8,backgroundColor:C.soft,borderRadius:13,padding:12,borderWidth:1,borderColor:C.line}}>
    <Text style={{fontSize:13,fontWeight:"800",color:C.text}}>Üretilecek: {pickedCount} fikir — her biri için bir görsel</Text>
    {pickedTitles.slice(0,3).map((title,index)=><Text key={index} style={s.meta}>{"· "+title}</Text>)}
    {pickedTitles.length>3&&<Text style={s.meta}>{"… ve "+(pickedTitles.length-3)+" fikir daha"}</Text>}
   </View>:slides.length?<View style={{marginTop:8,backgroundColor:C.soft,borderRadius:13,padding:12,borderWidth:1,borderColor:C.line}}>
    <Text style={{fontSize:13,fontWeight:"800",color:C.text}}>Karusel: {slides.length} kart</Text>
    {slides.slice(0,3).map((slide,index)=><Text key={index} style={s.meta} numberOfLines={1}>{(index+1)+". "+slide.headline}</Text>)}
    {slides.length>3&&<Text style={s.meta}>{"… ve "+(slides.length-3)+" kart daha"}</Text>}
   </View>:topic.trim()?<Text style={[s.meta,{marginTop:8}]}>Konudan tek görsel üretilecek: {topic.trim()}</Text>:<View style={{marginTop:8,backgroundColor:"#FFF7ED",borderColor:"#F2C48D",borderWidth:1,borderRadius:13,padding:12}}>
    <Text style={{color:"#C2410C",fontSize:12,fontWeight:"700"}}>Henüz üretilecek içerik yok. 1. adımda fikir seç ya da konu yaz.</Text>
    <Btn title="1. adıma dön" onPress={()=>setStep(1)}/>
   </View>}
   <Text style={[s.meta,{fontWeight:"800",color:C.text,marginTop:12}]}>Görsel stili</Text>
   <View style={{flexDirection:"row",flexWrap:"wrap",marginTop:10,gap:8}}>{(boot?.styles||[]).map(style=>(
    <Pressable key={style.id} accessibilityRole="button" accessibilityState={{selected:styleId===style.id}} onPress={()=>setStyleId(style.id)} style={{width:"47%",flexGrow:1,borderRadius:12,borderWidth:1,borderColor:styleId===style.id?C.navy:C.line,backgroundColor:styleId===style.id?C.soft:C.white,padding:11,marginBottom:2}}>
     <Text style={{fontSize:13,fontWeight:"800",color:C.navy}}>{style.name}</Text>
     {!!style.hint&&<Text style={{fontSize:11,color:C.muted,marginTop:3}}>{style.hint}</Text>}
    </Pressable>))}</View>
   {!!recommendation&&<Pressable accessibilityRole="button" onPress={()=>setStyleId(recommendation.style_id)} style={{marginTop:8}}>
    <Text style={{color:"#1F3F76",fontSize:12,fontWeight:"700",backgroundColor:"#EEF3FB",borderWidth:1,borderColor:"#2B5CAD",borderRadius:16,paddingVertical:7,paddingHorizontal:12,alignSelf:"flex-start"}}>Önerilen stil: {(boot?.styles||[]).find(st=>st.id===recommendation.style_id)?.name||recommendation.style_id} — {recommendation.reason}</Text>
   </Pressable>}
   <Pressable accessibilityRole="checkbox" accessibilityState={{checked:includeName}} onPress={()=>setIncludeName(v=>!v)} style={s.row}>
    <Text style={[s.meta,{fontWeight:"800",color:includeName?C.navy:C.muted}]}>Görselin sağ alt köşesine adım yazılsın</Text>
   </Pressable>
   <Btn title={genBusy?"Görseller üretiliyor…":"Görselleri üret"+(pickedCount?" ("+pickedCount+" fikir)":"")} disabled={!canProduce} primary onPress={()=>produce()}/>
   {genBusy&&<View style={{flexDirection:"row",alignItems:"center",gap:8,marginTop:10}}><ActivityIndicator color={C.navy}/><Text style={s.meta}>Bu işlem birkaç dakika sürebilir; ekranı kapatmayın.</Text></View>}
   {pickedCount>0&&!genBusy&&<Text style={s.meta}>Her fikir için ayrı bir görsel üretilir ve 3. adımda listelenir.</Text>}
  </View>}
  {step===3&&<View style={card}>
   <Text style={s.title}>3. Görseller</Text>
   {!(gallery.length||genBusy)&&<Text style={s.meta}>Henüz görsel üretilmedi. 2. adımda "Görselleri üret" düğmesine bas.</Text>}
   {!!genNote&&!genBusy&&<View style={{marginTop:10,borderRadius:12,borderWidth:1,padding:10,borderColor:genNoteKind==="ok"?"#A7F3D0":"#F2C48D",backgroundColor:genNoteKind==="ok"?"#ECFDF5":"#FFF7ED"}}>
    <Text style={{color:genNoteKind==="ok"?C.green:"#C2410C",fontSize:13,fontWeight:"700"}}>{genNote}</Text>
    {genNoteKind!=="ok"&&!!retryCount&&!!lastGen.current&&!!lastGen.current.slides.length&&<Btn title={genBusy?"Görseller üretiliyor…":genNoteKind==="fail"?"Tekrar dene":"Eksikleri yeniden üret ("+retryCount+")"} disabled={genBusy} onPress={()=>void retryGenerate()}/>}
   </View>}
   {genBusy&&<View style={{flexDirection:"row",alignItems:"center",gap:8,marginTop:8}}><ActivityIndicator color={C.navy}/><Text style={s.meta}>Yeni görseller üretiliyor…</Text></View>}
   {!!audit&&typeof audit.score==="number"&&!genBusy&&<View style={{borderWidth:1,borderColor:C.line,borderRadius:13,backgroundColor:C.soft,padding:12,marginTop:10}}>
    <Text style={{fontSize:14,fontWeight:"900",color:C.navy}}>İçerik puanı: {audit.score}/100{audit.level?" — "+audit.level:""}</Text>
   </View>}
   {!!genTips.length&&!genBusy&&<View style={{borderWidth:1,borderColor:C.line,borderRadius:13,backgroundColor:C.soft,padding:12,marginTop:10}}>
    <Text style={{fontSize:13,fontWeight:"800",color:C.text}}>Geliştirme önerileri</Text>
    {genTips.map((tip,index)=><Text key={index} style={s.meta}>{"· "+tip}</Text>)}
   </View>}
   {!!gallery.length&&<View style={{marginTop:12}}>
    <View style={s.row}>
     <Text style={s.title}>Üretilen görseller{gallery.length>1?" — karusel":""}</Text>
     <Pressable accessibilityRole="button" accessibilityLabel="Tümünü galeriye kaydet" onPress={()=>void saveAllImages()}><Text style={{color:C.navy,fontWeight:"800"}}>Tümünü kaydet</Text></Pressable>
    </View>
    {gallery.length>1&&<Text style={s.meta}>Instagram karusel sırası: kaydırarak sıralı görüntüle; "Tümünü kaydet" görselleri sırayla galerine indirir.</Text>}
    <View style={{borderRadius:14,borderWidth:1,borderColor:C.line,backgroundColor:C.soft,marginTop:8,overflow:"hidden"}} onLayout={event=>setCarouselWidth(event.nativeEvent.layout.width)}>
     {carouselWidth>0&&<ScrollView horizontal pagingEnabled showsHorizontalScrollIndicator={false} onMomentumScrollEnd={event=>{const next=Math.round(event.nativeEvent.contentOffset.x/carouselWidth);if(Number.isFinite(next)&&next>=0&&next<gallery.length&&next!==slideIndex)setSlideIndex(next)}}>
      {gallery.map((item,index)=><View key={index} style={{width:carouselWidth}}>
       <View>
        <Pressable accessibilityRole="button" accessibilityLabel={"Görsel "+(index+1)+" aç"} onPress={()=>setPreview(item.path)}>
         <Image source={ffImageSource(token,item.path)} style={{width:carouselWidth,height:carouselWidth}} accessibilityIgnoresInvertColors/>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="Görseli indir" onPress={()=>void downloadImage(index,item)} style={{position:"absolute",top:8,right:8,backgroundColor:"rgba(255,255,255,.95)",borderRadius:14,borderWidth:1,borderColor:C.line,paddingHorizontal:10,paddingVertical:5}}>
         <Text style={{fontSize:11,fontWeight:"800",color:C.navy}}>{dlBusy[index]?"İndiriliyor…":dlOk[index]?"Kaydedildi":"İndir"}</Text>
        </Pressable>
       </View>
       <View style={{padding:10,alignItems:"flex-start"}}>
        <Text style={{fontSize:11,color:C.muted}} numberOfLines={1}>{(index+1)+"/"+gallery.length+" · "+item.caption}</Text>
        {!!dlOk[index]&&<Text style={{color:C.green,fontSize:11,marginTop:4}}>{dlOk[index]}</Text>}
        {!!dlErr[index]&&<Text style={{color:C.red,fontSize:11,marginTop:4}}>{dlErr[index]}</Text>}
       </View>
      </View>)}
     </ScrollView>}
    </View>
    {gallery.length>1&&<View style={{flexDirection:"row",justifyContent:"center",marginTop:8}}>{gallery.map((_,index)=><View key={index} style={{width:7,height:7,borderRadius:4,marginHorizontal:3,backgroundColor:index===activeIndex?C.navy:C.line}}/>)}</View>}
    <Btn title="Yeni görsel üret" onPress={()=>setStep(2)}/>
   </View>}
  </View>}
  <Pressable accessibilityRole="button" onPress={onInstagram} style={[card,{flexDirection:"row",alignItems:"center",justifyContent:"space-between"}]}>
   <View style={{flex:1}}>
    <Text style={s.title}>Instagram Profili</Text>
    <Text style={s.meta}>Bio, öne çıkanlar ve 9 gönderilik hesap planı ayrı ekranda: fikir üret, kopyala, uygula.</Text>
   </View>
   <Text style={{color:C.navy,fontWeight:"800"}}>Aç</Text>
  </Pressable>
  <Section title="Reels Çekim Planı" open={reelsOpen} onToggle={()=>setReelsOpen(v=>!v)}>
   <TextInput accessibilityLabel="Reels konusu" style={s.input} value={reelsTopic} onChangeText={setReelsTopic} placeholder="Reels konusu yazın" placeholderTextColor={C.muted} maxLength={200}/>
   <Btn title={reelsBusy?"Plan hazırlanıyor…":"Çekim planı hazırla"} disabled={reelsBusy||!reelsTopic.trim()} primary onPress={()=>void loadReels()}/>
   {reels&&<View style={{marginTop:10}}>
    <Text style={s.meta}>Kancalar</Text>
    <View style={{flexDirection:"row",flexWrap:"wrap",marginTop:4}}>{(reels.hooks||[]).map((hook,index)=><Chip key={index} label={hook} active={false} onPress={()=>{}}/>)}</View>
    <Text style={[s.meta,{marginTop:8}]}>Senaryo</Text>
    {senaryoRows.map((row,index)=><View key={index} style={{marginTop:6}}>
     <Text style={s.body}>{row.aralik} — {row.metin}</Text>
     {!!row.shot&&<Text style={s.meta}>Yönetmenlik: {row.shot}</Text>}
    </View>)}
    <Text style={[s.meta,{marginTop:8}]}>Kurgu adımları (CapCut)</Text>
    {(reels.capcut_adimlari||[]).map((item,index)=><Text key={index} style={s.body}>{(index+1)+". "+item}</Text>)}
    {!!(reels.tips||[]).length&&<Text style={s.meta}>{(reels.tips||[]).join(" · ")}</Text>}
   </View>}
   {!!reelsErr&&<Text style={{color:C.red,marginTop:6}}>{reelsErr}</Text>}
  </Section>
  <Section title="Son İşlemler" open={histOpen} onToggle={()=>{setHistOpen(v=>{if(!v)void refreshHistory();return !v})}}>
   {histBusy&&<ActivityIndicator color={C.navy}/>}
   {!!histErr&&<Text style={{color:C.red}}>{histErr}</Text>}
   {jobs.map(job=><View key={job.id} style={{borderTopWidth:1,borderTopColor:C.line,paddingTop:8,marginTop:8}}>
    <Text style={s.title}>{job.label} · {job.topic||"Konu yok"}</Text>
    <Text style={s.meta}>{job.created_at}</Text>
    {!!job.image_url&&<Pressable accessibilityRole="button" onPress={()=>setPreview(job.image_url as string)} style={{marginTop:6}}><Text style={{color:C.navy,fontWeight:"800"}}>Görseli aç</Text></Pressable>}
   </View>)}
   {!histBusy&&!jobs.length&&!histErr&&<Text style={s.muted}>Henüz kayıtlı işlem yok.</Text>}
  </Section>
  <Modal visible={preview!==null} transparent animationType="fade" onRequestClose={()=>setPreview(null)}>
   <View style={{flex:1,backgroundColor:"rgba(7,27,53,.85)",justifyContent:"center",alignItems:"center",padding:16}}>
    {preview&&<Image source={ffImageSource(token,preview)} style={{width:"100%",height:"62%",borderRadius:12}} resizeMode="contain" accessibilityIgnoresInvertColors/>}
    <View style={{flexDirection:"row",gap:10,marginTop:12}}>
     <Pressable accessibilityRole="button" accessibilityLabel="Görseli galeriye kaydet" onPress={()=>{if(preview)void downloadImage(previewKey,{path:preview,caption:"Görsel"})}} style={{borderWidth:1,borderColor:C.white,borderRadius:13,paddingHorizontal:14,paddingVertical:9}}>
      <Text style={{color:C.white,fontWeight:"800"}}>{dlBusy[previewKey]?"İndiriliyor…":"Galeriye kaydet"}</Text>
     </Pressable>
     <Pressable accessibilityRole="button" accessibilityLabel="Görseli paylaş" onPress={()=>{if(preview)void downloadImage(previewKey,{path:preview,caption:"Görsel"},true)}} style={{borderWidth:1,borderColor:C.white,borderRadius:13,paddingHorizontal:14,paddingVertical:9}}>
      <Text style={{color:C.white,fontWeight:"800"}}>Paylaş</Text>
     </Pressable>
    </View>
    {!!dlOk[previewKey]&&<Text style={{color:C.green,fontSize:12,marginTop:8}}>{dlOk[previewKey]}</Text>}
    {!!dlErr[previewKey]&&<Text style={{color:"#FCA5A5",fontSize:12,marginTop:8}}>{dlErr[previewKey]}</Text>}
    <Btn title="Kapat" onPress={()=>setPreview(null)}/>
   </View>
  </Modal>
 </ScrollView>;
}
const s=({page:{flex:1,backgroundColor:C.bg},pad:{padding:16,paddingBottom:110},
 big:{fontSize:27,fontWeight:"900",color:C.navy,marginBottom:5},
 title:{fontSize:16,fontWeight:"900",color:C.text},body:{fontSize:14,color:C.text,lineHeight:20,marginTop:5},
 muted:{fontSize:13,color:C.muted,lineHeight:19},meta:{fontSize:11,color:C.muted,marginTop:7},
 row:{flexDirection:"row",alignItems:"center",gap:10},
 btn:{height:46,borderRadius:13,backgroundColor:C.white,borderWidth:1,borderColor:C.navy,alignItems:"center",justifyContent:"center",marginTop:12},btnT:{color:C.navy,fontWeight:"800"},
 input:{height:50,borderWidth:1,borderColor:C.line,borderRadius:14,backgroundColor:C.white,paddingHorizontal:14,color:C.text,marginTop:10}}) as const;
