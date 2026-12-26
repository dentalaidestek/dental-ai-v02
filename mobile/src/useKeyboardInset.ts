import {useEffect, useRef, useState} from 'react';
import {Keyboard, Platform} from 'react-native';

// V93: paylaşılan klavye inset ölçer — TEK doğruluk kaynağı.
// ÖNCEKİ yaklaşım (V87/V89): danışmanlık sohbeti, KlinikArkadaşım sohbeti ve
// akademik composer'ın her biri kendi pencere ölçümüyle (Dimensions) 'resize
// modu çalışıyor mu' tahmin ediyordu. Klavye açıldığı anda pencere ölçümü
// eski yüksekliği döndürünce itme sıfırlanıyordu; 150ms'lik ikinci okuma da
// cihaza göre yarışıyordu — yazma alanı klavyenin altında kalıyor ya da çok
// yukarı fırlıyordu. V93 sözleşmesi: tahmin yok, pencere ölçümü yok; klavye
// event'ının KENDİ endCoordinates.height değeri kullanılır.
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
