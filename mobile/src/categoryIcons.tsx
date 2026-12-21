import React from 'react';
import Svg,{Path,Circle,Rect,Line,Defs,LinearGradient,Stop} from 'react-native-svg';

// Kategori sayfası ikonları — referans tasarım: emoji değil, 24×24 çizgi ikonlar.
// Kart ikonları koyu lacivert, giriş kartı ikonu koyu turkuaz çizgilidir.
type IconProps={size?:number;color?:string};

// --- Giriş (intro) kartı ikonları (koyu turkuaz çizgi) ---
export function ClinicBuildingIcon({size=30,color='#0B87A8'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M3 21h18"/>
  <Path d="M5 21V7l7-4 7 4v14"/>
  <Path d="M9 21v-4a3 3 0 0 1 6 0v4"/>
  <Rect x="10.6" y="7.2" width="2.8" height="2.8"/>
  <Path d="M10.6 8.6H7.5M16.5 8.6h-3.1"/>
 </Svg>;
}
export function PeopleCommunityIcon({size=30,color='#0B87A8'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Circle cx="8" cy="7" r="3"/>
  <Circle cx="16.5" cy="8.5" r="2.4"/>
  <Path d="M2.5 20c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5"/>
  <Path d="M14.5 14.6c2.6.2 4.3 1.9 4.8 4.6"/>
 </Svg>;
}
export function SparkAICategoryIcon({size=30,color='#0B87A8'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>
  <Path d="M18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>
 </Svg>;
}

// --- Menü kartı ikonları (koyu lacivert çizgi) ---
export function CalendarIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Rect x="3" y="5" width="18" height="16" rx="2.5"/>
  <Path d="M3 10h18"/>
  <Path d="M8 3v4M16 3v4"/>
  <Circle cx="8.5" cy="14.5" r=".4"/><Path d="M8.5 14.5h.01"/>
  <Path d="M12 14.5h.01M15.5 14.5h.01M8.5 17.5h.01M12 17.5h.01M15.5 17.5h.01"/>
 </Svg>;
}
export function PeopleIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Circle cx="9" cy="8" r="3.2"/>
  <Path d="M2.5 19.5c.6-3.4 3-5.3 6.5-5.3s5.9 1.9 6.5 5.3"/>
  <Path d="M16 5.4a3.2 3.2 0 0 1 0 5.9"/>
  <Path d="M17.8 14.9c2.1.7 3.4 2.3 3.7 4.6"/>
 </Svg>;
}
export function ToothIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M12 3.4c-1.7-1.2-4-1.5-5.6-.2C4.4 4.8 4 7.6 4.8 10c.6 1.8.9 2.4 1.3 4.4.3 1.6.5 3.5.9 4.8.3 1 .9 1.6 1.6 1.6.9 0 1.3-.9 1.5-2 .2-1.3.4-3.4 1.9-3.4s1.7 2.1 1.9 3.4c.2 1.1.6 2 1.5 2 .7 0 1.3-.6 1.6-1.6.4-1.3.6-3.2.9-4.8.4-2 .7-2.6 1.3-4.4.8-2.4.4-5.2-1.6-6.8-1.6-1.3-3.9-1-5.6.2z"/>
 </Svg>;
}
export function MicIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Rect x="9" y="3" width="6" height="11" rx="3"/>
  <Path d="M5.5 11.5a6.5 6.5 0 0 0 13 0"/>
  <Path d="M12 18v3M9 21h6"/>
 </Svg>;
}
export function BriefcaseIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Rect x="2.5" y="7.5" width="19" height="12.5" rx="2.5"/>
  <Path d="M9 7.5V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1.5"/>
  <Path d="M2.5 12.5h19M10.5 12v2.5h3V12"/>
 </Svg>;
}
export function CameraIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M3 8.5A2.5 2.5 0 0 1 5.5 6h1.2a2 2 0 0 0 1.7-1l.5-1h6.2l.5 1a2 2 0 0 0 1.7 1h1.2A2.5 2.5 0 0 1 21 8.5v9a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>
  <Circle cx="12" cy="13" r="3.6"/>
 </Svg>;
}
export function InstagramIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Rect x="3" y="3" width="18" height="18" rx="5"/>
  <Circle cx="12" cy="12" r="4"/>
  <Path d="M17.2 6.8h.01"/>
 </Svg>;
}
export function FeedIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M4 4h13a2 2 0 0 1 2 2v14H6a2 2 0 0 1-2-2z"/>
  <Path d="M19 16H6a2 2 0 0 0-2 2"/>
  <Path d="M8 8h7M8 11.5h7M8 15h4"/>
 </Svg>;
}
export function GradCapIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M2.5 9.5L12 5l9.5 4.5L12 14z"/>
  <Path d="M6.5 11.5v4.2c0 1.4 2.5 2.8 5.5 2.8s5.5-1.4 5.5-2.8v-4.2"/>
  <Path d="M21.5 9.5v5"/>
 </Svg>;
}
export function BotIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Rect x="4.5" y="8" width="15" height="11" rx="3"/>
  <Path d="M12 4.5V8M9.5 4.5h5"/>
  <Path d="M9 12.5h.01M15 12.5h.01"/>
  <Path d="M9.5 15.5h5"/>
  <Path d="M4.5 12H3M19.5 12H21"/>
 </Svg>;
}
export function GlobeIcon({size=28,color='#16264E'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">
  <Circle cx="12" cy="12" r="9"/>
  <Path d="M3 12h18"/>
  <Path d="M12 3c2.5 2.4 3.8 5.4 3.8 9s-1.3 6.6-3.8 9c-2.5-2.4-3.8-5.4-3.8-9s1.3-6.6 3.8-9z"/>
 </Svg>;
}

// --- Üst bar: DENTAL AI logosu (turkuaz degrade diş + DENTAL lacivert + AI turkuaz) ---
export function BrandTooth({size=22}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round">
  <Defs>
   <LinearGradient id="brandToothGrad" x1="0" y1="0" x2="24" y2="24">
    <Stop offset="0" stopColor="#18BCDA"/><Stop offset="1" stopColor="#0B87C9"/>
   </LinearGradient>
  </Defs>
  <Path stroke="url(#brandToothGrad)" d="M12 4.1c-1.5-1-3.5-1.3-4.9-.2C5.3 5.2 5 7.7 5.7 9.8c.5 1.6.8 2.1 1.1 3.9.3 1.4.4 3 .8 4.2.3.9.8 1.4 1.4 1.4.8 0 1.1-.8 1.3-1.8.2-1.2.3-3 1.7-3s1.5 1.8 1.7 3c.2 1 .5 1.8 1.3 1.8.6 0 1.1-.5 1.4-1.4.4-1.2.5-2.8.8-4.2.3-1.8.6-2.3 1.1-3.9.7-2.1.4-4.6-1.4-5.9-1.4-1.1-3.4-.8-4.9.2z"/>
 </Svg>;
}
export function BackArrowIcon({size=24,color='#001743'}:IconProps){
 return <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={2.1} strokeLinecap="round" strokeLinejoin="round">
  <Path d="M15 5l-7 7 7 7"/>
 </Svg>;
}

// --- Alt süs dalgaları: iki katman, üst katman solda tepe, alt katman sağda tepe ---
export function CategoryWaves({width=360,height=130}:{width?:number;height?:number}){
 return <Svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" style={{width:'100%',height}}>
  <Path d={`M0,${height*0.30} C${width*0.11},${height*0.06} ${width*0.25},${height*0.02} ${width*0.39},${height*0.16} C${width*0.58},${height*0.35} ${width*0.75},${height*0.46} ${width},${height*0.32} L${width},${height} L0,${height} Z`} fill="#F4F7FE"/>
  <Path d={`M0,${height*0.60} C${width*0.17},${height*0.44} ${width*0.33},${height*0.70} ${width*0.53},${height*0.62} C${width*0.70},${height*0.55} ${width*0.86},${height*0.74} ${width},${height*0.62} L${width},${height} L0,${height} Z`} fill="#E9F1FE"/>
 </Svg>;
}

export type CategoryIconName='building'|'community'|'spark'|'calendar'|'people'|'tooth'|'mic'|'briefcase'|'camera'|'instagram'|'feed'|'gradcap'|'bot'|'globe';

export function CategoryIcon({name,size=28,color='#16264E'}:{name:CategoryIconName;size?:number;color?:string}){
 switch(name){
  case 'building':return <ClinicBuildingIcon size={size} color={color}/>;
  case 'community':return <PeopleCommunityIcon size={size} color={color}/>;
  case 'spark':return <SparkAICategoryIcon size={size} color={color}/>;
  case 'calendar':return <CalendarIcon size={size} color={color}/>;
  case 'people':return <PeopleIcon size={size} color={color}/>;
  case 'tooth':return <ToothIcon size={size} color={color}/>;
  case 'mic':return <MicIcon size={size} color={color}/>;
  case 'briefcase':return <BriefcaseIcon size={size} color={color}/>;
  case 'camera':return <CameraIcon size={size} color={color}/>;
  case 'instagram':return <InstagramIcon size={size} color={color}/>;
  case 'feed':return <FeedIcon size={size} color={color}/>;
  case 'gradcap':return <GradCapIcon size={size} color={color}/>;
  case 'bot':return <BotIcon size={size} color={color}/>;
  case 'globe':return <GlobeIcon size={size} color={color}/>;
  default:return null;
 }
}
