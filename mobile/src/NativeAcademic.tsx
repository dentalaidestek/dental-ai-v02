import React,{useCallback,useEffect,useRef,useState} from 'react';
import useSessionRenderKey from './useSessionRenderKey';
import {ActivityIndicator,Alert,AppState,FlatList,KeyboardAvoidingView,Modal,Platform,Pressable,ScrollView,Share,StyleSheet,Text,TextInput,View} from 'react-native';
import {useIsFocused} from '@react-navigation/native';
import * as Clipboard from 'expo-clipboard';
import * as SecureStore from 'expo-secure-store';
import * as Crypto from 'expo-crypto';
import * as Picker from 'expo-document-picker';
import * as A from './academicApi';
import {chunkedDraftStore} from './socialDraft';
import {uploadAcademic,removeAcademicCacheFile} from './nativeAcademicFiles';
import {hashAcademicCacheFile,isPrivateAcademicCacheUri} from './academicFileHash';
import {createAcademicUploadQueue,parseAcademicUploadQueue,replaceAcademicUploadIntent,mergeAcademicUploadIntent,removeAcademicUploadIntent,serializeAcademicUploadQueue} from './academicUploadQueue';
import NativeAcademicFile from './NativeAcademicFile';
import {useKeyboardOverlap} from './useKeyboardOverlap';
import {clearKeyboardPushOwner,setKeyboardPushOwner} from './keyboardPushOwnership';
import NativeAnswerText from './NativeAnswerText';
import NativeAcademicComposer from './NativeAcademicComposer';
import NativeAcademicAnswerActions from './NativeAcademicAnswerActions';
import {academicAnswerShareText} from './academicAnswerActions';
import {RefreshIcon} from './academicIcons';
const store=chunkedDraftStore(SecureStore,Crypto.randomUUID),failure=(e:unknown)=>e instanceof Error?e.message:'İşlem tamamlanamadı.';
function Button({label,onPress,disabled=false,primary=false,ghost=false}:{label:string;onPress:()=>void;disabled?:boolean;primary?:boolean;ghost?:boolean}){return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.button,primary&&s.primary,ghost&&s.ghost,disabled&&{opacity:.45}]}><Text style={primary?s.primaryAction:s.action}>{label}</Text></Pressable>}
function Chip({label,onPress,disabled=false}:{label:string;onPress:()=>void;disabled?:boolean}){return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.chip,disabled&&{opacity:.45}]}><Text style={s.chipAction}>{label}</Text></Pressable>}
// Gerçek 0–100 ilerleme çubuğu (web ders sayfasındaki gibi): yükleme ve doğrulama durumu tek çubukta izlenir.
function ProgressBar({value,label}:{value:number;label:string}){const pct=Math.max(0,Math.min(100,Math.round(value*100)));const width=`${pct}%` as `${number}%`;return <View style={{gap:6}}><View style={s.track}><View style={[s.trackFill,{width}]}/></View><Text style={s.meta}>{label}</Text></View>}
// Web (notes_ai.html) ⋮ menüsü sekme çubuğunun sağındadır; ekrandaki diğer her şey
// (kaynaklar, çalışma durumu, sohbet bilgisi, ayarlar) bu menünün içindedir.
function Dots({onPress}:{onPress:()=>void}){return <Pressable accessibilityRole="button" accessibilityLabel="Seçenekler" accessibilityHint="Kaynaklar, çalışma durumu ve ayarlar" hitSlop={8} onPress={onPress} style={s.dots}><Text style={s.dotsText}>⋮</Text></Pressable>}
type MenuSource={title:string;meta?:string;state?:string};
// Web'deki kaynak durumu rozetleriyle aynı renk dili: yeşil hazır, sarı hazırlanıyor, kırmızı hata.
const BADGE_STATE:Record<string,{label:string;bg:string;fg:string}>={
 ready:{label:'Hazır',bg:'#DCFCE7',fg:'#15803D'},READY:{label:'Hazır',bg:'#DCFCE7',fg:'#15803D'},INDEXED:{label:'Hazır',bg:'#DCFCE7',fg:'#15803D'},DONE:{label:'Hazır',bg:'#DCFCE7',fg:'#15803D'},
 preparing:{label:'Hazırlanıyor',bg:'#FEF3C7',fg:'#A16207'},updating:{label:'Güncelleniyor',bg:'#FEF3C7',fg:'#A16207'},RUNNING:{label:'Çalışıyor',bg:'#FEF3C7',fg:'#A16207'},
 PENDING:{label:'Sırada',bg:'#F1F5F9',fg:'#475569'},QUEUED:{label:'Sırada',bg:'#F1F5F9',fg:'#475569'},
 update_failed:{label:'Başarısız',bg:'#FEE2E2',fg:'#B91C1C'},failed:{label:'Başarısız',bg:'#FEE2E2',fg:'#B91C1C'},FAILED:{label:'Başarısız',bg:'#FEE2E2',fg:'#B91C1C'}};
