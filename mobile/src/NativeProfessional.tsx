import NativeExpertPerformance from './NativeExpertPerformance';
import React,{useCallback,useEffect,useRef,useState} from 'react';
import {ActivityIndicator,Alert,AppState,Pressable,RefreshControl,ScrollView,StyleSheet,Switch,Text,TextInput,View} from 'react-native';
import {usePreventRemove} from '@react-navigation/native';
import * as DocumentPicker from 'expo-document-picker';
import * as FileSystem from 'expo-file-system/legacy';
import * as Sharing from 'expo-sharing';
import {acceptExpertRules,changeExpertAvailability,ExpertRules,getExpertRules,checkDocument,changeProfessionalTitle,DocumentChoice,ExpertDraft,getProfessional,getProfessionalDocument,Professional,saveExpertProfile,uploadProfessionalDocument} from './professionalApi';
import {useRealtime} from './realtime';
import useSessionRenderKey from './useSessionRenderKey';
const membershipLabels:Record<string,string>={NONE:'Belge Yükle ve Doğrulan',PENDING:'Üyelik belgeniz incelemede',VERIFIED:'Üyelik belgeniz doğrulandı',REJECTED:'Üyelik belgesi onaylanmadı',STALE:'Profil bilgileriniz değişti; belgenizi güncelleyin'};
const applicationLabels:Record<string,string>={SUBMITTED:'Uzmanlık başvurunuz incelemede',APPROVED:'Uzmanlık başvurunuz onaylandı',REJECTED:'Uzmanlık başvurunuz onaylanmadı'};
const emptyDraft:ExpertDraft={specialty:'',phone:'',institution:'',bio:'',orcid_url:'',publications_text:'',consultation_price:0};
// V30: mode='professional' (Profilim/Hesap ekranı) V28'in birebir aynısıdır.
// mode='expert' (Uzman Profilimi Yönet) fotodaki hedef görünümdür: tek kart, ayraç çizgili liste.
const badgeTones:Record<string,'green'|'amber'|'red'|'blue'>={VERIFIED:'green',APPROVED:'green',PENDING:'amber',SUBMITTED:'amber',PENDING_REVIEW:'amber',STALE:'amber',REJECTED:'red',BUSY:'red',NONE:'blue',SCHEDULED:'blue'};
const badgePalette:Record<'green'|'amber'|'red'|'blue'|'gray',{bg:string;fg:string}>={green:{bg:'#E8F5EC',fg:'#0E7A38'},amber:{bg:'#FCF2DC',fg:'#8A5A00'},red:{bg:'#FBE9E7',fg:'#B42318'},blue:{bg:'#E8F0FF',fg:'#1769AA'},gray:{bg:'#EEF2F7',fg:'#53657B'}};
type BadgeTone=keyof typeof badgePalette;
const badgeTone=(status?:string|null):BadgeTone=>badgeTones[String(status||'')]||'gray';
const availabilityLabel=(availability:string)=>availability==='AVAILABLE'?'Müsait':availability==='BUSY'?'Meşgul':availability==='SCHEDULED'?'Randevulu':'Pasif';
export default function NativeProfessional({token,onChanged,onPublicProfile,onSavedPosts,onBusyChanged,mode='all',hasPhoto}:{token:string;onChanged:()=>void;onPublicProfile?:()=>void;onSavedPosts?:()=>void;onBusyChanged?:(busy:boolean)=>void;mode?:'all'|'professional'|'expert';hasPhoto?:boolean}){
 const sessionRenderKey=useSessionRenderKey(token);
 const [state,setState]=useState<{scopeKey:string;data:Professional}|null>(null),[loading,setLoading]=useState(true),[refreshing,setRefreshing]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[uncertain,setUncertain]=useState(false),[title,setTitle]=useState(''),[editor,setEditor]=useState(false),[draft,setDraft]=useState<ExpertDraft>(emptyDraft),[purpose,setPurpose]=useState<'membership'|'title'|'expert'|null>(null),[file,setFile]=useState<DocumentChoice|undefined>(),[documentType,setDocumentType]=useState(''),[consent,setConsent]=useState(false),[rules,setRules]=useState<ExpertRules|null>(null),[rulesConsent,setRulesConsent]=useState(false),[showPerformance,setShowPerformance]=useState(false);
 const mounted=useRef(true),scope=useRef(sessionRenderKey),generation=useRef(0),lock=useRef(false),changed=useRef(onChanged);scope.current=sessionRenderKey;changed.current=onChanged;
 useEffect(()=>{onBusyChanged?.(busy);return()=>onBusyChanged?.(false)},[busy,onBusyChanged]);
 useEffect(()=>()=>{if(file?.uri&&FileSystem.cacheDirectory&&file.uri.startsWith(FileSystem.cacheDirectory))void FileSystem.deleteAsync(file.uri,{idempotent:true}).catch(()=>{})},[file]);
 const {lastEvent}=useRealtime();const data=state?.scopeKey===sessionRenderKey?state.data:null;const photoPresent=data?.has_photo||hasPhoto===true;
 const accept=useCallback((data:Professional)=>{setState({scopeKey:sessionRenderKey,data});setTitle(data.current_title);setDocumentType(data.document_types[0]?.key||'');setDraft({...emptyDraft,specialty:data.specialties[0]||'',consultation_price:data.minimum_price,...Object.fromEntries(Object.keys(emptyDraft).map(key=>[key,(data.expert as any)?.[key]??(key==='specialty'?data.specialties[0]:key==='consultation_price'?data.minimum_price:'')]))} as ExpertDraft)},[sessionRenderKey]);
 const load=useCallback(async()=>{const seq=++generation.current;setLoading(true);try{const value=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq){accept(value);setError('')}}catch(e){if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setError(e instanceof Error?e.message:'Profil bilgileri alınamadı.')}finally{if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setLoading(false)}},[token,accept,sessionRenderKey]);
 // Uzman yönetim ekranında ayrı Yenile butonu yok; sayfa aşağı çekilince tazelenir.
 const pullRefresh=useCallback(async()=>{if(lock.current)return;const seq=++generation.current;setRefreshing(true);try{const value=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq){accept(value);setError('')}}catch(e){if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setError(e instanceof Error?e.message:'Profil bilgileri alınamadı.')}finally{if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setRefreshing(false)}},[token,accept,sessionRenderKey]);
 useEffect(()=>{mounted.current=true;lock.current=false;setState(null);setBusy(false);setUncertain(false);setEditor(false);setPurpose(null);setFile(undefined);setConsent(false);setRules(null);setRulesConsent(false);setShowPerformance(false);setNotice('');setError('');void load();return()=>{mounted.current=false;generation.current++}},[load]);
 useEffect(()=>{const listener=AppState.addEventListener('change',value=>{if(value==='active'&&!lock.current&&!editor&&!purpose)void load()});return()=>listener.remove()},[load,editor,purpose]);
 useEffect(()=>{if(lastEvent&&!lock.current&&!editor&&!purpose&&['MEMBERSHIP_UPDATED','MEMBERSHIP_SUBMITTED','PROFILE_PHOTO_UPDATED','PROFILE_UPDATED','EXPERT_PROFILE_UPDATED','EXPERT_TITLE_CHANGE_REVIEWED'].includes(String(lastEvent.event_type||lastEvent.type)))void load()},[lastEvent,load,editor,purpose]);
 usePreventRemove(busy,()=>Alert.alert('İşlem sürüyor','Sunucu sonucu gelene kadar bu ekranda kalın.'));
 async function perform(work:()=>Promise<Professional>){if(lock.current||uncertain)return;lock.current=true;generation.current++;setBusy(true);setError('');setNotice('');try{const next=await work();if(!mounted.current||scope.current!==sessionRenderKey)return;accept(next);setPurpose(null);setFile(undefined);setConsent(false);setEditor(false);setNotice('İşlem sunucuda kaydedildi.');changed.current()}catch(e){if(mounted.current&&scope.current===sessionRenderKey){setError(e instanceof Error?e.message:'İşlem doğrulanamadı.');const status=(e as {status?:number})?.status;if(!status||status===408||status>=500)setUncertain(true)}}finally{if(mounted.current&&scope.current===sessionRenderKey){lock.current=false;setBusy(false);setLoading(false)}}}
 async function pick(maxMB:number){if(lock.current||uncertain)return;try{const result=await DocumentPicker.getDocumentAsync({type:['application/pdf','image/jpeg','image/png'],multiple:false,copyToCacheDirectory:true});if(!mounted.current||scope.current!==sessionRenderKey||result.canceled)return;const selected=result.assets[0];checkDocument(selected,maxMB);setFile(selected);setError('')}catch(e){if(mounted.current&&scope.current===sessionRenderKey)setError(e instanceof Error?e.message:'Belge seçilemedi.')}}
 const badge=(label:string,tone:BadgeTone)=><View style={[s.badge,{backgroundColor:badgePalette[tone].bg}]}><Text style={[s.badgeText,{color:badgePalette[tone].fg}]}>{label}</Text></View>;
 const cardHeader=(text:string)=><View><Text style={s.title}>{text}</Text><View style={s.titleBar}/></View>;
 const button=(label:string,action:()=>void,disabled=false,variant:'primary'|'soft'|'outline'='soft')=>{
  const container=variant==='primary'?s.buttonPrimary:variant==='outline'?s.buttonOutline:s.button;
  const text=variant==='primary'?s.actionPrimary:variant==='outline'?s.actionOutline:s.action;
  return <Pressable accessibilityRole="button" disabled={busy||uncertain||disabled} onPress={action} style={[s.button,container,(busy||uncertain||disabled)&&{opacity:.45}]}><Text style={text}>{label}</Text></Pressable>;
 };
 const field=(key:keyof ExpertDraft,label:string,multiline=false)=> <View><Text style={s.label}>{label}</Text><TextInput accessibilityLabel={label} value={String(draft[key])} editable={!busy&&!uncertain} onChangeText={value=>setDraft(previous=>({...previous,[key]:key==='consultation_price'?Number(value.replace(/\D/g,'')):value}))} multiline={multiline} keyboardType={key==='consultation_price'?'number-pad':key==='phone'?'phone-pad':'default'} style={[s.input,multiline&&{minHeight:86,textAlignVertical:'top' as any}]} autoCapitalize={key==='orcid_url'?'none':'sentences'}/></View>;
 function openDocument(kind:'membership'|'title'|'expert'){setPurpose(kind);setEditor(false);setFile(undefined);setConsent(false);setError('')}
 async function viewDocument(purpose:'membership'|'title'|'expert'){
  if(lock.current||uncertain)return;lock.current=true;setBusy(true);setError('');setNotice('');
  try{
   const doc=await getProfessionalDocument(token,purpose);
   const extension=doc.media_type==='application/pdf'?'pdf':doc.media_type==='image/png'?'png':'jpg';
   if(!FileSystem.cacheDirectory)throw Error('Yerel önbellek kullanılamıyor.');
   // Sabit dosya adı: her görüntüleme aynı hedefi üzerine yazar, önbellek birikmez.
   const target=FileSystem.cacheDirectory+'belge-'+purpose+'.'+extension;
   await FileSystem.writeAsStringAsync(target,doc.data_base64,{encoding:FileSystem.EncodingType.Base64});
   if(await Sharing.isAvailableAsync()){await Sharing.shareAsync(target,{mimeType:doc.media_type,dialogTitle:'Belgeyi görüntüle'})}
   if(mounted.current&&scope.current===sessionRenderKey)setNotice('Belge görüntülenmek üzere açıldı.');
  }catch(e){if(mounted.current&&scope.current===sessionRenderKey){setError(e instanceof Error?e.message:'Belge görüntülenemedi.')}}
  finally{if(mounted.current&&scope.current===sessionRenderKey){lock.current=false;setBusy(false)}}
 }
 // Foto tasarımı: ayraç çizgili liste satırı — her satır ayrı kutu DEĞİL, tek kart içinde ince çizgiyle ayrılır.
 const menuRow=(icon:string,label:string,action:()=>void,disabled=false)=><Pressable accessibilityRole="button" accessibilityLabel={label} disabled={busy||uncertain||disabled} onPress={action} style={s.row}><Text style={s.rowIcon}>{icon}</Text><Text style={s.rowLabel}>{label}</Text><Text style={s.chev}>›</Text></Pressable>;
 if(!data)return mode==='expert'
  ?<ScrollView style={s.page} contentContainerStyle={s.expertContent} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void pullRefresh()}/>}><View style={s.expertEmpty}>{loading&&!refreshing?<ActivityIndicator/>:<>{!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}<Text style={s.meta}>Sayfayı aşağı çekerek yenileyebilirsiniz.</Text></>}</View></ScrollView>
  :<View style={s.empty}>{loading?<ActivityIndicator/>:<>{!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}{button('Mesleki Bilgileri Yeniden Yükle',()=>void load())}</>}</View>;
 const expertData=data.expert;
 const availabilityOn=expertData?.availability==='AVAILABLE';
 // ============ mode='expert' — Uzman Profilimi Yönet (fotodaki hedef görünüm) ============
 if(mode==='expert')return <ScrollView style={s.page} contentContainerStyle={s.expertContent} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void pullRefresh()} tintColor="#1769AA"/>}>
 <View>
  {data.eligible?<>
   {badge(data.expert?applicationLabels[data.expert.application_status]:'Uzman başvurunuzu oluşturun.',data.expert?badgeTone(data.expert.application_status):'blue')}
   {expertData?<>
    {/* Müsaitlik Durumu satırı: ikon + başlık + durum etiketi + yeşil aç/kapat anahtarı (foto) */}
    <View style={s.availabilityRow}>
     <Text style={s.rowIcon}>🕐</Text>
     <View style={{flex:1,gap:1}}>
      <Text style={s.rowLabel}>Müsaitlik Durumu</Text>
      <Text style={availabilityOn?s.availabilityOn:s.availabilityOff}>{availabilityLabel(expertData.availability)}</Text>
     </View>
     <Switch accessibilityLabel={availabilityOn?'Müsaitliği Kapat':'Müsaitliği Aç'} disabled={busy||uncertain||expertData.verification_status!=='VERIFIED'||!expertData.specialty_verified} onValueChange={()=>void perform(()=>changeExpertAvailability(token,availabilityOn?'BUSY':'AVAILABLE'))} trackColor={{false:'#D6DEE8',true:'#34C759'}} thumbColor="#FFFFFF" value={availabilityOn}/>
    </View>
    
    <Pressable accessibilityRole="button" accessibilityState={{expanded:showPerformance}} disabled={busy||uncertain} onPress={()=>setShowPerformance(v=>!v)} style={s.row}>
     <Text style={s.rowIcon}>📈</Text><Text style={s.rowLabel}>Performansım ve Vaka Kabul Durumum</Text><Text style={s.chev}>{showPerformance?'⌃':'›'}</Text>
    </Pressable>
    {showPerformance&&<NativeExpertPerformance key={sessionRenderKey} token={token}/>}
    
    {menuRow('📄','Vaka Kabul Kurallarını Oku',()=>{void (async()=>{try{const value=await getExpertRules(token);if(mounted.current&&scope.current===sessionRenderKey){setRules(value);setRulesConsent(false)}}catch(e){if(mounted.current&&scope.current===sessionRenderKey)setError(e instanceof Error?e.message:'Kurallar alınamadı.')}})()})}
    
    {menuRow('✏️',data.expert?'Uzman Profilini Düzenle':'Uzman Olarak Başvur',()=>{setEditor(value=>!value);setPurpose(null);setFile(undefined);setError('')})}
    
    {data.expert&&data.expert.application_status!=='SUBMITTED'&&<>{menuRow('📄','Uzmanlık Belgesini Güncelle',()=>openDocument('expert'))}</>}
    {!!expertData?.credential_document_name&&<>{menuRow('📄','Uzmanlık Belgesini Görüntüle',()=>void viewDocument('expert'))}</>}
    {data.expert?.verification_status==='VERIFIED'&&onPublicProfile&&menuRow('👁','Yayınlanan Profilimi Gör',onPublicProfile)}
    {/* V86: kullanıcı isteği — uzmanlık profili ayarlarına Kaydedilen
        Gönderiler alanı: bookmark ikonuyla kaydedilen gönderiler. */}
    {onSavedPosts&&menuRow('🔖','Kaydedilen Gönderiler',onSavedPosts)}
   </>:<View style={s.centerRow}>{button('Uzman Olarak Başvur',()=>{setEditor(value=>!value);setPurpose(null);setFile(undefined);setError('')},false,'primary')}</View>}
  </>:<Text style={s.meta}>Uzman Diş Hekimi, Dr. Öğr. Üyesi, Doç. Dr. veya Prof. Dr. unvanı ve ayrıca uzmanlık belgesi onayı gerekir.</Text>}
 </View>
 {editor&&<View style={s.expertCard}>
  {cardHeader('Uzman Başvuru ve Profil Bilgileri')}
  {!photoPresent&&<Text style={s.error}>Başvurmadan önce Profilim ekranından yüzünüzün net göründüğü profil fotoğrafınızı ekleyin.</Text>}
  {field('phone','Telefon numarası')}
  <Text style={s.meta}>{data.sms_enabled?'Telefon doğrulaması hizmetin mevcut kurallarına tabidir.':'Telefon kaydedilir; SMS sağlayıcısı etkin değilken doğrulandı gösterilmez.'}</Text>
  <Text style={s.label}>Branş</Text>
  <View style={s.options}>{data.specialties.map(value=><Pressable accessibilityRole="radio" accessibilityState={{checked:draft.specialty===value}} disabled={busy||uncertain} key={value} onPress={()=>setDraft(v=>({...v,specialty:value}))} style={[s.chip,draft.specialty===value&&s.chipSelected]}><Text style={draft.specialty===value?s.chipTextSelected:s.chipText}>{value}</Text></Pressable>)}</View>
  {field('institution','Kurum')}
  {field('bio','Hakkında',true)}
  {field('orcid_url','ORCID iD')}
  <Text style={s.meta}>ORCID kimliği yayın sahipliğini tek başına doğrulamaz.</Text>
  {field('publications_text','Yayınlar / tezler',true)}
  <Text style={s.meta}>Her satıra bir yayın, DOI veya bağlantı. Bu alan kullanıcı beyanıdır.</Text>
  {field('consultation_price','Danışmanlık ücreti')}
  <Text style={s.meta}>Minimum {data.minimum_price} TL. Branş veya belge değişikliği yeniden inceleme gerektirir ve yeni vaka kabulünü kapatır.</Text>
  {!data.expert?.credential_document_name&&button('Uzmanlık Belgesi Seç',()=>void pick(10),false,'outline')}
  {file&&<Text style={s.meta}>Seçilen: {file.name}</Text>}
  {button('Uzman Profilini Kaydet',()=>void perform(()=>saveExpertProfile(token,draft,file)),!photoPresent||!draft.phone||draft.consultation_price<data.minimum_price||!data.expert?.credential_document_name&&!file,'primary')}
  {button('Düzenlemeyi Kapat',()=>{setEditor(false);setFile(undefined)})}
 </View>}
 {purpose&&<View style={s.expertCard}>
  {cardHeader(purpose==='membership'?'Üyelik Belgesi':purpose==='title'?'Unvan Belgesi':'Uzmanlık Belgesi')}
  <Text style={s.meta}>PDF/JPG/PNG · en fazla {purpose==='membership'?5:10} MB. Yalnızca size ait resmi belgeyi gönderin.</Text>
  {purpose==='expert'&&<Text style={s.meta}>Yeni belge profilinizi tekrar incelemeye alır; yeni vaka kabulü kapanır.</Text>}
  {purpose==='membership'&&<><View style={{gap:8}}>{data.document_types.map(type=><Pressable key={type.key} accessibilityRole="radio" accessibilityState={{checked:documentType===type.key}} disabled={busy||uncertain} onPress={()=>setDocumentType(type.key)} style={[s.chipRect,documentType===type.key&&s.chipSelected]}><Text style={s.label}>{type.label}</Text><Text style={s.chipDescription}>{type.description}</Text></Pressable>)}</View><Pressable accessibilityRole="checkbox" accessibilityState={{checked:consent}} disabled={busy||uncertain} onPress={()=>setConsent(v=>!v)}><Text style={s.meta}>{consent?'☑':'☐'} Belgenin bana ait olduğunu ve bilgilerimin doğruluğunu onaylıyorum.</Text></Pressable></>}
  {button('Belge Seç',()=>void pick(purpose==='membership'?5:10),false,'outline')}
  {file&&<Text style={s.meta}>Seçilen: {file.name}</Text>}
  {button('Belgeyi İncelemeye Gönder',()=>void perform(()=>uploadProfessionalDocument(token,purpose,file!,documentType,consent)),!file||purpose==='membership'&&!consent,'primary')}
  {button('Belge İşlemini Kapat',()=>{setPurpose(null);setFile(undefined)})}
 </View>}
 {rules&&<View style={s.expertCard}>
  {cardHeader('Yeni Vaka Kabul Kuralları')}
  <Text style={s.meta}>{rules.text}</Text>
  {rules.blocked_until&&<Text style={s.error}>Yeni vaka kısıtlaması: {new Date(rules.blocked_until).toLocaleString('tr-TR')}</Text>}
  {rules.accepted?<Text style={s.meta}>Güncel kurallar onaylandı.</Text>:<><Pressable accessibilityRole="checkbox" accessibilityState={{checked:rulesConsent}} disabled={busy||uncertain} onPress={()=>setRulesConsent(v=>!v)}><Text style={s.meta}>{rulesConsent?'☑':'☐'} Kuralları okudum ve anladım.</Text></Pressable>{button('Kuralları Onayla',()=>void perform(async()=>{await acceptExpertRules(token,rules.version);const next=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey)setRules({...rules,accepted:true});return next}),!rulesConsent,'primary')}</>}
  {button('Kuralları Kapat',()=>setRules(null))}
 </View>}
 {busy&&<View style={{alignItems:'center',paddingVertical:6}}><ActivityIndicator/></View>}
 {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
 {!!notice&&<Text accessibilityRole="alert" style={s.meta}>{notice}</Text>}
 {uncertain&&<><Text style={s.error}>İşlem sonucu belirsiz. Aynı belgeyi tekrar göndermeden önce sunucudaki başvuru durumunu kontrol edin.</Text><Pressable accessibilityRole="button" disabled={busy} onPress={()=>void load()} style={[s.button,s.buttonOutline]}><Text style={s.actionOutline}>Başvuru Durumunu Kontrol Et</Text></Pressable></>}
 </ScrollView>;
 // ============ mode='professional' / 'all' — Profilim ekranı (V28'in aynısı) ============
 return <View style={{gap:12}}>{mode!==('expert' as typeof mode)&&<>
 <View style={s.card}>
  <Text style={s.meta}>Mevcut unvan: {data.current_title||'Belirtilmedi'}</Text>
  <Text style={s.meta}>Mesleki durumunuz ana ekran öncelikleri düzenler. Mevcut kayıtlarınız korunur.</Text>
  <View style={s.options}>{data.titles.map(value=><Pressable key={value} accessibilityRole="radio" accessibilityState={{checked:title===value}} disabled={busy||uncertain} onPress={()=>setTitle(value)} style={[s.chip,title===value&&s.chipSelected]}><Text style={title===value?s.chipTextSelected:s.chipText}>{value}</Text></Pressable>)}</View>
  {button('Mesleki Durumu Kaydet',()=>Alert.alert('Mesleki durum değişikliği','Ana ekran öncelikleri değişir; mevcut kayıtlar korunur. Doğrulanmış uzman unvanı için yeni belge ve yönetici onayı gerekebilir.',[{text:'Vazgeç',style:'cancel'},{text:'Onayla',onPress:()=>void perform(()=>changeProfessionalTitle(token,title))}]),title===data.current_title||!title,'primary')}
 </View>
 <View style={s.card}>
  {badge(membershipLabels[data.membership.status],badgeTone(data.membership.status))}
  {!!data.membership.reason&&<Text style={s.meta}>{data.membership.reason}</Text>}
  {!!data.membership.label&&<Text style={s.meta}>{data.membership.label}</Text>}
  <Text style={s.meta}>Üyelik belgesi onayı uzman yetkisi vermez.</Text>
  {!['PENDING','VERIFIED'].includes(data.membership.status)&&button('Üyelik Belgesi Gönder',()=>openDocument('membership'),false,'primary')}
  {['PENDING','VERIFIED','REJECTED'].includes(data.membership.status)&&button('Üyelik Belgesini Görüntüle',()=>void viewDocument('membership'))}
 </View>
 {data.title_change&&<View style={s.card}>
  {cardHeader('Yeni unvan: '+data.title_change.requested_title)}
  <Text style={s.meta}>{data.title_change.status==='PENDING_REVIEW'?'Belge inceleniyor. Mevcut doğrulanmış unvanınız korunur.':data.title_change.status==='REJECTED'?'Unvan onaylanmadı; belgenizi yeniden gönderebilirsiniz.':'Yeni unvan için belge gönderin.'}</Text>
  {!!data.title_change.reason&&<Text style={s.meta}>{data.title_change.reason}</Text>}
  {data.title_change.status!=='PENDING_REVIEW'&&button('Unvan Belgesi Gönder',()=>openDocument('title'),false,'primary')}
  {!!data.title_change.document_name&&button('Yüklenen Unvan Belgesini Görüntüle',()=>void viewDocument('title'))}
 </View>}
 </>}
 {mode!=='professional'&&<View style={s.card}>
  {cardHeader('Uzman profilim')}
  {data.eligible?<>
   {badge(data.expert?applicationLabels[data.expert.application_status]:'Uzman başvurunuzu oluşturun.',data.expert?badgeTone(data.expert.application_status):'blue')}
   {data.expert&&badge('Müsaitlik: '+availabilityLabel(data.expert.availability),data.expert.availability==='AVAILABLE'?'green':data.expert.availability==='BUSY'?'red':'blue')}
   {data.expert&&<><NativeExpertPerformance key={sessionRenderKey} token={token}/>{button('Vaka Kabul Kurallarını Oku',()=>{void (async()=>{try{const value=await getExpertRules(token);if(mounted.current&&scope.current===sessionRenderKey){setRules(value);setRulesConsent(false)}}catch(e){if(mounted.current&&scope.current===sessionRenderKey)setError(e instanceof Error?e.message:'Kurallar alınamadı.')}})()})}{button('Müsait Olarak Ayarla',()=>void perform(()=>changeExpertAvailability(token,'AVAILABLE')),data.expert.verification_status!=='VERIFIED'||!data.expert.specialty_verified,'outline')}{button('Meşgul Olarak Ayarla',()=>void perform(()=>changeExpertAvailability(token,'BUSY')),false,'outline')}</>}
   {button(data.expert?'Uzman Profilimi Düzenle':'Uzman Olarak Başvur',()=>{setEditor(value=>!value);setPurpose(null);setFile(undefined);setError('')},false,'primary')}
   {data.expert&&data.expert.application_status!=='SUBMITTED'&&button('Uzmanlık Belgesini Güncelle',()=>openDocument('expert'))}
   {!!data.expert?.credential_document_name&&button('Uzmanlık Belgesini Görüntüle',()=>void viewDocument('expert'))}
   {data.expert?.verification_status==='VERIFIED'&&onPublicProfile&&button('Yayınlanan Profilimi Gör',onPublicProfile)}
  </>:<Text style={s.meta}>Uzman Diş Hekimi, Dr. Öğr. Üyesi, Doç. Dr. veya Prof. Dr. unvanı ve ayrıca uzmanlık belgesi onayı gerekir.</Text>}
 </View>}
 {editor&&<View style={s.card}>
  {cardHeader('Uzman Başvuru ve Profil Bilgileri')}
  {!photoPresent&&<Text style={s.error}>Başvurmadan önce üst bölümden yüzünüzün net göründüğü profil fotoğrafınızı ekleyin.</Text>}
  {field('phone','Telefon numarası')}
  <Text style={s.meta}>{data.sms_enabled?'Telefon doğrulaması hizmetin mevcut kurallarına tabidir.':'Telefon kaydedilir; SMS sağlayıcısı etkin değilken doğrulandı gösterilmez.'}</Text>
  <Text style={s.label}>Branş</Text>
  <View style={s.options}>{data.specialties.map(value=><Pressable accessibilityRole="radio" accessibilityState={{checked:draft.specialty===value}} disabled={busy||uncertain} key={value} onPress={()=>setDraft(v=>({...v,specialty:value}))} style={[s.chip,draft.specialty===value&&s.chipSelected]}><Text style={draft.specialty===value?s.chipTextSelected:s.chipText}>{value}</Text></Pressable>)}</View>
  {field('institution','Kurum')}
  {field('bio','Hakkında',true)}
  {field('orcid_url','ORCID iD')}
  <Text style={s.meta}>ORCID kimliği yayın sahipliğini tek başına doğrulamaz.</Text>
  {field('publications_text','Yayınlar / tezler',true)}
  <Text style={s.meta}>Her satıra bir yayın, DOI veya bağlantı. Bu alan kullanıcı beyanıdır.</Text>
  {field('consultation_price','Danışmanlık ücreti')}
  <Text style={s.meta}>Minimum {data.minimum_price} TL. Branş veya belge değişikliği yeniden inceleme gerektirir ve yeni vaka kabulünü kapatır.</Text>
  {!data.expert?.credential_document_name&&button('Uzmanlık Belgesi Seç',()=>void pick(10),false,'outline')}
  {file&&<Text style={s.meta}>Seçilen: {file.name}</Text>}
  {button('Uzman Profilini Kaydet',()=>void perform(()=>saveExpertProfile(token,draft,file)),!photoPresent||!draft.phone||draft.consultation_price<data.minimum_price||!data.expert?.credential_document_name&&!file,'primary')}
  {button('Düzenlemeyi Kapat',()=>{setEditor(false);setFile(undefined)})}
 </View>}
 {purpose&&<View style={s.card}>
  {cardHeader(purpose==='membership'?'Üyelik Belgesi':purpose==='title'?'Unvan Belgesi':'Uzmanlık Belgesi')}
  <Text style={s.meta}>PDF/JPG/PNG · en fazla {purpose==='membership'?5:10} MB. Yalnızca size ait resmi belgeyi gönderin.</Text>
  {purpose==='expert'&&<Text style={s.meta}>Yeni belge profilinizi tekrar incelemeye alır; yeni vaka kabulü kapanır.</Text>}
  {purpose==='membership'&&<><View style={{gap:8}}>{data.document_types.map(type=><Pressable key={type.key} accessibilityRole="radio" accessibilityState={{checked:documentType===type.key}} disabled={busy||uncertain} onPress={()=>setDocumentType(type.key)} style={[s.chipRect,documentType===type.key&&s.chipSelected]}><Text style={s.label}>{type.label}</Text><Text style={s.chipDescription}>{type.description}</Text></Pressable>)}</View><Pressable accessibilityRole="checkbox" accessibilityState={{checked:consent}} disabled={busy||uncertain} onPress={()=>setConsent(v=>!v)}><Text style={s.meta}>{consent?'☑':'☐'} Belgenin bana ait olduğunu ve bilgilerimin doğruluğunu onaylıyorum.</Text></Pressable></>}
  {button('Belge Seç',()=>void pick(purpose==='membership'?5:10),false,'outline')}
  {file&&<Text style={s.meta}>Seçilen: {file.name}</Text>}
  {button('Belgeyi İncelemeye Gönder',()=>void perform(()=>uploadProfessionalDocument(token,purpose,file!,documentType,consent)),!file||purpose==='membership'&&!consent,'primary')}
  {button('Belge İşlemini Kapat',()=>{setPurpose(null);setFile(undefined)})}
 </View>}
 {rules&&<View style={s.card}>
  {cardHeader('Yeni Vaka Kabul Kuralları')}
  <Text style={s.meta}>{rules.text}</Text>
  {rules.blocked_until&&<Text style={s.error}>Yeni vaka kısıtlaması: {new Date(rules.blocked_until).toLocaleString('tr-TR')}</Text>}
  {rules.accepted?<Text style={s.meta}>Güncel kurallar onaylandı.</Text>:<><Pressable accessibilityRole="checkbox" accessibilityState={{checked:rulesConsent}} disabled={busy||uncertain} onPress={()=>setRulesConsent(v=>!v)}><Text style={s.meta}>{rulesConsent?'☑':'☐'} Kuralları okudum ve anladım.</Text></Pressable>{button('Kuralları Onayla',()=>void perform(async()=>{await acceptExpertRules(token,rules.version);const next=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey)setRules({...rules,accepted:true});return next}),!rulesConsent,'primary')}</>}
  {button('Kuralları Kapat',()=>setRules(null))}
 </View>}
 {busy&&<View style={{alignItems:'center',paddingVertical:6}}><ActivityIndicator/></View>}
 {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
 {!!notice&&<Text accessibilityRole="alert" style={s.meta}>{notice}</Text>}
 {uncertain&&<><Text style={s.error}>İşlem sonucu belirsiz. Aynı belgeyi tekrar göndermeden önce sunucudaki başvuru durumunu kontrol edin.</Text><Pressable accessibilityRole="button" disabled={busy} onPress={()=>void load()} style={[s.button,s.buttonOutline]}><Text style={s.actionOutline}>Başvuru Durumunu Kontrol Et</Text></Pressable></>}
 </View>;
}
const s=StyleSheet.create({
 page:{flex:1,backgroundColor:'#F5F7FA'},
 expertContent:{paddingHorizontal:0,paddingTop:0,paddingBottom:44},
 expertEmpty:{paddingVertical:24,paddingHorizontal:16,gap:12,alignItems:'stretch'},
 expertCard:{backgroundColor:'#FFFFFF',borderRadius:12,borderWidth:1,borderColor:'#E5EAF0',padding:16,gap:12,marginBottom:12,marginHorizontal:0},
 availabilityRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:13,paddingHorizontal:14,borderRadius:12,borderWidth:1,borderColor:'#E5EAF0',backgroundColor:'#FFFFFF',marginBottom:10},
 availabilityOn:{fontSize:13,fontWeight:'800',color:'#0E7A38'},
 availabilityOff:{fontSize:13,fontWeight:'800',color:'#B42318'},
 row:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:13,paddingHorizontal:14,borderRadius:12,borderWidth:1,borderColor:'#E5EAF0',backgroundColor:'#FFFFFF',marginBottom:10},
 rowIcon:{fontSize:18},
 rowLabel:{flex:1,fontSize:15.5,fontWeight:'700',color:'#102033'},
 chev:{fontSize:20,fontWeight:'800',color:'#98A6B8'},

 centerRow:{paddingVertical:8},
 empty:{paddingVertical:24,gap:12,alignItems:'stretch'},
 card:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#E5EAF0',borderRadius:16,padding:16,gap:12},
 title:{fontSize:16,fontWeight:'800',color:'#102033'},
 titleBar:{width:26,height:3,borderRadius:2,backgroundColor:'#0878F9',marginTop:4},
 meta:{fontSize:14,lineHeight:21,color:'#53657B'},
 label:{fontWeight:'700',color:'#102033',marginBottom:6},
 badge:{alignSelf:'flex-start',borderRadius:999,paddingHorizontal:11,paddingVertical:5,marginBottom:8},
 badgeText:{fontSize:12.5,fontWeight:'800',lineHeight:17},
 options:{flexDirection:'row',flexWrap:'wrap',gap:8},
 chip:{paddingVertical:9,paddingHorizontal:14,borderWidth:1,borderColor:'#DCE3EB',borderRadius:999,backgroundColor:'#FFFFFF'},
 chipSelected:{backgroundColor:'#E8F0FF',borderColor:'#1769AA'},
 chipText:{fontSize:13.5,color:'#40566E'},
 chipTextSelected:{fontSize:13.5,color:'#123C66',fontWeight:'800'},
 chipRect:{padding:12,borderWidth:1,borderColor:'#DCE3EB',borderRadius:12,backgroundColor:'#FFFFFF',gap:4},
 chipDescription:{fontSize:12.5,lineHeight:18,color:'#53657B'},
 button:{padding:13,minHeight:46,borderRadius:12,backgroundColor:'#E8F0FF',alignItems:'center',justifyContent:'center'},
 buttonPrimary:{backgroundColor:'#071B35'},
 buttonOutline:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#BFD3EA'},
 action:{color:'#1769AA',fontWeight:'800',textAlign:'center'},
 actionPrimary:{color:'#FFFFFF',fontWeight:'800',textAlign:'center'},
 actionOutline:{color:'#123C66',fontWeight:'800',textAlign:'center'},
 input:{borderWidth:1,borderColor:'#DCE3EB',borderRadius:12,padding:12,minHeight:48,color:'#102033',backgroundColor:'#FBFDFF'},
 error:{color:'#B42318',lineHeight:21}
});
