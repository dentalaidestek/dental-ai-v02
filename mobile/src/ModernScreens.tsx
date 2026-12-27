import {sharedCaseImageSource} from "./modernApi";
import {getPublicExpert} from "./publicationsApi";
import {socialImageSource} from "./socialApi";
import NativeChatDocument from "./NativeChatDocument";
import NativeImageEditor from "./NativeImageEditor";
import {ChatFile} from "./chatFiles";
import NativeConsultationRequest from "./NativeConsultationRequest";
import {ChatActions,ChatImage,ChatPhotoComposer,DeletedChatsIconButton} from "./NativeChatTools";
import {CaseQuestionCard,CaseStateCards} from "./WebCaseRoom";
import {clearKeyboardPushOwner,setKeyboardPushOwner} from "./keyboardPushOwnership";
import {useKeyboardOverlap} from "./useKeyboardOverlap";
import type {ChatComposerHandle} from "./ChatAttachmentComposer";
import {useNavigation,useIsFocused,useRoute} from "@react-navigation/native";
import React,{useCallback,useEffect,useRef,useState}from"react";

import * as SecureStore from"expo-secure-store";
import * as Crypto from "expo-crypto";
import{ActivityIndicator,Alert,AppState,FlatList,Image,KeyboardAvoidingView,Platform,Pressable,RefreshControl,ScrollView,StyleSheet,Text,TextInput,View}from"react-native";
import{getAnalysisHistory,getConsultation,getConsultationUpdates,getConsultations,getCourses,getAcademicMessages,getExperts,getNotifications,markNotificationRead,markAllNotificationsRead,askAcademic,sendConsultationMessage,getConsultationMessageReceipt,markConsultationRead,createConsultation,performChatAction,createAvailabilityWatch,getAvailabilityWatch,AvailabilityWatch,EXPERT_SPECIALTIES,Expert,Consultation,Course,ChatMessage,chatImageSource}from"./modernApi";
import{useRealtime}from"./realtime";
import {ApiError} from "./api";
import {applyConsultationInboxEvent,applyConsultationChatEvent,mergeConsultationMessages,consultationStatusLabel,consultationMessagePreview} from "./consultationRealtime";
import {patientAnalysisHistoryStatus} from "./patientHistoryPresentation";
import {usePagedRecords} from "./usePagedRecords";
import {resolveNativeNotificationTarget,socialNoticeOpensComments} from "./notificationTarget";
import useSessionRenderKey from "./useSessionRenderKey";
import {applyNotificationReadAllSnapshot,parseNotificationTimestamp} from "./notificationState";
import {shouldRefreshNotificationList} from "./notificationRefresh";

const C={navy:"#071B35",bg:"#F5F7FA",white:"#FFF",text:"#102033",muted:"#718096",line:"#E5EAF0",soft:"#EEF3F8",green:"#16803C",red:"#B42318"};
// Kullanıcıya gösterilen hata metinleri sabit ve dosttur; teknik ayrıntı (HTTP/stack/body) ekrana sızmaz.
function friendlyError(e:unknown,fallback:string):string{
 if(e instanceof ApiError){
  if(e.status===401)return "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.";
  if(e.status===408||e.status>=500)return "Bağlantı sorunu var. İnternet bağlantınızı kontrol edip tekrar deneyin.";
 }
 return fallback;
}
const card={backgroundColor:C.white,borderRadius:18,borderWidth:1,borderColor:C.line,padding:16,marginBottom:12} as any;
function Btn({title,onPress,disabled=false}:{title:string;onPress:()=>void;disabled?:boolean}){return <Pressable disabled={disabled} onPress={onPress} style={[s.btn,disabled&&{opacity:.5}]}><Text style={s.btnT}>{title}</Text></Pressable>}
function Empty({title,sub}:{title:string;sub:string}){return <View style={s.empty}><Text style={s.emptyTitle}>{title}</Text><Text style={s.muted}>{sub}</Text></View>}

export function Notifications({token,initialNoticeId}:{token:string;initialNoticeId?:number}){
 const nav:any=useNavigation(),route:any=useRoute();const rawNoticeId=initialNoticeId??route?.params?.noticeId;
 const noticeId=Number.isSafeInteger(rawNoticeId)&&rawNoticeId>0?rawNoticeId as number:undefined;
 const[d,setD]=useState<any>();const{lastEvent}=useRealtime();
 const[busy,setBusy]=useState(false),[markingAll,setMarkingAll]=useState(false),[error,setError]=useState("");
 const requestGeneration=useRef(0),activeToken=useRef(token),autoOpenedNoticeId=useRef<number|null>(null);
 const loadPromise=useRef<Promise<void>|null>(null),loadQueued=useRef(false);
 const autoMarkSeen=useRef(false);
 // Never allow an earlier account or an older refresh to overwrite this account's notifications.
 if(activeToken.current!==token){
  activeToken.current=token;requestGeneration.current++;autoOpenedNoticeId.current=null;
  loadQueued.current=false;loadPromise.current=null;
 }
 const load=useCallback(async()=>{
  if(loadPromise.current){loadQueued.current=true;return loadPromise.current;}
  const task=(async()=>{
   do{
    loadQueued.current=false;
    const request=++requestGeneration.current;setBusy(true);
    try{
     const result=await getNotifications(token,noticeId);
     if(request===requestGeneration.current&&activeToken.current===token){setD({...result,accountToken:token});setError("");}
    }catch(e){
     if(request===requestGeneration.current&&activeToken.current===token)setError(friendlyError(e,"Bildirimler alınamadı. Bağlantıyı kontrol edip yeniden deneyin."));
    }finally{
     if(request===requestGeneration.current&&activeToken.current===token)setBusy(false);
    }
   }while(loadQueued.current&&activeToken.current===token);
  })();
  loadPromise.current=task;
  try{await task;}finally{if(loadPromise.current===task)loadPromise.current=null;}
 },[token,noticeId]);
 useEffect(()=>{setD(undefined);setError("");setBusy(false);autoOpenedNoticeId.current=null;return()=>{requestGeneration.current++}},[token,noticeId]);
 useEffect(()=>{void load()},[load]);
 useEffect(()=>{if(shouldRefreshNotificationList(lastEvent))void load()},[lastEvent,load]);
 async function open(item:any){
  const requestToken=token;
  const target=resolveNativeNotificationTarget(item.target_url);
  if(target.kind==="unsupported"){
   Alert.alert("Bağlantı açılamıyor","Bu bildirimin hedef sayfası mobil uygulamada yok. Bildirim okunmamış bırakıldı.");
   return;
  }
  if(!item.read_at){
   try{
    await markNotificationRead(token,item.id);
    if(activeToken.current!==requestToken)return;
    setD((old:any)=>old?.accountToken===requestToken?{...old,items:old.items.map((n:any)=>n.id===item.id?{...n,read_at:new Date().toISOString()}:n)}:old);
   }catch(e){
    if(activeToken.current===requestToken)setError(friendlyError(e,"Bildirim okunmamış olarak işaretlenemedi. Tekrar deneyin."));
   }
  }
  if(activeToken.current!==requestToken)return;
  if(target.kind==="navigate"){
   const route=target.route;
   if(route.screen==="ExpertProfile"&&"params" in route&&"postId" in route.params){
    // V90 (kullanıcı isteği): yorum bildirimi gönderiyi VE yorum panelini
    // açar; beğeni bildirimi yalnız gönderiyi gösterir (panel elle açılır).
    const params=route.params as {id:number;postId:number};
    nav.navigate("ExpertProfile",{...params,openComments:socialNoticeOpensComments(item.notice_type)});
    return;
   }
   if("params" in route)nav.navigate(route.screen,route.params);
   else nav.navigate(route.screen);
  }
 }
 useEffect(()=>{
  if(noticeId===undefined||d?.accountToken!==token||!Array.isArray(d.items)||autoOpenedNoticeId.current===noticeId)return;
  autoOpenedNoticeId.current=noticeId;
  const item=d.items.find((entry:any)=>entry.id===noticeId);
  if(item)void open(item);
  else setError("Bu bildirim artık etkin değil veya hesabınıza ait değil.");
 },[noticeId,d,token]);
 async function markAllRead(){
  if(markingAll||busy||activeToken.current!==token||d?.accountToken!==token||!d?.unread)return;
  const seenBefore=new Date().toISOString();
  setMarkingAll(true);setError("");
  try{
   const result=await markAllNotificationsRead(token,seenBefore);
   if(activeToken.current!==token)return;
   setD((old:any)=>{
    if(old?.accountToken!==token||!Array.isArray(old.items))return old;
    const items=applyNotificationReadAllSnapshot(old.items,seenBefore);
    return {...old,items,unread:result.unread_count};
   });
  }catch(e){
   if(activeToken.current===token)setError(friendlyError(e,"Bildirimler okundu olarak işaretlenemedi. Tekrar deneyin."));
  }finally{
   if(activeToken.current===token)setMarkingAll(false);
  }
 }
 // Web parity (base.html): opening the notifications panel marks everything seen.
 useEffect(()=>{if(!autoMarkSeen.current&&d?.accountToken===token&&d.unread>0){autoMarkSeen.current=true;void markAllRead()}},[d,token]);

 return <FlatList style={s.page} contentContainerStyle={s.pad} data={d?.accountToken===token?d.items:[]} keyExtractor={x=>String(x.id)}
 refreshControl={<RefreshControl refreshing={busy&&(!d||d.accountToken===token)} onRefresh={()=>void load()}/>}
 ListHeaderComponent={<View style={{marginBottom:14}}><Text style={s.big}>Bildirimler</Text><Text style={s.muted}>Yeni mesajlar, danışmanlıklar ve hesap gelişmeleri.</Text>{d?.accountToken===token&&d.unread>0&&<Pressable accessibilityRole="button" accessibilityLabel="Tüm bildirimleri okundu işaretle" disabled={busy||markingAll} onPress={()=>void markAllRead()} style={[s.btn,{marginTop:12,opacity:(busy||markingAll)?0.55:1}]}><Text style={s.btnT}>{markingAll?"Okundu olarak işaretleniyor…":"Tümünü okundu işaretle"}</Text></Pressable>}{!!error&&(!d||d.accountToken===token)&&<Text accessibilityRole="alert" style={{color:C.red,marginTop:10}}>{error}</Text>}</View>}
 renderItem={({item})=><Pressable accessibilityRole="button" style={[card,!item.read_at&&{borderLeftWidth:4,borderLeftColor:C.navy}]} onPress={()=>void open(item)}>
  <View style={s.row}><Text style={[s.title,{flex:1}]}>{item.title}</Text>{!item.read_at&&<Text style={{color:"#1769AA",fontWeight:"800"}}>Yeni</Text>}</View>
  <Text style={s.body}>{item.message}</Text><Text style={s.meta}>{Number.isFinite(parseNotificationTimestamp(item.created_at))?new Date(parseNotificationTimestamp(item.created_at)).toLocaleString("tr-TR"):"—"}</Text>
 </Pressable>} ListEmptyComponent={!busy&&(!d||d.accountToken===token)?<View><Empty title={error?"Bildirimler yüklenemedi":"Bildirim yok"} sub={error?"Bağlantıyı kontrol edip yeniden deneyin.":"Yeni gelişmeler burada görünecek."}/>{!!error&&<Pressable accessibilityRole="button" onPress={()=>void load()} style={s.btn}><Text style={s.btnT}>Yeniden dene</Text></Pressable>}</View>:null}/>;
}

