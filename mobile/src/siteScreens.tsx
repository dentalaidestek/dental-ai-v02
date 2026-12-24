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
 // V73: klinik görselleri (maks 10) ve görünürlüğü. Klinik işareti yoksa
 // "Görsellerim" bölümü ve ekleme düğmesi tamamen gizlenir.
 gallery?:string[];
 has_clinic?:boolean;
 // V74: klinik görselleri sitede görünsün mü? Fotoğraflar korunur; yalnızca
 // sitedeki "Klinik Görselleri" bölümü gizlenir/geri gelir (show_blog tarzı).
 show_gallery?:boolean;
}

export type PreviewPost={title:string;excerpt:string;published_at:string|null}

export function Btn({label,onPress,onLongPress,variant='soft',busy,disabled,accessibilityLabel,small,fill}:{label:string;onPress:()=>void;onLongPress?:()=>void;variant?:'primary'|'soft'|'outline'|'danger';busy?:boolean;disabled?:boolean;accessibilityLabel?:string;small?:boolean;fill?:boolean}){
 const styles=variant==='primary'?[s.btn,s.btnPrimary]:variant==='outline'?[s.btn,s.btnOutline]:variant==='danger'?[s.btn,s.btnDanger]:[s.btn];
 const text=variant==='primary'?s.btnPrimaryText:variant==='outline'?s.btnOutlineText:variant==='danger'?s.btnDangerText:s.btnSoftText;
 return <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel||label} disabled={busy||disabled} onPress={onPress} onLongPress={onLongPress} delayLongPress={350} style={[...styles,small?s.btnSmall:null,fill?s.btnFill:null,disabled?{opacity:.55}:null]}>
  {busy?<ActivityIndicator color={variant==='primary'?'#FFFFFF':C.accent}/>:<Text style={small?[text,s.btnSmallText]:text} numberOfLines={small?1:undefined}>{label}</Text>}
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

