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
// V29 görünümü (fotodaki hedef): akordeon kart listesi + yeşil Müsaitlik toggle'ı + menü satırları.
// Aynı API çağrıları, aynı onay akışları ve aynı erişilebilirlik etiketleri korunur.
const badgeTones:Record<string,'green'|'amber'|'red'|'blue'>={VERIFIED:'green',APPROVED:'green',PENDING:'amber',SUBMITTED:'amber',PENDING_REVIEW:'amber',STALE:'amber',REJECTED:'red',BUSY:'red',NONE:'blue',SCHEDULED:'blue'};
const badgePalette:Record<'green'|'amber'|'red'|'blue'|'gray',{bg:string;fg:string}>={green:{bg:'#E8F5EC',fg:'#0E7A38'},amber:{bg:'#FCF2DC',fg:'#8A5A00'},red:{bg:'#FBE9E7',fg:'#B42318'},blue:{bg:'#E8F0FF',fg:'#1769AA'},gray:{bg:'#EEF2F7',fg:'#53657B'}};
type BadgeTone=keyof typeof badgePalette;
const badgeTone=(status?:string|null):BadgeTone=>badgeTones[String(status||'')]||'gray';
const availabilityLabel=(availability:string)=>availability==='AVAILABLE'?'Müsait':availability==='BUSY'?'Meşgul':availability==='SCHEDULED'?'Randevulu':'Pasif';
export default function NativeProfessional({token,onChanged,onPublicProfile,onBusyChanged,mode='all',hasPhoto}:{token:string;onChanged:()=>void;onPublicProfile?:()=>void;onBusyChanged?:(busy:boolean)=>void;mode?:'all'|'professional'|'expert';hasPhoto?:boolean}){
 const sessionRenderKey=useSessionRenderKey(token);
 const [state,setState]=useState<{scopeKey:string;data:Professional}|null>(null),[loading,setLoading]=useState(true),[refreshing,setRefreshing]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[uncertain,setUncertain]=useState(false),[title,setTitle]=useState(''),[editor,setEditor]=useState(false),[draft,setDraft]=useState<ExpertDraft>(emptyDraft),[purpose,setPurpose]=useState<'membership'|'title'|'expert'|null>(null),[file,setFile]=useState<DocumentChoice|undefined>(),[documentType,setDocumentType]=useState(''),[consent,setConsent]=useState(false),[rules,setRules]=useState<ExpertRules|null>(null),[rulesConsent,setRulesConsent]=useState(false),[showPerformance,setShowPerformance]=useState(false);
 const mounted=useRef(true),scope=useRef(sessionRenderKey),generation=useRef(0),lock=useRef(false),changed=useRef(onChanged);scope.current=sessionRenderKey;changed.current=onChanged;
 useEffect(()=>{onBusyChanged?.(busy);return()=>onBusyChanged?.(false)},[busy,onBusyChanged]);
 useEffect(()=>()=>{if(file?.uri&&FileSystem.cacheDirectory&&file.uri.startsWith(FileSystem.cacheDirectory))void FileSystem.deleteAsync(file.uri,{idempotent:true}).catch(()=>{})},[file]);
 const {lastEvent}=useRealtime();const data=state?.scopeKey===sessionRenderKey?state.data:null;const photoPresent=data?.has_photo||hasPhoto===true;
 const accept=useCallback((data:Professional)=>{setState({scopeKey:sessionRenderKey,data});setTitle(data.current_title);setDocumentType(data.document_types[0]?.key||'');setDraft({...emptyDraft,specialty:data.specialties[0]||'',consultation_price:data.minimum_price,...Object.fromEntries(Object.keys(emptyDraft).map(key=>[key,(data.expert as any)?.[key]??(key==='specialty'?data.specialties[0]:key==='consultation_price'?data.minimum_price:'')]))} as ExpertDraft)},[sessionRenderKey]);
 const load=useCallback(async()=>{const seq=++generation.current;setLoading(true);try{const value=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq){accept(value);setError('')}}catch(e){if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setError(e instanceof Error?e.message:'Profil bilgileri alınamadı.')}finally{if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setLoading(false)}},[token,accept,sessionRenderKey]);
 // V29: aşağı çekme yenilemesi — ayrı bir "Yenile" butonu yok; sayfa çekilince tazelenir (fotodaki akış).
 const pullRefresh=useCallback(async()=>{if(lock.current)return;const seq=++generation.current;setRefreshing(true);try{const value=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq){accept(value);setError('')}}catch(e){if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setError(e instanceof Error?e.message:'Profil bilgileri alınamadı.')}finally{if(mounted.current&&scope.current===sessionRenderKey&&generation.current===seq)setRefreshing(false)}},[token,accept,sessionRenderKey]);
 useEffect(()=>{mounted.current=true;lock.current=false;setState(null);setBusy(false);setUncertain(false);setEditor(false);setPurpose(null);setFile(undefined);setConsent(false);setRules(null);setRulesConsent(false);setShowPerformance(false);setNotice('');setError('');void load();return()=>{mounted.current=false;generation.current++}},[load]);
 useEffect(()=>{const listener=AppState.addEventListener('change',value=>{if(value==='active'&&!lock.current&&!editor&&!purpose)void load()});return()=>listener.remove()},[load,editor,purpose]);
 useEffect(()=>{if(lastEvent&&!lock.current&&!editor&&!purpose&&['MEMBERSHIP_UPDATED','MEMBERSHIP_SUBMITTED','PROFILE_PHOTO_UPDATED','PROFILE_UPDATED','EXPERT_PROFILE_UPDATED','EXPERT_TITLE_CHANGE_REVIEWED'].includes(String(lastEvent.event_type||lastEvent.type)))void load()},[lastEvent,load,editor,purpose]);
 usePreventRemove(busy,()=>Alert.alert('İşlem sürüyor','Sunucu sonucu gelene kadar bu ekranda kalın.'));
 async function perform(work:()=>Promise<Professional>){if(lock.current||uncertain)return;lock.current=true;generation.current++;setBusy(true);setError('');setNotice('');try{const next=await work();if(!mounted.current||scope.current!==sessionRenderKey)return;accept(next);setPurpose(null);setFile(undefined);setConsent(false);setEditor(false);setNotice('İşlem sunucuda kaydedildi.');changed.current()}catch(e){if(mounted.current&&scope.current===sessionRenderKey){setError(e instanceof Error?e.message:'İşlem doğrulanamadı.');const status=(e as {status?:number})?.status;if(!status||status===408||status>=500)setUncertain(true)}}finally{if(mounted.current&&scope.current===sessionRenderKey){lock.current=false;setBusy(false);setLoading(false)}}}
 async function pick(maxMB:number){if(lock.current||uncertain)return;try{const result=await DocumentPicker.getDocumentAsync({type:['application/pdf','image/jpeg','image/png'],multiple:false,copyToCacheDirectory:true});if(!mounted.current||scope.current!==sessionRenderKey||result.canceled)return;const selected=result.assets[0];checkDocument(selected,maxMB);setFile(selected);setError('')}catch(e){if(mounted.current&&scope.current===sessionRenderKey)setError(e instanceof Error?e.message:'Belge seçilemedi.')}}
 const badge=(label:string,tone:BadgeTone)=><View style={[s.badge,{backgroundColor:badgePalette[tone].bg}]}><Text style={[s.badgeText,{color:badgePalette[tone].fg}]}>{label}</Text></View>;
 const field=(key:keyof ExpertDraft,label:string,multiline=false)=> <View><Text style={s.label}>{label}</Text><TextInput accessibilityLabel={label} value={String(draft[key])} editable={!busy&&!uncertain} onChangeText={value=>setDraft(previous=>({...previous,[key]:key==='consultation_price'?Number(value.replace(/\D/g,'')):value}))} multiline={multiline} keyboardType={key==='consultation_price'?'number-pad':key==='phone'?'phone-pad':'default'} style={[s.input,multiline&&{minHeight:86,textAlignVertical:'top'}]} autoCapitalize={key==='orcid_url'?'none':'sentences'}/></View>;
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
 // Foto tasarımı: satır ikonu + metin + sağda chevron; alt menü satırları bu bileşenle çıkar.
 const menuRow=(icon:string,label:string,action:()=>void,disabled=false)=><Pressable accessibilityRole="button" accessibilityLabel={label} disabled={busy||uncertain||disabled} onPress={action} style={[s.menuRow,(busy||uncertain||disabled)&&{opacity:.45}]}><Text style={s.menuIcon}>{icon}</Text><Text style={s.menuLabel}>{label}</Text><Text style={s.chevron}>›</Text></Pressable>;
 const expertData=data?.expert;
 const availabilityOn=expertData?.availability==='AVAILABLE';
 if(!data)return <ScrollView style={s.page} contentContainerStyle={s.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void pullRefresh()}/>}><View style={s.empty}>{loading&&!refreshing?<ActivityIndicator/>:<>{!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}<Text style={s.meta}>Sayfayı aşağı çekerek yenileyebilirsiniz.</Text></>}</View></ScrollView>;
 return <ScrollView style={s.page} contentContainerStyle={s.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void pullRefresh()} tintColor="#1769AA"/>}>
 {mode!=='expert'&&<>
 <View style={s.card}>
  <Text style={s.meta}>Mevcut unvan: {data.current_title||'Belirtilmedi'}</Text>
  <Text style={s.meta}>Mesleki durumunuz ana ekran öncelikleri düzenler. Mevcut kayıtlarınız korunur.</Text>
  <View style={s.options}>{data.titles.map(value=><Pressable key={value} accessibilityRole="radio" accessibilityState={{checked:title===value}} disabled={busy||uncertain} onPress={()=>setTitle(value)} style={[s.chip,title===value&&s.chipSelected]}><Text style={title===value?s.chipTextSelected:s.chipText}>{value}</Text></Pressable>)}</View>
  <Pressable accessibilityRole="button" accessibilityLabel="Mesleki Durumu Kaydet" disabled={busy||uncertain||title===data.current_title||!title} onPress={()=>Alert.alert('Mesleki durum değişikliği','Ana ekran öncelikleri değişir; mevcut kayıtlar korunur. Doğrulanmış uzman unvanı için yeni belge ve yönetici onayı gerekebilir.',[{text:'Vazgeç',style:'cancel'},{text:'Onayla',onPress:()=>void perform(()=>changeProfessionalTitle(token,title))}])} style={[s.button,s.buttonPrimary,(busy||uncertain||title===data.current_title||!title)&&{opacity:.45}]}><Text style={s.actionPrimary}>Mesleki Durumu Kaydet</Text></Pressable>
 </View>
 <View style={s.card}>
  {badge(membershipLabels[data.membership.status],badgeTone(data.membership.status))}
  {!!data.membership.reason&&<Text style={s.meta}>{data.membership.reason}</Text>}
  {!!data.membership.label&&<Text style={s.meta}>{data.membership.label}</Text>}
  <Text style={s.meta}>Üyelik belgesi onayı uzman yetkisi vermez.</Text>
  {!['PENDING','VERIFIED'].includes(data.membership.status)&&<Pressable accessibilityRole="button" accessibilityLabel="Üyelik Belgesi Gönder" disabled={busy||uncertain} onPress={()=>openDocument('membership')} style={[s.button,s.buttonPrimary,(busy||uncertain)&&{opacity:.45}]}><Text style={s.actionPrimary}>Üyelik Belgesi Gönder</Text></Pressable>}
  {['PENDING','VERIFIED','REJECTED'].includes(data.membership.status)&&menuRow('📄','Üyelik Belgesini Görüntüle',()=>void viewDocument('membership'))}
 </View>
 {data.title_change&&<View style={s.card}>
  <Text style={s.cardTitle}>Yeni unvan: {data.title_change.requested_title}</Text>
  <Text style={s.meta}>{data.title_change.status==='PENDING_REVIEW'?'Belge inceleniyor. Mevcut doğrulanmış unvanınız korunur.':data.title_change.status==='REJECTED'?'Unvan onaylanmadı; belgenizi yeniden gönderebilirsiniz.':'Yeni unvan için belge gönderin.'}</Text>
  {!!data.title_change.reason&&<Text style={s.meta}>{data.title_change.reason}</Text>}
  {data.title_change.status!=='PENDING_REVIEW'&&menuRow('📄','Unvan Belgesi Gönder',()=>openDocument('title'))}
  {!!data.title_change.document_name&&menuRow('📄','Yüklenen Unvan Belgesini Görüntüle',()=>void viewDocument('title'))}
 </View>}
 </>}
 {mode!=='professional'&&<View style={s.card}>
  <Text style={s.cardTitle}>Uzman profilim</Text>
  <View style={s.titleBar}/>
  {data.eligible?<>
   {badge(data.expert?applicationLabels[data.expert.application_status]:'Uzman başvurunuzu oluşturun.',data.expert?badgeTone(data.expert.application_status):'blue')}
   {expertData?<>
    {/* Foto tasarımı: saat ikonu + "Müsaitlik Durumu" + yeşil durum etiketi + sağda yeşil aç/kapat anahtarı */}
    <View style={s.availabilityRow}>
     <Text style={s.menuIcon}>🕐</Text>
     <View style={{flex:1,gap:2}}>
      <Text style={s.menuLabel}>Müsaitlik Durumu</Text>
      <Text style={availabilityOn?s.availabilityOnText:s.availabilityOffText}>{availabilityLabel(expertData.availability)}</Text>
     </View>
     <Switch accessibilityLabel={availabilityOn?'Müsaitliği Kapat':'Müsaitliği Aç'} disabled={busy||uncertain||expertData.verification_status!=='VERIFIED'||!expertData.specialty_verified} onValueChange={()=>void perform(()=>changeExpertAvailability(token,availabilityOn?'BUSY':'AVAILABLE'))} trackColor={{false:'#D6DEE8',true:'#34C759'}} thumbColor="#FFFFFF" value={availabilityOn}/>
    </View>
    {/* Performans bölümü: akordeon açılınca istatistikler aşağıda görünür (fotodaki menü satırı) */}
    <Pressable accessibilityRole="button" accessibilityState={{expanded:showPerformance}} disabled={busy||uncertain} onPress={()=>setShowPerformance(v=>!v)} style={[s.menuRow,{backgroundColor:showPerformance?'#F4F8FD':'#FFFFFF'}]}>
     <Text style={s.menuIcon}>📈</Text><Text style={s.menuLabel}>Performansım ve Vaka Kabul Durumum</Text><Text style={s.chevron}>{showPerformance?'⌃':'›'}</Text>
    </Pressable>
    {showPerformance&&<NativeExpertPerformance key={sessionRenderKey} token={token}/>}
    {menuRow('📄','Vaka Kabul Kurallarını Oku',()=>{void (async()=>{try{const value=await getExpertRules(token);if(mounted.current&&scope.current===sessionRenderKey){setRules(value);setRulesConsent(false)}}catch(e){if(mounted.current&&scope.current===sessionRenderKey)setError(e instanceof Error?e.message:'Kurallar alınamadı.')}})()})}
    {menuRow('✏️',data.expert?'Uzman Profilini Düzenle':'Uzman Olarak Başvur',()=>{setEditor(value=>!value);setPurpose(null);setFile(undefined);setError('')})}
    {data.expert&&data.expert.application_status!=='SUBMITTED'&&menuRow('📄','Uzmanlık Belgesini Güncelle',()=>openDocument('expert'))}
    {!!expertData?.credential_document_name&&menuRow('📄','Uzmanlık Belgesini Görüntüle',()=>void viewDocument('expert'))}
    {data.expert?.verification_status==='VERIFIED'&&onPublicProfile&&menuRow('👁','Yayınlanan Profilimi Gör',onPublicProfile)}
   </>:<Pressable accessibilityRole="button" accessibilityLabel="Uzman Olarak Başvur" disabled={busy||uncertain} onPress={()=>{setEditor(value=>!value);setPurpose(null);setFile(undefined);setError('')}} style={[s.button,s.buttonPrimary,(busy||uncertain)&&{opacity:.45}]}><Text style={s.actionPrimary}>Uzman Olarak Başvur</Text></Pressable>}
  </>:<Text style={s.meta}>Uzman Diş Hekimi, Dr. Öğr. Üyesi, Doç. Dr. veya Prof. Dr. unvanı ve ayrıca uzmanlık belgesi onayı gerekir.</Text>}
 </View>}
 {editor&&<View style={s.card}>
  <Text style={s.cardTitle}>Uzman Başvuru ve Profil Bilgileri</Text>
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
  {!data.expert?.credential_document_name&&<Pressable accessibilityRole="button" accessibilityLabel="Uzmanlık Belgesi Seç" disabled={busy||uncertain} onPress={()=>void pick(10)} style={[s.button,s.buttonOutline,(busy||uncertain)&&{opacity:.45}]}><Text style={s.actionOutline}>Uzmanlık Belgesi Seç</Text></Pressable>}
  {file&&<Text style={s.meta}>Seçilen: {file.name}</Text>}
  <Pressable accessibilityRole="button" accessibilityLabel="Uzman Profilini Kaydet" disabled={busy||uncertain||!photoPresent||!draft.phone||draft.consultation_price<data.minimum_price||!data.expert?.credential_document_name&&!file} onPress={()=>void perform(()=>saveExpertProfile(token,draft,file))} style={[s.button,s.buttonPrimary,(busy||uncertain||!photoPresent||!draft.phone||draft.consultation_price<data.minimum_price||!data.expert?.credential_document_name&&!file)&&{opacity:.45}]}><Text style={s.actionPrimary}>Uzman Profilini Kaydet</Text></Pressable>
  {menuRow('✕','Düzenlemeyi Kapat',()=>{setEditor(false);setFile(undefined)})}
 </View>}
 {purpose&&<View style={s.card}>
  <Text style={s.cardTitle}>{purpose==='membership'?'Üyelik Belgesi':purpose==='title'?'Unvan Belgesi':'Uzmanlık Belgesi'}</Text>
  <Text style={s.meta}>PDF/JPG/PNG · en fazla {purpose==='membership'?5:10} MB. Yalnızca size ait resmi belgeyi gönderin.</Text>
  {purpose==='expert'&&<Text style={s.meta}>Yeni belge profilinizi tekrar incelemeye alır; yeni vaka kabulü kapanır.</Text>}
  {purpose==='membership'&&<><View style={{gap:8}}>{data.document_types.map(type=><Pressable key={type.key} accessibilityRole="radio" accessibilityState={{checked:documentType===type.key}} disabled={busy||uncertain} onPress={()=>setDocumentType(type.key)} style={[s.chipRect,documentType===type.key&&s.chipSelected]}><Text style={s.label}>{type.label}</Text><Text style={s.chipDescription}>{type.description}</Text></Pressable>)}</View><Pressable accessibilityRole="checkbox" accessibilityState={{checked:consent}} disabled={busy||uncertain} onPress={()=>setConsent(v=>!v)}><Text style={s.meta}>{consent?'☑':'☐'} Belgenin bana ait olduğunu ve bilgilerimin doğruluğunu onaylıyorum.</Text></Pressable></>}
  <Pressable accessibilityRole="button" accessibilityLabel="Belge Seç" disabled={busy||uncertain} onPress={()=>void pick(purpose==='membership'?5:10)} style={[s.button,s.buttonOutline,(busy||uncertain)&&{opacity:.45}]}><Text style={s.actionOutline}>Belge Seç</Text></Pressable>
  {file&&<Text style={s.meta}>Seçilen: {file.name}</Text>}
  <Pressable accessibilityRole="button" accessibilityLabel="Belgeyi İncelemeye Gönder" disabled={busy||uncertain||!file||purpose==='membership'&&!consent} onPress={()=>void perform(()=>uploadProfessionalDocument(token,purpose,file!,documentType,consent))} style={[s.button,s.buttonPrimary,(busy||uncertain||!file||purpose==='membership'&&!consent)&&{opacity:.45}]}><Text style={s.actionPrimary}>Belgeyi İncelemeye Gönder</Text></Pressable>
  {menuRow('✕','Belge İşlemini Kapat',()=>{setPurpose(null);setFile(undefined)})}
 </View>}
 {rules&&<View style={s.card}>
  <Text style={s.cardTitle}>Yeni Vaka Kabul Kuralları</Text>
  <Text style={s.meta}>{rules.text}</Text>
  {rules.blocked_until&&<Text style={s.error}>Yeni vaka kısıtlaması: {new Date(rules.blocked_until).toLocaleString('tr-TR')}</Text>}
  {rules.accepted?<Text style={s.meta}>Güncel kurallar onaylandı.</Text>:<><Pressable accessibilityRole="checkbox" accessibilityState={{checked:rulesConsent}} disabled={busy||uncertain} onPress={()=>setRulesConsent(v=>!v)}><Text style={s.meta}>{rulesConsent?'☑':'☐'} Kuralları okudum ve anladım.</Text></Pressable><Pressable accessibilityRole="button" accessibilityLabel="Kuralları Onayla" disabled={busy||uncertain||!rulesConsent} onPress={()=>void perform(async()=>{await acceptExpertRules(token,rules.version);const next=await getProfessional(token);if(mounted.current&&scope.current===sessionRenderKey)setRules({...rules,accepted:true});return next})} style={[s.button,s.buttonPrimary,(busy||uncertain||!rulesConsent)&&{opacity:.45}]}><Text style={s.actionPrimary}>Kuralları Onayla</Text></Pressable></>}
  {menuRow('✕','Kuralları Kapat',()=>setRules(null))}
 </View>}
 {busy&&<View style={{alignItems:'center',paddingVertical:6}}><ActivityIndicator/></View>}
 {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
 {!!notice&&<Text accessibilityRole="alert" style={s.meta}>{notice}</Text>}
 {uncertain&&<><Text style={s.error}>İşlem sonucu belirsiz. Aynı belgeyi tekrar göndermeden önce sunucudaki başvuru durumunu kontrol edin.</Text><Pressable accessibilityRole="button" accessibilityLabel="Başvuru Durumunu Kontrol Et" disabled={busy} onPress={()=>void load()} style={[s.button,s.buttonOutline]}><Text style={s.actionOutline}>Başvuru Durumunu Kontrol Et</Text></Pressable></>}
 </ScrollView>;
}
const s=StyleSheet.create({
 page:{flex:1,backgroundColor:'#F1F4F8'},
 content:{padding:16,paddingBottom:44,gap:12},
 empty:{paddingVertical:24,gap:12,alignItems:'stretch'},
 card:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#E5EAF0',borderRadius:16,padding:16,gap:12},
 cardTitle:{fontSize:16,fontWeight:'800',color:'#102033'},
 titleBar:{width:26,height:3,borderRadius:2,backgroundColor:'#0878F9',marginTop:2},
 meta:{fontSize:14,lineHeight:21,color:'#53657B'},
 label:{fontWeight:'700',color:'#102033',marginBottom:6},
 badge:{alignSelf:'flex-start',borderRadius:999,paddingHorizontal:11,paddingVertical:5},
 badgeText:{fontSize:12.5,fontWeight:'800',lineHeight:17},
 options:{flexDirection:'row',flexWrap:'wrap',gap:8},
 chip:{paddingVertical:9,paddingHorizontal:14,borderWidth:1,borderColor:'#DCE3EB',borderRadius:999,backgroundColor:'#FFFFFF'},
 chipSelected:{backgroundColor:'#E8F0FF',borderColor:'#1769AA'},
 chipText:{fontSize:13.5,color:'#40566E'},
 chipTextSelected:{fontSize:13.5,color:'#123C66',fontWeight:'800'},
 chipRect:{padding:12,borderWidth:1,borderColor:'#DCE3EB',borderRadius:12,backgroundColor:'#FFFFFF',gap:4},
 chipDescription:{fontSize:12.5,lineHeight:18,color:'#53657B'},
 menuRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:13,paddingHorizontal:12,borderRadius:12,borderWidth:1,borderColor:'#E9EEF5',backgroundColor:'#FFFFFF'},
 menuIcon:{fontSize:18},
 menuLabel:{flex:1,fontSize:15,fontWeight:'700',color:'#102033'},
 chevron:{fontSize:20,fontWeight:'800',color:'#98A6B8'},
 availabilityRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:10,paddingHorizontal:12,borderRadius:12,backgroundColor:'#F4F8FD'},
 availabilityOnText:{fontSize:12.5,fontWeight:'800',color:'#0E7A38'},
 availabilityOffText:{fontSize:12.5,fontWeight:'800',color:'#B42318'},
 button:{padding:13,minHeight:46,borderRadius:12,alignItems:'center',justifyContent:'center'},
 buttonPrimary:{backgroundColor:'#071B35'},
 buttonOutline:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#BFD3EA'},
 actionPrimary:{color:'#FFFFFF',fontWeight:'800',textAlign:'center'},
 actionOutline:{color:'#123C66',fontWeight:'800',textAlign:'center'},
 input:{borderWidth:1,borderColor:'#DCE3EB',borderRadius:12,padding:12,minHeight:48,color:'#102033',backgroundColor:'#FBFDFF'},
 error:{color:'#B42318',lineHeight:21}
});
