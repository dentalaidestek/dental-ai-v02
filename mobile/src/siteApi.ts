import {request,ApiError,API_BASE,activeBaseRoot} from './api';
import {isMissingApiRoute404} from './apiCompatibility';
import {PostBlock,ServiceCatalogItem,SiteTemplate} from './siteBlocks';

// Web panelin kökü: mobil API tabanından türetilir (ör. https://dentalai.tr).
export const WEB_BASE=API_BASE.replace(/\/api\/mobile\/v1\/?$/,'');
// Ana adres cihazdan erişilemezse istekler yedek uca geçer; site bağlantıları
// (Siteyi Aç, Sitede Gör) da o an çalışan ucun kökünden açılır.
export function webBase():string{return activeBaseRoot();}

export type SiteOverview=
 |{has_site:false;has_clinic?:boolean}
 |{has_site:true;has_clinic?:boolean;site:{
   slug:string;template_id:string;template_name:string;status:string;domain_status:string;
   custom_domain:string|null;published_at:string|null;updated_at:string|null;
   site_path:string;editor_path:string;
   seo_score:number;seo_grade:string;service_count:number;appointment_form_enabled:boolean;
   new_appointments:number;appointments_total:number;posts_published:number;
   views_7d?:number;views_total?:number}};
export type SiteAppointment={id:number;name:string;phone:string;topic:string;note:string|null;status:string;created_at:string|null};

export type SiteContent={
 site_name:string;
 hero:{title:string;subtitle:string;cta_label:string};
 about_title:string;about_text:string;
 services:{key:string;title:string;description:string}[];
 hours:{days:string;time:string}[];
 contact:{phone:string;email:string;address:string;city:string;district:string};
 social:{instagram:string;whatsapp:string};
 seo:{title:string;description:string};
 // V69: sitede blog bölümü görünsün mü? Eski sunucularda yoktur → görünür.
 show_blog?:boolean;
 // V73: klinik görselleri — /s/{slug}/g/{anahtar} adresleri; klinik işareti
 // yoksa boş kalır ve düzenlemedeki "Görsellerim" alanı gizlenir.
 gallery?:string[];
 has_clinic?:boolean;
 // V74: klinik görselleri bölümü sitede görünsün mü? Eski sunucuda → görünür.
 show_gallery?:boolean;
}

export type SitePostRow={
 id:number;slug:string;title:string;excerpt:string;status:'DRAFT'|'PUBLISHED';
 published_at:string|null;updated_at:string|null;ai_generated:boolean;blocks:PostBlock[];cover_url?:string;
}

export type SiteContentResponse={
 content:SiteContent;template:SiteTemplate;ai_text_ok:boolean;ai_available:boolean;
}

export function siteUrl(overview:Extract<SiteOverview,{has_site:true}>):string|null{
 if(overview.site.domain_status==="ACTIVE"&&overview.site.custom_domain)return `https://${overview.site.custom_domain}`;
 return webBase()+overview.site.site_path;
}
export function editorUrl():string{return webBase()+'/web-sitem';}

export async function getSiteOverview(token:string):Promise<SiteOverview>{
 const value=await request<SiteOverview>('/site/overview',token);
 if(value?.has_site===true){
  const s=value.site;
  if(typeof s.slug!=='string'||!s.slug||typeof s.status!=='string'||typeof s.seo_score!=='number'||typeof s.new_appointments!=='number'||typeof s.appointments_total!=='number'||typeof s.site_path!=='string')throw Error('Site durumu doğrulanamadı.');
 }
 return value;
}
export async function getSiteAppointments(token:string):Promise<SiteAppointment[]>{
 const page=await request<{items:SiteAppointment[];new_count:number}>('/site/appointments',token);
 if(!page||!Array.isArray(page.items))throw Error('Randevu talepleri doğrulanamadı.');
 for(const a of page.items){
  if(!Number.isSafeInteger(a.id)||a.id<=0||typeof a.name!=='string'||typeof a.phone!=='string'||!['NEW','READ'].includes(a.status))throw Error('Randevu talebi doğrulanamadı.');
 }
 return page.items;
}
export async function setSiteAppointmentStatus(token:string,id:number,action:'okundu'|'sil'):Promise<{ok:boolean;status:string}>{
 const result=await request<{ok:boolean;status:string}>(`/site/appointments/${id}/status`,token,{method:'POST',body:JSON.stringify({action})});
 if(result?.ok!==true||typeof result.status!=='string')throw Error('İşlem sonucu doğrulanamadı.');
 return result;
}
export function isSiteFeatureUnavailable(error:unknown):boolean{return error instanceof ApiError&&(isMissingApiRoute404(error)||e404(error))}
function e404(error:unknown){return error instanceof ApiError&&error.status===404}

