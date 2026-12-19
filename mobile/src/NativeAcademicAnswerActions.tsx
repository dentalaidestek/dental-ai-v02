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

// TikTok yorum satırı ve asistan sohbetleri gibi: aksiyonlar mesajın ALTINDA
// küçük yuvarlak düğmeler halinde tek yatay sırada durur (beğen 👍, beğenme 👎,
// kopyala, paylaş). Düz metin, quiz kartı ve PDF yanıtlarında yerleşim aynıdır;
// balonun yanında dikey sütun yok. Etiketler yalnızca erişilebilirlik içindir.
function ActionButton({label,emoji,onPress,active=false,disabled=false}:{label:string;emoji:string;onPress:()=>void;active?:boolean;disabled?:boolean}){
 return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{selected:active,disabled}} disabled={disabled} onPress={onPress} hitSlop={4} style={[s.btn,active&&s.btnActive]}>
  <Text style={s.emoji}>{emoji}</Text>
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
   setNotice(confirmed==='none'?'Değerlendirme kaldırıldı':'Değerlendirme kaydedildi')
  }catch{
   setCurrent(previous);setNotice('Kaydedilemedi. Tekrar dene.')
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
   setNotice('Paylaşım menüsü açıldı.')
  }catch{setNotice('Paylaşım açılamadı.')}
 }

 const likeActive=current==='like',dislikeActive=current==='dislike';
 return <View style={s.row}>
  <ActionButton label="Beğen" emoji="👍" onPress={()=>void rate('like')} active={likeActive} disabled={disabled||saving}/>
  <ActionButton label="Beğenme" emoji="👎" onPress={()=>void rate('dislike')} active={dislikeActive} disabled={disabled||saving}/>
  <ActionButton label="Kopyala" emoji="📋" onPress={()=>void copy()} disabled={disabled||!content.trim()}/>
  <ActionButton label="Yanıtı paylaş" emoji="📤" onPress={()=>void share()} disabled={disabled||!content.trim()}/>
  {!!notice&&<Text accessibilityLiveRegion="polite" style={s.notice}>{notice}</Text>}
 </View>
}

const s=StyleSheet.create({
 row:{flexDirection:'row',alignItems:'center',gap:8,marginTop:6,marginLeft:2},
 btn:{width:30,height:30,borderRadius:15,backgroundColor:'#EEF2F7',alignItems:'center',justifyContent:'center'},
 btnActive:{backgroundColor:'#102A43'},
 emoji:{fontSize:13,lineHeight:16},
 notice:{fontSize:10.5,lineHeight:14,color:'#68717E',marginLeft:2}
});
