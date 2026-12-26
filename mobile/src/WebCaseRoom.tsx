import React,{useEffect,useRef,useState} from "react";
import {Pressable,Text,TextInput,View} from "react-native";
import {ChatAction,performChatAction} from "./modernApi";

// V95 — "uzmandan destek al" görüşme ekranının durum kartları web (expert_case_room.html)
// ile BİREBİR aynı: renkler style.css'ten alındı, metinler/konumlar/kaybolma davranışı
// (ⓧ kapatma + durum değişince kart değişimi) Jinja şablonundan kelimesi kelimesine.
// Web paletleri (style.css 5299-5357):
//   state-wait #fffaf0/#fde7a8/#c98a08 · state-proposed #f4f9ff/#bfdbfe/#2563eb ·
//   state-start #f7f5ff/#ddd6fe/#6d28d9 · state-active #f2fcf7/#bbf7d0/#16a34a ·
//   state-dispute/rejected #fff5f5/#fecaca/#dc2626 · state-timeout #f8fafc/#dbe3ec/#64748b ·
//   state-expert-completed #fffaf0/#fde7a8/#b77900
// COMPLETED kartı web'de bilinçli olarak state-dispute (kırmızı) paleti + ✓ ikonu ile
// render edilir (retention/silme uyarısı tonu) — birebir korunur.

type Palette={bg:string;border:string;accent:[number,number,number];accentHex:string};
function pal(bg:string,border:string,accentHex:string):Palette{
 const accent:[number,number,number]=[parseInt(accentHex.slice(1,3),16),parseInt(accentHex.slice(3,5),16),parseInt(accentHex.slice(5,7),16)];
 return {bg,border,accent,accentHex};
}
const PALETTES:{
 wait:Palette;proposed:Palette;start:Palette;completed:Palette;
 dispute:Palette;timeout:Palette;expertCompleted:Palette;
}={
 wait:pal("#fffaf0","#fde7a8","#c98a08"),
 proposed:pal("#f4f9ff","#bfdbfe","#2563eb"),
 start:pal("#f7f5ff","#ddd6fe","#6d28d9"),
 completed:pal("#f2fcf7","#bbf7d0","#16a34a"),
 dispute:pal("#fff5f5","#fecaca","#dc2626"),
 timeout:pal("#f8fafc","#dbe3ec","#64748b"),
 expertCompleted:pal("#fffaf0","#fde7a8","#b77900"),
};
// color-mix(in srgb, accent X%, white/ink) karşılıkları önceden hesaplanır.
const mixWhite=(p:Palette,alpha:number)=>`rgba(${p.accent[0]},${p.accent[1]},${p.accent[2]},${alpha})`;
const mixInk=(p:Palette,alpha:number)=>p.accent.map((c,i)=>Math.round(alpha*c+(1-alpha)*[15,23,42][i]));
const inkHex=(rgb:number[])=>"#"+rgb.map(c=>c.toString(16).padStart(2,"0")).join("");
const selectBorder=(p:Palette)=>p.accent.map((c,i)=>Math.round(0.24*c+0.76*[203,213,225][i]));

