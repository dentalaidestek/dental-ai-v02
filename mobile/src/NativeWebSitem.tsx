import React,{useCallback,useEffect,useRef,useState} from 'react';
import {ActivityIndicator,Alert,Linking,Pressable,RefreshControl,ScrollView,StyleSheet,Text,View} from 'react-native';
import {useIsFocused} from '@react-navigation/native';
import {ApiError} from './api';
import {SiteAppointment,SiteOverview,editorUrl,getSiteAppointments,getSiteOverview,setSiteAppointmentStatus,siteUrl} from './siteApi';

// Kullanıcıya gösterilen hata metinleri sabit ve dostur; teknik ayrıntı ekrana sızmaz.
function friendlyError(e:unknown,fallback:string):string{
 if(e instanceof ApiError){
  if(e.status===401)return 'Oturumunuz sona erdi. Lütfen tekrar giriş yapın.';
  if(e.status===408||e.status>=500)return 'Bağlantı sorunu var. İnternet bağlantınızı kontrol edip tekrar deneyin.';
 }
 return fallback;
}
function isUnavailable(e:unknown):boolean{
 // Sunucuda site ucu henüz yoksa (404) ya da sürüm farkı varsa: bilgi kartı göster,
 // hata kutusu değil. Backend hazır olduğunda ekran kendiliğinden canlanır.
 return e instanceof ApiError&&e.status===404;
}

const STATUS_LABEL:{[key:string]:string}={DRAFT:'Taslak',PUBLISHED:'Yayında',SUSPENDED:'Askıda'};
const DOMAIN_LABEL:{[key:string]:string}={NONE:'Yok',ORDERED:'Sipariş verildi',PAYMENT_SUBMITTED:'Ödeme bildirildi',APPROVED:'Ödeme onaylandı',ACTIVE:'Alan adı yayında',REJECTED:'Reddedildi'};