// ---------------------------------------------------------------------------
// V62: uygulama içi site akışı — şablon galerisi, kurulum, içerik, blog, yayın.
// ---------------------------------------------------------------------------

function assert(condition:unknown,message:string):void{if(!condition)throw Error(message)}

export async function getSiteTemplates(token:string):Promise<{templates:SiteTemplate[];services:ServiceCatalogItem[]}>{
 const value=await request<{templates:SiteTemplate[];services:ServiceCatalogItem[]}>('/site/templates',token);
 assert(Array.isArray(value?.templates)&&Array.isArray(value?.services)&&value.templates.length>0,'Şablon listesi alınamadı.');
 for(const t of value.templates){
  assert(typeof t?.id==='string'&&typeof t?.name==='string'&&t.palette&&typeof t.palette.deep==='string','Şablon bilgisi doğrulanamadı.');
 }
 return value;
}

export async function createSite(token:string,templateId:string,serviceKeys:string[],clinicImages?:string[]):Promise<SiteContentResponse&{slug:string}>{
 const value=await request<SiteContentResponse&{ok:boolean;slug:string}>('/site/create',token,{method:'POST',body:JSON.stringify({template_id:templateId,service_keys:serviceKeys,...(clinicImages&&clinicImages.length?{clinic_images:clinicImages}:{})})});
 assert(value?.ok===true&&typeof value.slug==='string'&&value.content&&value.template,'Site kurulum yanıtı doğrulanamadı.');
 return value;
}

function assertContent(value:SiteContentResponse):void{
 assert(value?.content&&value.content.hero&&Array.isArray(value.content.services)&&value.template,'Site içeriği doğrulanamadı.');
}

export async function getSiteContent(token:string):Promise<SiteContentResponse>{
 const value=await request<SiteContentResponse>('/site/content',token);
 assertContent(value);
 return value;
}

export async function saveSiteContent(token:string,payload:Record<string,unknown>):Promise<{seo_score:number;seo_grade:string;content:SiteContent;template:SiteTemplate}>{
 const value=await request<{ok:boolean;seo_score:number;seo_grade:string;content:SiteContent;template:SiteTemplate}>('/site/content',token,{method:'POST',body:JSON.stringify(payload)});
 assert(value?.ok===true&&typeof value.seo_score==='number'&&value.content,'İçerik kayıt yanıtı doğrulanamadı.');
 return value;
}

function assertPost(value:SitePostRow&{ok?:boolean}):void{
 assert(Number.isSafeInteger(value?.id)&&value.id>0&&typeof value.title==='string'&&Array.isArray(value.blocks),'Yazı verisi doğrulanamadı.');
 for(const b of value.blocks){
  assert(b&&typeof b.type==='string'&&['paragraph','heading','subheading','bullets','image'].includes(b.type),'Yazı blokları doğrulanamadı.');
 }
}

export async function getSitePosts(token:string):Promise<SitePostRow[]>{
 const value=await request<{items:SitePostRow[]}>('/site/posts',token);
 assert(Array.isArray(value?.items),'Yazı listesi alınamadı.');
 value.items.forEach(assertPost);
 return value.items;
}

export async function saveSitePost(token:string,post:{id?:number;title:string;blocks:PostBlock[];ai_generated?:boolean;cover?:string}):Promise<SitePostRow>{
 const path=post.id?`/site/posts/${post.id}`:'/site/posts';
 const value=await request<SitePostRow&{ok:boolean}>(path,token,{method:'POST',body:JSON.stringify({title:post.title,blocks:post.blocks,ai_generated:post.ai_generated,cover:post.cover||undefined})});
 assert(value?.ok===true,'Yazı kayıt yanıtı doğrulanamadı.');
 assertPost(value);
 return value;
}