// Web case-live-countdown: her saniye; >=60 dk "SS:DD", altı "DD:SS"; bitince "00:00".
export function CaseCountdown({deadline,accentHex}:{deadline?:string|null;accentHex:string}){
 const[,setTick]=useState(0);
 useEffect(()=>{const t=setInterval(()=>setTick(v=>v+1),1000);return()=>clearInterval(t)},[]);
 const left=deadline?Math.max(0,Date.parse(deadline+"Z")-Date.now()):0;
 const sec=Math.floor(left/1000),m=Math.floor(sec/60),s=sec%60;
 const label=left>0?((m>=60?String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0"):String(m).padStart(2,"0"))+":"+String(s).padStart(2,"0")):"00:00";
 return <Text style={{color:accentHex,fontVariant:["tabular-nums"]}}>{label}</Text>;
}

function StateCard({p,icon,title,copy,onDismiss,children}:{p:Palette;icon:string;title:string;copy?:string;onDismiss?:()=>void;children?:React.ReactNode}){
 return <View accessibilityLabel="Danışmanlık durum kartı" style={{position:"relative",flexDirection:"row",gap:8,marginHorizontal:16,marginTop:10,borderWidth:1,borderColor:p.border,borderRadius:12,backgroundColor:p.bg,paddingVertical:10,paddingHorizontal:11,shadowColor:"#0f172a",shadowOpacity:0.04,shadowRadius:12,shadowOffset:{width:0,height:4},elevation:2}}>
  {onDismiss&&<Pressable accessibilityRole="button" accessibilityLabel="Bilgilendirmeyi kapat" hitSlop={6} onPress={onDismiss} style={{position:"absolute",top:7,right:8,width:25,height:25,alignItems:"center",justifyContent:"center",zIndex:2}}><Text style={{color:"#111827",fontSize:22,fontWeight:"900",lineHeight:24}}>ⓧ</Text></Pressable>}
  <View style={{width:30,height:30,borderRadius:15,backgroundColor:mixWhite(p,0.13),alignItems:"center",justifyContent:"center",marginTop:1}}><Text style={{color:p.accentHex,fontSize:16,fontWeight:"900",lineHeight:18}}>{icon}</Text></View>
  <View style={{flex:1,minWidth:0,gap:7}}>
   <Text style={{color:"#0f172a",fontSize:15,fontWeight:"900",lineHeight:18}}>{title}</Text>
   {!!copy&&<Text style={{color:"#475569",fontSize:12.5,lineHeight:19}}>{copy}</Text>}
   {children}
  </View>
 </View>;
}

function InfoRows({p,rows}:{p:Palette;rows:Array<{label:string;value:string;deadline?:string|null}>}){
 // Web: geri sayım satırı yalnız deadline varsa render edilir ({% if ... %}) — null'da satır tamamen gizlenir.
 const visible=rows.filter(row=>!(row.deadline!==undefined&&!row.deadline));
 return <View style={{gap:5,paddingVertical:9,paddingHorizontal:10,borderRadius:10,backgroundColor:"rgba(255,255,255,.68)"}}>
  {visible.map(row=><View key={row.label} style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",gap:12}} accessibilityLabel={row.label}>
   <Text style={{color:"#475569",fontSize:11.5}}>{row.label}</Text>
   {row.deadline!==undefined?<CaseCountdown deadline={row.deadline} accentHex={p.accentHex}/>:<Text style={{color:"#1e293b",fontWeight:"800",fontSize:11.5,textAlign:"right",flexShrink:1}} numberOfLines={2}>{row.value}</Text>}
  </View>)}
 </View>;
}

function Notice({p,text}:{p:Palette;text:string}){
 return <View style={{paddingVertical:9,paddingHorizontal:10,borderRadius:9,backgroundColor:mixWhite(p,0.09)}}><Text style={{color:inkHex(mixInk(p,0.78)),fontSize:11.5,lineHeight:17}}>{text}</Text></View>;
}

const BTN_VARIANTS={
 primary:{bg:"#22c55e",border:"#16a34a",color:"#ffffff"},
 blue:{bg:"#ffffff",border:"#2563eb",color:"#1d4ed8"},
 danger:{bg:"#ffffff",border:"#ef4444",color:"#dc2626"},
 muted:{bg:"#ffffff",border:"#94a3b8",color:"#475569"},
};
function StateButton({label,variant,onPress,disabled}:{label:string;variant:keyof typeof BTN_VARIANTS;onPress:()=>void;disabled?:boolean}){
 const v=BTN_VARIANTS[variant];
 return <Pressable accessibilityRole="button" accessibilityLabel={label} disabled={disabled} onPress={onPress} style={{flex:1,minHeight:39,borderRadius:9,borderWidth:1,borderColor:v.border,backgroundColor:v.bg,alignItems:"center",justifyContent:"center",paddingHorizontal:12,paddingVertical:9,opacity:disabled?0.58:1}}><Text style={{color:v.color,fontSize:12,fontWeight:"800"}} numberOfLines={1}>{label}</Text></Pressable>;
}
function StateActions({buttons,two}:{buttons:Array<{label:string;variant:keyof typeof BTN_VARIANTS;onPress:()=>void;disabled?:boolean}>;two?:boolean}){
 return <View style={{flexDirection:"row",gap:7,marginTop:3}}>{buttons.map(b=><StateButton key={b.label} {...b}/>)}</View>;
}
function StateActionsStack({buttons}:{buttons:Array<{label:string;variant:keyof typeof BTN_VARIANTS;onPress:()=>void;disabled?:boolean}>}){
 return <View style={{gap:7,marginTop:3}}>{buttons.map(b=><StateButton key={b.label} {...b}/>)}</View>;
}

// Web <select name="start_option">: Şimdi / 30 dakika içinde / 1 saat içinde /
// 3 saat içinde / Bugün içinde. Görünüm web select kutusu (beyaz, ince vurgulu çerçeve).
const START_OPTIONS=[["NOW","Şimdi"],["30M","30 dakika içinde"],["1H","1 saat içinde"],["3H","3 saat içinde"],["TODAY","Bugün içinde"]] as const;
function StartSelect({p,value,onChange,disabled}:{p:Palette;value:ChatAction["start_option"];onChange:(v:ChatAction["start_option"])=>void;disabled?:boolean}){
 const[open,setOpen]=useState(false);
 const border=inkHex(selectBorder(p));
 const label=String((START_OPTIONS.find(([v])=>v===value)||START_OPTIONS[0])[1]);
 return <View style={{marginTop:7}}>
  <Pressable accessibilityRole="button" accessibilityLabel="Başlangıç zamanı seçimi" disabled={disabled} onPress={()=>setOpen(v=>!v)} style={{borderWidth:1,borderColor:border,borderRadius:9,backgroundColor:"rgba(255,255,255,.86)",paddingVertical:9,paddingHorizontal:10,flexDirection:"row",alignItems:"center",justifyContent:"space-between",opacity:disabled?0.58:1}}>
   <Text style={{color:"#1e293b",fontSize:12}}>{label}</Text><Text style={{color:"#475569",fontSize:10}}>▼</Text>
  </Pressable>
  {open&&<View style={{marginTop:5,borderWidth:1,borderColor:border,borderRadius:9,backgroundColor:"white",overflow:"hidden"}}>
   {START_OPTIONS.map(([v,l])=><Pressable key={v} accessibilityRole="button" accessibilityLabel={"Başlangıç: "+l} disabled={disabled} onPress={()=>{onChange(v);setOpen(false)}} style={{paddingVertical:9,paddingHorizontal:10,backgroundColor:v===value?mixWhite(p,0.13):"white"}}><Text style={{color:"#1e293b",fontSize:12,fontWeight:v===value?"800":"400"}}>{(v===value?"✓ ":"")+l}</Text></Pressable>)}
  </View>}
 </View>;
}

function trDateTime(iso?:string|null){
 if(!iso)return"";
 const d=new Date(iso+"Z");
 return Number.isNaN(d.getTime())?"":d.toLocaleString("tr-TR",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"});
}
const PAYMENT_STATUS_TR:Record<string,string>={NOT_STARTED:"Ödeme henüz başlatılmadı",INTEGRATION_PENDING:"Ödeme işlemi hazırlanıyor",AUTHORIZATION_REQUIRED:"Ödeme onayı bekleniyor",AUTHORIZED:"Ödeme güvence altına alındı",PAYOUT_ELIGIBLE:"Ödeme tamamlanmaya hazır",CANCELLED:"Ödeme iptal edildi",REFUNDED:"Ödeme iade edildi",ON_HOLD:"Ödeme incelemede"};

// Web case-payment-compact satırı: "Ödeme" + durum metni + "N TL".
export function CasePaymentRow({payment,iyzicoEnabled}:{payment?:{status:string;amount:number}|null;iyzicoEnabled?:boolean}){
 if(!payment)return null;
 const status=PAYMENT_STATUS_TR[payment.status]||"Ödeme durumu güncelleniyor";
 return <View style={{flexDirection:"row",alignItems:"center",gap:7,marginHorizontal:16,marginTop:8,paddingVertical:7,paddingHorizontal:10,borderRadius:12,borderWidth:1,borderColor:"#e2e8f0",backgroundColor:"#f8fafc"}}>
  <Text style={{color:"#0f172a",fontSize:11,fontWeight:"800"}}>Ödeme</Text>
  <Text style={{flex:1,color:"#475569",fontSize:10}} numberOfLines={1}>{iyzicoEnabled?status:"Ödeme işlemleri yakında kullanılabilir olacak"}</Text>
  <Text style={{color:"#0f172a",fontSize:12,fontWeight:"800"}}>{payment.amount} TL</Text>
 </View>;
}

// Web case-question-card ("Soru" + "Detay ▼").
export function CaseQuestionCard({question,clinicalSummary,requesterOpinion}:{question?:string|null;clinicalSummary?:string|null;requesterOpinion?:string|null}){
 const[open,setOpen]=useState(false);
 if(!question&&!clinicalSummary&&!requesterOpinion)return null;
 return <View style={{marginHorizontal:16,marginTop:8,borderWidth:1,borderColor:"#e2e8f0",borderRadius:12,backgroundColor:"white",paddingVertical:8,paddingHorizontal:9}}>
  <View style={{flexDirection:"row",alignItems:"center",justifyContent:"space-between",gap:10}}>
   <Text style={{color:"#0f172a",fontSize:12,fontWeight:"800"}}>Soru</Text>
   <Pressable accessibilityRole="button" accessibilityState={{expanded:open}} accessibilityLabel="Vaka detayını aç" onPress={()=>setOpen(v=>!v)} style={{flexShrink:1}}><Text style={{color:"#111827",fontSize:10,fontWeight:"800",textAlign:"right"}}>{open?"Detay ▲":"Detay ▼"}</Text></Pressable>
  </View>
  {!open&&<Text style={{color:"#334155",fontSize:11,marginTop:3}} numberOfLines={3}>{question}</Text>}
  {open&&<View style={{marginTop:5,borderTopWidth:1,borderTopColor:"#e2e8f0",paddingTop:6,gap:6}}>
   {!!question&&<Text style={{color:"#0f172a",fontSize:11,lineHeight:17}}>{question}</Text>}
   {!!clinicalSummary&&<Text style={{color:"#334155",fontSize:11,lineHeight:17}}>{clinicalSummary}</Text>}
   {!!requesterOpinion&&<Text style={{color:"#334155",fontSize:11,lineHeight:17}}><Text style={{fontWeight:"800"}}>Hekimin düşüncesi:</Text> {requesterOpinion}</Text>}
  </View>}
 </View>;
}

// Danışmanlık durum kartları — web expert_case_room.html #caseStateRegion paritesi.
export function CaseStateCards({token,userId,conversation,navigation,onChanged}:{token:string;userId:number;conversation:any;navigation:any;onChanged:()=>Promise<void>|void}){
 const caseId=Number(conversation?.id||0);
 const status=String(conversation?.status||"").toUpperCase();
 const requester=Number(conversation?.requester_user_id)===userId;
 const[dismissed,setDismissed]=useState<Record<string,boolean>>({});
 const[busy,setBusy]=useState(false),[error,setError]=useState("");
 const[start,setStart]=useState<ChatAction["start_option"]>("NOW"),[note,setNote]=useState("");
 const[reviewOpen,setReviewOpen]=useState(false),[rating,setRating]=useState(5),[comment,setComment]=useState("");
 const lock=useRef(false),scope=useRef(token+":"+caseId);scope.current=token+":"+caseId;
 useEffect(()=>{setDismissed({});setBusy(false);setError("");setStart("NOW");setNote("");setReviewOpen(false);setRating(5);setComment("");lock.current=false},[token,caseId]);
 async function act(payload:ChatAction){
  if(lock.current||!caseId)return;lock.current=true;setBusy(true);setError("");const expected=scope.current;
  try{await performChatAction(token,caseId,payload);if(expected!==scope.current)return;await onChanged()}
  catch(e){if(expected===scope.current)setError(e instanceof Error?e.message:"İşlem tamamlanamadı.")}
  finally{if(expected===scope.current){lock.current=false;setBusy(false)}}
 }
 if(!caseId||!status)return null;
 const dismiss=()=>setDismissed(previous=>({...previous,[status]:true}));
 if(dismissed[status])return null;
 const tooth=conversation?.tooth_region;
 const specialty=conversation?.specialty||"";
 const errorText=!!error&&<Text style={{color:"#B42318",fontSize:11,marginTop:5}} accessibilityLabel="İşlem hatası">{error}</Text>;
 const goExperts=()=>{try{navigation&&navigation.navigate("ExpertDirectory",{})}catch{}};
 if(status==="REQUESTED"){
  const p=PALETTES.wait;
  return <StateCard p={p} icon="⌛" title={requester?"Teklifiniz bekleniyor":"Yeni danışmanlık talebi"} copy={requester?"Danışmanlık talebiniz uzmana iletildi. Uzmanın yanıtı bekleniyor.":"Hekim size bir danışmanlık talebi gönderdi. Başlangıç zamanını seçerek kabul edin veya reddedin."}>
   <InfoRows p={p} rows={[{label:"Konu",value:specialty},...(tooth?[{label:"Bölge",value:String(tooth)}]:[]),{label:"Kalan süre",value:"",deadline:conversation?.expert_response_deadline}]}/>
   {!requester&&<View>
    <StartSelect p={p} value={start} onChange={setStart} disabled={busy}/>
    <TextInput accessibilityLabel="Hekime kısa bir açıklama" placeholder="Hekime kısa bir açıklama (isteğe bağlı)" placeholderTextColor="#94a3b8" value={note} onChangeText={setNote} maxLength={500} multiline editable={!busy} style={{marginTop:7,borderWidth:1,borderColor:inkHex(selectBorder(p)),borderRadius:9,backgroundColor:"rgba(255,255,255,.86)",color:"#1e293b",paddingVertical:9,paddingHorizontal:10,fontSize:12,minHeight:54,textAlignVertical:"top"}}/>
    <StateActions two buttons={[
     {label:"✓ Kabul Et",variant:"primary",onPress:()=>void act({action:"expert-response",decision:"ACCEPT",start_option:start,...(note.trim()?{proposal_note:note.trim()}:{})}),disabled:busy},
     {label:"× Reddet",variant:"danger",onPress:()=>void act({action:"expert-response",decision:"REJECT"}),disabled:busy},
    ]}/>
    {errorText}
   </View>}
  </StateCard>;
 }
 if(status==="PROPOSED"){
  const p=PALETTES.proposed;
  const label=conversation?.proposed_start_label||"";
  if(requester)return <StateCard p={p} icon="◷" title="Süre onayı bekleniyor" copy={"Uzman "+(label||"belirtilen zaman")+" değerlendirmeye başlayabileceğini belirtti."}>
   {!!conversation?.expert_proposal_note&&<Text style={{color:"#334155",fontSize:12,lineHeight:18}}><Text style={{fontWeight:"800"}}>Uzman notu:</Text> {String(conversation.expert_proposal_note)}</Text>}
   <InfoRows p={p} rows={[{label:"Önerilen süre",value:String(label||"—")},{label:"Kalan süre",value:"",deadline:conversation?.requester_decision_deadline}]}/>
   <Notice p={p} text="Onaydan sonra görüşme belirtilen başlangıç süresine göre açılır."/>
   <StateActions two buttons={[
    {label:"✓ Süreyi Onayla",variant:"primary",onPress:()=>void act({action:"proposal",decision:"ACCEPT"}),disabled:busy},
    {label:"× Reddet",variant:"danger",onPress:()=>void act({action:"proposal",decision:"REJECT"}),disabled:busy},
   ]}/>
   {errorText}
  </StateCard>;
  return <StateCard p={p} icon="◷" title="Süre onayı bekleniyor" copy="Süre öneriniz hekime iletildi. Hekimin kararı bekleniyor.">
   <InfoRows p={p} rows={[{label:"Kalan süre",value:"",deadline:conversation?.requester_decision_deadline}]}/>
  </StateCard>;
 }
 if(status==="WAITING_START"){
  const p=PALETTES.start;
  return <StateCard p={p} icon="▣" title="Başlama zamanı bekleniyor" copy={"Süre onaylandı. "+(requester?"Uzmanın görüşmeyi başlatması bekleniyor.":"Görüşmeyi başlangıç zamanı içinde başlatın.")}>
   <InfoRows p={p} rows={[{label:"Kalan süre",value:"",deadline:conversation?.consultation_start_deadline}]}/>
   <Notice p={p} text="Görüşme başladığında mesajlaşma aktif hale gelecektir."/>
  </StateCard>;
 }
 if(status==="EXPERT_COMPLETED"){
  if(requester){
   const p=PALETTES.proposed;
   return <StateCard p={p} icon="◎" title="Uzman danışmanlığı sonlandırdı" copy="Uzman bu danışmanlığı bitirdi. Nasıl devam edeceğinizi seçin.">
    <Notice p={p} text="24 saat içinde karar vermezseniz danışmanlık otomatik olarak tamamlanır."/>
    <InfoRows p={p} rows={[{label:"Kalan süre",value:"",deadline:conversation?.completion_confirmation_deadline}]}/>
    <StateActionsStack buttons={[
     {label:"✓ Tamamlandı",variant:"primary",onPress:()=>void act({action:"complete",completion_action:"COMPLETE"}),disabled:busy},
     {label:"Devam etmek istiyorum",variant:"blue",onPress:()=>void act({action:"complete",completion_action:"CONTINUE"}),disabled:busy},
     {label:"! Sorun bildir",variant:"danger",onPress:()=>void act({action:"complete",completion_action:"DISPUTE"}),disabled:busy},
    ]}/>
    {errorText}
   </StateCard>;
  }
  const p=PALETTES.expertCompleted;
  return <StateCard p={p} icon="⌛" title="Hekim onayı bekleniyor" copy="Danışmanlığı sonlandırdınız. Gönderen hekimin kararı bekleniyor.">
   <Notice p={p} text="Hekim 24 saat içinde karar vermezse danışmanlık otomatik olarak tamamlanır."/>
   <InfoRows p={p} rows={[{label:"Kalan süre",value:"",deadline:conversation?.completion_confirmation_deadline}]}/>
  </StateCard>;
 }
 if(status==="DISPUTE"){
  const p=PALETTES.dispute;
  return <StateCard p={p} icon="!" title="Sorun bildirildi" copy="Bu danışmanlıkla ilgili bir sorun bildirildi. Mesajlaşmaya bu ekran üzerinden devam edebilirsiniz." onDismiss={dismiss}>
   <Notice p={p} text="Sorun incelemeye alındı. Mesajlar otomatik silinmez; yalnız yönetici kalıcı olarak silebilir."/>
  </StateCard>;
 }
 if(status==="COMPLETED"){
  // Web'de COMPLETED kartı state-dispute paleti + ✓ ikonu ile render edilir.
  const p=PALETTES.dispute;
  const deleted=!!conversation?.messages_deleted_at;
  const reported=!!conversation?.chat_reported;
  const requesterCopy=deleted?"Bu sohbetin mesajları kalıcı olarak silindi.":reported?"Bu sohbet için sorun bildirildi. Mesajlar inceleme için korunur; yalnız yönetici kalıcı olarak silebilir.":requester?"Bir problem yaşadıysanız tamamlandıktan sonra 3 gün içerisinde bu sohbeti bildirmeniz gerekiyor. Sorun bildirilmezse tamamlandıktan 7 gün sonra mesajlaşma kalıcı olarak silinecektir.":"Danışmanlık tamamlandı. Hekim tarafından bir sorun bildirilmezse tamamlandıktan 7 gün sonra mesajlar kalıcı olarak silinecektir.";
  const showDismiss=!requester||!!conversation?.review_submitted;
  const reportDeadline=trDateTime(conversation?.chat_report_deadline),deleteDeadline=trDateTime(conversation?.chat_delete_deadline);
  return <StateCard p={p} icon="✓" title="Danışmanlık tamamlandı" copy={requesterCopy} onDismiss={showDismiss?dismiss:undefined}>
   {!reported&&!deleted&&!!deleteDeadline&&<Notice p={p} text={(requester&&!!reportDeadline?"Sorun bildirmek için son tarih: "+reportDeadline+" (Türkiye saati).\n":"")+"Kalıcı silme tarihi: "+deleteDeadline+" (Türkiye saati)."}/>}
   {requester&&conversation?.can_dispute&&!reported&&!deleted&&<View style={{marginTop:3}}><StateButton label="! Sorun bildir" variant="danger" disabled={busy} onPress={()=>void act({action:"complete",completion_action:"DISPUTE"})}/></View>}
   {requester&&conversation?.review_submitted&&<Notice p={PALETTES.completed} text="Değerlendirmeniz için teşekkürler. Puanınız ve yorumunuz kaydedildi."/>}
   {requester&&!conversation?.review_submitted&&<View style={{marginTop:3}}>
    <Notice p={PALETTES.completed} text="Geri bildiriminiz bizim için değerli. İsterseniz uzmanı değerlendirebilirsiniz."/>
    {!reviewOpen&&<View style={{marginTop:3}}><StateButton label="Değerlendirme yap" variant="muted" disabled={busy} onPress={()=>setReviewOpen(true)}/></View>}
    {reviewOpen&&<View style={{marginTop:7,borderWidth:1,borderColor:PALETTES.completed.border,borderRadius:9,backgroundColor:"white",padding:10,gap:7}}>
     <Text style={{color:"#0f172a",fontSize:12,fontWeight:"800"}}>Uzmanı değerlendir</Text>
     <View style={{flexDirection:"row",flexWrap:"wrap",gap:7}}>{[5,4,3,2,1].map(value=><Pressable key={value} accessibilityRole="button" accessibilityLabel={"Puan "+value} onPress={()=>setRating(value)} style={{borderWidth:1,borderColor:rating===value?"#16a34a":"#cbd5e1",borderRadius:9,backgroundColor:rating===value?"#f2fcf7":"white",paddingVertical:7,paddingHorizontal:10}}><Text style={{color:"#1e293b",fontSize:12,fontWeight:rating===value?"800":"400"}}>{(rating===value?"★ ":"")+value}</Text></Pressable>)}</View>
     <TextInput accessibilityLabel="Değerlendirme yorumu" placeholder="Danışmanlık deneyiminiz" placeholderTextColor="#94a3b8" value={comment} onChangeText={setComment} maxLength={2000} multiline editable={!busy} style={{borderWidth:1,borderColor:"#cbd5e1",borderRadius:9,backgroundColor:"white",color:"#1e293b",paddingVertical:9,paddingHorizontal:10,fontSize:12,minHeight:54,textAlignVertical:"top"}}/>
     <StateButton label="Değerlendirmeyi Kaydet" variant="primary" disabled={busy} onPress={()=>void act({action:"review",rating,comment})}/>
    </View>}
   </View>}
   {errorText}
  </StateCard>;
 }
 if(status==="REJECTED"||status==="PROPOSAL_REJECTED"){
  const p=PALETTES.dispute;
  return <StateCard p={p} icon="×" title={status==="REJECTED"?"Talep reddedildi":"Süre teklifi reddedildi"} copy={status==="REJECTED"?"Bu danışmanlık talebi uzman tarafından reddedildi.":"Önerilen başlangıç süresi kabul edilmedi."} onDismiss={dismiss}>
   {requester&&<StateActionsStack buttons={[{label:"Başka uzman seç",variant:"danger",onPress:goExperts,disabled:busy}]}/>}
  </StateCard>;
 }
 if(status==="EXPERT_TIMEOUT"||status==="PROPOSAL_EXPIRED"){
  const p=PALETTES.timeout;
  return <StateCard p={p} icon="◷" title="Süre doldu" copy="Bu danışmanlık aşaması için verilen karar süresi doldu." onDismiss={dismiss}>
   {requester&&<StateActionsStack buttons={[{label:"Yeni talep oluştur",variant:"muted",onPress:goExperts,disabled:busy}]}/>}
  </StateCard>;
 }
 return null;
}
