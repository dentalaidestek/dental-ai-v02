import React,{useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {ActivityIndicator,Alert,AppState,Dimensions,FlatList,Image,Modal,PanResponder,Pressable,ScrollView,Text,TextInput,View} from 'react-native';
import {useIsFocused} from '@react-navigation/native';
import * as ImagePicker from 'expo-image-picker';
import * as FS from 'expo-file-system/legacy';
import {getPatientMediaUpload,uploadPatientMedia} from './api';
import {clinicalMediaImageKey,clinicalMediaImageSource} from './clinicalMediaPresentation';
import type {Patient} from './api';
import * as SecureStore from 'expo-secure-store';
import * as Crypto from 'expo-crypto';
import {chunkedDraftStore} from './socialDraft';
import {deleteAllPatientMedia,deleteMedia,getMedia} from './modernApi';
import NativeAnalysisUpload from './NativeAnalysisUpload';
import {cleanupOrphanedClinicalMediaVaultFiles,cleanupStaleClinicalMediaTemps,deleteClinicalMediaTemp,deleteClinicalMediaVaultFile,decryptClinicalMediaFile,encryptClinicalMediaFile,isClinicalMediaVaultUri,validateClinicalMediaVaultFile} from './clinicalMediaVault';
import {useRealtime} from './realtime';
import { shouldRefreshOnAppResume } from './appResumeRefresh';
import {CLINICAL_MEDIA_PICKER_MAX_FILES,normalizeClinicalMediaAssets} from './clinicalMediaPicker';
import {CLINICAL_MEDIA_BATCH_ID_PATTERN,ensureClinicalMediaBatchId} from './clinicalMediaBatch';
import {classifyClinicalMediaUploadFailure} from './clinicalMediaRecovery';
import {isMissingApiRoute404} from './apiCompatibility';
import {clearClinicalMediaDraft} from './clinicalMediaDraft';
import {ANALYSIS_MAX_IMAGES} from './analysisApi';
import {patientMediaSelectAllIds,patientMediaSelectAllLabel} from './patientMediaSelection';
import {CLINICAL_MEDIA_MAX_BATCH_BYTES,CLINICAL_MEDIA_MAX_FILE_BYTES} from './uploadLimits';
import useSessionRenderKey from './useSessionRenderKey';

type Picked={uri:string;encryptedUri?:string;previewUri?:string;name:string;type:string;requestKey:string};
type PendingUpload={version:1|2|3;batchId?:string;userId:number;patientId:number;mediaType:'PHOTO'|'RADIOGRAPH';toothNumber?:string;note?:string;files:Picked[];updatedAt:number};
function storedPending(value:PendingUpload):PendingUpload{return {...value,files:value.files.map(({previewUri,...file})=>file)}}
const uploadKeyFor=(userId:number,patientId:number)=>`dai.patient-media.upload.${userId}.${patientId}`;
function parsePendingUpload(raw:string|null,userId:number,patientId:number):PendingUpload|null{
 if(!raw)return null;
 let value:any;try{value=JSON.parse(raw)}catch{throw Error('Bekleyen klinik görüntü taslağı okunamadı.')}
 if(!value||(value.version!==1&&value.version!==2&&value.version!==3)||value.userId!==userId||value.patientId!==patientId||!['PHOTO','RADIOGRAPH'].includes(value.mediaType)||!Array.isArray(value.files)||value.files.length<1||value.files.length>CLINICAL_MEDIA_PICKER_MAX_FILES||!Number.isFinite(value.updatedAt)||value.toothNumber!==undefined&&(typeof value.toothNumber!=='string')||value.note!==undefined&&(typeof value.note!=='string'||value.note.length>2000)||value.batchId!==undefined&&(typeof value.batchId!=='string'||!CLINICAL_MEDIA_BATCH_ID_PATTERN.test(value.batchId))||value.files.some((file:any)=>!file||typeof file.uri!=='string'||!file.uri||typeof file.name!=='string'||!file.name||typeof file.type!=='string'||!file.type||!['image/jpeg','image/png','image/webp'].includes(file.type)||typeof file.requestKey!=='string'||!/^[A-Za-z0-9_-]{16,96}$/.test(file.requestKey)||file.encryptedUri!==undefined&&(typeof file.encryptedUri!=='string'||file.encryptedUri!==file.uri||!isClinicalMediaVaultUri(file.encryptedUri,userId,patientId,'archive')))||new Set(value.files.map((file:any)=>file.requestKey)).size!==value.files.length)
  throw Error('Bekleyen klinik görüntü taslağı doğrulanamadı. Yeni yükleme başlatılmadı.');
 if((value.version===2||value.version===3)&&value.files.some((file:any)=>!file.encryptedUri))
  throw Error('Şifreli klinik görüntü taslağı eksik. Yeni yükleme başlatılmadı.');
 if(typeof value.toothNumber==='string'&&!/^(1[1-8]|2[1-8]|3[1-8]|4[1-8])$/.test(value.toothNumber))value={...value,toothNumber:undefined};
 return {...value,files:value.files.map(({previewUri,...file}:any)=>file)} as PendingUpload;
}
export default function NativePatientMedia({token,userId,patientId,patient,onAnalysis,readOnly=false}:{token:string;userId:number;patientId:number;patient?:Pick<Patient,'anonymous_id'|'age'|'chief_complaint'>|null;onAnalysis:(id:number)=>void;readOnly?:boolean}){
 const uploadStore=useMemo(()=>chunkedDraftStore(SecureStore,Crypto.randomUUID,300),[]);
 const uploadKey=uploadKeyFor(userId,patientId),focused=useIsFocused();
 const owner=useSessionRenderKey(`${userId}:${token}:${patientId}`);
 const imageScope=owner;
 const {lastEvent}=useRealtime(),[items,setItems]=useState<any[]>([]),[cursor,setCursor]=useState<number|null>(null),[loading,setLoading]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[open,setOpen]=useState(false),[preview,setPreview]=useState<any>(null),[selected,setSelected]=useState<number[]>([]),[pending,setPending]=useState<Picked[]>([]),[pendingBatchId,setPendingBatchId]=useState(''),[mediaType,setMediaType]=useState<'PHOTO'|'RADIOGRAPH'>('PHOTO'),[progress,setProgress]=useState(''),[uncertain,setUncertain]=useState(false),[uncertainDelete,setUncertainDelete]=useState<number|null|undefined>(undefined),[zoom,setZoom]=useState(1),[uploadReady,setUploadReady]=useState(false),[uploadBlocked,setUploadBlocked]=useState(false),[byteProgress,setByteProgress]=useState({loaded:0,total:0,lengthComputable:false});
 const [loadedOwner,setLoadedOwner]=useState('');const [pendingOwner,setPendingOwner]=useState(''),[toothNumber,setToothNumber]=useState(''),[clinicalNotes,setClinicalNotes]=useState(''),[mediaToothNumber,setMediaToothNumber]=useState(''),[mediaNote,setMediaNote]=useState(''),[composeOpen,setComposeOpen]=useState(false),[composeIds,setComposeIds]=useState<number[]>([]),[composeTooth,setComposeTooth]=useState(''),[composeNotes,setComposeNotes]=useState('');
 // V72-C: röntgen/klinik görsel modalı önce thumbnail'ı anında gösterir; tam
 // çözünürlüklü orijinal yüklendiğinde (onLoad) üst katmana geçer. Böylece
 // no-store başlıklı büyük orijinal indirilirken ekran boş kalmaz.
 const [previewOriginalReady,setPreviewOriginalReady]=useState(false);
 // V102 (kullanıcı: 'büyütünce sağa sola yukarı aşağı kaydırabileyim' — V101'de ikisi
 // de KIRILMIŞTI): V101'in panik hatası pan çerçevesini sayfanın ScrollView'u İÇİNDE
 // bırakmaktı — Android'de ScrollView sürükleme jestini kendine alıyor, PanResponder
 // hiç devreye giremiyordu (V100'de çalışan aşağı/yukarı bile gitti). V102 KÖK ÇÖZÜM:
 // çerçeve + zoom satırı artık hiçbir ScrollView'un içinde DEĞİL, kendi sabit alanında;
 // zoom>1 iken dokunuşta responder alınır, tek parmak pan sağ/sol/yukarı/aşağı kenarlara
 // clamp'li. Aydınlatma/karartma yalnızca GÖRSEL katmandır (overlay): dosya, kayıt ve
 // AI analizi asla değişmez (film masası gibi inceleme).
 const [pan,setPan]=useState({x:0,y:0}),[exposure,setExposure]=useState(50);
 const winWidth=(()=>{try{return Dimensions.get('window').width||360}catch{return 360}})();
 const winHeight=(()=>{try{return Dimensions.get('window').height||720}catch{return 720}})();
 const frameWidth=Math.min(winWidth-32,520),frameHeight=Math.min(Math.round(winHeight*0.62),frameWidth*1.25);
 const panRefs=useRef({zoom:1,x:0,y:0,maxX:0,maxY:0});
 panRefs.current={zoom,x:pan.x,y:pan.y,maxX:Math.max(0,(frameWidth*zoom-frameWidth)/2),maxY:Math.max(0,(frameHeight*zoom-frameHeight)/2)};
 const panStart=useRef({x:0,y:0});
 const imagePanResponder=useMemo(()=>PanResponder.create({
  onStartShouldSetPanResponder:()=>panRefs.current.zoom>1,
  onMoveShouldSetPanResponder:(_event,gesture)=>panRefs.current.zoom>1&&Math.abs(gesture.dx)+Math.abs(gesture.dy)>4,
  onPanResponderGrant:()=>{panStart.current={x:panRefs.current.x,y:panRefs.current.y}},
  onPanResponderMove:(_event,gesture)=>{const maxX=panRefs.current.maxX,maxY=panRefs.current.maxY;setPan({x:Math.min(maxX,Math.max(-maxX,panStart.current.x+gesture.dx)),y:Math.min(maxY,Math.max(-maxY,panStart.current.y+gesture.dy))})},
  onPanResponderTerminationRequest:()=>false,
  onPanResponderRelease:()=>{},
  onPanResponderTerminate:()=>{}
 }),[]);
 const changeZoom=(delta:number)=>{const next=Math.min(4,Math.max(1,zoom+delta));const maxX=Math.max(0,(frameWidth*next-frameWidth)/2),maxY=Math.max(0,(frameHeight*next-frameHeight)/2);setZoom(next);setPan(previous=>({x:Math.min(maxX,Math.max(-maxX,previous.x)),y:Math.min(maxY,Math.max(-maxY,previous.y))}))};
 const exposureTrack=useRef<View>(null),exposureGeom=useRef({pageX:0,width:1});
 const applyExposure=(pageX:number)=>{const origin=exposureGeom.current.pageX,width=exposureGeom.current.width;if(!Number.isFinite(pageX)||width<2)return;setExposure(Math.max(0,Math.min(100,Math.round((pageX-origin)/width*100))))};
 const exposureResponder=useMemo(()=>PanResponder.create({
  onStartShouldSetPanResponder:()=>true,
  onMoveShouldSetPanResponder:()=>true,
  onPanResponderGrant:event=>{const pageX=Number(event.nativeEvent.pageX);exposureTrack.current?.measure((_x,_y,width,_height,pageXOfTrack)=>{exposureGeom.current={pageX:pageXOfTrack,width:width||1};applyExposure(pageX)})},
  onPanResponderMove:event=>applyExposure(Number(event.nativeEvent.pageX)),
  onPanResponderTerminationRequest:()=>false
 }),[]);
 const FDI_RE=/^(1[1-8]|2[1-8]|3[1-8]|4[1-8])$/;
 const fdiInvalid=!!mediaToothNumber.trim()&&!FDI_RE.test(mediaToothNumber.trim());
 const mounted=useRef(true),request=useRef(0),pickerGeneration=useRef(0),loadLock=useRef(false),refreshPending=useRef(false),mutation=useRef(false),scope=useRef(owner);scope.current=owner;
 const current=()=>mounted.current&&scope.current===owner;
 const load=useCallback(async(more=false)=>{
  if(loadLock.current){if(!more&&current())refreshPending.current=true;return;}
  if(more&&(mutation.current||uncertain||loadedOwner!==owner))return;
  if(!more)refreshPending.current=false;
  loadLock.current=true;const sequence=++request.current;setLoading(true);
  try{
   const page=await getMedia(token,patientId,more?cursor??undefined:undefined);
   if(!current()||sequence!==request.current)return;
   setItems(previous=>more?[...previous,...page.items.filter(x=>!previous.some(y=>y.id===x.id))]:page.items);
   setCursor(page.next_before);setLoadedOwner(owner);setError('');
   if(!more){setSelected([]);setPreview(null);setZoom(1)}
  }catch(e){
   if(current()&&sequence===request.current){
    if(!more){setItems([]);setCursor(null);setSelected([]);setPreview(null);setZoom(1)}
    setLoadedOwner(owner);setError(e instanceof Error?e.message:'Görseller alınamadı.');
   }
  }finally{
   if(current()&&sequence===request.current){
    loadLock.current=false;setLoading(false);
    if(refreshPending.current&&!mutation.current){
     refreshPending.current=false;
     void Promise.resolve().then(()=>{if(current())void loader.current()});
    }
   }
  }
 },[token,patientId,cursor,uncertain,loadedOwner]);
 const loader=useRef(load);loader.current=load;
 useEffect(()=>{mounted.current=true;request.current++;pickerGeneration.current++;loadLock.current=false;refreshPending.current=false;mutation.current=false;setBusy(false);setOpen(false);setComposeOpen(false);setComposeIds([]);setComposeTooth('');setComposeNotes('');setLoading(false);setItems([]);setCursor(null);setLoadedOwner('');setError('');setSelected([]);setPreview(null);setPending([]);setPendingBatchId('');setPendingOwner('');setToothNumber('');setClinicalNotes('');setMediaToothNumber('');setMediaNote('');setUncertain(false);setUncertainDelete(undefined);setProgress('');setByteProgress({loaded:0,total:0,lengthComputable:false});setUploadReady(false);setUploadBlocked(false);let active=true;void(async()=>{try{await cleanupStaleClinicalMediaTemps();const raw=await uploadStore.getItemAsync(uploadKey);const saved=parsePendingUpload(raw,userId,patientId);if(saved&&active&&current()){const batchId=ensureClinicalMediaBatchId(saved.batchId,Crypto.randomUUID);const version=saved.files.every(file=>!!file.encryptedUri)?3:1;const migrated:PendingUpload={...saved,version,batchId};await uploadStore.setItemAsync(uploadKey,JSON.stringify(storedPending(migrated)));if(!active||!current())return;setPendingBatchId(batchId);setPending(saved.files);setMediaType(saved.mediaType);setMediaToothNumber(saved.toothNumber||'');setMediaNote(saved.note||'');setPendingOwner(owner);setProgress(`Önceki oturumdan ${saved.files.length} bekleyen klinik görüntü bulundu.`)}if(active&&current())await cleanupOrphanedClinicalMediaVaultFiles(userId,patientId,saved?.files.flatMap(file=>file.encryptedUri?[file.encryptedUri]:[])??[])}catch(e){if(active&&current()){setUploadBlocked(true);setError(e instanceof Error?e.message:'Güvenli klinik görüntü taslağı okunamadı.')}}finally{if(active&&current())setUploadReady(true)}})();return()=>{active=false;mounted.current=false;request.current++;pickerGeneration.current++;loadLock.current=false;refreshPending.current=false}},[token,userId,patientId,uploadKey]);
 useEffect(()=>{
  if(!focused)return;
  void loader.current();
  let previousState=AppState.currentState;
  const listener=AppState.addEventListener('change',nextState=>{
   const shouldRefresh=shouldRefreshOnAppResume(previousState,nextState,focused);
   previousState=nextState;
   if(shouldRefresh)void loader.current();
  });
  return()=>listener.remove();
 },[focused,owner]);
 useEffect(()=>{if(lastEvent&&['PATIENT_MEDIA_CREATED','PATIENT_MEDIA_DELETED'].includes(String(lastEvent.event_type||lastEvent.type))&&Number(lastEvent.payload?.patient_id||lastEvent.entity_id)===patientId&&!mutation.current)void loader.current()},[lastEvent,patientId]);
 const visibleItems=loadedOwner===owner?items:[];
 useEffect(()=>{if(readOnly){setComposeOpen(false);setComposeIds([])}},[readOnly]);
 const button=(label:string,action:()=>void,disabled=false)=><Pressable accessibilityRole="button" disabled={disabled} onPress={action} style={{padding:12,minHeight:44,opacity:disabled?.5:1}}><Text style={{color:'#1769AA',fontWeight:'700'}}>{label}</Text></Pressable>;
 async function stageAssets(type:'PHOTO'|'RADIOGRAPH',assets:Parameters<typeof normalizeClinicalMediaAssets>[0],picker:number){
  if(!current()||picker!==pickerGeneration.current||mutation.current||uncertain||readOnly||!uploadReady||uploadBlocked||pending.length)return;
  if(!Array.isArray(assets)||!assets.length||assets.length>CLINICAL_MEDIA_PICKER_MAX_FILES)
   throw Error('Tek seferde en fazla '+CLINICAL_MEDIA_PICKER_MAX_FILES+' klinik görüntü seçebilirsiniz.');
  const rawFiles:Picked[]=normalizeClinicalMediaAssets(assets).map(asset=>({...asset,requestKey:Crypto.randomUUID()}));
  const batchId=ensureClinicalMediaBatchId(undefined,Crypto.randomUUID);
  mutation.current=true;setBusy(true);setError('');setProgress('Görüntüler cihazda şifreleniyor…');
  const encrypted:Picked[]=[];let batchBytes=0;
  try{
   for(const file of rawFiles){
    const encryptedUri=await encryptClinicalMediaFile(file.uri,userId,patientId,CLINICAL_MEDIA_MAX_FILE_BYTES,'archive');
    encrypted.push({...file,uri:encryptedUri,encryptedUri,previewUri:file.uri});
    const encryptedInfo=await FS.getInfoAsync(encryptedUri);
    const plainBytes=encryptedInfo.exists&&Number.isFinite(encryptedInfo.size)?encryptedInfo.size-40:0;
    if(plainBytes<1||plainBytes>CLINICAL_MEDIA_MAX_FILE_BYTES)throw Error('Klinik görüntünün gerçek boyutu doğrulanamadı veya 12 MiB sınırını aşıyor.');
    batchBytes+=plainBytes;
    if(batchBytes>CLINICAL_MEDIA_MAX_BATCH_BYTES)throw Error('Tek klinik arşiv yüklemesinde toplam boyut en fazla 96 MiB olabilir.');
    if(!current()||picker!==pickerGeneration.current){await Promise.all(encrypted.map(item=>deleteClinicalMediaVaultFile(item.encryptedUri!).catch(()=>{})));return;}
   }
   const intent:PendingUpload={version:3,batchId,userId,patientId,mediaType:type,toothNumber:mediaToothNumber.trim()||undefined,note:mediaNote.trim().slice(0,2000)||undefined,files:encrypted,updatedAt:Date.now()};
   await uploadStore.setItemAsync(uploadKey,JSON.stringify(storedPending(intent)));
   if(!current()||picker!==pickerGeneration.current){await Promise.all(encrypted.map(item=>deleteClinicalMediaVaultFile(item.encryptedUri!).catch(()=>{})));return;}
   setMediaType(type);setPendingBatchId(batchId);setPendingOwner(owner);setPending(encrypted);setError('');setProgress('Şifreli yükleme taslağı kaydedildi.');setByteProgress({loaded:0,total:0,lengthComputable:false});
  }catch(error){
   await Promise.all(encrypted.map(item=>deleteClinicalMediaVaultFile(item.encryptedUri!).catch(()=>{})));
   throw error;
  }finally{if(current()){mutation.current=false;setBusy(false)}}
 }
 async function pick(type:'PHOTO'|'RADIOGRAPH'){
  if(!current()||mutation.current||uncertain||readOnly||!uploadReady||uploadBlocked||pending.length)return;
  const picker=++pickerGeneration.current;
  try{
   const permission=await ImagePicker.requestMediaLibraryPermissionsAsync();
   if(!current()||picker!==pickerGeneration.current||mutation.current||uncertain)return;
   if(!permission.granted)throw Error('Klinik görüntü seçmek için fotoğraf izni gerekli.');
   const result=await ImagePicker.launchImageLibraryAsync({mediaTypes:['images'],allowsMultipleSelection:true,quality:.9,selectionLimit:CLINICAL_MEDIA_PICKER_MAX_FILES});
   if(!current()||picker!==pickerGeneration.current||mutation.current||uncertain||result.canceled)return;
   await stageAssets(type,result.assets,picker);
  }catch(e){if(current()&&picker===pickerGeneration.current)setError(e instanceof Error?e.message:'Görüntüler seçilemedi.')}
 }
 async function capturePhoto(){
  if(!current()||mutation.current||uncertain||readOnly||!uploadReady||uploadBlocked||pending.length)return;
  const picker=++pickerGeneration.current;
  try{
   const permission=await ImagePicker.requestCameraPermissionsAsync();
   if(!current()||picker!==pickerGeneration.current||mutation.current||uncertain)return;
   if(!permission.granted)throw Error('Klinik fotoğraf çekmek için kamera izni gerekli.');
   const result=await ImagePicker.launchCameraAsync({mediaTypes:['images'],quality:.9});
   if(!current()||picker!==pickerGeneration.current||mutation.current||uncertain||result.canceled)return;
   await stageAssets('PHOTO',result.assets,picker);
  }catch(e){if(current()&&picker===pickerGeneration.current)setError(e instanceof Error?e.message:'Klinik fotoğraf çekilemedi.')}
 }
async function savePending(files:Picked[]){
  if(files.length){
   const batchId=ensureClinicalMediaBatchId(pendingBatchId,Crypto.randomUUID);
   const version=files.every(file=>!!file.encryptedUri)?3:1;
   await uploadStore.setItemAsync(uploadKey,JSON.stringify(storedPending({version,batchId,userId,patientId,mediaType,toothNumber:mediaToothNumber.trim()||undefined,note:mediaNote.trim().slice(0,2000)||undefined,files,updatedAt:Date.now()})));
  }else await uploadStore.deleteItemAsync(uploadKey);
  await cleanupOrphanedClinicalMediaVaultFiles(userId,patientId,files.flatMap(file=>file.encryptedUri?[file.encryptedUri]:[]));
 }
async function upload(reconcile=false){
  if(!current()||mutation.current||readOnly||(uncertain&&!reconcile)||pendingOwner!==owner||!pending.length||!uploadReady||uploadBlocked||!CLINICAL_MEDIA_BATCH_ID_PATTERN.test(pendingBatchId))return;
  if(mediaToothNumber.trim()&&!FDI_RE.test(mediaToothNumber.trim())){setError('FDI diş numarası geçersiz: 11-48 arasında iki haneli olmalı (örn. 36). Numarayı düzeltip yeniden kaydedin.');return;}
  mutation.current=true;setBusy(true);setError('');setByteProgress({loaded:0,total:0,lengthComputable:false});
  const files=[...pending];let remaining=[...files],completed=0;
  try{
   for(const original of files){
    if(!current())return;
    setProgress(completed+' / '+files.length+' görüntü doğrulandı');
    const receipt=await getPatientMediaUpload(token,patientId,original.requestKey);
    if(!current())return;
    let file=original;
    if(!receipt.found){
     if(!file.encryptedUri){
      const encryptedUri=await encryptClinicalMediaFile(file.uri,userId,patientId,12*1024*1024,'archive');
      file={...file,uri:encryptedUri,encryptedUri};
      remaining=remaining.map(item=>item.requestKey===file.requestKey?file:item);
      await savePending(remaining);if(!current())return;setPending(remaining);
     }
     await validateClinicalMediaVaultFile(file.encryptedUri!,userId,patientId,12*1024*1024,'archive');
     const tempUri=await decryptClinicalMediaFile(file.encryptedUri!,userId,patientId,file.name,'archive');
     try{
      await uploadPatientMedia(token,patientId,{uri:tempUri,name:file.name,type:file.type},mediaToothNumber.trim()||undefined,mediaType,file.requestKey,pendingBatchId,value=>{if(current())setByteProgress(value)},mediaNote.trim().slice(0,2000)||undefined);
     }finally{await deleteClinicalMediaTemp(tempUri).catch(()=>{});}
    }
    if(!current())return;
    completed++;remaining=remaining.filter(item=>item.requestKey!==file.requestKey);
    await savePending(remaining);if(!current())return;setPending(remaining);
    if(file.encryptedUri)await deleteClinicalMediaVaultFile(file.encryptedUri).catch(()=>{});
    setProgress(completed+' / '+files.length+' görüntü kaydedildi');setByteProgress({loaded:0,total:0,lengthComputable:false});
   }
   if(!remaining.length){setPendingOwner('');setPendingBatchId('');setUncertain(false);setProgress(completed+' görüntü kaydedildi');}
   await loader.current();
  }catch(e){
   if(current()){
    const code=(e as {code?:string})?.code;
    const status=(e as {status?:number})?.status;
    const failure=classifyClinicalMediaUploadFailure(status,code,isMissingApiRoute404(e));
    setUncertain(failure==='UNCERTAIN');
    const recovery=failure==='LOCAL'
     ?' Sunucuya yeni dosya gönderilmedi; bekleyen taslağı ve sunucu fişini kontrol edip eksik görüntüyü yeniden seçebilirsiniz.'
     :failure==='CONFIGURATION'
     ?' Sunucu klinik görüntü yükleme makbuzu/kurtarma API rotasını veya anahtarını desteklemiyor. Dosya yüklenmeden önce istek durduruldu; şifreli taslak cihazda korunuyor. Sunucu güncellenene kadar taslağı silmeyin veya yeni grup oluşturmayın.'
     :failure==='REJECTED'
     ?' Sunucu yeni kaydı kabul etmedi. Yükleme grubunu temizleyip daha küçük bir grup seçebilirsiniz.'
     :' Aynı işlem anahtarları güvenli taslakta korundu; devam ettiğinizde sunucu fişleri kontrol edilerek eksik dosyalar yüklenir.';
    setError((e instanceof Error?e.message:'Yükleme tamamlanamadı.')+recovery);
    void loader.current();
   }
  }finally{if(current()){mutation.current=false;setBusy(false)}}
 }
async function clearPending(){
  if(!current()||mutation.current||readOnly||pendingOwner!==owner||!pending.length||!uploadReady)return;
  mutation.current=true;setBusy(true);setError('');
  try{
   const found:Picked[]=[];
   for(const file of pending){const receipt=await getPatientMediaUpload(token,patientId,file.requestKey);if(!current())return;if(receipt.found)found.push(file);}
   if(found.length){
    const remaining=pending.filter(file=>!found.some(saved=>saved.requestKey===file.requestKey));
    await savePending(remaining);if(!current())return;setPending(remaining);
    await Promise.all(found.filter(file=>file.encryptedUri).map(file=>deleteClinicalMediaVaultFile(file.encryptedUri!).catch(()=>{})));
    setProgress(found.length+' görüntünün sunucu kaydı bulundu; yeniden yüklenmedi.');
    if(!remaining.length){setPendingOwner('');setPendingBatchId('');}
    await loader.current();return;
   }
   await clearClinicalMediaDraft(
    ()=>uploadStore.deleteItemAsync(uploadKey),
    ()=>cleanupOrphanedClinicalMediaVaultFiles(userId,patientId,[])
   );
   if(!current())return;
   setPending([]);setPendingBatchId('');setPendingOwner('');setProgress('Bekleyen taslak kaldırıldı.');setError('');
  }catch(e){if(current())setError((e instanceof Error?e.message:'Sunucu fişleri kontrol edilemedi.')+' Taslak korunuyor; bağlantı geldiğinde yeniden kontrol edin.')}
  finally{if(current()){mutation.current=false;setBusy(false)}}
 }
async function remove(id?:number,reconcile=false){
  if(!current()||mutation.current||readOnly||(uncertain&&!reconcile)||loadedOwner!==owner)return;
  mutation.current=true;setBusy(true);
  try{
   if(id!==undefined)await deleteMedia(token,patientId,id);else await deleteAllPatientMedia(token,patientId);
   if(!current())return;
   setUncertain(false);setUncertainDelete(undefined);setError('');setPreview(null);setSelected([]);
   await loader.current();
  }catch(e){
   if(current()){
    setUncertain(true);setUncertainDelete(id??null);
    setError((e instanceof Error?e.message:'Silme durumu doğrulanamadı.')+' Silme isteği sunucuda tamamlanmış olabilir. Aynı işlemi güvenli şekilde doğrulamak için aşağıdaki düğmeyi kullanın.');
    void loader.current();
   }
  }finally{if(current()){mutation.current=false;setBusy(false)}}
}
 function confirmDelete(id?:number){if(!current()||mutation.current||uncertain||readOnly||loadedOwner!==owner)return;Alert.alert(id?'Görsel silinsin mi?':'Tüm görseller silinsin mi?','Bu işlem geri alınamaz.',[{text:'Vazgeç',style:'cancel'},{text:'Sil',style:'destructive',onPress:()=>void remove(id)}])}
 async function analyze(){if(!current()||mutation.current||uncertain||readOnly||loadedOwner!==owner||!selected.length)return;setComposeIds([...selected]);setComposeTooth(toothNumber);setComposeNotes(clinicalNotes);setComposeOpen(true);setOpen(false)}
 function toggle(id:number){if(!current()||mutation.current||uncertain||readOnly||loadedOwner!==owner||!visibleItems.some(item=>item.id===id))return;setSelected(previous=>previous.includes(id)?previous.filter(x=>x!==id):previous.length<ANALYSIS_MAX_IMAGES?[...previous,id]:previous)}
 return <View><Text style={{color:'#718096',fontSize:11,fontWeight:'800'}}>KLİNİK ARŞİV</Text><Text style={{fontSize:20,fontWeight:'800',color:'#102033',marginTop:5}}>Klinik Görseller</Text><Text style={{color:'#53657B',marginVertical:8}}>Fotoğraf ve röntgenleri bu hastanın profilinde saklayın.</Text><View style={{gap:8,marginTop:4}}><View style={{flexDirection:'row',gap:8}}><Pressable accessibilityRole="button" disabled={readOnly||busy||uncertain||!uploadReady||uploadBlocked||pending.length>0} onPress={()=>void pick('RADIOGRAPH')} style={{flex:1,minHeight:44,borderWidth:1,borderColor:'#1769AA',borderRadius:12,alignItems:'center',justifyContent:'center',backgroundColor:'white',opacity:(readOnly||busy||uncertain||!uploadReady||uploadBlocked||pending.length>0)?0.5:1}}><Text style={{color:'#1769AA',fontWeight:'700'}}>▦ Röntgen Ekle</Text></Pressable><Pressable accessibilityRole="button" disabled={readOnly||busy||uncertain||!uploadReady||uploadBlocked||pending.length>0} onPress={()=>void pick('PHOTO')} style={{flex:1,minHeight:44,borderWidth:1,borderColor:'#1769AA',borderRadius:12,alignItems:'center',justifyContent:'center',backgroundColor:'white',opacity:(readOnly||busy||uncertain||!uploadReady||uploadBlocked||pending.length>0)?0.5:1}}><Text style={{color:'#1769AA',fontWeight:'700'}}>▧ Fotoğraf Ekle</Text></Pressable></View><Pressable accessibilityRole="button" disabled={readOnly||busy||uncertain||!uploadReady||uploadBlocked||pending.length>0} onPress={()=>capturePhoto()} style={{minHeight:46,borderRadius:12,backgroundColor:(readOnly||busy||uncertain||!uploadReady||uploadBlocked||pending.length>0)?'#8FB6D8':'#1769AA',alignItems:'center',justifyContent:'center'}}><Text style={{color:'white',fontWeight:'800'}}>▣ Kamerayla Fotoğraf Çek</Text></Pressable></View>{pendingOwner===owner&&pending.length>0&&<View><Text style={{color:'#53657B'}}>{pending.length} {mediaType==='RADIOGRAPH'?'röntgen':'fotoğraf'} seçildi · güvenli taslakta</Text><View style={{gap:6,marginTop:6}}><Text style={{color:'#10233F',fontWeight:'700'}}>FDI diş numarası (isteğe bağlı)</Text><TextInput accessibilityLabel="Klinik arşiv FDI diş numarası" value={mediaToothNumber} onChangeText={setMediaToothNumber} editable={!readOnly&&!busy} maxLength={2} keyboardType="number-pad" placeholder="Örn: 36" style={{borderWidth:1,borderColor:'#DCE3EB',borderRadius:9,padding:10,color:'#10233F'}}/><Text style={{color:'#10233F',fontWeight:'700'}}>Klinik not (isteğe bağlı)</Text><TextInput accessibilityLabel="Klinik arşiv notu" value={mediaNote} onChangeText={setMediaNote} editable={!readOnly&&!busy} maxLength={2000} multiline placeholder="Görüntüye ait kısa klinik not" style={{borderWidth:1,borderColor:'#DCE3EB',borderRadius:9,padding:10,minHeight:58,textAlignVertical:'top',color:'#10233F'}}/></View><ScrollView horizontal>{pending.map(file=><View key={`${imageScope}:${file.requestKey}`} style={{width:82,height:82,margin:4,borderRadius:8,backgroundColor:'#EEF3FA',alignItems:'center',justifyContent:'center'}}>{file.previewUri||!file.encryptedUri?<Image source={{uri:file.previewUri||file.uri}} style={{width:72,height:72,borderRadius:8}}/>:<><Text style={{fontSize:22}}>🔒</Text><Text style={{fontSize:10,color:'#53657B'}}>Şifreli</Text></>}</View>)}</ScrollView>{button(uncertain?'Bekleyen yüklemeyi güvenle doğrula':'Kaydet',()=>void upload(uncertain),readOnly||busy||!uploadReady||uploadBlocked||fdiInvalid)}{fdiInvalid&&<Text accessibilityRole="alert" style={{color:'#B42318',fontSize:12}}>FDI diş numarası 11-48 arasında iki haneli olmalı (örn. 36).</Text>}{!busy&&button('Seçimi kaldır',()=>void clearPending(),readOnly||fdiInvalid)}</View>}{!!progress&&<Text style={{color:'#53657B'}}>{progress}</Text>}{uploadBlocked&&<Text accessibilityRole="alert" style={{color:'#B42318'}}>Güvenli taslak okunamadı. Bu oturumda klinik görüntü yüklemesi engellendi.</Text>}{busy&&byteProgress.lengthComputable&&byteProgress.total>0&&<View style={{gap:5,marginVertical:6}}><View style={{height:7,backgroundColor:'#E8EEF5',borderRadius:8,overflow:'hidden'}}><View style={{height:7,width:`${Math.min(100,Math.round(byteProgress.loaded/byteProgress.total*100))}%`,backgroundColor:'#1769AA',borderRadius:8}}/></View><Text style={{color:'#53657B',fontSize:12}}>{Math.min(100,Math.round(byteProgress.loaded/byteProgress.total*100))}% · {Math.ceil(byteProgress.loaded/1024)} / {Math.ceil(byteProgress.total/1024)} KB</Text></View>}{busy&&<ActivityIndicator/>}{!!error&&<Text accessibilityRole="alert" style={{color:'#B42318',marginVertical:8}}>{error}</Text>}{uncertain&&uncertainDelete!==undefined&&button('Silme durumunu güvenle doğrula',()=>void remove(uncertainDelete??undefined,true),readOnly||busy||loadedOwner!==owner)}
 <Pressable accessibilityRole="button" accessibilityLabel="Klinik görselleri aç" accessibilityState={{disabled:loadedOwner!==owner}} onPress={()=>{if(!current()||loadedOwner!==owner||mutation.current||uncertain)return;setOpen(true);void loader.current()}}><View style={{flexDirection:'row',gap:6,marginTop:10}}>{visibleItems.slice(0,3).map(item=><Image key={clinicalMediaImageKey(imageScope,item.id,'thumbnail')} source={clinicalMediaImageSource(item.thumbnail_url||item.url,token)} style={{flex:1,height:90,borderRadius:10}}/>)}</View><Text style={{color:'#53657B',fontSize:12,marginTop:8}}>{selected.length} / {ANALYSIS_MAX_IMAGES} AI analiz görüntüsü seçildi</Text><Text style={{color:'#1769AA',paddingVertical:12}} >{visibleItems.length?`${visibleItems.length}${cursor?'+':''} klinik görsel · Tümünü aç ›`:loading||loadedOwner!==owner?'Görseller yükleniyor…':error?'Galeri yeniden dene':'Henüz fotoğraf veya röntgen kaydedilmedi.'}</Text></Pressable>
 <Modal visible={open&&loadedOwner===owner} onRequestClose={()=>preview?setPreview(null):setOpen(false)}><View style={{flex:1,paddingTop:40,backgroundColor:'white'}}><View style={{flexDirection:'row',justifyContent:'space-between',paddingHorizontal:10}}><Text style={{fontSize:20,fontWeight:'800',padding:12,color:'#10233F'}}>{preview?'Klinik görsel':'Klinik Görseller'}</Text>{button(preview?'Geri':'Kapat ✕',()=>preview?setPreview(null):setOpen(false))}</View>{preview?<View style={{flex:1}}><View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',paddingHorizontal:10}}><Text style={{fontSize:20,fontWeight:'800',padding:12,color:'#102333'}}>Klinik görsel</Text><Pressable accessibilityRole="button" accessibilityLabel="Önizlemeyi kapat" onPress={()=>setPreview(null)} style={{width:36,height:36,borderRadius:18,backgroundColor:'#FDECEA',alignItems:'center',justifyContent:'center',marginRight:10}}><Text style={{color:'#D32F2F',fontSize:20,fontWeight:'800'}}>✕</Text></Pressable></View><View style={{alignItems:'center',width:'100%',paddingHorizontal:16,paddingTop:4}}>{/* V75→V102: zoom sadece FOTOĞRAFI büyütür — çerçeve ekran boyutunda sabit kalır
      (yükseklik ~%62). V101'in GERÇEK HATASI: bu çerçeve sayfanın ScrollView'u İÇİNDEYDİ
      — Android'de ScrollView dikey sürüklemeyi kendine alıyordu, PanResponder hiç
      devreye giremiyordu (V100'de çalışan aşağı/yukarı da böyle kırıldı). V102 KÖK
      ÇÖZÜM: çerçeve + zoom satırı hiçbir ScrollView'un İÇİNDE DEĞİL (kendi sabit
      alanında) — jest sahibi kesinleşir; zoom>1 iken dokunuşta responder alınır, tek
      parmak pan sağ/sol/yukarı/aşağı kenarlara clamp'li. Sayfa kaydırması (meta +
      aydınlatma barı) kendi ScrollView'unda yaşamaya devam eder. */}<View key={clinicalMediaImageKey(imageScope,preview.id,'original')} {...imagePanResponder.panHandlers} accessibilityLabel="Klinik görsel önizleme, büyütünce parmakla kaydırın" style={{width:frameWidth,height:frameHeight,borderRadius:12,backgroundColor:'#0B1420',overflow:'hidden',alignItems:'center',justifyContent:'center'}}><View style={{width:frameWidth*zoom,height:frameHeight*zoom,transform:[{translateX:pan.x},{translateY:pan.y}]}}><Image resizeMode="contain" key={clinicalMediaImageKey(imageScope,preview.id,'thumbnail')} source={clinicalMediaImageSource(preview.thumbnail_url||preview.url,token)} style={{width:'100%',height:'100%'}}/><Image resizeMode="contain" key={clinicalMediaImageKey(imageScope,preview.id,'original')} source={clinicalMediaImageSource(preview.url,token)} style={{width:'100%',height:'100%',position:'absolute',left:0,top:0,opacity:previewOriginalReady?1:0}} onLoad={()=>setPreviewOriginalReady(true)}/>{exposure!==50&&<View pointerEvents="none" style={{position:'absolute',left:0,top:0,right:0,bottom:0,backgroundColor:exposure<50?'#000000':'#FFFFFF',opacity:exposure<50?(50-exposure)/50*.55:(exposure-50)/50*.4}}/>}</View></View><View style={{flexDirection:'row',marginTop:8,alignItems:'center',gap:2}}>{button('−',()=>changeZoom(-.5))}<Text accessibilityLabel={`Yakınlaştırma düzeyi ${Math.round(zoom*10)/10}`} style={{color:'#53657B',fontSize:13,fontWeight:'800',minWidth:38,textAlign:'center'}}>{Math.round(zoom*10)/10}×</Text>{button('＋',()=>changeZoom(.5))}</View></View><ScrollView contentContainerStyle={{paddingHorizontal:16,paddingBottom:30,alignItems:'center'}}><Text style={{color:'#10233F',fontWeight:'700',alignSelf:'flex-start',marginTop:10}}>{preview.media_type==='RADIOGRAPH'?'Röntgen':'Klinik fotoğraf'}{preview.uploaded_at?` · ${new Date(preview.uploaded_at).toLocaleString('tr-TR')}`:''}</Text><Text style={{color:'#53657B',alignSelf:'flex-start'}}>{preview.tooth_number?`Diş ${preview.tooth_number}`:''}{preview.note?` · ${preview.note}`:''}{!preview.tooth_number&&!preview.note?'Not eklenmemiş.':''}</Text><View style={{flexDirection:'row',gap:6,marginTop:12,alignItems:'center',justifyContent:'space-between',alignSelf:'stretch',flexWrap:'wrap'}}><Pressable accessibilityRole="checkbox" accessibilityState={{checked:selected.includes(preview.id)}} disabled={readOnly||busy||uncertain} onPress={()=>toggle(preview.id)} style={{minHeight:44,paddingHorizontal:8,justifyContent:'center'}}><Text style={{color:'#1769AA',fontWeight:'700'}}>{selected.includes(preview.id)?'☑ Analiz için seçildi':'☐ Analiz için seç'}</Text></Pressable>{button('Görseli Sil',()=>confirmDelete(preview.id),readOnly||busy||uncertain)}</View>
<View style={{width:'100%',marginTop:2}}>
<View style={{flexDirection:'row',alignItems:'center',justifyContent:'space-between',paddingHorizontal:4,paddingTop:2}}><Text style={{color:'#53657B',fontSize:12,fontWeight:'700'}}>Aydınlatma / Karartma</Text><View style={{flexDirection:'row',alignItems:'center',gap:12}}>{exposure!==50&&<Pressable accessibilityRole="button" accessibilityLabel="Aydınlatmayı sıfırla" hitSlop={8} onPress={()=>setExposure(50)}><Text style={{color:'#1769AA',fontSize:12,fontWeight:'800'}}>Sıfırla</Text></Pressable>}<Text accessibilityLabel={`Aydınlatma ölçüsü ${exposure}, 50 normal`} style={{color:'#10233F',fontSize:12,fontWeight:'800',minWidth:104,textAlign:'right'}}>{exposure===50?'Normal · 50':exposure<50?`Karartma · ${exposure}`:`Aydınlatma · ${exposure}`}</Text></View></View>
<View style={{flexDirection:'row',alignItems:'center',gap:8,marginTop:2}}>
<View style={{width:10,height:10,borderRadius:5,backgroundColor:'#10233F'}}/>
<View ref={exposureTrack} onLayout={event=>{exposureGeom.current={pageX:0,width:event.nativeEvent.layout.width}}} {...exposureResponder.panHandlers} accessibilityRole="adjustable" accessibilityLabel="Görsel aydınlatma ölçüsü, 0 en karanlık 100 en aydınlık" style={{flex:1,height:44,justifyContent:'center'}}>
<View style={{height:6,borderRadius:3,backgroundColor:'#E5EAF0',overflow:'hidden'}}><View style={{position:'absolute',left:'50%',width:2,marginLeft:-1,top:0,bottom:0,backgroundColor:'#C9D6E4'}}/>{exposure<50&&<View style={{position:'absolute',left:`${exposure}%`,right:'50%',top:0,bottom:0,backgroundColor:'#10233F'}}/>}{exposure>50&&<View style={{position:'absolute',left:'50%',right:`${100-exposure}%`,top:0,bottom:0,backgroundColor:'#1769AA'}}/>}</View>
<View pointerEvents="none" style={{position:'absolute',top:10,left:`${exposure}%`,marginLeft:-12,width:24,height:24,borderRadius:12,backgroundColor:'#FFFFFF',borderWidth:2,borderColor:'#10233F',elevation:3}}/>
</View>
<View style={{width:10,height:10,borderRadius:5,borderWidth:2,borderColor:'#10233F',backgroundColor:'#FFFFFF'}}/>
</View>
<Text style={{color:'#718096',fontSize:11,marginTop:2,paddingHorizontal:4}}>Röntgeni film masası gibi inceleyin: barı elle kaydırarak aydınlatın/karartın. Görselin kendisi, kaydı ve AI analizi değişmez.</Text>
</View></ScrollView></View>:<><View style={{flexDirection:'row',flexWrap:'wrap',paddingHorizontal:10}}>{button(patientMediaSelectAllLabel(selected,visibleItems.map(x=>x.id),ANALYSIS_MAX_IMAGES),()=>{if(!current()||mutation.current||uncertain||readOnly||loadedOwner!==owner)return;setSelected(patientMediaSelectAllIds(selected,visibleItems.map(x=>x.id),ANALYSIS_MAX_IMAGES))},readOnly||busy||uncertain||loadedOwner!==owner||visibleItems.length===0)}{button('⋮ Tüm Görselleri Sil',()=>confirmDelete(),readOnly||busy||uncertain||visibleItems.length===0)}</View><Text style={{paddingHorizontal:22,color:'#53657B'}}>{selected.length} seçili · Sunucu bir analizde en fazla {ANALYSIS_MAX_IMAGES} görüntü kabul ediyor.</Text>{selected.length>0&&<View style={{paddingHorizontal:16,gap:7}}><Text style={{color:'#10233F',fontWeight:'700'}}>Diş numarası (isteğe bağlı)</Text><TextInput accessibilityLabel="Klinik görsel analizi FDI diş numarası" value={toothNumber} onChangeText={setToothNumber} editable={!busy&&!uncertain&&!readOnly} maxLength={10} placeholder="Örn: 36 veya 36,46" style={{borderWidth:1,borderColor:'#DCE3EB',borderRadius:9,padding:11,color:'#10233F'}}/><Text style={{color:'#10233F',fontWeight:'700',marginTop:5}}>Kısa klinik bilgi (isteğe bağlı)</Text><TextInput accessibilityLabel="Klinik görsel analizi klinik bilgisi" value={clinicalNotes} onChangeText={setClinicalNotes} editable={!busy&&!uncertain&&!readOnly} maxLength={4000} multiline placeholder="Şikâyet, anamnez ve klinik bulgular" style={{borderWidth:1,borderColor:'#DCE3EB',borderRadius:9,padding:11,minHeight:78,textAlignVertical:'top',color:'#10233F'}}/></View>}{button('Seçilenleri AI ile Analiz Et',()=>void analyze(),readOnly||busy||uncertain||!selected.length)}{!!error&&<Text accessibilityRole="alert" style={{paddingHorizontal:22,color:'#B42318'}}>{error}</Text>}{!loading&&!!error&&button('Galeriyi yeniden yükle',()=>void loader.current(),busy)}{!loading&&!error&&items.length===0&&<Text style={{padding:22,color:'#53657B'}}>Bu hastaya ait klinik görsel bulunmuyor.</Text>}<FlatList data={visibleItems} numColumns={2} keyExtractor={item=>clinicalMediaImageKey(imageScope,item.id,'thumbnail')} contentContainerStyle={{padding:12}} refreshing={loading} onRefresh={()=>{if(!mutation.current&&!uncertain&&loadedOwner===owner)void loader.current()}} onEndReached={()=>{if(loadedOwner===owner&&cursor&&!loading&&!error&&!uncertain&&!mutation.current)void loader.current(true)}} renderItem={({item})=><View style={{width:'50%',padding:5}}><Pressable accessibilityRole="button" onPress={()=>{if(!current()||loadedOwner!==owner||mutation.current||uncertain)return;setPreview(item);setZoom(1);setPreviewOriginalReady(false);setPan({x:0,y:0});setExposure(50)}}><Image source={clinicalMediaImageSource(item.thumbnail_url||item.url,token)} style={{height:130,borderRadius:10}}/><Text style={{color:'#53657B'}}>{item.media_type==='RADIOGRAPH'?'Röntgen':'Fotoğraf'}</Text></Pressable><Pressable accessibilityRole="checkbox" accessibilityState={{checked:selected.includes(item.id)}} disabled={readOnly||busy||uncertain} onPress={()=>toggle(item.id)} style={{padding:12}}><Text style={{color:'#1769AA'}}>{selected.includes(item.id)?'☑ Seçili':'☐ Analiz için seç'}</Text></Pressable></View>} ListFooterComponent={cursor?button('Diğer görseller',()=>void loader.current(true),loading):null}/></>}</View></Modal><Modal visible={composeOpen&&loadedOwner===owner} onRequestClose={()=>{setComposeOpen(false);setOpen(true)}}><View style={{flex:1,paddingTop:40,backgroundColor:'#F5F7FB'}}><View style={{flexDirection:'row',alignItems:'center',justifyContent:'space-between',paddingHorizontal:16,paddingBottom:10}}><View style={{flex:1}}><Text style={{fontSize:20,fontWeight:'800',color:'#10233F'}}>Dental AI Analizi</Text><Text style={{fontSize:13,color:'#53657B'}}>{composeIds.length} / {ANALYSIS_MAX_IMAGES} kayıtlı görüntü · yeni görüntülerle birlikte toplam sınır {ANALYSIS_MAX_IMAGES}</Text></View><Pressable accessibilityRole="button" onPress={()=>{setComposeOpen(false);setOpen(true)}} style={{padding:12}}><Text style={{color:'#1769AA',fontWeight:'800'}}>Geri</Text></Pressable></View><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{padding:14,paddingBottom:36}}><Text style={{color:'#10233F',fontWeight:'700',marginBottom:8}}>Seçtiğiniz kayıtlı klinik görüntüler</Text><ScrollView horizontal>{composeIds.map(id=>{const item=visibleItems.find(value=>value.id===id);return <View key={clinicalMediaImageKey(imageScope,id,'analysis')} style={{width:112,marginRight:8}}>{item?<Image source={clinicalMediaImageSource(item.thumbnail_url||item.url,token)} resizeMode="cover" style={{width:104,height:90,borderRadius:10}}/>:<View style={{width:104,height:90,borderRadius:10,backgroundColor:'#E8EEF5',alignItems:'center',justifyContent:'center'}}><Text style={{color:'#53657B'}}>Kayıtlı #{id}</Text></View>}<Text style={{fontSize:11,color:'#53657B'}}>{item?.media_type==='RADIOGRAPH'?'Röntgen':item?'Fotoğraf':'Bekleyen görüntü' } · #{id}</Text></View>})}</ScrollView>{composeOpen&&loadedOwner===owner&&<NativeAnalysisUpload key={imageScope} token={token} userId={userId} patientId={patientId} patient={patient} existingMediaIds={composeIds} intentScope="patient-media" onExistingMediaIdsLoaded={ids=>{if(current())setComposeIds(ids)}} initialToothNumber={composeTooth} initialClinicalNotes={composeNotes} onCreated={async id=>{if(!current())return;setComposeOpen(false);setSelected([]);onAnalysis(id)}}/>}</ScrollView></View></Modal></View>;
}

