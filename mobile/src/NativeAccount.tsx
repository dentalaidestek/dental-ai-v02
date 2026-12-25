import NativeRelationships from './NativeRelationships';
import NativeProfessional from './NativeProfessional';
import NativePushSettings from './NativePushSettings';
import React,{useCallback,useEffect,useRef,useState} from 'react';
import {ActivityIndicator,Alert,AppState,Image,Pressable,RefreshControl,ScrollView,StyleSheet,Text,TextInput,View} from 'react-native';
import {useIsFocused} from '@react-navigation/native';
import * as ImagePicker from 'expo-image-picker';
import {User} from './api';
import {activeBaseRoot} from './apiBase';
import * as SecureStore from 'expo-secure-store';
import {Account,accountAction,getAccount} from './authApi';
import {useRealtime} from './realtime';
import {reportSessionExpiry} from './sessionExpiry';
import useSessionRenderKey from './useSessionRenderKey';
import {ApiError} from './api';

// Kullanıcıya gösterilen hata metinleri sabit ve dosttur; teknik ayrıntı (HTTP/stack) ekrana sızmaz.
function friendlyError(e:unknown,fallback:string):string{
 if(e instanceof ApiError){
  if(e.status===401)return 'Oturumunuz sona erdi. Lütfen tekrar giriş yapın.';
  if(e.status===408||e.status>=500)return 'Bağlantı sorunu var. İnternet bağlantınızı kontrol edip tekrar deneyin.';
 }
 return fallback;
}