export function AnalysisHistory({token}:{token:string}){const nav:any=useNavigation();const[d,setD]=useState<any>();const{lastEvent}=useRealtime();const[busy,setBusy]=useState(false),[loadingMore,setLoadingMore]=useState(false),[error,setError]=useState("");const loadingMoreRef=useRef(false);const requestGeneration=useRef(0),activeToken=useRef(token);
 if(activeToken.current!==token){activeToken.current=token;requestGeneration.current++;}
 const load=useCallback(async()=>{const request=++requestGeneration.current;loadingMoreRef.current=false;setLoadingMore(false);setBusy(true);try{const result=await getAnalysisHistory(token);if(request===requestGeneration.current&&activeToken.current===token){setD({...result,accountToken:token});setError("")}}catch(e){if(request===requestGeneration.current&&activeToken.current===token)setError(friendlyError(e,"Analiz geçmişi alınamadı. Bağlantıyı kontrol edip yeniden deneyin."))}finally{if(request===requestGeneration.current&&activeToken.current===token)setBusy(false)}},[token]);
 useEffect(()=>{setD(undefined);setError("");setBusy(false);setLoadingMore(false);loadingMoreRef.current=false;return()=>{requestGeneration.current++}},[token]);
 useEffect(()=>{void load()},[load]);useEffect(()=>{if(lastEvent&&["ANALYSIS_CREATED","ANALYSIS_UPDATED"].includes(String(lastEvent.event_type||lastEvent.type)))void load()},[lastEvent,load]);
 const loadMore=useCallback(async()=>{if(loadingMoreRef.current||busy||activeToken.current!==token||d?.accountToken!==token||!d.next_before)return;loadingMoreRef.current=true;setLoadingMore(true);const request=requestGeneration.current;try{const next=await getAnalysisHistory(token,d.next_before);if(request!==requestGeneration.current||activeToken.current!==token)return;setD((old:any)=>old?.accountToken===token?{...old,items:[...old.items,...next.items.filter((item:any)=>!old.items.some((existing:any)=>existing.id===item.id))],next_before:next.next_before}:old);setError("")}catch(e){if(request===requestGeneration.current&&activeToken.current===token)setError(friendlyError(e,"Diğer analizler alınamadı. Tekrar deneyin."))}finally{if(request===requestGeneration.current&&activeToken.current===token){loadingMoreRef.current=false;setLoadingMore(false)}}},[token,d,busy]);
 return <FlatList style={s.page} contentContainerStyle={s.pad} data={d?.accountToken===token?d.items:[]} keyExtractor={x=>String(x.id)} refreshControl={<RefreshControl refreshing={busy&&(!d||d.accountToken===token)} onRefresh={()=>void load()}/>} onEndReachedThreshold={0.35} onEndReached={()=>void loadMore()} ListFooterComponent={loadingMore?<Text style={s.muted}>Diğer analizler yükleniyor...</Text>:!!error&&d?.accountToken===token&&d.items?.length>0?<Pressable accessibilityRole="button" onPress={()=>void loadMore()} style={s.btn}><Text style={s.btnT}>Diğer analizleri yeniden dene</Text></Pressable>:null} renderItem={({item})=><Pressable onPress={()=>nav.navigate("AnalysisResult",{id:item.id})} style={card}><View style={s.row}><Text style={s.title}>{item.patient_name||"Hasta"}</Text><Text style={s.pill}>{patientAnalysisHistoryStatus({status:item.status,is_voice_review:item.is_voice_review})}</Text></View><Text style={s.body}>{item.tooth_number?"Diş "+item.tooth_number+" · ":""}{item.clinical_notes||"Görüntü analizi"}</Text><Text style={s.meta}>{new Date(item.created_at).toLocaleString("tr-TR")}</Text></Pressable>} ListHeaderComponent={<View style={{marginBottom:12}}><Text style={s.big}>Analiz geçmişi</Text>{!!error&&(!d||d.accountToken===token)&&<Text accessibilityRole="alert" style={{color:C.red,marginTop:8}}>{error}</Text>}</View>} ListEmptyComponent={!busy&&(!d||d.accountToken===token)?<View><Empty title={error?"Analizler yüklenemedi":"Henüz analiz yok"} sub={error?"Bağlantıyı kontrol edip yeniden deneyin.":"Dental AI ile yaptığın analizler burada tutulur."}/>{!!error&&<Pressable accessibilityRole="button" onPress={()=>void load()} style={s.btn}><Text style={s.btnT}>Yeniden dene</Text></Pressable>}</View>:null}/>}

// Ortalama yanıt süresi tek doğruluk kaynağı: uzmanın genel profili (/experts/{id},
// profil ekranının kullandığı aynı uç). Dizin listesi payload'ındaki kopya alan
// kullanılmaz; kart değeri profildeki değerle yapısal olarak aynı olur.
const expertResponseCache=new Map<string,number|null>();

function ChatRowAvatar({name,userId,token}:{name:string;userId:number;token:string}){
 const[broken,setBroken]=useState(false);
 if(!broken&&userId>0)return <Image source={socialImageSource("/api/expert-social/experts/"+userId+"/photo",token)} style={{height:46,width:46,borderRadius:23,backgroundColor:"#E8F0F8"}} onError={()=>setBroken(true)}/>;
 return <View style={{height:46,width:46,borderRadius:23,backgroundColor:"#E8F0F8",alignItems:"center",justifyContent:"center"}}><Text style={{color:C.navy,fontSize:18,fontWeight:"800"}}>{(name||"U").slice(0,1).toLocaleUpperCase("tr-TR")}</Text></View>;
}

function ExpertAvatar({item,token,size=56}:{item:{user_id:number;display_name:string;photo_url?:string|null};token:string;size?:number}){
 const[broken,setBroken]=useState(false);
 if(!broken)return <Image source={socialImageSource("/api/expert-social/experts/"+item.user_id+"/photo",token)} style={[s.expertAvatar,{width:size,height:size,borderRadius:size/2}]} onError={()=>setBroken(true)}/>;
 return <View style={[s.expertAvatar,{width:size,height:size,borderRadius:size/2,alignItems:"center",justifyContent:"center",backgroundColor:"#E8F0FF"}]}><Text style={s.title}>{(item.display_name||"D")[0]}</Text></View>;
}