export async function deleteSite(token:string):Promise<void>{
 const value=await request<{ok:boolean;deleted:boolean}>('/site/sil',token,{method:'POST',body:JSON.stringify({confirm:true})});
 assert(value?.ok===true&&value.deleted===true,'Site silme yanıtı doğrulanamadı.');
}

export async function setSitePostStatus(token:string,id:number,action:'yayinla'|'geri-al'|'sil'):Promise<{ok:boolean;status:string}>{
 const value=await request<{ok:boolean;status:string}>(`/site/posts/${id}/status`,token,{method:'POST',body:JSON.stringify({action})});
 assert(value?.ok===true&&typeof value.status==='string','Yazı işlem yanıtı doğrulanamadı.');
 return value;
}

export async function publishSite(token:string):Promise<{site_path:string}>{
 const value=await request<{ok:boolean;site_path:string;status:string}>('/site/publish',token,{method:'POST'});
 assert(value?.ok===true&&typeof value.site_path==='string','Yayın yanıtı doğrulanamadı.');
 return value;
}

export async function refreshSiteAiText(token:string):Promise<SiteContentResponse&{ai_texts:boolean}>{
 const value=await request<SiteContentResponse&{ok:boolean;ai_texts:boolean}>('/site/ai-text',token,{method:'POST'});
 assert(value?.ok===true&&value.content&&value.template,'AI metin yanıtı doğrulanamadı.');
 return value;
}

export async function requestSiteAiPostDraft(token:string,topic:string):Promise<{blocks:PostBlock[]}>{
 const value=await request<{ok:boolean;blocks:PostBlock[];ai_generated:boolean}>('/site/ai-post-draft',token,{method:'POST',body:JSON.stringify({topic})});
 assert(value?.ok===true&&Array.isArray(value.blocks)&&value.blocks.length>0,'AI taslak yanıtı doğrulanamadı.');
 return value;
}

export async function uploadSiteImage(token:string,file:{uri:string;name:string;type:string}):Promise<{url:string}>{
 // Çok parçalı yükleme: XHR (ilerleme + otomatik sınır) — Node testlerde fetch yolu.
 if(typeof XMLHttpRequest==='function'){
  return new Promise((resolve,reject)=>{
   const xhr=new XMLHttpRequest();
   const form=new FormData();
   form.append('file',{uri:file.uri,name:file.name,type:file.type} as any);
   const fail=(error:unknown)=>reject(error instanceof ApiError?error:new ApiError(503,'Görsel yüklenemedi; bağlantıyı kontrol edin.'));
   xhr.open('POST',API_BASE+'/site/upload-image');
   xhr.withCredentials=false;
   xhr.setRequestHeader('Authorization','Bearer '+token);
   xhr.timeout=120000;
   xhr.onerror=()=>fail(new ApiError(503,'Görsel yüklenemedi; bağlantıyı kontrol edin.'));
   xhr.ontimeout=()=>fail(new ApiError(508,'Görsel yükleme zaman aşımına uğradı.'));
   xhr.onload=()=>{
    try{
     const data=JSON.parse(xhr.responseText||'{}');
     if(xhr.status<200||xhr.status>=300)throw new ApiError(xhr.status,typeof data?.detail==='string'?data.detail:'Görsel yüklenemedi.');
     if(data?.ok!==true||typeof data?.url!=='string'||!data.url.startsWith('/s/'))throw new ApiError(502,'Görsel kayıt yanıtı doğrulanamadı.');
     resolve({url:data.url});
    }catch(error){fail(error)}
   };
   xhr.send(form);
  });
 }
 const form=new FormData();
 form.append('file',{uri:file.uri,name:file.name,type:file.type} as any);
 const response=await fetch(API_BASE+'/site/upload-image',{method:'POST',body:form,credentials:'omit',headers:{Authorization:'Bearer '+token}});
 const data=await response.json().catch(()=>({}) as any);
 if(!response.ok||data?.ok!==true||typeof data?.url!=='string')throw new ApiError(response.status,typeof data?.detail==='string'?data.detail:'Görsel yüklenemedi.');
 return{url:data.url};
}
