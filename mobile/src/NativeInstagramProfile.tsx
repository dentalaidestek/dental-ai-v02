// Instagram Profili stüdyosu: hesap planı (bio + öne çıkanlar + 9 gönderilik
// ızgara planı) ve gönderi fikirleri tek sade ekranda; her çıktı tek dokunuşla
// panoya kopyalanır. Foto Fikir ile aynı uçlar ve hata sözleşmesi kullanılır.
import React,{useRef,useState}from"react";
import{ActivityIndicator,Pressable,ScrollView,Text,TextInput,View}from"react-native";
import*as Clipboard from"expo-clipboard";
import{getFFIgProfile,suggestFFIdeas,normalizeFFError,type FFIgProfile,FFIdea}from"./fotoFikirApi";

const C={navy:"#071B35",bg:"#F5F7FA",white:"#FFF",text:"#102033",muted:"#718096",line:"#E5EAF0",soft:"#EEF3F8",green:"#16803C",red:"#B42318"};
const card={backgroundColor:C.white,borderRadius:18,borderWidth:1,borderColor:C.line,padding:16,marginBottom:12} as any;

function Btn({title,onPress,disabled=false,primary=false}:{title:string;onPress:()=>void;disabled?:boolean;primary?:boolean}){return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.btn,primary&&{backgroundColor:C.navy},disabled&&{opacity:.5}]}><Text style={[s.btnT,primary&&{color:C.white}]}>{title}</Text></Pressable>}
function FormatBadge({format}:{format:string}){return <Text style={{fontSize:10,fontWeight:"800",color:"#2B5CAD",backgroundColor:"#E8EEF9",paddingHorizontal:8,paddingVertical:4,borderRadius:10}}>{format}</Text>}