export function TemplateGallery({templates,services,selected,chosen,onSelectTemplate,onToggleService,onCreate,onBack,creating,error,clinicImages,showClinicImages,onAddClinicImage,onRemoveClinicImage}:{templates:SiteTemplate[];services:ServiceCatalogItem[];selected:SiteTemplate|null;chosen:{[key:string]:boolean};onSelectTemplate:(id:string)=>void;onToggleService:(key:string)=>void;onCreate:()=>void;onBack:()=>void;creating:boolean;error:string;clinicImages:string[];showClinicImages:boolean;onAddClinicImage:()=>void;onRemoveClinicImage:(url:string)=>void}){
 if(selected){
  return <View style={s.card}>
   <Text style={s.title}>{selected.name}</Text>
   <Text style={s.meta}>Hizmetlerinizi seçin; içerik profilinizden otomatik hazırlanır, sonra uygulama içinden düzenlersiniz.</Text>
   <View style={s.serviceGrid}>
    {services.map(svc=><Chip key={svc.key} label={svc.title} active={!!chosen[svc.key]} onPress={()=>onToggleService(svc.key)}/>)}
   </View>
   {/* V73: kliniği olan kullanıcı için kurulum aşamasında fotoğraf seçimi —
       "Görsellerim" şeridinin ilk tohumu; sonra İçerik Düzenle'den yönetilir.
       Klinik işareti yoksa buton ve alan tamamen gizlidir. */}
   {showClinicImages&&clinicImages.length>0&&<View style={s.clinicShotRow}>
    <Text style={s.fieldLabel}>Klinik Görselleriniz</Text>
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.galleryStrip}>
     {clinicImages.map((url,i)=><View key={url+i} style={s.galleryTile}>
      <Image source={{uri:url}} style={s.galleryPhoto} resizeMode="cover"/>
      <View style={s.galleryTileBar}>
       <Text style={s.galleryCount}>{i+1}/{clinicImages.length}</Text>
       <Pressable accessibilityRole="button" accessibilityLabel={`kurulum-görseliyi-kaldır ${i+1}`} onPress={()=>onRemoveClinicImage(url)} style={[s.galleryTileBtn,s.galleryTileBtnDanger]}>
        <Text style={s.galleryTileBtnDangerText}>✕</Text>
       </Pressable>
      </View>
     </View>)}
    </ScrollView>
    <Text style={s.meta}>{clinicImages.length}/10 fotoğraf site kurulunca "Klinik Görselleri" bölümünde görünür; sonra da değiştirebilirsiniz.</Text>
   </View>}
   {!!error&&<Text accessibilityRole="alert" style={s.error}>{error}</Text>}
   {creating
    ?<View style={s.creating}><ActivityIndicator/><Text style={s.meta}>Siteniz hazırlanıyor; profilinizden içerik dolduruluyor…</Text></View>
    :<View style={s.rowBtns}>
      <Btn label="Geri" onPress={onBack} variant="outline"/>
      {showClinicImages&&clinicImages.length<10&&<Btn label="＋ Klinik Fotoğrafı" onPress={onAddClinicImage} variant="outline" accessibilityLabel="klinik-foto-ekle"/>}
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

// V70: görsel satırı — 68'in tek-alan yazımına V69'un "gerçek görsel"
// görünümü. Yüzde düğmeleri KALDIRILDI: boyut, sağ alt köşe tutamacından
// parmakla çekilerek ayarlanır (%20–%100 canlı önizleme, bırakınca @w
// işaretine yazılır). Sağ üstteki ✕ görseli siler; görselin altında hiçbir
// yazı/düğme satırı kalmaz. Sürükleme RN'in doğal View responder sistemiyle
// yapılır (ek bağımlılık yok).
const IMAGE_MIN_PERCENT=20,IMAGE_MAX_PERCENT=100;
export function EditorImageLine({url,alt,initialWidth,imageBaseUrl,onChangeWidth,onRemove}:{url:string;alt:string;initialWidth:number;imageBaseUrl?:string;onChangeWidth:(width:number)=>void;onRemove:()=>void}){
 const imageUri=imageBaseUrl&&url.startsWith('/')?imageBaseUrl+url:url;
 // V70 kök düzeltme: genişlik URL'de değil AYRI prop'ta gelir (@w işareti
 // body satırında durur; %60'lık bir görsel artık gerçekten %60 başlar).
 const [width,setShownWidth]=useState<number>(Math.min(IMAGE_MAX_PERCENT,Math.max(IMAGE_MIN_PERCENT,initialWidth)));
 // Sürüklemeyi %'ye çevirmek için parça (iç) genişliği ve canlı değer.
 const wrapWidthRef=useRef(0),liveWidthRef=useRef(width),dragStartRef=useRef(width),dragStartXRef=useRef(0),draggingRef=useRef(false);
 function beginDrag(e:{nativeEvent:{pageX?:number;touches?:{pageX?:number}[]}}){
  draggingRef.current=true;
  dragStartRef.current=liveWidthRef.current;
  dragStartXRef.current=Number(e.nativeEvent.pageX??e.nativeEvent.touches?.[0]?.pageX)||0;
 }
 function moveDrag(e:{nativeEvent:{pageX?:number;touches?:{pageX?:number}[]}}){
  if(!draggingRef.current||wrapWidthRef.current<=0)return;
  const pageX=Number(e.nativeEvent.pageX??e.nativeEvent.touches?.[0]?.pageX);
  if(!Number.isFinite(pageX))return;
  const delta=Math.round((pageX-dragStartXRef.current)/wrapWidthRef.current*100);
  const next=Math.min(IMAGE_MAX_PERCENT,Math.max(IMAGE_MIN_PERCENT,dragStartRef.current+delta));
  if(next!==liveWidthRef.current){liveWidthRef.current=next;setShownWidth(next)}
 }
 function endDrag(){
  if(!draggingRef.current)return;
  draggingRef.current=false;
  if(liveWidthRef.current!==dragStartRef.current)onChangeWidth(liveWidthRef.current);
 }
 return <View style={s.editorImageWrap} onLayout={e=>{wrapWidthRef.current=Math.max(0,e.nativeEvent.layout.width-16)}} accessibilityLabel="blog-görsel-satırı">
  <View style={[s.editorImageBox,{width:(width+'%') as `${number}%`}]}
   onStartShouldSetResponder={()=>false}
   onMoveShouldSetResponder={()=>false}>
   <Image source={{uri:imageUri}} style={s.editorImage} resizeMode="cover" accessibilityLabel="blog-görseli"/>
   <Pressable accessibilityRole="button" accessibilityLabel="görsel-kaldır" accessibilityHint="Görseli yazıdan siler." onPress={onRemove} style={s.editorImageClose}>
    <Text style={s.editorImageCloseText}>✕</Text>
   </Pressable>
   <View style={s.editorImageHandle} accessibilityLabel="görsel-boyut-tutamacı"
    onStartShouldSetResponder={()=>true}
    onMoveShouldSetResponder={()=>true}
    onResponderGrant={beginDrag}
    onResponderMove={moveDrag}
    onResponderRelease={endDrag}
    onResponderTerminate={endDrag}>
    <Text style={s.editorImageHandleIcon}>◢</Text>
   </View>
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
 // V70: 68'in TEK YAZI ALANI geri döndü. Gövde satırlara bölünür; ardışık
 // metin satırları TEK multiline yazım alanı olarak birleşir (metin parçası),
 // görsel satırları bu alanların ARASINDA gerçek Image olarak görünür.
 // Kullanıcı 68'deki gibi tek alanda akıcı yazar; görsel de artık "jpg
 // yazısı" değil gerçekten görünür ve imlecin olduğu yere eklenir.
 const lines=useMemo(()=>body.split('\n'),[body]);
 const [focusIndex,setFocusIndex]=useState<number|null>(null);
 const IMAGE_LINE=/^!\[([^\]]{0,200})\]\(asset:([A-Za-z0-9._-]{1,120})(?:@w(\d{1,3}))?\)$/;
 const offsetOf=(arr:string[],line:number)=>arr.slice(0,line).reduce((sum,l)=>sum+l.length+1,0);
 // Parçalar satır sırasına göre birleşik tek dizide durur: metin parçası =
 // bir veya daha fazla ardışık metin/boş satır, görsel parçası = tek satır.
 type Piece={kind:'text';start:number;end:number;text:string;offset:number;ordinal:number}|{kind:'image';line:number;alt:string;key:string;width:number};
 const pieces=useMemo<Piece[]>(()=>{
  const items:Piece[]=[];
  let start=-1,ordinal=0;
  const pushText=(from:number,to:number)=>{items.push({kind:'text',start:from,end:to,text:lines.slice(from,to+1).join('\n'),offset:offsetOf(lines,from),ordinal:ordinal++})};
  lines.forEach((line,i)=>{
   const m=IMAGE_LINE.exec(line);
   if(m){
    if(start>=0){pushText(start,i-1);start=-1}
    items.push({kind:'image',line:i,alt:m[1],key:m[2],width:Number(m[3]??100)});
   }else if(start<0)start=i;
  });
  if(start>=0)pushText(start,lines.length-1);
  return items;
 },[lines]);
 const textCount=pieces.reduce((sum,p)=>sum+(p.kind==='text'?1:0),0);
 // Odaklı metin parçasının son bilinen yerel imleci — işaret düğmeleri bunu
 // kullanır. Hiç odak yoksa ilk satır kabul edilir.
 const localSelectionRef=useRef({start:0,end:0});
 function setPieceText(piece:{start:number;end:number},value:string){
  const next=lines.slice();
  next.splice(piece.start,piece.end-piece.start+1,...value.split('\n'));
  onBodyChange(next.join('\n'));
 }
 // İmlecin GLOBAL satırı: odaklı parçada son imleç konumu; odak yoksa 0.
 function cursorLineOf(){
  const piece=pieces.find(p=>p.kind==='text'&&p.ordinal===focusIndex);
  if(!piece||piece.kind!=='text')return 0;
  return piece.start+piece.text.slice(0,localSelectionRef.current.start).split('\n').length-1;
 }
 // longPress sözleşmesi korunur: basılı tutulan işaret düğmesi, odaklı
 // parçanın imleç satırının altına yeni işaretli satır açar.
 function insertLineBelow(marker:string){
  const target=cursorLineOf();
  const next=lines.slice();
  next.splice(target+1,0,marker);
  onBodyChange(next.join('\n'));
 }
 function insertMarker(marker:string){
  // Dokunulan işaret, imlecin (odaklı parçanın son imleci, yoksa ilk satır)
  // bulunduğu satırın başına yazılır; eski işaret temizlenir.
  const target=cursorLineOf();
  const next=lines.slice();
  next[target]=marker+next[target].replace(/^(#{1,3}\s+|[-•*]\s+)/,'');
  onBodyChange(next.join('\n'));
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
   {/* V70: tek alan yazımı — ardışık metin satırları 68'deki gibi TEK geniş
       yazım alanı; görsel satırları arada gerçek görsel olarak görünür.
       Görselin sağ üst ✕'i siler, sağ alt köşesi parmakla çekilerek
       boyutlanır; görselin altında yazı/düğme satırı yoktur. */}
   {pieces.map(piece=>{
    if(piece.kind==='text')return <TextInput
      key={`t${piece.start}`}
      accessibilityLabel={textCount===1?'yazı-metni':`yazı-metni-${piece.ordinal+1}`}
      style={s.bodyInput}
      value={piece.text}
      onChangeText={value=>setPieceText(piece,value)}
      onFocus={()=>setFocusIndex(piece.ordinal)}
      onSelectionChange={({nativeEvent:{selection}})=>{localSelectionRef.current=selection;const global={start:piece.offset+selection.start,end:piece.offset+selection.end};selectionRef.current=global;onBodySelectionChange?.(global)}}
      multiline
      placeholder={piece.start===0?'Yazınızı buraya yazın…\n\nBölüm başlığı için satır başına ## yazın.\nAlt başlık için ### ve madde için - kullanın.':''}
      placeholderTextColor={C.faint}
     />;
    // Görsel satırı: gerçek görsel + ✕ silme + köşeden boyutlandırma (V70).
    const slug=siteSlug||'site';
    return <EditorImageLine key={`i${piece.line}`} url={`/s/${slug}/g/${piece.key}`} alt={piece.alt} initialWidth={piece.width} imageBaseUrl={imageBaseUrl} onChangeWidth={width=>{const next=lines.slice();next[piece.line]=`![${piece.alt}](asset:${piece.key}@w${width})`;onBodyChange(next.join('\n'))}} onRemove={()=>{const next=lines.slice();next.splice(piece.line,1);onBodyChange(next.join('\n'))}}/>;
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
  <Text style={s.markerHint}>Dokununca imlecin satırına uygulanır · BASILI TUTUNCA odaklı satırın altına yeni satır ekler. Görsel imlecin olduğu yere eklenir; sağ üst ✕ siler, sağ alt köşesinden tutup çekerek küçültüp genişletebilirsiniz.</Text>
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
      {/* V70: satır eylem düğmeleri küçültüldü — Sil dahil hepsi TEK satıra sığar. */}
      <Btn label="Düzenle" small fill onPress={()=>onOpen(post.id)} variant="outline" accessibilityLabel={`düzenle-${post.id}`}/>
      {post.status==='PUBLISHED'
       ?<Btn label="Yayından Al" small fill onPress={()=>onSetStatus(post,'geri-al')} variant="outline"/>
       :<Btn label="Yayınla" small fill onPress={()=>onSetStatus(post,'yayinla')} variant="soft" accessibilityLabel={`yazı-yayınla-${post.id}`}/>}
      {post.status==='PUBLISHED'&&onViewOnSite?<Btn label="Sitede Gör" small fill onPress={()=>onViewOnSite(post)} variant="outline" accessibilityLabel={`sitede-gör-${post.id}`}/>:null}
      <Btn label="Sil" small fill onPress={()=>onDelete(post)} variant="danger"/>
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

// V73: "Görsellerim" düzenleme şeridi — sitedeki "Klinik Görselleri" bölümünün
// aynadaki hâli: fotoğraflar yatay kayar; her karonun altında sırala/sil.
// Butonlu kaydırma YOK (kullanıcının açık isteği); parmakla kayar.
export function GalleryStrip({items,busy,onAdd,onRemove,onMove}:{items:string[];busy:boolean;onAdd:()=>void;onRemove:(url:string)=>void;onMove:(url:string,dir:-1|1)=>void}){
 const max=10;
 return <View>
  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.galleryStrip}>
   {items.map((url,i)=><View key={url+i} style={s.galleryTile}>
    <Image source={{uri:url}} style={s.galleryPhoto} resizeMode="cover"/>
    <View style={s.galleryTileBar}>
     <Pressable accessibilityRole="button" accessibilityLabel={`görseli-önce taşı ${i+1}`} disabled={busy||i===0} onPress={()=>onMove(url,-1)} style={s.galleryTileBtn}>
      <Text style={s.galleryTileBtnText}>‹</Text>
     </Pressable>
     <Text style={s.galleryCount}>{i+1}/{items.length}</Text>
     <Pressable accessibilityRole="button" accessibilityLabel={`görseliyi-kaldır ${i+1}`} disabled={busy} onPress={()=>onRemove(url)} style={[s.galleryTileBtn,s.galleryTileBtnDanger]}>
      <Text style={s.galleryTileBtnDangerText}>✕</Text>
     </Pressable>
    </View>
   </View>)}
   {items.length<max&&<Pressable accessibilityRole="button" accessibilityLabel="görsel-ekle" disabled={busy} onPress={onAdd} style={s.galleryAdd}>
    {busy?<ActivityIndicator color={C.accent}/>:<View style={{alignItems:'center'}}>
     <Text style={s.galleryAddIcon}>＋</Text>
     <Text style={s.galleryAddText}>Fotoğraf{'\n'}Ekle</Text>
    </View>}
   </Pressable>}
  </ScrollView>
  <Text style={s.meta}>{items.length}/{max} fotoğraf — sırası site şeridindekiyle aynıdır.</Text>
 </View>;
}

export function ContentEditor({draft,onChange,onSave,saving,saveError,aiAvailable,onAiRefresh,aiBusy,onAddGalleryImage,galleryBusy}:{draft:SiteContentData;onChange:(patch:Partial<SiteContentData>)=>void;onSave:()=>void;saving:boolean;saveError:string;aiAvailable:boolean;onAiRefresh:()=>void;aiBusy:boolean;onAddGalleryImage:()=>void;galleryBusy:boolean}){
 return <View>
  <View style={s.card}>
   <Text style={s.title}>Ana Sayfa</Text>
   <Field label="Ana Başlık" value={draft.hero.title} onChangeText={v=>onChange({hero:{...draft.hero,title:v}})} placeholder="Klinik / hekim adı"/>
   <Field label="Alt Başlık (açılış cümlesi)" value={draft.hero.subtitle} onChangeText={v=>onChange({hero:{...draft.hero,subtitle:v}})} placeholder="Kısa tanıtım cümlesi"/>
   <Field label="Buton Yazısı" value={draft.hero.cta_label} onChangeText={v=>onChange({hero:{...draft.hero,cta_label:v}})} placeholder="Randevu Al"/>
   <Field label="Site Adı" value={draft.site_name} onChangeText={v=>onChange({site_name:v})}/>
  </View>
  {/* V73: yalnız klinik sahibi sitelerde görünür — bayrak yoksa bölüm ve
      ekleme düğmesi hiç render edilmez (kullanıcı isteği: tam gizleme).
      V74: bayrak artık sunucuda ClinicProfile'dan canlı hesaplanır — eski
      siteler ve sonradan açılan kliniklerde de doğru görünür. */}
  {draft.has_clinic&&<View style={s.card}>
   <Text style={s.title}>Görsellerim</Text>
   <Text style={s.meta}>Klinik görselleri sitede "Klinik Görselleri" şeridinde, Instagram tarzı yan yana kayarak görünür. En fazla 10 fotoğraf ekleyebilirsiniz.</Text>
   {/* V74: blog bölümündeki show_blog tarzı anahtarın aynısı — "Siteden
       Kaldır" fotoğrafları SİLMEZ, yalnızca sitedeki bölümü gizler. */}
   <View style={s.rowBtns}>
    {draft.show_gallery!==false
     ?<Btn label="Siteden Kaldır" onPress={()=>onChange({show_gallery:false})} variant="danger" accessibilityLabel="galeri-bölümü-kaldır"/>
     :<Btn label="Geri Ekle" onPress={()=>onChange({show_gallery:true})} variant="primary" accessibilityLabel="galeri-bölümü-geri-ekle"/>}
   </View>
   <Text style={s.meta}>{draft.show_gallery!==false?'Galeri bölümü sitenizde görünür; fotoğraflar aşağıdaki şeritten yönetilir.':'Galeri bölümü sitede gösterilmiyor; fotoğraflarınız korunur ve buradan geri ekleyebilirsiniz.'}</Text>
   <GalleryStrip
    items={draft.gallery||[]}
    busy={galleryBusy}
    onAdd={onAddGalleryImage}
    onRemove={(url)=>onChange({gallery:(draft.gallery||[]).filter(g=>g!==url)})}
    onMove={(url,dir)=>{
     const list=[...(draft.gallery||[])];
     const i=list.indexOf(url);const j=i+dir;
     if(i<0||j<0||j>=list.length)return;
     [list[i],list[j]]=[list[j],list[i]];
     onChange({gallery:list});
    }}
   />
  </View>}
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
 // V70: dar satırlarda küçük düğme — blog listesinde Sil dahil tek satıra sığar.
 btnSmall:{minHeight:34,paddingHorizontal:9,paddingVertical:7,minWidth:0,marginTop:0,borderRadius:9},
 btnSmallText:{fontSize:12},
 btnFill:{flex:1},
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
 blockActions:{flexDirection:'row',flexWrap:'nowrap',gap:6,marginTop:8},
 imageBlock:{gap:8},
 imagePreview:{width:'100%',height:150,borderRadius:10,backgroundColor:C.page},
 pasteFrame:{width:'92%',borderRadius:18,backgroundColor:C.card,padding:16},
 pasteInput:{minHeight:150},
 // V66 yazı odaklı editör
 writeCard:{borderWidth:1,borderColor:C.line,borderRadius:16,backgroundColor:C.card,paddingHorizontal:4,paddingVertical:4},
 bodyInput:{backgroundColor:C.card,borderRadius:12,color:C.ink,fontSize:15.5,lineHeight:24,minHeight:300,paddingHorizontal:12,paddingVertical:12,textAlignVertical:'top'},
 // V70 görsel satırı: gerçek görsel + sağ üst ✕ + sağ alt köşe tutamacı.
 // Görselin altında yazı/düğme satırı YOKTUR.
 editorImageWrap:{paddingHorizontal:8,paddingVertical:10},
 editorImageBox:{alignSelf:'stretch'},
 editorImage:{width:'100%',aspectRatio:1.6,borderRadius:12,backgroundColor:C.page},
 editorImageClose:{position:'absolute',top:6,right:6,width:30,height:30,borderRadius:15,backgroundColor:'rgba(7,27,53,0.72)',alignItems:'center',justifyContent:'center'},
 editorImageCloseText:{color:'#FFFFFF',fontSize:15,fontWeight:'900',lineHeight:18},
 editorImageHandle:{position:'absolute',bottom:6,right:6,width:30,height:30,borderRadius:15,backgroundColor:'rgba(7,27,53,0.72)',alignItems:'center',justifyContent:'center'},
 editorImageHandleIcon:{color:'#FFFFFF',fontSize:13,fontWeight:'900',lineHeight:15},
 markerRow:{flexDirection:'row',flexWrap:'wrap',gap:8,marginTop:10},
 markerHint:{color:C.muted,fontSize:11.5,marginTop:8,lineHeight:16},
 aiRow:{flexDirection:'row',gap:10,marginTop:10,alignItems:'center'},
 coverPreview:{width:'100%',height:170,borderRadius:12,borderWidth:1,borderColor:C.line,marginTop:10},
 // V73: "Görsellerim" şeridi — sitedeki Instagram havası karoya ayna.
 galleryStrip:{flexDirection:'row',gap:10,paddingVertical:4},
 galleryTile:{width:150,borderRadius:12,overflow:'hidden',backgroundColor:C.page,borderWidth:1,borderColor:C.line},
 galleryPhoto:{width:'100%',height:130},
 galleryTileBar:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',padding:4,backgroundColor:C.page},
 galleryTileBtn:{minWidth:34,minHeight:30,alignItems:'center',justifyContent:'center',borderRadius:8,backgroundColor:'#fff'},
 galleryTileBtnText:{color:C.primary,fontSize:18,fontWeight:'900'},
 galleryTileBtnDanger:{backgroundColor:'#FDECEC'},
 galleryTileBtnDangerText:{color:'#B42318',fontSize:14,fontWeight:'900'},
 galleryCount:{color:C.muted,fontSize:10.5,fontWeight:'700'},
 galleryAdd:{width:110,minHeight:150,marginVertical:4,borderRadius:12,borderWidth:1.5,borderColor:C.accent,borderStyle:'dashed',alignItems:'center',justifyContent:'center',backgroundColor:C.page},
 galleryAddIcon:{color:C.accent,fontSize:26,fontWeight:'900'},
 galleryAddText:{color:C.accent,fontSize:11,fontWeight:'700',textAlign:'center',marginTop:4},
 field:{marginTop:10},
 fieldLabel:{color:C.muted,fontWeight:'700',fontSize:12,marginBottom:4},
 clinicShotRow:{marginTop:12},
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
