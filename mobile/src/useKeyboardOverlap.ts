import {useCallback,useEffect,useRef,useState} from 'react';
import {Keyboard,Platform,View} from 'react-native';

// V99 — klavye örtüşmesi GERÇEK kök nedenin kapanışı.
//
// V98 NEDEN BAŞARISIZ OLDU (kullanıcı SS 27.12 10:07 — 'Dental AI Yöneticisi'
// sohbeti, klavye 'Mesaj yaz' satırının alt yarısını kesiyor; piksel
// ölçümü: input pill'inin üst kenarı y=1630, klavye üst kenarı y=1706,
// satırın gerçek alt kenarı klavyenin ~160px ALTINDA):
//
//   overlap = rootHeight (onLayout) − kb.screenY (keyboardDidShow)
//
// bu formül İKİ FARKLI koordinat uzayını karıştırıyordu:
//  * rootHeight: SafeAreaView (edges:["top",...]) İÇİNDEKI bir View'dan
//    ölçülüyor → yükseklik STATUS BAR kadarki eksik (örn. 2712−126=2586).
//  * kb.screenY: MUTLAK pencere koordinatı (klavye gerçekte 1706'da).
//  * sonuç: örtüşme tam status-bar yüksekliği kadar EKSİK (örn. 880 yerine
//    1006) → composer itmesi yetersiz → satırın alt kısmı klavyenin altında.
//
// V99 ÇÖZÜMÜ — ölçümü TEK koordinat uzayına indir: kök görünümün ALT
// kenarını measureInWindow ile MUTLAK pencere konumunda ölç:
//   overlap = (kökAltKenarı_mutlak) − kb.screenY
//  * Android 15 edge-to-edge (pencere küçülmez): kök alt kenarı = ekran
//    dibi → overlap = tam klavye yüksekliği (Instagram/WhatsApp görünümü).
//  * adjustResize (pencere küçüldü): kök alt kenarı zaten klavyenin üstünde
//    → overlap ≈ 0 → çift itme (V93 'yukarı fıplıyor') imkansız.
//  * SafeAreaView üst payı, Stack üst barı, Modal konumu — hepsi mutlak
//    ölçümle otomatik telafi edilir; koordinat uzayı karışması KAPALI.
//
// Ek kanıt: kullanıcının BEĞENDİĞİ yorum sayfası (SS 10:12 — 'yorum yazma
// kısmında ne güzel üstünde kalıyor') Modal içinde kbHeight + bottomInset
// formülüyle itiyor; V99 aynı nefes payını (overlap + nav bottom inset)
// sohbet composer'larına da verir (SS 10:12'deki ~38px boşluk).
//
// Yeniden ölçüm: adjustResize bazı cihazlarda pencereyi olaydan SONRA
// oturtur (V83 yorum sayfası kanıtı) — klavye açılınca 160ms sonra ikinci
// ölçüm son değeri düzeltir. iOS'ta kanca uyur (ekranlar KAV 'padding'
// ile iter). Test harness'lerinde Keyboard event tetiklenmezse overlap 0 /
// open false kalır (sözleşmeler bozulmaz).
export type KeyboardOverlapState={
  overlap:number;
  open:boolean;
  rootRef:(instance:View|null)=>void;
};

export function useKeyboardOverlap():KeyboardOverlapState{
  const viewRef=useRef<View|null>(null);
  const [kb,setKb]=useState<{screenY:number;height:number}|null>(null);
  // Mutlak pencere konumu: alt kenar (y+h) VE yükseklik (mantık sınırı için).
  const [root,setRoot]=useState<{bottom:number;height:number}|null>(null);

  const measure=useCallback(()=>{
    const view=viewRef.current;
    if(!view)return;
    view.measureInWindow((_x:number,y:number,_w:number,height:number)=>{
      if(Number.isFinite(y)&&Number.isFinite(height)&&height>0)
        setRoot({bottom:y+height,height});
    });
  },[]);

  useEffect(()=>{
    if(Platform.OS!=='android')return;
    let settleTimer:ReturnType<typeof setTimeout>|undefined;
    const onShow=(e:any)=>{
      const height=Number(e?.endCoordinates?.height)||0;
      const screenY=Number(e?.endCoordinates?.screenY);
      setKb(height>0?{height,screenY}:null);
      measure();
      // V83 (yorum sayfası) kanıtı: resize bazı cihazlarda olaydan SONRA
      // oturur — gecikmeli ikinci ölçüm son değerle düzeltir.
      if(settleTimer)clearTimeout(settleTimer);
      settleTimer=setTimeout(measure,160);
    };
    const onHide=()=>setKb(null);
    const listeners=[
      Keyboard.addListener('keyboardDidShow',onShow),
      Keyboard.addListener('keyboardDidHide',onHide),
    ];
    return()=>{listeners.forEach((l)=>l.remove());if(settleTimer)clearTimeout(settleTimer);};
  },[measure]);

  const rootRef=useCallback((instance:View|null)=>{
    viewRef.current=instance;
    if(instance)measure();
  },[measure]);

  let overlap=0;
  if(kb&&root){
    if(Number.isFinite(kb.screenY)&&kb.screenY>0){
      overlap=Math.max(0,Math.round(root.bottom-kb.screenY));
    }else{
      // screenY gelmeyen cihaz: son çare kör yükseklik (V97 davranışı —
      // hiç itmekten iyidir; ölçümlü cihazlar bu dala hiç düşmez).
      overlap=Math.max(0,Math.round(kb.height));
    }
    // Sağlamlık: klavye kökün %60'ından fazlasını örtmeyebilir — patolojik
    // event verisinde içerik ekranın üstüne fırlamasın.
    const cap=Math.round(root.height*0.6);
    if(overlap>cap)overlap=cap;
  }
  return {overlap,open:!!kb,rootRef};
}

export default useKeyboardOverlap;
