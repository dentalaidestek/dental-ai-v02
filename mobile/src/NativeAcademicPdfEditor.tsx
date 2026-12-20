import React,{useEffect,useRef,useState} from 'react';
import {ActivityIndicator,Alert,Image,Pressable,ScrollView,Text,TextInput,View} from 'react-native';
import * as Crypto from 'expo-crypto';
import * as ImagePicker from 'expo-image-picker';
import {savePdfRevision,elaboratePdf,PdfSection,PdfBlock,PdfStructure} from './academicApi';

// AI üretimi PDF'in düzenleyicisi: bölüm başlıkları sabit kalır; bloklar
// düzenlenebilir/silinebilir/yeni eklenebilir; bölüme görsel eklenebilir.
// Kaydet sunucuda ayrı revizyon satırı oluşturur; orijinal cevap değişmez.
// Geri çıkışta kaydedilmemiş değişiklik varsa kullanıcıya sorulur.
type PendingImage={token:string;mime:string;data_b64:string;preview:string};
export default function NativeAcademicPdfEditor({token,course,messageId,name,structure,onStructure,onSaved,onBack,backRef}:{token:string;course:number;messageId:number;name:string;structure:PdfStructure;onStructure:(s:PdfStructure)=>void;onSaved:()=>void;onBack:()=>void;backRef:React.MutableRefObject<(()=>void)|null>}){
 const [sections,setSections]=useState<PdfSection[]>(()=>JSON.parse(JSON.stringify(structure.sections)) as PdfSection[]);
 const [pending,setPending]=useState<Record<string,PendingImage>>({});
 const [dirty,setDirty]=useState(false),[saving,setSaving]=useState(false),[elaborating,setElaborating]=useState(false),[error,setError]=useState(''),alive=useRef(true);
 // İmleç izleme: "İkiye Böl" dokunulan yerden ayırır (Acrobat akışı); seçim
 // yoksa blok ortasından bölünür.
 const [caret,setCaret]=useState<{section:number;block:number;start:number}|null>(null);
 const stateRef=useRef({sections,pending});stateRef.current={sections,pending};
 useEffect(()=>{alive.current=true;return()=>{alive.current=false}},[]);
 async function save(silent=false){
  const current=stateRef.current;
  if(saving)return;setSaving(true);setError('');
  try{
   const images=Object.values(current.pending).map(image=>({token:image.token,mime:image.mime,data_b64:image.data_b64}));
   const result=await savePdfRevision(token,course,messageId,current.sections,images);
   if(!alive.current)return;
   onStructure(result);setDirty(false);setPending({});
   if(!silent)Alert.alert('Kaydedildi','Düzenlenen sürüm artık PDF aç / indir / paylaş ve kaynaklara kaydetmede kullanılır.');
   return true as unknown as boolean;
  }catch(e){if(alive.current)setError(e instanceof Error?e.message:'Kaydedilemedi.');return false}
  finally{if(alive.current)setSaving(false)}
 }
 useEffect(()=>{backRef.current=()=>{
  if(!dirty||saving){onBack();return}
  Alert.alert('Değişiklikler kaydedilsin mi?','Düzenlediğin içerik henüz kaydedilmedi.',[
   {text:'Vazgeç',style:'cancel'},
   {text:'Kaydetmeden çık',style:'destructive',onPress:()=>onBack()},
   {text:'Kaydet',onPress:async()=>{const ok=await save(true);if(ok)onBack()}},
  ]);
 }},[dirty,saving,onBack,backRef]);
 function mutate(next:PdfSection[]){setSections(next);setDirty(true)}
 function updateBlock(sectionIndex:number,blockIndex:number,text:string){
  const next=sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:section.blocks.map((block,bIndex)=>bIndex!==blockIndex?block:{...block,text})});
  mutate(next);
 }
 function updateSectionHeading(sectionIndex:number,text:string){
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,heading:text}));
 }
 function removeBlock(sectionIndex:number,blockIndex:number){
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:section.blocks.filter((_,bIndex)=>bIndex!==blockIndex)}));
 }
 function addBlock(sectionIndex:number,kind:'body'|'bullet'){
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:[...section.blocks,{kind,text:''} as PdfBlock]}));
 }
 function addTable(sectionIndex:number){
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:[...section.blocks,{kind:'table',text:'| Başlık | Başlık |\n| --- | --- |\n| hücre | hücre |'} as PdfBlock]}));
 }
 // Acrobat benzeri blok işlemleri: imleçten böl, sonraki blokla birleştir,
 // sırasını değiştir. Görsel bloklar taşınabilir ama bölme/birleştirmeye girmez.
 function splitBlock(sectionIndex:number,blockIndex:number){
  const block=sections[sectionIndex]?.blocks[blockIndex];
  if(!block||block.kind==='image')return;
  const text=block.text||'';
  const stored=caret&&caret.section===sectionIndex&&caret.block===blockIndex?caret.start:-1;
  const at=stored>=1&&stored<text.length?stored:Math.max(1,Math.round(text.length/2));
  const head=text.slice(0,at).trimEnd(),tail=text.slice(at).trimStart();
  if(!head||!tail){setError('Bölmek için metnin ortasına veya arasına dokunup imleci koy.');return}
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:section.blocks.flatMap((b,bIndex)=>bIndex!==blockIndex?[{...b} as PdfBlock]:[{...block,text:head} as PdfBlock,{...block,text:tail} as PdfBlock])}));
  setCaret(null);
 }
 function mergeWithNext(sectionIndex:number,blockIndex:number){
  const blocks=sections[sectionIndex]?.blocks||[];
  const current=blocks[blockIndex],next=blocks[blockIndex+1];
  if(!current||!next||current.kind==='image'||next.kind==='image'){setError('Birleştirme için yan yana iki metin bloğu gerekli.');return}
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:section.blocks.flatMap((b,bIndex)=>bIndex===blockIndex?[{...b,text:(b.text?b.text.trimEnd():'')+'\n'+(next.text||'')} as PdfBlock]:bIndex===blockIndex+1?[]:[{...b} as PdfBlock])}));
 }
 function moveBlock(sectionIndex:number,blockIndex:number,direction:-1|1){
  const blocks=sections[sectionIndex]?.blocks||[];
  const target=blockIndex+direction;
  if(target<0||target>=blocks.length)return;
  mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:section.blocks.map((b,bIndex)=>bIndex===blockIndex?blocks[target]:bIndex===target?b:b)}));
 }
 function addImage(sectionIndex:number){
  void (async()=>{
   const result=await ImagePicker.launchImageLibraryAsync({mediaTypes:['images'],quality:0.8,base64:true,allowsMultipleSelection:false,exif:false});
   if(result.canceled||!result.assets.length||!alive.current)return;
   const asset=result.assets[0];
   if(!asset.base64){setError('Görsel okunamadı.');return}
   if((asset.fileSize||0)>6*1024*1024){setError('Görsel 6 MB sınırını aşıyor.');return}
   const token_='img'+Crypto.randomUUID().replace(/[^a-zA-Z0-9]/g,'').slice(0,20);
   const mime=asset.mimeType&&asset.mimeType.startsWith('image/')?asset.mimeType:'image/jpeg';
   setPending(current=>({...current,[token_]:{token:token_,mime,data_b64:asset.base64!,preview:asset.uri}}));
   mutate(sections.map((section,index)=>index!==sectionIndex?section:{...section,blocks:[...section.blocks,{kind:'image',text:'',token:token_} as PdfBlock]}));
  })();
 }
 function removeImage(sectionIndex:number,blockIndex:number,token_:string){
  setPending(current=>{const next={...current};delete next[token_];return next});
  removeBlock(sectionIndex,blockIndex);
 }
 function elaborate(){
  if(elaborating||saving)return;
  Alert.alert('PDF Detaylandır','Eksik veya kısa bölümler genişletilecek; mevcut içerik korunur ve eklemeler kendi başlığının altına yapılır. Devam edilsin mi?',[
   {text:'Vazgeç',style:'cancel'},
   {text:'Detaylandır',onPress:async()=>{
    if(dirty){
     Alert.alert('Önce kaydet','Detaylandırmadan önce düzenlemelerini kaydet; böylece eklemeler güncel metnin üzerine yapılır.',[{text:'Tamam'}]);
     return;
    }
    setElaborating(true);setError('');
    try{const result=await elaboratePdf(token,course,messageId,'');if(!alive.current)return;setSections(JSON.parse(JSON.stringify(result.sections)) as PdfSection[]);onStructure(result);setDirty(false);Alert.alert('Detaylandırma tamam',result.message||result.expanded+' bölüm genişletildi ve kaydedildi.')}
    catch(e){if(alive.current)setError(e instanceof Error?e.message:'Detaylandırılamadı.')}
    finally{if(alive.current)setElaborating(false)}
   }},
  ]);
 }
 return <View style={{flex:1}}>
  {/* IME sabitleyici: editör açılır açılmaz Modal penceresi klavye odağını
      alır; böylece alttaki sohbet kutusu asla tuş alamaz (V52 şikâyeti). */}
  <TextInput value={''} onChangeText={()=>{}} autoFocus style={{position:'absolute',top:0,left:0,height:1,width:1,opacity:0.01}}
   accessibilityLabel="Editör klavye kilidi" importantForAutofill="no" autoCorrect={false} spellCheck={false}/>
  <View style={{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:6}}>
   <Pressable accessibilityRole="button" onPress={()=>backRef.current?.()} style={{paddingVertical:8,paddingHorizontal:12}}><Text style={{color:'#5B7186',fontWeight:'700'}}>← Geri</Text></Pressable>
   <View style={{flex:1}}/>
   <Pressable accessibilityRole="button" onPress={elaborate} disabled={saving||elaborating} style={{paddingVertical:8,paddingHorizontal:12,opacity:saving||elaborating?0.5:1}}><Text style={{color:'#1769AA',fontWeight:'800'}}>✦ Detaylandır</Text></Pressable>
   <Pressable accessibilityRole="button" onPress={()=>void save()} disabled={!dirty||saving} style={{paddingVertical:8,paddingHorizontal:16,borderRadius:10,backgroundColor:dirty&&!saving?'#1769AA':'#C9D4DF'}}>
    <Text style={{color:'#FFFFFF',fontWeight:'800'}}>{saving?'Kaydediliyor…':'Kaydet'}</Text></Pressable>
  </View>
  {elaborating&&<View style={{flexDirection:'row',alignItems:'center',gap:8,paddingVertical:6}}><ActivityIndicator/><Text>Detaylandırılıyor… (30-60 sn)</Text></View>}
  {!!error&&<Text accessibilityRole="alert" style={{color:'#B3261E'}}>{error}</Text>}
  <ScrollView style={{flex:1}} keyboardShouldPersistTaps="handled" contentContainerStyle={{paddingBottom:40,gap:10}}>
   {structure.editable===false&&<Text style={{color:'#B3261E'}}>Bu PDF türü düzenlenemiyor; yalnızca AI üretimi belgeler düzenlenebilir.</Text>}
   {sections.map((section,index)=><View key={index} style={{borderRadius:12,backgroundColor:'#F6F8FB',padding:12,gap:8}}>
    <TextInput value={section.heading||''} onChangeText={text=>updateSectionHeading(index,text)} multiline
     accessibilityLabel={(section.heading||'Bölüm')+' başlığını düzenle'}
     style={{fontWeight:'800',color:'#12314E',fontSize:14,minHeight:22,paddingVertical:2}}/>
    {section.blocks.map((block,bIndex)=>{
     if(block.kind==='image'){
      const pendingImage=pending[block.token];
      return <View key={bIndex} style={{borderRadius:10,backgroundColor:'#FFFFFF',padding:8,flexDirection:'row',alignItems:'center',gap:10,borderWidth:1,borderColor:'#D8E1EA'}}>
       {pendingImage?<Image source={{uri:pendingImage.preview}} style={{width:64,height:64,borderRadius:8}}/>:<Text style={{color:'#5B7186'}}>🖼</Text>}
       <Text style={{flex:1,color:'#5B7186',fontSize:12}}>{pendingImage?'Yeni görsel (kaydedilecek)':'Kayıtlı görsel'}</Text>
       <Pressable accessibilityRole="button" onPress={()=>removeImage(index,bIndex,block.token)}><Text style={{color:'#B3261E',fontWeight:'700'}}>Sil</Text></Pressable>
      </View>;
     }
     return <View key={bIndex} style={{gap:6}}>
      <TextInput accessibilityLabel={section.heading?section.heading+' metni':'Metin bloğu'} multiline value={block.text} onChangeText={text=>updateBlock(index,bIndex,text)}
       onSelectionChange={e=>setCaret({section:index,block:bIndex,start:e.nativeEvent.selection.start})}
       style={{minHeight:block.kind==='table'?90:70,borderRadius:10,backgroundColor:'#FFFFFF',borderWidth:1,borderColor:'#D8E1EA',padding:10,color:'#12314E',fontSize:13,textAlignVertical:'top'}}/>
      <View style={{flexDirection:'row',flexWrap:'wrap',gap:14}}>
       <Pressable accessibilityRole="button" accessibilityLabel="Bloğu ikiye böl" onPress={()=>splitBlock(index,bIndex)}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>✂ Böl</Text></Pressable>
       <Pressable accessibilityRole="button" accessibilityLabel="Sonraki blokla birleştir" onPress={()=>mergeWithNext(index,bIndex)}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>⇥ Birleştir</Text></Pressable>
       <Pressable accessibilityRole="button" accessibilityLabel="Bloğu yukarı taşı" disabled={bIndex===0} onPress={()=>moveBlock(index,bIndex,-1)} style={{opacity:bIndex===0?0.35:1}}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>⇧</Text></Pressable>
       <Pressable accessibilityRole="button" accessibilityLabel="Bloğu aşağı taşı" disabled={bIndex===section.blocks.length-1} onPress={()=>moveBlock(index,bIndex,1)} style={{opacity:bIndex===section.blocks.length-1?0.35:1}}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>⇩</Text></Pressable>
       <Pressable accessibilityRole="button" onPress={()=>removeBlock(index,bIndex)}><Text style={{color:'#B3261E',fontWeight:'700',fontSize:12}}>✕ Sil</Text></Pressable>
      </View>
     </View>;
    })}
    <View style={{flexDirection:'row',flexWrap:'wrap',gap:16,marginTop:2}}>
     <Pressable accessibilityRole="button" onPress={()=>addBlock(index,'body')}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>+ Paragraf ekle</Text></Pressable>
     <Pressable accessibilityRole="button" onPress={()=>addBlock(index,'bullet')}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>+ Madde ekle</Text></Pressable>
     <Pressable accessibilityRole="button" onPress={()=>addTable(index)}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>+ Tablo ekle</Text></Pressable>
     <Pressable accessibilityRole="button" onPress={()=>addImage(index)} disabled={elaborating}><Text style={{color:'#1769AA',fontWeight:'700',fontSize:12}}>🖼 Görsel ekle</Text></Pressable>
    </View>
   </View>)}
  </ScrollView>
 </View>;
}