function Badge({state}:{state:string}){const badge=BADGE_STATE[state]||{label:state,bg:'#F1F5F9',fg:'#475569'};return <Text style={[s.badge,{backgroundColor:badge.bg,color:badge.fg}]}>{badge.label}</Text>}
// Ekranda kalıcı görünen bildirim: pasif gönder düğmesine dokununca nedenini açıklar.
function Toast({notice}:{notice:string}){if(!notice)return null;return <View style={s.toast} accessibilityRole="alert"><Text style={s.toastText}>{notice}</Text></View>}
// Tek satırlık kompakt üst bar: geri oku solda, ders adı ve modül adı tek satırda.
// Eski iki satırlı bağlam bloğu ("Dental AI Akademik" alt yazısı) kaldırıldı;
// sohbet alanı büyüdü. Ekran başlığı (ders adı · Akademik AI) web başlığıyla eşdeğerdir.
function HeaderBar({onBack,children}:{onBack:()=>void;children:React.ReactNode}){
 return <View style={s.headerBar}>
  <Pressable accessibilityRole="button" accessibilityLabel="Geri dön" hitSlop={10} onPress={onBack} style={s.backArrow}><Text style={s.backArrowText}>←</Text></Pressable>
  <View style={s.headerTitles}>{children}</View>
 </View>
}
// Soru kartı (web quiz kartıyla aynı). Cevaplama sırasında yalnız ilgili soru
// kilitlenir — global kilitleme/pull-refresh yok, şıkka dokunmak ağır gelmez.
type QuizAnswerHandler=(quiz:A.Quiz,q:A.Question,choice:string)=>void;
const QuizCard=React.memo(function QuizCard({quiz,disabled=false,answeringKey=null,onAnswer,flat=false}:{quiz:A.Quiz;disabled?:boolean;answeringKey?:string|null;onAnswer:QuizAnswerHandler;flat?:boolean}){
 // flat: sohbet balonunun İÇİNDE tek gövde — panel çerçevesi ve şık kutuları
 // yok; sınav sekmesinde kart görünümü korunur.
 return <View style={flat?{gap:10}:s.panel}>{quiz.questions.map(q=>{const key=quiz.message_id+':'+q.number,answering=answeringKey===key;
 return <View key={q.number} style={{gap:10,marginBottom:22}}>
  <View style={s.row}><Text style={s.title}>Soru {q.number}</Text>{answering&&<ActivityIndicator size="small"/>}</View>
  <Text style={[s.body,{fontWeight:'700'}]}>{q.stem}</Text>
  <View style={{gap:8}}>{q.options.map((option,n)=>{const choice='ABCDE'[n],chosen=q.result?.selected===choice,reveal=!!q.result&&(chosen||choice===q.result.correct_choice);
  return <Pressable key={choice} accessibilityRole="radio" accessibilityState={{checked:chosen,disabled:disabled||!!q.result||answering}} disabled={disabled||!!q.result||answering} onPress={()=>onAnswer(quiz,q,choice)} style={flat?[s.row,{alignItems:'flex-start',gap:10,paddingVertical:3}]:[s.optionRow,q.result&&choice===q.result.correct_choice&&s.quizCorrect,q.result&&chosen&&!q.result.correct&&s.quizWrong,chosen&&!q.result&&{borderColor:'#102A43'}]}><View style={flat?null:[s.optionLetter,reveal&&s.optionLetterChosen]}><Text style={flat?{fontWeight:'800',minWidth:18,color:reveal&&choice===q.result?.correct_choice?'#17653C':reveal&&chosen&&!q.result?.correct?'#A13E35':'#12314E'}:{fontWeight:'800',color:reveal?'#FFF':'#3A5570'}}>{choice}</Text></View><Text style={[s.body,{flex:1,fontSize:14},flat&&reveal&&choice===q.result?.correct_choice&&{color:'#17653C',fontWeight:'700'},flat&&reveal&&chosen&&!q.result?.correct&&{color:'#A13E35'}]}>{option}</Text></Pressable>})}</View>
  {q.result&&<><Text style={[s.title,{color:q.result.correct?'#17653C':'#A13E35'}]}>{q.result.correct?'Doğru. Cevap: '+q.result.correct_choice+'.':'Yanlış. Doğru cevap: '+q.result.correct_choice+'.'}</Text>{!!q.rationale&&<Text style={s.body}>{q.rationale}</Text>}{!!q.source&&<Text style={s.meta}>Kaynak: {q.source}</Text>}</>}
 </View>})}</View>
});
// Sohbet balonu: memo'lu — quiz cevaplarken veya oylarken yalnız ilgili balon
// yeniden çizilir, tüm geçmiş baştan render edilmez. Aksiyonlar (TikTok yorum
// satırı ve asistan sohbetleri gibi) her yanıtta balonun ALTINDA küçük yuvarlak
// düğmeler halinde tek yatay sırada durur; balonun yanında dikey sütun yok.
const MessageBubble=React.memo(function MessageBubble({m,quiz,token,courseId,disabled=false,answeringKey=null,onAnswer,onVote,onSourceAdded}:{m:A.Message;quiz?:A.Quiz|null;token:string;courseId:number;disabled?:boolean;answeringKey?:string|null;onAnswer:QuizAnswerHandler;onVote:(id:number,vote:A.AcademicVote)=>void;onSourceAdded?:()=>void}){
 const bubble=<View style={[s.bubble,m.role==='USER'?s.userBubble:s.aiBubble]}>
  <Text style={[s.bubbleRole,m.role==='USER'&&s.bubbleRoleUser]}>{m.role==='USER'?'Sen':'Dental AI Akademik'}</Text>
  {!!m.content&&(m.role==='USER'?<Text style={s.userText}>{m.content}</Text>:<NativeAnswerText value={m.content}/>)}
  {quiz&&<QuizCard quiz={quiz} flat disabled={disabled} answeringKey={answeringKey} onAnswer={onAnswer}/>}
  {m.artifact&&(m.artifact.files?.length?m.artifact.files:[m.artifact]).map((f,n)=><NativeAcademicFile key={m.id+':'+n} token={token} course={courseId} messageId={m.id} kind="artifact" onSourceAdded={onSourceAdded} path={f.url} name={f.name}/>)}
 </View>;
 if(m.role!=='ASSISTANT')return bubble;
 const actions=<NativeAcademicAnswerActions token={token} course={courseId} messageId={m.id} content={academicAnswerShareText(m)} vote={m.vote||'none'} disabled={disabled} onVote={vote=>onVote(m.id,vote)}/>;
 return <>{bubble}{actions}</>;
});
export default function NativeAcademic({token,userId,initialCourseId,onExit}:{token:string;userId:number;initialCourseId?:number;onExit?:()=>void}){const [course,setCourse]=useState<A.Course|null>(null),[fresh,setFresh]=useState(false);const deepLinkCourse=useRef(initialCourseId);useEffect(()=>{const target=deepLinkCourse.current;deepLinkCourse.current=undefined;if(!target)return;let alive=true;(async()=>{try{const list=await A.library(token);const found=(list.items||[]).find(item=>item.id===target);if(alive&&found){setCourse(found);setFresh(false)}}catch{}})();return()=>{alive=false}},[]);const courseRenderKey=useSessionRenderKey(`${token}:${userId}:course:${course?.id||0}`),libraryRenderKey=useSessionRenderKey(`${token}:${userId}:library`);return course?<CourseView key={courseRenderKey} token={token} userId={userId} course={course} fresh={fresh} onExit={onExit} back={()=>{setCourse(null);setFresh(false)}}/>:<Library key={libraryRenderKey} token={token} userId={userId} onExit={onExit} select={(c,freshCourse)=>{setCourse(c);setFresh(!!freshCourse)}}/>}
function Library({token,userId,onExit,select}:{token:string;userId:number;onExit?:()=>void;select:(c:A.Course,fresh?:boolean)=>void}){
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
 // Notlarım ilk ekranı: tek cümlelik 'Nasıl kullanılır?' kılavuzu (önceki iki
 // cümle aynı şeyi anlattığı için biri çıkarıldı) ve daraltılmış üst alan —
 // ders listesi daha çok dikey yer kaplar.
 return <View style={s.page}><HeaderBar onBack={()=>{if(onExit)onExit()}}><Text numberOfLines={1} style={s.headerCourse}>Akademik AI</Text><Text style={s.headerSep}>·</Text><Text numberOfLines={1} style={s.headerModule}>Derslerim</Text></HeaderBar><View style={s.topBlock}><Text style={s.eyebrow}>AKADEMİK ÇALIŞMA ALANI</Text><Text style={s.heading}>Notlarım</Text><Text style={s.meta}>Nasıl kullanılır? Dersini oluştur → PDF veya görüntü ekle → Dental AI Akademik ile soru sor, özet çıkar veya sınava hazırlan.</Text><View style={[s.row,{marginTop:8}]}><TextInput style={[s.input,{flex:1}]} value={q} onChangeText={setQ} maxLength={120} placeholder="Ders ara..."/><Button label="Ara" onPress={()=>void load()} disabled={busy}/></View><Button label={editor?'Ders Ekleme Formunu Kapat':'+ Ders Ekle'} onPress={()=>setEditor(v=>!v)} disabled={busy} primary={!editor}/></View><View style={{paddingHorizontal:16}}>{editor&&<View style={s.panel}><TextInput accessibilityLabel="Ders adı" style={s.input} value={title} onChangeText={setTitle} maxLength={120} placeholder="Örn. Çene Oklüzyon"/><TextInput style={s.input} value={description} onChangeText={setDescription} maxLength={500} placeholder="Örn. 3. sınıf güz dönemi" accessibilityLabel="Ders açıklaması" multiline/><Button label="Dersi Oluştur" onPress={()=>void create()} disabled={busy||!!uncertainIntent||createIntentInvalid||title.trim().length<2} primary/><Text style={s.meta}>Ders oluşturduktan sonra PDF veya fotoğraf ekleyin; kaynak yüklenmeden çalışma başlamaz.</Text>{uncertainIntent&&<><Text style={s.error}>Ders oluşturma sonucu belirsiz. Sonuç netleşene kadar yeni bir ders isteği açılmaz; aynı istekle güvenle yeniden deneyebilirsin.</Text><Button label="Ders Durumunu Kontrol Et" onPress={()=>void checkCreateReceipt()} disabled={busy}/>{uncertainIntent.request_key&&<Button label="Aynı isteği güvenle yeniden dene" onPress={()=>retryCreate()} disabled={busy}/>}<Button label="Ders Listesini Yeniden Kontrol Et" onPress={()=>void load()} disabled={busy}/>{createReceiptDeleted&&<Button label="Yeni ders isteği başlat" onPress={()=>void startFreshCreate()} disabled={busy}/>}</>}{createIntentInvalid&&<Text style={s.error}>Bekleyen ders kaydı doğrulanamadı. Güvenli yeniden deneme için destek gerekir; yeni oluşturma kilitli.</Text>}</View>}{!!error&&<View style={s.errorBox}><Text accessibilityRole="alert" style={s.error}>{error}</Text></View>}{busy&&<ActivityIndicator/>}</View><FlatList data={items} keyExtractor={c=>String(c.id)} showsVerticalScrollIndicator={false} refreshing={busy} onRefresh={()=>void load()} contentContainerStyle={{paddingHorizontal:16,paddingBottom:30,gap:10}} renderItem={({item})=><Pressable style={[s.panel,{marginVertical:0}]} accessibilityRole="button" onPress={()=>select(item)}><View style={s.row}><View style={{flex:1,gap:2}}><Text style={s.title}>{item.title}</Text><Text style={s.meta}>{item.material_count||0} dosya{item.description?' · '+item.description:''}</Text></View><Text style={{color:'#9AB0C4',fontSize:20,fontWeight:'800'}}>›</Text></View></Pressable>} ListEmptyComponent={!busy?<View style={{gap:4}}>{error?<Text style={s.meta}>Dersler alınamadı.</Text>:q.trim()?<><Text style={s.title}>Ders bulunamadı</Text><Text style={s.meta}>Arama kelimesini değiştirerek tekrar deneyebilirsin.</Text></>:<><Text style={s.title}>İlk dersini oluştur</Text><Text style={s.meta}>PDF, slayt fotoğrafı veya el yazısı notlarını derslerin altında topla.</Text></>}</View>:null} ListFooterComponent={cursor?<View style={{marginTop:6}}><Button label="Diğer Dersler" onPress={()=>void load(cursor)} disabled={busy}/></View>:null}/></View>
}
function CourseView({token,userId,course,back,fresh=false,onExit}:{token:string;userId:number;course:A.Course;back:()=>void;fresh?:boolean;onExit?:()=>void}){
 const [learning,setLearning]=useState<A.Learning|null>(null),[data,setData]=useState<A.Workspace|null>(null),[messages,setMessages]=useState<A.Message[]>([]),[older,setOlder]=useState<number|null>(null),[quizzes,setQuizzes]=useState<A.Quiz[]>([]),[index,setIndex]=useState<A.IndexStatus|null>(null),[run,setRun]=useState<A.Run|null>(null),[intent,setIntent]=useState<A.RunIntent|null>(null),[ready,setReady]=useState(false),[broken,setBroken]=useState(false),[question,setQuestion]=useState(''),[view,setView]=useState<'chat'|'sources'|'quiz'>(fresh?'sources':'chat'),[title,setTitle]=useState(course.title),[busy,setBusy]=useState(false),[progress,setProgress]=useState<number|null>(null),[error,setError]=useState(''),[uploadUnknown,setUploadUnknown]=useState(''),[uploadIntent,setUploadIntent]=useState<A.UploadIntent|null>(null),[uploadQueue,setUploadQueue]=useState<A.UploadIntent[]>([]);
 const [notice,setNotice]=useState(''),[menuOpen,setMenuOpen]=useState(false),[menuRow,setMenuRow]=useState<'progress'|'info'|'settings'|null>(null),[menuText,setMenuText]=useState(false);
 const [answering,setAnswering]=useState<string|null>(null),[settling,setSettling]=useState(false),[pulling,setPulling]=useState(false),[stopping,setStopping]=useState(false);
 // V99 (kullanıcı SS 27.12 10:07 — V98 formülü SafeAreaView üst payı yüzünden
 // eksik itiyordu): Akademik AI yazma alanı artık kökün MUTLAK pencere konumu
 // measureInWindow ile ölçülerek itilir (rootBottom − klavye screenY; koordinat
 // uzayı karışması kapalı) + klavye açıkken nav bottom inset nefes payı (beğenilen
 // yorum sayfası SS 10:12 formülü). Kök padding Stack fragment'ine güvenilir
 // ulaşmadığı için (V89 kanıtı) bu ekran KENDİ iter ve sahipliği alır.
 const {overlap:courseKbOverlap,open:courseKbOpen,rootRef:onCourseRootRef}=useKeyboardOverlap();
 const courseOwner='AcademicCourse:'+course.id;
 useEffect(()=>{setKeyboardPushOwner(courseOwner);return()=>clearKeyboardPushOwner(courseOwner)},[courseOwner]);
 const courseNavInset=(()=>{try{const insets=require('react-native-safe-area-context').useSafeAreaInsets?.();return Math.max(0,Number(insets?.bottom)||0)}catch{return 0}})();
 const composePad=courseKbOpen?courseKbOverlap+courseNavInset:courseNavInset;
 // Anında gönderim (optimistik): gönder anında input boşalır, soru balonu hemen
 // ekrana düşer; canlı çalışma balonu devralınca yerini ona bırakır. "Yeniden
 // dene" önceki denemenin soru + hata çiftini ekrandan kaldırır — aynı hata
 // satırı alt alta birikmez, yeni deneme eski çiftin yerine geçer.
 const [pendingBubble,setPendingBubble]=useState(''),[suppressed,setSuppressed]=useState(new Set<number>());
 const alive=useRef(true),lock=useRef(false),controller=useRef<AbortController|null>(null),runRef=useRef<A.Run|null>(null),runVersion=useRef(0),picked=useRef(fresh),focused=useIsFocused(),[foreground,setForeground]=useState(AppState.currentState==='active'),key=`dai.academic.run.${userId}.${course.id}`,uploadKey=`dai.academic.upload.${userId}.${course.id}`,uploadQueueKey=`dai.academic.uploads.${userId}.${course.id}`;const refreshRef=useRef(async()=>{});refreshRef.current=refresh;const onPdfSourceAdded=useCallback(()=>{void refreshRef.current()},[]);
 const chatRef=useRef<FlatList<A.Message>|null>(null),quizRef=useRef<FlatList<A.Quiz>|null>(null),msgCount=useRef(0),quizCount=useRef(0),answeringRef=useRef<string|null>(null);
 function setAnsweringKey(key:string|null){answeringRef.current=key;setAnswering(key)}
 // scrollToEnd Android'de pencereleme yarışlarında hedefin altında kalabiliyor;
 // kocaman bir offset'e scrollToOffset güvenle sona kelepçelenir.
 const scrollChatEnd=useCallback(()=>{const list=chatRef.current;if(list)try{list.scrollToOffset({offset:100000000,animated:false})}catch{}},[]);
 // Sohbet açılışında içerik ölçülür ölçülmez en sona in. İlk yerleşim sırasında
 // kaydırma komutu yerleşimle yarışabildiği için kısa gecikmelerle tekrar
 // gönderilir (chatAuto penceresi); kullanıcı aşağıdaysa konumu korunur.
 const chatAtBottom=useRef(true),chatHeight=useRef(0),chatAuto=useRef(false);
 function onChatContentSize(_w:number,h:number){
  const first=chatHeight.current===0;chatHeight.current=h;
  if(!first&&!chatAtBottom.current&&!chatAuto.current)return;
  if(first&&!chatAuto.current){
   chatAuto.current=true;scrollChatEnd();
   for(const delay of [150,450,900,1500])setTimeout(()=>{if(alive.current)scrollChatEnd()},delay);
   setTimeout(()=>{chatAuto.current=false},1900);
  }else scrollChatEnd();
 }
 function onChatScroll(e:{nativeEvent:{contentOffset:{y:number};layoutMeasurement:{height:number};contentSize:{height:number}}}){if(chatAuto.current)return;const {contentOffset:{y},layoutMeasurement:{height:vh},contentSize:{height:ch}}=e.nativeEvent;chatAtBottom.current=y+vh>=ch-120}
 useEffect(()=>{if(!notice)return;const timer=setTimeout(()=>setNotice(''),4200);return()=>clearTimeout(timer)},[notice]);
 useEffect(()=>{if(!menuOpen){setMenuRow(null);setMenuText(false)}},[menuOpen]);
 // Bitti (DONE) işaretlenen çalışmanın yanıtı sohbete yerleşene kadar bekleyen
 // balon ekranda tutulur — soru/yanıt bir anlığına kaybolup geri gelmez.
 useEffect(()=>{if(!settling)return;const timer=setTimeout(()=>setSettling(false),1500);return()=>clearTimeout(timer)},[settling]);
 useEffect(()=>{if(settling)setSettling(false)},[messages]);
 // Otomatik sona iniş (ChatGPT tarzı): kullanıcı sona yakınsa yeni içerik
 // geldikçe aşağı in; yukarı kaydırıp geçmişi okuyorsa aşağı çekilmez. Sohbet
 // sekmesine girildiğinde ve kullanıcı mesaj gönderdiğinde hep sona yapış.
 // İçerik yerleşmeden scrollToEnd sessizce etkisiz kalır; bu yüzden asıl
 // güvenilir tetikleyici onContentSizeChange'dir, gecikmeli denemeler yedektir.
 // Kaynaksız ders doğrudan kaynak sekmesiyle açılır (web ders sayfası ilkesi); sekmeler hep sabittir.
 useEffect(()=>{if(picked.current||!data)return;picked.current=true;if(!data.materials.length&&!runRef.current&&!intent)setView(v=>v==='chat'?'sources':v)},[data]);
 // Dikkat gerektiren yükleme durumu kaynak sekmesine yönlenir.
 useEffect(()=>{if(uploadUnknown&&view!=='sources')setView('sources')},[uploadUnknown]);
 function accept(r:A.Run|null){runVersion.current+=1;runRef.current=r;if(alive.current){setRun(r);if(r&&r.status==='DONE')setSettling(true)}}
 // DONE ve sonuçlanamayan (FAILED/INTERRUPTED/CANCELLED) çalışmanın sorusu ve
 // kısa sonuç satırı TEK commit'te sohbete iner ve KALICI olur: timeline (ve
 // quizler) ÖNCE çekilir, ancak sonra run kabul edilir. Böylece soru balonu
 // kaybolup biraz sonra birlikte geri gelmez; başarısız deneme kronolojik
 // yerinde kalır — yeni mesajlar üstüne gelince yukarıda durur, sohbete her
 // girişte listenin sonuna sabitlenmez.
 const landedFailures=useRef<Set<number>>(new Set());
 function failureLanded(r:A.Run){return landedFailures.current.has(r.id)||messages.some((m,n)=>!!m.kind&&n>0&&messages[n-1].role==='USER'&&messages[n-1].content===r.question)}
 async function landRun(result:A.Run|null){
  if(!result||!['DONE','FAILED','INTERRUPTED','CANCELLED'].includes(result.status)){accept(result);return}
  let landed=false;
  try{
   const [t,q]=await Promise.all([A.timeline(token,course.id),A.quizzes(token,course.id)]);
   if(alive.current){setMessages(t.items);setOlder(t.next_before);setQuizzes(q.quizzes);landed=true;
    // Çift timeline'da gerçekten varsa "inmiş" sayılır; eski sunucu/eksik veride
    // failBar ve footer yedek olarak görünmeye devam eder.
    if(result.status!=='DONE'&&t.items.some((m,n)=>!!m.kind&&n>0&&t.items[n-1].role==='USER'&&t.items[n-1].content===result.question))landedFailures.current.add(result.id)}
  }catch{}
  accept(result);
  if(landed&&alive.current)setSettling(false);
 }
 async function refresh(){
  const [w,t,q,i,l]=await Promise.allSettled([A.workspace(token,course.id),A.timeline(token,course.id),A.quizzes(token,course.id),A.indexStatus(token,course.id),A.learning(token,course.id)]);
  if(!alive.current)return;
  const blocking:string[]=[],advisory:string[]=[];
  if(w.status==='fulfilled')setData(w.value);else{setData(null);blocking.push('Ders bilgileri yüklenemedi. '+failure(w.reason))}
  // Geçici bir timeline hatası GEÇMİŞİ SİLMESİN: eski mesajlar ekranda kalır.
  if(t.status==='fulfilled'){setMessages(t.value.items);setOlder(t.value.next_before)}else advisory.push('Çalışma geçmişi şu anda yüklenemedi. "Durumu Yenile" ile tekrar deneyin.');
  if(q.status==='fulfilled')setQuizzes(q.value.quizzes);else advisory.push('Soru geçmişi şu anda yüklenemedi.');
  if(i.status==='fulfilled')setIndex(i.value);else advisory.push('Kaynak durumu yüklenemedi; kaynak listesi eksik olabilir.');
  if(l.status==='fulfilled')setLearning(l.value.learning);else setLearning(null);
  if(l.status!=='fulfilled')advisory.push('Çalışma özeti şu anda yüklenemedi.');
  if(alive.current){setError([...blocking,...advisory].join('\n'));setBroken(blocking.length>0)}
  if(blocking.length)throw Error(blocking.join('\n'));
 }
 async function restore(){const raw=await store.getItemAsync(key);let r:A.Run|null=null;
  if(raw){const saved=A.parseIntent(raw,userId,course.id);if(alive.current){setIntent(saved);setQuestion(saved.message)}r=await A.receipt(token,course.id,saved.request_key);
   if(r){await store.deleteItemAsync(key);if(alive.current){setIntent(null);setQuestion('')}}}
  // Sonuçlanmış (DONE/FAILED/INTERRUPTED/CANCELLED) çalışmanın sorusu ve kısa
  // sonuç satırı zaman çizelgesinde kronolojik yerindedir; canlı izleme yalnız
  // sürmekte olan çalışma için yapılır. Başarısız çalışma böylece sohbete her
  // girişte listenin sonuna sabitlenip geri gelmez.
  const active=r&&(r.status==='QUEUED'||r.status==='RUNNING')?r:await A.activeRun(token,course.id);
  accept(active&&['QUEUED','RUNNING'].includes(active.status)?active:null);}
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
 useEffect(()=>{if(!focused||!foreground||!ready||(!runBusy&&!indexPending))return;let stopped=false,timer:ReturnType<typeof setTimeout>,fails=0,pollWarned=false,nextIndexAt=0;async function poll(){try{const current=runRef.current;if(A.busyRun(current)){const version=runVersion.current;const next=await A.runStatus(token,course.id,current!.id);if(!stopped&&version===runVersion.current){await landRun(next);if(next?.status==='DONE')await refresh()}}if(indexPending&&Date.now()>=nextIndexAt){nextIndexAt=Date.now()+15000;const status=await A.indexStatus(token,course.id);if(!stopped)setIndex(status)}fails=0;if(pollWarned){pollWarned=false;if(!stopped&&alive.current)setError('')}}catch(e){fails++;if(!stopped&&fails>=2){pollWarned=true;setError(failure(e))}}if(!stopped&&(runBusy||indexPending))timer=setTimeout(()=>void poll(),Math.min(30000,Math.max(runBusy?5000:15000,5000*2**fails)))}timer=setTimeout(()=>void poll(),runBusy?5000:15000);return()=>{stopped=true;clearTimeout(timer)}},[focused,foreground,ready,runBusy,indexPending]);
 async function perform(work:()=>Promise<unknown>){if(lock.current)return;lock.current=true;setBusy(true);setError('');try{await work()}catch(e){if(alive.current)setError(failure(e))}finally{lock.current=false;if(alive.current)setBusy(false)}}
 async function refreshAll(){await perform(async()=>{await refresh();await restore();if(alive.current){setBroken(false);setReady(true)}})}
 async function cancelCurrentRun(){const current=runRef.current;if(!A.busyRun(current)||stopping)return;setStopping(true);try{await perform(async()=>{try{const result=await A.cancelRun(token,course.id,current!.id);if(!alive.current)return;if(!result)throw Error('İptal isteği henüz işlenmedi; "Durumu Yenile" ile kontrol edin.');await landRun(result);if(A.busyRun(result))throw Error('İptal isteği henüz işlenmedi; "Durumu Yenile" ile kontrol edin.')}catch(e){if(alive.current){try{const latest=await A.runStatus(token,course.id,current!.id);if(!alive.current||!latest)return;await landRun(latest);if(!A.busyRun(latest))return}catch{}}throw e}})}finally{if(alive.current)setStopping(false)}}
 async function start(text:string){if(!alive.current||A.busyRun(runRef.current)||lock.current)return;if(!ready||broken){setError('Bağlantı tamamlanmadı. "Durumu Yenile" ile tekrar deneyin.');return}const trimmed=text.trim();setQuestion('');setPendingBubble(trimmed);try{await perform(async()=>{let pending=intent;if(!pending){pending={user:userId,course:course.id,request_key:Crypto.randomUUID(),message:trimmed};if(!pending.message||pending.message.length>8000)throw Error('Sorunuzu 1–8000 karakter olarak yazın.');await store.setItemAsync(key,JSON.stringify(pending));if(!alive.current)return;setIntent(pending)}let result:A.Run|null;try{const existing=await A.receipt(token,course.id,pending.request_key);if(!alive.current)return;result=existing||await A.createRun(token,course.id,pending)}catch(e){
   // Sunucu isteği eş zamanlı reddetti (409: kaynaklar henüz hazır değil / sıra
   // dolu / başka çalışma sürüyor). Sonuç kesin: kalıcı 'bekleyen çalışma'
   // kartı doğurmaz — intent temizlenir, mesaj kutuda kalır, nedeni bildirimle
   // sakin biçimde açıklanır ve kaynak durumu yeniden okunur.
   const status=e&&typeof e==='object'&&'status' in e?Number((e as {status?:unknown}).status):0;
   if(status===409){
    await store.deleteItemAsync(key).catch(()=>{});
    if(!alive.current)return;
    setIntent(null);setQuestion(pending.message);setPendingBubble('');
    setNotice(failure(e));
    void A.indexStatus(token,course.id).then(status=>{if(alive.current)setIndex(status)}).catch(()=>{});
    return
   }
   throw e
  }await store.deleteItemAsync(key);if(alive.current){setIntent(null);setQuestion('')}await landRun(result)})}
   // POST kesin sonuçlandı: canlı çalışma balonu devraldıysa optimistik balon
   // kalkar (soru ekranda kalır); çalışma kurulamadıysa soru input'a geri
   // konur — hiçbir durumda kullanıcının yazdığı metin kaybolmaz.
   finally{if(alive.current){setPendingBubble('');if(!A.busyRun(runRef.current))setQuestion(trimmed)}}}
 async function pick(){await perform(async()=>{const result=await Picker.getDocumentAsync({type:['application/pdf','image/jpeg','image/png','image/webp'],multiple:true,copyToCacheDirectory:true});if(!alive.current||result.canceled||!data||!result.assets.length)return;if(uploadQueue.length)throw Error('Önce bekleyen Akademik dosya kuyruğunu tamamlayın.');if(result.assets.length>data.max_upload_count||result.assets.length>12)throw Error('Tek seferde en fazla '+data.max_upload_count+' dosya seçin.');const names=result.assets.map(asset=>asset.name.toLowerCase());if(new Set(names).size!==names.length)throw Error('Aynı dosya adını tek aktarımda birden fazla kez seçmeyin.');const pending=result.assets.map(asset=>{const mime=A.academicMimeFromName(asset.name);if(!mime)throw Error('PDF/JPG/PNG/WEBP dosyası seçin.');const supplied=(asset.mimeType||'').trim().toLowerCase();if(supplied&&supplied!=='application/octet-stream'&&supplied!==mime)throw Error('Dosya uzantısı ile içerik türü eşleşmiyor.');if(!isPrivateAcademicCacheUri(asset.uri))throw Error('Seçilen dosya uygulamanın özel önbelleğinde değil.');if(Number.isSafeInteger(asset.size)&&Number(asset.size)<1)throw Error('Boş veya geçersiz dosya seçildi.');if(Number.isSafeInteger(asset.size)&&Number(asset.size)>data.max_file_bytes)throw Error('Bir dosya dersin boyut sınırını aşıyor.');return {version:2,user:userId,course:course.id,name:asset.name,mime,uri:asset.uri,size:Number.isSafeInteger(asset.size)&&Number(asset.size)>0?Number(asset.size):null,request_key:Crypto.randomUUID()} as A.UploadIntent});const queue=createAcademicUploadQueue(userId,course.id,pending);/* durable-first invariant: await persistUploadQueue(queue.items) always precedes await processUploadQueue(queue.items) */await persistUploadQueue(queue.items);await processUploadQueue(queue.items,false)})}
 const disabled=busy||!ready,quizItems=messages.flatMap(m=>m.quiz?[quizzes.find(x=>x.message_id===m.id)||m.quiz]:[]);
 useEffect(()=>{if(quizItems.length>quizCount.current){quizCount.current=quizItems.length;const list=quizRef.current;if(list)try{list.scrollToEnd({animated:false})}catch{}}},[quizItems]);
 useEffect(()=>{if(!runBusy)return;const timer=setTimeout(scrollChatEnd,60);return()=>clearTimeout(timer)},[runBusy,scrollChatEnd]);
 const hasMaterials=!!data&&data.materials.length>0;
 // Kullanıcının çalışması gönderildiği an sunucu tarafından ele alınır: kuyrukta
 // başka iş varmış algısı yaratan "Sırada" etiketi kullanılmaz; QUEUED dahil her
 // aşamada "Çalışıyor" gösterilir. Sunucu stage alanını varsayılan olarak Türkçe
 // 'Sırada' döndürebildiği için o anahtar da eşlenir.
 const RUN_STATUS_TR:Record<string,string>={QUEUED:"Çalışıyor",PENDING:"Çalışıyor",RUNNING:"Çalışıyor",DONE:"Tamamlandı",FAILED:"Başarısız",INTERRUPTED:"Yarıda kesildi",CANCELLED:"İptal edildi"};
 const RUN_STAGE_TR:Record<string,string>={QUEUED:"Çalışıyor",PENDING:"Çalışıyor",'Sırada':"Çalışıyor",PLANNING:"Planlama",READING:"Kaynak okuma",ANSWERING:"Yanıt hazırlama",QUIZ:"Soru hazırlama",DONE:"Tamamlandı",FAILED:"Başarısız"};
 const INDEX_STATE_TR:Record<string,string>={QUEUED:"Sırada",PENDING:"Sırada",PREPARING:"Hazırlanıyor",UPDATING:"Güncelleniyor",RUNNING:"Çalışıyor",READY:"Hazır",DONE:"Tamamlandı",FAILED:"Başarısız",INDEXED:"Dizine eklendi"};
 const trIndexState=(value:string|undefined|null)=>INDEX_STATE_TR[String(value||'').toUpperCase()]||String(value||'');
 const runTitle=run?(()=>{const stage=RUN_STAGE_TR[run.stage]||run.stage,status=RUN_STATUS_TR[run.status]||run.status;return stage===status?stage:stage+' · '+status})():'';
 // ⋮ menü verisi: önce dizin dosyaları, yoksa ders kaynakları; yanıt atıflarıyla birleştirilir.
 function courseFileSources():MenuSource[]{const files=(index?.files||[]).map(f=>({title:f.filename,state:f.state}));return files.length?files:(data?.materials||[]).map(m=>({title:m.name,state:m.index_status}))}
 function mergeSources(primary:MenuSource[],secondary:MenuSource[]):MenuSource[]{const seen=new Set<string>();return [...primary,...secondary].filter(source=>{const key=source.title.trim().toLowerCase();if(seen.has(key))return false;seen.add(key);return true})}
 function chatSources():MenuSource[]{const last=[...messages].reverse().find(x=>x.role==='ASSISTANT');return last?mergeSources(last.sources.map(source=>({title:source.title||source.display_name||source.filename||'Ders notu',meta:source.page?'s. '+source.page:undefined})),courseFileSources()):courseFileSources()}
 function chatText():string{const last=[...messages].reverse().find(x=>x.role==='ASSISTANT');return last?academicAnswerShareText(last):(run?.partial||'')}
 // Web (notes_ai.html) renderLearning karşılıkları: durum hapı ve ipucu.
 const learningStateText=runBusy?'Çalışıyor':learning?(learning.due_count?'Tekrar zamanı':learning.weak_count?'Pekiştirme gerekli':learning.practiced_facts?'Güncel':'İlk adım'):'Hazırlanıyor';
 const learningHint=learning&&learning.practiced_facts?learning.weak_count+' bilgiye odaklan · '+learning.due_count+' tekrar bekliyor':'Cevaplarını değerlendirerek başlayalım';
 const reviewLabel=learning&&(learning.weak_count||learning.due_count)?'Eksiklerimden 5 Soru':learning&&learning.practiced_facts?'Yeni 5 Soru Hazırla':'İlk 5 Sorumu Hazırla';
 const reviewPrompt=learning&&(learning.weak_count||learning.due_count)?'Son değerlendirmelerimde yanlış yaptığım veya tekrar zamanı gelen konulardan, notlara dayanarak 5 yeni soru hazırla. Önceki soruları tekrarlama, cevap anahtarını şimdilik gösterme.':'Bu ders notlarından farklı konuları kapsayan 5 yeni çoktan seçmeli soru hazırla. Önceki soruları tekrarlama, cevap anahtarını şimdilik gösterme.';
 // Web paritesi: kaynaklar hazır olmadan gönderim pasiftir; pasif düğme nedenini bildirimle açıklar.
 const blockedNotice=!ready?'':runBusy?'Yanıtın hazırlanıyor; işlem tamamlanınca devam edebilirsin.':!!intent?'Bekleyen bir çalışmanın sonucu kontrol edilmeden yeni mesaj gönderilemez.':!hasMaterials?'Kaynaklar hazır değil. Önce "Kaynaklar" sekmesinden ders notu ekleyin.':!index||!index.ready?'Kaynaklar hazır değil. Durumu "Kaynaklar" sekmesinden kontrol edin.':'';
 // Web #studyChatStatus karşılığı: besteci altındaki durum satırı.
 function indexLine(){if(!ready||broken||runBusy||!hasMaterials||!index)return '';if(!index.ready)return index.state==='failed'?'Henüz kullanılabilir dosya yok. Dosyaların durumunu "⋮" menüsünden inceleyebilirsin.':'Ders notları hazırlanıyor. Hazır olan ilk dosyayla çalışmaya başlayabilirsin.';if(!index.complete)return 'Hazır olan '+index.completed+' dosyayla çalışabilirsin.';return ''}
 const statusText=broken?'':(error||indexLine());
 // Quiz cevabı artık global kilitleme kullanmaz: yalnız ilgili soru bekler,
 // şıklar ve diğer kartlar dokunulabilir kalır — sayfa yenilenmiş gibi ağır gelmez.
 const handleAnswer=useCallback((quiz:A.Quiz,q:A.Question,choice:string)=>{const key=quiz.message_id+':'+q.number;if(answeringRef.current||q.result)return;setAnsweringKey(key);void(async()=>{try{const result=await A.answer(token,course.id,quiz.message_id,q.number,choice);if(!result.quiz)throw Error('Cevap kaydedildi; soru setini yeniden açın.');if(alive.current)setQuizzes(old=>[...old.filter(v=>v.message_id!==result.quiz.message_id),result.quiz]);const l=await A.learning(token,course.id);if(alive.current)setLearning(l.learning)}catch(e){if(alive.current)setError(failure(e))}finally{if(alive.current)setAnsweringKey(null)}})()},[token,course.id]);
 const handleVote=useCallback((id:number,vote:A.AcademicVote)=>{setMessages(old=>old.map(item=>item.id===id?{...item,vote}:item))},[]);
 // Pull-to-refresh kendi göstergesini kullanır; arka plan işlemleri (quiz cevabı
 // gibi) artık listenin en üstünde yanlış bir yenilenme animasyonu tetiklemez.
 function pullRefresh(){if(pulling)return;setPulling(true);void refreshAll().finally(()=>{if(alive.current)setPulling(false)})}
 const brokenPanel=broken&&!!error?<View style={s.panel}><Text accessibilityRole="alert" style={s.error}>{error}</Text><Button label="Durumu Yenile" ghost disabled={busy} onPress={()=>void refreshAll()}/></View>:null;
 const loadingPanel=!ready&&!broken?<View style={s.panel}><View style={s.row}><ActivityIndicator/><Text style={s.meta}>Ders yükleniyor…</Text></View></View>:null;
 const advisoryPanel=!!error&&!broken?<View style={s.errorBox}><Text accessibilityRole="alert" style={s.error}>{error}</Text></View>:null;
 const uploadPanel=!!uploadUnknown?<View style={s.panel}><Text style={s.error}>Bu dosyanın yüklemesi tamamlanamadı: {uploadIntent?.name||uploadUnknown}. {uploadQueue.length>1?`Kuyrukta ${uploadQueue.length} dosya var; kalanlar da güvenle saklandı.`:''} Listeyi yenileyip tekrar deneyin.</Text>{uploadIntent?<Button label="Tekrar Dene" disabled={busy||!data} onPress={()=>void retryUpload()}/>:<Text style={s.error}>Bu dosya eski uygulama sürümüyle başlatıldığı için otomatik olarak doğrulanamıyor. Yanlış eşleşmeyi önlemek için önce kaynak listesini yenileyin.</Text>}</View>:null;
 // Sabit üst bar (tek satır başlık + sekmeler + ⋮): ders adı modül adının
 // solunda tek satırda; "Dental AI Akademik" alt yazısı yok — sohbet alanı büyür.
 const topBar=<View style={s.topBar}>
  <HeaderBar onBack={()=>{if(onExit)onExit()}}><Text numberOfLines={1} style={s.headerCourse}>{data?.course.title||course.title}</Text><Text style={s.headerSep}>·</Text><Text numberOfLines={1} style={s.headerModule}>Akademik AI</Text></HeaderBar>
  <View style={s.tabRow}>
   <View style={s.segmentRow}>{(['chat','sources','quiz'] as const).map(v=><Pressable key={v} accessibilityRole="button" accessibilityState={{selected:view===v}} onPress={()=>setView(v)} style={[s.segment,view===v&&s.segmentActive]}><Text style={[s.segmentText,view===v&&s.segmentTextActive]}>{v==='chat'?'Çalışma':v==='sources'?'Kaynaklar':'Sorular'}</Text></Pressable>)}</View>
   <Dots onPress={()=>setMenuOpen(true)}/>
  </View>
 </View>;
 // Öneri balonu (ChatGPT tarzı): kaynaklar hazırlandıktan ve sohbet boşken
 // bir kez görünür; konuşma başlayınca kaybolur. Eski sabit chip satırı kaldırıldı.
 const chipDisabled=disabled||!index?.ready||!!intent||broken||runBusy;
 const starter=(ready||broken)&&!intent&&!messages.length?(hasMaterials?
  <View style={[s.bubble,s.aiBubble]}>
   <Text style={s.bubbleRole}>Dental AI Akademik</Text>
   <Text style={s.body}>Kaynakların hazır. Nereden başlayalım?</Text>
   <View style={s.row}>
    <Chip label="Özetle" disabled={chipDisabled} onPress={()=>void start('Bu ders notlarını sınav odaklı ve yüksek verimli şekilde özetle. Önce ana başlıkları, sonra kritik ayrıntıları ver.')}/>
    <Chip label="Bana Öğret" disabled={chipDisabled} onPress={()=>void start('Bu ders notlarıyla adım adım çalışalım. İlk konudan başla: kısa bir açıklama ve nottan bir örnek ver, sonra anlamamı kontrol eden tek bir soru sor ve yanıtımı bekle. Sonraki anlatımı cevabıma göre ayarla.')}/>
    <Chip label="Soru Hazırla" disabled={chipDisabled} onPress={()=>void start('Bu ders notlarından 20 zorlayıcı çoktan seçmeli soru hazırla. Cevap anahtarını şimdilik gösterme; cevaplarımı değerlendirmek için bekle.')}/>
   </View>
  </View>
 :<View style={{gap:8,paddingVertical:16}}><Text style={s.title}>Önce bir not ekle</Text><Text style={s.meta}>Bu sohbet yalnızca bu derse yüklediğin PDF ve fotoğraflardan çalışır.</Text><Button label="Kaynak Yükle" primary disabled={busy||!data} onPress={()=>setView('sources')}/></View>):null;
 const intentCard=!!intent&&!run?<View style={s.panel}><Text style={s.error}>Bekleyen bir çalışma var; sonucu kontrol edilmeden yeni bir çalışma başlamaz.</Text><Text style={s.body}>{intent.message}</Text><Button label="Sonucu Kontrol Et ve Vazgeç" disabled={disabled||runBusy} onPress={()=>void perform(async()=>{const existing=await A.receipt(token,course.id,intent.request_key);if(existing){accept(existing);throw Error('Çalışma zaten kayıtlı; "Durumu Yenile" ile görebilirsin.')}await store.deleteItemAsync(key);if(alive.current){setIntent(null);setBroken(false)}})}/><Button label="Aynı Çalışmayı Sürdür" disabled={disabled||broken||runBusy} onPress={()=>void start(intent.message)}/></View>:null;
 // "Yeniden dene" ile gölgede bırakılan eski deneme çiftleri listede gizlenir.
 const chatItems=messages.filter(m=>!suppressed.has(m.id));
 const chatList=<FlatList ref={chatRef} style={{flex:1}} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false} data={chatItems} keyExtractor={m=>String(m.id)} refreshing={pulling} onRefresh={pullRefresh} scrollEventThrottle={16} onContentSizeChange={onChatContentSize} onScroll={onChatScroll}
  ListHeaderComponent={<>
   {brokenPanel}
   {loadingPanel}
   {starter}
   {older&&<Button label="Önceki Çalışmalar" disabled={busy} onPress={()=>void perform(async()=>{const next=await A.timeline(token,course.id,older);if(alive.current){setMessages(old=>[...next.items.filter(m=>!old.some(o=>o.id===m.id)),...old]);setOlder(next.next_before)}})}/>}
   {intentCard}
  </>}
  renderItem={({item,index:position})=>{
   // Sonuçlanamayan çalışmanın kalıcı işaret satırı: soru balonunun hemen
   // altında, kronolojik yerinde — kompakt satır + yeniden dene düğmesi.
   if(item.kind&&item.role==='ASSISTANT'){let question='',priorId=0;for(let n=position-1;n>=0;n--){if(chatItems[n].role==='USER'){question=chatItems[n].content;priorId=chatItems[n].id;break}}
    return <View style={s.replayRow}>
     <Text style={s.failText}>{item.content||'Akademik AI bu işlemi tamamlayamadı.'}</Text>
     {!!question&&<Pressable accessibilityRole="button" accessibilityLabel="Yeniden dene" accessibilityHint="Aynı soruyu yeniden gönderir." accessibilityState={{disabled:disabled||!index?.ready||!!intent}} disabled={disabled||!index?.ready||!!intent} onPress={()=>{setSuppressed(prev=>{const next=new Set(prev);if(priorId)next.add(priorId);next.add(item.id);return next});void start(question)}} style={s.replayBtn}><RefreshIcon size={18} color={disabled||!index?.ready||!!intent?'#B6C0CC':'#1769AA'}/></Pressable>}
    </View>}
   const q=item.quiz&&(quizzes.find(x=>x.message_id===item.id)||item.quiz);
   return <MessageBubble m={item} quiz={q} token={token} courseId={course.id} disabled={disabled} answeringKey={answering&&answering.startsWith(item.id+':')?answering:null} onAnswer={handleAnswer} onVote={handleVote} onSourceAdded={onPdfSourceAdded}/>}}
  ListFooterComponent={<>
   {!!pendingBubble&&!run&&<><View style={[s.bubble,s.userBubble]}><Text style={[s.bubbleRole,s.bubbleRoleUser]}>Sen</Text><Text style={s.userText}>{pendingBubble}</Text></View><View style={[s.bubble,s.aiBubble]}><Text style={s.bubbleRole}>Dental AI Akademik</Text><View style={s.row}><ActivityIndicator/><Text style={s.passiveLine}>Çalışma başlatılıyor…</Text></View></View></>}
   {runBusy&&run&&<><View style={[s.bubble,s.userBubble]}><Text style={[s.bubbleRole,s.bubbleRoleUser]}>Sen</Text><Text style={s.userText}>{run.question}</Text></View><View style={[s.bubble,s.aiBubble]}><Text style={s.bubbleRole}>Dental AI Akademik</Text><Text style={s.passiveLine}>{runTitle||'Yanıt hazırlanıyor...'}</Text>{!!run.partial&&<NativeAnswerText value={run.partial}/>}<Text style={s.passiveLine}>İşlem devam ediyor…</Text></View></>}
   {settling&&run&&!runBusy&&<View style={[s.bubble,s.aiBubble]}><Text style={s.bubbleRole}>Dental AI Akademik</Text><Text style={s.passiveLine}>{runTitle||'Tamamlandı'}</Text>{!!run.partial&&<NativeAnswerText value={run.partial}/>}</View>}
   {run&&!runBusy&&!settling&&['FAILED','INTERRUPTED','CANCELLED'].includes(run.status)&&!failureLanded(run)&&
    <View style={[s.bubble,s.userBubble]}><Text style={[s.bubbleRole,s.bubbleRoleUser]}>Sen</Text><Text style={s.userText}>{run.question}</Text></View>}
   {!!run?.partial&&run&&!runBusy&&!settling&&['FAILED','INTERRUPTED','CANCELLED'].includes(run.status)&&!failureLanded(run)&&<View style={[s.bubble,s.aiBubble]}><Text style={s.bubbleRole}>Dental AI Akademik</Text><NativeAnswerText value={run.partial}/></View>}
  </>}
 />;
 // Başarısız çalışma göstergesi: listenin içinde değil, kompozörün TAM ÜSTÜNDE
 // sabit kırmızı çubuk — kullanıcının isteğiyle her zaman en altta durur.
 const failBar=(run&&!runBusy&&!settling&&['FAILED','INTERRUPTED','CANCELLED'].includes(run.status)&&!failureLanded(run))?<View style={s.failBar} accessibilityRole="alert">
  <Text style={s.failText}>{run.status==='CANCELLED'?'İşlem durduruldu.':'Akademik AI bu işlemi tamamlayamadı.'}</Text>
  <Pressable accessibilityRole="button" accessibilityLabel="Yeniden dene" accessibilityHint="Aynı soruyu yeniden gönderir." accessibilityState={{disabled:disabled||!index?.ready||!!intent}} disabled={disabled||!index?.ready||!!intent} onPress={()=>void start(run.question)} style={s.replayBtn}><RefreshIcon size={20} color={disabled||!index?.ready||!!intent?'#B6C0CC':'#B42318'}/></Pressable>
 </View>:null;
 function chatView(){return <>{chatList}{!!statusText&&<Text accessibilityRole="alert" style={error?s.statusError:s.statusLine}>{statusText}</Text>}{failBar}<Toast notice={notice}/><NativeAcademicComposer value={question} onChangeText={setQuestion} onSend={()=>void start(question)} disabled={!ready} blockedNotice={blockedNotice} onBlocked={setNotice} running={runBusy} stopping={stopping} onStop={()=>void cancelCurrentRun()} bottomInset={composePad}/></>}
 // Kaynak sekmesi (web ders sayfası ilkesi): yalnızca yeni kaynak ekleme + durum renkli mevcut kaynak listesi.
 function sourcesView(){return <FlatList style={{flex:1}} showsVerticalScrollIndicator={false} data={data?.materials||[]} keyExtractor={m=>String(m.id)} refreshing={pulling} onRefresh={pullRefresh}
  ListHeaderComponent={<>
   {brokenPanel}
   {loadingPanel}
   {!broken&&advisoryPanel}
   {fresh&&<View style={s.panel}><Text style={s.body}>Ders oluşturuldu. Şimdi kaynak yükleyin; kaynak yüklenmeden çalışma başlamaz.</Text></View>}
   {uploadPanel}
   <View style={s.panel}><Button label="Kaynak Yükle" primary disabled={disabled||!!uploadUnknown} onPress={()=>void pick()}/>{progress!==null&&<ProgressBar value={progress} label={'Yükleniyor: %'+Math.round(progress*100)+(uploadQueue.length>1?' · sırada '+uploadQueue.length+' dosya':'')}/>}<Text style={s.meta}>PDF/JPG/PNG/WEBP · dosya başına {Math.round((data?.max_file_bytes||0)/1024/1024)} MB.{index&&index.ready&&hasMaterials?' Kaynaklar çalışmaya hazır; çalışma sekmesinden soru sorabilirsin.':' Kaynaklar hazır olduğunda çalışma açılır.'}</Text></View>
   {index&&!index.ready&&hasMaterials&&<View style={s.panel}><Text style={s.title}>Kaynaklar doğrulanıyor</Text><View style={s.row}><Text style={[s.title,{flex:1,fontSize:15}]}>Kaynak durumu: {trIndexState(index.state)}</Text><Text style={s.fileMeta}>{index.completed}/{index.total}</Text></View><ProgressBar value={index.total?index.completed/index.total:0} label={'Kaynaklar doğrulanıyor · '+trIndexState(index.state)+(index.total?' ('+index.completed+'/'+index.total+')':'')}/></View>}
   {ready&&!hasMaterials&&<View style={s.panel}><Text style={s.title}>Bu dersin kaynağı yok</Text><Text style={s.body}>Önce ders notunuzu veya PDF'inizi yükleyin; sonra çalışmaya başlayabilirsiniz.</Text></View>}
  </>}
  renderItem={({item})=>{const file=index?.files.find(f=>f.filename===item.name);return <View style={s.fileRow}><View style={{flex:1,gap:2}}><Text numberOfLines={1} ellipsizeMode="middle" style={s.fileName}>{item.name}</Text>{!!file?.message&&<Text style={s.fileMeta}>{file.message}</Text>}</View><Badge state={file?.state||item.index_status}/></View>}}
  ListFooterComponent={data?.next_before?<Button label="Diğer Kaynaklar" disabled={busy} onPress={()=>void perform(async()=>{const next=await A.workspace(token,course.id,data.next_before!);if(alive.current)setData(v=>v?{...next,materials:[...v.materials,...next.materials.filter(m=>!v.materials.some(old=>old.id===m.id))]}:next)})}/>:null}
 />}
 function quizView(){return <FlatList ref={quizRef} style={{flex:1}} showsVerticalScrollIndicator={false} data={quizItems} keyExtractor={q=>String(q.message_id)} refreshing={pulling} onRefresh={pullRefresh}
  ListHeaderComponent={<>{brokenPanel}{loadingPanel}{!broken&&advisoryPanel}<Text style={s.meta}>Şıkkı seç; sonucu hemen altında gör. İlk cevabın kaydedilir.</Text></>}
  renderItem={({item})=><QuizCard quiz={item} disabled={disabled} answeringKey={answering&&answering.startsWith(item.message_id+':')?answering:null} onAnswer={handleAnswer}/>}
  ListEmptyComponent={ready?<View style={{gap:4,paddingVertical:16}}><Text style={s.title}>Henüz soru seti yok</Text><Text style={s.meta}>"Çalışma" sekmesindeki "Soru Hazırla" ile ilk setini oluşturabilirsin.</Text></View>:null}
 />}
 // ⋮ paneli: web study-academic-overflow içeriği (kaynak dosyalar, çalışma durumu, sohbet bilgisi, ayarlar).
 const menu=menuOpen?<Modal visible={menuOpen} transparent animationType="slide" onRequestClose={()=>setMenuOpen(false)}>
  <View style={s.sheetWrap}>
   <Pressable accessibilityRole="button" accessibilityLabel="Seçenekleri kapat" style={s.sheetBackdrop} onPress={()=>setMenuOpen(false)}/>
   <View style={s.sheet}>
    <View style={s.row}><View style={{flex:1,gap:2}}><Text numberOfLines={1} style={s.sheetTitle}>{data?.course.title||course.title}</Text></View><Badge state={runBusy?'RUNNING':index?(index.ready?'READY':'PREPARING'):'PENDING'}/></View>
    <ScrollView style={s.sheetScroll} nestedScrollEnabled>
     <Text style={s.sheetSection}>Kullanılabilir Kaynaklar</Text>
     {index&&<Text style={s.meta}>{index.completed}/{index.total} dosya kullanılabilir · {index.complete?'Tüm dosyalar hazır.':'Yanıtlar yalnızca hazır dosyalardan oluşturulur.'}</Text>}
     {chatSources().length?chatSources().map((source,n)=><View key={n} style={s.sheetRow}><View style={{flex:1,gap:2}}><Text numberOfLines={2} style={s.sheetRowTitle}>{source.title}</Text>{!!source.meta&&<Text style={s.sheetRowMeta}>{source.meta}</Text>}</View>{source.state?<Badge state={source.state}/>:null}</View>):<Text style={s.meta}>Kaynak bilgisi bulunamadı.</Text>}
     {!!chatText().trim()&&<Button label={menuText?'Çalışma Metnini Gizle':'Çalışma Metnini Kopyala'} onPress={()=>{void Clipboard.setStringAsync(chatText()).catch(()=>{});setMenuText(v=>!v)}}/>}
     {menuText&&<View style={{gap:8}}><View style={s.sheetText}><NativeAnswerText value={chatText()}/></View><Button label="Paylaş" ghost onPress={()=>{if(chatText().trim())void Share.share({message:chatText(),title:'Dental AI Akademik'}).catch(()=>{})}}/></View>}
     <Pressable accessibilityRole="button" accessibilityState={{expanded:menuRow==='progress'}} onPress={()=>setMenuRow(menuRow==='progress'?null:'progress')} style={s.menuRow}><Text style={s.menuIcon}>◷</Text><View style={{flex:1,gap:2}}><Text style={s.menuRowTitle}>Çalışma Durumu</Text><Text style={s.menuRowMeta}>{learningHint}</Text></View><Text style={s.menuPill}>{learningStateText}</Text></Pressable>
     {menuRow==='progress'&&<View style={s.menuBody}>
      {learning&&<View style={s.statGrid}>{([['Bilgi',learning.practiced_facts],['Doğru',learning.correct],['Yanlış',learning.wrong],['Tekrar',learning.due_count]] as const).map(([label,value])=><View key={label} style={s.statBox}><Text style={s.statNumber}>{value}</Text><Text style={s.statLabel}>{label}</Text></View>)}</View>}
      {learning&&learning.review.slice(0,4).map((r,n)=><Text key={n} style={s.meta}>{r.fact} · {r.source}</Text>)}
      <Button label={reviewLabel} disabled={disabled||runBusy||!!intent||!index?.ready} onPress={()=>{setMenuOpen(false);void start(reviewPrompt)}}/>
      <Button label="Güncelle" ghost disabled={busy} onPress={()=>void perform(async()=>{const l=await A.learning(token,course.id);if(alive.current)setLearning(l.learning)})}/>
     </View>}
     <Pressable accessibilityRole="button" accessibilityState={{expanded:menuRow==='info'}} onPress={()=>setMenuRow(menuRow==='info'?null:'info')} style={s.menuRow}><Text style={s.menuIcon}>⌘</Text><View style={{flex:1,gap:2}}><Text style={s.menuRowTitle}>Sohbet Bilgisi</Text><Text style={s.menuRowMeta}>Bu sohbet neyi kaynak kullanır?</Text></View></Pressable>
     {menuRow==='info'&&<View style={s.menuBody}><Text style={s.body}>Bu sohbet bu derse eklediğin notları kaynak olarak kullanır. Yanıtları kaynaklarıyla kontrol edin; AI yanıtı akademik doğrulamanın yerini tutmaz.</Text><Text style={s.meta}>{data?.materials.length||0} kaynak dosyası</Text></View>}
     <Pressable accessibilityRole="button" accessibilityState={{expanded:menuRow==='settings'}} onPress={()=>setMenuRow(menuRow==='settings'?null:'settings')} style={s.menuRow}><Text style={s.menuIcon}>⚙</Text><View style={{flex:1,gap:2}}><Text style={s.menuRowTitle}>Ayarlar</Text><Text style={s.menuRowMeta}>Ders adı, sohbet geçmişi ve kaynak yönetimi</Text></View></Pressable>
     {menuRow==='settings'&&<View style={s.menuBody}>
      <TextInput accessibilityLabel="Ders adı" style={s.input} value={title} onChangeText={setTitle} maxLength={120}/>
      <Button label="Ders Adını Kaydet" disabled={disabled||title.trim().length<2} onPress={()=>void perform(async()=>{await A.renameCourse(token,course.id,title.trim());await refresh()})}/>
      <Button label="Yeni Sohbet / Geçmişi Temizle" disabled={disabled||runBusy||!!intent} onPress={()=>Alert.alert("Sohbeti temizle","Bu dersin sohbet geçmişi temizlensin mi?",[{text:"Vazgeç",style:"cancel"},{text:"Temizle",style:"destructive",onPress:()=>void perform(async()=>{await A.clearHistory(token,course.id);accept(null);await refresh()})}])}/>
      {(data?.materials||[]).map(m=><View key={m.id} style={s.sheetRow}><View style={{flex:1,gap:2}}><Text numberOfLines={1} style={s.sheetRowTitle}>{m.name}</Text><Text style={s.fileMeta}>{Math.round(m.size/1024)} KB</Text></View><NativeAcademicFile token={token} course={course.id} kind="material" path={m.url} name={m.name} mime={m.mime} size={m.size}/><Button label="Kaynağı Sil" ghost disabled={disabled||runBusy} onPress={()=>Alert.alert('Kaynağı sil','Bu kaynağa bağlı sorular yeniden doğrulama gerektirebilir.',[{text:'Vazgeç',style:'cancel'},{text:'Sil',style:'destructive',onPress:()=>void perform(async()=>{await A.deleteMaterial(token,course.id,m.id);await refresh()})}])}/></View>)}
      <Button label="Dersi ve Çalışmalarını Sil" disabled={disabled||runBusy} onPress={()=>Alert.alert('Dersi sil','Ders, kaynaklar ve çalışmalar silinecek.',[{text:'Vazgeç',style:'cancel'},{text:'Sil',style:'destructive',onPress:()=>void perform(async()=>{await A.deleteCourse(token,course.id);if(alive.current)back()})}])}/>
     </View>}
    </ScrollView>
    <Button label="Derslerime Dön" ghost onPress={()=>{setMenuOpen(false);back()}}/>
    <Button label="Durumu Yenile" ghost disabled={busy} onPress={()=>{setMenuOpen(false);void refreshAll()}}/>
    <Button label="Vazgeç" ghost onPress={()=>setMenuOpen(false)}/>
   </View>
  </View>
 </Modal>:null;
 // V99: ölçüm measureInWindow'a taşındı (V98'de KAV onLayout'i yuttuğu için iç
 // View'da onLayout ölçümü vardı); ref yutulmaz, mutlak konum her zaman gerçek.
 return <KeyboardAvoidingView style={{flex:1}} behavior={Platform.OS==='ios'?'padding':undefined}><View style={s.page} ref={onCourseRootRef}>{topBar}<View style={{flex:1,paddingHorizontal:16}}>{view==='sources'?sourcesView():view==='quiz'?quizView():chatView()}</View>{menu}</View></KeyboardAvoidingView>
}
const s=StyleSheet.create({page:{flex:1,backgroundColor:'#F6F8FC'},headerBar:{flexDirection:'row',alignItems:'center',gap:8,paddingHorizontal:12,paddingTop:8,paddingBottom:2,backgroundColor:'#F6F8FC'},backArrow:{width:34,height:34,borderRadius:17,alignItems:'center',justifyContent:'center',backgroundColor:'#F1F5F9'},backArrowText:{fontSize:19,lineHeight:22,fontWeight:'800',color:'#102A43'},headerTitles:{flex:1,flexDirection:'row',alignItems:'center',gap:6},headerCourse:{flexShrink:1,fontSize:15,fontWeight:'800',color:'#102A43'},headerSep:{fontSize:13,fontWeight:'800',color:'#9AB0C4'},headerModule:{flexShrink:1,fontSize:13,fontWeight:'700',color:'#64748B'},topBar:{paddingHorizontal:8,paddingTop:0,paddingBottom:4,gap:6,backgroundColor:'#F6F8FC'},tabRow:{flexDirection:'row',alignItems:'center',gap:8,paddingHorizontal:8},titleBlock:{gap:1},courseTitle:{fontSize:15,fontWeight:'800',color:'#102A43'},brandSmall:{fontSize:11,fontWeight:'600',color:'#64748B'},topBlock:{paddingHorizontal:16,paddingTop:8,paddingBottom:2,gap:3},eyebrow:{fontSize:11,fontWeight:'800',letterSpacing:1.1,color:'#64748B'},heading:{fontSize:19,fontWeight:'800',color:'#102A43'},title:{fontSize:16,fontWeight:'700',lineHeight:24,color:'#14243B'},body:{fontSize:15,lineHeight:24,color:'#14243B'},meta:{fontSize:13,lineHeight:21,color:'#64748B'},row:{flexDirection:'row',flexWrap:'wrap',gap:8,alignItems:'center'},panel:{padding:16,borderWidth:1,borderColor:'#DCE4ED',borderRadius:16,backgroundColor:'#FFF',gap:10,marginVertical:7},input:{borderWidth:1,borderColor:'#DCE4ED',borderRadius:12,padding:12,minHeight:42,color:'#14243B',backgroundColor:'#FFF'},button:{minHeight:44,paddingHorizontal:14,borderRadius:11,backgroundColor:'#EAF1F8',alignItems:'center',justifyContent:'center'},action:{color:'#1769AA',fontWeight:'700'},primary:{backgroundColor:'#102A43'},primaryAction:{color:'#FFF',fontWeight:'800'},ghost:{backgroundColor:'transparent',borderWidth:1,borderColor:'#DCE4ED'},chip:{minHeight:40,paddingHorizontal:14,borderRadius:14,backgroundColor:'#102A43',alignItems:'center',justifyContent:'center'},chipAction:{color:'#FFF',fontWeight:'700',fontSize:13},chipRow:{flexDirection:'row',flexWrap:'wrap',gap:8,paddingVertical:8},segmentRow:{flex:1,flexDirection:'row',padding:3,backgroundColor:'#E9EFF5',borderRadius:13,gap:3},segment:{flex:1,alignItems:'center',paddingVertical:8,borderRadius:10},segmentActive:{backgroundColor:'#102A43'},segmentText:{fontSize:12.5,fontWeight:'700',color:'#3A5570'},segmentTextActive:{color:'#FFF',fontWeight:'800'},statGrid:{flexDirection:'row',gap:8,marginTop:2},statBox:{flex:1,backgroundColor:'#F1F5F9',borderRadius:12,paddingVertical:10,alignItems:'center',gap:2},statNumber:{fontSize:19,fontWeight:'800',color:'#102A43'},statLabel:{fontSize:11,color:'#64748B',fontWeight:'600'},badge:{fontSize:10,fontWeight:'800',paddingHorizontal:8,paddingVertical:3,borderRadius:20,overflow:'hidden'},backLink:{color:'#1769AA',fontWeight:'800',paddingVertical:6,fontSize:14},track:{height:10,borderRadius:6,backgroundColor:'#E3EBF3',overflow:'hidden'},trackFill:{height:10,backgroundColor:'#102A43',borderRadius:6},fileRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:12,borderBottomWidth:1,borderColor:'#EDF1F5'},fileName:{flex:1,fontSize:14,fontWeight:'700',color:'#14243B'},fileMeta:{fontSize:11,color:'#64748B'},optionRow:{flexDirection:'row',alignItems:'center',gap:10,borderWidth:1,borderColor:'#D5DFE9',borderRadius:14,padding:12,backgroundColor:'#FFF'},optionLetter:{width:32,height:32,borderRadius:16,borderWidth:1,borderColor:'#CBD5E1',alignItems:'center',justifyContent:'center'},optionLetterChosen:{backgroundColor:'#102A43',borderColor:'#102A43'},quizCorrect:{backgroundColor:'#EEF9F2',borderColor:'#419668'},quizWrong:{backgroundColor:'#FFF1F0',borderColor:'#C65C55'},bubble:{maxWidth:'88%',borderRadius:16,paddingHorizontal:14,paddingVertical:12,borderWidth:1,borderColor:'#DCE4ED',backgroundColor:'#FFF',marginVertical:7,gap:6},aiBubble:{alignSelf:'flex-start'},userBubble:{alignSelf:'flex-end',backgroundColor:'#102A43',borderColor:'#102A43'},bubbleRole:{fontSize:12,color:'#64748B',fontWeight:'600'},bubbleRoleUser:{color:'#B9C6D6'},userText:{color:'#FFF',fontSize:15,lineHeight:22},replayRow:{flexDirection:'row',alignItems:'center',gap:10,paddingLeft:4,marginTop:-2},replayBtn:{width:32,height:32,borderRadius:16,backgroundColor:'#E9EFF5',alignItems:'center',justifyContent:'center'},statusLine:{fontSize:12,lineHeight:18,color:'#64748B',paddingHorizontal:4,paddingBottom:2},statusError:{fontSize:12,lineHeight:18,color:'#B42318',fontWeight:'700',paddingHorizontal:4,paddingBottom:2},failBar:{flexDirection:'row',alignItems:'center',gap:10,marginHorizontal:4,marginBottom:6,paddingHorizontal:12,paddingVertical:10,borderRadius:12,backgroundColor:'#FDF2F2',borderWidth:1,borderColor:'#F3C7C2'},failText:{flex:1,color:'#B42318',fontSize:12.5,fontWeight:'800',lineHeight:18},passiveLine:{fontSize:12,lineHeight:18,color:'#8A97A8'},toast:{marginHorizontal:10,marginBottom:6,borderRadius:12,backgroundColor:'#102A43',paddingHorizontal:14,paddingVertical:10},toastText:{color:'#FFF',fontSize:13,fontWeight:'700',lineHeight:19},dots:{width:36,height:36,borderRadius:18,alignItems:'center',justifyContent:'center',backgroundColor:'#F8FAFC',borderWidth:1,borderColor:'#E4EAF1'},dotsText:{fontSize:18,fontWeight:'800',color:'#102A43'},sheetWrap:{flex:1,justifyContent:'flex-end',backgroundColor:'rgba(7,27,53,0.45)'},sheetBackdrop:{flex:1},sheet:{maxHeight:'88%',padding:16,gap:10,backgroundColor:'#FFF',borderTopLeftRadius:20,borderTopRightRadius:20,borderWidth:1,borderColor:'#DCE4ED'},sheetTitle:{fontSize:16,fontWeight:'800',color:'#102A43'},sheetSection:{fontSize:11,fontWeight:'800',letterSpacing:1,color:'#1769AA'},sheetScroll:{flexGrow:0},sheetRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:8,borderBottomWidth:1,borderColor:'#EDF1F5'},sheetRowTitle:{fontSize:14,fontWeight:'700',color:'#14243B'},sheetRowMeta:{fontSize:12,color:'#64748B'},sheetText:{borderWidth:1,borderColor:'#DCE4ED',borderRadius:12,padding:12,backgroundColor:'#F6F8FC'},menuRow:{flexDirection:'row',alignItems:'center',gap:12,minHeight:60,paddingVertical:10,borderBottomWidth:1,borderColor:'#EDF1F5'},menuIcon:{fontSize:22,color:'#102A43'},menuRowTitle:{fontSize:15,fontWeight:'700',color:'#14243B'},menuRowMeta:{fontSize:12,color:'#53657A'},menuPill:{fontSize:11,fontWeight:'800',borderRadius:20,paddingHorizontal:9,paddingVertical:4,backgroundColor:'#EDF5F4',color:'#17665D'},menuBody:{gap:10,paddingVertical:12},error:{color:'#B42318',fontSize:13,lineHeight:20},errorBox:{backgroundColor:'#FEF2F2',borderRadius:12,padding:12,borderWidth:1,borderColor:'#F3C7C2'}});
