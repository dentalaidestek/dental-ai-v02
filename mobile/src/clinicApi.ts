// KlinikArkadaşım istemcisi: mevcut api.ts taşıma kurallarını (401 yenileme,
// 404 rota uyarısı, Türkçe hata eşlemesi) yeniden kullanır.
import {ApiError} from './api';
import {currentApiBase} from './apiBase';
import {revalidateSession} from './sessionExpiry';
import {MISSING_API_ROUTE_MESSAGE} from './apiCompatibility';

async function req<T>(path:string,token:string,init:RequestInit={}):Promise<T>{
 const headers:any={Authorization:"Bearer "+token,...(!(init.body instanceof FormData)?{"Content-Type":"application/json"}:{}),...(init.headers||{})};
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),30000);
 try{
  const r=await fetch(currentApiBase()+path,{...init,credentials:"omit",headers,signal:controller.signal});
  const raw=await r.text();let b:any={};
  try{b=raw?JSON.parse(raw):{}}catch{
   if(r.ok)throw new ApiError(502,"Veri alınamadı. Bağlantınızı kontrol edip tekrar deneyin.");
  }
  if(r.ok&&(!raw.trim()||!b||typeof b!=="object"||Array.isArray(b)))
   throw new ApiError(502,"Veri okunamadı. Lütfen tekrar deneyin.");
  if(!r.ok){
   if(r.status===401)await revalidateSession(token);
   const rawDetail=typeof b?.detail==="string"?b.detail:(typeof b?.detail?.message==="string"?b.detail.message:"");
   const detail=(r.status===404&&(!rawDetail||rawDetail==="Not Found"))?MISSING_API_ROUTE_MESSAGE:(rawDetail||"İstek başarısız.");
   throw new ApiError(r.status,detail);
  }
  return b as T;
 }catch(error){
  if(controller.signal.aborted)
   throw new ApiError(408,"Bağlantı zaman aşımına uğradı. İnternetinizi kontrol edip tekrar deneyin.");
  if(error instanceof TypeError)throw new ApiError(503,"İnternet bağlantısı kurulamadı. Bağlantınızı kontrol edip tekrar deneyin.");
  throw error;
 }finally{clearTimeout(timeout)}
}

export type Clinic={id:number;name:string;city:string;district:string;address:string;phone?:string|null;website?:string|null;clinic_type?:string|null;verification_status:string;membership_role?:string|null;can_publish_listings?:boolean};
export type NetworkMe={clinic_owner:boolean;clinics:Clinic[];partnership_profile_public:boolean};
export type UserCard={user_id:number;display_name:string;professional_title?:string|null;photo_url?:string|null};
export type JobListing={
 id:number;title:string;clinic_id:number;clinic_name:string;clinic_verified:boolean;
 city:string;district:string;hekim_type:"GENERAL"|"SPECIALIST";specialty?:string|null;
 work_type:string;application_count:number;status:string;published_at?:string|null;
 publisher_name:string;
 address?:string;experience_required?:string|null;work_days?:string;work_hours?:string;
 salary_range?:string|null;description?:string;benefits?:string|null;
 contact_method?:string;expires_at?:string|null;
};
export type ListingPage={items:JobListing[];next_before:number|null};
export type JobApplication={id:number;status:string;created_at:string;applicant:UserCard};
export type MyApplication={id:number;status:string;created_at:string;listing:JobListing};
export type IncomingApplication={id:number;status:string;created_at:string;applicant:UserCard;listing:{id:number;title:string;city:string|null}};
export type PartnershipProfile={
 basic?:boolean;user_id:number;display_name:string;photo_url?:string|null;professional_title?:string|null;
 hekim_type:"GENERAL"|"SPECIALIST";specialty?:string|null;city?:string|null;district?:string|null;
 experience_years?:number|null;is_clinic_owner:boolean;seeking_kind:string;seeking_label:string;
 intro:string;partnership_model?:string|null;partnership_model_label?:string|null;
 updated_at?:string|null;partnership_expectation?:string;planned_opening?:string|null;
 interested_cities?:string|null;is_public?:boolean;
};
export type PartnershipPage={items:PartnershipProfile[];next_before:number|null};
export type PartnershipOptions={seeking_kinds:Array<{value:string;label:string}>;partnership_models:Array<{value:string;label:string}>;specialties:string[]};
export type Offer={
 id:number;offer_type:string;offer_type_label:string;title:string;description:string;
 city?:string|null;meeting_at?:string|null;status:string;listing_id?:number|null;
 listing_title?:string|null;conversation_id?:number|null;direction:"SENT"|"RECEIVED";
 sender?:UserCard|null;receiver?:UserCard|null;created_at:string;decided_at?:string|null;
};
export type OfferPage={items:Offer[];next_before:number|null};
export type ConversationSummary={id:number;other:UserCard|null;last_message?:string|null;last_message_at?:string|null;unread:number;related_listing_id?:number|null;related_listing_title?:string|null;related_offer_id?:number|null};
export type ProfessionalMessageItem={
 id:number;sender_user_id:number;is_mine:boolean;message_type:string;content:string;
 related_listing_id?:number|null;related_offer_id?:number|null;created_at:string;read_at?:string|null;
};
export type FeedEntry={
 kind:"LISTING"|"PARTNERSHIP";id:number;sort_id:number;
 listing?:JobListing;partnership?:PartnershipProfile;
};
export type FeedPage={items:FeedEntry[];next_before:number|null};

