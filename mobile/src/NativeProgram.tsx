import React,{useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {ActivityIndicator,Alert,AppState,BackHandler,FlatList,Modal,PanResponder,Pressable,StyleSheet,Text,View} from 'react-native';
import {useIsFocused,useNavigation,usePreventRemove} from '@react-navigation/native';
import {getProgram,ProgramOccurrence,ProgramPage,ProgramView,programAction,checkProgramConflicts,verifyProgramAction} from './programApi';
import {loadProgramActionIntent,saveProgramActionIntent,clearProgramActionIntent} from './programIntent';
import type {ProgramActionIntent} from './programIntent';
import {dayTitle,wallTimeLabel,programFollowUpDate} from './programModel';
import type {ProgramDraft} from './programModel';
import { shouldRefreshOnAppResume } from './appResumeRefresh';
import {useRealtime} from './realtime';
import NativeProgramEditor from './NativeProgramEditor';
import {programSwipeDirection} from './programSwipe';
import {programInlineCreateFor} from './programInlineAdd';
import useSessionRenderKey from './useSessionRenderKey';

const PROGRAM_TYPE_COLORS:Record<string,string>={
 CLASS:'#2784F5',CLINIC:'#21B981',EXAM:'#F97316',APPOINTMENT:'#8B5CF6',
 ASSIGNMENT:'#A855F7',THESIS:'#A855F7',MEETING:'#64748B',TASK:'#64748B',PERSONAL:'#64748B'
};
// Referans ekran görüntüsüne birebir uyan Programım tasarımı: açık mavi-gri
// zemin, beyaz kartlar, koyu lacivert aktif öğeler, yumuşak mavi vurgular.
const P={bg:'#EDF2F9',card:'#FFFFFF',navy:'#1E2A4A',blue:'#3B6FE0',soft:'#E4ECF7',ink:'#102033',muted:'#53657B',line:'#E3EAF3'};
const P_MONTHS=['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık'];
const P_WEEKDAYS=['Pazar','Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi'];
function prettyDay(date:string){const parts=(date||'').split('-');return{d:parts[2]||'',m:P_MONTHS[Number(parts[1])-1]||parts[1],y:parts[0]||''}}
function programRangeTitle(view:ProgramView,page:ProgramPage|null):string{
 if(!page)return'';
 if(view==='month')return page.month_title;
 if(view==='today'){const part=prettyDay(page.focus_date);const weekday=P_WEEKDAYS[new Date(page.focus_date+'T00:00:00').getDay()]||'';return `${part.d} ${part.m} ${part.y} · ${weekday}`}
 const days=page.days||[];
 if(days.length<2)return page.month_title;
 const a=prettyDay(days[0].date),b=prettyDay(days[days.length-1].date);
 return a.m===b.m?`${a.d} – ${b.d} ${b.m} ${b.y}`:`${a.d} ${a.m} – ${b.d} ${b.m} ${b.y}`;
}
function programPeriodLabel(view:ProgramView){return view==='today'?'Bugün':view==='month'?'Bu ay':'Bu hafta'}
function programEmptyTitle(view:ProgramView){return view==='today'?'Bugüne ait kayıt bulunmıyor':view==='month'?'Bu aya ait kayıt bulunmıyor':'Bu haftaya ait kayıt bulunmuyor'}
const p=StyleSheet.create({
 topBar:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',paddingHorizontal:10,paddingVertical:8,backgroundColor:P.card,borderBottomWidth:1,borderBottomColor:P.line},
 topSide:{width:40,height:40,alignItems:'center',justifyContent:'center'},
 backIcon:{color:P.navy,fontSize:26,fontWeight:'800',lineHeight:30},
 topTitle:{flex:1,textAlign:'center',fontSize:19,fontWeight:'900',color:P.navy,letterSpacing:.2},
 filterBtn:{width:38,height:38,borderRadius:19,backgroundColor:P.soft,alignItems:'center',justifyContent:'center'},
 filterIcon:{color:P.navy,fontSize:18,fontWeight:'900'},
 tabWrap:{flexDirection:'row',backgroundColor:P.card,borderRadius:14,padding:4,marginBottom:14},
 tab:{flex:1,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:6,paddingVertical:11,borderRadius:11},
 tabActive:{backgroundColor:P.navy},
 tabIcon:{fontSize:13,color:P.muted},
 tabIconActive:{color:'#FFFFFF'},
 tabText:{color:P.ink,fontWeight:'800',textAlign:'center',fontSize:14},
 tabTextActive:{color:'#FFFFFF'},
 dateRow:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',marginBottom:14},
 navBtn:{width:38,height:38,borderRadius:19,backgroundColor:P.soft,alignItems:'center',justifyContent:'center'},
 navIcon:{color:P.navy,fontSize:22,fontWeight:'900',lineHeight:26},
 dateTitle:{color:P.navy,fontSize:16.5,fontWeight:'800',textAlign:'center',flex:1},
 pillRow:{flexDirection:'row',gap:6,marginBottom:14},
 pill:{flex:1,borderRadius:12,backgroundColor:P.card,paddingVertical:9,alignItems:'center'},
 pillActive:{backgroundColor:P.navy},
 pillDay:{color:P.muted,fontSize:11,fontWeight:'700'},
 pillDayActive:{color:'rgba(255,255,255,0.85)'},
 pillNum:{color:P.ink,fontSize:15,fontWeight:'800',marginTop:1},
 pillNumActive:{color:'#FFFFFF'},
 pillDot:{width:4,height:4,borderRadius:2,backgroundColor:'#FFFFFF',marginTop:4},
 monthHeadRow:{flexDirection:'row',marginBottom:2},
 monthWeekday:{flex:1,textAlign:'center',color:P.muted,fontSize:11.5,fontWeight:'700',paddingVertical:6},
 monthGrid:{flexDirection:'row',flexWrap:'wrap',backgroundColor:P.card,borderRadius:14,padding:4},
 monthCell:{width:'14.28%',minHeight:56,paddingVertical:8,borderRadius:10,alignItems:'center'},
 monthCellActive:{backgroundColor:P.soft},
 monthCellNum:{color:P.ink,fontWeight:'700',fontSize:14},
 monthCellNumActive:{color:P.navy,fontWeight:'900'},
 monthDots:{flexDirection:'row',justifyContent:'center',alignItems:'center',gap:2,height:6,marginTop:3},
 monthDot:{width:4.5,height:4.5,borderRadius:2.5},
 sumCard:{flexDirection:'row',backgroundColor:P.card,borderRadius:16,paddingVertical:14,paddingHorizontal:12,marginBottom:6,alignItems:'center'},
 sumHalf:{flex:1,flexDirection:'row',alignItems:'center',gap:10},
 sumIconWrap:{width:42,height:42,borderRadius:21,backgroundColor:P.soft,alignItems:'center',justifyContent:'center'},
 sumIcon:{color:P.blue,fontSize:17,fontWeight:'900'},
 sumNum:{color:P.navy,fontSize:19,fontWeight:'900'},
 sumNumWord:{color:P.navy,fontSize:13,fontWeight:'800'},
 sumSub:{color:P.muted,fontSize:12,marginTop:2},
 sumDivider:{width:1.5,alignSelf:'stretch',backgroundColor:P.line,marginHorizontal:6},
 errorBox:{backgroundColor:P.card,borderRadius:14,padding:14,marginTop:10},
 errorText:{color:'#B42318',lineHeight:21,fontSize:13.5},
 dayHeadRow:{flexDirection:'row',alignItems:'center',gap:8,marginTop:16,marginBottom:8},
 dayHeadText:{fontSize:14.5,fontWeight:'800',color:P.navy},
 todayChip:{backgroundColor:P.soft,paddingHorizontal:9,paddingVertical:3,borderRadius:8},
 todayChipText:{fontSize:11,fontWeight:'800',color:'#1769AA'},
 itemCard:{backgroundColor:P.card,borderWidth:1,borderColor:P.line,borderRadius:16,padding:15,marginBottom:11},
 itemTitleRow:{flexDirection:'row',justifyContent:'space-between',gap:10,alignItems:'flex-start'},
 itemTitle:{fontSize:16,fontWeight:'800',color:P.navy,flex:1},
 itemTime:{color:P.blue,fontWeight:'800',fontSize:14},
 chipRow:{flexDirection:'row',flexWrap:'wrap',alignItems:'center',gap:6,marginTop:9},
 typeChip:{paddingHorizontal:9,paddingVertical:4,borderRadius:9},
 typeChipText:{color:'#FFFFFF',fontSize:11,fontWeight:'800'},
 ghostChip:{backgroundColor:'#EEF2F6',paddingHorizontal:9,paddingVertical:4,borderRadius:9},
 ghostChipText:{color:P.muted,fontSize:11,fontWeight:'700'},
 okChip:{backgroundColor:'#E8F5EE',paddingHorizontal:9,paddingVertical:4,borderRadius:9},
 okChipText:{color:'#167447',fontSize:11,fontWeight:'800'},
 patientLink:{color:P.blue,fontWeight:'700',fontSize:13.5},
 itemMeta:{color:P.muted,marginTop:5,fontSize:13,lineHeight:19},
 actionRow:{flexDirection:'row',flexWrap:'wrap'},
 inlineAddRow:{backgroundColor:P.card,borderRadius:12,marginBottom:11,paddingHorizontal:8},
 footerWrap:{paddingBottom:30},
 emptyWrap:{paddingVertical:18,alignItems:'center'},
 cloudWrap:{width:168,height:112,alignItems:'center',justifyContent:'center',marginBottom:14},
 cloudBlobA:{position:'absolute',width:76,height:76,borderRadius:38,backgroundColor:'#DCE7F8',left:12,top:26},
 cloudBlobB:{position:'absolute',width:100,height:100,borderRadius:50,backgroundColor:'#DCE7F8',left:46,top:6},
 cloudBlobC:{position:'absolute',width:64,height:64,borderRadius:32,backgroundColor:'#DCE7F8',left:116,top:34},
 cloudCard:{position:'absolute',left:60,top:34,width:48,height:44,borderRadius:9,backgroundColor:'#FFFFFF',overflow:'hidden'},
 cloudCardTop:{height:11,backgroundColor:P.navy,borderBottomLeftRadius:3,borderBottomRightRadius:3},
 cloudCardBody:{paddingVertical:7,paddingHorizontal:7,alignItems:'flex-start',gap:5},
 cloudLineA:{width:'92%',height:4,borderRadius:2,backgroundColor:'#C6D6EE'},
 cloudLineB:{width:'60%',height:4,borderRadius:2,backgroundColor:'#DCE7F8'},
 cloudClock:{position:'absolute',left:108,top:44,width:27,height:27,borderRadius:14,backgroundColor:P.blue,borderWidth:3,borderColor:'#FFFFFF',alignItems:'center',justifyContent:'center'},
 cloudClockHand:{width:2.5,height:8,borderRadius:2,backgroundColor:'#FFFFFF'},
 emptyTitle:{color:P.navy,fontWeight:'800',fontSize:16,textAlign:'center'},
 emptySub:{color:P.muted,marginTop:5,fontSize:13.5,marginBottom:16,textAlign:'center'},
 addBtn:{flexDirection:'row',alignItems:'center',justifyContent:'center',minHeight:48,borderRadius:14,backgroundColor:P.navy,paddingHorizontal:22},
 addBtnIcon:{color:'#FFFFFF',fontSize:19,fontWeight:'900'},
 addBtnText:{color:'#FFFFFF',fontSize:15.5,fontWeight:'800',marginLeft:7},
 filterBackdrop:{flex:1,backgroundColor:'rgba(16,32,51,0.55)',padding:22,justifyContent:'center'},
 filterSheet:{backgroundColor:P.card,borderRadius:18,padding:18},
 filterTitle:{fontSize:19,fontWeight:'900',color:P.navy},
 filterMeta:{color:P.muted,marginTop:4,fontSize:13},
 filterChipRow:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:14,marginBottom:6},
 filterChip:{flexDirection:'row',alignItems:'center',gap:6,borderRadius:999,backgroundColor:P.bg,paddingHorizontal:13,paddingVertical:9},
 filterChipActive:{backgroundColor:P.navy},
 filterChipText:{fontWeight:'800',fontSize:13,color:P.navy},
 filterChipTextActive:{color:'#FFFFFF'},
 filterDot:{width:10,height:10,borderRadius:5},
});