export function ExpertDirectory({token,navigation,patientId}:{token:string;navigation:any;patientId?:number}){
 const{lastEvent}=useRealtime();
 const[data,setData]=useState<{items:Expert[];accountToken:string}|null>(null);
 const[q,setQ]=useState(""),[busy,setBusy]=useState(true),[error,setError]=useState("");
 const[specialtyPick,setSpecialtyPick]=useState(""),[availableOnly,setAvailableOnly]=useState(false);
 const[perf,setPerf]=useState<Record<number,number|null>>({});
 const[watches,setWatches]=useState<AvailabilityWatch[]>([]),[watchNotice,setWatchNotice]=useState(""),[watchBusy,setWatchBusy]=useState(false);
 useEffect(()=>{Promise.resolve().then(()=>getAvailabilityWatch(token)).then(v=>{if(activeToken.current===token)setWatches(v)}).catch(()=>{})},[token]);
 function requestWatch(){
  const specialty=q.trim()||specialtyPick;if(!specialty||watchBusy)return;
  setWatchBusy(true);setWatchNotice("");setError("");
  createAvailabilityWatch(token,specialty).then(v=>{if(activeToken.current===token){setWatches(v.watches||[]);setWatchNotice("Bu branşta uzman müsait olduğunda bildirim isteğiniz kaydedildi.")}}).catch(e=>{if(activeToken.current===token)setError(friendlyError(e,"Bildirim isteği kaydedilemedi. Tekrar deneyin."))}).finally(()=>{if(activeToken.current===token)setWatchBusy(false)});
 }
 const seq=useRef(0),activeToken=useRef(token);if(activeToken.current!==token){activeToken.current=token;seq.current++;}
 const load=useCallback(async()=>{
  const request=++seq.current;
  setBusy(true);setError("");
  try{
   const result=await getExperts(token,q.trim(),{specialty:specialtyPick,available:availableOnly});
   if(request===seq.current&&activeToken.current===token)setData({items:result.items,accountToken:token});
  }catch(e){
   if(request===seq.current&&activeToken.current===token)setError(friendlyError(e,"Uzmanlar yüklenemedi. Bağlantıyı kontrol edip yeniden deneyin."));
  }finally{
   if(request===seq.current&&activeToken.current===token)setBusy(false);
  }
 },[token,q,specialtyPick,availableOnly]);
 useEffect(()=>{setData(null);setError("");setBusy(true);setPerf({})},[token]);
 // Kart yanıt süresi profilin kendi uç noktasından alınır: profil ekranında yazan
 // değerin birebir aynısıdır. Olmayan veri hiç gösterilmez (profil davranışıyla aynı).
 useEffect(()=>{
  const list=data?.accountToken===token?data.items:[];
  if(!list.length)return;
  let cancelled=false;
  const seeds:Record<number,number|null>={};
  for(const item of list){const key=token+":"+item.user_id;if(expertResponseCache.has(key))seeds[item.user_id]=expertResponseCache.get(key)??null;}
  if(Object.keys(seeds).length)setPerf(old=>({...old,...seeds}));
  Promise.all(list.map(item=>getPublicExpert(token,item.user_id).then(p=>[item.user_id,p.performance.avg_response_minutes] as const).catch(()=>null)))
   .then(rows=>{
    if(cancelled||activeToken.current!==token)return;
    setPerf(old=>{
     const next={...old};
     for(const row of rows){if(row){expertResponseCache.set(token+":"+row[0],row[1]);next[row[0]]=row[1];}}
     return next;
    });
   });
  return()=>{cancelled=true};
 },[data,token]);
 useEffect(()=>{
  const timeout=setTimeout(()=>{void load()},q.trim()?300:0);
  return()=>{clearTimeout(timeout);seq.current++};
 },[load]);
 useEffect(()=>{
  if(lastEvent&&["PROFILE_UPDATED","PROFILE_PHOTO_UPDATED"].includes(String(lastEvent.event_type||lastEvent.type)))void load();
 },[lastEvent,load]);
 return <View style={s.page}>
  {busy&&!data?<View style={s.center}><ActivityIndicator color={C.navy}/></View>:
  <ScrollView style={{flex:1}} keyboardShouldPersistTaps="handled" contentContainerStyle={{paddingBottom:110}} refreshControl={typeof RefreshControl!=="undefined"?<RefreshControl refreshing={busy} onRefresh={()=>void load()} tintColor={C.navy}/>:undefined}>
   <View style={[s.pad,{paddingBottom:8}]}>
        <Text style={s.muted}>Doğrulanmış uzmanlarla vaka danışmanlığı. ✅</Text>
    <View style={{flexDirection:"row",alignItems:"center",borderWidth:1,borderColor:C.line,borderRadius:14,backgroundColor:"white",paddingHorizontal:12}}>
     <Text style={{fontSize:16,color:C.muted}}>🔍</Text>
     <TextInput value={q} onChangeText={setQ} onSubmitEditing={()=>void load()} returnKeyType="search" placeholder="Uzman, branş veya kurum ara" placeholderTextColor={C.muted} style={{flex:1,paddingVertical:10,paddingHorizontal:8,color:C.navy}}/>
     <Text style={{fontSize:18,color:C.muted}}>⚙</Text>
    </View>
    <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{marginVertical:10}}>{["",...(Array.isArray(EXPERT_SPECIALTIES)?EXPERT_SPECIALTIES:[])].map(value=><Pressable key={value||"all"} accessibilityRole="radio" accessibilityState={{checked:specialtyPick===value}} disabled={busy} onPress={()=>setSpecialtyPick(current=>current===value?"":value)} style={{paddingVertical:8,paddingHorizontal:14,borderRadius:18,borderWidth:1,borderColor:specialtyPick===value?C.navy:C.line,backgroundColor:specialtyPick===value?C.navy:C.white,marginRight:8}}><Text style={{color:specialtyPick===value?"white":C.navy,fontSize:12,fontWeight:"700"}}>{value||"Tümü"}</Text></Pressable>)}</ScrollView>
    <Pressable accessibilityRole="switch" accessibilityState={{checked:availableOnly}} disabled={busy} onPress={()=>setAvailableOnly(v=>!v)} style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",marginBottom:10}}><Text style={[s.meta,{fontWeight:"800",color:availableOnly?C.navy:C.muted}]}>Yalnız müsait uzmanlar</Text><View style={{width:46,height:26,borderRadius:13,backgroundColor:availableOnly?C.green:"#CBD5E1",padding:3,justifyContent:"center"}}><View style={{width:20,height:20,borderRadius:10,backgroundColor:"white",alignSelf:availableOnly?"flex-end":"flex-start"}}/></View></Pressable>
    {!!error&&<View><Text style={{color:C.red,marginBottom:8}}>{error}</Text><Btn title="Tekrar dene" onPress={()=>void load()}/></View>}
   </View>
   <View style={{paddingHorizontal:16}}>
    {(()=>{const list=data?.accountToken===token?data.items:[];const inList=Array.isArray(EXPERT_SPECIALTIES)&&EXPERT_SPECIALTIES.includes(q.trim());if(!error&&!busy&&!list.length)return <View><Empty title={inList?"Bu branşta şu an müsait uzman bulunamadı":"Uzman bulunamadı"} sub="Arama kelimelerini değiştirebilirsin."/>{inList&&<Btn title={watchBusy?"Kaydediliyor…":"Müsait olduğunda haber ver"} disabled={watchBusy} onPress={requestWatch}/>}{!!watchNotice&&<Text style={[s.muted,{textAlign:"center",marginTop:8}]}>{watchNotice}</Text>}{!!watches.length&&!inList&&<Text style={[s.muted,{textAlign:"center",marginTop:8}]}>Aktif bildirim abonelikleriniz: {watches.map(w=>w.specialty).join(", ")}</Text>}</View>;return null;})()}
    {(data?.accountToken===token?data.items:[]).map(item=>(
     <Pressable key={String(item.user_id)} accessibilityRole="button" style={card} onPress={()=>navigation.navigate("ExpertProfile",{id:item.user_id,name:item.display_name,patientId})}>
      <View style={{flexDirection:"row",alignItems:"center",gap:12}}>
       <View style={{position:"relative"}}>
        <View style={{width:72,height:72,borderRadius:36,borderWidth:2,borderColor:"#10B981",backgroundColor:"white",padding:3}}>
         <ExpertAvatar item={item} token={token} size={64}/>
        </View>
        {item.availability==="AVAILABLE"&&<View style={{position:"absolute",right:1,top:1,width:14,height:14,borderRadius:8,backgroundColor:"#22C55E",borderWidth:2,borderColor:"white"}}/>}
       </View>
       <View style={{flex:1,gap:4}}>
        <View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",gap:8}}>
         <Text style={s.title} numberOfLines={1}>{item.display_name}</Text>
         <View style={{backgroundColor:item.availability==="AVAILABLE"?"#DCFCE7":"#F1F5F9",borderRadius:12,paddingHorizontal:9,paddingVertical:4}}>
          <Text style={{fontSize:12,fontWeight:"800",color:item.availability==="AVAILABLE"?"#15803D":"#64748B"}}>{item.availability==="AVAILABLE"?"● Müsait":"Pasif"}</Text>
         </View>
        </View>
        <View style={{flexDirection:"row"}}>
         <View style={{backgroundColor:"#DBEAFE",borderRadius:10,paddingHorizontal:10,paddingVertical:4}}>
          <Text style={s.body} numberOfLines={1}>{item.academic_title||"Uzman Diş Hekimi"} · {item.specialty}</Text>
         </View>
        </View>
        <Text style={s.meta} numberOfLines={1}>📍 {item.institution||"Kurum belirtilmemiş"}{item.rating_avg?" · ★ "+item.rating_avg:""}{(()=>{const v=perf[item.user_id];return typeof v==="number"&&Number.isFinite(v)?" · 🕐 Ort. yanıt "+v+" dk":"";})()}</Text>
       </View>
       <Text style={{fontSize:28,color:"#94A3B8",fontWeight:"600"}}>›</Text>
      </View>
     </Pressable>
    ))}
    <Text style={{textAlign:"center",color:"#94A3B8",fontSize:11,paddingTop:14}}>Sürüm 100</Text>
   </View>
  </ScrollView>}
 </View>;
}
export function NewConsultation(props:{token:string;userId:number;route:any;navigation:any}){return <NativeConsultationRequest {...props}/>}