export const WORK_TYPES:Array<{value:string;label:string}>=[
 {value:"FULL_TIME",label:"Tam zamanlı"},
 {value:"PART_TIME",label:"Yarı zamanlı"},
 {value:"SELECTED_DAYS",label:"Belirli günlerde çalışma"},
 {value:"ON_CALL",label:"Nöbet usulü"},
 {value:"TEMPORARY",label:"Geçici görev"},
];
export const HEKIM_TYPES:Array<{value:string;label:string}>=[
 {value:"GENERAL",label:"Genel diş hekimi"},
 {value:"SPECIALIST",label:"Uzman diş hekimi"},
];
export const LISTING_STATUS_LABELS:Record<string,string>={
 DRAFT:"Taslak",PUBLISHED:"Yayında",PAUSED:"Durduruldu",FILLED:"Dolduruldu",
 EXPIRED:"Süresi doldu",CLOSED:"Kapandı",
};
export const APPLICATION_STATUS_LABELS:Record<string,string>={
 SENT:"Gönderildi",REVIEWED:"İncelendi",ACCEPTED:"Kabul",REJECTED:"Reddedildi",
};
export const OFFER_STATUS_LABELS:Record<string,string>={
 PENDING:"Bekliyor",ACCEPTED:"Kabul edildi",REJECTED:"Reddedildi",
 WITHDRAWN:"Geri çekildi",EXPIRED:"Süresi doldu",
};
export const OFFER_TYPES:Array<{value:string;label:string}>=[
 {value:"OPEN_CLINIC_TOGETHER",label:"Birlikte klinik açmak istiyorum"},
 {value:"JOIN_MY_CLINIC_AS_PARTNER",label:"Mevcut kliniğime ortak olmak istiyorum"},
 {value:"JOIN_YOUR_CLINIC_AS_PARTNER",label:"Mevcut kliniğinize ortak olmak istiyorum"},
 {value:"WORK_SAME_BRANCH",label:"Aynı branşta çalışmak istiyorum"},
 {value:"WORK_AT_YOUR_CLINIC",label:"Kliniğinizde çalışmak istiyorum"},
 {value:"OTHER",label:"Diğer"},
];
// 81 il: form açılır listesi; ilçe metin alanı sunucuda doğrulanır.
export const TR_CITIES:string[]=[
 "Adana","Adıyaman","Afyonkarahisar","Ağrı","Aksaray","Amasya","Ankara","Antalya","Ardahan","Artvin",
 "Aydın","Balıkesir","Bartın","Batman","Bayburt","Bilecik","Bingöl","Bitlis","Bolu","Burdur",
 "Bursa","Çanakkale","Çankırı","Çorum","Denizli","Diyarbakır","Düzce","Edirne","Elazığ","Erzincan",
 "Erzurum","Eskişehir","Gaziantep","Giresun","Gümüşhane","Hakkari","Hatay","Iğdır","Isparta","İstanbul",
 "İzmir","Kahramanmaraş","Karabük","Karaman","Kars","Kastamonu","Kayseri","Kırıkkale","Kırklareli","Kırşehir",
 "Kilis","Kocaeli","Konya","Kütahya","Malatya","Manisa","Mardin","Mersin","Muğla","Muş",
 "Nevşehir","Niğde","Ordu","Osmaniye","Rize","Sakarya","Samsun","Siirt","Sinop","Sivas",
 "Şanlıurfa","Şırnak","Tekirdağ","Tokat","Trabzon","Tunceli","Uşak","Van","Yalova","Yozgat","Zonguldak",
];

