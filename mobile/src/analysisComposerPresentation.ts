import {ANALYSIS_MAX_IMAGES} from './uploadLimits';

export type AnalysisComposerStepKey='tooth'|'clinical'|'images';
export type AnalysisComposerStep={
 number:1|2|3;
 key:AnalysisComposerStepKey;
 title:string;
 label:string;
 placeholder:string;
 helper?:string;
 accessibilityLabel:string;
};

const nonNegativeCount=(value:number)=>Number.isSafeInteger(value)&&value>0?value:0;

export function analysisComposerImageHelp(hasSavedMedia:boolean):string{
 void hasSavedMedia;
 // Sınır teknik detayıdır: kullanıcı arayüzünde tek kısatır yeter.
 return `En fazla ${ANALYSIS_MAX_IMAGES} görüntü.`;
}

export function analysisComposerImageCountLabel(savedMediaCount:number,newImageCount:number):string{
 const saved=nonNegativeCount(savedMediaCount),added=nonNegativeCount(newImageCount);
 const parts=[`${saved+added} / ${ANALYSIS_MAX_IMAGES} görüntü seçildi`];
 if(saved)parts.push(`${saved} kayıtlı`);
 if(added)parts.push(`${added} yeni`);
 return parts.join(' · ');
}

export function analysisComposerSteps(savedMediaCount:number):AnalysisComposerStep[]{
 const hasSavedMedia=nonNegativeCount(savedMediaCount)>0;
 return[
  {number:1,key:'tooth',title:'Diş',label:'Diş numarası',placeholder:'Örn: 36 veya 36,46',accessibilityLabel:'Analiz FDI diş numaraları'},
  {number:2,key:'clinical',title:'Kısa klinik bilgi',label:'Hekim notu',placeholder:'Örn: Soğukta ağrı, çiğnemede hassasiyet, eski dolgu...',helper:'Görüntü olmadan da klinik bilgiyle analiz başlatabilirsiniz.',accessibilityLabel:'Analiz klinik bilgileri'},
  {number:3,key:'images',title:hasSavedMedia?'Ek görünt':'Fotoğraf / Röntgen',label:'Görüntü yükle',placeholder:'',helper:analysisComposerImageHelp(hasSavedMedia),accessibilityLabel:'Analiz görüntüleri'},
 ];
}

export const ANALYSIS_COMPOSER_SAFETY_NOTE='AI klinik bilgi ve görüntüyü birlikte değerlendirir.';
