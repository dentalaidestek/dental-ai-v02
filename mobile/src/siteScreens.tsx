import React,{useMemo,useRef,useState} from 'react';
import {ActivityIndicator,Image,Modal,Pressable,ScrollView,StyleSheet,Text,TextInput,View} from 'react-native';
import {
 BLOCK_LABELS,BLOCK_TYPE_ORDER,SITE_COLORS as C,PostBlock,ServiceCatalogItem,SiteTemplate,
 structurePastedText,seoChecklist,
} from './siteBlocks';

// ---------------------------------------------------------------------------
// Web Sitem sunumsal bileşenleri — saf props, veri katmanı NativeWebSitem'de.
// Renkler siteBlocks.ts'ten: her metin/zemin çifti WCAG AA (≥4.5:1).
// ---------------------------------------------------------------------------

export type SiteContentData={
 site_name:string;
 hero:{title:string;subtitle:string;cta_label:string};
 about_title:string;about_text:string;
 services:{key:string;title:string;description:string}[];
 hours:{days:string;time:string}[];
 contact:{phone:string;email:string;address:string;city:string;district:string};
 social:{instagram:string;whatsapp:string};
 seo:{title:string;description:string};
 // V69: blog bölümü sitede görünsün mü? Yazılar korunur; yalnızca sitedeki
 // bölüm gizlenir/geri gelir. Eski içeriklerde alan yoktur → true kabul edilir.
 show_blog?:boolean;
}

export type PreviewPost={title:string;excerpt:string;published_at:string|null}

export function Btn({label,onPress,onLongPress,variant='soft',busy,disabled,accessibilityLabel}:{label:string;onPress:()=>void;onLongPress?:()=>void;variant?:'primary'|'soft'|'outline'|'danger';busy?:boolean;disabled?:boolean;accessibilityLabel?:string}){
 const styles=variant==='primary'?[s.btn,s.btnPrimary]:variant==='outline'?[s.btn,s.btnOutline]:variant==='danger'?[s.btn,s.btnDanger]:[s.btn];
 const text=variant==='primary'?s.btnPrimaryText:variant==='outline'?s.btnOutlineText:variant==='danger'?s.btnDangerText:s.btnSoftText;
 return <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel||label} disabled={busy||disabled} onPress={onPress} onLongPress={onLongPress} delayLongPress={350} style={[...styles,disabled?{opacity:.55}:null]}>
  {busy?<ActivityIndicator color={variant==='primary'?'#FFFFFF':C.accent}/>:<Text style={text}>{label}</Text>}
 </Pressable>;
}

function Chip({label,active,onPress}:{label:string;active?:boolean;onPress:()=>void}){
 return <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={[s.chip,active?s.chipActive:null]}>
  <Text style={[s.chipText,active?s.chipActiveText:null]}>{label}</Text>
 </Pressable>;
}

// ---------------------------------------------------------------------------
// Şablon galerisi: hazır görünüm kartları + hizmet seçimi + kurulum.
// ---------------------------------------------------------------------------

function TemplateMini({template}:{template:SiteTemplate}){
 // Mini tel kafes: şablonun hero kurgusunu (split/center/personal/boutique)
 // küçük ölçekte de olsa GERÇEKTEN farklı çizer — yalnızca renk değil.
 const p=template.palette,style=template.hero_style;
 const cardBg=style==='boutique'?p.alt:p.bg;
 const cardBorder=style==='boutique'?p.gold:p.line;
 return <View style={s.mini} accessibilityLabel={`şablon-önizleme-${template.id}`}>
  <View style={[s.miniTop,{backgroundColor:p.deep}]}>
   <View style={[s.miniLogo,{backgroundColor:style==='boutique'?p.gold:p.accent}]}/>
   <View style={[s.miniCta,{backgroundColor:style==='boutique'?p.gold:p.accent}]}><View style={[s.miniCtaText,{backgroundColor:'#FFFFFF'}]}/></View>
  </View>
  {style==='center'&&<View style={[s.miniHero,{backgroundColor:p.mint,alignItems:'center',paddingVertical:16}]}>
   <View style={[s.miniLine,{backgroundColor:p.ink,width:'72%'}]}/>
   <View style={[s.miniLine,{backgroundColor:p.muted,width:'52%',marginBottom:0}]}/>
   <View style={[s.miniCenterCta,{backgroundColor:p.accent}]}/>
  </View>}
  {style==='personal'&&<View style={[s.miniHero,{backgroundColor:p.mint,alignItems:'center',paddingVertical:14}]}>
   <View style={[s.miniRound,{backgroundColor:p.deep,borderColor:p.gold}]}/>
   <View style={[s.miniLine,{backgroundColor:p.ink,width:'64%'}]}/>
   <View style={[s.miniOrnament,{backgroundColor:p.gold}]}/>
   <View style={[s.miniLine,{backgroundColor:p.muted,width:'50%',marginBottom:0}]}/>
  </View>}
  {style==='boutique'&&<View style={[s.miniHero,{backgroundColor:p.bg,flexDirection:'row'}]}>
   <View style={[s.miniAvatar,{backgroundColor:p.gold}]}/>
   <View style={{flex:1,marginLeft:10,justifyContent:'center',gap:6}}>
    <View style={[s.miniLine,{backgroundColor:p.ink}]}/>
    <View style={[s.miniLine,{backgroundColor:p.muted,width:'62%',marginBottom:0}]}/>
   </View>
  </View>}
  {style==='split'&&<View style={[s.miniHero,{backgroundColor:p.mint}]}>
   <View style={[s.miniLine,{backgroundColor:p.ink}]}/>
   <View style={[s.miniLine,{backgroundColor:p.muted,width:'62%'}]}/>
  </View>}
  <View style={[s.miniBody,{backgroundColor:p.bg,gap:style==='personal'?4:8}]}>
   <View style={[s.miniCard,{backgroundColor:cardBg,borderColor:cardBorder},style==='personal'?s.miniListRow:null]}/>
   <View style={[s.miniCard,{backgroundColor:cardBg,borderColor:cardBorder},style==='personal'?s.miniListRow:null]}/>
   {style!=='boutique'&&<View style={[s.miniCard,{backgroundColor:cardBg,borderColor:cardBorder},style==='personal'?s.miniListRow:null]}/>}
  </View>
 </View>;
}