export function clinicImageSource(path?:string|null,token?:string):{uri:string;headers?:{Authorization:string}}|null{
 if(!path)return null;
 return {uri:currentApiBase().replace("/api/mobile/v1","")+path,headers:token?{Authorization:"Bearer "+token}:undefined};
}

// === Klinik sahipliği ve klinikler ===
export const getNetworkMe=(t:string)=>req<NetworkMe>("/clinic-network/me",t);
export const setOwnerSetting=(t:string,isOwner:boolean)=>req<{ok:boolean}>("/clinic-network/owner-setting",t,{method:"POST",body:JSON.stringify({is_owner:isOwner})});
export const createClinic=(t:string,clinic:Partial<Clinic>)=>req<{ok:boolean;clinic_id:number}>("/clinic-network/clinics",t,{method:"POST",body:JSON.stringify(clinic)});
export const updateClinic=(t:string,clinicId:number,clinic:Partial<Clinic>)=>req<{ok:boolean}>(`/clinic-network/clinics/${clinicId}`,t,{method:"PUT",body:JSON.stringify(clinic)});
export const removeClinic=(t:string,clinicId:number)=>req<{ok:boolean}>(`/clinic-network/clinics/${clinicId}`,t,{method:"DELETE"});
export const addClinicMember=(t:string,clinicId:number,username:string,canPublish:boolean)=>req<{ok:boolean;user_id:number}>(`/clinic-network/clinics/${clinicId}/members`,t,{method:"POST",body:JSON.stringify({username,can_publish_listings:canPublish})});
export const removeClinicMember=(t:string,clinicId:number,userId:number)=>req<{ok:boolean}>(`/clinic-network/clinics/${clinicId}/members/${userId}`,t,{method:"DELETE"});

