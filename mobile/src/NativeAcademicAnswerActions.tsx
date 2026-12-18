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
};

// Web (notes_ai.html) yanıt işlemleri satırının ikon hâli: kopyala, beğen, beğenme.
// Kopyalama expo-clipboard ile gerçek panoya yazar; paylaşım sistem menüsünü açar.
function ActionIcon({label,shown,emoji,onPress,active=false,disabled=false}:{label:string;shown:string;emoji:string;onPress:()=>void;active?:boolean;disabled?:boolean}){
 return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{selected:active,disabled}} disabled={disabled} onPress={onPress} style={[s.icon,active&&s.iconActive]}>
  <Text style={s.emoji}>{emoji}</Text>
  <Text style={[s.iconLabel,active&&s.iconLabelActive]}>{shown}</Text>
 </Pressable>
}

export default function NativeAcademicAnswerActions({token,course,messageId,content,vote,onVote,disabled=false}:Props){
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
 return <View style={s.wrap}>
  <View style={s.row}>
   <ActionIcon label="Kopyala" shown="Kopyala" emoji="📋" onPress={()=>void copy()} disabled={disabled||!content.trim()}/>
   <ActionIcon label="Beğen" shown={likeActive?'✓ Beğendin':'Beğen'} emoji="👍" onPress={()=>void rate('like')} active={likeActive} disabled={disabled||saving}/>
   <ActionIcon label="Beğenme" shown={dislikeActive?'✓ Beğenmedin':'Beğenme'} emoji="👎" onPress={()=>void rate('dislike')} active={dislikeActive} disabled={disabled||saving}/>
   <ActionIcon label="Yanıtı paylaş" shown="Paylaş" emoji="📤" onPress={()=>void share()} disabled={disabled||!content.trim()}/>
  </View>
  {!!notice&&<Text accessibilityLiveRegion="polite" style={s.notice}>{notice}</Text>}
 </View>;
}

const s=StyleSheet.create({
 wrap:{gap:6,marginTop:10},
 row:{flexDirection:'row',flexWrap:'wrap',alignItems:'center',gap:4},
 icon:{minWidth:56,minHeight:46,paddingHorizontal:8,borderRadius:11,alignItems:'center',justifyContent:'center',gap:2},
 iconActive:{backgroundColor:'#E9EDF2'},
 emoji:{fontSize:15,lineHeight:18},
 iconLabel:{fontSize:10.5,fontWeight:'700',color:'#68717E'},
 iconLabelActive:{color:'#14243B'},
 notice:{fontSize:12,color:'#53657B'}
});