export function TemplateGallery({templates,services,selected,chosen,onSelectTemplate,onToggleService,onCreate,onBack,creating,error}:{templates:SiteTemplate[];services:ServiceCatalogItem[];selected:SiteTemplate|null;chosen:{[key:string]:boolean};onSelectTemplate:(id:string)=>void;onToggleService:(key:string)=>void;onCreate:()=>void;onBack:()=>void;creating:boolean;error:string}){
 if(selected){
  return <View style={s.card}>
   <Text style={s.title}>{selected.name}</Text>
   <Text style={s.meta}>Hizmetlerinizi seçin; içerik profilinizden otomatik hazırlanır, sonra uygulama içinden düzenlersiniz.</Text>
   <View style={s.serviceGrid}>
    {services.map(svc=><Chip key={svc.key} label={svc.title} active={!!chosen[svc.key]} onPress={()=>onToggleService(svc.key)}/>)}
   </View>
   {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
   {creating
    ?<View style={s.creating}><ActivityIndicator/><Text style={s.meta}>Siteniz hazırlanıyor; profilinizden içerik dolduruluyor…</Text></View>
    :<View style={s.rowBtns}>
      <Btn label="Geri" onPress={onBack} variant="outline"/>
      <Btn label="Sitemi Oluştur" onPress={onCreate} variant="primary"/>
     </View>}
  </View>;
 }
 return <View>
  <View style={s.card}>
   <Text style={s.title}>Web Sitem</Text>
   <View style={s.titleBar}/>
   <Text style={s.meta}>Hazır bir şablon seçin; telefonunuzdan saniyeler içinde kurulur. Sonrasında içeriği, blog yazılarını ve görselleri buradan düzenler, tek dokunuşla yayınlarsınız.</Text>
  </View>
  {templates.map(t=><View key={t.id} style={s.card}>
   <TemplateMini template={t}/>
   <Text style={s.templateName}>{t.name}</Text>
   <Text style={s.meta}>{t.description}</Text>
   <Btn label="Bu Şablonu Seç" onPress={()=>onSelectTemplate(t.id)} variant="primary" accessibilityLabel={`şablon-seç-${t.id}`}/>
  </View>)}
  {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
 </View>;
}

// ---------------------------------------------------------------------------
// Ön izleme: ekran ortasında açılan site görünümü (taslakken de çalışır).
// ---------------------------------------------------------------------------

export function SitePreviewModal({visible,onClose,template,content,posts,sitePath,published}:{visible:boolean;onClose:()=>void;template:SiteTemplate;content:SiteContentData;posts:PreviewPost[];sitePath:string;published:boolean}){
 const p=template.palette;
 return <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose} accessibilityLabel="site-ön-izleme">
  <View style={s.previewBackdrop}>
   <View style={s.previewFrame}>
    <ScrollView style={s.previewScroll} contentContainerStyle={{paddingBottom:16}}>
     <View style={[s.previewHeader,{backgroundColor:p.deep}]}>
      <Text style={s.previewBrand} numberOfLines={1}>{content.site_name||'Diş Kliniği'}</Text>
      <View style={[s.previewCta,{backgroundColor:p.accent}]}><Text style={s.previewCtaText}>{content.hero.cta_label||'Randevu Al'}</Text></View>
     </View>
     {template.hero_style==='center'
      ?<View style={[s.previewHero,{backgroundColor:p.deep,alignItems:'center'}]}>
        <Text style={[s.previewHeroTitle,{color:'#FFFFFF',textAlign:'center'}]}>{content.hero.title}</Text>
        {!!content.hero.subtitle&&<Text style={[s.previewHeroSub,{color:'rgba(255,255,255,0.82)',textAlign:'center'}]}>{content.hero.subtitle}</Text>}
       </View>
      :template.hero_style==='personal'
      ?<View style={[s.previewHero,{backgroundColor:p.mint,alignItems:'center'}]}>
        <View style={[s.previewMonogram,{backgroundColor:p.deep,borderColor:p.gold}]}><Text style={[s.previewMonogramText,{color:p.gold}]}>{(content.site_name||'D').slice(0,2).toUpperCase()}</Text></View>
        <Text style={[s.previewHeroTitle,{color:p.ink,textAlign:'center'}]}>{content.hero.title}</Text>
        <View style={[s.previewOrnament,{backgroundColor:p.gold}]}/>
        {!!content.hero.subtitle&&<Text style={[s.previewHeroSub,{color:p.muted,textAlign:'center'}]}>{content.hero.subtitle}</Text>}
       </View>
      :template.hero_style==='boutique'
      ?<View style={[s.previewHero,{backgroundColor:p.bg,flexDirection:'row',gap:12}]}>
        <View style={[s.previewBoutiqueVisual,{backgroundColor:p.gold}]}/>
        <View style={{flex:1,justifyContent:'center'}}>
         <Text style={[s.previewHeroTitle,{color:'#FFFFFF'}]}>{content.hero.title}</Text>
         {!!content.hero.subtitle&&<Text style={[s.previewHeroSub,{color:p.muted}]}>{content.hero.subtitle}</Text>}
        </View>
       </View>
      :<View style={[s.previewHero,{backgroundColor:p.mint}]}>
        <Text style={[s.previewHeroTitle,{color:p.ink}]}>{content.hero.title}</Text>
        {!!content.hero.subtitle&&<Text style={[s.previewHeroSub,{color:p.muted}]}>{content.hero.subtitle}</Text>}
       </View>}
     {!!content.about_text&&<View style={[s.previewSection,{backgroundColor:p.bg}]}>
      <Text style={[s.previewSectionTitle,{color:p.ink}]}>{content.about_title||'Hakkımızda'}</Text>
      <Text style={[s.previewBody,{color:p.muted}]}>{content.about_text}</Text>
     </View>}
     {content.services.length>0&&<View style={[s.previewSection,{backgroundColor:p.alt}]}>
      <Text style={[s.previewSectionTitle,{color:p.ink}]}>Hizmetlerimiz</Text>
      {content.services.map(svc=><View key={svc.key} style={[s.previewService,{backgroundColor:p.bg,borderColor:p.line}]}>
       <Text style={[s.previewServiceTitle,{color:p.ink}]}>{svc.title}</Text>
       {!!svc.description&&<Text style={[s.previewBody,{color:p.muted}]}>{svc.description}</Text>}
      </View>)}
     </View>}
     {(content.hours.length>0||content.contact.phone||content.contact.address)&&<View style={[s.previewSection,{backgroundColor:p.bg}]}>
      <Text style={[s.previewSectionTitle,{color:p.ink}]}>Çalışma Saatleri ve İletişim</Text>
      {content.hours.map((h,i)=><Text key={i} style={[s.previewBody,{color:p.muted}]}>{h.days}: {h.time}</Text>)}
      {!!content.contact.phone&&<Text style={[s.previewBody,{color:p.muted}]}>Tel: {content.contact.phone}</Text>}
      {!!content.contact.address&&<Text style={[s.previewBody,{color:p.muted}]}>{content.contact.address}</Text>}
     </View>}
     {posts.length>0&&<View style={[s.previewSection,{backgroundColor:p.alt}]}>
      <Text style={[s.previewSectionTitle,{color:p.ink}]}>Blog</Text>
      {posts.map((post,i)=><View key={i} style={[s.previewService,{backgroundColor:p.bg,borderColor:p.line}]}>
       <Text style={[s.previewServiceTitle,{color:p.ink}]}>{post.title}</Text>
       {!!post.excerpt&&<Text style={[s.previewBody,{color:p.muted}]} numberOfLines={2}>{post.excerpt}</Text>}
      </View>)}
     </View>}
     <View style={[s.previewFooter,{backgroundColor:p.deep}]}>
      <Text style={s.previewFooterText}>Dental AI ile oluşturuldu</Text>
     </View>
    </ScrollView>
    <View style={s.previewCaptionRow}>
     <Text style={s.previewCaption}>{published?sitePath+' — yayında':sitePath+' — yayınlayınca bu adres açılır'}</Text>
     <Btn label="Kapat" onPress={onClose} variant="primary" accessibilityLabel="ön-izleme-kapat"/>
    </View>
   </View>
  </View>
 </Modal>;
}

// ---------------------------------------------------------------------------
// Blok editörü: başlık/alt başlık/metin/madde/görsel blokları + yapıştırma.
// ---------------------------------------------------------------------------

export function BlockEditor({blocks,onChange,onAddImage,imageBusy,imageBaseUrl}:{blocks:PostBlock[];onChange:(blocks:PostBlock[])=>void;onAddImage:()=>void;imageBusy:boolean;imageBaseUrl?:string}){
 // imageBaseUrl: sunucu /s/{slug}/g/... göreli görsel adresini uygulamada mutlak yapar.
 const imageUri=(url:string)=>imageBaseUrl&&url.startsWith('/')?imageBaseUrl+url:url;
 const [pasteOpen,setPasteOpen]=useState(false),[pasteText,setPasteText]=useState('');
 function update(index:number,patch:Partial<PostBlock>){
  const next=blocks.slice();
  next[index]={...blocks[index],...patch} as PostBlock;
  onChange(next);
 }
 function move(index:number,delta:number){
  const target=index+delta;
  if(target<0||target>=blocks.length)return;
  const next=blocks.slice();
  const [row]=next.splice(index,1);
  next.splice(target,0,row);
  onChange(next);
 }
 function remove(index:number){onChange(blocks.filter((_,i)=>i!==index))}
 return <View>
  {blocks.map((block,index)=><View key={index} style={s.blockCard}>
   <View style={s.blockHeadRow}>
    <Text style={s.blockIndex}>{index+1}</Text>
    {block.type!=='bullets'&&block.type!=='image'&&<View style={s.blockTypeRow}>
     {BLOCK_TYPE_ORDER.filter(t=>t!=='image'&&t!=='bullets').map(type=>
      <Chip key={type} label={BLOCK_LABELS[type]} active={block.type===type} onPress={()=>update(index,convertBlock(block,type))}/>)}
    </View>}
    {block.type==='bullets'&&<View style={[s.blockTypeRow,{justifyContent:'flex-start'}]}><Text style={s.blockKindLabel}>MADDE LİSTESİ — her satır bir madde</Text></View>}
    {block.type==='image'&&<View style={[s.blockTypeRow,{justifyContent:'flex-start'}]}><Text style={s.blockKindLabel}>GÖRSEL BLOĞU</Text></View>}
   </View>
   {block.type==='bullets'
    ?<TextInput style={s.blockInput} multiline value={block.items.join('\n')} onChangeText={value=>update(index,{type:'bullets',items:value.split('\n').map(v=>v.replace(/^[-•*]\s*/,'')).filter((v,i,a)=>v.trim()!==''||i===a.length-1)} as Partial<PostBlock>)} placeholder={'Her satıra bir madde'} placeholderTextColor={C.faint}/>
    :block.type==='image'
     ?<View style={s.imageBlock}>
       {!!block.url&&<Image source={{uri:imageUri(block.url)}} style={s.imagePreview} resizeMode="cover" accessibilityLabel="blog-görseli"/>}
       <TextInput style={s.blockInput} value={block.alt||''} onChangeText={value=>update(index,{alt:value} as Partial<PostBlock>)} placeholder="Görseli açıklayan kısa metin (SEO için)" placeholderTextColor={C.faint}/>
      </View>
     :<TextInput style={s.blockInput} multiline value={block.text} onChangeText={value=>update(index,{text:value} as Partial<PostBlock>)} placeholder={block.type==='heading'?'Bölüm başlığı':block.type==='subheading'?'Alt başlık':'Paragraf metni'} placeholderTextColor={C.faint}/>}
   <View style={s.blockActions}>
    <Btn label="↑" onPress={()=>move(index,-1)} variant="outline" accessibilityLabel={`blok-yukarı-${index}`}/>
    <Btn label="↓" onPress={()=>move(index,1)} variant="outline" accessibilityLabel={`blok-aşağı-${index}`}/>
    <Btn label="Sil" onPress={()=>remove(index)} variant="danger" accessibilityLabel={`blok-sil-${index}`}/>
   </View>
  </View>)}
  <View style={s.addRow}>
   <Btn label="+ Metin" onPress={()=>onChange([...blocks,{type:'paragraph',text:''}])} variant="outline"/>
   <Btn label="+ Başlık" onPress={()=>onChange([...blocks,{type:'heading',text:''}])} variant="outline" accessibilityLabel="blok-ekle-başlık"/>
   <Btn label="+ Alt Başlık" onPress={()=>onChange([...blocks,{type:'subheading',text:''}])} variant="outline" accessibilityLabel="blok-ekle-alt-başlık"/>
  </View>
  <View style={s.addRow}>
   <Btn label="+ Madde Listesi" onPress={()=>onChange([...blocks,{type:'bullets',items:['']}])} variant="outline"/>
   <Btn label={imageBusy?'Görsel yükleniyor…':'+ Görsel'} onPress={onAddImage} variant="outline" busy={imageBusy} accessibilityLabel="blok-ekle-görsel"/>
   <Btn label="Yapıştır" onPress={()=>setPasteOpen(true)} variant="soft" accessibilityLabel="yapıştır-aç"/>
  </View>
  <Modal visible={pasteOpen} transparent animationType="fade" onRequestClose={()=>setPasteOpen(false)} accessibilityLabel="yapıştırma-alanı">
   <View style={s.previewBackdrop}>
    <View style={s.pasteFrame}>
     <Text style={s.title}>Metni Yapıştır ve Yapılandır</Text>
     <Text style={s.meta}>Yapıştırdığınız metin otomatik bölümlere ayrılır; kısa satırlar alt başlık olarak işaretlenir. Her bloğun türünü üstteki çiplerle değiştirebilirsiniz.</Text>
     <TextInput style={[s.blockInput,s.pasteInput]} multiline value={pasteText} onChangeText={setPasteText} placeholder="Metni buraya yapıştırın…" placeholderTextColor={C.faint}/>
     <View style={s.rowBtns}>
      <Btn label="Vazgeç" onPress={()=>setPasteOpen(false)} variant="outline"/>
      <Btn label="Bloklara Çevir ve Ekle" onPress={()=>{const structured=structurePastedText(pasteText);if(structured.length)onChange([...blocks,...structured]);setPasteText('');setPasteOpen(false)}} variant="primary" accessibilityLabel="yapıştır-uygula"/>
     </View>
    </View>
   </View>
  </Modal>
 </View>;
}

function convertBlock(block:PostBlock,type:'paragraph'|'heading'|'subheading'):Partial<PostBlock>{
 const source=(block as {text?:string}).text||'';
 return{type,text:source};
}

// V69: görsel satırı — metin alanında "jpg yazısı" yerine GERÇEK görsel.
// Genişlik tutamacı (◤..◢) satır içindeki @w işaretine yazar; görsel o yüzde
// gösterilir. Kaldırma, yazı satırları arasından bu satırı siler.
const IMAGE_WIDTHS=[40,60,80,100];
export function EditorImageLine({url,alt,imageBaseUrl,onChangeWidth,onRemove}:{url:string;alt:string;imageBaseUrl?:string;onChangeWidth:(width:number)=>void;onRemove:()=>void}){
 const imageUri=imageBaseUrl&&url.startsWith('/')?imageBaseUrl+url:url;
 const widthMatch=/@w(\d+)$/.exec(url);
 const [width,setShownWidth]=useState<number>(widthMatch?Number(widthMatch[1]):100);
 function applyWidth(next:number){
  setShownWidth(next);
  onChangeWidth(next);
 }
 return <View style={s.editorImageWrap} accessibilityLabel="blog-görsel-satırı">
  <Image source={{uri:imageUri}} style={[s.editorImage,{width:(width+'%') as `${number}%`}]} resizeMode="cover" accessibilityLabel="blog-görseli"/>
  <View style={s.editorImageTools}>
   {IMAGE_WIDTHS.map(w=><Btn key={w} label={w===100?'Tam':w+'%'} onPress={()=>applyWidth(w)} variant={width===w?'soft':'outline'} accessibilityLabel={`görsel-genişlik-${w}`}/>)}
   <Btn label="✕ Kaldır" onPress={onRemove} variant="danger" accessibilityLabel="görsel-kaldır"/>
  </View>
 </View>;
}

// ---------------------------------------------------------------------------
// V66 yazı odaklı editör: Adım 1 = başlık kutusu + geniş yazı alanı (satır
// işaretleri ## / ### / - ile), düzenli AI taslağı; Adım 2 = SEO ve yayınla.
// Blok düzenleyici hâlâ export edilir; sunum bu basit akışla değişti.
// ---------------------------------------------------------------------------

export function WriteEditor({step,title,body,onTitleChange,onBodyChange,onBodySelectionChange,onAddImage,imageBusy,coverUrl,coverBusy,onPickCover,onRemoveCover,aiTopic,onAiTopicChange,onAiDraft,aiDraftBusy,seoBlocks,onNext,onBack,onSave,onPublish,saving,error,siteSlug,imageBaseUrl}:{step:1|2;title:string;body:string;onTitleChange:(v:string)=>void;onBodyChange:(v:string)=>void;onBodySelectionChange?:(selection:{start:number;end:number})=>void;onAddImage:()=>void;imageBusy:boolean;coverUrl:string;coverBusy:boolean;onPickCover:()=>void;onRemoveCover:()=>void;aiTopic:string;onAiTopicChange:(v:string)=>void;onAiDraft:()=>void;aiDraftBusy:boolean;seoBlocks:PostBlock[];onNext:()=>void;onBack:()=>void;onSave:()=>void;onPublish:()=>void;saving:boolean;error:string;siteSlug?:string;imageBaseUrl?:string}){
 const selectionRef=useRef({start:0,end:0});
 // V69: görseller metin alanında "![...](asset:x)" SATIRLARI olarak durur;
 // yazma deneyimi için alan satır satır render edilir: metin satırları normal
 // TextInput parçaları, görsel satırları gerçek Image + boyut tutamacıdır.
 // Odak/kelime akışı korunur: her parça kendi metnini yönetir, imleç imleci
 // takip eden parçaya yerleşir. Boş satırlar da parça olarak kalır (satır
 // sonu yapısı kaybolmaz). focusIndex=null → hiçbir parça odaklı değil.
 const lines=useMemo(()=>body.split('\n'),[body]);
 const [focusIndex,setFocusIndex]=useState<number|null>(null);
 const IMAGE_LINE=/^!\[([^\]]{0,200})\]\(asset:([A-Za-z0-9._-]{1,120})(?:@w(\d{1,3}))?\)$/;
 // Bir parçanın metni değişince gövdeyi satır satır yeniden kurar.
 function setLine(index:number,value:string){
  const next=lines.slice();
  next[index]=value;
  onBodyChange(next.join('\n'));
 }
 // Enter'a basılınca (submitEditing) o satırın altına yeni boş paragraf satırı
 // eklenir; klavye akmaya devam eder.
 function splitLine(index:number){
  const next=lines.slice();
  next.splice(index+1,0,'');
  onBodyChange(next.join('\n'));
  setFocusIndex(index+1);
 }
 // V69 longPress sözleşmesi: basılı tutulan işaret düğmesi, ODAKLI satırın
 // (yoksa imlecin bulunduğu satırın) altına yeni işaretli satır açar.
 function insertLineBelow(marker:string){
  const cursorLine=selectionRef.current.start>0
   ?body.slice(0,selectionRef.current.start).split('\n').length-1
   :0;
  const target=focusIndex??cursorLine;
  const next=lines.slice();
  next.splice(target+1,0,marker);
  onBodyChange(next.join('\n'));
  setFocusIndex(target+1);
 }
 function insertMarker(marker:string){
  // V69 satır kipinde ODAKLI satırın başına uygulanır; tek alan kipinde
  // imleç (selection) konumundaki satıra uygulanır. Odak yoksa ilk satır.
  const singleLine=lines.length===1&&!IMAGE_LINE.test(lines[0]);
  if(!singleLine){
   const target=focusIndex??(selectionRef.current.start>0?body.slice(0,selectionRef.current.start).split('\n').length-1:0);
   const next=lines.slice();
   next[target]=marker+next[target].replace(/^(#{1,3}\s+|[-•*]\s+)/,'');
   onBodyChange(next.join('\n'));
   return;
  }
  const {start}=selectionRef.current;
  const before=body.slice(0,start),after=body.slice(start);
  const lineStart=before.lastIndexOf('\n')+1;
  const existing=before.slice(lineStart).replace(/^(#{1,3}\s+|[-•*]\s+)/,'');
  onBodyChange(before.slice(0,lineStart)+marker+existing+after);
 }
 if(step===2){
  return <View>
   <View style={s.card}>
    <Text style={s.title}>Kapak Görseli</Text>
    <Text style={s.meta}>Yazı sitede kart hâlinde kapak görseliyle listelenir; yayınlamak için zorunludur.</Text>
    {!!coverUrl&&<Image source={{uri:coverUrl}} style={s.coverPreview} resizeMode="cover"/>}
    <View style={s.markerRow}>
     <Btn label={coverBusy?'Yükleniyor…':coverUrl?'Kapağı Değiştir':'Kapak Görseli Seç'} onPress={onPickCover} variant="outline" busy={coverBusy} accessibilityLabel="kapak-gorsel-sec"/>
     {!!coverUrl&&!coverBusy&&<Btn label="Kapağı Kaldır" onPress={onRemoveCover} variant="danger" accessibilityLabel="kapak-gorsel-kaldir"/>}
    </View>
   </View>
   <View style={s.card}>
    <Text style={s.title}>SEO ve Yayın</Text>
    <Text style={s.meta}>Yazı arama motorlarında nasıl görünsün? Aşağıdaki kontroller tamamsanız yayınlamaya hazırsınız.</Text>
    <SeoChecklistInline title={title} blocks={seoBlocks}/>
   </View>
   {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
   {/* V68 düğme düzeni: geri dönüş ve taslak üstte; birincil yayınlama
       düğmesi kendi tam geniş satırında en altta. */}
   <View style={s.rowBtns}>
    <Btn label="← Yazıya Dön" onPress={onBack} variant="outline" accessibilityLabel="yazı-geri-don"/>
    <Btn label={saving?'Kaydediliyor…':'Taslak Olarak Kaydet'} onPress={onSave} busy={saving} variant="outline" accessibilityLabel="yazı-kaydet"/>
   </View>
   <Btn label={saving?'…':'Kaydet ve Yayınla'} onPress={onPublish} busy={saving||coverBusy} disabled={!coverUrl} variant="primary" accessibilityLabel="yazı-kaydet-yayınla"/>
   <Text style={s.markerHint}>Taslak yazıyı saklar; “Kaydet ve Yayınla” yazıyı aynı anda sitede yayınlar.</Text>
   {!coverUrl&&<Text style={s.meta}>“Kaydet ve Yayınla” için önce bir kapak görseli seçin.</Text>}
  </View>;
 }
 // V68 Adım 1 doğrulaması: boş/kısa taslakla SEO ve yayın adımına geçilmez.
 const titleOk=title.trim().length>0;
 const bodyOk=body.trim().length>=100;
 const canNext=titleOk&&bodyOk;
 return <View>
  <View style={s.card}>
   <Text style={s.fieldLabelSmall}>YAZI BAŞLIĞI</Text>
   <TextInput accessibilityLabel="yazı-başlığı" style={s.titleInput} value={title} onChangeText={onTitleChange} placeholder="örn. Diş Eti Kanaması Ne Zaman Tehlikeli?" placeholderTextColor={C.faint} maxLength={160}/>
  </View>
  <View style={s.writeCard}>
   {/* V69: satır satır düzenleme — görsel satırları gerçek görsel olarak
       görünür ve köşe tutamacından genişlikleri ayarlanabilir; metin satırları
       normal yazım alanı gibi davranır. Alan hiç satır içermiyorsa tek boş
       parça tek TextInput gibi çalışır. */}
   {lines.length===1&&!IMAGE_LINE.test(lines[0])
    ?<TextInput
      accessibilityLabel="yazı-metni"
      style={s.bodyInput}
      value={body}
      onChangeText={onBodyChange}
      onSelectionChange={({nativeEvent:{selection}})=>{selectionRef.current=selection;onBodySelectionChange?.(selection)}}
      multiline
      placeholder={'Yazınızı buraya yazın…\n\nBölüm başlığı için satır başına ## yazın.\nAlt başlık için ### ve madde için - kullanın.'}
      placeholderTextColor={C.faint}
     />
    :lines.map((line,index)=>{
      const match=IMAGE_LINE.exec(line);
      if(!match)return <TextInput
        key={index}
        accessibilityLabel={`yazı-satır-${index+1}`}
        style={s.lineInput}
        value={line}
        onChangeText={value=>setLine(index,value)}
        onFocus={()=>setFocusIndex(index)}
        onSelectionChange={({nativeEvent:{selection}})=>{selectionRef.current={start:selection.start+lines.slice(0,index).join('\n').length+(index>0?1:0),end:selection.end+lines.slice(0,index).join('\n').length+(index>0?1:0)};onBodySelectionChange?.(selectionRef.current)}}
        onSubmitEditing={({nativeEvent:{text}})=>{if(text.trim()==='')splitLine(index)}}
        blurOnSubmit={false}
        placeholder={index===0?'Yazınızı buraya yazın… Bölüm başlığı için ## yazın':''}
        placeholderTextColor={C.faint}
        multiline={false}
       />;
      // Görsel satırı: gerçek görsel + genişlik tutamacı (V69 boyutlandırma).
      const slug=siteSlug||'site';
      return <EditorImageLine key={index} url={`/s/${slug}/g/${match[2]}`} alt={match[1]} imageBaseUrl={imageBaseUrl} onChangeWidth={width=>setLine(index,`![${match[1]}](asset:${match[2]}@w${width})`)} onRemove={()=>{const next=lines.slice();next.splice(index,1);onBodyChange(next.join('\n'))}}/>;
     })}
  </View>
  <View style={s.markerRow}>
   {/* V69: işaret düğmeleri iki kip — dokunma imlecin/odaklı satırın başına
       işareti YAZAR; BASILI TUTUNCA (longPress) o satırın ALTINA yeni işaretli
       satır ekler. Böylece araya ekleme için en alta kaymak gerekmez. */}
   <Btn label="Metin" onPress={()=>insertMarker('')} onLongPress={()=>insertLineBelow('')} variant="outline" accessibilityLabel="yazı-metin-isareti"/>
   <Btn label="## Başlık" onPress={()=>insertMarker('## ')} onLongPress={()=>insertLineBelow('## ')} variant="outline" accessibilityLabel="yazı-başlık-isareti"/>
   <Btn label="### Alt Başlık" onPress={()=>insertMarker('### ')} onLongPress={()=>insertLineBelow('### ')} variant="outline" accessibilityLabel="yazı-alt-baslik-isareti"/>
   <Btn label="- Madde" onPress={()=>insertMarker('- ')} onLongPress={()=>insertLineBelow('- ')} variant="outline" accessibilityLabel="yazı-madde-isareti"/>
   <Btn label={imageBusy?'Görsel yükleniyor…':'+ Görsel'} onPress={onAddImage} onLongPress={onAddImage} variant="outline" busy={imageBusy} accessibilityLabel="yazı-gorsel-ekle"/>
  </View>
  <Text style={s.markerHint}>Dokununca imlecin satırına uygulanır · BASILI TUTUNCA odaklı satırın altına yeni satır ekler. Görsel de imlecin olduğu yere eklenir.</Text>
  <View style={s.card}>
   <Text style={s.title}>AI Taslağı</Text>
   <Text style={s.meta}>Konuyu yazın; taslak yazı alanına eklenir, dilediğiniz gibi düzenlersiniz.</Text>
   <View style={s.aiRow}>
    <TextInput accessibilityLabel="ai-konu" style={[s.titleInput,{marginTop:0,flex:1,minHeight:46}]} value={aiTopic} onChangeText={onAiTopicChange} placeholder="örn. diş eti kanaması ne zaman tehlikeli" placeholderTextColor={C.faint}/>
    <Btn label={aiDraftBusy?'Üretiliyor…':'Üret'} onPress={onAiDraft} busy={aiDraftBusy} accessibilityLabel="ai-taslak-üret"/>
   </View>
  </View>
  {/* V69: kapak görseli Adım 1'de de görünür — paylaşmadan önce yazının sitede
      nasıl duracağı (kart + kapak) buradan görülür; değiştirme Adım 2'de. */}
  {!!coverUrl&&<View style={s.card}>
   <Text style={s.title}>Kapak Önizlemesi</Text>
   <Text style={s.meta}>Yazı sitede bu kapakla listelenecek.</Text>
   <Image source={{uri:coverUrl}} style={s.coverPreview} resizeMode="cover" accessibilityLabel="kapak-önizleme"/>
  </View>}
  {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
  <Btn label="Devam: SEO ve Yayınla →" onPress={onNext} disabled={!canNext} variant="primary" accessibilityLabel="yazı-devam"/>
  {!canNext&&<Text style={s.meta}>Devam etmek için bir başlık ve en az 100 karakterlik yazı yazın.</Text>}
 </View>;
}

function SeoChecklistInline({title,blocks}:{title:string;blocks:PostBlock[]}){
 const items=seoChecklist(title,blocks);
 return <View style={{marginTop:6}}>
  {items.map((item,i)=><View key={i} style={s.checkRow}>
   <Text style={item.ok?s.checkOk:s.checkWarn}>{item.ok?'✓':'!'}</Text>
   <Text style={s.checkLabel}>{item.label}{!item.ok&&!!item.hint?` — ${item.hint}`:''}</Text>
  </View>)}
 </View>;
}

export function SeoChecklist({title,blocks}:{title:string;blocks:PostBlock[]}){
 const items=seoChecklist(title,blocks);
 return <View style={s.card}>
  <Text style={s.title}>Yazarken SEO Kontrolü</Text>
  {items.map((item,i)=><View key={i} style={s.checkRow}>
   <Text style={item.ok?s.checkOk:s.checkWarn}>{item.ok?'✓':'!'}</Text>
   <Text style={s.checkLabel}>{item.label}{!item.ok&&!!item.hint?` — ${item.hint}`:''}</Text>
  </View>)}
 </View>;
}

// ---------------------------------------------------------------------------
// Blog listesi ve içerik editörü.
// ---------------------------------------------------------------------------

export type BlogPostRow={id:number;slug:string;title:string;excerpt:string;status:string;updated_at:string|null;ai_generated:boolean}

export function BlogListView({posts,onOpen,onNew,onSetStatus,onDelete,onViewOnSite,busyId}:{posts:BlogPostRow[];onOpen:(id:number)=>void;onNew:()=>void;onSetStatus:(post:BlogPostRow,action:'yayinla'|'geri-al')=>void;onDelete:(post:BlogPostRow)=>void;onViewOnSite?:(post:BlogPostRow)=>void;busyId:number|null}){
 return <View>
  <View style={s.appHead}>
   <Text style={s.title}>Blog Yazıları</Text>
   <Btn label="+ Yeni Yazı" onPress={onNew} variant="primary" accessibilityLabel="yeni-yazı"/>
  </View>
  {posts.length===0&&<View style={s.card}><Text style={s.meta}>Henüz yazı yok. "Yeni Yazı" ile başlayın; dilerseniz AI taslağı isteyin, görsel ekleyin, başlıkları işaretleyin.</Text></View>}
  {posts.map(post=><View key={post.id} style={s.card}>
   <Pressable accessibilityRole="button" accessibilityLabel={`yazı-aç-${post.id}`} onPress={()=>onOpen(post.id)}>
    <View style={s.appHead}>
     <Text style={s.rowName} numberOfLines={2}>{post.title}</Text>
     <View style={post.status==='PUBLISHED'?s.badgeOk:s.badgeWarn}>
      <Text style={post.status==='PUBLISHED'?s.badgeOkText:s.badgeWarnText}>{post.status==='PUBLISHED'?'Yayında':'Taslak'}</Text>
     </View>
    </View>
    {!!post.excerpt&&<Text style={s.rowMeta} numberOfLines={2}>{post.excerpt}</Text>}
    <Text style={s.rowDate}>{post.updated_at?new Date(post.updated_at).toLocaleString('tr-TR'):'—'}{post.ai_generated?' · AI taslağı':''}</Text>
   </Pressable>
   {busyId===post.id
    ?<ActivityIndicator style={{marginTop:8}}/>
    :<View style={s.blockActions}>
      <Btn label="Düzenle" onPress={()=>onOpen(post.id)} variant="outline" accessibilityLabel={`düzenle-${post.id}`}/>
      {post.status==='PUBLISHED'
       ?<Btn label="Yayından Al" onPress={()=>onSetStatus(post,'geri-al')} variant="outline"/>
       :<Btn label="Yayınla" onPress={()=>onSetStatus(post,'yayinla')} variant="soft" accessibilityLabel={`yazı-yayınla-${post.id}`}/>}
      {post.status==='PUBLISHED'&&onViewOnSite?<Btn label="Sitede Gör" onPress={()=>onViewOnSite(post)} variant="outline" accessibilityLabel={`sitede-gör-${post.id}`}/>:null}
      <Btn label="Sil" onPress={()=>onDelete(post)} variant="danger"/>
     </View>}
  </View>)}
 </View>;
}

function Field({label,value,onChangeText,multiline,placeholder}:{label:string;value:string;onChangeText:(v:string)=>void;multiline?:boolean;placeholder?:string}){
 return <View style={s.field}>
  <Text style={s.fieldLabel}>{label}</Text>
  <TextInput style={[s.blockInput,multiline?s.fieldMultiline:null]} value={value} onChangeText={onChangeText} multiline={multiline} placeholder={placeholder} placeholderTextColor={C.faint}/>
 </View>;
}

export function ContentEditor({draft,onChange,onSave,saving,saveError,aiAvailable,onAiRefresh,aiBusy}:{draft:SiteContentData;onChange:(patch:Partial<SiteContentData>)=>void;onSave:()=>void;saving:boolean;saveError:string;aiAvailable:boolean;onAiRefresh:()=>void;aiBusy:boolean}){
 return <View>
  <View style={s.card}>
   <Text style={s.title}>Ana Sayfa</Text>
   <Field label="Ana Başlık" value={draft.hero.title} onChangeText={v=>onChange({hero:{...draft.hero,title:v}})} placeholder="Klinik / hekim adı"/>
   <Field label="Alt Başlık (açılış cümlesi)" value={draft.hero.subtitle} onChangeText={v=>onChange({hero:{...draft.hero,subtitle:v}})} placeholder="Kısa tanıtım cümlesi"/>
   <Field label="Buton Yazısı" value={draft.hero.cta_label} onChangeText={v=>onChange({hero:{...draft.hero,cta_label:v}})} placeholder="Randevu Al"/>
   <Field label="Site Adı" value={draft.site_name} onChangeText={v=>onChange({site_name:v})}/>
  </View>
  <View style={s.card}>
   <Text style={s.title}>Hakkımızda</Text>
   <Field label="Bölüm Başlığı" value={draft.about_title} onChangeText={v=>onChange({about_title:v})} placeholder="Hakkımızda"/>
   <Field label="Metin" value={draft.about_text} onChangeText={v=>onChange({about_text:v})} multiline placeholder="Kliniğinizi anlatın"/>
  </View>
  <View style={s.card}>
   <Text style={s.title}>Hizmetler</Text>
   {draft.services.map((svc,i)=><View key={svc.key+i} style={s.serviceRow}>
    <Text style={s.rowName}>{svc.title}</Text>
    <TextInput style={s.blockInput} value={svc.description} onChangeText={v=>{const services=draft.services.slice();services[i]={...svc,description:v};onChange({services})}} multiline placeholder="Hizmet açıklaması"/>
    <Btn label="Hizmeti Kaldır" onPress={()=>onChange({services:draft.services.filter((_,j)=>j!==i)})} variant="danger"/>
   </View>)}
  </View>
  {/* V69: Blog bölümünü sitede gösterme anahtarı. Yazılar silinmez; bölüm
      yalnızca siteden kalkar, "Geri Ekle" ile aynı yerden geri gelir. */}
  <View style={s.card}>
   <Text style={s.title}>Blog Bölümü</Text>
   <Text style={s.meta}>{draft.show_blog!==false?'Blog bölümü sitenizde görünür; yazılarınız "Blog Yazıları" ekranından yönetilir.':'Blog bölümü sitede gösterilmiyor; yazılarınız korunur ve buradan geri ekleyebilirsiniz.'}</Text>
   <View style={s.rowBtns}>
    {draft.show_blog!==false
     ?<Btn label="Siteden Kaldır" onPress={()=>onChange({show_blog:false})} variant="danger" accessibilityLabel="blog-bölümü-kaldır"/>
     :<Btn label="Geri Ekle" onPress={()=>onChange({show_blog:true})} variant="primary" accessibilityLabel="blog-bölümü-geri-ekle"/>}
   </View>
  </View>
  <View style={s.card}>
   <Text style={s.title}>Çalışma Saatleri</Text>
   {draft.hours.map((row,i)=><View key={i} style={s.hoursRow}>
    <TextInput style={[s.blockInput,{flex:1}]} value={row.days} onChangeText={v=>{const hours=draft.hours.slice();hours[i]={...row,days:v};onChange({hours})}} placeholder="Günler"/>
    <TextInput style={[s.blockInput,{flex:1}]} value={row.time} onChangeText={v=>{const hours=draft.hours.slice();hours[i]={...row,time:v};onChange({hours})}} placeholder="09:00 – 18:00"/>
    <Btn label="✕" onPress={()=>onChange({hours:draft.hours.filter((_,j)=>j!==i)})} variant="outline" accessibilityLabel={`saat-sil-${i}`}/>
   </View>)}
   <Btn label="+ Saat Satırı Ekle" onPress={()=>onChange({hours:[...draft.hours,{days:'',time:''}]})} variant="outline"/>
  </View>
  <View style={s.card}>
   <Text style={s.title}>İletişim</Text>
   <Field label="Telefon" value={draft.contact.phone} onChangeText={v=>onChange({contact:{...draft.contact,phone:v}})} placeholder="0xxx xxx xx xx"/>
   <Field label="E-posta" value={draft.contact.email} onChangeText={v=>onChange({contact:{...draft.contact,email:v}})}/>
   <Field label="Adres" value={draft.contact.address} onChangeText={v=>onChange({contact:{...draft.contact,address:v}})} multiline/>
   <Field label="Şehir" value={draft.contact.city} onChangeText={v=>onChange({contact:{...draft.contact,city:v}})}/>
   <Field label="İlçe" value={draft.contact.district} onChangeText={v=>onChange({contact:{...draft.contact,district:v}})}/>
   <Field label="Instagram kullanıcı adı" value={draft.social.instagram} onChangeText={v=>onChange({social:{...draft.social,instagram:v}})}/>
   <Field label="WhatsApp numarası" value={draft.social.whatsapp} onChangeText={v=>onChange({social:{...draft.social,whatsapp:v}})}/>
  </View>
  <View style={s.card}>
   <Text style={s.title}>SEO</Text>
   <Field label="Arama sonucu başlığı" value={draft.seo.title} onChangeText={v=>onChange({seo:{...draft.seo,title:v}})}/>
   <Field label="Arama sonucu açıklaması" value={draft.seo.description} onChangeText={v=>onChange({seo:{...draft.seo,description:v}})} multiline/>
   {aiAvailable&&<View style={{marginTop:8}}><Btn label={aiBusy?'AI yazıyor…':'AI ile Metinleri Tazele'} onPress={onAiRefresh} variant="soft" busy={aiBusy} accessibilityLabel="ai-metin-tazele"/></View>}
  </View>
  {!!saveError&&<Text accessibilityRole="alert" style={s.error}>{saveError}</Text>}
  <Btn label={saving?'Kaydediliyor…':'Değişiklikleri Kaydet'} onPress={onSave} variant="primary" busy={saving} accessibilityLabel="içerik-kaydet"/>
 </View>;
}

const s=StyleSheet.create({
 page:{flex:1,backgroundColor:C.page},
 card:{padding:16,borderWidth:1,borderColor:C.line,borderRadius:16,backgroundColor:C.card,marginBottom:14},
 title:{fontSize:17,fontWeight:'800',color:C.ink},
 titleBar:{width:26,height:3,borderRadius:2,backgroundColor:C.accent,marginTop:4},
 meta:{color:C.muted,lineHeight:22,marginTop:8},
 templateName:{fontSize:16,fontWeight:'800',color:C.ink,marginTop:12},
 rowBtns:{flexDirection:'row',gap:10,marginTop:12},
 addRow:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:10},
 serviceGrid:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:12},
 creating:{flexDirection:'row',alignItems:'center',gap:10,marginTop:14},
 btn:{padding:11,minHeight:42,borderRadius:11,backgroundColor:C.accentSoft,alignItems:'center',justifyContent:'center',marginTop:8,minWidth:88},
 btnPrimary:{backgroundColor:C.primary},
 btnOutline:{backgroundColor:C.card,borderWidth:1,borderColor:C.accentText},
 btnDanger:{backgroundColor:C.dangerSoft},
 btnPrimaryText:{color:C.primaryText,fontWeight:'800',textAlign:'center'},
 btnSoftText:{color:C.accentText,fontWeight:'800',textAlign:'center',fontSize:13},
 btnOutlineText:{color:C.accentText,fontWeight:'800',textAlign:'center',fontSize:13},
 btnDangerText:{color:C.danger,fontWeight:'800',textAlign:'center',fontSize:13},
 chip:{borderRadius:999,backgroundColor:C.badge,paddingHorizontal:12,paddingVertical:7,borderWidth:1,borderColor:C.line},
 chipActive:{backgroundColor:C.accentSoft,borderColor:C.accentText},
 chipText:{color:C.badgeText,fontWeight:'800',fontSize:12},
 chipActiveText:{color:C.accentText},
 error:{color:C.danger,lineHeight:22,paddingVertical:10},
 // Mini şablon kartı
 mini:{borderRadius:14,overflow:'hidden',borderWidth:1,borderColor:C.line},
 miniTop:{height:34,flexDirection:'row',alignItems:'center',justifyContent:'space-between',paddingHorizontal:10},
 miniLogo:{width:18,height:18,borderRadius:6},
 miniCta:{borderRadius:999,paddingHorizontal:10,paddingVertical:4},
 miniCtaText:{height:5,width:26,borderRadius:3,opacity:.9},
 miniHero:{padding:14},
 miniLine:{height:8,borderRadius:4,width:'84%',marginBottom:6},
 miniCenterCta:{width:64,height:8,borderRadius:999,marginTop:8},
 miniRound:{width:34,height:34,borderRadius:17,borderWidth:2,marginBottom:8},
 miniOrnament:{width:44,height:2,borderRadius:1,marginBottom:8},
 miniAvatar:{width:46,height:52,borderRadius:4},
 miniBody:{flexDirection:'row',gap:8,padding:12},
 miniCard:{flex:1,height:44,borderRadius:10,borderWidth:1},
 miniListRow:{height:14,borderRadius:7,borderBottomWidth:1},
 // Ön izleme modalı
 previewBackdrop:{flex:1,backgroundColor:'rgba(7,27,53,0.66)',alignItems:'center',justifyContent:'center',padding:18},
 previewFrame:{width:'94%',maxHeight:'86%',borderRadius:22,backgroundColor:C.card,overflow:'hidden'},
 previewScroll:{maxHeight:'72%'},
 previewHeader:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',padding:14},
 previewBrand:{color:'#FFFFFF',fontWeight:'800',fontSize:15,flex:1,marginRight:8},
 previewCta:{borderRadius:999,paddingVertical:8,paddingHorizontal:14},
 previewCtaText:{color:'#FFFFFF',fontWeight:'800',fontSize:12},
 previewHero:{padding:18},
 previewHeroTitle:{fontSize:19,fontWeight:'800',lineHeight:26},
 previewHeroSub:{fontSize:13,lineHeight:19,marginTop:6},
 previewMonogram:{width:56,height:56,borderRadius:28,borderWidth:3,alignItems:'center',justifyContent:'center',marginBottom:10},
 previewMonogramText:{fontWeight:'900',fontSize:18},
 previewOrnament:{width:56,height:2,borderRadius:1,marginTop:8},
 previewBoutiqueVisual:{width:52,height:76,borderRadius:4},
 previewSection:{padding:18},
 previewSectionTitle:{fontSize:16,fontWeight:'800',marginBottom:8},
 previewBody:{fontSize:12.5,lineHeight:19},
 previewService:{borderWidth:1,borderRadius:12,padding:12,marginBottom:8},
 previewServiceTitle:{fontSize:13.5,fontWeight:'800',marginBottom:4},
 previewFooter:{padding:14,alignItems:'center'},
 previewFooterText:{color:'#FFFFFF',fontSize:11,opacity:.92},
 previewCaptionRow:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:10,padding:12,borderTopWidth:1,borderColor:C.line},
 previewCaption:{flex:1,color:C.muted,fontSize:12,lineHeight:17},
 // Blok editörü
 blockCard:{padding:12,borderWidth:1,borderColor:C.line,borderRadius:14,backgroundColor:C.card,marginBottom:10},
 blockHeadRow:{flexDirection:'row',alignItems:'center',gap:8,marginBottom:8},
 blockIndex:{color:C.faint,fontWeight:'800',fontSize:12},
 blockKindLabel:{color:C.muted,fontWeight:'800',fontSize:11,letterSpacing:.4},
 blockTypeRow:{flexDirection:'row',flexWrap:'wrap',gap:6,flex:1},
 blockInput:{backgroundColor:C.page,borderWidth:1,borderColor:C.line,borderRadius:10,paddingHorizontal:12,paddingVertical:8,color:C.ink,fontSize:14,minHeight:44,textAlignVertical:'top'},
 blockActions:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:8},
 imageBlock:{gap:8},
 imagePreview:{width:'100%',height:150,borderRadius:10,backgroundColor:C.page},
 pasteFrame:{width:'92%',borderRadius:18,backgroundColor:C.card,padding:16},
 pasteInput:{minHeight:150},
 // V66 yazı odaklı editör
 writeCard:{borderWidth:1,borderColor:C.line,borderRadius:16,backgroundColor:C.card,paddingHorizontal:4,paddingVertical:4},
 bodyInput:{backgroundColor:C.card,borderRadius:12,color:C.ink,fontSize:15.5,lineHeight:24,minHeight:300,paddingHorizontal:12,paddingVertical:12,textAlignVertical:'top'},
 // V69 satır satır yazma alanı: metin satırı parçaları — aralarındaki 1px
 // çizgi tüm metin akışını tek alan gibi gösterir; minHeight satır yüksekliği.
 lineInput:{backgroundColor:C.card,borderBottomWidth:StyleSheet.hairlineWidth,borderBottomColor:C.line,color:C.ink,fontSize:15.5,lineHeight:24,minHeight:44,paddingHorizontal:12,paddingVertical:10,textAlignVertical:'center'},
 editorImageWrap:{paddingHorizontal:8,paddingVertical:10,borderBottomWidth:StyleSheet.hairlineWidth,borderBottomColor:C.line,alignItems:'center'},
 editorImage:{height:170,borderRadius:12,backgroundColor:C.page},
 editorImageTools:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:8,alignItems:'center',justifyContent:'center'},
 markerRow:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:10},
 markerHint:{color:C.muted,fontSize:11.5,marginTop:8,lineHeight:16},
 aiRow:{flexDirection:'row',gap:10,marginTop:10,alignItems:'center'},
 coverPreview:{width:'100%',height:170,borderRadius:12,borderWidth:1,borderColor:C.line,marginTop:10},
 field:{marginTop:10},
 fieldLabel:{color:C.muted,fontWeight:'700',fontSize:12,marginBottom:4},
 fieldLabelSmall:{color:C.muted,fontWeight:'800',fontSize:11},
 titleInput:{backgroundColor:C.page,borderWidth:1,borderColor:C.line,borderRadius:10,paddingHorizontal:12,paddingVertical:10,color:C.ink,fontSize:15,minHeight:46,marginTop:8},
 fieldMultiline:{minHeight:90},
 serviceRow:{marginTop:10,gap:8},
 hoursRow:{flexDirection:'row',gap:8,alignItems:'center',marginTop:8},
 // Blog listesi
 appHead:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:10,marginBottom:8},
 rowName:{fontSize:15,fontWeight:'800',color:C.ink,flex:1},
 rowMeta:{color:C.muted,fontSize:13,lineHeight:19,marginTop:3},
 rowDate:{color:C.faint,fontSize:12,marginTop:3},
 badgeOk:{borderRadius:999,backgroundColor:C.okSoft,paddingHorizontal:11,paddingVertical:4},
 badgeOkText:{color:C.ok,fontWeight:'800',fontSize:12},
 badgeWarn:{borderRadius:999,backgroundColor:C.warnSoft,paddingHorizontal:11,paddingVertical:4},
 badgeWarnText:{color:C.warn,fontWeight:'800',fontSize:12},
 checkRow:{flexDirection:'row',gap:8,marginTop:8,alignItems:'flex-start'},
 checkOk:{color:C.ok,fontWeight:'900',fontSize:14},
 checkWarn:{color:C.warn,fontWeight:'900',fontSize:14},
 checkLabel:{color:C.muted,fontSize:13,lineHeight:19,flex:1},
});