// === İş ilanları ===
export type ListingFilters={city?:string;district?:string;hekim_type?:string;specialty?:string;work_type?:string;q?:string};
function listingQuery(filters:ListingFilters,before?:number|null,limit=20):string{
 const params=new URLSearchParams();
 if(filters.city)params.set("city",filters.city);
 if(filters.district)params.set("district",filters.district);
 if(filters.hekim_type)params.set("hekim_type",filters.hekim_type);
 if(filters.specialty)params.set("specialty",filters.specialty);
 if(filters.work_type)params.set("work_type",filters.work_type);
 if(filters.q)params.set("q",filters.q);
 if(before)params.set("before",String(before));
 params.set("limit",String(limit));
 return params.toString();
}
export const getJobListings=(t:string,filters:ListingFilters={},before?:number|null)=>req<ListingPage>("/clinic-network/job-listings?"+listingQuery(filters,before),t);
export const getMyJobListings=(t:string,before?:number|null)=>req<ListingPage>("/clinic-network/job-listings/mine"+(before?"?before="+before:""),t);
export type ListingInput={
 clinic_id:number;title:string;city:string;district:string;address:string;
 hekim_type:string;specialty?:string;work_type:string;experience_required?:string;
 work_days:string;work_hours:string;salary_range?:string;description:string;
 benefits?:string;contact_method:string;publish:boolean;expires_in_days?:number;
 idempotency_key:string;
};
export const createJobListing=(t:string,input:ListingInput)=>req<{ok:boolean;listing_id:number;replayed:boolean}>("/clinic-network/job-listings",t,{method:"POST",body:JSON.stringify(input)});
export const getJobListing=(t:string,id:number)=>req<JobListing>(`/clinic-network/job-listings/${id}`,t);
export const updateJobListing=(t:string,id:number,input:ListingInput)=>req<{ok:boolean}>(`/clinic-network/job-listings/${id}`,t,{method:"PUT",body:JSON.stringify(input)});
export const setListingStatus=(t:string,id:number,status:string)=>req<{ok:boolean;status:string}>(`/clinic-network/job-listings/${id}/status`,t,{method:"POST",body:JSON.stringify({status})});
export const deleteJobListing=(t:string,id:number)=>req<{ok:boolean}>(`/clinic-network/job-listings/${id}`,t,{method:"DELETE"});
export const applyToListing=(t:string,id:number,key:string)=>req<{ok:boolean;application_id:number;replayed:boolean}>(`/clinic-network/job-listings/${id}/applications`,t,{method:"POST",body:JSON.stringify({idempotency_key:key})});
export const getListingApplications=(t:string,id:number,before?:number|null)=>req<{items:JobApplication[];next_before:number|null}>(`/clinic-network/job-listings/${id}/applications${before?"?before="+before:""}`,t);
export const getIncomingApplications=(t:string,before?:number|null)=>req<{items:IncomingApplication[];next_before:number|null}>("/clinic-network/applications/incoming"+(before?"?before="+before:""),t);
export const getMyApplications=(t:string,before?:number|null)=>req<{items:MyApplication[];next_before:number|null}>("/clinic-network/applications/mine"+(before?"?before="+before:""),t);
export const reviewApplication=(t:string,applicationId:number,status:string)=>req<{ok:boolean;status:string}>(`/clinic-network/applications/${applicationId}/review`,t,{method:"POST",body:JSON.stringify({status})});

// === Ortaklık ===
export const getPartnershipProfile=(t:string)=>req<{profile:PartnershipProfile|null;options:PartnershipOptions}>("/clinic-network/partnership/profile",t);
export const savePartnershipProfile=(t:string,profile:{[key:string]:string|number|boolean|null})=>req<{ok:boolean}>("/clinic-network/partnership/profile",t,{method:"PUT",body:JSON.stringify({
 is_public:profile.is_public,seeking_kind:profile.seeking_kind||"OPEN_NEW_CLINIC",city:profile.city||null,
 district:profile.district||null,professional_title:profile.professional_title||null,
 hekim_type:profile.hekim_type||"GENERAL",specialty:profile.specialty||null,
 experience_years:profile.experience_years??null,intro:profile.intro||"",
 partnership_expectation:profile.partnership_expectation||"",planned_opening:profile.planned_opening||null,
 partnership_model:profile.partnership_model||null,interested_cities:profile.interested_cities||null,
})});
export type PartnershipFilters={city?:string;district?:string;hekim_type?:string;specialty?:string;seeking_kind?:string;intent?:string;partnership_model?:string;clinic_owner?:boolean;q?:string};
export const discoverPartnerships=(t:string,filters:PartnershipFilters={},before?:number|null)=>{
 const params=new URLSearchParams();
 if(filters.city)params.set("city",filters.city);
 if(filters.district)params.set("district",filters.district);
 if(filters.hekim_type)params.set("hekim_type",filters.hekim_type);
 if(filters.specialty)params.set("specialty",filters.specialty);
 if(filters.seeking_kind)params.set("seeking_kind",filters.seeking_kind);
 if(filters.intent)params.set("intent",filters.intent);
 if(filters.partnership_model)params.set("partnership_model",filters.partnership_model);
 if(filters.clinic_owner!==undefined&&filters.clinic_owner!==null)params.set("clinic_owner",String(filters.clinic_owner));
 if(filters.q)params.set("q",filters.q);
 if(before)params.set("before",String(before));
 params.set("limit","20");
 return req<PartnershipPage>("/clinic-network/partnerships?"+params.toString(),t);
};
export const getPartnershipPublic=(t:string,userId:number)=>req<PartnershipProfile>(`/clinic-network/partnerships/${userId}`,t);

