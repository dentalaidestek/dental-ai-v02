import React from 'react';
import Svg,{Line,Path,Polyline,Rect} from 'react-native-svg';

// TikTok yorum satırı ve asistan sohbetleri gibi ince çizgili (outline) ikonlar:
// renkli emoji değil, 20 px, 1.7 çizgi kalınlığı, yuvarlak uçlu, nötr gri.
// Seçili durumdaki beğeni ikonu dolguya geçer (TikTok'un dolan kalbi gibi).
type IconProps={size?:number;color?:string;active?:boolean};

export function ThumbUpIcon({size=20,color='#8A94A6',active=false}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path fill={active?color:'none'} d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/>
 </Svg>
}

export function ThumbDownIcon({size=20,color='#8A94A6',active=false}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path fill={active?color:'none'} d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/>
 </Svg>
}

export function CopyIcon({size=20,color='#8A94A6'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Rect x="9" y="9" width="13" height="13" rx="2"/>
  <Path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
 </Svg>
}

export function ShareIcon({size=20,color='#8A94A6'}:IconProps){
 // V80: TikTok tarzı yatay EĞRİ paylaş oku — sağa kıvrılan gövde,
 // uçta ok başı (kullanıcı SS referansındaki biçim; dikey 'yükle'
 // oku değil).
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M14 4l6 5.3c.9.8.9 2.2 0 3L14 18"/>
  <Path d="M19.5 10.8h-8.7a7 7 0 0 0-7 7v1"/>
 </Svg>
}

export function BookmarkIcon({size=20,color='#161823',filled=false}:IconProps&{filled?:boolean}){
 // V86: Instagram tarzı kaydet ikonu — ince çizgili kitap işareti.
 // filled=true iken içi dolar (Instagram'ın dolu bookmark'ı gibi);
 // aksi halde outline. Beğeni kalbiyle aynı 1.7 çizgi dili.
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path fill={filled?color:'none'} d="M6 3h12a1 1 0 0 1 1 1v16.2a.8.8 0 0 1-1.24.67L12 16.4l-5.76 4.47A.8.8 0 0 1 5 20.2V4a1 1 0 0 1 1-1z"/>
 </Svg>
}

export function RefreshIcon({size=20,color='#8A94A6'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Polyline points="23 4 23 10 17 10"/>
  <Path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
 </Svg>
}
