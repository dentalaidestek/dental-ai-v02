import React,{useCallback,useEffect,useRef,useState} from 'react';
import {ActivityIndicator,Alert,BackHandler,Linking,Pressable,RefreshControl,ScrollView,StyleSheet,Text,TextInput,View} from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import {useIsFocused,useNavigation} from '@react-navigation/native';
import {ApiError} from './api';
import {activeBaseRoot} from './apiBase';
import {
 PostBlock,ServiceCatalogItem,SITE_COLORS as C,SiteTemplate,TEMPLATE_FALLBACKS,SERVICE_FALLBACKS,
 assetKeyFromSiteUrl,blocksToWritableText,writableTextToBlocks,
} from './siteBlocks';
import {
 BlogListView,ContentEditor,PreviewPost,SiteContentData,SitePreviewModal,TemplateGallery,Btn,WriteEditor,
} from './siteScreens';
import {useRealtime} from './realtime';
import {
 SiteAppointment,SiteContent,SiteOverview,SitePostRow,webBase,
 createSite,deleteSite,getSiteAppointments,getSiteContent,getSiteOverview,getSitePosts,getSiteTemplates,
 publishSite,refreshSiteAiText,requestSiteAiPostDraft,saveSiteContent,saveSitePost,setSiteAppointmentStatus,
 setSitePostStatus,siteUrl,uploadSiteImage,
} from './siteApi';

// V62: Web Sitem akışının TAMAMI uygulamada yürür — şablon galerisinden
// yayına kadar hiçbir adım tarayıcıya taşınamaz. Taslakken içerik, blog ve
// görseller düzenlenir; "Önizle" siteyi ekran ortasında açar; "Yayınla"
// /s/slug adresini canlıya alır. Web paneli ikincil kalır.

function friendlyError(e:unknown,fallback:string):string{
 if(e instanceof ApiError){
  if(e.status===401)return 'Oturumunuz sona erdi. Lütfen tekrar giriş yapın.';
  if(e.status===408||e.status>=500)return 'Bağlantı sorunu var. İnternet bağlantınızı kontrol edip tekrar deneyin.';
  if(e.message&&e.message!=='İstek başarısız.')return e.message;
 }
 return fallback;
}
function isUnavailable(e:unknown):boolean{
 // Eski sunucuda site uçları yoksa (404): bilgi kartı göster (hata kutusu değil).
 return e instanceof ApiError&&e.status===404;
}

const STATUS_LABEL:{[key:string]:string}={DRAFT:'Taslak',PUBLISHED:'Yayında',SUSPENDED:'Askıda'};
const DOMAIN_LABEL:{[key:string]:string}={NONE:'Yok',ORDERED:'Sipariş verildi',PAYMENT_SUBMITTED:'Ödeme bildirildi',APPROVED:'Ödeme onaylandı',ACTIVE:'Alan adı yayında',REJECTED:'Reddedildi'};

function contentToDraft(content:SiteContent):SiteContentData{
 const hero=content?.hero||{title:'',subtitle:'',cta_label:''};
 const contact=content?.contact||{phone:'',email:'',address:'',city:'',district:''};
 const social=content?.social||{instagram:'',whatsapp:''};
 const seo=content?.seo||{title:'',description:''};
 return{
  site_name:content?.site_name||'',
  hero:{title:hero.title||'',subtitle:hero.subtitle||'',cta_label:hero.cta_label||'Randevu Al'},
  about_title:content?.about_title||'Hakkımızda',
  about_text:content?.about_text||'',
  services:Array.isArray(content?.services)?content.services:[],
  hours:Array.isArray(content?.hours)?content.hours:[],
  contact:{phone:contact.phone||'',email:contact.email||'',address:contact.address||'',city:contact.city||'',district:contact.district||''},
  social:{instagram:social.instagram||'',whatsapp:social.whatsapp||''},
  seo:{title:seo.title||'',description:seo.description||''},
  // V69: alan eski içeriklerde yoktur; varsayılan görünür (geriye uyumluluk).
  show_blog:content?.show_blog!==false,
  // V73: klinik görselleri + görünürlük bayrağı (klinik yoksa boş).
  gallery:Array.isArray(content?.gallery)?content.gallery.map(g=>String(g)):[],
  has_clinic:content?.has_clinic===true,
  // V74: blog'daki show_blog tarzı — 'Siteden Kaldır' fotoğrafları korur,
  // yalnızca sitedeki bölümü gizler; geri eklenir. Eski sunucuda → görünür.
  show_gallery:content?.show_gallery!==false,
 };
}
function draftToPayload(draft:SiteContentData,reviews:unknown[],analyticsId:string):Record<string,unknown>{
 return{
  site_name:draft.site_name,
  hero_title:draft.hero.title,hero_subtitle:draft.hero.subtitle,cta_label:draft.hero.cta_label,
  about_title:draft.about_title,about_text:draft.about_text,
  phone:draft.contact.phone,email:draft.contact.email,address:draft.contact.address,
  city:draft.contact.city,district:draft.contact.district,
  instagram:draft.social.instagram,whatsapp:draft.social.whatsapp,
  seo_title:draft.seo.title,seo_description:draft.seo.description,
  hours:draft.hours,services:draft.services,reviews,analytics_id:analyticsId,
  show_blog:draft.show_blog!==false,
  gallery:draft.gallery||[],
  show_gallery:draft.show_gallery!==false,
 };
}

