import React, { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, AppState, Linking, Pressable, Text, View } from "react-native";
import { disableNativePush, enableNativePush, getNativePushState, NativePushState } from "./nativePush";
import { ApiError } from "./api";

// Kullanıcıya gösterilen hata metinleri sabit ve dosttur; teknik ayrıntı (EAS/proje kimliği, HTTP, stack) ekrana sızmaz.
function friendlyError(e:unknown,fallback:string):string{
  if(e instanceof ApiError){
    if(e.status===401)return "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.";
    if(e.status===408||e.status>=500)return "Bağlantı sorunu var. İnternet bağlantınızı kontrol edip tekrar deneyin.";
  }
  return fallback;
}

// Kurulum teşhisi: cihaz bildirim anahtarı bu derlemede yoksa "tekrar dene" yanıltıcıdır.
// Hata kutusu yerine sakin bir kurulum durumu gösterilir; kullanıcı ayarlardan izin akışını
// yine kullanabilir (açıldığında kayıt otomatik denenir).
function pushSetupMissing():string{
  return "Cihaz bildirim kaydı bu sürümde yapılandırılmamış. Uygulama ayarlarından bildirim iznini açabilirsiniz; kayıt, destek eklenen sürümde otomatik tamamlanır.";
}

export default function NativePushSettings({ token, userId }: { token: string; userId: number }) {
  const [state, setState] = useState<NativePushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const mounted = useRef(true);

  const refresh = useCallback(async () => {
    try {
      const result = await getNativePushState(userId);
      if (mounted.current) setState(result);
    } catch (e) {
      if (mounted.current) setError(friendlyError(e, "Bildirim ayarı okunamadı. Bağlantıyı kontrol edip yeniden deneyin."));
    }
  }, [userId]);

  useEffect(() => {
    mounted.current = true;
    void refresh();
    const listener = AppState.addEventListener("change", (value) => {
      if (value === "active") void refresh();
    });
    return () => {
      mounted.current = false;
      listener.remove();
    };
  }, [refresh]);

  async function toggle() {
    if (busy || !state?.configured || !state.supported) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const next = state.enabled
        ? await disableNativePush(token, userId)
        : await enableNativePush(token, userId);
      if (mounted.current) {
        setState(next);
        setNotice(next.enabled ? (next.deliveryEnabled ? "Bu cihazda bildirim kaydı açıldı." : "Cihaz kaydedildi; bildirim gönderimi henüz etkin değil.") : "Bu cihazın bildirim kaydı kapatıldı.");
      }
    } catch (e) {
      const raw=e instanceof Error?e.message:String(e??"");
      if(mounted.current){
        if(/google-services\.json|firebase|fcm|EXPO_PUBLIC_EAS_PROJECT_ID|Cihaz push anahtarı alınamadı/i.test(raw)){
          if (mounted.current) setError(pushSetupMissing());
        } else {
          if (mounted.current) setError(friendlyError(e, "Bildirim ayarı tamamlanamadı. Tekrar deneyin."));
        }
      }
      await refresh();
    } finally {
      if (mounted.current) setBusy(false);
    }
  }

  async function openSettings() {
    try {
      await Linking.openSettings();
    } catch {
      setError("Uygulama ayarları açılamadı. Telefonunuzun bildirim ayarlarını kullanın.");
    }
  }

  const toggleStyle = state?.enabled ? s.buttonOff : s.buttonOn;
  const toggleLabel = state?.enabled ? "Bu Cihazda Bildirimleri Kapat" : "Cihaz Bildirimlerini Aç";

  return (
    <View style={{ paddingTop: 2 }}>
      <View style={[s.statusPill, state?.enabled && state?.deliveryEnabled && s.statusPillOn]}>
        <Text style={[s.statusText, state?.enabled && state?.deliveryEnabled && s.statusTextOn]}>
          {state?.enabled
            ? state.deliveryEnabled
              ? "Bu cihazda bildirim kaydı açık; bildirimler gönderiliyor."
              : "Bu cihaz kaydedildi; bildirim gönderimi henüz etkin değil."
            : "Sistem bildirimleri isteğe bağlıdır. İzin yalnızca aşağıdaki düğmeye bastığınızda istenir."}
        </Text>
      </View>
      <Text style={s.hint}>
        Kilit ekranında hasta adı, vaka metni veya klinik ayrıntı gönderilmez; yalnızca genel Dental AI bildirimi gösterilir.
      </Text>
      {state && !state.supported && (
        <Text style={s.error}>Bu cihaz platformunda sistem bildirimi desteklenmiyor.</Text>
      )}
      {state && state.supported && !state.configured && (
        <View style={s.setupCard}>
          <Text style={s.setupText}>{pushSetupMissing()}</Text>
          <Pressable accessibilityRole="button" disabled={busy} onPress={() => void openSettings()} style={s.buttonOutline}>
            <Text style={s.textOutline}>Uygulama Ayarlarını Aç</Text>
          </Pressable>
        </View>
      )}
      {state?.permission === "denied" && !state.canAskAgain && state.configured && (
        <Pressable accessibilityRole="button" disabled={busy} onPress={() => void openSettings()} style={s.buttonOutline}>
          <Text style={s.textOutline}>Uygulama Ayarlarını Aç</Text>
        </Pressable>
      )}
      {state?.configured && state.supported && !(state.permission === "denied" && !state.canAskAgain) && (
        <Pressable accessibilityRole="button" accessibilityState={{ disabled: busy }} disabled={busy} onPress={() => void toggle()} style={[s.button, toggleStyle, busy && { opacity: 0.55 }]}>
          {busy ? <ActivityIndicator color="#FFF" /> : <Text style={state?.enabled ? s.textOff : s.textOn}>{toggleLabel}</Text>}
        </Pressable>
      )}
      {!!error && <View style={s.errorCard}><Text accessibilityRole="alert" style={s.errorCardText}>{error}</Text></View>}
      {!!error && (
        <Pressable accessibilityRole="button" onPress={() => void refresh()} style={{ marginTop: 8 }}>
          <Text style={s.retry}>Tekrar dene</Text>
        </Pressable>
      )}
      {!!notice && <Text accessibilityRole="alert" style={s.notice}>{notice}</Text>}
    </View>
  );
}
const s = {
  statusPill: { backgroundColor: "#EEF2F7", borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10 },
  statusPillOn: { backgroundColor: "#E8F5EC" },
  statusText: { color: "#53657B", lineHeight: 21, fontSize: 14 },
  statusTextOn: { color: "#0E7A38" },
  hint: { color: "#718096", fontSize: 12, lineHeight: 18, marginTop: 8 },
  button: { minHeight: 48, borderRadius: 12, paddingHorizontal: 14, alignItems: "center", justifyContent: "center", marginTop: 12 } as const,
  buttonOn: { backgroundColor: "#071B35" },
  buttonOff: { backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#BFD3EA" },
  buttonOutline: { minHeight: 48, borderRadius: 12, alignItems: "center", justifyContent: "center", marginTop: 12, backgroundColor: "#FFFFFF", borderWidth: 1, borderColor: "#BFD3EA" } as const,
  textOn: { color: "#FFF", fontWeight: "800" } as const,
  textOff: { color: "#123C66", fontWeight: "800" } as const,
  textOutline: { color: "#123C66", fontWeight: "800" } as const,
  error: { color: "#B42318", lineHeight: 20, marginTop: 10 } as const,
  errorCard: { backgroundColor: "#FBE9E7", borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, marginTop: 10 },
  setupCard: { backgroundColor: "#EAF0F7", borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, marginTop: 10, gap: 8 } as const,
  setupText: { color: "#33415C", lineHeight: 20 } as const,
  errorCardText: { color: "#B42318", lineHeight: 20 },
  notice: { color: "#16803C", lineHeight: 20, marginTop: 10 } as const,
  retry: { color: "#071B35", fontWeight: "800" } as const,
};
