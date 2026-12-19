import React,{useEffect,useState} from 'react';
import * as Clipboard from 'expo-clipboard';
import {Pressable,Share,StyleSheet,Text,View} from 'react-native';
import {feedback,type AcademicVote} from './academicApi';
import {normalizeAcademicVote,toggleAcademicVote} from './academicAnswerActions';

type Props={
 token:string;
 course:number;
 messageId:number;
 content:string;
 vote:string|null;
 disabled?:boolean;
 onVote:(vote:AcademicVote)=>void;
 layout?:'rail'|'row';
};

// TikTok tarzı kompakt aksiyon sütunu: düz metin yanıtlarında balonun sağında
// dikey dört küçük yuvarlak düğme (beğen, beğenme, kopyala, paylaş). Quiz veya
// PDF kartı yanıtında aynı düğmeler kartın altında yatay satır olarak durur.
// Etiketler yalnızca erişilebilirlik etiketidir; ekranda metin etiketi yoktur.
function ActionButton({label,emoji,onPress,active=false,disabled=false}:{label:string;emoji:string;onPress:()=>void;active?:boolean;disabled?:boolean}){
 return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{selected:active,disabled}} disabled={disabled} onPress={onPress} hitSlop={4} style={[s.btn,active&&s.btnActive]}>
  <Text style={s.emoji}>{emoji}</Text>
 </Pressable>
}

export default function NativeAcademicAnswerActions({token,course,messageId,content,vote,onVote,disabled=false,layout='rail'}:Props){
 const [current,setCurrent]=useState<AcademicVote>(()=>normalizeAcademicVote(vote));
 const [saving,setSaving]=useState(false);
 const [notice,setNotice]=useState('');
 useEffect(()=>{setCurrent(normalizeAcademicVote(vote))},[vote]);

 async function rate(selected:'like'|'dislike'){
  if(disabled||saving)return;
  const previous=current,next=toggleAcademicVote(current,selected);
  setCurrent(next);setSaving(true);setNotice('');
  try{
   const result=await feedback(token,course,messageId,next);
   if(!result||result.ok!==true||result.vote!==next)throw Error('Yanıt değerlendirmesi doğrulanamadı.');
   const confirmed=normalizeAcademicVote(result.vote);
   setCurrent(confirmed);onVote(confirmed);
   setNotice(confirmed==='none'?'Değerlendirme kaldırıldı':'Değerlendirme kaydedildi');
  }catch{
   setCurrent(previous);setNotice('Kaydedilemedi. Tekrar dene.');
  }finally{setSaving(false)}
 }

 async function copy(){
  if(disabled||!content.trim())return;
  setNotice('');
  try{await Clipboard.setStringAsync(content);setNotice('Kopyalandı')}
  catch{setNotice('Kopyalanamadı. Tekrar dene.')}
 }

 async function share(){
  if(disabled||!content.trim())return;
  setNotice('');
  try{
   await Share.share({message:content,title:'Dental AI Akademik'});
   setNotice('Paylaşım menüsü açıldı.');
  }catch{setNotice('Paylaşım açılamadı.')}
 }

 const likeActive=current==='like',dislikeActive=current==='dislike';
 return <View style={layout==='rail'?s.rail:s.row}>
  <ActionButton label="Beğen" emoji="👍" onPress={()=>void rate('like')} active={likeActive} disabled={disabled||saving}/>
  <ActionButton label="Beğenme" emoji="👎" onPress={()=>void rate('dislike')} active={dislikeActive} disabled={disabled||saving}/>
  <ActionButton label="Kopyala" emoji="📋" onPress={()=>void copy()} disabled={disabled||!content.trim()}/>
  <ActionButton label="Yanıtı paylaş" emoji="📤" onPress={()=>void share()} disabled={disabled||!content.trim()}/>
  {!!notice&&<Text accessibilityLiveRegion="polite" style={s.notice}>{notice}</Text>}
 </View>
}

const s=StyleSheet.create({
 rail:{alignItems:'center',gap:10,paddingTop:10},
 row:{flexDirection:'row',flexWrap:'wrap',alignItems:'center',gap:10,marginTop:10},
 btn:{width:36,height:36,borderRadius:18,backgroundColor:'#F1F5F9',alignItems:'center',justifyContent:'center'},
 btnActive:{backgroundColor:'#102A43'},
 emoji:{fontSize:14,lineHeight:17},
 notice:{fontSize:10.5,lineHeight:14,color:'#68717E',textAlign:'center',maxWidth:64}
});