export default function NativeAccount({token,user,onChanged,signOut,onMessages,onNotifications,onExperts,onAcademic,onHistory,onPublicProfile,onExpertProfile,onClinics,onSavedPosts}:{token:string;user:User;onChanged:(user:User)=>void;signOut:()=>void;onMessages:()=>void;onNotifications:()=>void;onExperts:()=>void;onAcademic:()=>void;onHistory:()=>void;onPublicProfile?:()=>void;onExpertProfile?:(id:number)=>void;onClinics?:()=>void;onSavedPosts?:()=>void}){
 const focused=useIsFocused(),{lastEvent}=useRealtime(),[data,setData]=useState<Account|null>(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[refreshing,setRefreshing]=useState(false),[section,setSection]=useState(''),[name,setName]=useState(''),[username,setUsername]=useState(''),[currentPassword,setCurrentPassword]=useState(''),[password,setPassword]=useState(''),[confirmation,setConfirmation]=useState(''),[email,setEmail]=useState(''),[pendingEmail,setPendingEmail]=useState(''),[code,setCode]=useState(''),[show,setShow]=useState(false),[uncertain,setUncertain]=useState(false),[deleteUsername,setDeleteUsername]=useState(''),[deletePassword,setDeletePassword]=useState('');
 const accountRenderKey=useSessionRenderKey(token),photoRenderKey=useSessionRenderKey(`${token}:${data?.photo_url||''}`);
 const mounted=useRef(true),generation=useRef(0),lock=useRef(false),scope=useRef(accountRenderKey),changed=useRef(onChanged);scope.current=accountRenderKey;changed.current=onChanged;
 const load=useCallback(async()=>{const seq=++generation.current;setRefreshing(true);try{const result=await getAccount(token);if(!mounted.current||scope.current!==accountRenderKey||generation.current!==seq)return;setData(result);changed.current(result.user);setError('')}catch(e){if(mounted.current&&scope.current===accountRenderKey&&generation.current===seq)setError(friendlyError(e,'Hesap bilgileri alınamadı. Bağlantıyı kontrol edip yeniden deneyin.'))}finally{if(mounted.current&&scope.current===accountRenderKey&&generation.current===seq)setRefreshing(false)}},[token,accountRenderKey]);
 useEffect(()=>{mounted.current=true;setData(null);setPendingEmail('');setCurrentPassword('');setPassword('');setDeleteUsername('');setDeletePassword('');setSection('');return()=>{mounted.current=false;generation.current++}},[token]);
 useEffect(()=>{if(focused)void load();const listener=AppState.addEventListener('change',state=>{if(state==='active'&&focused)void load()});return()=>listener.remove()},[load,focused]);
 useEffect(()=>{if(lastEvent&&['PROFILE_UPDATED','PROFILE_PHOTO_UPDATED'].includes(String(lastEvent.event_type||lastEvent.type))&&Number(lastEvent.payload?.user_id||lastEvent.entity_id)===user.id)void load()},[lastEvent,load,user.id]);
 const live=data?.user||user;
 async function perform(action:Parameters<typeof accountAction>[1],values:Record<string,unknown>){if(lock.current||uncertain)return;lock.current=true;setBusy(true);setError('');setNotice('');try{const result=await accountAction(token,action,values);if(!mounted.current||scope.current!==accountRenderKey)return;if(result.requires_login){setCurrentPassword('');setPassword('');setConfirmation('');setCode('');setDeleteUsername('');setDeletePassword('');try{await SecureStore.setItemAsync('dai.pendingNotice',action==='password'?'Şifreniz başarıyla değiştirildi.':action==='email/confirm'?'E-posta adresiniz güncellendi; doğrulama bağlantısını kontrol edin.':action==='delete'?'Hesabınız kalıcı olarak silindi.':'Değişiklikler kaydedildi; oturumunuz yenilendi.')}catch{}reportSessionExpiry(token);return}if(result.pending_email){setPendingEmail(result.pending_email);setCode('');setNotice('Yeni e-posta adresinize gönderilen kodu girin.')}else{setNotice('Değişiklik kaydedildi.');setCurrentPassword('');setPassword('');setConfirmation('');await load()}}catch(e){if(mounted.current&&scope.current===accountRenderKey){const status=(e as {status?:number})?.status;if(status===403)setError('Yönetici hesapları uygulamadan yönetilmez; web panelindeki iki adımlı doğrulamayı kullanın.');else setError(friendlyError(e,'Hesap işlemi tamamlanamadı. Tekrar deneyin.'));if(!status||status===408||status>=500)setUncertain(true)}}finally{if(mounted.current&&scope.current===accountRenderKey){lock.current=false;setBusy(false)}}}
 async function photo(){if(lock.current||uncertain)return;try{const permission=await ImagePicker.requestMediaLibraryPermissionsAsync();if(!mounted.current||!permission.granted){if(mounted.current)setError('Profil fotoğrafı için galeri izni gerekli.');return}const result=await ImagePicker.launchImageLibraryAsync({mediaTypes:['images'],allowsEditing:true,aspect:[1,1],quality:.8,base64:true});if(!mounted.current||scope.current!==accountRenderKey||result.canceled)return;const image=result.assets[0];if(!image?.base64)throw Error('Fotoğraf okunamadı.');if(image.base64.length>Math.ceil(8*1024*1024*4/3)+4)throw Error('Profil fotoğrafı en fazla 8 MB olabilir.');await perform('profile-photo',{profile_photo_data:`data:${image.mimeType||'image/jpeg'};base64,${image.base64}`})}catch(e){if(mounted.current)setError(friendlyError(e,'Profil fotoğrafı seçilemedi. Tekrar deneyin.'))}}
 function toggle(key:string){if(busy)return;setSection(value=>value===key?'':key);setError('');setNotice('');setName(live.display_name);setUsername(live.username);setEmail(live.email||'');setCurrentPassword('');setPassword('');setConfirmation('');setDeleteUsername('');setDeletePassword('');setShow(false)}
 function confirmDeletion(){
  if(busy||uncertain)return;
  if(deleteUsername.trim().toLowerCase()!==String(live.username||'').trim().toLowerCase()){
   setError('Hesabı silmek için kullanıcı adınızı eksiksiz yazın.');return;
  }
  if(!deletePassword){setError('Hesabı silmek için mevcut şifrenizi girin.');return;}
  Alert.alert('Hesabı kalıcı olarak sil?', 'Bu işlem geri alınamaz. Kişisel profiliniz ve Akademik AI içerikleriniz silinir; hukuken saklanması gereken kayıtlar kimliğinizden ayrıştırılabilir.',[
   {text:'Vazgeç',style:'cancel'},
   {text:'Hesabı Kalıcı Olarak Sil',style:'destructive',onPress:()=>void perform('delete',{confirm_username:deleteUsername,password:deletePassword})}
  ]);
 }
 const button=(label:string,action:()=>void,primary=false,disabled=false,variant:'soft'|'outline'|'danger'='soft')=>{
  const container=variant==='danger'?s.buttonDanger:variant==='outline'?s.buttonOutline:primary?s.buttonPrimary:s.button;
  const text=variant==='danger'?s.textDanger:variant==='outline'?s.textOutline:primary?s.textPrimary:s.textSoft;
  return <Pressable accessibilityRole="button" disabled={busy||disabled} onPress={action} style={[s.button,container,(busy||disabled)&&{opacity:.5}]}><Text style={text}>{label}</Text></Pressable>;
 };
 const field=(label:string,value:string,setter:(value:string)=>void,secret=false)=><View style={{marginTop:12}}><Text style={s.label}>{label}</Text><TextInput accessibilityLabel={label} value={value} onChangeText={setter} editable={!busy&&!uncertain} secureTextEntry={secret&&!show} autoCapitalize="none" autoCorrect={false} autoComplete={secret?(label==='Mevcut şifre'?'current-password':'new-password'):'off'} style={s.input}/></View>;
 const heading=(key:string,title:string)=><Pressable accessibilityRole="button" accessibilityState={{expanded:section===key}} onPress={()=>toggle(key)} style={s.head}><View style={[s.headAccent,section===key&&s.headAccentOpen]}/><Text style={s.title}>{title}</Text><Text style={s.chev}>{section===key?'⌃':'⌄'}</Text></Pressable>;
 return <ScrollView style={s.page} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled" refreshControl={<RefreshControl refreshing={refreshing} onRefresh={()=>void load()}/>}>
 <View style={[s.card,s.profileCard]}>
  <View style={s.avatarRing}>{data?.photo_url?<Image key={photoRenderKey} source={{uri:activeBaseRoot()+data.photo_url,headers:{Authorization:'Bearer '+token}}} style={{width:82,height:82,borderRadius:41}}/>:<View style={{width:82,height:82,borderRadius:41,backgroundColor:'#E8F0FF',alignItems:'center',justifyContent:'center'}}><Text style={{fontSize:30,color:'#1769AA'}}>{live.display_name?.[0]||'D'}</Text></View>}</View>
  <Text style={s.profileName}>{live.display_name}</Text>
  <Text style={s.profileTitle}>{live.professional_title||'Diş hekimliği kullanıcısı'}</Text>
  {button('Profil Fotoğrafını Değiştir',()=>void photo(),false,uncertain,'outline')}
 </View>
 <View style={s.card}>{heading('personal','Kişisel Bilgiler')}{section==='personal'&&<><Text style={s.meta}>Kullanıcı adı: {live.username}</Text><Text style={s.meta}>E-posta: {live.email||'—'}</Text>{field('Ad soyad',name,setName)}{button('Ad Soyadı Kaydet',()=>void perform('display-name',{display_name:name}),true,uncertain)}<View style={{marginTop:12}}><Text style={s.label}>Kullanıcı adı</Text><TextInput accessibilityLabel="Kullanıcı adı" value={username} onChangeText={setUsername} editable={!busy&&!uncertain} autoCapitalize="none" autoCorrect={false} maxLength={80} style={s.input}/><Text style={s.meta}>En az 8 karakter</Text></View>{!!data?.next_username_change_at&&<Text style={s.meta}>Sonraki değişiklik: {new Date(data.next_username_change_at).toLocaleString('tr-TR')}</Text>}{button('Kullanıcı Adını Kaydet',()=>void perform('username',{username}),true,uncertain)}</>}</View>
 <View style={s.card}>{heading('professional','Mesleki durum ve belgelerim')}{section==='professional'&&<><Text style={s.meta}>Üniversite / kurum: {live.university||'—'}</Text><NativeProfessional key={accountRenderKey} mode="professional" token={token} onChanged={()=>void load()} onPublicProfile={onPublicProfile} onBusyChanged={setBusy} hasPhoto={!!data?.photo_url}/></>}</View>
 <View style={s.card}>{heading('expert','Uzman profilim')}{section==='expert'&&<NativeProfessional key={accountRenderKey} mode="expert" token={token} onChanged={()=>void load()} onPublicProfile={onPublicProfile} onBusyChanged={setBusy} hasPhoto={!!data?.photo_url}/>}</View>
 <View style={s.card}>{heading('security','Hesap Güvenliği')}{section==='security'&&<>{field('Mevcut şifre',currentPassword,setCurrentPassword,true)}{field('Yeni şifre',password,setPassword,true)}{field('Yeni şifre tekrarı',confirmation,setConfirmation,true)}{button(show?'Şifreleri Gizle':'Şifreleri Göster',()=>setShow(v=>!v),false,false,'outline')}<Text style={s.meta}>Şifre değiştiğinde tüm oturumlar kapatılır.</Text>{button('Şifreyi Değiştir',()=>{if(password.length<8||password!==confirmation){setError('En az 8 karakterli ve eşleşen şifreler girin.');return}void perform('password',{current_password:currentPassword,new_password:password,new_password_confirm:confirmation})},true,uncertain)}</>}</View>
 <View style={s.card}>{heading('email','E-posta Adresi')}{section==='email'&&<><Text style={s.meta}>Mevcut adres: {live.email||'—'}</Text>{data?.email_change_allowed?<>{field('Yeni e-posta',email,setEmail)}{field('Mevcut şifre',currentPassword,setCurrentPassword,true)}{button('Doğrulama Kodu Gönder',()=>void perform('email',{new_email:email,password:currentPassword}),true,uncertain)}{pendingEmail&&<><Text style={s.meta}>Kod gönderildi: {pendingEmail}</Text>{button('Kodu Yeniden Gönder',()=>void perform('email',{new_email:pendingEmail,password:currentPassword,renew:true}),false,uncertain)}<TextInput accessibilityLabel="E-posta değişikliği doğrulama kodu" value={code} onChangeText={v=>setCode(v.replace(/\D/g,''))} keyboardType="number-pad" maxLength={6} autoComplete="one-time-code" editable={!busy} style={s.input}/>{button('Yeni E-postayı Doğrula',()=>void perform('email/confirm',{code}),true,uncertain||code.length!==6)}</>}</>:<Text style={s.meta}>Yönetici e-posta adresi değiştirilemez.</Text>}</>}</View>
 <View style={s.card}>{heading('notifications','Cihaz Bildirimleri')}{section==='notifications'&&<NativePushSettings token={token} userId={user.id}/>}</View>
 {String(live.role||'').toUpperCase()!=='ADMIN'&&<View style={s.card}>
  {heading('account','Hesap İşlemleri')}
  {section==='account'&&<>
   <Text style={s.meta}>Bu işlem geri alınamaz. Hesabınıza erişim hemen kapatılır; kişisel profiliniz ve Akademik AI içerikleriniz silinir. Hukuken saklanması gereken işlem kayıtları kimliğinizden ayrıştırılabilir.</Text>
   {field('Kullanıcı adını onayla',deleteUsername,setDeleteUsername)}
   {field('Mevcut şifre',deletePassword,setDeletePassword,true)}
   <Pressable accessibilityRole="button" accessibilityLabel="Hesabı Kalıcı Olarak Sil" disabled={busy||uncertain} onPress={confirmDeletion} style={{backgroundColor:'#B42318',padding:14,borderRadius:12,marginTop:12,minHeight:48,justifyContent:'center',opacity:busy||uncertain?0.5:1}}>
    <Text style={{color:'white',fontWeight:'800',textAlign:'center'}}>Hesabı Kalıcı Olarak Sil</Text>
   </Pressable>
  </>}
 </View>}
 {busy&&<View style={{paddingVertical:16,alignItems:'center'}}><ActivityIndicator/></View>}{!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}{!!notice&&<Text accessibilityRole="alert" style={s.meta}>{notice}</Text>}{uncertain&&button('Hesap Durumunu Kontrol Et',()=>{void load();Alert.alert('İşlem durumunu kontrol edin','Kaydedilen bilgileri doğrulamadan aynı işlemi tekrar göndermeyin.',[{text:'Vazgeç',style:'cancel'},{text:'Kontrol ettim',onPress:()=>{setUncertain(false);setError('')}}])})}
 <View style={s.card}><View><Text style={s.title}>Hızlı Erişim</Text><View style={s.titleBar}/></View>{button('Mesajlar',onMessages)}{onClinics&&button('Klinik Bilgilerim',onClinics)}{/* V86: kullanıcı isteğiyle "Web Sitem" satırı Kaydedilenler ile değiştirildi — bookmark ikonuyla kaydedilen gönderiler buradan açılır. */}{onSavedPosts&&button('Kaydedilenler',onSavedPosts)}{onExpertProfile&&<NativeRelationships key={accountRenderKey} token={token} ownerId={user.id} onExpert={onExpertProfile} fullWidth/>}{button('Bildirimler',onNotifications)}{button('Uzmandan Destek Al',onExperts)}{button('Akademik AI',onAcademic)}{button('Analiz Geçmişi',onHistory)}</View>{button('Çıkış Yap',signOut,false,false,'danger')}
 </ScrollView>;
}
const s=StyleSheet.create({
 page:{flex:1,backgroundColor:'#F5F7FB'},content:{padding:16,paddingBottom:40,gap:14},
 card:{padding:16,borderWidth:1,borderColor:'#E5EAF0',borderRadius:16,backgroundColor:'white'},
 profileCard:{alignItems:'center',paddingVertical:20},
 avatarRing:{width:90,height:90,borderRadius:45,borderWidth:3,borderColor:'#E8F0FF',backgroundColor:'#FFFFFF',alignItems:'center',justifyContent:'center'},
 profileName:{fontSize:23,fontWeight:'900',color:'#102033',marginTop:12},
 profileTitle:{fontSize:14,color:'#53657B',marginTop:3},
 head:{paddingVertical:13,flexDirection:'row',alignItems:'center',gap:10},
 headAccent:{width:4,height:18,borderRadius:2,backgroundColor:'#D3DFEA'},
 headAccentOpen:{backgroundColor:'#0878F9'},
 title:{fontSize:17,fontWeight:'800',color:'#102033',flex:1},
 titleBar:{width:26,height:3,borderRadius:2,backgroundColor:'#0878F9',marginTop:4},
 chev:{fontSize:15,color:'#7A8CA3',fontWeight:'800'},
 meta:{color:'#53657B',lineHeight:22,marginTop:8},
 button:{padding:13,minHeight:46,borderRadius:12,marginTop:10,backgroundColor:'#E8F0FF',alignItems:'center',justifyContent:'center'},
 buttonPrimary:{backgroundColor:'#071B35'},
 buttonOutline:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#BFD3EA'},
 buttonDanger:{backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#E5C6C6'},
 textPrimary:{color:'white',fontWeight:'800',textAlign:'center'},
 textSoft:{color:'#1769AA',fontWeight:'800',textAlign:'center'},
 textOutline:{color:'#123C66',fontWeight:'800',textAlign:'center'},
 textDanger:{color:'#B42318',fontWeight:'800',textAlign:'center'},
 label:{fontWeight:'700',color:'#102033',marginBottom:7},
 input:{borderWidth:1,borderColor:'#DCE3EB',borderRadius:12,padding:12,minHeight:48,color:'#102033',backgroundColor:'#FBFDFF'},
 error:{color:'#B42318',lineHeight:22,paddingVertical:10}
});