export default function NativeWebSitem({token}:{token:string}){
 const focused=useIsFocused();
 // V93: SITE_UPDATED realtime olayı — site içeriği sunucuda değiştiğinde
 // (kayıt, yayın, yazı; web panelinden veya başka cihazdan) bu ekran tazelenir.
 const{lastEvent}=useRealtime();
 // V72: ekranın kendi stack navigation'ı — başlık geri düğmesi ve pop
 // (beforeRemove) buradan yakalanır; donanım tuşu BackHandler'dan gelir.
 const navigation:any=useNavigation();
 const[overview,setOverview]=useState<SiteOverview|null>(null);
 const[appointments,setAppointments]=useState<SiteAppointment[]>([]);
 const[unavailable,setUnavailable]=useState(false),[error,setError]=useState(''),[refreshing,setRefreshing]=useState(false),[busyId,setBusyId]=useState<number|null>(null);
 const[templates,setTemplates]=useState<SiteTemplate[]>(TEMPLATE_FALLBACKS);
 const[services,setServices]=useState<ServiceCatalogItem[]>(SERVICE_FALLBACKS);
 const[selectedTemplate,setSelectedTemplate]=useState<SiteTemplate|null>(null);
 const[chosenServices,setChosenServices]=useState<{[key:string]:boolean}>({});
 const[creating,setCreating]=useState(false);
 const[view,setView]=useState<'dashboard'|'editor'|'blog'|'post'>('dashboard');
 const[content,setContent]=useState<SiteContent|null>(null);
 const[rawReviews,setRawReviews]=useState<unknown[]>([]);
 const[rawAnalytics,setRawAnalytics]=useState('');
 const[template,setTemplate]=useState<SiteTemplate|null>(null);
 const[aiAvailable,setAiAvailable]=useState(false);
 const[draft,setDraft]=useState<SiteContentData|null>(null);
 const[savingContent,setSavingContent]=useState(false),[contentError,setContentError]=useState('');
 const[aiTextBusy,setAiTextBusy]=useState(false);
 const[posts,setPosts]=useState<SitePostRow[]>([]);
 const[postDraft,setPostDraft]=useState<{id?:number;title:string;ai_generated:boolean;cover_url:string}|null>(null);
 const[postText,setPostText]=useState('');
 const[postStep,setPostStep]=useState<1|2>(1);
 const[savingPost,setSavingPost]=useState(false),[postBusyId,setPostBusyId]=useState<number|null>(null),[postError,setPostError]=useState('');
 const[aiTopic,setAiTopic]=useState(''),[aiDraftBusy,setAiDraftBusy]=useState(false);
 const[imageBusy,setImageBusy]=useState(false);
 const[coverBusy,setCoverBusy]=useState(false),[deletingSite,setDeletingSite]=useState(false);
 const[galleryBusy,setGalleryBusy]=useState(false);
 const[previewVisible,setPreviewVisible]=useState(false);
 // V73: kurulum sırasında seçilen klinik görselleri (site oluşturma aşaması).
 const[clinicImages,setClinicImages]=useState<string[]>([]);
 const mounted=useRef(true),generation=useRef(0);
 // V69: yazı alanındaki son imleç/selection konumu — görsel ekleme buraya yazar.
 const imageCursorRef=useRef<{start:number;end:number}>({start:0,end:0});
 // V72: yazı editörünün AÇILIŞTAKİ kayıtlı içeriği — kaydedilmemiş değişiklik
 // (kirli taslak) uyarısı güncel değerlerle bunun karşılaştırılmasıdır.
 const postBaselineRef=useRef<{title:string;body:string;cover:string}|null>(null);
 // V73: İçerik Düzenle açılışındaki kayıtlı taslak — kirli çıkış uyarısı bununla
 // karşılaştırılır (görseller dahil; JSON karşılaştırması sıra değişimini yakalar).
 const contentBaselineRef=useRef<SiteContentData|null>(null);
 const backRef=useRef<{view:'dashboard'|'editor'|'blog'|'post';postDirty:boolean;savingPost:boolean;focused:boolean;contentDirty:boolean;savingContent:boolean}>({view:'dashboard',postDirty:false,savingPost:false,focused:true,contentDirty:false,savingContent:false});
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;generation.current++}},[]);
 // V72: geri tuşu dinleyicileri TEK kurulumda kalır; güncel görünüm/kirlik/
 // kaydetme/odak değerleri her render sonrası bu ref'e yazılır.
 const postDirty=view==='post'&&postDraft!==null&&(postDraft.title!==postBaselineRef.current?.title||postText!==postBaselineRef.current?.body||(postDraft.cover_url||'')!==(postBaselineRef.current?.cover||''));
 // V73: İçerik Düzenle kirliği — açılış taslağıyla güncel karşılaştırma.
 const contentDirty=view==='editor'&&draft!==null&&contentBaselineRef.current!==null&&JSON.stringify(draft)!==JSON.stringify(contentBaselineRef.current);
 useEffect(()=>{backRef.current={view,postDirty,savingPost,focused,contentDirty,savingContent}});

 const loadPosts=useCallback(async()=>{
  try{
   const rows=await getSitePosts(token);
   if(mounted.current)setPosts(rows);
  }catch{/* blog listesi pano açılışında yeniden denenir */}
 },[token]);

 const load=useCallback(async()=>{
  const seq=++generation.current;setRefreshing(true);setError('');
  try{
   const nextOverview=await getSiteOverview(token);
   if(!mounted.current||generation.current!==seq)return;
   setOverview(nextOverview);setUnavailable(false);
   if(nextOverview.has_site){
    const[nextAppointments,nextContent]=await Promise.all([
     getSiteAppointments(token).catch(()=>[] as SiteAppointment[]),
     getSiteContent(token).catch(()=>null),
    ]);
    if(!mounted.current||generation.current!==seq)return;
    setAppointments(nextAppointments);
    if(nextContent){
     setContent(nextContent.content);
     setTemplate(nextContent.template);
     setAiAvailable(nextContent.ai_available);
     const loaded=contentToDraft(nextContent.content);
     setDraft(loaded);
     contentBaselineRef.current=loaded;
     setRawReviews(Array.isArray((nextContent.content as Record<string,unknown>).reviews)?(nextContent.content as Record<string,unknown>).reviews as unknown[]:[]);
     setRawAnalytics(typeof (nextContent.content as Record<string,unknown>).analytics_id==='string'?(nextContent.content as Record<string,unknown>).analytics_id as string:'');
    }
    void loadPosts();
   }
  }catch(e){
   if(!mounted.current||generation.current!==seq)return;
   if(isUnavailable(e)){setUnavailable(true);setOverview(null)}
   else setError(friendlyError(e,'Site bilgileri alınamadı. Bağlantıyı kontrol edip yeniden deneyin.'));
  }finally{if(mounted.current&&generation.current===seq)setRefreshing(false)}
 },[token,loadPosts]);

 // V93: odak-yenileme kalktı; yüklemeyi ilk açılış + SITE_UPDATED realtime
 // olayı yönetiyor (odak her seferinde tüm panoyu yeniden çekmiyor).
 useEffect(()=>{void load()},[load]);
 // V93: sunucudaki içerik/yayın/yazı değişikliği gerçek olayla yansır.
 useEffect(()=>{const type=String(lastEvent?.event_type||lastEvent?.type||'');if(type==='SITE_UPDATED')void load()},[lastEvent,load]);
 useEffect(()=>{
  let active=true;
  getSiteTemplates(token).then(catalog=>{
   if(!active||!Array.isArray(catalog.templates)||!Array.isArray(catalog.services))return;
   setTemplates(catalog.templates);setServices(catalog.services);
  }).catch(()=>{/* galeri yedek paletlerle açılır */});
  return()=>{active=false};
 },[token]);

 const open=(url:string|null)=>{if(url)void Linking.openURL(url).catch(()=>Alert.alert('Açılamadı','Bağlantı cihazınızda açılamadı.'))};

 function selectTemplate(id:string){
  const template=templates.find(t=>t.id===id)||null;
  setSelectedTemplate(template);
  const defaults:{[key:string]:boolean}={};
  for(const svc of services.slice(0,5))defaults[svc.key]=true;
  setChosenServices(defaults);
 }
 async function createFromGallery(fallback?:SiteTemplate){
  const chosen=selectedTemplate||fallback;
  if(!chosen||creating)return;
  setCreating(true);setError('');
  try{
   await createSite(token,chosen.id,Object.keys(chosenServices).filter(k=>chosenServices[k]),clinicImages);
   if(!mounted.current)return;
   setSelectedTemplate(null);setChosenServices({});setClinicImages([]);
   await load();
   if(mounted.current)setView('dashboard');
  }catch(e){if(mounted.current)setError(friendlyError(e,'Site oluşturulamadı. Tekrar deneyin.'))}
  finally{if(mounted.current)setCreating(false)}
 }
 // V73: kurulum aşamasında klinik fotoğrafı seçme — yüklenince kurulum
 // galerisinde şerit olarak listelenir ve "Sitemi Oluştur" ile siteye girer.
 async function addClinicImage(){
  if(clinicImages.length>=10){setError('En fazla 10 klinik görseli ekleyebilirsiniz.');return}
  setError('');
  try{
   const url=await pickAndUploadImage();
   if(url)setClinicImages(prev=>[...prev,url]);
  }catch(e){if(mounted.current)setError(friendlyError(e,'Görsel yüklenemedi. Tekrar deneyin.'))}
 }

 async function saveContent(){
  if(!draft||savingContent)return;
  setSavingContent(true);setContentError('');
  try{
   const result=await saveSiteContent(token,draftToPayload(draft,rawReviews,rawAnalytics));
   if(!mounted.current)return;
   const saved=contentToDraft(result.content);
   setContent(result.content);setDraft(saved);
   contentBaselineRef.current=saved;
   setTemplate(result.template);
   Alert.alert('Kaydedildi',result.seo_grade?`İçerik kaydedildi. SEO uyumu: ${result.seo_score}/100 (${result.seo_grade}).`:'İçerik kaydedildi.');
   await load();
  }catch(e){if(mounted.current)setContentError(friendlyError(e,'İçerik kaydedilemedi. Tekrar deneyin.'))}
  finally{if(mounted.current)setSavingContent(false)}
 }

 async function refreshAiText(){
  if(aiTextBusy)return;
  setAiTextBusy(true);setContentError('');
  try{
   const result=await refreshSiteAiText(token);
   if(!mounted.current)return;
   setContent(result.content);setDraft(contentToDraft(result.content));
   setTemplate(result.template);setAiAvailable(result.ai_available);
   Alert.alert(result.ai_texts?'AI metinleri yenilendi':'Metinler yenilenemedi',result.ai_texts?'Anlatı metinleri AI ile tazelendi. Olgusal bilgiler (telefon, adres) değişmedi.':'Sunucudan AI yanıtı alınamadı; mevcut metinler korundu.');
  }catch(e){if(mounted.current)setContentError(friendlyError(e,'AI metinleri şu an yenilenemedi.'))}
  finally{if(mounted.current)setAiTextBusy(false)}
 }

 function confirmPublish(){
  if(!overview||!overview.has_site)return;
  const url=siteUrl(overview);
  Alert.alert('Siteyi yayınla?',`Siteniz ${overview.site.site_path} adresinde herkese açık olur. Sonrasında da düzenlemeye devam edebilirsiniz.`,[
   {text:'Vazgeç',style:'cancel'},
   {text:'Yayınla',style:'default',onPress:async()=>{
    try{
     await publishSite(token);
     if(!mounted.current)return;
     Alert.alert('Siteniz yayında 🎉',`Adres: ${url??overview.site.site_path}. Bu ekranı yenileyin; "Siteyi Aç" ile ziyaret edebilirsiniz.`);
     await load();
    }catch(e){if(mounted.current)Alert.alert('Yayınlanamadı',friendlyError(e,'Yayın başarısız. Tekrar deneyin.'))}
   }},
  ]);
 }

 function openPostEditor(id?:number){
  setPostError('');
  if(id===undefined){setPostDraft({title:'',ai_generated:false,cover_url:''});setPostText('');postBaselineRef.current={title:'',body:'',cover:''}}
  else{
   const row=posts.find(p=>p.id===id);
   if(!row)return;
   const body=blocksToWritableText(row.blocks);
   setPostDraft({id:row.id,title:row.title,ai_generated:row.ai_generated,cover_url:row.cover_url||''});
   setPostText(body);
   postBaselineRef.current={title:row.title,body,cover:row.cover_url||''};
  }
  setPostStep(1);setAiTopic('');
  setView('post');
 }

 // V72: yazma/düzenleme ekranından geri dönüş — kirli (kaydedilmemiş)
 // taslakta Kal/Çık onayı; onay yazıyı bırakıp Blog Yazıları listesine döner.
 function confirmLeavePostEditor(){
  const state=backRef.current;
  if(!state.postDirty){setView('blog');return}
  Alert.alert('Değişiklikler kaydedilmedi','Kaydedilmemiş değişikler var. Çıkmak istediğinize emin misiniz?',[
   {text:'Kal',style:'cancel'},
   {text:'Çık',style:'destructive',onPress:()=>setView('blog')},
  ]);
 }
 // V73: İçerik Düzenle'den çıkış — kirli taslakta (görseller dahil) Kal/Çık onayı.
 function confirmLeaveContentEditor(){
  const state=backRef.current;
  if(!state.contentDirty||state.savingContent){setView('dashboard');return}
  Alert.alert('Değişiklikler kaydedilmedi','Kaydedilmemiş içerik değişiklikleri var (görseller dahil). Çıkmak istediğinize emin misiniz?',[
   {text:'Kal',style:'cancel'},
   {text:'Çık',style:'destructive',onPress:()=>setView('dashboard')},
  ]);
 }
 // V73: "Görsellerim" şeridine fotoğraf ekleme — yükleme, adres taslağa eklenir.
 async function addGalleryImage(){
  if(galleryBusy||!draft)return;
  if((draft.gallery||[]).length>=10){setContentError('En fazla 10 klinik görseli ekleyebilirsiniz.');return}
  setContentError('');
  try{
   setGalleryBusy(true);
   const url=await pickAndUploadImage();
   if(!url)return;
   setDraft(prev=>prev?{...prev,gallery:[...(prev.gallery||[]),url]}:prev);
  }catch(e){if(mounted.current)setContentError(friendlyError(e,'Görsel yüklenemedi. Tekrar deneyin.'))}
  finally{if(mounted.current)setGalleryBusy(false)}
 }
 // V72: modül içi geri sözleşmesi — başlık geri düğmesi ve Android donanım
 // geri tuşu modülü terk etmek yerine BİR ÜST görünüme döner: yazı
 // yazma/düzenleme → (kirliyse uyarı) Blog Yazıları; Blog Yazıları → site
 // panosu (Sayfanız). Panodayken false döner, modülden normal çıkılır.
 function handleModuleBack():boolean{
  const state=backRef.current;
  if(!state.focused)return false;
  if(state.view==='post'){if(!state.savingPost)confirmLeavePostEditor();return true}
  if(state.view==='blog'){setView('dashboard');return true}
  if(state.view==='editor'){if(!state.savingContent)confirmLeaveContentEditor();return true}
  return false;
 }
 // Başlık geri düğmesi (ve react-navigation'ın donanım tuşu idaresi) bu ekranı
 // pop etmeden önce beforeRemove tetikler — iç görünümdeysek pop engellenir.
 useEffect(()=>{
  const unsubscribe=typeof navigation?.addListener==='function'
   ?navigation.addListener('beforeRemove',(e:any)=>{if(handleModuleBack())e.preventDefault()})
   :undefined;
  return()=>{if(unsubscribe)unsubscribe()};
 },[navigation]);
 // Donanım geri tuşu: ekran odaktaysa ve iç görünümdeysek tükettik (true);
 // odak bizde değilse veya panodaysek varsayılana bıraktık (false).
 useEffect(()=>{
  const subscription=BackHandler.addEventListener('hardwareBackPress',()=>handleModuleBack());
  return()=>subscription.remove();
 },[]);

 async function savePost(publishAfter?:boolean){
  const draft=postDraft;
  if(!draft||savingPost)return;
  if(!draft.title.trim()){setPostError('Yazı için bir başlık yazın.');setPostStep(1);return}
  const slug=overview?.has_site?overview.site.slug:'site';
  const blocks=writableTextToBlocks(postText,slug);
  const hasContent=blocks.some(b=>b.type==='image'||(b.type==='bullets'?(b.items||[]).some(i=>i.trim()):(b.text||'').trim()));
  if(!hasContent){setPostError('Yazıya en az bir paragraf, başlık veya görsel ekleyin.');setPostStep(1);return}
  if(publishAfter&&!draft.cover_url){setPostError('Yayın için kapak görseli gerekli. Aşağıdan bir kapak görseli seçin.');setPostStep(2);return}
  setSavingPost(true);setPostError('');
  try{
   const saved=await saveSitePost(token,{id:draft.id,title:draft.title.trim(),blocks,ai_generated:draft.ai_generated,cover:draft.cover_url||undefined});
   if(!mounted.current)return;
   if(publishAfter)await setSitePostStatus(token,saved.id,'yayinla');
   if(!mounted.current)return;
   setPostDraft(null);setPostText('');setPostStep(1);await loadPosts();await load();setView('blog');
  }catch(e){if(mounted.current)setPostError(friendlyError(e,'Yazı kaydedilemedi. Tekrar deneyin.'))}
  finally{if(mounted.current)setSavingPost(false)}
 }

 async function postStatus(id:number,action:'yayinla'|'geri-al'|'sil'){
  if(postBusyId!==null)return;
  if(action==='sil'){
   Alert.alert('Yazı silinsin mi?','Yazı kalıcı olarak silinir.',[
    {text:'Vazgeç',style:'cancel'},
    {text:'Sil',style:'destructive',onPress:()=>void runPostStatus(id,'sil')},
   ]);
   return;
  }
  await runPostStatus(id,action);
 }
 async function runPostStatus(id:number,action:'yayinla'|'geri-al'|'sil'){
  setPostBusyId(id);setPostError('');
  try{await setSitePostStatus(token,id,action);await loadPosts();await load()}
  catch(e){if(mounted.current)setPostError(friendlyError(e,'İşlem tamamlanamadı. Tekrar deneyin.'))}
  finally{if(mounted.current)setPostBusyId(null)}
 }

 async function requestAiDraft(){
  if(aiDraftBusy)return;
  const topic=aiTopic.trim();
  if(!topic){setPostError('AI için bir konu yazın (örn. diş eti kanaması).');return}
  setAiDraftBusy(true);setPostError('');
  try{
   const result=await requestSiteAiPostDraft(token,topic);
   if(!mounted.current||!postDraft)return;
   const draftText=blocksToWritableText(result.blocks);
   if(draftText)setPostText(prev=>prev.trim()?prev+'\n\n'+draftText:draftText);
   setPostDraft({...postDraft,ai_generated:true});
   setAiTopic('');
  }catch(e){if(mounted.current)setPostError(friendlyError(e,'AI taslağı üretilemedi. Kendiniz de yazabilirsiniz.'))}
  finally{if(mounted.current)setAiDraftBusy(false)}
 }

 async function pickAndUploadImage():Promise<string|null>{
  const permission=await ImagePicker.requestMediaLibraryPermissionsAsync();
  if(!permission.granted){setPostError('Görsel için galeri izni gerekli.');return null}
  const result=await ImagePicker.launchImageLibraryAsync({mediaTypes:['images'],quality:.8});
  if(result.canceled||!result.assets?.[0]?.uri)return null;
  const asset=result.assets[0];
  const uploaded=await uploadSiteImage(token,{uri:asset.uri,name:asset.fileName||'gorsel.jpg',type:asset.mimeType||'image/jpeg'});
  if(!mounted.current)return null;
  return uploaded.url||null;
 }

 async function addImageToText(){
  if(imageBusy)return;
  try{
   setImageBusy(true);
   const url=await pickAndUploadImage();
   if(!url)return;
   const key=assetKeyFromSiteUrl(url);
   if(!key){setPostError('Görsel yüklenemedi; tekrar deneyin.');return}
   // V69: görsel artık yazının SONUNA değil imlecin olduğu konuma eklenir.
   // imageCursorRef, WriteEditor'daki metin alanının son bilinen seçimini
   // taşır (onSelectionChange ile güncellenir). Alan hiç odaklanmadıysa
   // (start=0) eski davranış korunur: sona satır başı ile eklenir.
   const marker=`![Görsel](asset:${key})`;
   const cursor=imageCursorRef.current;
   if(cursor&&cursor.end>0){
    const before=postText.slice(0,cursor.end),after=postText.slice(cursor.end);
    setPostText(before+(before&&!before.endsWith('\n')?'\n':'')+marker+'\n'+after.replace(/^\n+/,''));
   }else{
    setPostText(prev=>prev.trim()?prev+'\n'+marker:marker);
   }
  }catch(e){if(mounted.current)setPostError(friendlyError(e,'Görsel yüklenemedi. Tekrar deneyin.'))}
  finally{if(mounted.current)setImageBusy(false)}
 }

 async function pickCoverImage(){
  if(coverBusy||!postDraft)return;
  setPostError('');
  try{
   setCoverBusy(true);
   const url=await pickAndUploadImage();
   if(!url)return;
   setPostDraft({...postDraft,cover_url:url});
  }catch(e){if(mounted.current)setPostError(friendlyError(e,'Kapak görseli yüklenemedi. Tekrar deneyin.'))}
  finally{if(mounted.current)setCoverBusy(false)}
 }

 async function removeCoverImage(){
  if(coverBusy||!postDraft)return;
  setPostDraft({...postDraft,cover_url:''});
 }

 function confirmDeleteSite(){
  if(!overview?.has_site||deletingSite)return;
  const siteName=overview.site.template_name;
  Alert.alert(
   'Siteyi Sil',
   `"${siteName}" siteniz, tüm blog yazıları, görseller, randevu talepleri ve istatistikleriyle birlikte GERİ DÖNÜLEMEZ şekilde silinecek.\n\nEmin misiniz?`,
   [
    {text:'Vazgeç',style:'cancel'},
    {text:'Kalıcı Olarak Sil',style:'destructive',onPress:()=>void deleteSiteNow()},
   ],
  );
 }

 async function deleteSiteNow(){
  if(deletingSite)return;
  setDeletingSite(true);setError('');
  try{
   await deleteSite(token);
   if(!mounted.current)return;
   setPosts([]);setAppointments([]);setPostDraft(null);setPostText('');setView('dashboard');
   Alert.alert('Site silindi','Siteniz ve tüm içeriği kalıcı olarak kaldırıldı. İstediğiniz zaman yeni bir site oluşturabilirsiniz.');
   await load();
  }catch(e){if(mounted.current)Alert.alert('Silinemedi',friendlyError(e,'Site silinemedi. Tekrar deneyin.'))}
  finally{if(mounted.current)setDeletingSite(false)}
 }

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

 const publishedPosts=posts.filter(p=>p.status==='PUBLISHED').map(p=>({title:p.title,excerpt:p.excerpt,published_at:p.published_at}));
 const previewTemplate=template||templates.find(t=>t.id===(overview?.has_site?overview.site.template_id:''))||templates[0];
 const previewContent:SiteContentData|null=draft;
 const siteStatus=overview?.has_site?overview.site.status:'';

 return <ScrollView style={s.page} contentContainerStyle={s.content} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void load()}/>}>
  {unavailable&&<View style={s.card}><Text style={s.title}>Web Sitem</Text><View style={s.titleBar}/><Text style={s.meta}>Bu özellik şu anda kullanılamıyor. Kayıtlarınız güvende; güncelleme sunucuya ulaştığında buradan site durumunuzu yönetebileceksiniz.</Text></View>}
  {!unavailable&&overview===null&&error===''&&<View style={{paddingVertical:32,alignItems:'center'}}><ActivityIndicator/></View>}
  {!!error&&overview===null&&<View style={s.card}>
   <Text accessibilityRole="alert" style={s.error}>{error}</Text>
   <Btn label="Tekrar Dene" onPress={()=>void load()} variant="primary" accessibilityLabel="siteyi-tekrar-dene"/>
  </View>}

  {view==='dashboard'&&overview&&overview.has_site&&<>
   <View style={s.card}>
    <View style={s.siteCardHead}>
     <Text style={s.title}>{overview.site.template_name}</Text>
     <Pressable accessibilityRole="button" accessibilityLabel="siteyi-sil" disabled={deletingSite} onPress={confirmDeleteSite} style={s.trashBtn}>
      <Text style={s.trashIcon}>{deletingSite?'⏳':'🗑'}</Text>
     </Pressable>
    </View>
    <View style={s.titleBar}/>
    <View style={s.badgeRow}>
     <View style={overview.site.status==='PUBLISHED'?s.badgeOk:s.badgeWarn}><Text style={overview.site.status==='PUBLISHED'?s.badgeOkText:s.badgeWarnText}>{STATUS_LABEL[overview.site.status]||overview.site.status}</Text></View>
     <View style={overview.site.domain_status==='ACTIVE'?s.badgeOk:s.badge}><Text style={overview.site.domain_status==='ACTIVE'?s.badgeOkText:s.badgeText}>Alan adı: {DOMAIN_LABEL[overview.site.domain_status]||overview.site.domain_status}</Text></View>
    </View>
    <Text style={s.metric}>{overview.site.seo_score}/100 · {overview.site.seo_grade||'SEO uyumu'}</Text>
    <Text style={s.meta}>{overview.site.service_count} hizmet · {overview.site.posts_published} blog yazısı{overview.site.appointment_form_enabled?' · randevu formu açık':' · randevu formu kapalı'}</Text>
    {(overview.site.views_total??0)>0&&<Text style={s.meta}>👁 Ziyaret: son 7 günde {overview.site.views_7d??0} · toplam {overview.site.views_total??0} görüntüleme</Text>}
    <View style={s.actions2}>
     <Btn label="Önizle" onPress={()=>setPreviewVisible(true)} variant="primary" accessibilityLabel="ön-izle"/>
     <Btn label="İçerik Düzenle" onPress={()=>{setContentError('');setView('editor')}} accessibilityLabel="içerik-düzenle"/>
     <Btn label="Blog Yazıları" onPress={()=>{void loadPosts();setView('blog')}} accessibilityLabel="blog-yazıları"/>
     {overview.site.status==='PUBLISHED'
      ?<Btn label="Siteyi Aç" onPress={()=>open(siteUrl(overview))} variant="outline"/>
      :<Btn label="Yayınla" onPress={confirmPublish} variant="soft" accessibilityLabel="siteyi-yayınla"/>}
    </View>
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
      {a.status==='NEW'&&busyId!==a.id&&<Btn label="Okundu" onPress={()=>void act(a.id,'okundu')} variant="outline"/>}
      {busyId!==a.id&&<Btn label="Sil" onPress={()=>remove(a.id,a.name)} variant="danger"/>}
      {busyId===a.id&&<ActivityIndicator/>}
     </View>
    </View>)}
   </View>
  </>}

  {view==='dashboard'&&overview&&!overview.has_site&&
  <>
   <View style={s.newSiteCorner}>
    <Pressable accessibilityRole="button" accessibilityLabel="yeni-site-olustur" disabled={creating} onPress={()=>void createFromGallery(templates[0])} style={[s.newSiteBtn,(creating)&&{opacity:.6}]}>
     <Text style={s.newSiteBtnIcon}>＋</Text>
     <Text style={s.newSiteBtnText}>{creating?'Oluşturuluyor…':'Yeni Site Oluştur'}</Text>
    </Pressable>
   </View>
   <TemplateGallery
    templates={templates}services={services}
    selected={selectedTemplate}chosen={chosenServices}
    onSelectTemplate={selectTemplate}
    onToggleService={key=>setChosenServices(prev=>({...prev,[key]:!prev[key]}))}
    onCreate={()=>void createFromGallery()}
    onBack={()=>{setSelectedTemplate(null);setClinicImages([])}}
    creating={creating}error={error}
    clinicImages={clinicImages}
    showClinicImages={overview?.has_clinic===true}
    onAddClinicImage={()=>void addClinicImage()}
    onRemoveClinicImage={url=>setClinicImages(prev=>prev.filter(u=>u!==url))}/>
  </>}

  {view==='editor'&&draft&&<>
   <View style={s.backRow}>
    <Pressable accessibilityRole="button" accessibilityLabel="panoya-dön-editör" onPress={()=>confirmLeaveContentEditor()}><Text style={s.backText}>← Panele Dön</Text></Pressable>
   </View>
   <ContentEditor
    draft={draft}
    onChange={patch=>setDraft(prev=>prev?{...prev,...patch}:prev)}
    onSave={()=>void saveContent()}
    saving={savingContent}saveError={contentError}
    aiAvailable={aiAvailable}onAiRefresh={()=>void refreshAiText()}aiBusy={aiTextBusy}
    onAddGalleryImage={()=>void addGalleryImage()}galleryBusy={galleryBusy}/>
  </>}

  {view==='blog'&&<>
   <View style={s.backRow}>
    <Pressable accessibilityRole="button" accessibilityLabel="panoya-dön-blog" onPress={()=>setView('dashboard')}><Text style={s.backText}>← Panele Dön</Text></Pressable>
   </View>
   <BlogListView
    posts={posts}
    onOpen={openPostEditor}
    onNew={()=>openPostEditor()}
    onSetStatus={(post,action)=>void postStatus(post.id,action)}
    onDelete={post=>void postStatus(post.id,'sil')}
    onViewOnSite={post=>open(webBase()+`/s/${overview?.has_site?overview.site.slug:''}/blog/${post.slug}`)}
    busyId={postBusyId}/>
   {!!postError&&postDraft===null&&<Text accessibilityRole="alert" style={s.error}>{postError}</Text>}
  </>}

  {view==='post'&&postDraft&&<>
   <View style={s.backRow}>
    <Pressable accessibilityRole="button" accessibilityLabel="bloga-dön" onPress={()=>confirmLeavePostEditor()}><Text style={s.backText}>← Yazılara Dön</Text></Pressable>
   </View>
   <WriteEditor
    step={postStep}
    title={postDraft.title}
    body={postText}
    onTitleChange={v=>setPostDraft({...postDraft,title:v})}
    onBodyChange={setPostText}
    onBodySelectionChange={selection=>{imageCursorRef.current=selection}}
    onAddImage={()=>void addImageToText()}
    imageBusy={imageBusy}
    coverUrl={postDraft.cover_url}
    coverBusy={coverBusy}
    onPickCover={()=>void pickCoverImage()}
    onRemoveCover={()=>void removeCoverImage()}
    aiTopic={aiTopic}
    onAiTopicChange={setAiTopic}
    onAiDraft={()=>void requestAiDraft()}
    aiDraftBusy={aiDraftBusy}
    seoBlocks={writableTextToBlocks(postText,overview?.has_site?overview.site.slug:'site')}
    siteSlug={overview?.has_site?overview.site.slug:'site'}
    imageBaseUrl={activeBaseRoot()}
    onNext={()=>setPostStep(2)}
    onBack={()=>setPostStep(1)}
    onSave={()=>void savePost()}
    onPublish={()=>void savePost(true)}
    saving={savingPost}
    error={postError}
   />
  </>}

  {!!error&&overview!==null&&view==='dashboard'&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}

  {previewContent&&overview?.has_site&&
   <SitePreviewModal
    visible={previewVisible}
    onClose={()=>setPreviewVisible(false)}
    template={previewTemplate}
    content={previewContent as SiteContentData}
    posts={publishedPosts as PreviewPost[]}
    sitePath={overview.site.site_path}
    published={siteStatus==='PUBLISHED'}/>}
 </ScrollView>;
}

