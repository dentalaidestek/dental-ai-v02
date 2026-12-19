import React,{useEffect,useState} from 'react';
import * as Clipboard from 'expo-clipboard';
import {Pressable,Share,StyleSheet,Text,View} from 'react-native';
import {feedback,type AcademicVote} from './academicApi';
import {normalizeAcademicVote,toggleAcademicVote} from './academicAnswerActions';
import {CopyIcon,ShareIcon,ThumbDownIcon,ThumbUpIcon} from './academicIcons';

type Props={
 token:string;
 course:number;
 messageId:number;
 content:string;
 vote:string|null;
 disabled?:boolean;
 onVote:(vote:AcademicVote)=>void;
};

// TikTok yorum satırı ve asistan sohbetleri gibi: aksiyonlar mesajın ALTINDA,
// çıplak (arka plansız) ince çizgili küçük ikonlar halinde tek yatay sırada.
// Beğen/beğenme, kopyala, paylaş. Seçili beğeni lacivert dolguya geçer.
// Etiketler yalnızca erişilebilirlik içindir; ekranda metin etiketi yoktur.
function ActionButton({label,onPress,Icon,active=false,disabled=false}:{label:string;onPress:()=>void;Icon:React.ComponentType<{size?:number;color?:string;active?:boolean}>;active?:boolean;disabled?:boolean}){
 return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{selected:active,disabled}} disabled={disabled} onPress={onPress} hitSlop={8} style={[s.btn,disabled&&s.btnDisabled]}>
  <Icon size={20} color={active?'#102A43':'#8A94A6'} active={active}/>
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
  <ActionButton label="Beğen" onPress={()=>void rate('like')} Icon={ThumbUpIcon} active={likeActive} disabled={disabled||saving}/>
  <ActionButton label="Beğenme" onPress={()=>void rate('dislike')} Icon={ThumbDownIcon} active={dislikeActive} disabled={disabled||saving}/>
  <ActionButton label="Kopyala" onPress={()=>void copy()} Icon={CopyIcon} disabled={disabled||!content.trim()}/>
  <ActionButton label="Yanıtı paylaş" onPress={()=>void share()} Icon={ShareIcon} disabled={disabled||!content.trim()}/>
  {!!notice&&<Text accessibilityLiveRegion="polite" style={s.notice}>{notice}</Text>}
 </View>
}

const s=StyleSheet.create({
 row:{flexDirection:'row',alignItems:'center',gap:14,marginTop:6,marginLeft:2},
 btn:{minWidth:28,minHeight:28,alignItems:'center',justifyContent:'center'},
 btnDisabled:{opacity:.4},
 notice:{fontSize:10.5,lineHeight:14,color:'#68717E',marginLeft:2}
});
