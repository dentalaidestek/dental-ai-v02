import React,{useEffect,useRef,useState} from 'react';
import useSessionRenderKey from './useSessionRenderKey';
import {ActivityIndicator,Alert,AppState,FlatList,KeyboardAvoidingView,Modal,Platform,Pressable,ScrollView,Share,StyleSheet,Text,TextInput,View} from 'react-native';
import {useIsFocused} from '@react-navigation/native';
import * as SecureStore from 'expo-secure-store';
import * as Crypto from 'expo-crypto';
import * as Picker from 'expo-document-picker';
import * as A from './academicApi';
import {chunkedDraftStore} from './socialDraft';
import {uploadAcademic,removeAcademicCacheFile} from './nativeAcademicFiles';
import {hashAcademicCacheFile,isPrivateAcademicCacheUri} from './academicFileHash';
import {createAcademicUploadQueue,parseAcademicUploadQueue,replaceAcademicUploadIntent,mergeAcademicUploadIntent,removeAcademicUploadIntent,serializeAcademicUploadQueue} from './academicUploadQueue';
import NativeAcademicFile from './NativeAcademicFile';
import NativeAnswerText from './NativeAnswerText';
import NativeAcademicSource from './NativeAcademicSource';
import NativeAcademicComposer from './NativeAcademicComposer';
import NativeAcademicAnswerActions from './NativeAcademicAnswerActions';
import {academicAnswerShareText} from './academicAnswerActions';
const store=chunkedDraftStore(SecureStore,Crypto.randomUUID),failure=(e:unknown)=>e instanceof Error?e.message:'İşlem tamamlanamadı.';
function Button({label,onPress,disabled=false,primary=false,ghost=false}:{label:string;onPress:()=>void;disabled?:boolean;primary?:boolean;ghost?:boolean}){return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.button,primary&&s.primary,ghost&&s.ghost,disabled&&{opacity:.45}]}><Text style={primary?s.primaryAction:s.action}>{label}</Text></Pressable>}
function Chip({label,onPress,disabled=false}:{label:string;onPress:()=>void;disabled?:boolean}){return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.chip,disabled&&{opacity:.45}]}><Text style={s.chipAction}>{label}</Text></Pressable>}
// Gerçek 0–100 ilerleme çubuğu (web ders sayfasındaki gibi): yükleme ve doğrulama durumu tek çubukta izlenir.
function ProgressBar({value,label}:{value:number;label:string}){const pct=Math.max(0,Math.min(100,Math.round(value*100)));const width=`${pct}%` as `${number}%`;return <View style={{gap:6}}><View style={s.track}><View style={[s.trackFill,{width}]}/></View><Text style={s.meta}>{label}</Text></View>}
function Dots({onPress}:{onPress:()=>void}){return <Pressable accessibilityRole="button" accessibilityLabel="Seçenekler" accessibilityHint="Kaynak dosyaları ve çalışma metni" hitSlop={8} onPress={onPress} style={s.dots}><Text style={s.dotsText}>⋮</Text></Pressable>}
type SheetSource={title:string;meta?:string};
// Üç nokta menüsünün alt sayfası: kaynak listesi ve kopyalanabilir çalışma metni.
// expo-clipboard kurulu olmadığı için metin seçilebilir olarak gösterilir ve paylaşılabilir.
function OptionsSheet({open,onClose,title,sources,text}:{open:boolean;onClose:()=>void;title:string;sources:SheetSource[];text:string}){
 const [showText,setText]=useState(false);
 useEffect(()=>{if(!open)setText(false)},[open]);
 function share(){if(text.trim())void Share.share({message:text,title:'Dental AI Akademik'}).catch(()=>{})}
 if(!open)return null;
 return <Modal visible={open} transparent animationType="slide" onRequestClose={onClose}>
  <View style={s.sheetWrap}>
   <Pressable accessibilityRole="button" accessibilityLabel="Seçenekleri kapat" style={s.sheetBackdrop} onPress={onClose}/>
   <View style={s.sheet}>
    <Text style={s.sheetTitle}>{title}</Text>
    <Text style={s.sheetSection}>Kullanılabilir Kaynaklar</Text>
    {sources.length?<ScrollView style={s.sheetList} nestedScrollEnabled>{sources.map((source,n)=><View key={n} style={s.sheetRow}><Text style={s.sheetRowTitle} numberOfLines={2}>{source.title}</Text>{!!source.meta&&<Text style={s.sheetRowMeta}>{source.meta}</Text>}</View>)}</ScrollView>:<Text style={s.meta}>Kaynak bilgisi bulunamadı.</Text>}
    {!!text.trim()&&<Button label={showText?'Çalışma Metnini Gizle':'Çalışma Metnini Kopyala'} onPress={()=>setText(v=>!v)}/>}
    {showText&&<View style={{gap:8}}><ScrollView style={s.sheetText} nestedScrollEnabled><NativeAnswerText value={text}/></ScrollView><Text style={s.meta}>Metni uzun basarak seçip kopyalayabilirsin.</Text><Button label="Paylaş" ghost onPress={share}/></View>}
    <Button label="Vazgeç" ghost onPress={onClose}/>
   </View>
  </View>
 </Modal>
}
// Web'deki kaynak durumu rozetleriyle aynı renk dili (yeşil hazırlık, amber iş, kırmızı hata).
const BADGE_STATE:Record<string,{label:string;bg:string;fg:string}>={
 ready:{label:'Hazır',bg:'#ECFDF5',fg:'#047857'},READY:{label:'Hazır',bg:'#ECFDF5',fg:'#047857'},INDEXED:{label:'Hazır',bg:'#ECFDF5',fg:'#047857'},DONE:{label:'Hazır',bg:'#ECFDF5',fg:'#047857'},
 preparing:{label:'Hazırlanıyor',bg:'#FFF7ED',fg:'#C2410C'},updating:{label:'Güncelleniyor',bg:'#FFF7ED',fg:'#C2410C'},RUNNING:{label:'Çalışıyor',bg:'#FFF7ED',fg:'#C2410C'},
 PENDING:{label:'Sırada',bg:'#F1F5F9',fg:'#475569'},QUEUED:{label:'Sırada',bg:'#F1F5F9',fg:'#475569'},
 update_failed:{label:'Başarısız',bg:'#FEF2F2',fg:'#B91C1C'},failed:{label:'Başarısız',bg:'#FEF2F2',fg:'#B91C1C'},FAILED:{label:'Başarısız',bg:'#FEF2F2',fg:'#B91C1C'}};
