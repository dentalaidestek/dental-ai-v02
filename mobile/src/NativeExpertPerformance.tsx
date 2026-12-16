import React,{useCallback,useEffect,useRef,useState} from 'react';
import {ActivityIndicator,AppState,Pressable,StyleSheet,Text,View} from 'react-native';
import {ExpertPerformance,getExpertPerformance,getExpertPerformanceInfo} from './professionalApi';
import useSessionRenderKey from './useSessionRenderKey';
const labels:Record<string,string>={EXPERT_TIMEOUT:'Talep yanıt süresi doldu',MISSED_REQUEST_COUNTED:'Kaçırılan talep kaydedildi',NEW_CASE_BLOCKED_24H:'Yeni vaka kabulü geçici kısıtlandı',START_DEADLINE_MISSED:'Görüşme başlangıç süresi kaçırıldı'};
// V29: "Performansı Yenile" butonu kaldırıldı — yenileme ekranı aşağı çekince (RefreshControl) olur.
// Akordeon açma/kapama NativeProfessional'dadır; bu bileşen açıldığında istatistik panelini doğrudan çizer.
export default function NativeExpertPerformance({token}:{token:string}){const performanceRenderKey=useSessionRenderKey(token);return <Performance key={performanceRenderKey} token={token}/>}
function PerformanceInfo({token}:{token:string}){
 const [show,setShow]=useState(false),[info,setInfo]=useState<{title?:string|null;body?:string|null}|null>(null);
 useEffect(()=>{if(!show)return;let live=true;getExpertPerformanceInfo(token).then(v=>{if(live)setInfo(v)}).catch(()=>{});return()=>{live=false}},[show,token]);
 return <View style={s.panel}><Pressable accessibilityRole="button" accessibilityState={{expanded:show}} onPress={()=>setShow(v=>!v)} style={s.rowButton}><Text style={s.action}>{show?'Değerlendirme Açıklamasını Kapat':'Performansınız Nasıl Değerlendirilir?'}</Text></Pressable>{show&&<>{info?.title&&<Text style={s.title}>{info.title}</Text>}{info?.body&&<Text style={s.meta}>{info.body}</Text>}<Text style={s.title}>Kullanıcıların gördüğü bilgiler</Text><Text style={s.meta}>Profilinizde sade biçimde yıldız değerlendirmesi, ortalamada yanıt süresi, tamamlanan vaka sayısı ve mevcut müsaitlik durumunuz gösterilir.</Text><Text style={s.title}>Kaydedilen performans olayları</Text><Text style={s.meta}>Talebin gönderilmesi ve yanıtlanması, 10 dakikalık yanıt süresinin aşılması, süre önerisi ve kabulü, söz verilen başlangıca uyum, tamamlanan vakalar, no-show/gecikme, sorun bildirimleri ve tamamlanan vakalardan gelen değerlendirmeler kaydedilir. Mesaj sayısı veya mesaj uzunluğu kalite ölçütü değildir.</Text><Text style={s.title}>Neler performansınızı düşürmez?</Text><Text style={s.meta}>Meşgul, Randevulu veya Pasif durumda geçirdiğiniz süre performansınızı düşürmez. Az vaka kabul etmeniz de tek başına olumsuz puan değildir. Ama Müsait olduğunuzu belirtip talebi yanıtsız bırakmanız kaçırılmış talep olarak kaydedilir.</Text><Text style={s.title}>10 dakikalık talep kuralı</Text><Text style={s.meta}>Aynı takvim gününde üçüncü kez bir vaka talebini 10 dakika yanıtsız bırakırsanız yeni vaka kabulünüz 24 saat durdurulur. Mevcut vakalarınız ve mesajlarınız devam eder.</Text><Text style={s.meta}>Bu açıklama web uygulamasındaki "Performans açıklaması" sayfasıyla aynı metni paylaşır.</Text></>}</View>
}
function Performance({token}:{token:string}){
 const [data,setData]=useState<ExpertPerformance|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),alive=useRef(true),generation=useRef(0);
 const load=useCallback(async()=>{const seq=++generation.current;setBusy(true);setError('');try{const v=await getExpertPerformance(token);if(alive.current&&seq===generation.current)setData(v)}catch(e){if(alive.current&&seq===generation.current)setError(e instanceof Error?e.message:'Performans verileri alınamadı.')}finally{if(alive.current&&seq===generation.current)setBusy(false)}},[token]);
 useEffect(()=>{void load();const sub=AppState.addEventListener('change',v=>{if(v==='active')void load()});return()=>{alive.current=false;generation.current++;sub.remove()}},[load]);
 const p=data?.performance;
 return <View style={s.panel}>
 {busy&&!p&&<ActivityIndicator/>}
 {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
 {p&&data&&<>
  <View style={s.statGrid}>
   <View style={s.statBox}><Text style={s.statValue}>{p.rating_avg===null?'—':p.rating_avg+'/5'}</Text><Text style={s.statLabel}>Değerlendirme{p.review_count?` (${p.review_count})`:''}</Text></View>
   <View style={s.statBox}><Text style={s.statValue}>{p.completed_count}</Text><Text style={s.statLabel}>Tamamlanan vaka</Text></View>
   <View style={s.statBox}><Text style={s.statValue}>{p.avg_response_minutes===null?'—':p.avg_response_minutes+' dk'}</Text><Text style={s.statLabel}>Ortalama ilk yanıt</Text></View>
   <View style={s.statBox}><Text style={s.statValue}>{p.missed_30}</Text><Text style={s.statLabel}>Son 30 gün kaçırılan</Text></View>
  </View>
  <View style={s.statGrid}>
   <View style={s.statBox}><Text style={s.statValue}>{data.open_cases}/{data.capacity}</Text><Text style={s.statLabel}>Açık vaka</Text></View>
   <View style={s.statBox}><Text style={s.statValue}>{data.policy.rules_accepted?'Onaylandı':'Bekliyor'}</Text><Text style={s.statLabel}>Vaka kuralları</Text></View>
  </View>
  <Text style={[s.stateLine,data.policy.blocked?s.error:s.stateLine]}>{data.policy.blocked?'Yeni vaka kabulü kısıtlı':'Aktif vaka kısıtlaması bulunmuyor'}</Text>
  {data.policy.blocked_until&&<Text style={s.body}>Kısıtlama zamanı: {new Date(data.policy.blocked_until).toLocaleString('tr-TR')}</Text>}
  {!!data.policy.reason&&<Text style={s.body}>{data.policy.reason}</Text>}
  <Text style={s.title}>İlgili İşlem Geçmişi</Text>
  {data.events.length?data.events.map(e=><View key={e.id}><Text style={s.body}>{labels[e.event_type]||'Vaka kabul durumu güncellendi'}</Text><Text style={s.meta}>{new Date(e.created_at).toLocaleString('tr-TR')}</Text></View>):<Text style={s.meta}>Bu hesapta kayıtlı vaka kabul olayı bulunmuyor.</Text>}
  <Text style={s.meta}>Müsaitlik, kurallar, kapasite ve doğrulama sunucu tarafından birlikte değerlendirilir. Kısıtlama bu ekrandan kaldırılmaz.</Text>
  <PerformanceInfo token={token}/>
 </>}
 {busy&&p&&<ActivityIndicator/>}
 </View>
}
const s=StyleSheet.create({
 panel:{paddingVertical:14,gap:10},
 rowButton:{padding:12,minHeight:44,borderRadius:9,backgroundColor:'#E8F0FF',flexDirection:'row',alignItems:'center'},
 action:{fontWeight:'700',color:'#1769AA',flex:1},
 title:{fontSize:15.5,fontWeight:'800',color:'#102033'},
 body:{fontSize:14,lineHeight:22,color:'#102033'},
 meta:{fontSize:13,lineHeight:21,color:'#53657B'},
 error:{color:'#B42318',lineHeight:21},
 statGrid:{flexDirection:'row',flexWrap:'wrap',gap:8},
 statBox:{flexBasis:'31%',flexGrow:1,backgroundColor:'#F4F8FD',borderRadius:12,paddingVertical:10,paddingHorizontal:6,alignItems:'center',gap:2},
 statValue:{fontSize:15,fontWeight:'900',color:'#0F2A4A'},
 statLabel:{fontSize:11,color:'#53657B',textAlign:'center'},
 stateLine:{fontSize:13.5,fontWeight:'700',color:'#0E7A38',lineHeight:20}
});