export 
const CHAT_FILTERS=[{key:"all",label:"Tümü"},{key:"unread",label:"Okunmamış"},{key:"waiting",label:"Bekleyen"},{key:"missed",label:"Kaçırılan"},{key:"history",label:"Geçmiş"}] as const;
type ChatFilter=typeof CHAT_FILTERS[number]["key"];
const normalizeChat=(value:unknown)=>String(value??"").toLocaleLowerCase("tr-TR");
function chatFilterMatch(item:Consultation,filter:ChatFilter){
 const status=String(item.status_key||item.status||"").toUpperCase();
 if(filter==="unread")return Number(item.unread_count||0)>0;
 if(filter==="waiting")return ["WAITING","ACTION_REQUIRED","NEW_REQUEST","REQUESTED","PROPOSED","WAITING_START"].includes(status);
 if(filter==="missed")return ["MISSED","DELAYED","EXPIRED","EXPERT_TIMEOUT","PROPOSAL_EXPIRED"].includes(status);
 if(filter==="history")return ["HISTORY","CLOSED","EXPERT_COMPLETED","COMPLETED","CANCELLED","REJECTED","PROPOSAL_REJECTED"].includes(status);
 return true;
}
export function Consultations({token,userId,navigation}:{token:string;userId:number;navigation:any}){
 const[search,setSearch]=useState(""),[filter,setFilter]=useState<ChatFilter>("all");
 const [filtersOpen,setFiltersOpen]=useState(false);
 const[rowMenu,setRowMenu]=useState<Consultation|null>(null),[rowBusy,setRowBusy]=useState(false),[rowReason,setRowReason]=useState<ChatReportReason|"" >(""),[rowDetail,setRowDetail]=useState("");
 async function rowAction(payload:{action:"block"|"unblock"|"report"|"delete";reason?:string;detail?:string}){
  const target=rowMenu;if(!target||rowBusy)return;
  setRowBusy(true);
  try{await performChatAction(token,target.id,payload as any);setRowMenu(null);setRowReason("");setRowDetail("");await load()}
  catch(e){Alert.alert("İşlem tamamlanamadı.",friendlyError(e,"Görüşmeyi yenileyip tekrar deneyin."))}
  finally{setRowBusy(false)}
 }
 const{lastEvent,lastEventId}=useRealtime(),isFocused=useIsFocused();
 const lastProcessedEventId=useRef(0);
 const pages=usePagedRecords<Consultation>(token,before=>getConsultations(token,before),false,true);
 const{items:data,setItems:setData,refresh:load}=pages;
 useEffect(()=>{if(isFocused)void load()},[isFocused,load]);
 useEffect(()=>{setSearch("");setFilter("all")},[token]);
 useEffect(()=>{
  if(!lastEvent)return;
  const eventId=Number(lastEvent.event_id||lastEvent.id||lastEventId||0);
  if(Number.isSafeInteger(eventId)&&eventId>0){
   if(eventId<=lastProcessedEventId.current)return;
   const gap=lastProcessedEventId.current>0&&eventId>lastProcessedEventId.current+1;
   lastProcessedEventId.current=eventId;
   if(gap){if(isFocused)void load();return;}
  }
  const result=applyConsultationInboxEvent(data,lastEvent,userId);
  if(result.refresh){if(isFocused)void load();return;}
  if(result.changed)setData(result.items);
 },[lastEvent,lastEventId,data,load,setData,userId,isFocused]);
 const items=data.filter(item=>chatFilterMatch(item,filter)&&[item.other_display_name,item.specialty,item.question,item.last_message,String(item.id)].some(value=>normalizeChat(value).includes(normalizeChat(search.trim())))).sort((a,b)=>{
  const priority=(x:Consultation)=>["NEW_REQUEST","ACTION_REQUIRED"].includes(String(x.status_key||x.status).toUpperCase())?1:0;
  return priority(b)-priority(a)||Date.parse(b.last_message_at||b.requested_at||"")-Date.parse(a.last_message_at||a.requested_at||"");
 });
 return <><FlatList style={s.page} contentContainerStyle={s.pad} data={items} keyExtractor={x=>String(x.id)}
 ListHeaderComponent={<View>
  {/* V86: kocaman "Mesajlar" başlığı, "Uzman desteği · Vaka görüşmeleri"
      alt yazısı ve "＋ Uzman bul" butonu KALDIRILDI (kullanıcı isteği) —
      liste doğrudan arama satırıyla başlar, kazanılan dikey alan listedir.
      V91 (kullanıcı isteği): çöp kutusu ikonu arama satırından Filtreler
      SATIRINA taşındı — ＋ karesiyle aynı hizada iki kare kafa karıştırıcıydı;
      ＋ da Filtreler satırının sağ ucuna geçti ve yalnız Uzman Bul yapar. */}
  {/* V92 (kullanıcı isteği: '＋ butonu da sohbetin köşesinde bir karede
      olsun dedim'): ＋ karesi ARAMA SATIRININ SAĞ KÖŞESİNDE — arama
      + ＋ aynı satırda; Filtreler satırı tek başına yalın kalır. */}
  <View style={{flexDirection:"row",alignItems:"center",gap:8,marginBottom:12}}>
   <TextInput accessibilityLabel="Sohbetlerde ara" placeholder="Sohbetlerde ara" placeholderTextColor={C.muted} style={[s.input,{marginTop:0,marginBottom:0,flex:1}]} value={search} onChangeText={setSearch} autoCorrect={false}/>
   <Pressable accessibilityRole="button" accessibilityLabel="Uzman bul" onPress={()=>navigation.navigate("ExpertDirectory")} style={{width:44,height:44,minHeight:44,borderRadius:12,borderWidth:1,borderColor:C.line,backgroundColor:C.white,alignItems:"center",justifyContent:"center"}}>
    <Text style={{fontSize:24,fontWeight:"900",color:C.navy,lineHeight:28}}>＋</Text>
   </Pressable>
  </View>
  {/* V86: filtre çipleri tek "Filtreler" butonu altında açılır-kapanır.
      Varsayılan kapalı: "Tümü" etkin filtredir ve tek satırlık görünüm
      yeterlidir. V91: çöp kutusu Filtreler SATIRINA taşınmıştı. V92
      (kullanıcı isteği: 'çöp kutusunu filtreler başlığının altına koy,
      filtrelere tıklayınca gözüksün'): çöp kutusu SATIRDAN kalktı —
      Filtreler PANELİNİN içinde, çiplerin yanında durur; tıklayınca
      görünür (panel kapalıyken satır yalın). */}
  <View style={{marginBottom:filtersOpen?12:16}}>
   <Pressable accessibilityRole="button" accessibilityLabel="Filtreler" accessibilityState={{expanded:filtersOpen}} onPress={()=>setFiltersOpen(v=>!v)} style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",gap:8,paddingHorizontal:14,paddingVertical:10,borderRadius:20,borderWidth:1,borderColor:filter!=="all"?C.navy:C.line,backgroundColor:filter!=="all"?C.navy:C.white}}>
    <Text style={{color:filter!=="all"?C.white:C.text,fontWeight:"700"}}>{filter==="all"?"Filtreler":`Filtreler · ${CHAT_FILTERS.find(f=>f.key===filter)?.label||""}`}</Text>
    <Text style={{color:filter!=="all"?C.white:C.navy,fontWeight:"900"}}>{filtersOpen?"⌃":"⌄"}</Text>
   </Pressable>
  </View>
  {filtersOpen&&<View style={{flexDirection:"row",flexWrap:"wrap",alignItems:"center",gap:7,marginBottom:16}}><DeletedChatsIconButton token={token} onRestored={load}/>{CHAT_FILTERS.map(f=><Pressable key={f.key} accessibilityRole="button" accessibilityState={{selected:filter===f.key}} onPress={()=>{setFilter(f.key);setFiltersOpen(false)}} style={{paddingHorizontal:14,paddingVertical:10,borderRadius:20,backgroundColor:filter===f.key?C.navy:C.white,borderWidth:1,borderColor:filter===f.key?C.navy:C.line}}><Text style={{color:filter===f.key?C.white:C.text,fontWeight:"700"}}>{f.label}</Text></Pressable>)}</View>}
 </View>}
 ListFooterComponent={<><Text style={{color:C.red}}>{pages.error}</Text>{pages.error&&<Btn title="Tekrar dene" onPress={pages.refresh}/>} {pages.hasMore&&<Btn title={pages.busy?"Yükleniyor…":"Daha fazla görüşme"} disabled={pages.busy} onPress={pages.loadMore}/>}</>}
 refreshControl={<RefreshControl refreshing={pages.busy} onRefresh={load}/>}
 renderItem={({item})=><Pressable accessibilityRole="button" accessibilityLabel={item.other_display_name+" görüşmesini aç"} style={[card,{flexDirection:"row",alignItems:"center",gap:12,paddingVertical:12,marginBottom:8}]} onPress={()=>navigation.navigate("ConsultationChat",{id:item.id})}><ChatRowAvatar name={item.other_display_name||"U"} userId={item.other_user_id} token={token}/><View style={{flex:1}}><View style={{flexDirection:"row",justifyContent:"space-between",alignItems:"center",gap:6}}><Text style={[s.title,{flexShrink:1,fontSize:16,lineHeight:22}]} numberOfLines={1}>{item.other_display_name||"Kullanıcı"}</Text>{/* V94 (kullanıcı isteği: 'görünüm olarak 6 tane gözükecek, mesajlarda biraz büyütecektik'): satır V92'in aşırı sıkışıklığından büyütüldü — paddingVertical 6→12, avatar 38→46, ad 15→16pt, meta 10→11pt, önizleme 13→14pt → ilk ekranda ~6 görüşme. Rozet yerleşimi (ad+saat satırının sağında) V92'den korunur. */}<View style={{flexDirection:"row",alignItems:"center",gap:6,flexShrink:0}}><Text style={[s.pill,{paddingHorizontal:8,paddingVertical:2,fontSize:11},String(item.status_key||item.status).toUpperCase()==="ACTIVE"&&{backgroundColor:"#ECFDF5",color:"#047857"},String(item.status_key||item.status).toUpperCase()==="DISPUTE"&&{backgroundColor:"#FEF2F2",color:"#B91C1C"},["NEW_REQUEST","ACTION_REQUIRED"].includes(String(item.status_key||item.status).toUpperCase())&&{backgroundColor:"#FFF7ED",color:"#C2410C"},["MISSED","DELAYED"].includes(String(item.status_key||item.status).toUpperCase())&&{backgroundColor:"#FEF2F2",color:"#B91C1C"}]} numberOfLines={1}>{item.status_label||consultationStatusLabel(item.status_key||item.status)}</Text><Text style={[s.meta,{marginTop:0,flexShrink:0}]}>{item.last_message_at?new Date(item.last_message_at).toLocaleTimeString("tr-TR",{hour:"2-digit",minute:"2-digit"}):""}</Text>{/* V98 (kullanıcı isteği: 'mesaj bildirim sayacı mesaj kartının köşesinde aynı boyutta küçük bir kırmızı daire içinde, sağ üst köşede dursun'): okunmamış sayısı artık KlinikArkadaşım ve Mesajlar sekmesiyle AYNI kırmızı daire rozeti — düz lacivert metin değil. Boyut sabit (22px daire), 99+ üstü '99+' — Instagram/WhatsApp standardı. */}{Number(item.unread_count||0)>0&&<View style={s.unreadBadge}><Text style={s.unreadBadgeText}>{Number(item.unread_count)>99?"99+":Number(item.unread_count)}</Text></View>}</View></View><Text style={[s.meta,{marginTop:2,fontSize:11,lineHeight:15}]} numberOfLines={1}>{item.specialty} · Vaka #{item.id}</Text><Text style={[s.body,{marginTop:2,fontSize:14,lineHeight:18}]} numberOfLines={1}>{item.last_message||item.question||"Klinik içerik"}</Text></View><Pressable accessibilityRole="button" accessibilityLabel="Görüşme işlemleri" hitSlop={10} onPress={()=>{setRowReason("");setRowDetail("");setRowMenu(item)}} style={s.rowMenu}><Text style={{fontSize:22,color:C.navy,fontWeight:"800"}}>⋯</Text></Pressable></Pressable>}
 ListEmptyComponent={<Empty title={search||filter!=="all"?"Eşleşen görüşme yok":"Henüz görüşmeniz yok"} sub={pages.hasMore?"Diğer görüşmeleri yükleyerek aramaya devam edin.":"Uzman desteği görüşmeleriniz burada görünecek."}/>}/>
 {rowMenu&&<View style={{position:"absolute",left:0,right:0,top:0,bottom:0,backgroundColor:"rgba(7,27,53,.6)",justifyContent:"flex-end"}}><View style={{backgroundColor:C.white,padding:16,borderTopLeftRadius:18,borderTopRightRadius:18}}>
  <Text style={s.title}>{rowMenu.other_display_name||"Görüşme"} · Vaka #{rowMenu.id}</Text>
  <Text style={s.muted}>Bu görüşme için yapabileceğiniz işlemler:</Text>
  <View style={{flexDirection:"row",flexWrap:"wrap",gap:8,marginVertical:10}}>{CHAT_REPORT_REASONS.map(([value,label])=><Pressable key={value} accessibilityRole="radio" accessibilityState={{checked:rowReason===value}} disabled={rowBusy} onPress={()=>setRowReason(value)} style={{paddingVertical:8,paddingHorizontal:12,borderRadius:16,borderWidth:1,borderColor:rowReason===value?C.navy:C.line,backgroundColor:rowReason===value?C.soft:C.white}}><Text style={{color:C.navy,fontSize:12,fontWeight:"700"}}>{rowReason===value?"✓ ":""}{label}</Text></Pressable>)}</View>
  <TextInput accessibilityLabel="Rapor detayı" multiline maxLength={1000} value={rowDetail} onChangeText={setRowDetail} placeholder="Kısa açıklama (isteğe bağlı)" placeholderTextColor={C.muted} style={[s.input,{height:70,textAlignVertical:"top",marginTop:0}]}/>
  <Btn title={rowBusy?"İşleniyor…":"Sorun Bildir"} disabled={rowBusy||!rowReason} onPress={()=>Alert.alert("Sorun bildirilsin mi?","Bildiriminiz destek ekibine iletilir; karşı taraf bildirimin içeriğini görmez.",[{text:"Vazgeç",style:"cancel"},{text:"Bildir",onPress:()=>void rowAction({action:"report",reason:rowReason as ChatReportReason,detail:rowDetail.trim().slice(0,1000)})}])}/>
  <Btn title={rowMenu.blocked_by_me?"Engeli Kaldır":"Engelle"} disabled={rowBusy} onPress={()=>Alert.alert(rowMenu.blocked_by_me?"Engel kaldırılsın mı?":"Kullanıcı engellensin mi?",rowMenu.blocked_by_me?"Bu görüşmede mesajlaşma yeniden açılır.":"Bu görüşmede mesajlaşma iki taraf için de kapatılır.",[{text:"Vazgeç",style:"cancel"},{text:rowMenu.blocked_by_me?"Kaldır":"Engelle",style:"destructive",onPress:()=>void rowAction({action:rowMenu.blocked_by_me?"unblock":"block"})}])}/>
  <Btn title="Görüşmeyi Listemden Kaldır" disabled={rowBusy} onPress={()=>Alert.alert("Görüşme kaldırılsın mı?","Görüşme 7 gün boyunca Silinenlerden geri yüklenebilir.",[{text:"Vazgeç",style:"cancel"},{text:"Kaldır",style:"destructive",onPress:()=>void rowAction({action:"delete"})}])}/>
  <Btn title="Vazgeç" disabled={rowBusy} onPress={()=>setRowMenu(null)}/>
 </View></View>}
 </>;
}
const CHAT_REPORT_REASONS=[["HARASSMENT","Taciz"],["PROFANITY","Hakaret veya küfür"],["SPAM","İstenmeyen içerik"],["INAPPROPRIATE","Uygunsuz davranış"],["OTHER","Diğer"]] as const;
type ChatReportReason=(typeof CHAT_REPORT_REASONS)[number][0];
const MEDIA_FILE_RE=/\.(jpe?g|png|webp|pdf|m4a|mp3|wav|ogg)$/i;
function mediaCaptionText(item:ChatMessage){
 // Legacy media rows carry the filename in content; only real captions render.
 return item&&item.message_type!=="TEXT"&&item.message_type!=="ANNOTATION"&&typeof item.content==="string"&&item.content.trim()&&!MEDIA_FILE_RE.test(item.content.trim())?item.content.trim():null;
}
export function ConsultationChat({token,route,userId}:{token:string;route:any;userId:number}){
 const navigation:any=useNavigation();const id=Number(route.params.id),{lastEvent,lastEventId,connected}=useRealtime(),isFocused=useIsFocused();
 const chatRenderKey=useSessionRenderKey(`${token}:${userId}:${id}`);
 const[data,setData]=useState<any>(),[text,setText]=useState(""),[replyTo,setReplyTo]=useState<number|null>(null),[olderBusy,setOlderBusy]=useState(false),[sendBusy,setSendBusy]=useState(false),[sendError,setSendError]=useState(""),[attachOpen,setAttachOpen]=useState(false);
 const[annotateMessage,setAnnotateMessage]=useState<ChatMessage|null>(null),[annotateText,setAnnotateText]=useState(""),[annotateBusy,setAnnotateBusy]=useState(false),[drawMessage,setDrawMessage]=useState<ChatMessage|null>(null);
 const[attachBusy,setAttachBusy]=useState(false),[queueCount,setQueueCount]=useState(0);
 const composerRef=useRef<ChatComposerHandle|null>(null);
 const activeScope=useRef(token+":"+userId+":"+id);activeScope.current=token+":"+userId+":"+id;
 const [preparedAttachment,setPreparedAttachment]=useState<{file:ChatFile;nonce:string;scope:string}|null>(null);
 const requestSeq=useRef(0),sending=useRef(false),draftRevision=useRef(0),pending=useRef<{content:string;id:string;scope:string;replyTo:number|null}|null>(null);
 const draftKey="dai.consultation.draft."+userId+"."+id,pendingKey="dai.consultation.pending."+userId+"."+id,intentScope=userId+":"+id;
 const visibleData=data?.accountScope===activeScope.current?data:null;
 const chatStatus=String(visibleData?.case?.status||"").toUpperCase();
 const waitingStart=chatStatus==="WAITING_START"&&Number(visibleData?.case?.requester_user_id)===userId&&!!visibleData?.case?.consultation_start_deadline&&Date.parse(visibleData.case.consultation_start_deadline)>Date.now();
 const canCompose=!!visibleData&&!visibleData.case?.messages_deleted_at&&!visibleData.case?.inbox_deleted&&!visibleData.case?.blocked_either&&!waitingStart&&["ACTIVE","WAITING_START","EXPERT_COMPLETED","DISPUTE"].includes(chatStatus);
 const [draftReady,setDraftReady]=useState(false),[pendingMessage,setPendingMessage]=useState(false);
 const lastReadRequest=useRef<{scope:string;id:number}|null>(null);
 const catchUpPromise=useRef<Promise<void>|null>(null),catchUpAgain=useRef(false),catchUpRef=useRef<(after?:number,ready?:boolean)=>Promise<void>>(async()=>{});
 const messageCursor=useRef(0),lastProcessedEventId=useRef(0);
 const latestMessageId=visibleData?.messages?.length?visibleData.messages[visibleData.messages.length-1].id:null;
 const hasVisibleCase=!!visibleData?.case;
 const load=useCallback(async()=>{
  const request=++requestSeq.current,scope=activeScope.current;
  try{
   const result=await getConsultation(token,id);
   if(request!==requestSeq.current||scope!==activeScope.current)return;
   const incoming=result.case?.messages_deleted_at?[]:(result.messages||[]);
   const latest=incoming.reduce((max,m)=>Math.max(max,Number(m.id)||0),0);
   messageCursor.current=result.case?.messages_deleted_at?0:Math.max(messageCursor.current,latest);
   setData((previous:any)=>({...result,accountScope:scope,
    messages:mergeConsultationMessages(incoming,previous?.accountScope===scope?previous.messages||[]:[]),
    next_before:result.case?.messages_deleted_at?null:(previous?.accountScope===scope&&previous.next_before!==undefined?previous.next_before:result.next_before)}));
   if(!result.case?.messages_deleted_at)void catchUpRef.current(latest,true);
  }catch(e){if(request===requestSeq.current&&scope===activeScope.current)setSendError(friendlyError(e,"Görüşme yüklenemedi. Bağlantıyı kontrol edip yeniden deneyin."))}
 },[token,id,userId]);
 const catchUpMessages=useCallback(async(afterOverride?:number,ready=false)=>{
  if(!isFocused||(!hasVisibleCase&&!ready))return;
  const activeCatchUp=catchUpPromise.current;
  if(activeCatchUp){catchUpAgain.current=true;return activeCatchUp;}
  const scope=activeScope.current,generation=requestSeq.current;
  catchUpAgain.current=false;
  const task=(async()=>{
   let cursor=Math.max(messageCursor.current,Number.isSafeInteger(afterOverride)?Number(afterOverride):0);
   for(let pageIndex=0;pageIndex<5;pageIndex++){
    const page=await getConsultationUpdates(token,id,cursor);
    if(scope!==activeScope.current||generation!==requestSeq.current)return;
    if(page.case?.messages_deleted_at){
     messageCursor.current=0;
     setData((previous:any)=>previous?.accountScope!==scope?previous:{...previous,case:{...previous.case,...page.case},messages:[],next_before:null});
     break;
    }
    setData((previous:any)=>previous?.accountScope!==scope?previous:{
     ...previous,case:{...previous.case,...page.case},
     messages:mergeConsultationMessages(previous.messages||[],page.messages||[]),
    });
    if(page.has_more){
     if(page.next_after===null||page.next_after<=cursor)throw Error("Yeni mesajlar tam yüklenemedi. Tekrar deneyin.");
     cursor=page.next_after;
     messageCursor.current=Math.max(messageCursor.current,cursor);
     if(pageIndex===4)catchUpAgain.current=true;
    }else{
     if(page.messages.length){
      cursor=Math.max(cursor,page.messages[page.messages.length-1].id);
      messageCursor.current=Math.max(messageCursor.current,cursor);
     }
     break;
    }
   }
  })();
  catchUpPromise.current=task;
  try{await task}catch(e){if(scope===activeScope.current)setSendError(friendlyError(e,"Yeni mesajlar alınamadı. Tekrar deneyin."))}
  finally{
   if(catchUpPromise.current===task)catchUpPromise.current=null;
   if(catchUpAgain.current&&generation===requestSeq.current){catchUpAgain.current=false;void catchUpRef.current();}
  }
 },[token,id,isFocused,hasVisibleCase]);
 catchUpRef.current=catchUpMessages;
 useEffect(()=>{setData(null);setSendError("");setSendBusy(false);setReplyTo(null);setPendingMessage(false);sending.current=false;pending.current=null;messageCursor.current=0;lastProcessedEventId.current=0;catchUpAgain.current=false;void load();return()=>{requestSeq.current++;sending.current=false}},[load]);
 useEffect(()=>{let active=true;const revision=++draftRevision.current;setDraftReady(false);setText("");void Promise.all([SecureStore.getItemAsync(draftKey),SecureStore.getItemAsync(pendingKey)]).then(([draft,raw])=>{if(!active||draftRevision.current!==revision)return;let restored:any=null;try{restored=raw?JSON.parse(raw):null}catch{}if(restored){const valid=restored.version===1&&typeof restored.id==="string"&&/^[A-Za-z0-9_-]{16,96}$/.test(restored.id)&&restored.scope===intentScope&&(restored.replyTo===null||Number.isSafeInteger(restored.replyTo)&&restored.replyTo>0);if(valid){const restoredText=typeof draft==="string"&&draft.length<=4000?draft:"";pending.current={content:restoredText,id:restored.id,scope:intentScope,replyTo:restored.replyTo};setPendingMessage(true);setText(restoredText);setReplyTo(restored.replyTo);if(!restoredText)setSendError("Bekleyen mesajın içeriği okunamadı.")}else{setPendingMessage(true);setText(typeof draft==="string"?draft:"");setSendError("Bekleyen mesaj doğrulanamadı; yeni gönderim durduruldu.")}}else{setText(typeof draft==="string"?draft:"");setPendingMessage(false)}setDraftReady(true)}).catch(()=>{if(active&&draftRevision.current===revision)setDraftReady(true)});return()=>{active=false;draftRevision.current++}},[draftKey,pendingKey,intentScope,token]);
 useEffect(()=>{
  if(!isFocused||!latestMessageId||visibleData?.case?.messages_deleted_at)return;
  const scope=activeScope.current;
  if(lastReadRequest.current?.scope===scope&&lastReadRequest.current.id>=latestMessageId)return;
  lastReadRequest.current={scope,id:latestMessageId};
  const attempt=(n:number)=>{
   void markConsultationRead(token,id,latestMessageId).catch(()=>{
    if(lastReadRequest.current?.scope!==scope||lastReadRequest.current?.id!==latestMessageId)return;
    // Bounded retry like the web composer: 2 extra attempts (~1.5s/3s backoff).
    if(n<2)setTimeout(()=>attempt(n+1),n===0?1500:3000);
    else lastReadRequest.current=null;
   });
  };
  attempt(0);
 },[token,id,isFocused,latestMessageId,visibleData?.case?.messages_deleted_at]);
 useEffect(()=>{
  const sub=AppState.addEventListener('change',state=>{
   if(state!=='active'||!isFocused||!latestMessageId||visibleData?.case?.messages_deleted_at)return;
   lastReadRequest.current=null;
   void markConsultationRead(token,id,latestMessageId).catch(()=>{});
  });
  return()=>sub.remove();
 },[isFocused,latestMessageId,token,id,visibleData?.case?.messages_deleted_at]);
 async function loadOlder(){const cursor=visibleData?.next_before,scope=activeScope.current;if(!cursor||olderBusy)return;setOlderBusy(true);try{const page=await getConsultation(token,id,cursor);if(scope!==activeScope.current)return;setData((previous:any)=>previous?.accountScope!==scope||previous?.case?.messages_deleted_at?previous:{...previous,next_before:page.next_before??null,messages:mergeConsultationMessages(page.messages,previous.messages||[])});}catch(e){if(scope===activeScope.current)setSendError(friendlyError(e,"Önceki mesajlar yüklenemedi. Tekrar deneyin."))}finally{if(scope===activeScope.current)setOlderBusy(false)}}
 useEffect(()=>{
  if(!lastEvent)return;
  const eventId=Number(lastEvent.event_id||lastEvent.id||lastEventId||0);
  let gap=false;
  if(Number.isSafeInteger(eventId)&&eventId>0){
   if(eventId<=lastProcessedEventId.current)return;
   gap=lastProcessedEventId.current>0&&eventId>lastProcessedEventId.current+1;
   lastProcessedEventId.current=eventId;
  }
  const eventType=String(lastEvent.event_type||lastEvent.type||"");
  const payload=lastEvent.payload||{},eventCase=Number(payload.case_id||lastEvent.entity_id||0);
  if(lastEvent.replay===true){if(gap)void catchUpMessages();return;}
  if(eventCase===id&&eventType==="CASE_MESSAGES_DELETED"){
   if(gap)void catchUpMessages();
   else setData((previous:any)=>previous?.accountScope!==activeScope.current?previous:{
    ...previous,case:{...previous.case,messages_deleted_at:typeof payload.deleted_at==="string"?payload.deleted_at:(typeof payload.at==="string"?payload.at:new Date().toISOString())},messages:[],next_before:null});
   return;
  }
  if(eventCase===id&&eventType==="MESSAGE_CREATED"){
   const messageId=Number(payload.message_id);
   if(gap||!Number.isSafeInteger(messageId)||messageId>messageCursor.current)void catchUpMessages();
   return;
  }
  if(eventCase===id&&eventType==="CASE_STATUS_UPDATED"){
   setData((previous:any)=>{
    if(previous?.accountScope!==activeScope.current)return previous;
    const nextCase=applyConsultationChatEvent(previous.case||{},lastEvent,id,userId);
    return nextCase.messages_deleted_at?{...previous,case:nextCase,messages:[],next_before:null}:{...previous,case:nextCase};
   });
   if(gap)void catchUpMessages();
   return;
  }
  if(eventCase===id&&eventType==="CASE_READ"){
   setData((previous:any)=>previous?.accountScope!==activeScope.current?previous:{
    ...previous,case:applyConsultationChatEvent(previous.case||{},lastEvent,id,userId)
   });
   if(gap)void catchUpMessages();
   return;
  }
  if(eventCase===id&&["CASE_UPDATED","CASE_REPORT_CREATED"].includes(eventType)){void load();return}
  if(gap)void catchUpMessages();
 },[lastEvent,lastEventId,id,userId,load,catchUpMessages,setData]);
 useEffect(()=>{if(isFocused&&hasVisibleCase)void catchUpMessages()},[isFocused,hasVisibleCase,catchUpMessages]);
 async function reconcilePending(){
  const intent=pending.current,scope=activeScope.current;if(!intent||intent.scope!==intentScope)return false;
  try{const receipt=await getConsultationMessageReceipt(token,id,intent.id);if(scope!==activeScope.current||pending.current?.id!==intent.id||(!receipt.message&&!receipt.deleted))return false;
   const saved=await SecureStore.getItemAsync(draftKey);if(saved===intent.content)await SecureStore.deleteItemAsync(draftKey);
   await SecureStore.deleteItemAsync(pendingKey);
   pending.current=null;setPendingMessage(false);setText(current=>current===intent.content?"":current);setReplyTo(null);
   if(scope===activeScope.current&&receipt.message){
    messageCursor.current=Math.max(messageCursor.current,receipt.message.id);
    setData((previous:any)=>previous?.accountScope!==scope?previous:{...previous,messages:mergeConsultationMessages(previous.messages||[],[receipt.message!])});
   }else if(scope===activeScope.current&&receipt.deleted)await load();
   return true;
  }catch{return false}
 }
 useEffect(()=>{if(draftReady&&isFocused&&connected&&pending.current)void reconcilePending()},[draftReady,isFocused,connected,token,id]);
 useEffect(()=>{if(visibleData?.case?.messages_deleted_at){pending.current=null;setPendingMessage(false);setText("");setReplyTo(null);void SecureStore.deleteItemAsync(draftKey).then(()=>SecureStore.deleteItemAsync(pendingKey)).catch(()=>{})}},[visibleData?.case?.messages_deleted_at,pendingKey,draftKey]);
 async function send(){
  const scope=activeScope.current,v=text.trim(),reply=replyTo,revisionAtSend=draftRevision.current;if(sending.current||!v||!canCompose||!draftReady)return;
  if(pending.current&&pending.current.scope===intentScope&&(pending.current.content!==v||pending.current.replyTo!==reply)){setSendError("Önce bekleyen mesajın sonucunu doğrulayın.");return}
  if(pendingMessage&&!pending.current){setSendError("Bekleyen mesaj doğrulanamadı. Tekrar deneyin.");return}
  if(!pending.current||pending.current.scope!==intentScope)pending.current={content:v,scope:intentScope,replyTo:reply,id:"native-"+Crypto.randomUUID()};
  const intent=pending.current,messageId=intent.id;sending.current=true;setSendBusy(true);setPendingMessage(true);setSendError("");
  try{
   await SecureStore.setItemAsync(draftKey,v);
   await SecureStore.setItemAsync(pendingKey,JSON.stringify({version:1,id:intent.id,scope:intent.scope,replyTo:intent.replyTo}));
   if(scope!==activeScope.current)return;
   const result=await sendConsultationMessage(token,id,v,messageId,reply??undefined);
   if(scope!==activeScope.current)return;
   if(!result?.ok||!result?.message?.id)throw Error("Gönderimin sonucu doğrulanamadı. Mesajınız korundu; tekrar deneyin.");
   const saved=await SecureStore.getItemAsync(draftKey);
   if(scope!==activeScope.current)return;
   if(saved===v&&draftRevision.current===revisionAtSend)await SecureStore.deleteItemAsync(draftKey);
   await SecureStore.deleteItemAsync(pendingKey);
   if(pending.current?.id===messageId)pending.current=null;setPendingMessage(false);
   setText(current=>current===v?"":current);setReplyTo(null);
   messageCursor.current=Math.max(messageCursor.current,result.message.id);
   setData((previous:any)=>previous?.accountScope!==scope?previous:{...previous,messages:mergeConsultationMessages(previous.messages||[],[result.message])});
  }catch(e){if(scope===activeScope.current){setSendError(friendlyError(e,"Mesaj gönderilemedi. Mesajınız korundu; tekrar deneyin."));void reconcilePending()}}
  finally{if(scope===activeScope.current){sending.current=false;setSendBusy(false)}}
 }
 async function submitAnnotation(){
  const target=annotateMessage,scope=activeScope.current;
  if(!target||annotateBusy||!annotateText.trim())return;
  const annotation_json=JSON.stringify({v:1,kind:"note",text:annotateText.trim()});
  setAnnotateBusy(true);setSendError("");
  try{
   await performChatAction(token,id,{action:"annotate",message_id:target.id,annotation_json});
   if(scope!==activeScope.current)return;
   setAnnotateMessage(null);setAnnotateText("");
   await load();
  }catch(e){if(scope===activeScope.current)setSendError(friendlyError(e,"İşaretleme eklenemedi. Tekrar deneyin."))}
  finally{if(scope===activeScope.current)setAnnotateBusy(false)}
 }
 async function sendCurrent(){
  const v=text.trim();
  if(composerRef.current&&composerRef.current.queueCount()>0){
   const result=await composerRef.current.sendAll(v);
   if(result.textConsumed)setText(current=>current===v?"":current);
   return;
  }
  await send();
 }
 // V99 (kullanıcı SS 27.12 10:07: sohbet composer'ı klavyenin ALTINDA kalmıştı
 // — V98 formülü SafeAreaView üst payı yüzünden status-bar kadar eksik
 // itiyordu): useKeyboardOverlap artık kökün MUTLAK pencere konumunu
 // measureInWindow ile ölçer (rootBottom − klavye screenY; koordinat uzayı
 // karışması kapalı) + klavye açıkken nav inset nefes payı (beğenilen yorum
 // sayfası SS 10:12 formülü: klavye yüksekliği + bottomInset). Ekran klavye
 // sahipliğini alır; App.tsx kök shim'i ikinci itmeden kendini çeker (V97
 // sahiplik sözleşmesi aynen korunur).
 const {overlap:chatKbOverlap,open:chatKbOpen,rootRef:onChatRootRef}=useKeyboardOverlap();
 const chatOwner="ConsultationChat:"+id;
 useEffect(()=>{setKeyboardPushOwner(chatOwner);return()=>clearKeyboardPushOwner(chatOwner)},[chatOwner]);
 const chatNavInset=(()=>{try{const insets=require("react-native-safe-area-context").useSafeAreaInsets?.();return Math.max(0,Number(insets?.bottom)||0)}catch{return 0}})();
 const chatPad=chatKbOpen?chatKbOverlap+chatNavInset:chatNavInset;
 return <KeyboardAvoidingView style={s.page} behavior={Platform.OS==="ios"?"padding":undefined}>
 {/* V98'de KeyboardAvoidingView kullanıcının onLayout'ünü YUTTUĞU için ölçüm
     iç View'da onLayout'la yapılıyordu; V99'da ölçüm measureInWindow'a
     taşındı — ref yutulmaz, kök konumu her zaman gerçek pencere uzayında. */}
 <View style={{flex:1}} ref={onChatRootRef}>
 {/* V97 (kullanıcı isteği: 'vaka görüşmesi yazan yer olmasın, aynı yere kullanıcı
     adı ve bilgileri yazılsın; üst barı biraz daralt'): yerel 'Vaka Görüşmesi'
     başlığı App.tsx'te kapatıldı (headerShown:false). TEK ÜST BAR bu satır — web
     expert-room-head birebir: solda geri oku, ortada ad kalın + 'Uzman/Hekim ·
     branş · bölge · durum' (ACTIVE'de web'deki gibi yeşil #15803d), sağda ⋮.
     'Daralt': padding 14→6/8/10, ad 18→16 tek satır, alt yazı 12pt tek satır. */}
 <View style={{backgroundColor:C.white,paddingHorizontal:10,paddingTop:6,paddingBottom:8,borderBottomWidth:1,borderBottomColor:C.line,flexDirection:"row",alignItems:"center",gap:6}}>
  <Pressable accessibilityRole="button" accessibilityLabel="Geri dön" accessibilityHint="Danışmanlık listesine döner" hitSlop={10} onPress={()=>{try{if(navigation.canGoBack&&navigation.canGoBack())navigation.goBack();else navigation.navigate("Consultations")}catch{navigation.goBack()}}} style={{width:36,height:40,alignItems:"center",justifyContent:"center"}}><Text style={{fontSize:30,lineHeight:34,color:C.navy}}>‹</Text></Pressable>
  <View style={{flex:1,minWidth:0}}>
   <Text numberOfLines={1} style={{fontSize:16,fontWeight:"900",color:C.navy,lineHeight:20}}>{visibleData?.case?.other_display_name||"Güvenli görüşme"}</Text>
   <Text numberOfLines={1} style={{fontSize:12,color:C.muted,lineHeight:16}}>{Number(visibleData?.case?.requester_user_id)===userId?"Uzman":"Hekim"} · {visibleData?.case?.specialty||"Uzman desteği"}{visibleData?.case?.tooth_region?" · "+String(visibleData.case.tooth_region):""} · <Text style={chatStatus==="ACTIVE"?{color:"#15803d",fontWeight:"800"}:undefined}>{consultationStatusLabel(visibleData?.case?.status)}</Text></Text>
  </View>
  <ChatActions key={chatRenderKey} token={token} userId={userId} conversation={visibleData?.case} onChanged={load} onDeleted={()=>navigation.goBack()}/>
 </View>
 {!!visibleData?.case?.chat_reported&&<View style={{marginHorizontal:16,marginTop:10,borderWidth:1,borderColor:C.line,borderRadius:14,backgroundColor:C.soft,padding:12}}><Text style={{color:C.red,fontSize:12,fontWeight:"700"}}>Bu görüşmeyle ilgili bir sorun bildirildi; süreç yönetimde.</Text></View>}
 {/* V95: durum kartları + ödeme satırı + Soru kartı web expert_case_room.html #caseStateRegion düzeninde — kartlar mesajların ÜSTÜNDE, web renkleriyle; kapatılabılır (ⓧ) kartlar durum değişene dek kaybolur. */}
 {/* V97 (kullanıcı isteği): ÖDEME SATIRI mobilden kaldırıldı — ödeme devreye
     girince web'deki case-payment-compact satırıyla birlikte döner. */}
 <CaseStateCards token={token} userId={userId} conversation={visibleData?.case} navigation={navigation} onChanged={load}/>
 <CaseQuestionCard question={visibleData?.case?.question} clinicalSummary={visibleData?.case?.clinical_summary} requesterOpinion={visibleData?.case?.requester_opinion}/>
 {!!visibleData?.case?.shared_media?.length&&<View style={{padding:12}}><Text style={s.title}>Paylaşılan görüntüler</Text><ScrollView horizontal>{visibleData.case.shared_media.map((media:{id:number;media_type:string})=><ChatImage key={chatRenderKey+":"+media.id} token={token} caseId={id} message={{id:media.id} as ChatMessage} sourceOverride={sharedCaseImageSource(token,id,media.id)} canEdit={canCompose} onEdited={file=>{setReplyTo(null);setPreparedAttachment({file,nonce:file.uri,scope:activeScope.current})}}/>)}</ScrollView></View>}
 <FlatList style={s.page} contentContainerStyle={[s.pad,{paddingBottom:20}]} data={visibleData?.messages||[]} keyExtractor={(x:ChatMessage)=>String(x.id)} ListHeaderComponent={visibleData?.next_before?<Btn title={olderBusy?"Yükleniyor…":"Önceki mesajları yükle"} disabled={olderBusy} onPress={()=>void loadOlder()}/>:null}
 ListEmptyComponent={<Empty title={visibleData?"Henüz mesaj yok":"Görüşme yükleniyor"} sub="Bu görüşmenin mesajları yalnızca yetkili katılımcılara gösterilir."/>}
 renderItem={({item}:any)=><View style={[s.msg,item.sender_user_id===userId?s.mine:s.theirs]}>{!!item.reply_to_message_id&&<Text style={[s.meta,{color:C.navy,fontWeight:"700"}]}>↩ {consultationMessagePreview(visibleData?.messages?.find((m:ChatMessage)=>m.id===item.reply_to_message_id))}</Text>}{item.message_type==="IMAGE"?<ChatImage token={token} caseId={id} message={item} canEdit={canCompose} onEdited={file=>{setReplyTo(item.id);setPreparedAttachment({file,nonce:file.uri,scope:activeScope.current})}}/>:item.message_type==="ANNOTATION"?<Text style={s.body}>✎ İşaretlenmiş görüntü{(()=>{try{const a=JSON.parse(String((item as any).annotation_json||""));return a&&typeof a.text==="string"&&a.text?" · "+a.text:""}catch{return ""}})()}</Text>:item.message_type==="VOICE"||item.message_type==="FILE"?<NativeChatDocument key={chatRenderKey+":"+item.id} token={token} caseId={id} message={item}/>:<Text style={s.body}>{item.content||"Klinik içerik"}</Text>}{(()=>{const cap=mediaCaptionText(item);return cap?<Text style={s.mediaCap}>{cap}</Text>:null})()}{item.sender_user_id===userId&&<Text style={s.meta}>{visibleData?.case?.other_read_at&&Date.parse(item.created_at)<=Date.parse(visibleData.case.other_read_at)?"✓✓ Okundu":"✓ Gönderildi"}</Text>}<View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",gap:12}}><Text style={s.meta}>{new Date(item.created_at).toLocaleTimeString("tr-TR",{hour:"2-digit",minute:"2-digit"})}</Text><Pressable accessibilityRole="button" accessibilityLabel="Mesajı yanıtla" onPress={()=>setReplyTo(item.id)}><Text style={[s.meta,{color:C.navy,fontWeight:"800"}]}>↩ Yanıtla</Text></Pressable>{item.message_type==="IMAGE"&&canCompose&&<><Pressable accessibilityRole="button" accessibilityLabel="Görüntüye işaretleme ekle" onPress={()=>setDrawMessage(item)}><Text style={[s.meta,{color:C.navy,fontWeight:"800"}]}>✎ İşaretle</Text></Pressable><Pressable accessibilityRole="button" accessibilityLabel="Görüntüye not işaretleme ekle" onPress={()=>{setAnnotateText("");setAnnotateMessage(item)}}><Text style={[s.meta,{color:C.navy,fontWeight:"800"}]}>✎ Not</Text></Pressable></>}</View></View>}/>
 {drawMessage&&<NativeImageEditor source={chatImageSource(token,id,drawMessage.id)} visible={!!drawMessage} onClose={()=>setDrawMessage(null)} onPrepared={file=>{setReplyTo(drawMessage.id);setPreparedAttachment({file,nonce:file.uri,scope:activeScope.current});setDrawMessage(null)}}/>}{annotateMessage&&<View style={{position:"absolute",left:0,right:0,top:0,bottom:0,backgroundColor:"rgba(7,27,53,.6)",justifyContent:"flex-end"}}><View style={{backgroundColor:C.white,padding:16,borderTopLeftRadius:18,borderTopRightRadius:18,marginBottom:chatPad}}><Text style={s.title}>Görüntüye işaretleme ekle</Text><TextInput accessibilityLabel="İşaretleme notu" multiline maxLength={2000} value={annotateText} onChangeText={setAnnotateText} placeholder="İşaretleme notu (ör. sağ alt bölgede lezyon)" placeholderTextColor={C.muted} style={[s.input,{height:90,textAlignVertical:"top"}]}/><Btn title={annotateBusy?"Kaydediliyor…":"İşaretlemeyi Kaydet"} disabled={annotateBusy||!annotateText.trim()} onPress={()=>void submitAnnotation()}/><Btn title="Vazgeç" disabled={annotateBusy} onPress={()=>{setAnnotateMessage(null);setAnnotateText("")}}/></View></View>}
 {waitingStart&&<Text style={{color:C.muted,paddingHorizontal:16,paddingVertical:8}}>Mesajlaşma, belirtilen başlangıç süresi dolduğunda açılacak.</Text>}
 {!!pendingMessage&&<Text style={{color:C.muted,paddingHorizontal:16,paddingVertical:5}}>Gönderim doğrulanıyor…</Text>}
 {!!sendError&&<Pressable accessibilityRole="button" onPress={()=>void reconcilePending().then(()=>load())}><Text style={{color:C.red,paddingHorizontal:16}}>{sendError} · Kontrol et</Text></Pressable>}
 {!!replyTo&&<View style={{backgroundColor:C.soft,padding:10,flexDirection:"row",alignItems:"center",justifyContent:"space-between"}}><Text style={{flex:1,color:C.navy}} numberOfLines={2}>↩ {consultationMessagePreview(visibleData?.messages?.find((m:ChatMessage)=>m.id===replyTo))}</Text><Pressable accessibilityRole="button" accessibilityLabel="Yanıtı kaldır" onPress={()=>setReplyTo(null)}><Text style={{fontWeight:"800",color:C.red}}>✕</Text></Pressable></View>}<ChatPhotoComposer key={chatRenderKey} ref={composerRef} token={token} userId={userId} caseId={id} replyTo={replyTo} prepared={preparedAttachment?.scope===activeScope.current?preparedAttachment:null} deleted={!!visibleData?.case?.messages_deleted_at} optionsOpen={attachOpen} disabled={!canCompose||!draftReady||sendBusy} onRefresh={load} onQueueChange={(count,busyState)=>{setQueueCount(count);setAttachBusy(busyState)}} onSent={async(message?:ChatMessage)=>{
 setReplyTo(null);
 if(message){
  const scope=activeScope.current;
  messageCursor.current=Math.max(messageCursor.current,message.id);
  setData((previous:any)=>previous?.accountScope!==scope?previous:{...previous,messages:mergeConsultationMessages(previous.messages||[],[message])});
 }else await load();
}}/><View style={{marginBottom:chatPad}}><View style={s.composer}><Pressable accessibilityRole="button" accessibilityLabel="Dosya ekle" accessibilityHint="Fotoğraf, kamera veya PDF/Ses ekleme seçeneklerini açar ve kapatır" disabled={!canCompose||!draftReady||sendBusy} onPress={()=>setAttachOpen(v=>!v)} style={s.plusBtn}><Text style={s.plusT}>＋</Text></Pressable><TextInput style={[s.input,{flex:1,marginTop:0,maxHeight:120}]} multiline maxLength={4000} value={text} onChangeText={v=>{draftRevision.current++;setText(v);pending.current=null;void SecureStore.setItemAsync(draftKey,v).catch(()=>{})}} editable={!sendBusy&&!pendingMessage&&canCompose&&draftReady} placeholder="Mesaj yaz..." placeholderTextColor={C.muted}/><Pressable accessibilityRole="button" accessibilityLabel="Gönder" accessibilityHint="Mesajı ve seçili ekleri gönderir; bekleyen gönderim varsa güvenle tekrar dener" style={[s.send,(!canCompose||!draftReady||sendBusy||attachBusy||(!text.trim()&&queueCount===0))&&{opacity:.5}]} onPress={()=>void sendCurrent()} disabled={!canCompose||!draftReady||sendBusy||attachBusy||(!text.trim()&&queueCount===0)}><Text style={s.sendArrow}>↑</Text></Pressable></View></View>
 </View></KeyboardAvoidingView>;
}

export function Academic({token}:{token:string}){const{lastEvent}=useRealtime();const[course,setCourse]=useState<Course|null>(null),[q,setQ]=useState(""),[answer,setAnswer]=useState(""),[busy,setBusy]=useState(false);const selectedCourse=useRef<number|undefined>(course?.id);selectedCourse.current=course?.id;const academicScope=useRef(token+":"+(course?.id||0));academicScope.current=token+":"+(course?.id||0);const askInFlight=useRef(false);const askRequest=useRef(0);const coursePages=usePagedRecords<Course>(token,before=>getCourses(token,before),false,true);const courses=coursePages.items;useEffect(()=>{setCourse(null);setQ("");setAnswer("")},[token]);useEffect(()=>{if(!course&&courses.length)setCourse(courses[0]);else if(course&&courses.length&&!courses.some(item=>item.id===course.id)&&!coursePages.hasMore)setCourse(courses[0]);else if(course&&!courses.length&&!coursePages.busy&&!coursePages.error)setCourse(null)},[courses,course,coursePages.hasMore,coursePages.busy,coursePages.error]);const messagePages=usePagedRecords(token+":"+(course?.id||0),before=>course?getAcademicMessages(token,course.id,before):Promise.resolve({items:[],next_before:null}),true);const messages=messagePages.items;useEffect(()=>{askRequest.current++;askInFlight.current=false;setBusy(false);setAnswer("")},[token,course?.id]);useEffect(()=>{const type=String(lastEvent?.event_type||lastEvent?.type||"");const courseId=Number(lastEvent?.payload?.course_id||lastEvent?.entity_id||0);if(["STUDY_MATERIAL_CREATED","STUDY_MATERIAL_UPDATED","STUDY_COURSE_UPDATED"].includes(type)){coursePages.refresh();return}if(type==="ACADEMIC_MESSAGE_CREATED"&&course?.id===courseId)messagePages.refresh()},[lastEvent,coursePages.refresh,messagePages.refresh,course?.id]);async function ask(){if(!course||!q.trim()||askInFlight.current)return;askInFlight.current=true;const request=++askRequest.current,scope=academicScope.current,courseId=course.id,question=q.trim();setBusy(true);setAnswer("");try{const r=await askAcademic(token,courseId,question);if(request!==askRequest.current||scope!==academicScope.current)return;const next=r.answer||r.message||r.raw||JSON.stringify(r);setAnswer(next);messagePages.refresh()}catch(e:any){if(request===askRequest.current&&scope===academicScope.current)setAnswer(friendlyError(e,"Yanıt alınamadı. Bağlantıyı kontrol edip yeniden deneyin."))}finally{if(request===askRequest.current&&scope===academicScope.current){askInFlight.current=false;setBusy(false)}}}return <ScrollView style={s.page} contentContainerStyle={s.pad}><Text style={s.big}>Akademik AI</Text><ScrollView horizontal showsHorizontalScrollIndicator={false} style={{marginVertical:14}}>{courses.map(x=><Pressable key={x.id} onPress={()=>setCourse(x)} style={[s.course,course?.id===x.id&&s.courseActive]}><Text style={s.courseT}>{x.title}</Text><Text style={s.meta}>{x.material_count} kaynak</Text></Pressable>)}</ScrollView>{!!coursePages.error&&<><Text style={{color:C.red}}>{coursePages.error}</Text><Btn title="Dersleri tekrar yükle" onPress={coursePages.refresh}/></>}{coursePages.hasMore&&<Btn title={coursePages.busy?"Yükleniyor…":"Daha fazla ders"} disabled={coursePages.busy} onPress={coursePages.loadMore}/>} {!course?<Empty title="Ders bulunamadı" sub="Önce akademik ders notu ekle."/>:<><TextInput value={q} onChangeText={setQ} multiline placeholder="Notlarından ne öğrenmek istiyorsun?" placeholderTextColor={C.muted} style={[s.input,{height:110,textAlignVertical:"top"}]}/><Btn title={busy?"Yanıt hazırlanıyor...":"Sor"} disabled={busy} onPress={ask}/>{!!messagePages.error&&<><Text style={{color:C.red}}>{messagePages.error}</Text><Btn title="Mesajları tekrar yükle" onPress={messagePages.refresh}/></>}{messagePages.hasMore&&<Btn title={messagePages.busy?"Yükleniyor…":"Önceki mesajları yükle"} disabled={messagePages.busy} onPress={messagePages.loadMore}/>} {messages.length>0&&<View style={{marginTop:14}}>{messages.map(x=><View key={x.id} style={[card,x.role==="user"&&{backgroundColor:C.soft}]}><Text style={s.title}>{x.role==="user"?"Sen":"Akademik AI"}</Text><Text style={s.body}>{x.content}</Text></View>)}</View>}{!!answer&&!messages.some(message=>message.role.toLowerCase()==="assistant"&&message.content===answer)&&<View style={card}><Text style={s.title}>Akademik AI</Text><Text style={s.body}>{answer}</Text></View>}</>}</ScrollView>}

export function RealtimeBadge({onEvent}:{token?:string;onEvent:(e:any)=>void}){const{lastEvent}=useRealtime();useEffect(()=>{if(lastEvent)onEvent(lastEvent)},[lastEvent,onEvent]);return null}
const s=StyleSheet.create({page:{flex:1,backgroundColor:C.bg},pad:{padding:16,paddingBottom:110},center:{flex:1,alignItems:"center",justifyContent:"center"},big:{fontSize:27,fontWeight:"900",color:C.navy,marginBottom:5},title:{fontSize:16,fontWeight:"900",color:C.text},body:{fontSize:14,color:C.text,lineHeight:20,marginTop:5},muted:{fontSize:13,color:C.muted,lineHeight:19},meta:{fontSize:11,color:C.muted,marginTop:7},row:{flexDirection:"row",alignItems:"center",gap:10},pill:{fontSize:10,fontWeight:"800",color:C.navy,backgroundColor:C.soft,paddingHorizontal:8,paddingVertical:5,borderRadius:10},btn:{height:46,borderRadius:13,backgroundColor:C.navy,alignItems:"center",justifyContent:"center",marginTop:12},btnT:{color:C.white,fontWeight:"800"},input:{height:50,borderWidth:1,borderColor:C.line,borderRadius:14,backgroundColor:C.white,paddingHorizontal:14,color:C.text,marginTop:14},empty:{alignItems:"center",justifyContent:"center",padding:35},emptyTitle:{fontSize:18,fontWeight:"900",color:C.navy,marginBottom:5},expertAvatar:{width:52,height:52,borderRadius:26,marginRight:10,backgroundColor:"#E8F0FF"},
  availability:{fontSize:11,fontWeight:"800",color:C.muted},msg:{maxWidth:"82%",padding:12,borderRadius:16,marginBottom:9,backgroundColor:C.white,alignSelf:"flex-start"},mine:{alignSelf:"flex-end",backgroundColor:"#E8F0F8"},theirs:{alignSelf:"flex-start"},composer:{flexDirection:"row",gap:8,padding:10,borderTopWidth:1,borderTopColor:C.line,backgroundColor:C.white},mediaCap:{fontSize:13,color:C.text,lineHeight:18,marginTop:6},rowMenu:{width:34,height:34,alignItems:"center",justifyContent:"center"},unreadBadge:{backgroundColor:"#D92D20",minWidth:22,height:22,borderRadius:11,alignItems:"center",justifyContent:"center",paddingHorizontal:6},unreadBadgeText:{color:"#FFFFFF",fontSize:11,fontWeight:"800",lineHeight:14},send:{width:42,height:42,minWidth:42,borderRadius:21,backgroundColor:"#2563eb",alignItems:"center",justifyContent:"center"},sendArrow:{fontSize:24,lineHeight:26,color:"#fff",fontWeight:"800"},plusBtn:{width:42,height:42,minWidth:42,borderRadius:21,backgroundColor:"#eff6ff",alignItems:"center",justifyContent:"center"},plusT:{fontSize:24,color:"#2563eb"},course:{padding:12,borderRadius:14,backgroundColor:C.white,borderWidth:1,borderColor:C.line,marginRight:8,minWidth:120},courseActive:{borderColor:C.navy,backgroundColor:C.soft},courseT:{fontWeight:"800",color:C.text},mediaCard:{width:"48%",backgroundColor:C.white,borderRadius:15,padding:7,marginBottom:10},media:{width:"100%",height:150,borderRadius:10,backgroundColor:C.soft}});