const s=StyleSheet.create({
 page:{flex:1,backgroundColor:C.page},content:{padding:16,paddingBottom:40,gap:14},
 card:{padding:16,borderWidth:1,borderColor:C.line,borderRadius:16,backgroundColor:C.card},
 title:{fontSize:17,fontWeight:'800',color:C.ink},
 titleBar:{width:26,height:3,borderRadius:2,backgroundColor:C.accent,marginTop:4},
 meta:{color:C.muted,lineHeight:22,marginTop:8},
 metric:{color:C.ink,fontWeight:'800',fontSize:15,marginTop:12},
 badgeRow:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:12},
 badge:{borderRadius:999,backgroundColor:C.badge,paddingHorizontal:11,paddingVertical:4},
 badgeText:{color:C.badgeText,fontWeight:'800',fontSize:12},
 badgeOk:{borderRadius:999,backgroundColor:C.okSoft,paddingHorizontal:11,paddingVertical:4},
 badgeOkText:{color:C.ok,fontWeight:'800',fontSize:12},
 badgeWarn:{borderRadius:999,backgroundColor:C.warnSoft,paddingHorizontal:11,paddingVertical:4},
 badgeWarnText:{color:C.warn,fontWeight:'800',fontSize:12},
 badgeNew:{borderRadius:999,backgroundColor:C.dangerSoft,paddingHorizontal:11,paddingVertical:4},
 badgeNewText:{color:C.danger,fontWeight:'800',fontSize:12},
 appHead:{flexDirection:'row',alignItems:'center',gap:10},
 row:{marginTop:12,paddingTop:12,borderTopWidth:1,borderColor:C.page,flexDirection:'row',gap:10},
 rowName:{fontSize:15,fontWeight:'800',color:C.ink},
 rowPhone:{color:C.accent,fontWeight:'700',marginTop:2},
 rowMeta:{color:C.muted,fontSize:13,lineHeight:19,marginTop:3},
 rowDate:{color:C.faint,fontSize:12,marginTop:3},
 rowActions:{alignItems:'flex-end',gap:6,minWidth:92},
 actions2:{flexDirection:'row',flexWrap:'wrap',gap:10,marginTop:12},
 rowBtns:{flexDirection:'row',flexWrap:'wrap',gap:10,marginTop:6,marginBottom:10},
 backRow:{paddingVertical:2},
 backText:{color:C.accentText,fontWeight:'800',fontSize:14},
 siteCardHead:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:10},
 trashBtn:{width:38,height:38,borderRadius:12,backgroundColor:'#FDECEC',alignItems:'center',justifyContent:'center'},
 trashIcon:{fontSize:17,lineHeight:22},
 newSiteCorner:{alignItems:'flex-end',marginBottom:12},
 newSiteBtn:{flexDirection:'row',alignItems:'center',minHeight:48,paddingHorizontal:18,borderRadius:14,backgroundColor:C.primary},
 newSiteBtnIcon:{color:'#FFFFFF',fontSize:19,fontWeight:'900'},
 newSiteBtnText:{color:'#FFFFFF',fontSize:15,fontWeight:'800',marginLeft:7},
 titleInput:{backgroundColor:C.page,borderWidth:1,borderColor:C.line,borderRadius:10,paddingHorizontal:12,paddingVertical:10,color:C.ink,fontSize:15,minHeight:46,marginTop:8},
 fieldLabelSmall:{color:C.muted,fontWeight:'800',fontSize:11},
 error:{color:C.danger,lineHeight:22,paddingVertical:10},
});