export default function NativeWebSitem({token}:{token:string}){
 const focused=useIsFocused(),[overview,setOverview]=useState<SiteOverview|null>(null),[appointments,setAppointments]=useState<SiteAppointment[]>([]),[unavailable,setUnavailable]=useState(false),[error,setError]=useState(''),[refreshing,setRefreshing]=useState(false),[busyId,setBusyId]=useState<number|null>(null);
 const mounted=useRef(true),generation=useRef(0);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;generation.current++}},[]);
 const load=useCallback(async()=>{
  const seq=++generation.current;setRefreshing(true);setError('');
  try{
   const nextOverview=await getSiteOverview(token);
   const nextAppointments=nextOverview.has_site?await getSiteAppointments(token):[];
   if(!mounted.current||generation.current!==seq)return;
   setOverview(nextOverview);setAppointments(nextAppointments);setUnavailable(false);
  }catch(e){
   if(!mounted.current||generation.current!==seq)return;
   if(isUnavailable(e)){setUnavailable(true);setOverview(null)}
   else setError(friendlyError(e,'Site bilgileri alınamadı. Bağlantıyı kontrol edip yeniden deneyin.'));
  }finally{if(mounted.current&&generation.current===seq)setRefreshing(false)}
 },[token]);
 useEffect(()=>{if(focused)void load()},[load,focused]);

 async function act(id:number,action:'okundu'|'sil'){
  if(busyId!==null)return;setBusyId(id);setError('');
  try{
   await setSiteAppointmentStatus(token,id,action);
   const next=await getSiteAppointments(token);
   if(!mounted.current)return;
   setAppointments(next);
   if(overview?.has_site)setOverview({...overview,site:{...overview.site,new_appointments:next.filter(a=>a.status==='NEW').length,appointments_total:next.length}});
  }catch(e){if(mounted.current)setError(friendlyError(e,'İşlem tamamlanamadı. Tekrar deneyin.'))}
  finally{if(mounted.current)setBusyId(null)}
 }
 function remove(id:number,name:string){
  Alert.alert('Talebi sil?',`${name} adlı hastanın talebi kalıcı olarak silinir.`,[
   {text:'Vazgeç',style:'cancel'},
   {text:'Sil',style:'destructive',onPress:()=>void act(id,'sil')}
  ]);
 }
 const open=(url:string|null)=>{if(url)void Linking.openURL(url).catch(()=>Alert.alert('Açılamadı','Bağlantı cihazınızda açılamadı.'))};
 const button=(label:string,onPress:()=>void,primary=false,variant:'soft'|'outline'= 'soft',accessibilityLabel?:string)=>
  <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel||label} onPress={onPress} style={[s.button,variant==='outline'?s.buttonOutline:primary?s.buttonPrimary:s.button]}><Text style={primary?s.textPrimary:variant==='outline'?s.textOutline:s.textSoft}>{label}</Text></Pressable>;

 return <ScrollView style={s.page} contentContainerStyle={s.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void load()}/>}>
  {unavailable&&<View style={s.card}><Text style={s.title}>Web Sitem</Text><View style={s.titleBar}/><Text style={s.meta}>Bu özellük şu anda kullanılamıyor. Kayıtlarınız güvende; güncelleme sunucuya ulaştığında buradan site durumunuzu yönetebileceksiniz.</Text></View>}
  {!unavailable&&overview===null&&error===''&&<View style={{paddingVertical:32,alignItems:'center'}}><ActivityIndicator/></View>}
  {!!error&&overview===null&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
  {overview&&!overview.has_site&&<View style={s.card}>
   <Text style={s.title}>Web Sitem</Text><View style={s.titleBar}/>
   <Text style={s.meta}>Henüz bir web siteniz yok. Sitenizi oluşturmak için dentalai.tr'ye girin: Profil → Web Sitem → Şablon seçin. İçerik profilinizden otomatik doldurulur; düzenleyip tek dokunuşla yayınlayabilirsiniz. Ardından buradan durumunu takip edersiniz.</Text>
   {button('Web Panelinde Oluştur',()=>open(editorUrl()),true)}
  </View>}
  {overview?.has_site&&<>
   <View style={s.card}>
    <Text style={s.title}>{overview.site.template_name}</Text><View style={s.titleBar}/>
    <View style={s.badgeRow}>
     <View style={overview.site.status==='PUBLISHED'?s.badgeOk:s.badgeWarn}><Text style={overview.site.status==='PUBLISHED'?s.badgeOkText:s.badgeWarnText}>{STATUS_LABEL[overview.site.status]||overview.site.status}</Text></View>
     <View style={overview.site.domain_status==='ACTIVE'?s.badgeOk:s.badge}><Text style={overview.site.domain_status==='ACTIVE'?s.badgeOkText:s.badgeText}>Alan adı: {DOMAIN_LABEL[overview.site.domain_status]||overview.site.domain_status}</Text></View>
    </View>
    <Text style={s.metric}>{overview.site.seo_score}/100 · {overview.site.seo_grade||'SEO uyumu'}</Text>
    <Text style={s.meta}>{overview.site.service_count} hizmet · {overview.site.posts_published} blog yazısı{overview.site.appointment_form_enabled?' · randevu formu açık':' · randevu formu kapalı'}</Text>
    {button('Siteyi Aç',()=>open(siteUrl(overview)),true)}
    {button('İçeriği Düzenle (Web)',()=>open(editorUrl()),false,'outline')}
   </View>
   <View style={s.card}>
    <View style={s.appHead}>
     <Text style={s.title}>Randevu Talepleri</Text>
     {overview.site.new_appointments>0&&<View style={s.badgeNew}><Text style={s.badgeNewText}>{overview.site.new_appointments} yeni</Text></View>}
    </View>
    {appointments.length===0&&<Text style={s.meta}>Henüz randevu talebi yok. Sitedeki randevu formu dolduğunda talepler burada listelenir.</Text>}
    {appointments.map(a=><View key={a.id} style={s.row}>
     <View style={{flex:1}}>
      <Text style={s.rowName}>{a.name}{a.status==='NEW'?' ●':''}</Text>
      <Pressable accessibilityRole="link" accessibilityLabel={`Ara: ${a.phone}`} onPress={()=>open('tel:'+a.phone.replace(/[^0-9+]/g,''))}><Text style={s.rowPhone}>📞 {a.phone}</Text></Pressable>
      {!!a.topic&&<Text style={s.rowMeta}>Konu: {a.topic}</Text>}
      {!!a.note&&<Text style={s.rowMeta}>{a.note}</Text>}
      <Text style={s.rowDate}>{a.created_at?new Date(a.created_at).toLocaleString('tr-TR'):'—'}</Text>
     </View>
     <View style={s.rowActions}>
      {a.status==='NEW'&&busyId!==a.id&&button('Okundu',()=>void act(a.id,'okundu'),false,'outline')}
      {busyId!==a.id&&button('Sil',()=>remove(a.id,a.name),false,'outline')}
      {busyId===a.id&&<ActivityIndicator/>}
     </View>
    </View>)}
   </View>
  </>}
  {!!error&&overview!==null&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
 </ScrollView>;
}
const s=StyleSheet.create({
 page:{flex:1,backgroundColor:'#F5F7FB'},content:{padding:16,paddingBottom:40,gap:14},
 card:{padding:16,borderWidth:1,borderColor:'#E5EAF0',borderRadius:16,backgroundColor:'white'},
 title:{fontSize:17,fontWeight:'800',color:'#102033'},
 titleBar:{width:26,height:3,borderRadius:2,backgroundColor:'#0878F9',marginTop:4},
 meta:{color:'#53657B',lineHeight:22,marginTop:8},
 metric:{color:'#102033',fontWeight:'800',fontSize:15,marginTop:12},
 badgeRow:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:12},
 badge:{borderRadius:999,backgroundColor:'#EEF2F7',paddingHorizontal:11,paddingVertical:4},
 badgeText:{color:'#53657B',fontWeight:'800',fontSize:12},
 badgeOk:{borderRadius:999,backgroundColor:'#E5F3EC',paddingHorizontal:11,paddingVertical:4},
 badgeOkText:{color:'#16784B',fontWeight:'800',fontSize:12},
 badgeWarn:{borderRadius:999,backgroundColor:'#FBF1DC',paddingHorizontal:11,paddingVertical:4},
 badgeWarnText:{color:'#9A6700',fontWeight:'800',fontSize:12},
 badgeNew:{borderRadius:999,backgroundColor:'#FBE3E0',paddingHorizontal:11,paddingVertical:4},
 badgeNewText:{color:'#B42318',fontWeight:'800',fontSize:12},
 appHead:{flexDirection:'row',alignItems:'center',gap:10},
 row:{marginTop:12,paddingTop:12,borderTopWidth:1,borderColor:'#EEF2F7',flexDirection:'row',gap:10},
 rowName:{fontSize:15,fontWeight:'800',color:'#102033'},
 rowPhone:{color:'#1769AA',fontWeight:'700',marginTop:2},
 rowMeta:{color:'#53657B',fontSize:13,lineHeight:19,marginTop:3},
 rowDate:{color:'#7A8CA3',fontSize:12,marginTop:3},
 rowActions:{alignItems:'flex-end',gap:6,minWidth:92},
 button:{padding:11,minHeight:42,borderRadius:11,backgroundColor:'#E8F0FF',alignItems:'center',justifyContent:'center',marginTop:8,minWidth:88},
 buttonPrimary:{backgroundColor:'#071B35'},
 buttonOutline:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#BFD3EA'},
 textPrimary:{color:'white',fontWeight:'800',textAlign:'center'},
 textSoft:{color:'#1769AA',fontWeight:'800',textAlign:'center',fontSize:13},
 textOutline:{color:'#123C66',fontWeight:'800',textAlign:'center',fontSize:13},
 error:{color:'#B42318',lineHeight:22,paddingVertical:10}
});
