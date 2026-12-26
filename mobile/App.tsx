import './src/cryptoPolyfill';
import NativeAcademic from './src/NativeAcademic';
import NativeExpertProfile from "./src/NativeExpertProfile";
import NativeProfessional from "./src/NativeProfessional";
import NativeProgram from "./src/NativeProgram";
import NativeAccount from "./src/NativeAccount";
import NativeAuth from "./src/NativeAuth";
import NativePatientAppointment from "./src/NativePatientAppointment";
import NativePatientProfile from "./src/NativePatientProfile";
import NativePatientMedia from "./src/NativePatientMedia";
import useSessionRenderKey from "./src/useSessionRenderKey";
import {resolvePatientMediaRouteId} from "./src/patientMediaRoute";
import {patientAnalysisHistoryStatus} from "./src/patientHistoryPresentation";
import React,{useCallback,useEffect,useRef,useState}from"react";
import{ActivityIndicator,Alert,AppState,FlatList,Keyboard,KeyboardAvoidingView,Linking,Platform,Pressable,RefreshControl,ScrollView,StyleSheet,Text,TextInput,View,Image}from"react-native";
import {getKeyboardPushOwner} from "./src/keyboardPushOwnership";
import{NavigationContainer,createNavigationContainerRef,useNavigation,useIsFocused}from"@react-navigation/native";
import{createBottomTabNavigator}from"@react-navigation/bottom-tabs";
import{createNativeStackNavigator}from"@react-navigation/native-stack";
import*as SecureStore from"expo-secure-store";

import NativeNewPatient from "./src/NativeNewPatient";
import {StatusBar} from "expo-status-bar";
import{createPatient,editPatient,deletePatient,createTreatment,updateTreatment,createSchedule,completeSchedule,deleteSchedule,getDashboard,getMe,getPatient,getPatients,getSchedule,login,verifyEmail,logout,Dashboard,Patient,PatientDetail,ScheduleEvent,User}from"./src/api";
import {SafeAreaProvider,SafeAreaView} from "react-native-safe-area-context";
import {DentalFlow,SavedPosts} from "./src/SocialScreens";
import {
  ClinicFriendHome, ClinicJobListings, ClinicListingDetail, ClinicListingCreate,
  ClinicMyListings, ClinicPartnerships, ClinicPartnershipProfileScreen, ClinicOfferCompose,
  ClinicOffers, ClinicMyClinics, ClinicPartnershipEditor, ClinicChatList, ClinicChat,
  ClinicChatCompose, ClinicMessagesSwitch,
} from "./src/ClinicScreens";
import NativeSocialAdmin from "./src/NativeSocialAdmin";
import {usePagedRecords} from "./src/usePagedRecords";
import {normalizePatientDirectorySearch,patientDirectoryDetails,patientDirectoryAgeLabel,PATIENT_DIRECTORY_SEARCH_DEBOUNCE_MS} from "./src/patientDirectoryPresentation";
import {subscribeSessionExpiry} from "./src/sessionExpiry";
import {useSessionHealth} from "./src/useSessionHealth";
import{restoreStoredSession}from"./src/session";
import NativeDentalAI from"./src/NativeDentalAI";
import NativeFotoFikir from"./src/NativeFotoFikir";
import NativeInstagramProfile from"./src/NativeInstagramProfile";
import NativeToothChart from"./src/NativeToothChart";
import VoiceExamEntry from "./src/VoiceExamEntry";
import NativeSupportRequests from "./src/NativeSupportRequests";
import NativeWebSitem from "./src/NativeWebSitem";
import {CategoryIcon,CategoryWaves,BrandTooth,BackArrowIcon} from "./src/categoryIcons";
import {LEGAL_DOCS,type LegalDoc} from "./src/legalContent";
import{Academic,AnalysisHistory,ConsultationChat,Consultations,ExpertDirectory,Notifications,NewConsultation}from"./src/ModernScreens";
import{RealtimeProvider,useRealtime}from"./src/realtime";

import{getNotificationUnreadCount,getMessagesUnreadCount,getAnalysisHistory,AnalysisHistory as AnalysisHistoryItem}from"./src/modernApi";
import{getProfessionalUnreadCount}from"./src/clinicApi";
import {shouldRefreshHomeUnread} from "./src/notificationRefresh";
import {dashboardGreetingForHour,dashboardProfessionalName,parseDashboardProgramSnapshot,applyDashboardProgramSnapshot,dashboardUpcomingRows} from "./src/dashboardPresentation";
import{claimNativePushDeviceForSession,refreshNativePushRegistration,requestNativePushPermissionOnEntry,subscribeToNativePushResponses,unregisterNativePushForLogout}from"./src/nativePush";

const C={navy:"#071B35",bg:"#F5F7FA",white:"#FFF",text:"#102033",muted:"#718096",line:"#E5EAF0",soft:"#EEF3F8",red:"#B42318",green:"#16803C"};
function SessionScope({scope,children}:{scope:string;children:(key:string)=>React.ReactNode}){
 const renderKey=useSessionRenderKey(scope);
 return <>{children(renderKey)}</>;
}
const notificationNavigationRef=createNavigationContainerRef<any>();
let pendingNativeNotificationRoute:any=null;
function navigateNativePushTarget(target:any){
 if(target?.kind!=="navigate"||!target.route)return;
 const route=target.route;
 if(!notificationNavigationRef.isReady()){pendingNativeNotificationRoute=route;return;}
 if("params" in route)notificationNavigationRef.navigate(route.screen,route.params);
 else notificationNavigationRef.navigate(route.screen);
}
function flushPendingNativeNotificationRoute(){
 if(!pendingNativeNotificationRoute||!notificationNavigationRef.isReady())return;
 const route=pendingNativeNotificationRoute;pendingNativeNotificationRoute=null;
 if("params" in route)notificationNavigationRef.navigate(route.screen,route.params);
 else notificationNavigationRef.navigate(route.screen);
}
// Oluşturulan PDF/ders bağlantıları (dentalai://academic/course/{id} ve
// https://dentalai.tr/notes/courses/{id}) doğrudan Akademik ders ekranını açar;
// aksi halde bağlantı uygulamayı ana sayfada açıyordu.
let pendingAcademicCourseRoute:number|null=null;
function navigateAcademicCourse(courseId:number){
 if(!Number.isSafeInteger(courseId)||courseId<1)return;
 if(!notificationNavigationRef.isReady()){pendingAcademicCourseRoute=courseId;return;}
 notificationNavigationRef.navigate("Academic",{courseId});
}
function flushPendingAcademicRoute(){
 if(pendingAcademicCourseRoute===null)return;
 const courseId=pendingAcademicCourseRoute;pendingAcademicCourseRoute=null;
 notificationNavigationRef.navigate("Academic",{courseId});
}
function openAcademicLink(url:string){
 const match=/^(?:dentalai:\/\/academic\/course|https?:\/\/(?:www\.)?dentalai\.tr\/notes\/courses)\/([0-9]+)(?:\/|$)/.exec(url);
 if(match)navigateAcademicCourse(Number(match[1]));
}


function Icon({n,a=false}:{n:string;a?:boolean}){if(n==="messages")return <View style={{width:24,height:24}}><View style={{position:"absolute",left:2,top:3,width:21,height:16,borderWidth:2,borderRadius:4,borderColor:a?C.navy:C.muted}}/><View style={{position:"absolute",left:6,top:16,width:6,height:6,borderLeftWidth:2,borderBottomWidth:2,backgroundColor:C.white,borderColor:a?C.navy:C.muted,transform:[{skewY:"-35deg"}]}}/></View>;const m:any={home:"⌂",patients:"♙",ai:"✦",calendar:"□",profile:"○",plus:"+",search:"⌕",chevron:"›",clock:"◷"};return <Text style={[s.icon,{color:a?C.navy:C.muted}]}>{m[n]||"•"}</Text>}
function Logo({small=false}){return <View style={[s.logo,{width:small?42:70,height:small?42:70,borderRadius:small?14:22}]}><Text style={{fontSize:small?22:36}}>🦷</Text></View>}
function Splash(){return <View style={s.splash}><Logo/><Text style={s.brand}>DENTAL AI</Text><Text style={s.splashSub}>Diş hekimliği için akıllı çalışma alanı</Text></View>}
function Login({done}:{done:(token:string,user:User)=>void}){return <NativeAuth done={done}/>;}

function Header({title,sub,action}:{title:string;sub?:string;action?:React.ReactNode}){return <View style={s.header}><View style={{flex:1}}><Text style={s.hTitle}>{title}</Text>{sub&&<Text style={s.hSub}>{sub}</Text>}</View>{action}</View>}
function Stat({v,l}:{v:any;l:string}){return <View style={s.stat}><Text style={s.statV}>{v}</Text><Text style={s.statL}>{l}</Text></View>}
function Quick({title,sub,icon,onPress}:{title:string;sub:string;icon:string;onPress?:()=>void}){return <Pressable style={s.quick} onPress={onPress}><View style={s.quickIcon}><Icon n={icon}/></View><Text style={s.cardTitle}>{title}</Text><Text style={s.cardSub}>{sub}</Text></Pressable>}
const PatientRow=React.memo(function PatientRow({p,on}:{p:Patient;on:()=>void}){const ini=((p.first_name?.[0]||"")+(p.last_name?.[0]||"")).toUpperCase()||"H",details=patientDirectoryDetails(p);return <Pressable style={s.patient} onPress={on}><View style={s.avatar}><Text style={s.avatarT}>{ini}</Text></View><View style={{flex:1,minWidth:0}}><Text style={s.pName}>{p.first_name||"İsimsiz"} {p.last_name||"Hasta"}</Text>{details.map((value,index)=><Text key={index} style={s.cardSub}>{value}</Text>)}</View><Icon n="chevron"/></Pressable>});