// === Teklifler ===
export const createOffer=(t:string,input:{receiver_user_id:number;offer_type:string;title:string;description:string;city?:string;meeting_at?:string;listing_id?:number;idempotency_key:string})=>req<{ok:boolean;offer_id:number;replayed:boolean}>("/clinic-network/offers",t,{method:"POST",body:JSON.stringify(input)});
export const getOffersSent=(t:string,before?:number|null)=>req<OfferPage>("/clinic-network/offers/sent"+(before?"?before="+before:""),t);
export const getOffersReceived=(t:string,before?:number|null)=>req<OfferPage>("/clinic-network/offers/received"+(before?"?before="+before:""),t);
export const decideOffer=(t:string,offerId:number,decision:"ACCEPT"|"REJECT")=>req<{ok:boolean;status:string;conversation_id?:number|null}>(`/clinic-network/offers/${offerId}/decision`,t,{method:"POST",body:JSON.stringify({decision})});
export const withdrawOffer=(t:string,offerId:number)=>req<{ok:boolean}>(`/clinic-network/offers/${offerId}/withdraw`,t,{method:"POST"});

// === Mesajlaşma ===
export const getConversations=(t:string,before?:number|null)=>req<{items:ConversationSummary[];next_before:number|null}>("/clinic-network/conversations"+(before?"?before="+before:""),t);
export const openConversation=(t:string,otherUserId:number)=>req<{ok:boolean;conversation_id:number}>("/clinic-network/conversations",t,{method:"POST",body:JSON.stringify({other_user_id:otherUserId})});
export const getMessages=(t:string,conversationId:number,before?:number|null)=>req<{items:ProfessionalMessageItem[];next_before:number|null}>(`/clinic-network/conversations/${conversationId}/messages${before?"?before="+before:""}`,t);
export const sendMessage=(t:string,conversationId:number,content:string,clientMessageId:string,related?:{listing_id?:number;offer_id?:number})=>req<{ok:boolean;message_id:number;replayed:boolean}>(`/clinic-network/conversations/${conversationId}/messages`,t,{method:"POST",body:JSON.stringify({content,client_message_id:clientMessageId,related_listing_id:related?.listing_id??null,related_offer_id:related?.offer_id??null})});
export const markConversationRead=(t:string,conversationId:number)=>req<{ok:boolean;read_count:number}>(`/clinic-network/conversations/${conversationId}/read`,t,{method:"POST"});
export const getProfessionalUnreadCount=(t:string)=>req<{count:number}>("/clinic-network/messages/unread-count",t);

// === Engelleme / şikayet / akış ===
export const getBlockedUsers=(t:string)=>req<{items:{user_id:number;display_name:string}[]}>("/clinic-network/blocked",t);
export const blockUser=(t:string,userId:number)=>req<{ok:boolean}>(`/clinic-network/block/${userId}`,t,{method:"POST"});
export const unblockUser=(t:string,userId:number)=>req<{ok:boolean}>(`/clinic-network/block/${userId}`,t,{method:"DELETE"});
export const reportContent=(t:string,targetType:string,targetId:number,reason:string,detail?:string)=>req<{ok:boolean;report_id:number}>("/clinic-network/report",t,{method:"POST",body:JSON.stringify({target_type:targetType,target_id:targetId,reason,detail:detail||null})});
export const getOpportunitiesFeed=(t:string,before?:number|null)=>req<FeedPage>("/clinic-network/feed"+(before?"?before="+before:""),t);