/** Errors can cross bundle/realm boundaries; read `.message` realm-safely like the web surfaces server details. */
function errorText(error:unknown,fallback:string){
 const message=(error as {message?:unknown})?.message;
 return typeof message==='string'&&message?message:fallback;
}

/** The conflict advisory is checked per target day with the copy shifted onto that day. */
function copyDraftFor(item:ProgramOccurrence,day:string):ProgramDraft{
 return {event_type:item.event_type,title:item.title,start_at:day+'T'+item.start_local.slice(11),end_at:item.end_local?day+'T'+item.end_local.slice(11):'',...(Number.isSafeInteger(item.patient_id)&&item.patient_id!==null&&item.patient_id>0?{patient_id:item.patient_id}:{}),location:item.location||'',notes:item.notes||'',reminder_minutes:'NONE',recurrence_rule:'NONE',recurrence_until:''};
}

export default function NativeProgram({token,userId,initialEventId}:{token:string;userId:number;initialEventId?:number}){
 const targetEventId=Number.isSafeInteger(initialEventId)&&Number(initialEventId)>0?initialEventId:undefined;
 const navigation:any=useNavigation(),focused=useIsFocused(),{lastEvent}=useRealtime(),[view,setView]=useState<ProgramView>(targetEventId?'today':'week'),[day,setDay]=useState(''),[data,setData]=useState<{scope:string;page:ProgramPage}|null>(null),[loading,setLoading]=useState(false),[moreBusy,setMoreBusy]=useState(false),[error,setError]=useState(''),[editor,setEditor]=useState<{id?:number;type?:string;initialDate?:string;initialPatientId?:number}|null>(null),[actionId,setActionId]=useState<number|null>(null),[copy,setCopy]=useState<ProgramOccurrence|null>(null),[copyDays,setCopyDays]=useState<string[]>([]),[copyConflictTotal,setCopyConflictTotal]=useState<number|null>(null),[mutationBusy,setMutationBusy]=useState(false),[uncertain,setUncertain]=useState(false),[typeFilter,setTypeFilter]=useState(''),[filterOpen,setFilterOpen]=useState(false);
 const scope=useSessionRenderKey(`${token}:${userId}:${view}:${day}`),activeScope=useRef(scope),sequence=useRef(0),mounted=useRef(true),moreLock=useRef(false),mutationLock=useRef(false),previousFocus=useRef(focused),pendingActionRef=useRef<ProgramActionIntent|null>(null),[actionIntentReady,setActionIntentReady]=useState(false);
 const editorRenderKey=useSessionRenderKey(`${token}:${userId}:editor:${editor?.id||'new'}:${editor?.type||''}:${editor?.initialDate||''}:${editor?.initialPatientId||0}`);
 const initialEventHandled=useRef(false);
 if(activeScope.current!==scope){activeScope.current=scope;sequence.current++}
 const visible=data?.scope===scope?data.page:null;
 const canLoadMore=!!visible&&(visible.next_cursor!==undefined?!!visible.next_cursor:visible.next_offset!==null);
 const load=useCallback(async(more=false)=>{if(more&&(moreLock.current||loading||!canLoadMore))return;const seq=more?sequence.current:++sequence.current,owner=scope;if(more){moreLock.current=true;setMoreBusy(true)}else{setLoading(true);moreLock.current=false;setMoreBusy(false)}try{const result=await getProgram(token,view,day||undefined,more&&visible?.next_cursor?visible.next_cursor:undefined,more&&visible?.next_cursor===undefined?visible?.next_offset||0:0);if(!mounted.current||activeScope.current!==owner||sequence.current!==seq)return;setData(previous=>({scope:owner,page:more&&previous?.scope===owner?{...result,items:[...previous.page.items,...result.items.filter(x=>!previous.page.items.some(y=>y.key===x.key))]}:result}));setError('')}catch(e){if(mounted.current&&activeScope.current===owner&&sequence.current===seq){const status=(e as {status?:number})?.status;if(status===409||status===410)setData(previous=>previous?.scope===owner?{...previous,page:{...previous.page,next_cursor:null,next_offset:null}}:previous);setError(errorText(e,'Program yüklenemedi.'))}}finally{if(mounted.current&&activeScope.current===owner&&sequence.current===seq){setLoading(false);setMoreBusy(false);moreLock.current=false}}},[token,view,day,scope,visible?.next_cursor,visible?.next_offset,canLoadMore,loading]);
 usePreventRemove(mutationBusy,()=>Alert.alert('İşlem sürüyor','İşlemin yanıtını bekleyin; durum doğrulanamazsa takvimi kontrol edin.'));
 const loader=useRef(load);loader.current=load;
 const calendarPanResponder=useMemo(()=>PanResponder.create({
  onMoveShouldSetPanResponder:(_event,gesture)=>actionIntentReady&&!mutationLock.current&&!mutationBusy&&!uncertain&&!copy&&programSwipeDirection(gesture.dx,gesture.dy)!==0,
  onPanResponderRelease:(_event,gesture)=>{
   const direction=programSwipeDirection(gesture.dx,gesture.dy);
   if(direction===1&&visible?.next_day)setDay(visible.next_day);
   else if(direction===-1&&visible?.previous_day)setDay(visible.previous_day);
  }
 }),[actionIntentReady,mutationBusy,uncertain,copy,visible?.next_day,visible?.previous_day]);
 useEffect(()=>{mounted.current=true;setData(null);setError('');setEditor(null);setCopy(null);setCopyDays([]);setCopyConflictTotal(null);setActionId(null);mutationLock.current=false;setMutationBusy(false);void loader.current();return()=>{mounted.current=false;sequence.current++}},[scope]);
 useEffect(()=>{setCopyConflictTotal(null)},[copyDays]);
 useEffect(()=>{let live=true;setActionIntentReady(false);pendingActionRef.current=null;setUncertain(false);void loadProgramActionIntent(userId).then(intent=>{if(!live)return;pendingActionRef.current=intent;if(intent){setUncertain(true);setError('Önceki Program işlemi sunucuda doğrulanmadan yeni işlem başlatılamaz.')}}).catch(e=>{if(live){setUncertain(true);setError(errorText(e,'Bekleyen Program işlemi okunamadı.'))}}).finally(()=>{if(live)setActionIntentReady(true)});return()=>{live=false}},[token,userId]);
 useEffect(()=>{if(!targetEventId||initialEventHandled.current||!visible||!actionIntentReady||uncertain)return;const target=visible.items.find(item=>item.event_id===targetEventId);if(target){initialEventHandled.current=true;setActionId(null);setEditor({id:target.event_id});navigation.setParams?.({eventId:undefined});return;}if(!loading&&canLoadMore){void loader.current(true);return;}if(!loading&&!canLoadMore){initialEventHandled.current=true;setError('Açılmak istenen program kaydı artık görünür değil. Programı yenileyin.')}},[targetEventId,visible,loading,canLoadMore,actionIntentReady,uncertain]);
 useEffect(()=>{
  if(focused&&!previousFocus.current)void loader.current();
  previousFocus.current=focused;
  let previousState=AppState.currentState;
  const subscription=AppState.addEventListener('change',nextState=>{
   const shouldRefresh=shouldRefreshOnAppResume(previousState,nextState,focused);
   previousState=nextState;
   if(shouldRefresh)void loader.current();
  });
  return()=>subscription.remove();
 },[focused,token]);
 useEffect(()=>{if(lastEvent&&['PROGRAM_CREATED','PROGRAM_UPDATED','PROGRAM_COMPLETED','PROGRAM_DELETED'].includes(String(lastEvent.event_type||lastEvent.type)))void loader.current()},[lastEvent]);
 useEffect(()=>{const listener=BackHandler.addEventListener('hardwareBackPress',()=>{if(mutationLock.current)return true;if(copy){setCopy(null);return true}return false});return()=>listener.remove()},[copy]);
 const button=(label:string,action:()=>void,disabled=false,allowWhenUncertain=false)=><Pressable accessibilityRole="button" disabled={!actionIntentReady||disabled||mutationBusy||uncertain&&!allowWhenUncertain} onPress={action} style={{padding:12,minHeight:44,opacity:(!actionIntentReady||disabled||mutationBusy||uncertain&&!allowWhenUncertain)?0.5:1}}><Text style={{color:'#1769AA',fontWeight:'800'}}>{label}</Text></Pressable>;
 async function act(item:ProgramOccurrence,action:'delete'|'complete'|'copy',days?:string[]){if(mutationLock.current||uncertain||pendingActionRef.current)return;const intent:ProgramActionIntent=action==='copy'?{version:1,action,event_id:item.event_id,days:[...new Set(days||[])]}:{version:1,action,event_id:item.event_id};mutationLock.current=true;setMutationBusy(true);setError('');const owner=scope;let submitted=false;try{await saveProgramActionIntent(userId,intent);pendingActionRef.current=intent;submitted=true;await programAction(token,item.event_id,action,days);await clearProgramActionIntent(userId,intent);pendingActionRef.current=null;if(mounted.current&&activeScope.current===owner){setUncertain(false);setCopy(null);setActionId(null);await loader.current();const patientId=item.patient_id;if(action==='complete'&&patientId!==null&&Number.isSafeInteger(patientId)&&patientId>0)Alert.alert('Kayıt tamamlandı','Tamamlanan kayıt için 7 gün sonrasına kontrol randevusu eklenebilir.',[{text:'Vazgeç',style:'cancel'},{text:'Kontrol randevusu ekle',onPress:()=>{if(mounted.current)setEditor({initialPatientId:patientId,initialDate:programFollowUpDate(item.start_local.slice(0,10),7)})}}])}}catch(e){if(mounted.current&&activeScope.current===owner){setError(errorText(e,'İşlem doğrulanamadı.'));if(submitted)setUncertain(true);else{try{await clearProgramActionIntent(userId,intent)}catch{pendingActionRef.current=intent;setUncertain(true)}}}}finally{if(mounted.current&&activeScope.current===owner){mutationLock.current=false;setMutationBusy(false)}}}
 async function reconcileUncertain(){
  const intent=pendingActionRef.current;
  if(!uncertain||mutationLock.current||!intent)return;
  mutationLock.current=true;setMutationBusy(true);setError('');
  const owner=scope;
  try{
   const result=await verifyProgramAction(token,intent);
   if(!mounted.current||activeScope.current!==owner)return;
   if(result==='UNKNOWN'){setError('Sunucu işleminin sonucu hâlâ net değil. Kayıt korunuyor; tekrar göndermeyin.');setUncertain(true);return}
   await clearProgramActionIntent(userId,intent);
   pendingActionRef.current=null;
   setUncertain(false);
   if(result==='APPLIED'){setCopy(null);setActionId(null);setError('İşlem sunucudaki kayıtla doğrulandı.')}
   else setError('Sunucu bu işlemi uygulamamış. Formdaki aynı işlemi güvenle yeniden deneyebilirsiniz.');
   await loader.current();
  }catch(e){
   if(mounted.current&&activeScope.current===owner){setError(errorText(e,'İşlem sunucuda doğrulanamadı. Bekleyen kayıt korunuyor.'));setUncertain(true)}
  }finally{
   if(mounted.current&&activeScope.current===owner){mutationLock.current=false;setMutationBusy(false)}
  }
 }
 if(editor&&visible)return <NativeProgramEditor key={editorRenderKey} token={token} userId={userId} page={visible} eventId={editor.id} initialType={editor.type} initialDate={editor.initialDate} initialPatientId={editor.initialPatientId} onClose={()=>setEditor(null)} onSaved={event=>{setEditor(null);const next=event.start_local.slice(0,10);if(next!==day)setDay(next);else void loader.current()}}/>;
const filteredItems=typeFilter&&visible?visible.items.filter(item=>item.event_type===typeFilter):visible?visible.items:[];
const appointmentCount=visible?visible.items.filter(item=>item.event_type==='APPOINTMENT').length:0;
const recordTotal=visible?(view==='month'?(visible.days||[]).filter(d=>d.in_month).reduce((total,d)=>total+(d.count||0),0):visible.total):0;
return <View {...calendarPanResponder.panHandlers} style={{flex:1,backgroundColor:P.bg}}>
  {/* Referans tasarımdaki sabit üst çubuk: geri oku + ortalanmış başlık + filtre */}
  <View style={p.topBar}>
    {typeof navigation.canGoBack==='function'&&navigation.canGoBack()
      ?<Pressable accessibilityRole="button" accessibilityLabel="program-geri" onPress={()=>navigation.goBack()} style={p.topSide}><Text style={p.backIcon}>‹</Text></Pressable>
      :<View style={p.topSide}/>}
    <Text style={p.topTitle}>Programım</Text>
    <Pressable accessibilityRole="button" accessibilityLabel="program-filtre" onPress={()=>setFilterOpen(true)} style={p.filterBtn}><Text style={p.filterIcon}>≡</Text></Pressable>
  </View>
  <FlatList data={filteredItems} keyExtractor={item=>item.key} refreshing={loading} onRefresh={()=>void(uncertain?reconcileUncertain():loader.current())} onEndReached={()=>{if(canLoadMore)void loader.current(true)}} contentContainerStyle={{padding:16,paddingTop:14,paddingBottom:8}} ListHeaderComponent={<>
    <View style={p.tabWrap}>
      {([['week','▦','Hafta'],['today','◉','Bugün'],['month','▤','Ay']] as const).map(([value,icon,label])=>
        <Pressable key={value} disabled={mutationBusy||uncertain} accessibilityRole="tab" accessibilityLabel={`program-sekme-${value}`} accessibilityState={{selected:view===value}} onPress={()=>{setView(value);if(value==='today')setDay(visible?.today||'')}} style={[p.tab,view===value?p.tabActive:null]}>
          <Text style={[p.tabIcon,view===value?p.tabIconActive:null]}>{icon}</Text>
          <Text style={[p.tabText,view===value?p.tabTextActive:null]}>{label}</Text>
        </Pressable>)}
    </View>
    {visible&&<View style={p.dateRow}>
      <Pressable accessibilityRole="button" accessibilityLabel="program-onceki" disabled={mutationBusy||uncertain} onPress={()=>setDay(visible.previous_day)} style={p.navBtn}><Text style={p.navIcon}>‹</Text></Pressable>
      <Text style={p.dateTitle}>{programRangeTitle(view,visible)}</Text>
      <Pressable accessibilityRole="button" accessibilityLabel="program-sonraki" disabled={mutationBusy||uncertain} onPress={()=>setDay(visible.next_day)} style={p.navBtn}><Text style={p.navIcon}>›</Text></Pressable>
    </View>}
    {view==='week'&&visible&&<View style={p.pillRow}>
      {visible.days.map(date=>
        <Pressable key={date.date} accessibilityRole="button" disabled={mutationBusy||uncertain} accessibilityLabel={`${dayTitle(date.date)}, ${date.count} kayıt`} accessibilityState={{selected:date.date===visible.focus_date}} onPress={()=>setDay(date.date)} style={[p.pill,date.date===visible.focus_date?p.pillActive:null]}>
          <Text style={[p.pillDay,date.date===visible.focus_date?p.pillDayActive:null]}>{date.label}</Text>
          <Text style={[p.pillNum,date.date===visible.focus_date?p.pillNumActive:null]}>{date.date.slice(8)}</Text>
          {date.date===visible.focus_date&&<View style={p.pillDot}/>}
        </Pressable>)}
    </View>}
    {view==='month'&&visible&&<View>
      <View style={p.monthHeadRow}>{['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'].map(name=><Text key={name} style={p.monthWeekday}>{name}</Text>)}</View>
      <View style={p.monthGrid}>
        {visible.days.map(date=>
          <Pressable accessibilityRole="button" disabled={mutationBusy||uncertain} accessibilityLabel={`${dayTitle(date.date)}, ${date.count} kayıt`} accessibilityState={{selected:date.date===visible.focus_date}} key={date.date} onPress={()=>setDay(date.date)} style={[p.monthCell,date.date===visible.focus_date?p.monthCellActive:null,{opacity:date.in_month?1:.42}]}>
            <Text style={[p.monthCellNum,date.date===visible.focus_date?p.monthCellNumActive:null]}>{date.date.slice(8)}</Text>
            <View style={p.monthDots}>
              {(date.event_types||[]).slice(0,3).map((type,index)=><View key={`${date.date}:${type}:${index}`} testID={`program-month-dot-${type}-${date.date}`} accessibilityLabel={`${type} program kaydı`} style={[p.monthDot,{backgroundColor:PROGRAM_TYPE_COLORS[type]||'#64748B'}]}/>)}
              {date.has_more&&<View testID={`program-month-dot-more-${date.date}`} style={[p.monthDot,{backgroundColor:P.blue}]}/>}
            </View>
          </Pressable>)}
      </View>
    </View>}
    {visible&&<View style={p.sumCard}>
      <View style={p.sumHalf}>
        <View style={p.sumIconWrap}><Text style={p.sumIcon}>▤</Text></View>
        <View style={{flex:1}}>
          <Text style={p.sumNum}>{recordTotal} <Text style={p.sumNumWord}>Kayıt</Text></Text>
          <Text style={p.sumSub}>{programPeriodLabel(view)}</Text>
        </View>
      </View>
      <View style={p.sumDivider}/>
      <View style={p.sumHalf}>
        <View style={p.sumIconWrap}><Text style={p.sumIcon}>◉</Text></View>
        <View style={{flex:1}}>
          <Text style={p.sumNum}>{appointmentCount} <Text style={p.sumNumWord}>Randevu</Text></Text>
          <Text style={p.sumSub}>{programPeriodLabel(view)}</Text>
        </View>
      </View>
    </View>}
    {!!error&&<View style={p.errorBox}>
      <Text accessibilityRole="alert" style={p.errorText}>{error}</Text>
      {button('Programı Yenile',()=>void loader.current())}
    </View>}
    {uncertain&&<View style={p.errorBox}>
      <Text style={p.errorText}>İşlemin sonucu belirsiz. Kaydedilmiş işlem niyetiyle sunucudaki gerçek kaydı doğrulayın.</Text>
      {button('İşlemi sunucuda doğrula',()=>void reconcileUncertain(),!pendingActionRef.current,true)}
    </View>}
  </>} renderItem={({item,index})=>{const dateKey=item.start_local.slice(0,10);const previousDate=index>0?filteredItems[index-1]?.start_local.slice(0,10):undefined;const nextDate=index<filteredItems.length-1?filteredItems[index+1]?.start_local.slice(0,10):undefined;const isKnownDateEnd=nextDate!==undefined?dateKey!==nextDate:!canLoadMore;const inlineAdd=programInlineCreateFor(view,dateKey);return <View>{dateKey!==previousDate&&<View style={p.dayHeadRow}>
      <Text testID={`program-day-heading-${dateKey}`} accessibilityRole="header" style={p.dayHeadText}>{dayTitle(dateKey)}</Text>
      {dateKey===visible?.today&&<View testID={`program-day-today-${dateKey}`} style={p.todayChip}><Text style={p.todayChipText}>Bugün</Text></View>}
    </View>}
    <View style={[p.itemCard,{opacity:item.status==='COMPLETED'?.62:1}]}>
      <View style={p.itemTitleRow}>
        <Text style={p.itemTitle}>{item.title}</Text>
        <Text style={p.itemTime}>{wallTimeLabel(item.start_local)}{item.end_local?' – '+wallTimeLabel(item.end_local):''}</Text>
      </View>
      <View style={p.chipRow}>
        <View testID={`program-event-type-${item.event_id}`} style={[p.typeChip,{backgroundColor:PROGRAM_TYPE_COLORS[item.event_type]||'#64748B'}]}><Text style={p.typeChipText}>{visible?.event_types[item.event_type]||item.event_type}</Text></View>
        {item.recurrence_rule==='WEEKLY'&&<View style={p.ghostChip}><Text style={p.ghostChipText}>Her hafta</Text></View>}
        {item.status==='COMPLETED'&&<View testID={`program-event-status-${item.event_id}`} style={p.okChip}><Text style={p.okChipText}>Tamamlandı</Text></View>}
      </View>
      {!!item.patient_name&&typeof item.patient_id==='number'&&Number.isSafeInteger(item.patient_id)&&item.patient_id>0&&<Pressable accessibilityRole="link" accessibilityLabel={`Hasta profilini aç: ${item.patient_name}`} onPress={()=>navigation.navigate('AppTabs',{screen:'Patients',params:{screen:'PatientDetail',params:{id:item.patient_id}}})} style={{marginTop:6,alignSelf:'flex-start'}}><Text style={p.patientLink}>Hasta: {item.patient_name} ›</Text></Pressable>}
      {!!item.location&&<Text style={p.itemMeta}>{item.location}</Text>}
      {!!item.notes&&<Text selectable style={p.itemMeta}>{item.notes}</Text>}
      {button(actionId===item.event_id?'İşlemleri kapat':'İşlemler',()=>setActionId(v=>v===item.event_id?null:item.event_id))}
      {actionId===item.event_id&&<View style={p.actionRow}>{button('Düzenle',()=>setEditor({id:item.event_id}),uncertain)}{item.recurrence_rule==='NONE'&&<>{item.status!=='COMPLETED'&&button('Tamamlandı',()=>void act(item,'complete'),uncertain)}{button('Günlere Kopyala',()=>{setCopy(item);setCopyDays([]);setCopyConflictTotal(null)},uncertain)}</>}{button(item.recurrence_rule==='WEEKLY'?'Seriyi Sil':'Sil / İptal',()=>Alert.alert('Program kaydı kaldırılsın mı?',item.recurrence_rule==='WEEKLY'?'Haftalık kaydın tüm tekrarları kaldırılacak.':'Bu kayıt programdan kaldırılacak.',[{text:'Vazgeç',style:'cancel'},{text:'Kaldır',style:'destructive',onPress:()=>void act(item,'delete')}]),uncertain)}</View>}
    </View>
    {isKnownDateEnd&&inlineAdd&&<View style={p.inlineAddRow}>{button(inlineAdd.label,()=>setEditor({type:inlineAdd.type,initialDate:inlineAdd.date}))}</View>}
  </View>}} ListEmptyComponent={<View style={p.emptyWrap}>
    {loading?<ActivityIndicator/>:<View style={{alignItems:'center'}}>
      <View style={p.cloudWrap}>
        <View style={p.cloudBlobA}/><View style={p.cloudBlobB}/><View style={p.cloudBlobC}/>
        <View style={p.cloudCard}>
          <View style={p.cloudCardTop}/>
          <View style={p.cloudCardBody}><View style={p.cloudLineA}/><View style={p.cloudLineB}/></View>
        </View>
        <View style={p.cloudClock}><View style={p.cloudClockHand}/></View>
      </View>
      <Text style={p.emptyTitle}>{programEmptyTitle(view)}</Text>
      <Text style={p.emptySub}>Yeni bir kayıt ekleyerek başlayın.</Text>
      <Pressable accessibilityRole="button" accessibilityLabel="ders-ekle" onPress={()=>setEditor({})} disabled={mutationBusy||uncertain} style={[p.addBtn,{opacity:mutationBusy||uncertain?.55:1}]}>
        <Text style={p.addBtnIcon}>＋</Text>
        <Text style={p.addBtnText}>Ders Ekle</Text>
      </Pressable>
    </View>}
  </View>} ListFooterComponent={<View style={p.footerWrap}>
    {moreBusy?<ActivityIndicator/>:<>
      {canLoadMore&&button('Diğer kayıtlar',()=>void loader.current(true))}
      <Pressable accessibilityRole="button" accessibilityLabel="ders-ekle-alt" onPress={()=>setEditor({})} disabled={mutationBusy||uncertain} style={[p.addBtn,{marginTop:10,opacity:mutationBusy||uncertain?.55:1}]}>
        <Text style={p.addBtnIcon}>＋</Text>
        <Text style={p.addBtnText}>Ders Ekle</Text>
      </Pressable>
    </>}
  </View>}/>
  {mutationBusy&&<ActivityIndicator style={{padding:12}}/>}
  {filterOpen&&<Modal visible={filterOpen} transparent onRequestClose={()=>setFilterOpen(false)}>
    <View style={p.filterBackdrop}>
      <View style={p.filterSheet}>
        <Text style={p.filterTitle}>Filtre</Text>
        <Text style={p.filterMeta}>Göstermek istediğiniz kayıt türünü seçin.</Text>
        <View style={p.filterChipRow}>
          <Pressable accessibilityRole="button" accessibilityLabel="filtre-tumu" onPress={()=>{setTypeFilter('');setFilterOpen(false)}} style={[p.filterChip,!typeFilter?p.filterChipActive:null]}>
            <Text style={[p.filterChipText,!typeFilter?p.filterChipTextActive:null]}>Tümü</Text>
          </Pressable>
          {Object.entries(visible?.event_types||{}).map(([key,label])=>
            <Pressable key={key} accessibilityRole="button" accessibilityLabel={`filtre-${key}`} onPress={()=>{setTypeFilter(key);setFilterOpen(false)}} style={[p.filterChip,typeFilter===key?p.filterChipActive:null]}>
              <View style={[p.filterDot,{backgroundColor:PROGRAM_TYPE_COLORS[key]||'#64748B'}]}/>
              <Text style={[p.filterChipText,typeFilter===key?p.filterChipTextActive:null]}>{label}</Text>
            </Pressable>)}
        </View>
        {button('Kapat',()=>setFilterOpen(false))}
      </View>
    </View>
  </Modal>}
  <Modal visible={copy!==null} transparent onRequestClose={()=>{if(!mutationLock.current)setCopy(null)}}>
    <View style={{flex:1,backgroundColor:'#0008',padding:20,justifyContent:'center'}}><View style={{backgroundColor:'white',padding:18,borderRadius:16}}>
      <Text style={{fontSize:20,fontWeight:'800'}}>Günlere Kopyala</Text>
      <Text style={{color:'#53657B',marginVertical:10}}>Saat ve süre korunur. En fazla 7 farklı gün seçin.</Text>
      <View>{visible?.copy_days.filter(item=>item.date!==copy?.start_local.slice(0,10)).map(item=><Pressable key={item.date} accessibilityRole="checkbox" accessibilityState={{checked:copyDays.includes(item.date)}} disabled={mutationBusy||uncertain} onPress={()=>setCopyDays(days=>days.includes(item.date)?days.filter(day=>day!==item.date):[...days,item.date])} style={{padding:12,minHeight:44}}><Text>{copyDays.includes(item.date)?'☑':'☐'} {item.label} · {dayTitle(item.date)}</Text></Pressable>)}</View>
      {copyDays.map(date=><View key={date} style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}><Text>{dayTitle(date)}</Text>{button('Kaldır',()=>setCopyDays(days=>days.filter(d=>d!==date)))}</View>)}
      {!!error&&<Text style={{color:'#B42318'}}>{error}</Text>}
      {copyConflictTotal!==null&&copyConflictTotal>0&&<Text accessibilityRole="alert" style={{color:'#B42318'}}>Hedef günlerde {copyConflictTotal} kayıt çakışıyor. Kayıt yine de eklenebilir; onaylamak için tekrar dokunun.</Text>}
      {button('Seçilen Günlere Kopyala',()=>{if(!copy||!copyDays.length)return;if(copyConflictTotal!==null){void act(copy,'copy',copyDays);return}const owner=scope,source=copy,days=[...copyDays];void (async()=>{let total=0;for(const day of days){try{const result=await checkProgramConflicts(token,copyDraftFor(source,day));total+=result.total||0}catch{total=0;break}}if(!mounted.current||activeScope.current!==owner)return;if(total<=0){void act(source,'copy',days);return}setCopyConflictTotal(total)})()},!copyDays.length||uncertain)}
      {button('Vazgeç',()=>setCopy(null),false,true)}
    </View></View>
  </Modal>
</View>;
}