const DASHBOARD_ASSET="https://dentalai.tr/static/dashboard/mobile/";
function HomeFeature({title,description,asset,tint,onPress,photo=false}:{title:string;description:string;asset:string;tint:string;onPress:()=>void;photo?:boolean}){
 // Ana sayfa kartı: V28/V29 görünümü (sağda fotoğraf, tint zemin) — değişmedi.
 const imageSource={uri:/^[a-z][a-z0-9+.-]*:\/\//i.test(asset)?asset:(asset.startsWith("/")?"https://dentalai.tr"+asset:DASHBOARD_ASSET+asset)};
 return <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={onPress} style={{height:78,borderRadius:15,backgroundColor:tint,overflow:"hidden",marginBottom:0,borderWidth:1,borderColor:"#E5EAF0"}}>
  <Image source={imageSource} resizeMode="cover" style={{position:"absolute",right:0,top:0,width:"45%",height:"100%"}} accessibilityIgnoresInvertColors/>
  <View pointerEvents="none" style={{position:"absolute",top:0,bottom:0,left:0,width:"67%",backgroundColor:tint,opacity:0.97}}/>
  <View style={{position:"absolute",left:16,right:"39%",top:0,bottom:0,justifyContent:"center"}}>
   <Text numberOfLines={1} style={{fontSize:16,fontWeight:"900",color:"#10263E"}}>{title}</Text>
   <Text numberOfLines={2} style={{fontSize:9,lineHeight:12,color:"#38576D",marginTop:4}}>{description}</Text>
  </View>
  <Text style={{position:"absolute",right:12,top:20,fontSize:24,fontWeight:"800",color:"#143C59"}}>›</Text>
 </Pressable>;
}
function CategoryFeature({title,description,icon,tint,onPress,photo=false}:{title:string;description:string;icon:string;tint:string;onPress:()=>void;photo?:boolean}){
 // Kategori kartı — referans tasarım: beyaz kart, solda pastel ikon kutusu içinde lacivert
 // çizgi ikon (emoji değil), sağda ince camgöbeği chevron.
 const iconBg=tint||"#CDE7FE";
 return <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={onPress} style={{minHeight:92,borderRadius:14,backgroundColor:"#FFFFFF",borderWidth:1,borderColor:"#DDE3F0",paddingHorizontal:14,paddingVertical:14,flexDirection:"row",alignItems:"center",gap:12}}>
  <View style={{width:56,height:56,borderRadius:10,backgroundColor:iconBg,alignItems:"center",justifyContent:"center"}}><CategoryIcon name={icon as any} size={28} color="#16264E"/></View>
  <View style={{flex:1,justifyContent:"center"}}>
   <Text numberOfLines={1} style={{fontSize:16,fontWeight:"900",color:"#0A1B3E"}}>{title}</Text>
   <Text numberOfLines={2} style={{fontSize:12,lineHeight:16.5,color:"#929BB5",marginTop:3}}>{description}</Text>
  </View>
  <Text style={{fontSize:24,fontWeight:"800",color:"#0FA3C2"}}>›</Text>
 </Pressable>;
}
type CategoryFeatureTarget="Program"|"Patients"|"ToothChart"|"VoiceExam"|"FotoFikir"|"DentalFlow"|"Academic"|"AI"|"InstagramProfile"|"ClinicFriendHome"|"WebSitem";
type CategoryFeatureItem={title:string;description:string;icon:string;tint:string;target:CategoryFeatureTarget;photo?:boolean};
function CategoryLanding({title,introIcon,items,showVoiceExam=true}:{title:string;introIcon:'building'|'community'|'spark';items:CategoryFeatureItem[];showVoiceExam?:boolean}){
 const nav:any=useNavigation();
 const visibleItems=items.filter(item=>item.target!=="VoiceExam"||showVoiceExam);
 const open=(target:CategoryFeatureTarget)=>{
  if(target==="Patients"){nav.navigate("PatientsEntry");return;}
  if(target==="ToothChart"){nav.navigate("PatientsEntry",{screen:"ToothChartBrowser"});return;}
  if(target==="AI"){nav.navigate("DentalAIEntry");return;}
  nav.navigate(target);
 };
 // Referans tasarım: beyaz üst barda solda lacivert geri ok, ortada DENTAL AI logosu;
 // açık mavi giriş kartı (ikon kutusu + başlık + açıklama); altta iki katman süs dalgası.
 return <View style={{flex:1,backgroundColor:"#FCFCFD"}}>
  <View style={{backgroundColor:"#FFFFFF",flexDirection:"row",alignItems:"center",paddingTop:6,paddingBottom:8,paddingHorizontal:10,gap:8}}>
   <Pressable accessibilityRole="button" accessibilityLabel="Geri" onPress={()=>nav.goBack()} style={{width:38,height:38,alignItems:"center",justifyContent:"center"}}><BackArrowIcon size={24}/></Pressable>
   <View style={{flex:1,flexDirection:"row",alignItems:"center",justifyContent:"center",gap:6}}>
    <BrandTooth size={22}/>
    <Text style={{fontSize:15,fontWeight:"900",color:"#001743",letterSpacing:.4}}>DENTAL <Text style={{color:"#01ACC6"}}>AI</Text></Text>
   </View>
   <View style={{width:38,height:38}}/>
  </View>
  <ScrollView style={{flex:1,backgroundColor:"#FCFCFD"}} contentContainerStyle={{paddingTop:10,paddingHorizontal:14,paddingBottom:0,gap:10}}>
   <View style={{backgroundColor:"#F4F7FE",borderRadius:16,paddingHorizontal:16,paddingVertical:16,flexDirection:"row",alignItems:"center",gap:14}}>
    <View style={{width:56,height:56,borderRadius:14,backgroundColor:"#BAF1F2",alignItems:"center",justifyContent:"center"}}><CategoryIcon name={introIcon} size={30} color="#0B87A8"/></View>
    <View style={{flex:1}}>
     <Text style={{fontSize:20,fontWeight:"800",color:"#0F2144"}}>{title}</Text>
     <Text style={{fontSize:12.5,lineHeight:19,color:"#8693B5",marginTop:4}}>{title} bölümündeki özelliklerden birini seç.</Text>
    </View>
   </View>
   <View style={{gap:9}}>
    {visibleItems.map(item=><CategoryFeature key={item.target} title={item.title} description={item.description} icon={item.icon} tint={item.tint} photo={item.photo} onPress={()=>open(item.target)}/>)}
   </View>
   <View style={{marginTop:4}}><CategoryWaves height={130}/></View>
  </ScrollView>
 </View>;
}

function Home({token,user}:{token:string;user:User}){
 const nav:any=useNavigation();
 const focused=useIsFocused();
 const{lastEvent}=useRealtime();
 const[d,setD]=useState<Dashboard|null>(null);
 const[recentAnalyses,setRecentAnalyses]=useState<AnalysisHistoryItem[]>([]);
 const[homeSearch,setHomeSearch]=useState("");
 const[menuOpen,setMenuOpen]=useState(false),[infoDoc,setInfoDoc]=useState<LegalDoc|null>(null);
 const[refreshing,setRefreshing]=useState(false);
 const[unread,setUnread]=useState(0);
 const[homeError,setHomeError]=useState("");
 const greeting=dashboardGreetingForHour(new Date().getHours());
 const displayName=dashboardProfessionalName(user.professional_title,user.display_name||user.username);
 const load=useCallback(async()=>{
  try{setD(await getDashboard(token));setHomeError("")}
  catch(e:any){setHomeError(e?.message||"Ana sayfa yüklenemedi.")}
 },[token]);
 // "Son Analizler" reads the real analysis-history first page so the voice-review
 // flag and TR status labels work; the dashboard snapshot stays as fallback.
 const loadRecentAnalyses=useCallback(async()=>{
  try{const page=await getAnalysisHistory(token);setRecentAnalyses(page.items.slice(0,3))}catch{}
 },[token]);
 const loadUnread=useCallback(async()=>{
  try{setUnread(await getNotificationUnreadCount(token))}catch{}
 },[token]);
 useEffect(()=>{void load();void loadRecentAnalyses();if(focused)void loadUnread()},[load,loadUnread,focused]);
 useEffect(()=>{if(shouldRefreshHomeUnread(lastEvent))void loadUnread()},[lastEvent,loadUnread]);
 useEffect(()=>{
  if(!lastEvent)return;
  const type=String(lastEvent.event_type||lastEvent.type||"");
  if(["PROGRAM_CREATED","PROGRAM_UPDATED","PROGRAM_COMPLETED","PROGRAM_DELETED"].includes(type)){
   const snapshot=parseDashboardProgramSnapshot(lastEvent);
   if(snapshot)setD(previous=>previous?applyDashboardProgramSnapshot(previous,snapshot):previous);
   else void load();
   return;
  }
  if(["PATIENT_CREATED","PATIENT_UPDATED","PATIENT_DELETED","ANALYSIS_CREATED","ANALYSIS_UPDATED"].includes(type)){void load();void loadRecentAnalyses()}
 },[lastEvent,load,loadRecentAnalyses]);
 const hasProgramSnapshot=d?.dashboard_event!==undefined;
 const programEvent:any=hasProgramSnapshot?d?.dashboard_event:d?.upcoming_events?.[0]||null;
 const programTitle=hasProgramSnapshot?(d?.dashboard_event_label==="Bugün"?"Bugünkü Program":"Yaklaşan Program"):"Yaklaşan Program";
 const programTime=programEvent
  ?(typeof programEvent.start_time==="string"?programEvent.start_time:programEvent.start_at?new Date(programEvent.start_at).toLocaleString("tr-TR",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"}):"Saat belirtilmedi")
  :"";
 const programDetail=programEvent?[programEvent.patient_name,programEvent.type_label||programEvent.event_type].filter(Boolean).join(" · "):"";
 // Compact "gg.aa · aa:ss · başlık" rows for the next upcoming events; the event
 // already shown on the program card is excluded so nothing is listed twice.
 const shownProgramEvent=hasProgramSnapshot
  ?(d?.dashboard_event?{title:d.dashboard_event.title,start_time:d.dashboard_event.start_time}:null)
  :(programEvent&&typeof programEvent.title==="string"?{title:programEvent.title,start_at:typeof programEvent.start_at==="string"?programEvent.start_at:undefined}:null);
 const upcomingRows=dashboardUpcomingRows(d?.upcoming_events,shownProgramEvent);
 // Web topbar menu-toggle parity (base.html #mainMenu): same entries mapped to native screens.
 const menuItems:Array<[string,()=>void]>= [["Hesabım (Profil)",()=>nav.navigate("Profile")],["Programım",()=>nav.navigate("Program")],["Dental Akış",()=>nav.navigate("DentalFlow")],["Diş Şemaları",()=>nav.navigate("Patients",{screen:"ToothChartBrowser"})],["Analiz Geçmişi",()=>nav.navigate("AnalysisHistory")],["Destek Taleplerim",()=>nav.navigate("SupportRequests")],["Hakkımızda",()=>setInfoDoc(LEGAL_DOCS.about)],["İletişim",()=>setInfoDoc(LEGAL_DOCS.contact)],["Kullanım ve Topluluk Kuralları",()=>setInfoDoc(LEGAL_DOCS.rules)],["Gizlilik",()=>setInfoDoc(LEGAL_DOCS.privacy)]];
 if(String(user.role||"").toUpperCase()==="ADMIN")menuItems.push(["Dental Akış Yönetimi",()=>nav.navigate("SocialAdmin")]);
 return <View style={{flex:1}}>
 <ScrollView style={s.page} contentContainerStyle={[s.content,{paddingHorizontal:10,paddingTop:8}]} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async()=>{setRefreshing(true);await load();setRefreshing(false)}}/>}>
  <View style={[s.top,{marginBottom:8}]}>
   <Logo small/>
   <View style={{flex:1}}/>
   {["DOCTOR","ADMIN"].includes(String(user.role||"").toUpperCase())&&<Pressable accessibilityRole="button" accessibilityLabel="Uzman Profilim" onPress={()=>nav.navigate("ExpertManagement")} style={{flexDirection:"row",alignItems:"center",backgroundColor:"#FFFFFF",borderWidth:1,borderColor:"#DCE7F4",borderRadius:19,paddingHorizontal:10,height:36,marginRight:6}}><Text style={{fontSize:13,fontWeight:"800",color:"#0878F9"}}>⭐ Uzman Profilim</Text></Pressable>}
   <Pressable accessibilityRole="button" accessibilityLabel={unread>0?("Bildirimler, "+unread+" okunmamış"):"Bildirimler"} onPress={()=>nav.navigate("Notifications")} style={{width:44,height:44,alignItems:"center",justifyContent:"center",marginRight:2}}>
    <Text style={{fontSize:25,color:C.navy}}>🔔</Text>
    {unread>0&&<View style={{position:"absolute",right:0,top:0,minWidth:18,height:18,borderRadius:9,backgroundColor:C.red,alignItems:"center",justifyContent:"center",paddingHorizontal:3}}><Text style={{color:"#FFF",fontSize:10,fontWeight:"800"}}>{unread>99?"99+":unread}</Text></View>}
   </Pressable>
   <Pressable accessibilityRole="button" accessibilityLabel="Tüm menüyü aç" onPress={()=>setMenuOpen(true)} style={{width:44,height:44,alignItems:"center",justifyContent:"center"}}><Text style={{fontSize:24,color:C.navy,fontWeight:"800"}}>⋮</Text></Pressable>
  </View>
  {!!homeError&&<Pressable accessibilityRole="button" onPress={()=>void load()} style={s.card}><Text style={s.err}>{homeError} · Tekrar dene</Text></Pressable>}
  <View style={[s.hero,{backgroundColor:"#EAF3FD",padding:0,minHeight:116,height:116,borderRadius:19}]}>
   <View style={{flex:1,padding:14,zIndex:1}}>
    <Text style={[s.eyebrow,{color:"#426B99"}]}>{greeting.toLocaleUpperCase("tr-TR")}</Text>
    <Text accessibilityRole="header" style={[s.heroTitle,{color:"#08294F",fontSize:21,maxWidth:230}]}>{displayName}</Text>
    <Text style={[s.heroSub,{color:"#42617C",maxWidth:220}]}>Kliniğini tek ekrandan yönet, Dental AI araçlarına hızlıca eriş.</Text>
   </View>
   <Image source={{uri:DASHBOARD_ASSET+"welcome_tooth.webp"}} resizeMode="cover" style={{width:112,height:110,alignSelf:"center"}}/>
  </View>
  <View style={{flexDirection:"row",alignItems:"center",backgroundColor:"#FFFFFF",borderWidth:1,borderColor:"#DCE7F4",borderRadius:14,marginTop:8,paddingHorizontal:11,height:46}}>
   <Icon n="search"/>
   <TextInput accessibilityLabel="Ana sayfada hasta ara" style={{flex:1,marginLeft:10,color:"#10233F",fontSize:13}} placeholder="Hasta adı, soyadı veya hasta no..." placeholderTextColor="#7B8B9D" value={homeSearch} onChangeText={setHomeSearch} maxLength={100} autoCapitalize="none" autoCorrect={false} returnKeyType="search" onSubmitEditing={()=>nav.navigate("Patients",{screen:"PatientsList",params:{search:normalizePatientDirectorySearch(homeSearch)}})}/>
   <Pressable accessibilityRole="button" accessibilityLabel="Hastaları ara" onPress={()=>nav.navigate("Patients",{screen:"PatientsList",params:{search:normalizePatientDirectorySearch(homeSearch)}})}><Text style={{color:"#0878F9",fontWeight:"800"}}>Ara</Text></Pressable>
  </View>
  <View style={{gap:7,marginTop:10}}>
   <HomeFeature title="Klinik" description="Program, hastalar, diş şemaları ve sesli muayene." asset="patients_clinic.webp" tint="#EDF8F5" onPress={()=>nav.navigate("ClinicCategory",{showVoiceExam:["DOCTOR","ADMIN"].includes(String(user.role||"").toUpperCase())&&d?.voice_exam_enabled!==false})}/>
   <HomeFeature title="Sosyal Diş Hekimliği" description="Foto Fikir ve mesleki paylaşımlar için Dental Akış." asset="dental_flow.webp?v=20261109-1" tint="#F7F2F9" onPress={()=>nav.navigate("SocialCategory")}/>
   <HomeFeature title="Diş Yapay Zekâsı" description="Akademik AI ve Dental AI araçlarına eriş." asset="ai_xray.webp" tint="#EEF4FD" onPress={()=>nav.navigate("DentalAICategory")}/>
   <HomeFeature title="Uzmandan Destek Al" description="Vakanız için doğrulanmış bir uzmandan ikinci görüş alın." asset="expert_consult.webp" tint="#F3F6FC" onPress={()=>nav.navigate("ExpertDirectory")} photo/>
  </View>
  <View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",marginTop:12}}>
   <Text style={s.section}>{programTitle}</Text>
   <Pressable accessibilityRole="button" onPress={()=>nav.navigate("Program")}><Text style={{color:"#0878F9",fontWeight:"800"}}>Tümünü Gör ›</Text></Pressable>
  </View>
  {/* V76: kart artık eventId taşımaz — basınca Program EKLE editörü değil,
      doğrudan PROGRAMLAR listesi açılır (kullanıcı isteği); kayıt listeden seçilir. */}
  {programEvent?<Pressable accessibilityRole="button" accessibilityLabel={programEvent.title+" program kaydını listede gör"} onPress={()=>nav.navigate("Program",{openRequestId:Date.now()})} style={s.event} key={programEvent.id}>
   <View style={s.eventIcon}><Icon n="clock"/></View>
   <View style={{flex:1}}>
    <Text style={s.cardTitle}>{programEvent.title}</Text>
    <Text style={s.cardSub}>{programTime}</Text>
    {!!programDetail&&<Text style={s.cardSub}>{programDetail}</Text>}
   </View>
   <Icon n="chevron"/>
  </Pressable>:<View style={s.card}>
   <Text style={s.cardSub}>{hasProgramSnapshot?"Bugün için program bulunmuyor.":"Yaklaşan program bulunmuyor."}</Text>
   <Pressable accessibilityRole="button" onPress={()=>nav.navigate("Program")} style={{marginTop:12}}><Text style={{color:"#0878F9",fontWeight:"800"}}>Programa Ekle ›</Text></Pressable>
  </View>}
  {upcomingRows.map(row=><Pressable accessibilityRole="button" accessibilityLabel={row.title+" yaklaşan program kaydını aç"} key={row.key} onPress={()=>nav.navigate("Program")} style={s.event}>
   <View style={s.eventIcon}><Icon n="clock"/></View>
   <Text numberOfLines={1} style={[s.cardTitle,{flex:1}]}>{row.day} · {row.time} · {row.title}</Text>
   <Icon n="chevron"/>
  </Pressable>)}
  <View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between"}}>
   <Text style={s.section}>Son Hastalar</Text>
   <Pressable accessibilityRole="button" onPress={()=>nav.navigate("Patients")}><Text style={{color:"#0878F9",fontWeight:"800"}}>Tümünü Gör ›</Text></Pressable>
  </View>
  {(d?.recent_patients||[]).slice(0,3).map((p:Patient)=><PatientRow key={p.id} p={p} on={()=>nav.navigate("Patients",{screen:"PatientDetail",params:{id:p.id}})}/>)}
  {!(d?.recent_patients||[]).length&&<View style={s.card}>
   <Text style={s.cardSub}>Henüz hasta kaydı yok.</Text>
   <Pressable accessibilityRole="button" onPress={()=>nav.navigate("Patients",{screen:"NewPatient"})} style={{marginTop:12}}><Text style={{color:"#0878F9",fontWeight:"800"}}>Hasta Ekle ›</Text></Pressable>
  </View>}
  <View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between"}}>
   <Text style={s.section}>Son Analizler</Text>
   <Pressable accessibilityRole="button" onPress={()=>nav.navigate("AnalysisHistory")}><Text style={{color:"#0878F9",fontWeight:"800"}}>Tümünü Gör ›</Text></Pressable>
  </View>
  {(recentAnalyses.length?recentAnalyses:(d?.recent_analyses||[]).slice(0,3)).map(item=><Pressable accessibilityRole="button" accessibilityLabel={item.patient_name+" analiz sonucunu aç"} key={item.id} onPress={()=>nav.navigate("AnalysisResult",{id:item.id})} style={s.event}>
   <View style={s.eventIcon}><Text style={{fontSize:12,fontWeight:"900",color:C.navy}}>AI</Text></View>
   <View style={{flex:1}}>
    <Text style={s.cardTitle}>{item.patient_name||"Hasta"}</Text>
    <Text style={s.cardSub}>{item.tooth_number?"Diş "+item.tooth_number+" · ":""}{patientAnalysisHistoryStatus({status:item.status,is_voice_review:(item as any).is_voice_review})}</Text>
    <Text style={s.cardSub}>{new Date(item.created_at).toLocaleString("tr-TR")}</Text>
   </View>
   <Icon n="chevron"/>
  </Pressable>)}
  {!recentAnalyses.length&&!(d?.recent_analyses||[]).length&&<View style={s.card}>
   <Text style={s.cardSub}>Henüz klinik analiz yok.</Text>
   <Pressable accessibilityRole="button" onPress={()=>nav.navigate("AI")} style={{marginTop:12}}><Text style={{color:"#0878F9",fontWeight:"800"}}>Dental AI ile Analiz Başlat ›</Text></Pressable>
  </View>}
  <View style={[s.stats,{marginTop:12}]}><Stat v={d?.stats?.patient_count??"—"} l="Hasta"/><Stat v={d?.stats?.analysis_count??"—"} l="Analiz"/><Stat v={d?.stats?.upcoming_event_count??"—"} l="Yaklaşan"/></View>
  <View style={s.grid}>
   <Quick icon="search" title="Akademik AI" sub="Notlarından sor" onPress={()=>nav.navigate("Academic")}/>
   <Quick icon="calendar" title="Program" sub="Bugünkü plan" onPress={()=>nav.navigate("Program")}/>
   <Quick icon="clock" title="Analiz geçmişi" sub="Eski analizlerin" onPress={()=>nav.navigate("AnalysisHistory")}/>
   <Quick icon="clock" title="Bildirimler" sub="Canlı gelişmeler" onPress={()=>nav.navigate("Notifications")}/>
   <Quick icon="messages" title="Destek Talepleri" sub="Yardım ve destek" onPress={()=>nav.navigate("SupportRequests")}/>
  </View>
  <Text style={{fontSize:11,color:"#65778D",lineHeight:17,marginTop:20,textAlign:"center"}}>ⓘ Dental AI, araştırma ve prototip aşamasındadır. Klinik tanı veya tedavi amacıyla kullanılmamalıdır.</Text>
 </ScrollView>
 {menuOpen&&<View style={{position:"absolute",left:0,right:0,top:0,bottom:0,backgroundColor:"rgba(7,27,53,.6)",justifyContent:"flex-end",zIndex:1000}}>
  <Pressable accessibilityRole="button" accessibilityLabel="Menüyü kapat" onPress={()=>setMenuOpen(false)} style={{flex:1}}/>
  <View style={{backgroundColor:"#FFFFFF",borderTopLeftRadius:18,borderTopRightRadius:18,paddingHorizontal:16,paddingTop:14,paddingBottom:26}}>
   <Text style={{fontSize:18,fontWeight:"800",color:C.navy,marginBottom:4}}>Tüm menü</Text>
   {menuItems.map(([label,action])=><Pressable key={label} accessibilityRole="button" onPress={()=>{setMenuOpen(false);action()}} style={{paddingVertical:12,borderBottomWidth:1,borderBottomColor:"#EEF2F7"}}><Text style={{color:"#10233F",fontWeight:"700"}}>{label}</Text></Pressable>)}
   <Pressable accessibilityRole="button" onPress={()=>setMenuOpen(false)} style={{paddingVertical:12}}><Text style={{color:C.muted,fontWeight:"800"}}>Kapat</Text></Pressable>
  </View>
 </View>}
 {infoDoc&&<View style={{position:"absolute",left:0,right:0,top:0,bottom:0,backgroundColor:"rgba(7,27,53,.6)",justifyContent:"flex-end",zIndex:1001}}>
  <Pressable accessibilityRole="button" accessibilityLabel="Sayfayı kapat" onPress={()=>setInfoDoc(null)} style={{flex:1}}/>
  <View style={{backgroundColor:"#FFFFFF",borderTopLeftRadius:18,borderTopRightRadius:18,maxHeight:"82%"}}>
   <View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",paddingHorizontal:16,paddingTop:14,paddingBottom:6}}>
    <Text style={{fontSize:18,fontWeight:"800",color:C.navy,flex:1,marginRight:8}}>{infoDoc.title}</Text>
    <Pressable accessibilityRole="button" accessibilityLabel="Kapat" onPress={()=>setInfoDoc(null)} style={{width:36,height:36,alignItems:"center",justifyContent:"center"}}><Text style={{fontSize:24,color:C.muted}}>×</Text></Pressable>
   </View>
   <ScrollView style={{paddingHorizontal:16,paddingBottom:26}}>
    <Text style={{color:"#52657B",fontSize:13,lineHeight:19,marginBottom:10}}>{infoDoc.intro}</Text>
    {infoDoc.sections.map(sec=><View key={sec.heading} style={{marginBottom:12}}>
     <Text style={{fontSize:15,fontWeight:"800",color:"#10233F",marginBottom:5}}>{sec.heading}</Text>
     {sec.paragraphs.map((paragraph,index)=><Text key={index} style={{color:"#10233F",fontSize:13,lineHeight:19,marginBottom:6}}>{paragraph}</Text>)}
    </View>)}
    {infoDoc.footnote&&<Text style={{color:"#52657B",fontSize:12,lineHeight:18}}>{infoDoc.footnote}</Text>}
   </ScrollView>
  </View>
 </View>}
 </View>
}
function NewPatient({token,onCreated}:{token:string;onCreated:(p:Patient)=>void}){return <NativeNewPatient token={token} onCreated={onCreated}/>;}

function Patients({token,route,chartMode=false}:{token:string;route?:any;chartMode?:boolean}){
 const nav:any=useNavigation(),[q,setQ]=useState(""),[search,setSearch]=useState("");
 const{lastEvent}=useRealtime();
 const applySearch=useCallback(()=>{
  const normalized=normalizePatientDirectorySearch(q);
  setQ(normalized);
  setSearch(normalized);
 },[q]);
 // Match the web directory's live filtering while debouncing network-backed
 // pagination so a long patient register does not trigger a request per key.
 useEffect(()=>{
  const normalized=normalizePatientDirectorySearch(q);
  if(normalized===search)return;
  const timer=setTimeout(()=>setSearch(normalized),PATIENT_DIRECTORY_SEARCH_DEBOUNCE_MS);
  return()=>clearTimeout(timer);
 },[q,search]);
 useEffect(()=>{
  const next=route?.params?.search;
  if(typeof next==="string"){
   const normalized=normalizePatientDirectorySearch(next);
   setQ(normalized);
   setSearch(normalized);
  }
 },[route?.params?.search]);
 const pages=usePagedRecords<Patient>(token+":"+search,async offset=>{
  const r=await getPatients(token,search,offset||0),next=(offset||0)+r.items.length;
  return {items:r.items,next_before:next<r.total?next:null};
 },false,true,"offset");
 useEffect(()=>{
  if(!["PATIENT_CREATED","PATIENT_UPDATED","PATIENT_DELETED"].includes(String(lastEvent?.event_type||lastEvent?.type)))return;
  const timer=setTimeout(()=>void pages.refresh(),150);
  return()=>clearTimeout(timer);
 },[lastEvent,pages.refresh]);
 const emptyMessage=pages.busy?"Yükleniyor…":pages.error?"Hasta listesi alınamadı.":search?"Eşleşen hasta bulunamadı.":chartMode?"Henüz diş şeması için hasta kaydı bulunmuyor.":"Henüz kayıtlı hasta bulunmuyor.";
 return <View style={s.page}>
  <View style={{padding:18}}>
   <Header title={chartMode?"Diş Şeması İçin Hasta Seç":"Hastalar"} sub={chartMode?"Hastanızı seçerek mevcut diş şemasına doğrudan ulaşın.":pages.items.length+" hasta yüklendi"} action={chartMode?undefined:<Pressable accessibilityRole="button" accessibilityLabel="Yeni hasta" style={s.add} onPress={()=>nav.navigate("NewPatient")}><Icon n="plus" a/></Pressable>}/>
   <View style={s.search}>
    <Icon n="search"/>
    <TextInput accessibilityLabel={chartMode?"Diş şeması için hasta ara":"Hasta ara: ad, soyad, hasta no, telefon veya TC"} style={s.searchInput}
     placeholder="Ad, soyad, hasta no, telefon veya TC ile ara…" value={q} onChangeText={setQ}
     maxLength={100} autoCapitalize="none" autoCorrect={false} returnKeyType="search" onSubmitEditing={applySearch}/>
    <Pressable accessibilityRole="button" accessibilityLabel="Hasta aramasını uygula" onPress={applySearch}><Text style={s.secondaryText}>Ara</Text></Pressable>
   </View>
  </View>
  <FlatList data={pages.items} keyExtractor={p=>String(p.id)} contentContainerStyle={{padding:18,paddingTop:0}}
   keyboardShouldPersistTaps="handled"
   renderItem={({item})=>chartMode
    ?<Pressable accessibilityRole="button" accessibilityLabel={`${item.first_name||"Hasta"} ${item.last_name||""}, diş şemasını aç`} style={s.patient} onPress={()=>nav.navigate("ToothChart",{id:item.id})}>
      <View style={s.avatar}><Text style={s.avatarT}>{((item.first_name?.[0]||"")+(item.last_name?.[0]||"")).toUpperCase()||"H"}</Text></View>
      <View style={{flex:1,minWidth:0}}><Text style={s.pName}>{item.first_name||"İsimsiz"} {item.last_name||"Hasta"}</Text><Text style={s.cardSub}>Hasta No: {item.anonymous_id||"-"} · {patientDirectoryAgeLabel(item.age)}</Text></View>
      <Text style={{fontSize:11,fontWeight:"800",color:"#0878F9"}}>Şemayı Aç ›</Text>
     </Pressable>
    :<PatientRow p={item} on={()=>nav.navigate("PatientDetail",{id:item.id})}/>}
   refreshing={pages.busy} onRefresh={pages.refresh}
   onEndReached={()=>{if(pages.hasMore&&!pages.busy)void pages.loadMore();}} onEndReachedThreshold={0.4}
   ListEmptyComponent={<View style={{alignItems:"center",paddingVertical:22}}>
    <Text style={s.cardSub}>{emptyMessage}</Text>
    {!!search&&!pages.busy&&!pages.error&&<Pressable accessibilityRole="button" onPress={()=>{setQ("");setSearch("");}} style={{marginTop:10}}><Text style={s.secondaryText}>Aramayı temizle</Text></Pressable>}
    {pages.error&&<Pressable accessibilityRole="button" onPress={()=>void pages.refresh()} style={{marginTop:10}}><Text style={s.secondaryText}>Tekrar dene</Text></Pressable>}
   </View>}
   ListFooterComponent={<View style={{paddingVertical:12,alignItems:"center"}}>
    {pages.error&&<Text style={s.err}>{pages.error}</Text>}
    {pages.busy&&pages.items.length>0&&<ActivityIndicator size="small" color={C.navy}/>}
    {pages.hasMore&&!pages.busy&&<Pressable accessibilityRole="button" style={s.secondary} onPress={()=>void pages.loadMore()}><Text style={s.secondaryText}>Daha fazla hasta</Text></Pressable>}
   </View>}
  />
 </View>;
}
function PatientDetailScreen({token,userId,route,navigation}:{token:string;userId:number;route:any;navigation:any}){
 const id=route.params.id;
 const profileRenderKey=useSessionRenderKey(`${token}:${userId}:${id}`);
 // V72-B: Hızlı işlemler doğrudan navigation.navigate ile açılır. NAVIGATE eylemi hedefi
 // kendi yığınında bulamayınca üst navigatörlere köpürür (useOnAction) — Home'daki
 // nav.navigate("Program") ve NativeProgram'daki navigate("AppTabs",{screen:...}) ile
 // aynı çalışan yol. V70-6'nın 3 getParent zinciri ise root Stack'in üstünde konteyner
 // seviyesine ulaşır; NavigationContainer orada parent sağlamadığı için getParent()
 // undefined döner ve root()?.navigate sessizce hiçbir şey yapmaz — Randevu / AI Analizi
 // (ve Uzmana Danış / analiz sonuç bağlantıları) bu yüzden ölüydü.
 return <NativePatientProfile key={profileRenderKey} token={token} userId={userId} patientId={id} actions={{chart:()=>navigation.navigate("ToothChart",{id}),analysis:()=>navigation.navigate("DentalAIEntry",{patientId:id}),appointment:()=>navigation.navigate("Program",{patientId:id}),expert:()=>navigation.navigate("ExpertDirectory",{patientId:id}),support:()=>navigation.navigate("SupportRequests"),analysisResult:analysisId=>navigation.navigate("AnalysisResult",{id:analysisId}),deleted:()=>navigation.goBack()}}/>;
}

function AI({token,userId,patientId}:{token:string;userId:number;patientId?:number}){return <ScrollView style={s.page} contentContainerStyle={s.content}><Header title="Dental AI" sub="Görüntü analizi"/><NativeDentalAI key={patientId||"new-analysis"} token={token} userId={userId} initialPatientId={patientId}/></ScrollView>}
function Program({token,userId,route}:{token:string;userId:number;route?:any}){const eventId=Number.isSafeInteger(route?.params?.eventId)&&route.params.eventId>0?route.params.eventId:undefined;const openRequestId=Number.isSafeInteger(route?.params?.openRequestId)?route.params.openRequestId:0;const programRenderKey=useSessionRenderKey(`${token}:${userId}:${openRequestId}`);return <NativeProgram key={programRenderKey} token={token} userId={userId} initialEventId={eventId}/>;}

function Profile({user,signOut,token,onUserChanged}:{user:User;signOut:()=>void;token:string;onUserChanged:(user:User)=>void}){const nav:any=useNavigation();const accountRenderKey=useSessionRenderKey(`${token}:${user.id}`);return <NativeAccount key={accountRenderKey} token={token} user={user} onChanged={onUserChanged} signOut={signOut} onMessages={()=>nav.navigate("Consultations")} onNotifications={()=>nav.navigate("Notifications")} onExperts={()=>nav.navigate("ExpertDirectory")} onAcademic={()=>nav.navigate("Academic")} onHistory={()=>nav.navigate("AnalysisHistory")} onPublicProfile={()=>nav.navigate("ExpertProfile",{id:user.id,name:user.display_name})} onExpertProfile={id=>nav.navigate("ExpertProfile",{id})} onClinics={()=>nav.navigate("ClinicMyClinics")} onSavedPosts={()=>nav.navigate("SavedPosts")}/>}

const Tabs=createBottomTabNavigator(),Stack=createNativeStackNavigator();
// initialRouteName lets category entry points (PatientsEntry) start the nested
// patient navigator at the requested screen (ToothChartBrowser) instead of always
// opening the patient list; the tab's own stack keeps the default start screen.
function PatientStack({token,userId,initialRouteName}:{token:string;userId:number;initialRouteName?:string}){return <Stack.Navigator initialRouteName={initialRouteName} screenOptions={{headerTintColor:C.navy,headerShadowVisible:false,headerTitleStyle:{fontWeight:"800"}}}><Stack.Screen name="PatientsList" options={{title:"Hastalar",headerShown:false}}>{(p:any)=> <Patients token={token} route={p.route}/>}</Stack.Screen><Stack.Screen name="ToothChartBrowser" options={{title:"Diş Şeması"}}>{(p:any)=><Patients token={token} route={p.route} chartMode/>}</Stack.Screen><Stack.Screen name="PatientDetail" options={{title:"Hasta"}}>{(p:any)=><PatientDetailScreen {...p} token={token} userId={userId}/>}</Stack.Screen><Stack.Screen name="ToothChart" options={{title:"Diş Şeması"}}>{(p:any)=><View style={[s.page,{padding:0}]}><NativeToothChart token={token} userId={userId} patientId={p.route.params.id}/></View>}</Stack.Screen><Stack.Screen name="NewPatient" options={{title:"Yeni Hasta"}}>{({navigation}:any)=><NewPatient token={token} onCreated={(p)=>{navigation.replace("PatientDetail",{id:p.id})}}/>}</Stack.Screen></Stack.Navigator>}
function MessagesTabScreen({token,userId,navigation,onClear,onFocusRef}:{token:string;userId:number;navigation:any;onClear:()=>void;onFocusRef:{current:boolean}}){
 const focused=useIsFocused();
 useEffect(()=>{onFocusRef.current=focused;if(focused)onClear()},[focused,onClear,onFocusRef]);
 // Consultations düğümü burada kurulur: kimlik (token+userId) değişmeden
 // danışmanlık girişine aktarılır; sekme içi KlinikArkadaşım filtresi
 // ClinicMessagesSwitch'te aynı kimlikle çalışır.
 return <ClinicMessagesSwitch token={token} navigation={navigation} consultations={<Consultations token={token} userId={userId} navigation={navigation}/>}/>;
}
function TabShell({token,user,signOut,onUserChanged}:{token:string;user:User;signOut:()=>void;onUserChanged:(user:User)=>void}){
 // Web paintMessageBadge parity: a red count on the Mesajlar tab that grows with
 // incoming consultation messages and clears when the tab is opened.
 const[msgUnread,setMsgUnread]=useState(0);
 const messagesFocused=useRef(false);
 const{lastEvent}=useRealtime();
 // Danışmanlık ve KlinikArkadaşım okunmamışları tek rozette birleşir; her iki
 // sayaç da yetkili endpointlerden toplanır (web paintMessageBadge paritesi).
 useEffect(()=>{let live=true;Promise.all([getMessagesUnreadCount(token).catch(()=>({count:0})),getProfessionalUnreadCount(token).catch(()=>({count:0}))]).then(([a,b])=>{if(live)setMsgUnread((Number(a.count)||0)+(Number(b.count)||0))});return()=>{live=false}},[token]);
 useEffect(()=>{
  if(!lastEvent)return;
  const type=String(lastEvent.event_type||lastEvent.type||"");
  // Web parity (base.html): only incoming, non-replay MESSAGE_CREATED bumps the badge.
  if(type==="MESSAGE_CREATED"&&Number(lastEvent.payload?.case_id||0)>0&&lastEvent.payload?.is_outgoing===false&&!lastEvent.replay&&!messagesFocused.current)setMsgUnread(value=>Math.min(99,value+1));
  // KlinikArkadaşım mesajları aynı rozeti büyütür (ayrı sekme sayfası: KlinikArkadaşım filtresi).
  if(type==="CLINIC_MESSAGE_CREATED"&&!lastEvent.replay&&!messagesFocused.current)setMsgUnread(value=>Math.min(99,value+1));
 },[lastEvent]);
 useEffect(()=>{
  if(!lastEvent||String(lastEvent.event_type||lastEvent.type)!=="CASE_READ")return;
  // CASE_READ: re-seed from the authoritative unread-count endpoints. The
  // consultation seed replaces the badge, the professional seed is added on
  // top, so the combined total always equals authoritative counts.
  let live=true;getMessagesUnreadCount(token).then(r=>{if(live)setMsgUnread(Math.min(99,Number(r.count)||0))}).then(()=>getProfessionalUnreadCount(token)).then(r=>{if(live)setMsgUnread(value=>Math.min(99,value+(Number(r.count)||0)))}).catch(()=>{});
  return()=>{live=false};
 },[lastEvent,token]);
 return <Tabs.Navigator screenOptions={{headerShown:false,tabBarActiveTintColor:C.navy,tabBarInactiveTintColor:C.muted,tabBarHideOnKeyboard:true,tabBarStyle:{paddingTop:7,borderTopColor:C.line},tabBarLabelStyle:{fontSize:11,fontWeight:"700"}}}>
 <Tabs.Screen name="Home" options={{tabBarLabel:"Ana Sayfa",tabBarIcon:({focused})=><Icon n="home" a={focused}/>}}>{()=> <Home token={token} user={user}/>}</Tabs.Screen>
 <Tabs.Screen name="Patients" options={{tabBarLabel:"Hastalar",tabBarIcon:({focused})=><Icon n="patients" a={focused}/>}}>{()=> <PatientStack token={token} userId={user.id}/>}</Tabs.Screen>
 <Tabs.Screen name="AI" options={{tabBarLabel:"AI Analiz",tabBarIcon:({focused})=><Icon n="ai" a={focused}/>}}>{({route}:any)=> <AI token={token} userId={user.id} patientId={route.params?.patientId}/>}</Tabs.Screen>
 <Tabs.Screen name="Messages" options={{tabBarLabel:"Mesajlar",tabBarAccessibilityLabel:"Mesajlar",tabBarBadge:msgUnread>0?(msgUnread>99?"99+":msgUnread):undefined,tabBarBadgeStyle:{backgroundColor:"#D92D20",color:"white",fontSize:10},tabBarIcon:({focused})=><Icon n="messages" a={focused}/>}}>{({navigation})=><MessagesTabScreen token={token} userId={user.id} navigation={navigation} onClear={()=>setMsgUnread(0)} onFocusRef={messagesFocused}/>}</Tabs.Screen>
 <Tabs.Screen name="Profile" options={{tabBarLabel:"Profil",tabBarIcon:({focused})=><Icon n="profile" a={focused}/>}}>{()=> <Profile user={user} token={token} signOut={signOut} onUserChanged={onUserChanged}/>}</Tabs.Screen>
 </Tabs.Navigator>}
function Main({token,user,signOut,onUserChanged}:{token:string;user:User;signOut:()=>void;onUserChanged:(user:User)=>void}){useEffect(()=>{Linking.getInitialURL().then(url=>{if(url)openAcademicLink(url)}).catch(()=>{});const subscription=Linking.addEventListener("url",({url})=>openAcademicLink(url));return()=>subscription.remove()},[]);return <RealtimeProvider token={token} userId={user.id}><NavigationContainer ref={notificationNavigationRef} onReady={()=>{flushPendingNativeNotificationRoute();flushPendingAcademicRoute()}}><Stack.Navigator screenOptions={{headerTintColor:C.navy,headerShadowVisible:false,headerTitleStyle:{fontWeight:"800"}}}><Stack.Screen name="AppTabs" options={{headerShown:false}}>{()=> <TabShell token={token} user={user} signOut={signOut} onUserChanged={onUserChanged}/>}</Stack.Screen>
<Stack.Screen name="ClinicCategory" options={{title:"Klinik",headerShown:false}}>{({route}:any)=><CategoryLanding title="Klinik" introIcon="building" showVoiceExam={route.params?.showVoiceExam!==false} items={[
 {title:"Program",description:"Günlük planınızı ve yaklaşan etkinliklerinizi yönetin.",icon:"calendar",tint:"#CDE7FE",target:"Program"},
 {title:"Hastalar",description:"Hasta kayıtlarına ve hasta profillerine ulaşın.",icon:"people",tint:"#C7F3F3",target:"Patients"},
 {title:"Diş Şemaları",description:"Hasta seçerek mevcut diş şeması ve tedavi kayıtlarını açın.",icon:"tooth",tint:"#C7E4FE",target:"ToothChart"},
 {title:"Sesli Muayene",description:"Mevcut sesli muayene akışını başlatın.",icon:"mic",tint:"#C0F1F2",target:"VoiceExam"}
 ]}/>}</Stack.Screen>
<Stack.Screen name="SocialCategory" options={{title:"Sosyal Diş Hekimliği",headerShown:false}}>{()=><CategoryLanding title="Sosyal Diş Hekimliği" introIcon="community" items={[
 {title:"KlinikArkadaşım",description:"İş ilanları, ortaklık fırsatları ve mesleki ağ.",icon:"briefcase",tint:"#CDE7FE",target:"ClinicFriendHome"},
 {title:"Foto Fikir",description:"Mevcut içerik stüdyosunu açın.",icon:"camera",tint:"#C7F3F3",target:"FotoFikir"},
 {title:"Instagram Profili",description:"Bio, öne çıkanlar ve 9 gönderilik hesap planı üretin.",icon:"instagram",tint:"#C7E4FE",target:"InstagramProfile"},
 {title:"Dental Akış",description:"Mesleki paylaşımları ve uzman topluluğunu keşfedin.",icon:"feed",tint:"#C0F1F2",target:"DentalFlow"}
 ]}/>}</Stack.Screen>
<Stack.Screen name="DentalAICategory" options={{title:"Diş Yapay Zekâsı",headerShown:false}}>{()=><CategoryLanding title="Diş Yapay Zekâsı" introIcon="spark" items={[
 {title:"Akademik AI",description:"Akademik çalışma alanınızı açın.",icon:"gradcap",tint:"#CDE7FE",target:"Academic"},
 {title:"Dental AI",description:"Mevcut klinik görüntü analiz ekranını açın.",icon:"bot",tint:"#C7F3F3",target:"AI"},
 {title:"Web Sitem",description:"Kendi klinik veya kişisel sitenizi oluşturun ve yönetin.",icon:"globe",tint:"#C7E4FE",target:"WebSitem"}
 ]}/>}</Stack.Screen>
<Stack.Screen name="PatientsEntry" options={{headerShown:false}}>{({route}:any)=><PatientStack key={route.params?.screen||"patients"} token={token} userId={user.id} initialRouteName={route.params?.screen}/>}</Stack.Screen>
<Stack.Screen name="DentalAIEntry" options={{title:"Dental AI"}}>{({route}:any)=><AI token={token} userId={user.id} patientId={route.params?.patientId}/>}</Stack.Screen>
<Stack.Screen name="InstagramProfile" options={{title:"Instagram Profili"}}>{()=> <SessionScope scope={`${token}:${user.id}:instagram`}>{renderKey=><NativeInstagramProfile key={renderKey} token={token} userId={user.id}/>}</SessionScope>}</Stack.Screen>
<Stack.Screen name="DentalFlow" options={{title:"Dental Akış"}}>{({navigation})=><DentalFlow token={token} user={user} navigation={navigation}/>}</Stack.Screen><Stack.Screen name="SocialAdmin" options={{title:"Dental Akış Moderasyonu"}}>{()=> <SessionScope scope={`${token}:${user.id}:social-admin`}>{renderKey=><NativeSocialAdmin key={renderKey} token={token} user={user}/>}</SessionScope>}</Stack.Screen><Stack.Screen name="ExpertProfile" options={{title:"Uzman Profili"}}>{({route,navigation}:any)=><SessionScope scope={`${token}:${user.id}:expert:${route.params.id}`}>{renderKey=><NativeExpertProfile key={renderKey} token={token} user={user} navigation={navigation} expertId={route.params.id} patientId={route.params.patientId} focusPostId={route.params?.postId} focusComments={route.params?.openComments!==false}/>}</SessionScope>}</Stack.Screen><Stack.Screen name="ExpertManagement" options={{title:"Uzman Profilimi Yönet"}}>{({navigation}:any)=><SessionScope scope={`${token}:${user.id}:expert-management`}>{renderKey=><ScrollView style={s.page} contentContainerStyle={{padding:16,paddingBottom:40}}><NativeProfessional key={renderKey} token={token} mode="expert" onChanged={()=>{void getMe(token).then(result=>onUserChanged(result.user)).catch(()=>Alert.alert("Profil yenilenemedi","Bilgiler kaydedildi; güncel hesap bilgileri için profilinizi yeniden açın."))}} onPublicProfile={()=>navigation.navigate("ExpertProfile",{id:user.id})} onSavedPosts={()=>navigation.navigate("SavedPosts")}/></ScrollView>}</SessionScope>}</Stack.Screen><Stack.Screen name="AnalysisResult" options={{title:"Analiz Sonucu"}}>{({route}:any)=><ScrollView style={s.page} contentContainerStyle={{padding:18}}><NativeDentalAI token={token} userId={user.id} initialAnalysisId={route.params.id}/></ScrollView>}</Stack.Screen><Stack.Screen name="Program" options={{title:"Programım"}}>{({route,navigation}:any)=>route.params?.patientId?<SessionScope scope={`${token}:${user.id}:patient-appointment:${route.params.patientId}`}>{renderKey=><NativePatientAppointment key={renderKey} token={token} userId={user.id} patientId={route.params.patientId} onSaved={()=>navigation.goBack()}/>}</SessionScope>:<Program token={token} userId={user.id} route={route}/>}</Stack.Screen><Stack.Screen name="Notifications" options={{title:"Bildirimler"}}>{({route}:any)=> <Notifications token={token} initialNoticeId={route.params?.noticeId}/>}</Stack.Screen><Stack.Screen name="SupportRequests" options={{title:"Destek Taleplerim"}}>{({route}:any)=> <NativeSupportRequests token={token} userId={user.id} initialTicketId={route.params?.ticketId}/>}</Stack.Screen><Stack.Screen name="WebSitem" options={{title:"Web Sitem"}}>{()=> <SessionScope scope={`${token}:${user.id}:web-sitem`}>{renderKey=><NativeWebSitem key={renderKey} token={token}/>}</SessionScope>}</Stack.Screen><Stack.Screen name="SavedPosts" options={{title:"Kaydedilenler"}}>{({navigation}:any)=> <SessionScope scope={`${token}:${user.id}:saved-posts`}>{renderKey=><SavedPosts key={renderKey} token={token} user={user} navigation={navigation}/>}</SessionScope>}</Stack.Screen><Stack.Screen name="AnalysisHistory" options={{title:"Analiz Geçmişi"}}>{()=> <AnalysisHistory token={token}/>}</Stack.Screen><Stack.Screen name="Academic" options={{headerShown:false}}>{({navigation,route}:any)=> <SessionScope scope={`${token}:${user.id}:academic`}>{renderKey=><NativeAcademic key={renderKey} token={token} userId={user.id} initialCourseId={route?.params?.courseId} onExit={()=>navigation.goBack()}/>}</SessionScope>}</Stack.Screen><Stack.Screen name="FotoFikir" options={{title:"Foto Fikir — İçerik stüdyosu"}}>{({navigation}:any)=> <SessionScope scope={`${token}:${user.id}:foto-fikir`}>{renderKey=><NativeFotoFikir key={renderKey} token={token} onInstagram={()=>navigation.navigate("InstagramProfile")}/>}</SessionScope>}</Stack.Screen><Stack.Screen name="VoiceExam" options={{title:"Sesli Muayene"}}>{({route}:any)=> <VoiceExamEntry token={token} userId={user.id} initialPatientId={route.params?.patientId}/>}</Stack.Screen><Stack.Screen name="ExpertDirectory" options={{title:"Uzmandan Destek Al"}}>{(p:any)=><ExpertDirectory token={token} navigation={p.navigation} patientId={p.route.params?.patientId}/>}</Stack.Screen><Stack.Screen name="NewConsultation" options={{title:"Yeni Danışmanlık"}}>{(p:any)=><NewConsultation key={user.id+":"+(p.route.params?.expert?.user_id||0)+":"+(p.route.params?.patientId||0)} token={token} userId={user.id} route={p.route} navigation={p.navigation}/>}</Stack.Screen><Stack.Screen name="Consultations" options={{title:"Danışmanlıklar"}}>{(p:any)=><Consultations token={token} userId={user.id} navigation={p.navigation}/>}</Stack.Screen><Stack.Screen name="ConsultationChat" options={{headerShown:false}}>{(p:any)=><ConsultationChat token={token} route={p.route} userId={user.id}/>}</Stack.Screen><Stack.Screen name="MediaGallery" options={{title:"Hasta Medyası"}}>{(p:any)=>{const patientId=resolvePatientMediaRouteId(p.route.params?.patientId);return patientId===null?<View style={{flex:1,justifyContent:"center",padding:24}}><Text style={{color:C.red}}>Geçersiz hasta kimliği.</Text></View>:<SessionScope scope={`${token}:${user.id}:media:${patientId}`}>{renderKey=><NativePatientMedia key={renderKey} token={token} userId={user.id} patientId={patientId} onAnalysis={id=>p.navigation.navigate("AnalysisResult",{id})}/>}</SessionScope>}}</Stack.Screen>
<Stack.Screen name="ClinicFriendHome" options={{title:"KlinikArkadaşım"}}>{(p:any)=><ClinicFriendHome token={token} user={user} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicJobListings" options={{title:"İş İlanları"}}>{(p:any)=><ClinicJobListings token={token} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicListingDetail" options={{title:"İlan Detayı"}}>{(p:any)=><ClinicListingDetail token={token} user={user} route={p.route} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicListingCreate" options={{title:"İş İlanı Oluştur"}}>{(p:any)=><ClinicListingCreate token={token} user={user} route={p.route} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicMyListings" options={{title:"İlanlarım"}}>{(p:any)=><ClinicMyListings token={token} user={user} route={p.route} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicPartnerships" options={{title:"İş Ortağını Bul"}}>{(p:any)=><ClinicPartnerships token={token} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicPartnershipProfile" options={{title:"Profil"}}>{(p:any)=><ClinicPartnershipProfileScreen token={token} route={p.route} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicOfferCompose" options={{title:"Teklif Gönder"}}>{(p:any)=><ClinicOfferCompose token={token} route={p.route} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicOffers" options={{title:"Tekliflerim"}}>{(p:any)=><ClinicOffers token={token} route={p.route}/>}</Stack.Screen>
<Stack.Screen name="ClinicMyClinics" options={{title:"Klinik Bilgilerim"}}>{(p:any)=><ClinicMyClinics token={token} user={user} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicPartnershipEditor" options={{title:"İş Ortağı İlanı Ver"}}>{(p:any)=><ClinicPartnershipEditor token={token} user={user} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicChatList" options={{title:"KlinikArkadaşım Mesajları"}}>{(p:any)=><ClinicChatList token={token} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicChat" options={{title:"Konuşma"}}>{(p:any)=><ClinicChat token={token} user={user} route={p.route} navigation={p.navigation}/>}</Stack.Screen>
<Stack.Screen name="ClinicChatCompose" options={{title:"Yeni Mesaj"}}>{(p:any)=><ClinicChatCompose token={token} route={p.route} navigation={p.navigation}/>}</Stack.Screen></Stack.Navigator><NotificationPermissionIntro token={token} userId={user.id}/></NavigationContainer></RealtimeProvider>}
function NotificationPermissionIntro({token,userId}:{token:string;userId:number}){
 const [visible,setVisible]=useState(false),[working,setWorking]=useState(false);
 useEffect(()=>{let mounted=true;void(async()=>{try{const flag=await SecureStore.getItemAsync("dai.notification.intro."+userId);if(mounted&&!flag)setVisible(true)}catch{}})();return()=>{mounted=false}},[userId]);
 // Kullanıcı isteği: uygulama açılır açılır açılmaz işletim sistemi bildirim izni bir kez istenir.
 // requestNativePushPermissionOnEntry kendi kalıcı bayrağını tutar; modal bilgilendirmeye devam eder.
 useEffect(()=>{const timer=setTimeout(()=>{void requestNativePushPermissionOnEntry(token,userId)},800);return()=>clearTimeout(timer)},[token,userId]);
 async function finish(){
  if(working)return;setWorking(true);
  try{await SecureStore.setItemAsync("dai.notification.intro."+userId,"seen");setVisible(false)}
  catch{Alert.alert("Bildirim tercihi","Bilgilendirme kapatılamadı. Daha sonra tekrar deneyebilirsin.")}
  finally{setWorking(false)}
 }
 if(!visible)return null;
 return <View style={{position:"absolute",top:0,bottom:0,left:0,right:0,backgroundColor:"rgba(7,27,53,.72)",justifyContent:"center",padding:24,zIndex:1000}}>
 <View style={{backgroundColor:"#FFF",borderRadius:24,padding:24}}>
 <Text style={{fontSize:35,textAlign:"center"}}>🔔</Text>
 <Text style={{fontSize:21,fontWeight:"900",color:C.navy,textAlign:"center",marginTop:12}}>Dental AI bildirimleri</Text>
 <Text style={{color:C.muted,lineHeight:22,textAlign:"center",marginTop:12}}>Uygulamaya ilk girişte işletim sistemi bildirim izni bir kez sorulur. Bu ekrandan sonra Profil {'>'} Cihaz Bildirimleri bölümünden cihaz kaydını açıp kapatabilirsiniz.</Text>
 <Text style={{color:C.muted,fontSize:12,lineHeight:18,marginTop:12}}>Kilit ekranında hasta adı veya klinik ayrıntı gösterilmez; yalnızca genel Dental AI bildirimi görünür.</Text>
 <Pressable accessibilityRole="button" disabled={working} style={[s.primary,{marginTop:20}]} onPress={()=>void finish()}><Text style={s.primaryText}>Anladım</Text></Pressable>
 </View></View>;
}
function AppContent(){
 const[session,setSession]=useState<{token:string;user:User}|null>(null),[boot,setBoot]=useState(true),[bootError,setBootError]=useState("");
 useSessionHealth(session?.token);
 useEffect(()=>{
  if(!session)return;
  return subscribeToNativePushResponses(navigateNativePushTarget);
 },[session?.token,session?.user.id]);
 useEffect(()=>{
  if(!session)return;
  let active=true;
  const token=session.token,userId=session.user.id;
  const refresh=()=>{if(active)void refreshNativePushRegistration(token,userId).catch(()=>{});};
  const reconcile=async()=>{
   try{await claimNativePushDeviceForSession(token,userId);}catch{}
   if(active)refresh();
  };
  void reconcile();
  const listener=AppState.addEventListener("change",state=>{if(state==="active")refresh()});
  return()=>{active=false;listener.remove()};
 },[session?.token,session?.user.id]);
 const restore=useCallback(async()=>{
  setBoot(true);setBootError("");
  try{setSession(await restoreStoredSession(SecureStore,getMe))}
  catch{setBootError("Oturum kontrol edilemedi. Bağlantınızı kontrol edip tekrar deneyin.")}
  finally{setBoot(false)}
 },[]);
 useEffect(()=>{void restore()},[restore]);
 useEffect(()=>{if(!session)return;let active=true;const token=session.token,userId=session.user.id;const stop=subscribeSessionExpiry(token,()=>{void unregisterNativePushForLogout(token,userId).catch(()=>{});pendingNativeNotificationRoute=null;setBoot(true);void SecureStore.deleteItemAsync("dentalai_token").catch(()=>{}).finally(()=>{if(active){setSession(current=>current?.token===token?null:current);setBoot(false)}})});return()=>{active=false;stop()}},[session?.token,session?.user.id]);
 async function finishSignOut(){
  pendingNativeNotificationRoute=null;
  if(session){try{await logout(session.token)}catch{}}
  await SecureStore.deleteItemAsync("dentalai_token");setSession(null);
 }
 async function signOut(){
  if(session){
   try{await unregisterNativePushForLogout(session.token,session.user.id);}
   catch{
    Alert.alert("Cihaz bildirimi kaldırılamadı","Sunucuya ulaşılamadığı için bu cihazın bildirim kaydı doğrulanamadı. Yine de çıkış yaparsanız genel bildirimler bir süre daha gelebilir; klinik içerik gönderilmez.",[
     {text:"Vazgeç",style:"cancel"},
     {text:"Yine de çıkış yap",style:"destructive",onPress:()=>void finishSignOut()}
    ]);
    return;
   }
  }
  await finishSignOut();
 }
 if(boot)return <Splash/>;
 if(bootError)return <View style={s.splash}><Logo/><Text style={s.err}>{bootError}</Text><Pressable style={s.primary} onPress={()=>void restore()}><Text style={s.primaryText}>Tekrar Dene</Text></Pressable></View>;
 return session?<Main key={session.user.id} token={session.token} user={session.user} signOut={signOut} onUserChanged={user=>setSession(current=>current?.token===session.token?{...current,user}:current)}/>:<Login done={(token,user)=>setSession({token,user})}/>;
}

// V82: GLOBAL KLAVYE KÖK DÜZELTMESİ — V80 yaklaşımı YETERSİZ kaldı.
// 'softwareKeyboardLayoutMode: resize' app.json'da Expo prebuild'inde
// AndroidManifest'e windowSoftInputMode=adjustResize olarak işlenir, ANCAK
// Android 15 edge-to-edge'de VE Expo 54 / RN 0.81'in saydam status bar +
// translucent navigation ayarında bu mod bazen pencereyi küçültMEZ;
// KeyboardAvoidingView undefined behavior da hiçbir itme yapmaz →
// yazma alanı klavyenin altında kalır (kullanıcı SS'leri: AI sohbet,
// blog, sesli muayene, yorum — 'benim sistemde de olmasın').
// GERÇEK çözüm (V79'da yorum panelinde KANITLANMIŞ mekanizmanın
// uygulama-geneli versiyonu): Android'de klavye YÜKSEKLİĞİ klavye
// eventlerinden ölçülür ve kök pencereye paddingBottom olarak uygulanır
// — pencere ne olursa olsun içerik fiziksel olarak klavyenin ÜSTÜNE
// itilir. 'height' behavior (V79'a kadar) aynı işi yapardı ama listede
// ters kaydırma yaratıyordu; paddingBottom yaklaşımı KAV'a gerek bırakmaz,
// kaydırmayı bozmaz, TÜM ekranlarda (AI sohbet, blog, sesli muayene
// metni, yorum paneli, arama) çalışır. iOS 'padding' (resize yok, KAV
// klavye dışı alana göre içerik taşır) olduğu gibi kalır.
// V89: V88'in kök-level bottom inset'i KANITLANMIŞ OLARAK Stack
// ekranlarına ulaşmıyor (V87 commit notu: 'RootKeyboardShim'in
// paddingBottom'u Stack ekranlarda layout geç etkiler' + kullanıcı
// SS'si: Vaka Görüşmesi composer'ı V88'den sonra DA hâlâ eziliyor).
// Native Stack fragment'leri kendi ölçümlerini yapıyor; kök RN ağacına
// verilen padding fragment içine güvenilir aktarılmıyor. DOĞRU seviye
// composer'ın kendisi: yorum paneli (Modal) SS'lerde DÜZGÜN görünüyordu
// çünkü kendi bottom inset'ini KENDİSİ alıyor (SocialScreens sheetBottom).
// O mekanizma iki Stack sohbetine (Vaka Görüşmesi + KlinikArkadaşım)
// taşındı (ModernScreens chatKbPad, ClinicScreens kbPad). Kök shim
// yalnızca klavye AÇIKKEN itme yapar (V82 sözleşmesi) — nav çubuğu
// ezmesi composer seviyesinde çözülür, kökte değil.
// V94: bu shim klavyenin TEK İTİCİSİDİR. Ekranlar klavye açıkken kendi
// pad'ini 0'a çeker (chatPad/composePad = 0; yalnızca klavye KAPALIYKEN
// nav inset'i uygularlar). Klavye yüksekliğini ekranda İKİNCİ KEZ
// uygulamak shim'in üstüne biner: içerik klavye yüksekliğinin 2 katı
// yukarı fırlar (V93'te 'mesaj kutusu çok zıplıyor' hatasının kökü —
// geri getirilmesin).
function RootKeyboardShim({children}:{children:React.ReactNode}){
 const kbPad=useKeyboardBottomPadding();
 return <View style={{flex:1,...(kbPad?{paddingBottom:kbPad}:{})}}>{children}</View>;
}
function useKeyboardBottomPadding(){
 const [pad,setPad]=React.useState(0);
 React.useEffect(()=>{
  if(Platform.OS!=="android")return;
  const show=Keyboard.addListener("keyboardDidShow",(e)=>{
   const h=Number(e?.endCoordinates?.height)||0;
   // V97: bir Stack sohbeti klavyenin sahibiyse (keyboardPushOwnership) composer
   // KENDİ gerçek yüksekliğiyle itiyor — shim ikinci kez itmez (çift itme engeli).
   setPad(h>0&&getKeyboardPushOwner()===""?h:0);
  });
  const hide=Keyboard.addListener("keyboardDidHide",()=>setPad(0));
  return()=>{show.remove();hide.remove()};
 },[]);
 return pad;
}
export default function App(){return <SafeAreaProvider><StatusBar style="dark" backgroundColor="#F5F7FA"/><SafeAreaView edges={["top","left","right"]} style={{flex:1,backgroundColor:C.bg}}><RootKeyboardShim><AppContent/></RootKeyboardShim></SafeAreaView></SafeAreaProvider>}

const s=StyleSheet.create({
 splash:{flex:1,backgroundColor:C.navy,alignItems:"center",justifyContent:"center"},brand:{color:C.white,fontSize:25,fontWeight:"900",marginTop:14,letterSpacing:1},splashSub:{color:"#B9C7D8",marginTop:7},
 login:{flex:1,backgroundColor:C.bg},loginInner:{flexGrow:1,justifyContent:"center",padding:22},title:{fontSize:30,fontWeight:"900",color:C.navy,textAlign:"center",marginTop:15},sub:{color:C.muted,textAlign:"center",marginTop:5,marginBottom:25},form:{backgroundColor:C.white,borderRadius:24,padding:18,borderWidth:1,borderColor:C.line},label:{fontSize:12,fontWeight:"800",color:C.text,marginBottom:6},input:{height:52,borderWidth:1,borderColor:C.line,borderRadius:14,paddingHorizontal:14,color:C.text,marginBottom:12},primary:{height:52,borderRadius:15,backgroundColor:C.navy,alignItems:"center",justifyContent:"center",marginTop:6},primaryText:{color:C.white,fontWeight:"800",fontSize:15},err:{color:C.red,marginBottom:8},
 page:{flex:1,backgroundColor:C.bg},content:{padding:18,paddingBottom:110},top:{flexDirection:"row",justifyContent:"space-between",alignItems:"center",marginBottom:16},muted:{color:C.muted,fontSize:14},userName:{fontSize:25,fontWeight:"900",color:C.navy,marginTop:2},logo:{backgroundColor:C.navy,alignItems:"center",justifyContent:"center"},hero:{backgroundColor:C.navy,borderRadius:24,padding:20,minHeight:150,flexDirection:"row",overflow:"hidden"},eyebrow:{color:"#A8BED4",fontSize:11,fontWeight:"900"},heroTitle:{color:C.white,fontSize:23,fontWeight:"900",marginTop:8,maxWidth:240},heroSub:{color:"#C6D2DE",fontSize:13,lineHeight:19,marginTop:8,maxWidth:250},heroTooth:{fontSize:55,alignSelf:"flex-end"},stats:{flexDirection:"row",gap:9,marginTop:11},stat:{flex:1,backgroundColor:C.white,borderRadius:17,padding:14,borderWidth:1,borderColor:C.line},statV:{fontSize:24,fontWeight:"900",color:C.navy},statL:{fontSize:12,color:C.muted,marginTop:3},section:{fontSize:17,fontWeight:"900",color:C.navy,marginTop:24,marginBottom:10},grid:{flexDirection:"row",flexWrap:"wrap",gap:9},quick:{width:"48%",backgroundColor:C.white,borderRadius:17,padding:14,borderWidth:1,borderColor:C.line},quickIcon:{width:38,height:38,borderRadius:12,backgroundColor:C.soft,alignItems:"center",justifyContent:"center"},cardTitle:{fontSize:15,fontWeight:"800",color:C.text},cardSub:{fontSize:13,color:C.muted,lineHeight:19,marginTop:3},icon:{fontSize:23,fontWeight:"700"},event:{backgroundColor:C.white,borderRadius:16,padding:13,flexDirection:"row",alignItems:"center",marginBottom:9,borderWidth:1,borderColor:C.line},eventIcon:{width:42,height:42,borderRadius:13,backgroundColor:C.soft,alignItems:"center",justifyContent:"center",marginRight:11},header:{flexDirection:"row",alignItems:"center",marginBottom:14},hTitle:{fontSize:28,fontWeight:"900",color:C.navy},hSub:{fontSize:12,color:C.muted,marginTop:2},add:{width:42,height:42,borderRadius:14,backgroundColor:C.white,alignItems:"center",justifyContent:"center",borderWidth:1,borderColor:C.line},search:{height:50,backgroundColor:C.white,borderRadius:15,borderWidth:1,borderColor:C.line,flexDirection:"row",alignItems:"center",paddingHorizontal:12},searchInput:{flex:1,height:48,paddingHorizontal:8,color:C.text},center:{flex:1,alignItems:"center",justifyContent:"center",backgroundColor:C.bg},patient:{backgroundColor:C.white,borderRadius:17,padding:12,marginBottom:9,flexDirection:"row",alignItems:"center",borderWidth:1,borderColor:C.line},avatar:{width:46,height:46,borderRadius:23,backgroundColor:C.soft,alignItems:"center",justifyContent:"center",marginRight:12},avatarT:{color:C.navy,fontWeight:"900"},pName:{fontSize:15,fontWeight:"800",color:C.text},patientHero:{backgroundColor:C.white,borderRadius:22,padding:20,alignItems:"center",borderWidth:1,borderColor:C.line},heroAvatar:{width:82,height:82,borderRadius:41,backgroundColor:C.navy,alignItems:"center",justifyContent:"center"},heroAvatarT:{color:C.white,fontSize:30,fontWeight:"900"},patientHeroName:{fontSize:23,fontWeight:"900",color:C.navy,marginTop:10},card:{backgroundColor:C.white,borderRadius:18,padding:16,borderWidth:1,borderColor:C.line,marginBottom:10},metrics:{flexDirection:"row",flexWrap:"wrap",gap:9},line:{flexDirection:"row",justifyContent:"space-between",paddingVertical:10,borderBottomWidth:1,borderBottomColor:C.line},badge:{fontSize:11,fontWeight:"800",color:C.navy,backgroundColor:C.soft,paddingHorizontal:9,paddingVertical:5,borderRadius:9},treat:{paddingVertical:10,borderBottomWidth:1,borderBottomColor:C.line},aiHero:{backgroundColor:C.navy,borderRadius:24,padding:22},aiStar:{color:"#BFD1E4",fontSize:25},aiTitle:{color:C.white,fontSize:24,fontWeight:"900",marginTop:7},aiSub:{color:"#C3D0DE",fontSize:13,lineHeight:20,marginTop:8,marginBottom:18},check:{flexDirection:"row",alignItems:"center",gap:10,backgroundColor:C.white,borderRadius:14,padding:14,marginBottom:8,borderWidth:1,borderColor:C.line},checkMark:{color:C.green,fontWeight:"900",fontSize:18},empty:{backgroundColor:C.white,borderRadius:22,padding:25,alignItems:"center",borderWidth:1,borderColor:C.line},emptyIcon:{fontSize:44,color:C.navy},emptyTitle:{fontSize:19,fontWeight:"900",color:C.navy},profile:{alignItems:"center",paddingVertical:10},profileAvatar:{width:96,height:96,borderRadius:48,backgroundColor:C.navy,alignItems:"center",justifyContent:"center"},profileAvatarT:{color:C.white,fontSize:38,fontWeight:"900"},profileName:{fontSize:23,fontWeight:"900",color:C.navy,marginTop:12},profileRole:{fontSize:13,color:C.muted,marginTop:3},value:{fontSize:14,fontWeight:"800",color:C.text,marginTop:3,marginBottom:13},logout:{height:52,borderRadius:15,borderWidth:1,borderColor:"#E2C9C9",alignItems:"center",justifyContent:"center",backgroundColor:C.white},logoutT:{color:C.red,fontWeight:"800"},patientChip:{paddingHorizontal:12,paddingVertical:9,borderRadius:12,backgroundColor:C.white,borderWidth:1,borderColor:C.line,marginRight:7},patientChipActive:{backgroundColor:C.navy,borderColor:C.navy},patientChipT:{fontSize:12,fontWeight:"700",color:C.text},patientChipActiveT:{color:C.white},tiny:{fontSize:11,color:C.muted,marginTop:5},back:{fontSize:14,fontWeight:"800",color:C.navy,marginBottom:8},chat:{backgroundColor:C.soft,borderRadius:16,padding:10,marginBottom:10},bubble:{backgroundColor:C.white,borderRadius:15,padding:10,marginBottom:7,maxWidth:"88%"},mine:{alignSelf:"flex-end",backgroundColor:"#DCE8F5"},bubbleText:{fontSize:13,color:C.text,lineHeight:19},secondary:{height:50,borderRadius:15,backgroundColor:C.white,borderWidth:1,borderColor:C.line,alignItems:"center",justifyContent:"center",marginTop:8},secondaryText:{color:C.navy,fontWeight:"800",fontSize:14},aiTab:{width:42,height:42,borderRadius:21,backgroundColor:C.navy,alignItems:"center",justifyContent:"center",marginBottom:12},aiTabT:{color:C.white,fontSize:21}
});
