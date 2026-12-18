import React from 'react';
import {Pressable,StyleSheet,Text,TextInput,View} from 'react-native';

type Props={
  value:string;
  onChangeText:(value:string)=>void;
  onSend:()=>void;
  disabled?:boolean;
  blockedNotice?:string;
  onBlocked?:(notice:string)=>void;
};

// Web (notes_ai.html) paritesi: kaynaklar hazır olmadan gönderim pasiftir ve pasif
// düğmeye dokunulduğunda ekranda nedenini açıklayan bildirim görünür. Girdi alanı
// açık kalır; kullanıcı mesajını hazırlayabilir, gönderim hazır olunca açılır.
export default function NativeAcademicComposer({value,onChangeText,onSend,disabled=false,blockedNotice='',onBlocked}:Props){
  const blocked=!disabled&&blockedNotice.length>0;
  const canSend=!disabled&&!blocked&&value.trim().length>0;
  return <View style={s.footer}>
    <View style={s.composer}>
      <TextInput
        accessibilityLabel="Akademik soru"
        accessibilityHint="Ders notlarına göre sorunuzu yazın."
        value={value}
        onChangeText={onChangeText}
        maxLength={8000}
        multiline
        editable={!disabled}
        placeholder="Mesajını yaz..."
        placeholderTextColor="#9AA0AA"
        textAlignVertical="top"
        style={s.input}
      />
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Akademik soruyu gönder"
        accessibilityState={{disabled:!canSend}}
        disabled={!canSend&&!blocked}
        onPress={()=>{if(canSend)onSend();else if(blocked&&onBlocked)onBlocked(blockedNotice)}}
        style={[s.send,!canSend&&(blocked?s.sendBlocked:s.sendDisabled)]}
      >
        <Text style={[s.sendText,!canSend&&blocked&&s.sendTextBlocked]}>Gönder</Text>
      </Pressable>
    </View>
  </View>;
}

const s=StyleSheet.create({
  footer:{flexShrink:0,paddingHorizontal:10,paddingTop:8,paddingBottom:8,borderTopWidth:1,borderTopColor:'#E4EAF1',backgroundColor:'#F6F8FC'},
  composer:{width:'100%',maxWidth:820,alignSelf:'center',flexDirection:'row',alignItems:'flex-end',gap:8,padding:6,borderWidth:1,borderColor:'#DCE4ED',borderRadius:22,backgroundColor:'#FFFFFF'},
  input:{flex:1,minHeight:42,maxHeight:140,paddingHorizontal:10,paddingVertical:9,fontSize:14,lineHeight:20,color:'#14243B',backgroundColor:'#FFFFFF'},
  send:{minWidth:44,minHeight:42,paddingHorizontal:14,borderRadius:14,backgroundColor:'#102A43',alignItems:'center',justifyContent:'center'},
  sendDisabled:{backgroundColor:'#C7D2DE'},
  sendBlocked:{backgroundColor:'#E7EDF4',borderWidth:1,borderColor:'#C7D2DE'},
  sendText:{color:'#FFFFFF',fontSize:13,fontWeight:'800'},
  sendTextBlocked:{color:'#8291A3'}
});
