import React,{useEffect,useRef,useState} from 'react';
import {ActivityIndicator,Alert,Image,Modal,Platform,Pressable,ScrollView,Text,View} from 'react-native';
import * as FS from 'expo-file-system/legacy';
import {StorageAccessFramework} from 'expo-file-system/legacy';
import * as Sharing from 'expo-sharing';
import * as IntentLauncher from 'expo-intent-launcher';
import * as Crypto from 'expo-crypto';
import * as ImagePicker from 'expo-image-picker';
import {activeBaseRoot} from './apiBase';
import {academicFilePath,pdfStructure,savePdfRevision,elaboratePdf,pdfToSource,PdfStructure} from './academicApi';
import {revalidateSession} from './sessionExpiry';
import NativeAcademicPdfEditor from './NativeAcademicPdfEditor';

// Üretilen Akademik PDF çalışma alanı: aç, indir, paylaş, kaynaklara ekle,
// düzenle, detaylandır. Düzenlenen içerik sunucuda ayrı revizyon satırında
// tutulur; aç/indir/paylaş ve kaynaklara kaydetme her zaman güncel sürümü
// verir. Orijinal AI cevabı hiçbir zaman değişmez.
export default function NativeAcademicFile({token,course,path,name,mime='application/pdf',size,messageId,kind='material',onSourceAdded}:{token:string;course:number;path:string;name:string;mime?:string;size?:number;messageId?:number;kind?:'artifact'|'material';onSourceAdded?:()=>void}){
 const [open,setOpen]=useState(false),[uri,setUri]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[busyText,setBusyText]=useState(''),[screen,setScreen]=useState<'actions'|'editor'>('actions'),[structure,setStructure]=useState<PdfStructure|null>(null),[editorLoaded,setEditorLoaded]=useState(false),alive=useRef(true),lock=useRef(false),local=useRef(''),task=useRef<FS.DownloadResumable|null>(null),intent=useRef<'open'|'download'|'share'>('open'),editorBackRef=useRef<(()=>void)|null>(null);
 const pdf=mime==='application/pdf',workspace=pdf&&kind==='artifact'&&Number.isSafeInteger(messageId);
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;void task.current?.pauseAsync().catch(()=>{}).finally(()=>{if(local.current)void FS.deleteAsync(local.current,{idempotent:true})});if(local.current)void FS.deleteAsync(local.current,{idempotent:true})}},[]);
 async function saveToDownloads(fileUri:string){
  const permissions=await StorageAccessFramework.requestDirectoryPermissionsAsync();
  if(!permissions.granted)return 'İndirme için klasör izni gerekli.';
  try{const base=name.replace(/\.pdf$/i,'');const safUri=await StorageAccessFramework.createFileAsync(permissions.directoryUri,base+'.pdf','application/pdf');const data=await FS.readAsStringAsync(fileUri,{encoding:FS.EncodingType.Base64});await FS.writeAsStringAsync(safUri,data,{encoding:FS.EncodingType.Base64});return ''}catch{return 'Dosya kaydedilemedi.'}
 }
 async function share(fileUri:string){if(!await Sharing.isAvailableAsync())throw Error('Bu cihazda dosya açma/paylaşma desteklenmiyor.');await Sharing.shareAsync(fileUri,{mimeType:mime,dialogTitle:name})}
 // PDF Aç: dosyayı cihaz görüntüleyicide AÇAR (ACTION_VIEW); Android'in
 // paylaşım sayfası değil. Paylaşım yalnızca "PDF Paylaş" eyleminde kullanılır.
 async function openFile(fileUri:string){
  if(Platform.OS!=='android'){await share(fileUri);return}
  const contentUri=await FS.getContentUriAsync(fileUri);
  try{await IntentLauncher.startActivityAsync('android.intent.action.VIEW',{data:contentUri,type:mime,flags:1/* FLAG_GRANT_READ_URI_PERMISSION */})}
  catch{throw Error('Bu dosyayı açacak bir uygulama bulunamadı. "PDF Paylaş" ile başka bir uygulamadan açabilirsin.')}
 }
 async function download(){
  const safe=academicFilePath(course,path);if(!FS.cacheDirectory)throw Error('Dosya önbelleği kullanılamıyor.');
  const destination=FS.cacheDirectory+'dai-academic-'+Crypto.randomUUID()+(mime==='application/pdf'?'.pdf':'.img');
  local.current=destination;
  const download_=FS.createDownloadResumable(activeBaseRoot()+safe,destination,{headers:{Authorization:'Bearer '+token,Cookie:''}});task.current=download_;
  const expired=new Promise<never>((_,reject)=>{setTimeout(()=>{void download_.pauseAsync().catch(()=>{});reject(Error('Dosya aktarımı zaman aşımına uğradı.'))},(size||0)>50*1024*1024?600000:180000)});
  const result=await Promise.race([download_.downloadAsync(),expired]);
  if(result?.status===401)await revalidateSession(token);
  if(!result||result.status!==200)throw Error('Dosyaya erişilemedi.');
  const info=await FS.getInfoAsync(destination);
  if(!info.exists||info.size<1||info.size>150*1024*1024)throw Error('Dosya boyutu doğrulanamadı.');
  if(!alive.current){await FS.deleteAsync(destination,{idempotent:true});return}
  setUri(destination);
 }
 async function run(action:'open'|'download'|'share'){
  if(lock.current)return;intent.current=action;lock.current=true;setBusy(true);setError('');setBusyText(action==='download'?'İndiriliyor…':'Hazırlanıyor…');
  try{
   // PDF'lerde önbellek KULLANILMAZ: düzenleme/detaylandırma sonrası sunucudaki
   // revizyon her aksiyonda taze indirilir; aksi halde eski dosya açılır.
   let target='';
   if(mime==='application/pdf'||!uri){
    if(mime==='application/pdf'&&local.current)await FS.deleteAsync(local.current,{idempotent:true}).catch(()=>{});
    await download();if(!alive.current)return;target=local.current;
   }else target=uri;
   if(action==='download'){const message=await saveToDownloads(target);if(message)throw Error(message);Alert.alert('İndirildi',name+' seçtiğin klasöre kaydedildi.')}
   else if(action==='open')await openFile(target);
   else await share(target);
  }catch(e){if(!uri&&local.current)await FS.deleteAsync(local.current,{idempotent:true}).catch(()=>{});if(alive.current)setError(e instanceof Error?e.message:'Dosya açılamadı.')}
  finally{task.current=null;lock.current=false;if(alive.current){setBusy(false);setBusyText('')}}
 }
 async function addToSources(){
  if(!messageId||busy)return;setBusy(true);setError('');setBusyText('Kaynağa ekleniyor…');
  try{const material=await pdfToSource(token,course,messageId);Alert.alert('Kaynaklara eklendi',material.name+' ders kaynaklarına kaydedildi; indeksleme arka planda başladı.');if(onSourceAdded)onSourceAdded()}
  catch(e){if(alive.current)setError(e instanceof Error?e.message:'Kaynağa eklenemedi.')}
  finally{if(alive.current){setBusy(false);setBusyText('')}}
 }
 async function openEditor(){
  if(!messageId)return;setScreen('editor');
  if(editorLoaded)return;setBusy(true);setError('');setBusyText('Belge açılıyor…');
  try{const data=await pdfStructure(token,course,messageId);if(alive.current){setStructure(data);setEditorLoaded(true)}}
  catch(e){if(alive.current){setScreen('actions');setError(e instanceof Error?e.message:'Belge açılamadı.')}}
  finally{if(alive.current){setBusy(false);setBusyText('')}}
 }
 async function elaborate(){
  if(!messageId||busy)return;
  Alert.alert('PDF Detaylandır','Eksik veya kısa bölümler yapay zekâ ile genişletilecek. Mevcut içerik korunur; eklemeler kendi başlığının altına yapılır.',[
   {text:'Vazgeç',style:'cancel'},
   {text:'Detaylandır',onPress:async()=>{
    setBusy(true);setError('');setBusyText('Detaylandırılıyor… (30-60 sn)');
    try{const result=await elaboratePdf(token,course,messageId,'');setStructure(result);Alert.alert('Detaylandırma tamam',result.message||result.expanded+' bölüm genişletildi. Değişiklikler kaydedildi.')}
    catch(e){if(alive.current)setError(e instanceof Error?e.message:'Detaylandırılamadı.')}
    finally{if(alive.current){setBusy(false);setBusyText('')}}
   }},
  ]);
 }
 const actions:Array<{label:string;hint:string;disabled?:boolean;onPress:()=>void;primary?:boolean}>=[];
 actions.push({label:'PDF Aç',hint:'Cihazındaki PDF uygulamasında açar',primary:true,onPress:()=>void run('open')});
 if(pdf)actions.push({label:'PDF İndir',hint:'Cihazının Downloads klasörüne kaydeder',onPress:()=>void run('download')});
 if(pdf)actions.push({label:'PDF Paylaş',hint:'WhatsApp, e-posta vb. ile paylaşır',onPress:()=>void run('share')});
 if(workspace)actions.push({label:'PDF Kaynaklara Ekle',hint:'Belgeyi ders kaynağı olarak kaydeder ve çalışmaya hazır hale getirir',onPress:()=>void addToSources()});
 if(workspace)actions.push({label:'PDF Düzenle',hint:'Metin ekle/sil, görsel ekle, kaydet',onPress:()=>void openEditor()});
 if(workspace)actions.push({label:'PDF Detaylandır',hint:'Eksik konuları başlığının altına ekler; mevcut içerik korunur',onPress:()=>void elaborate()});
 return <View><Pressable accessibilityRole="button" onPress={()=>setOpen(true)} style={{paddingVertical:12}}><Text style={{color:'#1769AA',fontWeight:'700'}}>Dosyayı aç · {name}</Text></Pressable>
 <Modal visible={open} hardwareAccelerated onRequestClose={()=>{if(screen==='editor'){if(editorBackRef.current)editorBackRef.current();else setScreen('actions');return}setOpen(false)}}>
  <View style={{flex:1,padding:22,paddingTop:50,gap:14,backgroundColor:'#FFFFFF'}}>
   <Text style={{fontWeight:'800',fontSize:18}} numberOfLines={2}>{name}</Text>
   {busy&&<View style={{flexDirection:'row',alignItems:'center',gap:10}}><ActivityIndicator/><Text>{busyText||'İşleniyor…'}</Text></View>}
   {!!error&&<><Text accessibilityRole="alert" style={{color:'#B3261E'}}>{error}</Text><Pressable onPress={()=>{setError('');void run(intent.current)}}><Text style={{color:'#1769AA',fontWeight:'700'}}>Tekrar Dene</Text></Pressable></>}
   {screen==='editor'&&structure?<NativeAcademicPdfEditor token={token} course={course} messageId={messageId!} name={name} structure={structure} onStructure={setStructure} onSaved={()=>setScreen('actions')} onBack={()=>setScreen('actions')} backRef={editorBackRef}/>:null}
   {screen==='editor'&&!structure&&!busy&&<Text style={{color:'#5B7186'}}>Belge yapısı hazırlanıyor… "Geri" ile dönebilirsin.</Text>}
   {screen!=='editor'&&uri&&mime.startsWith('image/')&&<ScrollView maximumZoomScale={4} minimumZoomScale={1} contentContainerStyle={{flexGrow:1}}><Image source={{uri}} resizeMode="contain" style={{width:'100%',height:450}}/></ScrollView>}
   {screen!=='editor'&&<View style={{gap:8,marginTop:6}}>
    {actions.map(action=><Pressable key={action.label} accessibilityRole="button" disabled={busy} onPress={action.onPress} style={{paddingVertical:12,paddingHorizontal:14,borderRadius:12,backgroundColor:action.primary?'#1769AA':'#F1F4F8',opacity:busy?0.5:1}}>
     <Text style={{fontWeight:'800',color:action.primary?'#FFFFFF':'#12314E',fontSize:15}}>{action.label}</Text>
     <Text style={{color:action.primary?'#D7E7F5':'#5B7186',fontSize:12,marginTop:2}}>{action.hint}</Text>
    </Pressable>)}
   </View>}
   {screen!=='editor'&&<Pressable onPress={()=>setOpen(false)} style={{padding:14}}><Text style={{color:'#5B7186'}}>Kapat</Text></Pressable>}
  </View>
 </Modal>
 </View>;
}
