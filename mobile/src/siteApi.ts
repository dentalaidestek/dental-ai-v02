import {request,ApiError,API_BASE} from './api';
import {isMissingApiRoute404} from './apiCompatibility';

// Web panelin kökü: mobil API tabanından türetilir (ör. https://dentalai.tr).
export const WEB_BASE=API_BASE.replace(/\/api\/mobile\/v1\/?$/,'');

export type SiteOverview=
 |{has_site:false}
 |{has_site:true;site:{
   slug:string;template_id:string;template_name:string;status:string;domain_status:string;
   custom_domain:string|null;published_at:string|null;updated_at:string|null;
   site_path:string;editor_path:string;
   seo_score:number;seo_grade:string;service_count:number;appointment_form_enabled:boolean;
   new_appointments:number;appointments_total:number;posts_published:number}};
export type SiteAppointment={id:number;name:string;phone:string;topic:string;note:string|null;status:string;created_at:string|null};

export function siteUrl(overview:Extract<SiteOverview,{has_site:true}>):string|null{
 if(overview.site.domain_status==="ACTIVE"&&overview.site.custom_domain)return `https://${overview.site.custom_domain}`;
 return WEB_BASE+overview.site.site_path;
}
export function editorUrl():string{return WEB_BASE+'/web-sitem';}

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