export default function NativeInstagramProfile({token}:{token:string;userId?:number}){
 const activeToken=useRef(token);if(activeToken.current!==token)activeToken.current=token;
 const[planBusy,setPlanBusy]=useState(false),[plan,setPlan]=useState<FFIgProfile|null>(null),[planErr,setPlanErr]=useState("");
 const[topic,setTopic]=useState(""),[ideas,setIdeas]=useState<FFIdea[]>([]),[ideaBusy,setIdeaBusy]=useState(false),[ideaErr,setIdeaErr]=useState(""),[ideaTips,setIdeaTips]=useState<string[]>([]);
 const[copied,setCopied]=useState<Record<string,boolean>>({});
 async function copyText(key:string,value:string){
  try{await Clipboard.setStringAsync(value);setCopied(old=>({...old,[key]:true}))}
  catch{setCopied(old=>({...old,[key]:false}))}
 }
 async function loadPlan(){if(planBusy)return;setPlanBusy(true);setPlanErr("");
  try{const r=await getFFIgProfile(token);if(activeToken.current===token)setPlan(r)}
  catch(e){if(activeToken.current===token)setPlanErr(normalizeFFError("ig",e).message)}
  finally{if(activeToken.current===token)setPlanBusy(false)}}
 async function generateIdeas(){if(ideaBusy)return;setIdeaBusy(true);setIdeaErr("");
  try{const r=await suggestFFIdeas(token,topic);if(activeToken.current!==token)return;
   setIdeas(r.ideas||[]);setIdeaTips(r.tips||[]);setCopied(old=>({...old,...Object.fromEntries(r.ideas.map((_:FFIdea,index:string|number)=>["idea-"+index,false]))}))}
  catch(e){if(activeToken.current===token)setIdeaErr(normalizeFFError("ideas",e).message)}
  finally{if(activeToken.current===token)setIdeaBusy(false)}}
 return <ScrollView style={s.page} contentContainerStyle={s.pad}>
  <Text style={s.big}>Instagram Profili</Text>
  <Text style={s.muted}>Hesabın için tek ekranda plan: bio, öne çıkanlar, 9 gönderilik ızgara ve gönderi fikirleri. Beğendiğini kopyalayıp Instagram'da kullan.</Text>
  <View style={card}>
   <Text style={s.title}>Hesap planı</Text>
   <Text style={s.meta}>Bio, öne çıkan kategorileri ve ilk 9 gönderilik yayın planı üretilir.</Text>
   <Btn title={planBusy?"Plan hazırlanıyor…":plan?"Planı yenile":"Profil planı üret"} disabled={planBusy} primary onPress={()=>void loadPlan()}/>
   {planBusy&&<ActivityIndicator color={C.navy} style={{marginTop:10}}/>}
   {!!plan&&<View style={{marginTop:12}}>
    <Text style={[s.meta,{fontWeight:"800",color:C.text}]}>Bio önerisi</Text>
    <View style={{borderRadius:14,borderWidth:1,borderColor:C.line,backgroundColor:C.soft,padding:12,marginTop:6}}>
     <Text style={{fontSize:13,color:C.text,lineHeight:19}}>{plan.bio}</Text>
     <Pressable accessibilityRole="button" accessibilityLabel="Bio önerisini kopyala" onPress={()=>void copyText("bio",plan.bio)} style={{marginTop:8,alignSelf:"flex-start",borderWidth:1,borderColor:C.navy,borderRadius:14,paddingHorizontal:12,paddingVertical:6}}>
      <Text style={{fontSize:12,fontWeight:"800",color:C.navy}}>{copied["bio"]?"Kopyalandı":"Kopyala"}</Text>
     </Pressable>
    </View>
    <Text style={[s.meta,{fontWeight:"800",color:C.text,marginTop:12}]}>Öne çıkanlar</Text>
    <View style={{flexDirection:"row",flexWrap:"wrap",marginTop:6}}>{(plan.highlights||[]).map((item,index)=><View key={index} style={{paddingVertical:6,paddingHorizontal:12,borderRadius:14,borderWidth:1,borderColor:C.line,marginRight:8,marginBottom:8}}><Text style={{fontSize:12,fontWeight:"700",color:C.navy}}>{item}</Text></View>)}</View>
    <Text style={[s.meta,{fontWeight:"800",color:C.text,marginTop:12}]}>İlk 9 gönderi planı</Text>
    {(plan.grid_plan||[]).map((row,index)=><View key={index} style={{borderRadius:14,borderWidth:1,borderColor:C.line,padding:12,marginTop:8,flexDirection:"row",gap:10,alignItems:"center"}}>
     <Text style={{fontSize:13,fontWeight:"900",color:C.navy,width:18}}>{index+1}.</Text>
     <Text style={{flex:1,fontSize:13,color:C.text,lineHeight:18}}>{row.idea}</Text>
     <FormatBadge format={row.format}/>
    </View>)}
    {plan.mock&&<Text style={[s.meta,{marginTop:10}]}>Örnek çıktı (mock) modu etkin: plan örnek olarak üretilir.</Text>}
   </View>}
   {!!planErr&&<Text style={{color:C.red,marginTop:8}}>{planErr}</Text>}
  </View>
  <View style={card}>
   <Text style={s.title}>Gönderi fikirleri</Text>
   <Text style={s.meta}>Konu yazabilirsin; boş bırakırsan ağız ve diş sağlığı gündeminden gelir.</Text>
   <TextInput accessibilityLabel="Instagram gönderi fikri konusu" style={s.input} value={topic} onChangeText={setTopic} placeholder="Konu yazın (isteğe bağlı)" placeholderTextColor={C.muted} maxLength={200}/>
   <Btn title={ideaBusy?"Fikirler hazırlanıyor…":ideas.length?"Fikirleri yenile":"Fikir üret"} disabled={ideaBusy} onPress={()=>void generateIdeas()}/>
   {ideaBusy&&<ActivityIndicator color={C.navy} style={{marginTop:10}}/>}
   {ideas.map((idea,index)=>{
    const text=idea.title+"\n"+(idea.angle||"")+(idea.hook?"\nKanca: "+idea.hook:"");
    return <View key={index} style={{borderRadius:14,borderWidth:1,borderColor:C.line,padding:12,marginTop:8}}>
     <Text style={{fontSize:14,fontWeight:"800",color:C.text}}>{idea.title}</Text>
     {!!idea.angle&&<Text style={s.meta}>{idea.angle}</Text>}
     {!!idea.hook&&<Text style={s.meta}>{"Kanca: "+idea.hook}</Text>}
     <Pressable accessibilityRole="button" accessibilityLabel={"Fikri kopyala: "+idea.title} onPress={()=>void copyText("idea-"+index,text)} style={{marginTop:8,alignSelf:"flex-start",borderWidth:1,borderColor:C.navy,borderRadius:14,paddingHorizontal:12,paddingVertical:6}}>
      <Text style={{fontSize:12,fontWeight:"800",color:C.navy}}>{copied["idea-"+index]?"Kopyalandı":"Kopyala"}</Text>
     </Pressable>
    </View>})}
   {!!ideaTips.length&&<Text style={s.meta}>{ideaTips.join(" · ")}</Text>}
   {!!ideaErr&&<Text style={{color:C.red,marginTop:8}}>{ideaErr}</Text>}
  </View>
 </ScrollView>;
}
const s=({page:{flex:1,backgroundColor:C.bg},pad:{padding:16,paddingBottom:110},
 big:{fontSize:27,fontWeight:"900",color:C.navy,marginBottom:5},
 title:{fontSize:16,fontWeight:"900",color:C.text},
 muted:{fontSize:13,color:C.muted,lineHeight:19},meta:{fontSize:11,color:C.muted,marginTop:7},
 btn:{height:46,borderRadius:13,backgroundColor:C.white,borderWidth:1,borderColor:C.navy,alignItems:"center",justifyContent:"center",marginTop:12},btnT:{color:C.navy,fontWeight:"800"},
 input:{height:50,borderWidth:1,borderColor:C.line,borderRadius:14,backgroundColor:C.white,paddingHorizontal:14,color:C.text,marginTop:10}}) as const;
