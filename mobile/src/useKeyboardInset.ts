import {useEffect, useRef, useState} from 'react';
import {Keyboard, Platform} from 'react-native';

// V94: paylaşılan klavye ölçer — TEK doğruluk kaynağı, AÇIK/KAPALI sinyali.
// Android'de pencere klavye için küçülMEZ (Android 15 edge-to-edge + Expo 54;
// V82 teşhisi). İçeriği klavyenin üstüne App.tsx'teki RootKeyboardShim
// (V82 sözleşmesi) TEK BAŞINA iter. Ekranlar bu kancayı yalnızca açık/kapalı
// SİNYALİ olarak kullanır: klavye AÇIKKEN ekran pad'i 0'dır (shim yeter),
// KAPALIYKEN ekran nav çubuğu inset'ini uygular. Döndürülen yükseklikle ekranda
// padding UYGULANMAZ — V93'te iki itme üst üste bindi ve yazma alanı yukarı
// fırladı ('mesaj kutusu çok zıplıyor'). Ölçüm tek kaynağı klavye event'ının
// KENDİ endCoordinates.height değeridir (Dimensions tahmini yok, yarış yok).
// iOS'ta KeyboardAvoidingView 'padding' zaten itiyor → yalnızca Android
// dinlenir. Test harness'lerinde Keyboard stub'ı event tetiklemezse inset
// 0 kalır (sözleşmeler bozulmaz).
export function useKeyboardInset(): number {
  const [inset, setInset] = useState(0);
  const insetRef = useRef(0);
  useEffect(() => {
    if (Platform.OS !== 'android') return;
    const onShow = (e: any) => {
      const height = Number(e?.endCoordinates?.height) || 0;
      insetRef.current = height;
      setInset(height);
    };
    const onHide = () => {
      insetRef.current = 0;
      setInset(0);
    };
    const listeners = [
      Keyboard.addListener('keyboardDidShow', onShow),
      Keyboard.addListener('keyboardDidHide', onHide),
    ];
    return () => { listeners.forEach((l) => l.remove()); };
  }, []);
  return inset;
}

export default useKeyboardInset;