function Badge({state}:{state:string}){const badge=BADGE_STATE[state]||{label:state,bg:'#F1F5F9',fg:'#475569'};return <Text style={[s.badge,{backgroundColor:badge.bg,color:badge.fg}]}>{badge.label}</Text>}
export default function NativeAcademic({token,userId}:{token:string;userId:number}){const [course,setCourse]=useState<A.Course|null>(null),[fresh,setFresh]=useState(false);const courseRenderKey=useSessionRenderKey(`${token}:${userId}:course:${course?.id||0}`),libraryRenderKey=useSessionRenderKey(`${token}:${userId}:library`);return course?<CourseView key={courseRenderKey} token={token} userId={userId} course={course} fresh={fresh} back={()=>{setCourse(null);setFresh(false)}}/>:<Library key={libraryRenderKey} token={token} userId={userId} select={(c,freshCourse)=>{setCourse(c);setFresh(!!freshCourse)}}/>}
function Library({token,userId,select}:{token:string;userId:number;select:(c:A.Course,fresh?:boolean)=>void}){
 const [items,setItems]=useState<A.Course[]>([]),[cursor,setCursor]=useState<number|null>(null),[q,setQ]=useState(''),[title,setTitle]=useState(''),[description,setDescription]=useState(''),[editor,setEditor]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[uncertainIntent,setUncertain]=useState<A.CourseCreateIntent|null>(null),[createIntentInvalid,setCreateIntentInvalid]=useState(false),[createReceiptDeleted,setCreateReceiptDeleted]=useState(false),alive=useRef(true),lock=useRef(false),createKey=`dai.academic.course-create.${userId}`;
 useEffect(()=>{void(async()=>{let pending:A.CourseCreateIntent|null=null,invalid=false;try{const raw=await SecureStore.getItemAsync(createKey);if(raw)pending=A.parseCourseCreateIntent(raw,userId)}catch{invalid=true;if(alive.current)setCreateIntentInvalid(true)}if(alive.current&&pending){setUncertain(pending);setEditor(true)}await load(undefined,pending);if(alive.current&&invalid)setError('Bekleyen ders oluşturma kaydı doğrulanamadı. Yinelenen ders oluşmasını önlemek için yeni oluşturma kilitli.');})();return()=>{alive.current=false}},[]);
 async function load(before?:number,recovery?:A.CourseCreateIntent|null){
  if(lock.current)return;lock.current=true;setBusy(true);setError('');
  const uncertain=recovery===undefined?uncertainIntent:recovery;
  try{
   if(uncertain?.request_key&&!before){
    const receipt=await A.courseCreateReceipt(token,uncertain.request_key);
    if(receipt){if(alive.current){setItems([{...receipt.course,material_count:receipt.materials.length}]);setCursor(null);await SecureStore.deleteItemAsync(createKey);setUncertain(null);setCreateReceiptDeleted(false);select(receipt.course,true)}return}
   }
   const v=await A.library(token,uncertain?.title||q,before);
   if(alive.current){
    if(uncertain&&!before){
     const created=A.findCreatedCourse(v.items,uncertain);
     if(created){setItems(v.items);setCursor(v.next_before);try{await SecureStore.deleteItemAsync(createKey)}catch{}setUncertain(null);select(created,true);return}
    }
    setItems(old=>before?[...old,...v.items.filter(i=>!old.some(o=>o.id===i.id))]:v.items);setCursor(v.next_before);
   }
  }catch(e){if(alive.current){const status=e&&typeof e==='object'&&'status' in e?Number((e as {status?:unknown}).status):0;if(status===410)setCreateReceiptDeleted(true);setError(failure(e))}}
  finally{lock.current=false;if(alive.current)setBusy(false)}
 }
 async function sendCreate(pending:A.CourseCreateIntent,checkReceipt=false){
  const requestKey=pending.request_key;if(lock.current||!requestKey)return;lock.current=true;setBusy(true);setError('');
  try{
   await SecureStore.setItemAsync(createKey,JSON.stringify(pending));
   if(!alive.current)return;setUncertain(pending);
   if(checkReceipt){const existing=await A.courseCreateReceipt(token,requestKey);if(existing){await SecureStore.deleteItemAsync(createKey);if(alive.current){setUncertain(null);setCreateReceiptDeleted(false);select(existing.course,true)}return}}
   const v=await A.createCourse(token,pending.title,pending.description,requestKey);
   await SecureStore.deleteItemAsync(createKey);
   if(alive.current){setUncertain(null);setCreateReceiptDeleted(false);select(v.course,true)}
  }catch(e){if(alive.current){const status=e&&typeof e==='object'&&'status' in e?Number((e as {status?:unknown}).status):0;if(status===410)setCreateReceiptDeleted(true);else if(status===404){void SecureStore.deleteItemAsync(createKey).catch(()=>{});setUncertain(null);setError('Ders oluşturma şu anda kullanılamıyor. Ders kaydı oluşmadı; lütfen daha sonra tekrar deneyin.')}else{setError(failure(e));setUncertain(pending)}}}
  finally{lock.current=false;if(alive.current)setBusy(false)}
 }
 function create(){
  if(lock.current||uncertainIntent||createIntentInvalid)return;
  const pending:A.CourseCreateIntent={version:2,user:userId,title:title.trim(),description:description.trim(),known_ids:items.map(item=>item.id),request_key:Crypto.randomUUID()};
  void sendCreate(pending);
 }
 async function checkCreateReceipt(){
  if(lock.current||!uncertainIntent)return;
  if(!uncertainIntent.request_key){void load();return}
  lock.current=true;setBusy(true);setError('');
  try{const existing=await A.courseCreateReceipt(token,uncertainIntent.request_key);if(existing){await SecureStore.deleteItemAsync(createKey);if(alive.current){setUncertain(null);setCreateReceiptDeleted(false);select(existing.course,true)}}else if(alive.current)setError('Bekleyen ders isteği için kayıt bulunamadı. Aynı istekle güvenle yeniden deneyebilirsin.')}
  catch(e){if(alive.current){const status=e&&typeof e==='object'&&'status' in e?Number((e as {status?:unknown}).status):0;if(status===410)setCreateReceiptDeleted(true);else if(status===404){void SecureStore.deleteItemAsync(createKey).catch(()=>{});setUncertain(null);setError('Bekleyen ders isteği için kayıt bulunamadı. Bekleyen istek temizlendi; şimdi yeni bir ders oluşturabilirsin.')}else setError(failure(e))}}
  finally{lock.current=false;if(alive.current)setBusy(false)}
 }
 function retryCreate(){if(uncertainIntent?.request_key)void sendCreate(uncertainIntent,true)}
 async function startFreshCreate(){
  if(lock.current||!createReceiptDeleted)return;lock.current=true;setBusy(true);setError('');
  try{await SecureStore.deleteItemAsync(createKey);if(alive.current){setUncertain(null);setCreateReceiptDeleted(false);setTitle('');setDescription('')}}
  catch(e){if(alive.current)setError('Eski ders isteği yerel depodan kaldırılamadı. '+failure(e))}
  finally{lock.current=false;if(alive.current)setBusy(false)}
 }
 // Notlarım ekranı metinleri web (app/templates/notes.html) ile birebir aynıdır.
 return <View style={s.page}><View style={s.topBlock}><Text style={s.eyebrow}>AKADEMİK ÇALIŞMA ALANI</Text><Text style={s.heading}>Notlarım</Text><Text style={s.meta}>Derslerini oluştur, PDF veya görüntü ekle; ardından Dental AI Akademik ile notların üzerinden çalış.</Text><Text style={s.meta}>Nasıl kullanılır? Dersini oluştur → PDF veya görüntü ekle → Dental AI Akademik ile soru sor, özet çıkar veya sınava hazırlan.</Text><View style={[s.row,{marginTop:12}]}><TextInput style={[s.input,{flex:1}]} value={q} onChangeText={setQ} maxLength={120} placeholder="Ders ara..."/><Button label="Ara" onPress={()=>void load()} disabled={busy}/></View><Button label={editor?'Ders Ekleme Formunu Kapat':'+ Ders Ekle'} onPress={()=>setEditor(v=>!v)} disabled={busy} primary={!editor}/></View><View style={{paddingHorizontal:16}}>{editor&&<View style={s.panel}><TextInput accessibilityLabel="Ders adı" style={s.input} value={title} onChangeText={setTitle} maxLength={120} placeholder="Örn. Çene Oklüzyon"/><TextInput style={s.input} value={description} onChangeText={setDescription} maxLength={500} placeholder="Örn. 3. sınıf güz dönemi" accessibilityLabel="Ders açıklaması" multiline/><Button label="Dersi Oluştur" onPress={()=>void create()} disabled={busy||!!uncertainIntent||createIntentInvalid||title.trim().length<2} primary/><Text style={s.meta}>Ders oluşturduktan sonra PDF veya fotoğraf ekleyin; kaynak yüklenmeden çalışma başlamaz.</Text>{uncertainIntent&&<><Text style={s.error}>Ders oluşturma sonucu belirsiz. Sonuç netleşene kadar yeni bir ders isteği açılmaz; aynı istekle güvenle yeniden deneyebilirsin.</Text><Button label="Ders Durumunu Kontrol Et" onPress={()=>void checkCreateReceipt()} disabled={busy}/>{uncertainIntent.request_key&&<Button label="Aynı isteği güvenle yeniden dene" onPress={()=>retryCreate()} disabled={busy}/>}<Button label="Ders Listesini Yeniden Kontrol Et" onPress={()=>void load()} disabled={busy}/>{createReceiptDeleted&&<Button label="Yeni ders isteği başlat" onPress={()=>void startFreshCreate()} disabled={busy}/>}</>}{createIntentInvalid&&<Text style={s.error}>Bekleyen ders kaydı doğrulanamadı. Güvenli yeniden deneme için destek gerekir; yeni oluşturma kilitli.</Text>}</View>}{!!error&&<View style={s.errorBox}><Text accessibilityRole="alert" style={s.error}>{error}</Text></View>}{busy&&<ActivityIndicator/>}</View><FlatList data={items} keyExtractor={c=>String(c.id)} refreshing={busy} onRefresh={()=>void load()} contentContainerStyle={{paddingHorizontal:16,paddingBottom:30,gap:10}} renderItem={({item})=><Pressable style={[s.panel,{marginVertical:0}]} accessibilityRole="button" onPress={()=>select(item)}><View style={s.row}><View style={{flex:1,gap:2}}><Text style={s.title}>{item.title}</Text><Text style={s.meta}>{item.material_count||0} dosya{item.description?' · '+item.description:''}</Text></View><Text style={{color:'#9AB0C4',fontSize:20,fontWeight:'800'}}>›</Text></View></Pressable>} ListEmptyComponent={!busy?<View style={{gap:4}}>{error?<Text style={s.meta}>Dersler alınamadı.</Text>:q.trim()?<><Text style={s.title}>Ders bulunamadı</Text><Text style={s.meta}>Arama kelimesini değiştirerek tekrar deneyebilirsin.</Text></>:<><Text style={s.title}>İlk dersini oluştur</Text><Text style={s.meta}>PDF, slayt fotoğrafı veya el yazısı notlarını derslerin altında topla.</Text></>}</View>:null} ListFooterComponent={cursor?<View style={{marginTop:6}}><Button label="Diğer Dersler" onPress={()=>void load(cursor)} disabled={busy}/></View>:null}/></View>
}
function CourseView({token,userId,course,back,fresh=false}:{token:string;userId:number;course:A.Course;back:()=>void;fresh?:boolean}){
 const [learning,setLearning]=useState<A.Learning|null>(null),[data,setData]=useState<A.Workspace|null>(null),[messages,setMessages]=useState<A.Message[]>([]),[older,setOlder]=useState<number|null>(null),[quizzes,setQuizzes]=useState<A.Quiz[]>([]),[index,setIndex]=useState<A.IndexStatus|null>(null),[run,setRun]=useState<A.Run|null>(null),[intent,setIntent]=useState<A.RunIntent|null>(null),[ready,setReady]=useState(false),[broken,setBroken]=useState(false),[question,setQuestion]=useState(''),[view,setView]=useState<'chat'|'sources'|'quiz'>('chat'),[title,setTitle]=useState(course.title),[editing,setEditing]=useState(false),[busy,setBusy]=useState(false),[progress,setProgress]=useState<number|null>(null),[error,setError]=useState(''),[uploadUnknown,setUploadUnknown]=useState(''),[uploadIntent,setUploadIntent]=useState<A.UploadIntent|null>(null),[uploadQueue,setUploadQueue]=useState<A.UploadIntent[]>([]),[sheet,setSheet]=useState<null|{title:string;sources:SheetSource[];text:string}>(null);
 const alive=useRef(true),lock=useRef(false),controller=useRef<AbortController|null>(null),runRef=useRef<A.Run|null>(null),runVersion=useRef(0),focused=useIsFocused(),[foreground,setForeground]=useState(AppState.currentState==='active'),key=`dai.academic.run.${userId}.${course.id}`,uploadKey=`dai.academic.upload.${userId}.${course.id}`,uploadQueueKey=`dai.academic.uploads.${userId}.${course.id}`;
 function accept(r:A.Run|null){runVersion.current+=1;runRef.current=r;if(alive.current)setRun(r)}
 async function refresh(){
  const [w,t,q,i,l]=await Promise.allSettled([A.workspace(token,course.id),A.timeline(token,course.id),A.quizzes(token,course.id),A.indexStatus(token,course.id),A.learning(token,course.id)]);
  if(!alive.current)return;
  const blocking:string[]=[],advisory:string[]=[];
  if(w.status==='fulfilled')setData(w.value);else{setData(null);blocking.push('Ders bilgileri yüklenemedi. '+failure(w.reason))}
  if(t.status==='fulfilled'){setMessages(t.value.items);setOlder(t.value.next_before)}else{setMessages([]);setOlder(null);advisory.push('Çalışma geçmişi şu anda yüklenemedi. "Durumu Yenile" ile tekrar deneyin.')}
  if(q.status==='fulfilled')setQuizzes(q.value.quizzes);else{setQuizzes([]);advisory.push('Soru geçmişi şu anda yüklenemedi.')}
  if(i.status==='fulfilled')setIndex(i.value);else{setIndex(null);advisory.push('Kaynak durumu yüklenemedi; kaynak listesi eksik olabilir.')}
  if(l.status==='fulfilled')setLearning(l.value.learning);else{setLearning(null);advisory.push('Çalışma özeti şu anda yüklenemedi.')}
  if(alive.current){setError([...blocking,...advisory].join('\n'));setBroken(blocking.length>0)}
  if(blocking.length)throw Error(blocking.join('\n'));
 }
 async function restore(){const raw=await store.getItemAsync(key);if(raw){const saved=A.parseIntent(raw,userId,course.id);if(alive.current){setIntent(saved);setQuestion(saved.message)}const r=await A.receipt(token,course.id,saved.request_key);accept(r);if(r){await store.deleteItemAsync(key);if(alive.current){setIntent(null);setQuestion('')}}}else accept(await A.activeRun(token,course.id));}
 async function persistUploadQueue(items:A.UploadIntent[]){
  if(items.length){
   const queue=createAcademicUploadQueue(userId,course.id,items);
   await store.setItemAsync(uploadQueueKey,serializeAcademicUploadQueue(queue));
   if(alive.current){setUploadQueue(queue.items);setUploadIntent(queue.items[0]||null);setUploadUnknown(queue.items[0]?.name||'')}
  }else{
   await store.deleteItemAsync(uploadQueueKey);
   if(alive.current){setUploadQueue([]);setUploadIntent(null);setUploadUnknown('')}
  }
 }
 async function reconcileUpload(pending:A.UploadIntent):Promise<boolean>{
  const receipt=await A.uploadReceipt(token,course.id,pending.request_key);
  if(!receipt)return false;
  if(receipt.name!==pending.name||receipt.mime!==pending.mime||(pending.size!==null&&receipt.size!==pending.size))throw Error('Bekleyen dosya ile yüklenen dosya eşleşmiyor; dosya korunuyor.');
  if(pending.version===3&&pending.content_sha256!==receipt.content_sha256)throw Error('Dosyanın içeriği kaydedilen aktarımla eşleşmiyor. Yerel dosya korundu.');
  const local=await hashAcademicCacheFile(pending.uri);
  if(local&&local.content_sha256!==receipt.content_sha256)throw Error('Aynı ad ve boyuttaki yerel dosyanın içeriği kayıtla eşleşmiyor. Dosya silinmedi.');
  if(local&&local.size!==receipt.size)throw Error('Yerel dosyanın boyutu kayıtla eşleşmiyor. Dosya silinmedi.');
  if(!await removeAcademicCacheFile(pending.uri))throw Error('Yükleme kaydı bulundu ancak yerel kopya güvenli biçimde temizlenemedi.');
  return true;
 }
 async function restoreUpload(){
  const raw=await store.getItemAsync(uploadQueueKey);
  let queue:ReturnType<typeof parseAcademicUploadQueue>|null=null,adoptedLegacy=false;
  if(raw){
   try{queue=parseAcademicUploadQueue(raw,userId,course.id)}
   catch(e){if(alive.current){setUploadUnknown(raw);setError(failure(e))}return}
  }
  const legacyRaw=await SecureStore.getItemAsync(uploadKey);
  if(legacyRaw){
   let legacy:A.UploadIntent;
   try{legacy=A.parseUploadIntent(legacyRaw,userId,course.id)}
   catch(e){if(alive.current){setUploadUnknown(legacyRaw);setError(failure(e))}return}
   if(queue){
    try{queue=mergeAcademicUploadIntent(queue,legacy)}
    catch(e){if(alive.current){setUploadUnknown(legacy.name);setError(failure(e))}return}
    await persistUploadQueue(queue?.items||[]);
    await SecureStore.deleteItemAsync(uploadKey);
   }else if(alive.current){
    adoptedLegacy=true;
    queue=createAcademicUploadQueue(userId,course.id,[legacy]);
    setUploadQueue(queue.items);setUploadIntent(queue.items[0]||null);setUploadUnknown(queue.items[0]?.name||'');
   }
  }else if(queue&&alive.current){
   setUploadQueue(queue.items);setUploadIntent(queue.items[0]||null);setUploadUnknown(queue.items[0]?.name||'');
  }
  if(!queue)return;
  let remaining=[...queue.items];
  for(const pending of [...queue.items]){
   if(!alive.current)return;
   try{if(await reconcileUpload(pending))remaining=remaining.filter(item=>item.request_key!==pending.request_key)}
   catch(e){if(alive.current)setError(failure(e))}
  }
  await persistUploadQueue(remaining);
  if(adoptedLegacy&&!remaining.length&&alive.current)await SecureStore.deleteItemAsync(uploadKey);
  if(!remaining.length&&alive.current)await refresh();
 }
 async function processUploadQueue(initial:A.UploadIntent[],reconcileFirst=true){
  let remaining=[...initial];
  for(const original of [...initial]){
   if(!alive.current)return;
   const pending=remaining.find(item=>item.request_key===original.request_key);
   if(!pending)continue;
   if(reconcileFirst&&await reconcileUpload(pending)){
    remaining=remaining.filter(item=>item.request_key!==pending.request_key);
    await persistUploadQueue(remaining);
    continue;
   }
   if(!alive.current)return;
   const local=await hashAcademicCacheFile(pending.uri,data?.max_file_bytes);
   if(!alive.current)return;
   if(!local)throw Error('Bekleyen dosya cihazda bulunamadı; güvenli yeniden yükleme yapılamaz.');
   if(pending.size!==null&&pending.size!==local.size)throw Error('Bekleyen dosyanın boyutu değişmiş; yeniden yükleme engellendi.');
   let bound=pending;
   if(pending.version===3){
    if(pending.content_sha256!==local.content_sha256)throw Error('Bekleyen dosyanın içeriği değişmiş; yeniden yükleme engellendi.');
   }else{
    bound={...pending,version:3,size:local.size,content_sha256:local.content_sha256};
    remaining=remaining.map(item=>item.request_key===bound.request_key?bound:item);
    await persistUploadQueue(remaining);
    if(!alive.current)return;
   }
   controller.current=new AbortController();setProgress(0);
   await uploadAcademic(token,course.id,{uri:bound.uri,name:bound.name,mimeType:bound.mime,size:local.size},bound.request_key,bound.content_sha256!,data!.max_file_bytes,p=>{if(alive.current)setProgress(p)},controller.current.signal);
   remaining=remaining.filter(item=>item.request_key!==bound.request_key);
   await persistUploadQueue(remaining);
  }
  if(alive.current){setProgress(null);await refresh()}
 }
 async function retryUpload(){
  if(!uploadQueue.length||!data)return;
  await perform(()=>processUploadQueue(uploadQueue));
 }
 useEffect(()=>{const sub=AppState.addEventListener('change',state=>setForeground(state==='active'));void(async()=>{try{await Promise.all([refresh(),restore(),restoreUpload()]);if(alive.current)setReady(true)}catch(e){if(alive.current){setError(failure(e));setBroken(true)}}})();return()=>{alive.current=false;sub.remove();controller.current?.abort()}},[]);
 const runBusy=A.busyRun(run),indexPending=A.indexNeedsPolling(index);
 useEffect(()=>{if(!focused||!foreground||!ready||(!runBusy&&!indexPending))return;let stopped=false,timer:ReturnType<typeof setTimeout>,fails=0,nextIndexAt=0;async function poll(){try{const current=runRef.current;if(A.busyRun(current)){const version=runVersion.current;const next=await A.runStatus(token,course.id,current!.id);if(!stopped&&version===runVersion.current){accept(next);if(next?.status==='DONE')await refresh()}}if(indexPending&&Date.now()>=nextIndexAt){nextIndexAt=Date.now()+15000;const status=await A.indexStatus(token,course.id);if(!stopped)setIndex(status)}fails=0}catch(e){fails++;if(!stopped)setError(failure(e))}if(!stopped&&(runBusy||indexPending))timer=setTimeout(()=>void poll(),Math.min(30000,Math.max(runBusy?5000:15000,5000*2**fails)))}timer=setTimeout(()=>void poll(),runBusy?5000:15000);return()=>{stopped=true;clearTimeout(timer)}},[focused,foreground,ready,runBusy,indexPending]);
 async function perform(work:()=>Promise<unknown>){if(lock.current)return;lock.current=true;setBusy(true);setError('');try{await work()}catch(e){if(alive.current)setError(failure(e))}finally{lock.current=false;if(alive.current)setBusy(false)}}
 async function cancelCurrentRun(){const current=runRef.current;if(!A.busyRun(current))return;await perform(async()=>{try{const result=await A.cancelRun(token,course.id,current!.id);if(!alive.current)return;if(!result)throw Error('İptal isteği henüz işlenmedi; "Durumu Yenile" ile kontrol edin.');accept(result);if(result.status==='DONE')await refresh();if(A.busyRun(result))throw Error('İptal isteği henüz işlenmedi; "Durumu Yenile" ile kontrol edin.')}catch(e){if(alive.current){try{const latest=await A.runStatus(token,course.id,current!.id);if(!alive.current||!latest)return;accept(latest);if(!A.busyRun(latest)){if(latest.status==='DONE')await refresh();return}}catch{}}throw e}})}
 async function start(text:string){if(!alive.current||A.busyRun(runRef.current))return;if(!ready||broken){setError('Bağlantı tamamlanmadı. "Durumu Yenile" ile tekrar deneyin.');return}await perform(async()=>{let pending=intent;if(!pending){pending={user:userId,course:course.id,request_key:Crypto.randomUUID(),message:text.trim()};if(!pending.message||pending.message.length>8000)throw Error('Sorunuzu 1–8000 karakter olarak yazın.');await store.setItemAsync(key,JSON.stringify(pending));if(!alive.current)return;setIntent(pending)}const existing=await A.receipt(token,course.id,pending.request_key);if(!alive.current)return;const result=existing||await A.createRun(token,course.id,pending);accept(result);await store.deleteItemAsync(key);if(alive.current){setIntent(null);setQuestion('')}if(result?.status==='DONE')await refresh()})}
 async function pick(){await perform(async()=>{const result=await Picker.getDocumentAsync({type:['application/pdf','image/jpeg','image/png','image/webp'],multiple:true,copyToCacheDirectory:true});if(!alive.current||result.canceled||!data||!result.assets.length)return;if(uploadQueue.length)throw Error('Önce bekleyen Akademik dosya kuyruğunu tamamlayın.');if(result.assets.length>data.max_upload_count||result.assets.length>12)throw Error('Tek seferde en fazla '+data.max_upload_count+' dosya seçin.');const names=result.assets.map(asset=>asset.name.toLowerCase());if(new Set(names).size!==names.length)throw Error('Aynı dosya adını tek aktarımda birden fazla kez seçmeyin.');const pending=result.assets.map(asset=>{const mime=A.academicMimeFromName(asset.name);if(!mime)throw Error('PDF/JPG/PNG/WEBP dosyası seçin.');const supplied=(asset.mimeType||'').trim().toLowerCase();if(supplied&&supplied!=='application/octet-stream'&&supplied!==mime)throw Error('Dosya uzantısı ile içerik türü eşleşmiyor.');if(!isPrivateAcademicCacheUri(asset.uri))throw Error('Seçilen dosya uygulamanın özel önbelleğinde değil.');if(Number.isSafeInteger(asset.size)&&Number(asset.size)<1)throw Error('Boş veya geçersiz dosya seçildi.');if(Number.isSafeInteger(asset.size)&&Number(asset.size)>data.max_file_bytes)throw Error('Bir dosya dersin boyut sınırını aşıyor.');return {version:2,user:userId,course:course.id,name:asset.name,mime,uri:asset.uri,size:Number.isSafeInteger(asset.size)&&Number(asset.size)>0?Number(asset.size):null,request_key:Crypto.randomUUID()} as A.UploadIntent});const queue=createAcademicUploadQueue(userId,course.id,pending);/* durable-first invariant: await persistUploadQueue(queue.items) always precedes await processUploadQueue(queue.items) */await persistUploadQueue(queue.items);await processUploadQueue(queue.items,false)})}
 const disabled=busy||!ready,quizItems=messages.flatMap(m=>m.quiz?[quizzes.find(x=>x.message_id===m.id)||m.quiz]:[]);
 const RUN_STATUS_TR:Record<string,string>={QUEUED:"Sırada",PENDING:"Sırada",RUNNING:"Çalışıyor",DONE:"Tamamlandı",FAILED:"Başarısız",INTERRUPTED:"Yarıda kesildi",CANCELLED:"İptal edildi"};
 const RUN_STAGE_TR:Record<string,string>={QUEUED:"Sırada",PLANNING:"Planlama",READING:"Kaynak okuma",ANSWERING:"Yanıt hazırlama",QUIZ:"Soru hazırlama",DONE:"Tamamlandı",FAILED:"Başarısız"};
 const INDEX_STATE_TR:Record<string,string>={QUEUED:"Sırada",PENDING:"Sırada",PREPARING:"Hazırlanıyor",UPDATING:"Güncelleniyor",RUNNING:"Çalışıyor",READY:"Hazır",DONE:"Tamamlandı",FAILED:"Başarısız",INDEXED:"Dizine eklendi"};
 const trIndexState=(value:string|undefined|null)=>INDEX_STATE_TR[String(value||'').toUpperCase()]||String(value||'');
 // ⋮ menü verisi: önce dizin dosyaları, yoksa ders kaynakları; yanıt atıflarıyla birleştirilir.
 function courseFileSources():SheetSource[]{const files=(index?.files||[]).map(f=>({title:f.filename,meta:trIndexState(f.state)}));return files.length?files:(data?.materials||[]).map(m=>({title:m.name,meta:Math.round(m.size/1024)+' KB'}))}
 function mergeSources(primary:SheetSource[],secondary:SheetSource[]):SheetSource[]{const seen=new Set<string>();return [...primary,...secondary].filter(source=>{const key=source.title.trim().toLowerCase();if(seen.has(key))return false;seen.add(key);return true})}
 // Web (notes_ai.html) paritesi: ⋮ menü hızlı komutlar satırının sonundadır; mesajların
 // altında kaynak GÖSTERİLMEZ. Menü içeriği: dersin kaynak dosyaları + son yanıtın atıfları.
 function chatOptions(){const last=[...messages].reverse().find(x=>x.role==='ASSISTANT');return {sources:last?mergeSources(last.sources.map(source=>({title:source.title||source.display_name||source.filename||'Ders notu',meta:source.page?'s. '+source.page:undefined})),courseFileSources()):courseFileSources(),text:last?academicAnswerShareText(last):''}}
 function renderQuiz(quiz:A.Quiz){return <View key={quiz.message_id} style={s.panel}><Text style={s.meta}>Şıkkı seç; sonucu hemen altında gör. İlk cevabın kaydedilir.</Text>{quiz.questions.map(q=><View key={q.number} style={{gap:10,marginBottom:22}}><Text style={[s.title,{fontSize:15}]}>{q.number}. {q.stem}</Text><View style={{gap:8}}>{q.options.map((option,n)=>{const choice='ABCDE'[n],chosen=q.result?.selected===choice,reveal=!!q.result&&(chosen||choice===q.result.correct_choice);return <Pressable key={choice} accessibilityRole="radio" accessibilityState={{checked:chosen,disabled:disabled||!!q.result}} disabled={disabled||!!q.result} onPress={()=>void perform(async()=>{const result=await A.answer(token,course.id,quiz.message_id,q.number,choice);if(!result.quiz)throw Error('Cevap kaydedildi; soru setini yeniden açın.');if(alive.current)setQuizzes(old=>[...old.filter(v=>v.message_id!==result.quiz.message_id),result.quiz]);const l=await A.learning(token,course.id);if(alive.current)setLearning(l.learning)})} style={[s.optionRow,q.result&&choice===q.result.correct_choice&&s.quizCorrect,q.result&&chosen&&!q.result.correct&&s.quizWrong,chosen&&!q.result&&{borderColor:'#102A43'}]}><View style={[s.optionLetter,reveal&&s.optionLetterChosen]}><Text style={{fontWeight:'800',color:reveal?'#FFF':'#3A5570'}}>{choice}</Text></View><Text style={[s.body,{flex:1,fontSize:14}]}>{option}</Text></Pressable>})}</View>{q.result&&<><Text style={[s.title,{color:q.result.correct?'#17653C':'#A13E35'}]}>{q.result.correct?'Doğru. Cevap: '+q.result.correct_choice+'.':'Yanlış. Doğru cevap: '+q.result.correct_choice+'.'}</Text>{!!q.rationale&&<Text style={s.body}>{q.rationale}</Text>}{!!q.source&&<Text style={s.meta}>Kaynak: {q.source}</Text>}</>}</View>)}</View>}
 const runTitle=run?(()=>{const stage=RUN_STAGE_TR[run.stage]||run.stage,status=RUN_STATUS_TR[run.status]||run.status;return stage===status?stage:stage+' · '+status})():'';
 // Kaynak ekranı (web ders sayfası ilkesi): yükleme ve doğrulama bitene kadar çalışma/sohbet
 // paneli açılmaz; yeni oluşturulan ders doğrudan kaynak ekranıyla açılır, sohbet flaşı olmaz.
 const resourceGate=!run&&!intent&&(!!data&&!data.materials.length||(!data&&(fresh||course.material_count===0))||(!!data&&fresh&&!index?.ready));
 const studyHidden=!broken&&resourceGate;
 // Kaynağı olmayan ders: çalışma panelleri yerine net yönlendirme (web'deki boş kaynak durumuyla aynı ilke).
 const guidance=<View style={s.panel}>{fresh&&<Text style={s.body}>Ders oluşturuldu. Şimdi kaynak yükleyin; kaynak yüklenmeden çalışma başlamaz.</Text>}{data?.materials.length?<><Text style={s.title}>Kaynaklar doğrulanıyor</Text><View style={s.row}><Text style={[s.title,{flex:1,fontSize:15}]}>Kaynak durumu: {index?trIndexState(index.state):'Hazırlanıyor'}</Text>{!!index&&<Text style={s.fileMeta}>{index.completed}/{index.total}</Text>}</View>{progress!==null?<ProgressBar value={progress} label={'Yükleniyor: %'+Math.round(progress*100)+(uploadQueue.length>1?' · sırada '+uploadQueue.length+' dosya':'')}/>:index&&!index.ready?<ProgressBar value={index.total?index.completed/index.total:0} label={'Kaynaklar doğrulanıyor · '+trIndexState(index.state)+(index.total?' ('+index.completed+'/'+index.total+')':'')}/>:<View style={s.row}><ActivityIndicator/><Text style={s.meta}>Dosyalar yüklendi; kaynaklar doğrulanana kadar bu ekran açık kalır.</Text></View>}</>:<><Text style={s.title}>Bu dersin kaynağı yok</Text><Text style={s.body}>Önce ders notunuzu veya PDF'inizi yükleyin; sonra çalışmaya başlayabilirsiniz.</Text><Button label="Kaynak Yükle" primary disabled={busy||!data} onPress={()=>void pick()}/>{progress!==null&&<ProgressBar value={progress} label={'Yükleniyor: %'+Math.round(progress*100)+(uploadQueue.length>1?' · sırada '+uploadQueue.length+' dosya':'')}/>}<Text style={s.meta}>PDF, JPG, PNG veya WEBP dosyası ekleyebilirsin.</Text></>}</View>;
 const header=<View style={{gap:12}}><Pressable accessibilityRole="button" onPress={back} hitSlop={10} style={{alignSelf:'flex-start'}}><Text style={s.backLink}>Derslerime Dön</Text></Pressable><Text style={s.heading}>{data?.course.title||course.title}</Text>{ready&&!studyHidden&&learning&&<View style={s.panel}><Text style={s.title}>Çalışma Durumum</Text><View style={s.statGrid}>{([['Bilgi',learning.practiced_facts],['Doğru',learning.correct],['Yanlış',learning.wrong],['Tekrar',learning.due_count]] as const).map(([label,value])=><View key={label} style={s.statBox}><Text style={s.statNumber}>{value}</Text><Text style={s.statLabel}>{label}</Text></View>)}</View>{learning.review.slice(0,4).map((r,n)=><Text key={n} style={s.meta}>{r.fact} · {r.source}</Text>)}<Button label="Eksiklerimden 5 Soru" disabled={disabled||runBusy||!!intent||!index?.ready||!(learning.weak_count||learning.due_count)} onPress={()=>void start("Son değerlendirmelerimde yanlış yaptığım veya tekrar zamanı gelen konulardan, notlara dayanarak 5 yeni soru hazırla. Önceki soruları tekrarlama, cevap anahtarını şimdilik gösterme.")}/></View>}{ready&&!studyHidden&&<View style={s.segmentRow}>{(['chat','sources','quiz'] as const).map(v=><Pressable key={v} accessibilityRole="button" accessibilityState={{selected:view===v}} onPress={()=>setView(v)} style={[s.segment,view===v&&s.segmentActive]}><Text style={[s.segmentText,view===v&&s.segmentTextActive]}>{v==='chat'?'Çalışma':v==='sources'?'Kaynaklar':'Sorular'}</Text></Pressable>)}</View>}{!!error&&<View style={s.errorBox}><Text accessibilityRole="alert" style={s.error}>{error}</Text></View>}<View style={s.row}><Button label="Durumu Yenile" ghost disabled={busy} onPress={()=>void perform(async()=>{await refresh();await restore();if(alive.current){setBroken(false);setReady(true)}})}/>{busy&&<ActivityIndicator/>}</View>{ready&&!studyHidden&&index&&<View style={s.panel}><View style={s.row}><Text style={[s.title,{flex:1}]}>{index.ready?'Kaynaklar çalışmaya hazır':'Kaynak durumu: '+trIndexState(index.state)}</Text><Text style={s.fileMeta}>{index.completed}/{index.total}</Text></View><View>{index.files.map(f=><View key={f.id} style={s.fileRow}><View style={{flex:1,gap:2}}><Text numberOfLines={1} ellipsizeMode="middle" style={s.fileName}>{f.filename}</Text>{!!f.message&&<Text style={s.fileMeta}>{f.message}</Text>}</View><Badge state={f.state}/></View>)}</View></View>}{!!uploadUnknown&&<View style={s.panel}><Text style={s.error}>Bu dosyanın yüklemesi tamamlanamadı: {uploadIntent?.name||uploadUnknown}. {uploadQueue.length>1?`Kuyrukta ${uploadQueue.length} dosya var; kalanlar da güvenle saklandı.`:''} Listeyi yenileyip tekrar deneyin.</Text>{uploadIntent?<Button label="Tekrar Dene" disabled={busy||!data} onPress={()=>void retryUpload()}/>:<Text style={s.error}>Bu dosya eski uygulama sürümüyle başlatıldığı için otomatik olarak doğrulanamıyor. Yanlış eşleşmeyi önlemek için önce kaynak listesini yenileyin.</Text>}</View>}{run&&<View style={s.panel}><View style={s.row}><Text style={[s.title,{flex:1}]}>{runTitle}</Text><Dots onPress={()=>setSheet({title:'Çalışma Seçenekleri',sources:courseFileSources(),text:run.partial||''})}/></View><Text style={s.meta}>{run.question}</Text>{!!run.partial&&<NativeAnswerText value={run.partial}/>} {!!run.error&&<View style={s.errorBox}><Text style={s.error}>{run.error}</Text></View>}{runBusy&&<><View style={s.row}><ActivityIndicator/><Text style={[s.meta,{flex:1}]}>İşlem devam ediyor…</Text></View><Button label={busy?'Durduruluyor...':'Bu işlemi durdur'} disabled={busy} onPress={()=>void cancelCurrentRun()}/></>}{['FAILED','INTERRUPTED'].includes(run.status)&&<Button label="Aynı Soruyu Yeniden Dene" disabled={disabled||!index?.ready||!!intent} onPress={()=>void start(run.question)}/>}</View>}{intent&&<View style={s.panel}><Text style={s.error}>Bekleyen bir çalışma var; sonucu kontrol edilmeden yeni bir çalışma başlamaz.</Text><Text style={s.body}>{intent.message}</Text><Button label="Sonucu Kontrol Et ve Vazgeç" disabled={disabled||runBusy} onPress={()=>void perform(async()=>{const existing=await A.receipt(token,course.id,intent.request_key);if(existing){accept(existing);throw Error('Çalışma zaten kayıtlı; "Durumu Yenile" ile görebilirsin.')}await store.deleteItemAsync(key);if(alive.current){setIntent(null);setBroken(false)}})}/><Button label="Aynı Çalışmayı Sürdür" disabled={disabled||broken||runBusy} onPress={()=>void start(intent.message)}/></View>}</View>;
 function sources(){return <FlatList data={data?.materials||[]} keyExtractor={m=>String(m.id)} ListHeaderComponent={<>{header}{studyHidden?guidance:<View style={s.panel}><Text style={s.meta}>PDF/JPG/PNG/WEBP · dosya başına {(data?.max_file_bytes||0)/1024/1024} MB. Kaynaklar hazır olduğunda çalışma açılır.</Text><Button label="Kaynak Dosyası Ekle" primary disabled={disabled||!!uploadUnknown} onPress={()=>void pick()}/>{progress!==null&&<ProgressBar value={progress} label={'Yükleniyor: %'+Math.round(progress*100)+(uploadQueue.length>1?' · sırada '+uploadQueue.length+' dosya':'')}/>}<Button label={editing?'Ders Ayarlarını Kapat':'Ders Ayarları'} onPress={()=>setEditing(v=>!v)} disabled={busy}/>{editing&&<><TextInput style={s.input} value={title} onChangeText={setTitle} maxLength={120}/><Button label="Ders Adını Kaydet" disabled={disabled||title.trim().length<2} onPress={()=>void perform(async()=>{await A.renameCourse(token,course.id,title.trim());await refresh()})}/><Button label="Yeni Sohbet / Geçmişi Temizle" disabled={disabled||runBusy||!!intent} onPress={()=>Alert.alert("Sohbeti temizle","Bu dersin sohbet geçmişi temizlensin mi?",[{text:"Vazgeç",style:"cancel"},{text:"Temizle",style:"destructive",onPress:()=>void perform(async()=>{await A.clearHistory(token,course.id);accept(null);await refresh()})}])}/><Button label="Dersi ve Çalışmalarını Sil" disabled={disabled||runBusy} onPress={()=>Alert.alert('Dersi sil','Ders, kaynaklar ve çalışmalar silinecek.',[{text:'Vazgeç',style:'cancel'},{text:'Sil',style:'destructive',onPress:()=>void perform(async()=>{await A.deleteCourse(token,course.id);if(alive.current)back()})}])}/></>}</View>}</>} renderItem={({item})=><View style={s.panel}><View style={s.fileRow}><View style={{flex:1,gap:2}}><Text numberOfLines={1} ellipsizeMode="middle" style={s.fileName}>{item.name}</Text><Text style={s.fileMeta}>{Math.round(item.size/1024)} KB</Text></View><Badge state={item.index_status}/></View><NativeAcademicFile key={item.id} token={token} course={course.id} path={item.url} name={item.name} mime={item.mime} size={item.size}/><NativeAcademicSource token={token} course={course.id} material={item.id}/><Button label="Kaynağı Sil" ghost disabled={disabled||runBusy} onPress={()=>Alert.alert('Kaynağı sil','Bu kaynağa bağlı sorular yeniden doğrulama gerektirebilir.',[{text:'Vazgeç',style:'cancel'},{text:'Sil',style:'destructive',onPress:()=>void perform(async()=>{await A.deleteMaterial(token,course.id,item.id);await refresh()})}])}/></View>} ListFooterComponent={data?.next_before?<Button label="Diğer Kaynaklar" disabled={busy} onPress={()=>void perform(async()=>{const next=await A.workspace(token,course.id,data.next_before!);if(alive.current)setData(v=>v?{...next,materials:[...v.materials,...next.materials.filter(m=>!v.materials.some(old=>old.id===m.id))]}:next)})}/>:null}/>}
 function conversation(){return <><FlatList<A.Message|A.Quiz> style={{flex:1}} keyboardShouldPersistTaps="handled" data={view==='quiz'?quizItems:messages} keyExtractor={m=>String('message_id' in m?m.message_id:m.id)} ListHeaderComponent={<>{header}{studyHidden?guidance:view==='chat'&&<View style={s.panel}><Text style={s.meta}>Yanıtları kaynaklarıyla kontrol edin; AI yanıtı akademik doğrulamanın yerini tutmaz.</Text><View style={s.row}>{[["Özetle","Bu ders notlarını sınav odaklı ve yüksek verimli şekilde özetle. Önce ana başlıkları, sonra kritik ayrıntıları ver."],["Bana Öğret","Bu ders notlarıyla adım adım çalışalım. İlk konudan başla: kısa bir açıklama ve nottan bir örnek ver, sonra anlamamı kontrol eden tek bir soru sor ve yanıtımı bekle. Sonraki anlatımı cevabıma göre ayarla."]].map(([label,prompt])=><Chip key={label} label={label} disabled={disabled||!index?.ready||!!intent||broken||runBusy} onPress={()=>void start(prompt)}/>)}<Chip label="Soru Hazırla" disabled={disabled||!index?.ready||!!intent||broken||runBusy} onPress={()=>void start('Bu ders notlarından 20 zorlayıcı çoktan seçmeli soru hazırla. Cevap anahtarını şimdilik gösterme; cevaplarımı değerlendirmek için bekle.')}/><Dots onPress={()=>setSheet({title:'Akademik AI Seçenekleri',...chatOptions()})}/></View></View>}{older&&<Button label="Önceki Çalışmalar" disabled={busy} onPress={()=>void perform(async()=>{const next=await A.timeline(token,course.id,older);if(alive.current){setMessages(old=>[...next.items.filter(m=>!old.some(o=>o.id===m.id)),...old]);setOlder(next.next_before)}})}/>}</>} renderItem={({item})=>{if('message_id' in item)return renderQuiz(item);const m=item,q=m.quiz&&(quizzes.find(x=>x.message_id===m.id)||m.quiz);return <View style={[s.bubble,m.role==='USER'&&s.userBubble]}><Text style={[s.bubbleRole,m.role==='USER'&&s.bubbleRoleUser]}>{m.role==='USER'?'Sen':'Dental AI Akademik'}</Text>{!!m.content&&(m.role==='USER'?<Text style={s.userText}>{m.content}</Text>:<NativeAnswerText value={m.content}/>)}{q&&renderQuiz(q)}{m.artifact&&(m.artifact.files?.length?m.artifact.files:[m.artifact]).map((f,n)=><NativeAcademicFile key={m.id+':'+n} token={token} course={course.id} path={f.url} name={f.name}/>)}{m.role==='ASSISTANT'&&<NativeAcademicAnswerActions token={token} course={course.id} messageId={m.id} content={academicAnswerShareText(m)} vote={m.vote||'none'} disabled={disabled} onVote={vote=>setMessages(old=>old.map(item=>item.id===m.id?{...item,vote}:item))}/>}</View>}} ListEmptyComponent={ready?view==='quiz'?<Text style={s.meta}>Henüz soru seti bulunmuyor.</Text>:<View style={{gap:4,paddingVertical:16}}><Text style={s.title}>Nasıl çalışalım?</Text><Text style={s.meta}>Notlarını özetleyebilir, konuyu anlatabilir veya sana soru hazırlayabilirim.</Text></View>:null}/>{view==='chat'&&!!intent&&<View style={s.panel}>{intent&&<><Text style={s.body}>{intent.message}</Text><View style={s.row}><Button label="Sonucu Kontrol Et" disabled={disabled||runBusy} onPress={()=>void perform(async()=>{const existing=await A.receipt(token,course.id,intent.request_key);if(existing){accept(existing);throw Error('Çalışma zaten kayıtlı; "Durumu Yenile" ile görebilirsin.')}await store.deleteItemAsync(key);if(alive.current){setIntent(null);setBroken(false)}})}/><Button label="Aynı İsteği Gönder" disabled={disabled||broken||runBusy} onPress={()=>void start(intent.message)}/></View></>}</View>}
{view==='chat'&&!intent&&!runBusy&&index&&!index.ready&&broken===false&&<Text style={s.meta}>Ders notları hazır olduğunda gönderim açılacak; kaynakları "Kaynaklar" sekmesinden izleyebilirsiniz.</Text>}
{view==='chat'&&!!index&&<NativeAcademicComposer value={question} onChangeText={setQuestion} onSend={()=>void start(question)} disabled={disabled||!index?.ready||!!intent||broken||runBusy}/>}</>}
 return <KeyboardAvoidingView style={{flex:1}} behavior={Platform.OS==='ios'?'padding':undefined}><View style={s.page}><View style={{flex:1,paddingHorizontal:16}}>{studyHidden?<FlatList data={[]} keyExtractor={n=>String(n)} renderItem={()=><View/>} ListHeaderComponent={<>{header}{guidance}</>}/>:!ready&&!broken?<FlatList data={[]} keyExtractor={n=>String(n)} renderItem={()=><View/>} ListHeaderComponent={<>{header}<View style={s.panel}><View style={s.row}><ActivityIndicator/><Text style={s.meta}>Ders yükleniyor…</Text></View></View></>}/>:view==='sources'?sources():conversation()}</View>{sheet?<OptionsSheet open onClose={()=>setSheet(null)} title={sheet.title} sources={sheet.sources} text={sheet.text}/>:null}</View></KeyboardAvoidingView>
}
const s=StyleSheet.create({page:{flex:1,backgroundColor:'#F6F8FC'},topBlock:{paddingHorizontal:16,paddingTop:18,paddingBottom:4,gap:4},eyebrow:{fontSize:11,fontWeight:'800',letterSpacing:1.1,color:'#64748B'},heading:{fontSize:24,fontWeight:'800',color:'#102A43'},title:{fontSize:16,fontWeight:'700',lineHeight:24,color:'#14243B'},body:{fontSize:15,lineHeight:24,color:'#14243B'},meta:{fontSize:13,lineHeight:21,color:'#64748B'},row:{flexDirection:'row',flexWrap:'wrap',gap:8,alignItems:'center'},panel:{padding:16,borderWidth:1,borderColor:'#DCE4ED',borderRadius:16,backgroundColor:'#FFF',gap:10,marginVertical:7},input:{borderWidth:1,borderColor:'#DCE4ED',borderRadius:12,padding:12,minHeight:46,color:'#14243B',backgroundColor:'#FFF'},button:{minHeight:44,paddingHorizontal:14,borderRadius:11,backgroundColor:'#EAF1F8',alignItems:'center',justifyContent:'center'},action:{color:'#1769AA',fontWeight:'700'},primary:{backgroundColor:'#102A43'},primaryAction:{color:'#FFF',fontWeight:'800'},ghost:{backgroundColor:'transparent',borderWidth:1,borderColor:'#DCE4ED'},chip:{minHeight:40,paddingHorizontal:14,borderRadius:14,backgroundColor:'#102A43',alignItems:'center',justifyContent:'center'},chipAction:{color:'#FFF',fontWeight:'700',fontSize:13},segmentRow:{flexDirection:'row',padding:4,backgroundColor:'#E9EFF5',borderRadius:14,gap:4},segment:{flex:1,alignItems:'center',paddingVertical:10,borderRadius:11},segmentActive:{backgroundColor:'#102A43'},segmentText:{fontSize:13,fontWeight:'700',color:'#3A5570'},segmentTextActive:{color:'#FFF',fontWeight:'800'},statGrid:{flexDirection:'row',gap:8,marginTop:2},statBox:{flex:1,backgroundColor:'#F1F5F9',borderRadius:12,paddingVertical:10,alignItems:'center',gap:2},statNumber:{fontSize:19,fontWeight:'800',color:'#102A43'},statLabel:{fontSize:11,color:'#64748B',fontWeight:'600'},badge:{fontSize:10,fontWeight:'800',paddingHorizontal:8,paddingVertical:3,borderRadius:20,overflow:'hidden'},backLink:{color:'#1769AA',fontWeight:'800',paddingVertical:6,fontSize:14},track:{height:10,borderRadius:6,backgroundColor:'#E3EBF3',overflow:'hidden'},trackFill:{height:10,backgroundColor:'#102A43',borderRadius:6},fileRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:10,borderBottomWidth:1,borderColor:'#EDF1F5'},fileName:{flex:1,fontSize:14,fontWeight:'700',color:'#14243B'},fileMeta:{fontSize:11,color:'#64748B'},optionRow:{flexDirection:'row',alignItems:'center',gap:10,borderWidth:1,borderColor:'#D5DFE9',borderRadius:14,padding:12,backgroundColor:'#FFF'},optionLetter:{width:32,height:32,borderRadius:16,borderWidth:1,borderColor:'#CBD5E1',alignItems:'center',justifyContent:'center'},optionLetterChosen:{backgroundColor:'#102A43',borderColor:'#102A43'},quizCorrect:{backgroundColor:'#EEF9F2',borderColor:'#419668'},quizWrong:{backgroundColor:'#FFF1F0',borderColor:'#C65C55'},bubble:{maxWidth:'94%',borderRadius:16,paddingHorizontal:14,paddingVertical:12,borderWidth:1,borderColor:'#DCE4ED',backgroundColor:'#FFF',marginVertical:7,gap:6},userBubble:{backgroundColor:'#102A43',borderColor:'#102A43'},bubbleRole:{fontSize:12,color:'#64748B',fontWeight:'600'},bubbleRoleUser:{color:'#B9C6D6'},userText:{color:'#FFF',fontSize:15,lineHeight:22},dots:{width:40,height:40,borderRadius:12,alignItems:'center',justifyContent:'center',backgroundColor:'#EAF1F8'},dotsText:{fontSize:18,fontWeight:'800',color:'#1769AA'},bubbleHead:{flexDirection:'row',alignItems:'center',gap:8},sheetWrap:{flex:1,justifyContent:'flex-end',backgroundColor:'rgba(7,27,53,0.45)'},sheetBackdrop:{flex:1},sheet:{maxHeight:'88%',padding:16,gap:10,backgroundColor:'#FFF',borderTopLeftRadius:20,borderTopRightRadius:20,borderWidth:1,borderColor:'#DCE4ED'},sheetTitle:{fontSize:16,fontWeight:'800',color:'#102A43'},sheetSection:{fontSize:11,fontWeight:'800',letterSpacing:1,color:'#1769AA'},sheetList:{maxHeight:200},sheetRow:{paddingVertical:8,borderBottomWidth:1,borderColor:'#EDF1F5',gap:2},sheetRowTitle:{fontSize:14,fontWeight:'700',color:'#14243B'},sheetRowMeta:{fontSize:12,color:'#64748B'},sheetText:{maxHeight:320,borderWidth:1,borderColor:'#DCE4ED',borderRadius:12,padding:12,backgroundColor:'#F6F8FC'},error:{color:'#B42318',fontSize:13,lineHeight:20},errorBox:{backgroundColor:'#FEF2F2',borderRadius:12,padding:12,borderWidth:1,borderColor:'#F3C7C2'}});
