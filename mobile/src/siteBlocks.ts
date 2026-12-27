// Web Sitem blok mantığı ve sunum sabitleri — saf modül (React yok).
// Testler bu dosyayı doğrudan içe aktarır; kontrast çiftleri burada denetlenir.

export type PostBlockType='paragraph'|'heading'|'subheading'|'bullets'|'image';

export type PostBlock=
 |{type:'paragraph';text:string}
 |{type:'heading';text:string}
 |{type:'subheading';text:string}
 |{type:'bullets';items:string[]}
 |{type:'image';url:string;alt:string};

export const BLOCK_LABELS:{[key in PostBlockType]:string}={
 paragraph:'Metin',heading:'Başlık',subheading:'Alt Başlık',bullets:'Madde',image:'Görsel'};
export const BLOCK_TYPE_ORDER:PostBlockType[]=['paragraph','heading','subheading','bullets','image'];

/** Yapıştırılan metni bloklara çevirir: işaretli satırlar tanınır, kısa vurgusuz
 * satırlar alt başlık adayı olarak işaretlenir (kullanıcı tür çipiyle düzeltir). */
export function structurePastedText(raw:string):PostBlock[]{
 const lines=(raw||'').replace(/\r/g,'').split('\n');
 const blocks:PostBlock[]=[];
 let bullets:string[]=[];
 const flushBullets=()=>{if(bullets.length){blocks.push({type:'bullets',items:bullets});bullets=[]}};
 for(const rawLine of lines){
  const line=rawLine.trim();
  if(!line){flushBullets();continue}
  if(/^#{3,}\s+/.test(line)){flushBullets();blocks.push({type:'subheading',text:line.replace(/^#{3,}\s+/,'').slice(0,300)});continue}
  if(/^#{1,2}\s+/.test(line)){flushBullets();blocks.push({type:'heading',text:line.replace(/^#{1,2}\s+/,'').slice(0,300)});continue}
  if(/^[-*•]\s+/.test(line)){bullets.push(line.replace(/^[-*•]\s+/,'').slice(0,600));continue}
  flushBullets();
  // Başlık adayı: kısa, sözcük sayısı az, cümle sonu noktalaması yok.
  const looksLikeHeading=line.length<=60&&line.split(/\s+/).length<=8&&!/[.!?:;…]$/.test(line);
  blocks.push({type:looksLikeHeading?'subheading':'paragraph',text:line.slice(0,4000)});
 }
 flushBullets();
 return blocks;
}

export function blockWordCount(blocks:PostBlock[]):number{
 let n=0;
 for(const b of blocks){
  if(b.type==='bullets')for(const i of b.items)n+=i.split(/\s+/).filter(Boolean).length;
  else if(b.type!=='image')n+=(b.text||'').split(/\s+/).filter(Boolean).length;
 }
 return n;
}

/** Yazı paylaşım platformlarının yazarken baktığı temel kontroller (cihazda hesaplanır). */
export function seoChecklist(title:string,blocks:PostBlock[]):{label:string;ok:boolean;hint:string}[]{
 const titleOk=title.trim().length>=30&&title.trim().length<=70;
 const headings=blocks.filter(b=>b.type==='heading'||b.type==='subheading').length;
 const words=blockWordCount(blocks);
 const paragraphs=blocks.filter(b=>b.type==='paragraph').length;
 const images=blocks.filter(b=>b.type==='image') as Extract<PostBlock,{type:'image'}>[];
 const altsOk=images.length>0&&images.every(i=>(i.alt||'').trim().length>0);
 return [
  {label:'Başlık 30–70 karakter',ok:titleOk,hint:titleOk?'':'Başlık arama sonuçlarında tam görünsün.'},
  {label:'En az bir başlık/alt başlık bloğu',ok:headings>=1,hint:headings>=1?'':'Yapı için blok türünü "Başlık" veya "Alt Başlık" yapın.'},
  {label:'En az 200 kelime',ok:words>=200,hint:words>=200?'':`${words} kelime; okuyucu için biraz daha açıklayın.`},
  {label:'En az bir metin paragrafı',ok:paragraphs>=1,hint:paragraphs>=1?'':''},
  // Görsel öneridir: yoksa "!" gösterilir ama yayını engellemez.
  {label:images.length===0?'Görsel ekleyin (isteğe bağlı)':'Görsellerde açıklayıcı metin var',ok:altsOk,hint:images.length>0&&!altsOk?'Her görsel için kısa bir açıklayıcı metin yazın.':''},
 ];
}

// ---------------------------------------------------------------------------
// V66 yazı odaklı editör: bloklar ↔ tek geniş metin alanı.
// Yazı alanında satır başı işaretleri: "## " başlık, "### " alt başlık,
// "- " madde, "![açıklama](asset:anahtar)" görsel. Sunucu body_text'i aynı
// işaretlerle saklar; dönüşüm iki yönlü ve kayıpsızdır.
// ---------------------------------------------------------------------------

export function assetKeyFromSiteUrl(url:string):string{
 const match=/^\/s\/([a-z0-9][a-z0-9-]{0,79})\/g\/([A-Za-z0-9._-]{1,120})$/.exec((url||'').trim());
 return match?match[2]:'';
}

/** V69: görsel genişlik yüzdesi (40/60/80/100). "@w80" yoksa tam genişlik. */
export function assetWidthFromKey(key:string):number{
 const match=/^([A-Za-z0-9._-]{1,120})@w(\d{1,3})$/.exec((key||'').trim());
 if(!match)return 100;
 const width=Number(match[2]);
 return width>=40&&width<=100?width:100;
}

export function blocksToWritableText(blocks:PostBlock[]):string{
 const lines:string[]=[];
 for(const block of blocks.slice(0,200)){
  if(block.type==='heading')lines.push('## '+(block.text||'').trim());
  else if(block.type==='subheading')lines.push('### '+(block.text||'').trim());
  else if(block.type==='paragraph')lines.push((block.text||'').trim());
  else if(block.type==='bullets')for(const item of block.items||[])lines.push('- '+item);
  else if(block.type==='image'){
   const key=assetKeyFromSiteUrl(block.url);
   if(key)lines.push(`![${block.alt||''}](asset:${key})`);
  }
 }
 return lines.join('\n');
}

export function writableTextToBlocks(text:string,siteSlug:string):PostBlock[]{
 const blocks:PostBlock[]=[];
 let bullets:string[]=[];
 const flushBullets=()=>{if(bullets.length){blocks.push({type:'bullets',items:bullets});bullets=[]}};
 for(const rawLine of (text||'').replace(/\r/g,'').split('\n')){
  const line=rawLine.trim();
  if(!line){flushBullets();continue}
  // "@w80" genişlik eki V69: görsel satırında opsiyonel; 40-100 aralığı dışı yok sayılır.
  const asset=/^!\[([^\]]{0,200})\]\(asset:([A-Za-z0-9._-]{1,120})(?:@w(\d{1,3}))?\)$/.exec(line);
  if(asset){flushBullets();blocks.push({type:'image',url:`/s/${siteSlug}/g/${asset[2]}`,alt:asset[1]});continue}
  if(/^###\s+/.test(line)){flushBullets();blocks.push({type:'subheading',text:line.replace(/^###\s+/,'').slice(0,300)});continue}
  if(/^##\s+/.test(line)){flushBullets();blocks.push({type:'heading',text:line.replace(/^##\s+/,'').slice(0,300)});continue}
  if(/^[-•*]\s+/.test(line)){bullets.push(line.replace(/^[-•*]\s+/,'').slice(0,600));continue}
  flushBullets();
  blocks.push({type:'paragraph',text:line.slice(0,4000)});
 }
 flushBullets();
 return blocks;
}

// ---------------------------------------------------------------------------
// Uygulama paleti: her metin/zemin çifti WCAG AA (≥4.5:1) sağlar.
// TEST: SITE_TEXT_BG_PAIRS içindeki hiçbir çift 4.5:1 altına düşmemelidir —
// beyaz üstüne beyaz, siyah üstüne siyah türü hatalar burada yakalanır.
// ---------------------------------------------------------------------------

export const SITE_COLORS={
 page:'#F5F7FB',card:'#FFFFFF',line:'#E1E8F2',
 ink:'#102033',muted:'#53657B',faint:'#62768F',
 primary:'#071B35',primaryText:'#FFFFFF',
 accent:'#0B62D6',accentSoft:'#E8F0FF',accentText:'#123C66',
 ok:'#16784B',okSoft:'#E5F3EC',warn:'#8A5C00',warnSoft:'#FBF1DC',
 danger:'#B42318',dangerSoft:'#FBE3E0',badge:'#EEF2F7',badgeText:'#3A4C69',
} as const;

export const SITE_TEXT_BG_PAIRS:[string,string][]=[
 [SITE_COLORS.ink,SITE_COLORS.card],[SITE_COLORS.muted,SITE_COLORS.card],
 [SITE_COLORS.faint,SITE_COLORS.card],[SITE_COLORS.ink,SITE_COLORS.accentSoft],
 [SITE_COLORS.primaryText,SITE_COLORS.primary],[SITE_COLORS.accentText,SITE_COLORS.accentSoft],
 [SITE_COLORS.accent,SITE_COLORS.card],
 [SITE_COLORS.ok,SITE_COLORS.okSoft],[SITE_COLORS.warn,SITE_COLORS.warnSoft],
 [SITE_COLORS.danger,SITE_COLORS.dangerSoft],[SITE_COLORS.badgeText,SITE_COLORS.badge],
];

export type SiteTemplatePalette={
 deep:string;accent:string;accent_hover:string;mint:string;bg:string;alt:string;
 ink:string;muted:string;line:string;gold:string};

export type SiteTemplate={
 id:string;name:string;description:string;palette:SiteTemplatePalette;hero_style:'split'|'center'|'personal'|'boutique'};

/** Sunucudan şablon listesi gec gelirse galeri yine açılsın: aynı paletler. */
export const TEMPLATE_FALLBACKS:SiteTemplate[]=[
 {id:'klinik',name:'Klasik Klinik',description:'Sakin ve güven veren klinik tanıtımı; yeşil-çamtonu palet, net bölümler.',hero_style:'split',
  palette:{deep:'#0c352f',accent:'#0d7264',accent_hover:'#0a5a4e',mint:'#e7f5f1',bg:'#ffffff',alt:'#f3f9f7',ink:'#1c2b28',muted:'#5b6b67',line:'#dbe8e3',gold:'#f2b544'}},
 {id:'modern',name:'Modern Minimal',description:'Lacivert-slate tonlarında sade, teknoloji odaklı modern görünüm.',hero_style:'center',
  palette:{deep:'#0f172a',accent:'#2563eb',accent_hover:'#1d4ed8',mint:'#e8eefc',bg:'#ffffff',alt:'#f4f7fd',ink:'#111827',muted:'#4b5563',line:'#d8e0ee',gold:'#f59e0b'}},
 {id:'kisisel',name:'Kişisel Marka',description:'Hekim odaklı kişisel marka; sıcak nötr tonlar, serif başlıklar.',hero_style:'personal',
  palette:{deep:'#3a2e2a',accent:'#8f5a44',accent_hover:'#7a4a38',mint:'#f6efe9',bg:'#fffdfb',alt:'#faf5f1',ink:'#2c2320',muted:'#6b5f59',line:'#e8ddd5',gold:'#c9a24b'}},
 {id:'butik',name:'Butik Karanlık',description:'Koyu zemin, altın vurgulu lüks butik sunum; görsel ağırlıklı.',hero_style:'boutique',
  palette:{deep:'#171310',accent:'#7a4a22',accent_hover:'#663d1c',mint:'#2b241c',bg:'#1e1a15',alt:'#26211b',ink:'#f2ebdd',muted:'#c3b8a3',line:'#3b332a',gold:'#c9a24b'}},
];

export type ServiceCatalogItem={key:string;title:string;default:string};

export const SERVICE_FALLBACKS:ServiceCatalogItem[]=[
 {key:'implant',title:'İmplant Tedavisi',default:'Eksik dişlerin yerine titanyum implantlarla kalıcı ve doğal görünümlü çözümler sunuyoruz.'},
 {key:'ortodonti',title:'Ortodonti',default:'Şeffaf plak ve tel tedavileriyle hem çocuk hem yetişkin hastalarda düzgün diş dizilimi sağlıyoruz.'},
 {key:'estetik',title:'Estetik Diş Hekimliği',default:'Porselen lamineler, zirkonyum kuronlar ve bonding ile gülüşünüzü tasarlıyoruz.'},
 {key:'kanal',title:'Kanal Tedavisi',default:'Mikroskop destekli, konforlu endodontik tedavilerle dişlerinizi kurtarıyoruz.'},
 {key:'protez',title:'Protetik Tedaviler',default:'Hareketli ve sabit protezlerle çiğneme fonksiyonunu ve estetiği geri kazandırıyoruz.'},
 {key:'pedodonti',title:'Çocuk Diş Hekimliği',default:'Çocukların diş hekimi korkusunu yenmesi için oyunlaştırılmış, sabırlı yaklaşım uyguluyoruz.'},
 {key:'temizlik',title:'Diş Temizliği ve Bakım',default:'Düzenli diş taşı temizliği ve polisaj ile ağız sağlığınızı koruyoruz.'},
 {key:'periodontoloji',title:'Diş Eti Tedavileri',default:'Diş eti kanaması ve çekilmesinde erken tanı ile ilerlemeyi durduruyoruz.'},
 {key:'cerrahi',title:'Çene Cerrahisi',default:'Gömülü yirmilik dişler ve cerrahi işlemler için güvenli, planlı yaklaşım uyguluyoruz.'},
 {key:'acil',title:'Acil Diş Hekimliği',default:'Ani diş ağrısı ve travmalarda aynı gün içinde hızlı müdahale imkânı sağlıyoruz.'},
];

/** Şablon paletindeki metin/zemin çiftleri (mini ön render ve ön izlemede kullanılanlar). */
export function templateTextBgPairs(p:SiteTemplatePalette):[string,string][]{
 return [
  [p.ink,p.bg],[p.ink,p.mint],[p.ink,p.alt],[p.muted,p.bg],[p.muted,p.alt],
  ['#FFFFFF',p.deep],['#FFFFFF',p.accent],
 ];
}
