import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
// V85: PostCard'taki yorum göstergesi Instagram outline balon ikonuna
// dönüşür — react-native-svg zaten bağımlılıktadır (ClinicScreens'te de
// aynı yolla kullanılır).
import Svg, { Path } from "react-native-svg";
import * as Clipboard from "expo-clipboard";
// V89→V91: Instagram tarzı yanıt görünürlüğü — bölüm bütçesine sığan kadar
// yanıt gösterilir (sabit sayı değil). V91: açılışta sığanlar OTOMATİK
// görünür (autoVisibleCount). V91-düzeltme (kullanıcı: 'diğer yanıtları gör
// kısmını niye kaldırıyorsun — 500 yanıt olsa hepsi ekranda mı duracak'):
// thread içinde gizli kalanlar için 'Diğer yanıtları gör (N)' GERİ GELDİ —
// basınca TEK TEK değil yine alan (bütçe) kadar açılır (expandVisible);
// fetch edilen sayfa bittiğinde yenisi kendiliğinden çekilir (sonsuz akış).
// Dev 'Daha fazla yanıt yükle' düğmesi YOKTUR (kullanıcı isteği).
import { autoVisibleCount, expandVisible, estimateReplyRowHeight, budgetForWindow, REPLY_PAGE_LIMIT } from "./replyVisibility";
import {
  ActivityIndicator,
  Alert,
  AppState,
  Dimensions,
  FlatList,
  Image,
  Keyboard,
  Linking,
  Modal,
  PanResponder,
  Platform,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  ToastAndroid,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as SecureStore from "expo-secure-store";
import * as Crypto from "expo-crypto";
import * as ImagePicker from "expo-image-picker";
import { User } from "./api";
import * as api from "./socialApi";
import {
  Draft,
  draftKey,
  readDraft,
  submitDraft,
  chunkedDraftStore,
} from "./socialDraft";
import { ShareIcon, BookmarkIcon } from "./academicIcons";
import { usePagedRecords } from "./usePagedRecords";
import {
  createModerationResumeGate,
  isSocialAppResume,
  selectOwnedModerationCandidates,
} from "./socialModerationRefresh";
import NativeSocialMediaViewer from "./NativeSocialMediaViewer";
import { socialSessionKey, isSocialSessionCurrent } from "./socialSessionScope";

const C = {
  navy: "#071B35",
  bg: "#F5F7FA",
  text: "#102033",
  muted: "#52647B",
  line: "#E5EAF0",
};
const message = (e: unknown) =>
  e instanceof Error ? e.message : "İşlem tamamlanamadı.";
// V76: TikTok tarzı kısa zaman etiketi ("3gn", "5sa", "2h") — yorum satırının
// meta dizisinin parçası; "1gn önce" değil aynen "1gn" görünür.
function tiktokAgeLabel(value?: string): string {
  const date = value ? new Date(value) : null;
  if (!date || Number.isNaN(date.getTime())) return "";
  const minutes = Math.max(1, Math.round((Date.now() - date.getTime()) / 60000));
  if (minutes < 60) return `${minutes}dk`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}sa`;
  const days = Math.round(hours / 24);
  if (days < 7) return `${days}gn`;
  const weeks = Math.round(days / 7);
  if (weeks < 5) return `${weeks}h`;
  const months = Math.round(days / 30);
  if (months < 12) return `${months}ay`;
  return `${Math.round(days / 365)}y`;
}
// V72-D: görsel X düğmesiyle kaldırıldığında kısa bir cihaz bildirimi gösterilir;
// diğer platformlarda işlem sessizce yok sayılır.
const notifyImageRemoved = () => {
  if (Platform.OS === "android")
    ToastAndroid.show("Görsel kaldırıldı", ToastAndroid.SHORT);
};
const fresh = (): Draft => ({
  id: Crypto.randomUUID(),
  text: "",
  link: "",
  media_ids: [],
  attempted: false,
  preview_id: undefined,
  preview: null,
});
const draftStore = chunkedDraftStore(SecureStore, () => Crypto.randomUUID());
function Button({
  title,
  onPress,
  disabled = false,
}: {
  title: string;
  onPress: () => void;
  disabled?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled}
      onPress={onPress}
      style={[s.button, disabled && { opacity: 0.45 }]}
    >
      <Text style={s.buttonText}>{title}</Text>
    </Pressable>
  );
}
function useDraft(userId: number, scope: string) {
  const key = draftKey(userId, scope),
    [draft, setDraft] = useState<Draft>(fresh),
    [ready, setReady] = useState(false),
    [retry, setRetry] = useState(0),
    [error, setError] = useState("");
  const queue = useRef(Promise.resolve()),
    current = useRef(draft);
  current.current = draft;
  useEffect(() => {
    let active = true;
    readDraft(draftStore, key)
      .then((d) => {
        if (active) {
          if (d) setDraft(d);
          setReady(true);
        }
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, [key, retry]);
  const update = (patch: Partial<Draft>) => {
    const next = { ...current.current, ...patch };
    current.current = next;
    setDraft(next);
    queue.current = queue.current
      .catch(() => {})
      .then(() => {
        if (current.current === next)
          return draftStore.setItemAsync(key, JSON.stringify(next));
      });
    queue.current
      .then(() => setError(""))
      .catch((e) => setError("Taslak kaydedilemedi: " + message(e)));
  };
  const clear = async () => {
    await queue.current.catch(() => {});
    await draftStore.deleteItemAsync(key);
    const next = fresh();
    current.current = next;
    setDraft(next);
    setError("");
    setReady(true);
  };
  const send = async <T,>(fn: (d: Draft) => Promise<T>) => {
    await queue.current;
    const snapshot = { ...current.current, attempted: true };
    current.current = snapshot;
    setDraft(snapshot);
    let result: T;
    try {
      result = await submitDraft(draftStore, key, snapshot, fn);
    } catch (e) {
      const saved = await readDraft(draftStore, key);
      if (saved) {
        current.current = saved;
        setDraft(saved);
      }
      throw e;
    }
    const next = fresh();
    current.current = next;
    setDraft(next);
    return result;
  };
  return { draft, ready, error, retryRead: () => { setError(""); setRetry(v => v + 1); }, update, flush: () => queue.current, clear, send };
}

// V72-C: paylaşım ile "Önizle" penceresi aynı ETKİN kapağı kullanır. Link
// varken kullanıcı bir kapak seçmediyse dört görselin ilki otomatik kapak olur;
// aksi halde sunucu OG kapağını beşinci görsel olarak ekler ve gönderi
// "En fazla dört görsel ekleyin." ile reddedilir. Paylaşım yolu ve önizleme
// bu fonksiyonu paylaştığı için iki görünüm ayrışamaz.
function postCoverMediaId(
  link: string,
  coverMediaId: number | undefined,
  mediaIds: number[],
): number | undefined {
  if (!link.trim()) return undefined;
  if (
    typeof coverMediaId === "number" &&
    Number.isSafeInteger(coverMediaId) &&
    mediaIds.includes(coverMediaId)
  )
    return coverMediaId;
  return mediaIds.length === 4 ? mediaIds[0] : undefined;
}

function Composer({
  token,
  userId,
  onClose,
  onPosted,
}: {
  token: string;
  userId: number;
  onClose: () => void;
  onPosted: (p: api.SocialPost) => void;
}) {
  const d = useDraft(userId, "post"),
    [busy, setBusy] = useState(false),
    [previewBusy, setPreviewBusy] = useState(false),
    [error, setError] = useState(""),
    // Instagram tarzı karusel: tek görünen fotoğraf + kaydırma + nokta göstergesi.
    [page, setPage] = useState(0),
    [carouselWidth, setCarouselWidth] = useState(0),
    // Paylaş öncesi önizleme penceresi: gönderi akışta nasıl görünecek?
    [previewWindow, setPreviewWindow] = useState(false),
    [previewPage, setPreviewPage] = useState(0),
    [previewWidth, setPreviewWidth] = useState(0),
    previewGeneration = useRef(0),
    carouselRef = useRef<ScrollView | null>(null),
    lock = useRef(false);
  const selectedCoverId =
    d.draft.link.trim().length > 0 &&
    typeof d.draft.cover_media_id === "number" &&
    Number.isSafeInteger(d.draft.cover_media_id) &&
    d.draft.media_ids.includes(d.draft.cover_media_id)
      ? d.draft.cover_media_id
      : undefined;
  const previewCoverUrl = selectedCoverId
    ? `/api/expert-social/media/${selectedCoverId}`
    : d.draft.preview?.cover?.url;
  // V72-C: gönderinin paylaşılırken kullanacağı ETKİN kapak — seçili kapak
  // yoksa ve link + dört görsel varsa ilk görsel (postCoverMediaId ile aynı
  // kural). "Önizle" penceresi bu kapağı ve onu dışlayan galeriyi gösterir.
  const effectiveCoverId = postCoverMediaId(
    d.draft.link,
    d.draft.cover_media_id,
    d.draft.media_ids,
  );
  const previewWindowCoverUrl = effectiveCoverId
    ? `/api/expert-social/media/${effectiveCoverId}`
    : d.draft.preview?.cover?.url;

  useEffect(() => () => {
    previewGeneration.current++;
  }, []);

  async function image() {
    if (lock.current || d.draft.attempted) return;
    const remaining = Math.max(0, 4 - d.draft.media_ids.length);
    if (!remaining) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) throw Error("Fotoğraf izni verilmedi.");
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        quality: 0.8,
        allowsMultipleSelection: true,
        selectionLimit: remaining,
      });
      if (result.canceled) return;
      let ids = [...d.draft.media_ids];
      for (const asset of result.assets || []) {
        if (ids.length >= 4) break;
        const mime = asset.mimeType || "image/jpeg";
        if (!["image/jpeg", "image/png", "image/webp"].includes(mime)) {
          setError("JPEG, PNG veya WebP görselleri seçin.");
          continue;
        }
        if (typeof asset.fileSize === "number" && asset.fileSize > 8 * 1024 * 1024) {
          setError("Her görsel en fazla 8 MB olabilir.");
          continue;
        }
        const extension =
          mime === "image/png" ? "png" : mime === "image/webp" ? "webp" : "jpg";
        const uploaded = await api.uploadSocialImage(token, {
          uri: asset.uri,
          name: asset.fileName || "social." + extension,
          type: mime,
        });
        if (!Number.isSafeInteger(uploaded.id) || uploaded.id < 1)
          throw Error("Yüklenen görselin kimliği doğrulanamadı.");
        ids = [...ids, uploaded.id];
        d.update({ media_ids: ids });
        // Persist each completed upload before starting the next one. A process
        // death cannot lose an already returned media ID from the draft.
        await d.flush();
      }
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function saveMediaIds(ids: number[]) {
    if (lock.current || d.draft.attempted) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      d.update({
        media_ids: ids,
        ...(d.draft.cover_media_id !== undefined &&
        !ids.includes(d.draft.cover_media_id)
          ? { cover_media_id: undefined }
          : {}),
      });
      await d.flush();
    } catch (e) {
      setError("Görsel taslağı kaydedilemedi: " + message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function previewLink() {
    if (lock.current || previewBusy) return;
    const url = d.draft.link.trim();
    try {
      const parsed = new URL(url);
      if (parsed.protocol !== "https:" || !parsed.hostname) throw new Error();
    } catch {
      setError("Geçerli bir HTTPS bağlantısı girin.");
      return;
    }
    const request = ++previewGeneration.current;
    setPreviewBusy(true);
    setError("");
    try {
      const preview = await api.getLinkPreview(token, url);
      if (request !== previewGeneration.current) return;
      const nextLink = preview.url || url;
      if (preview.available && preview.id) {
        d.update({ link: nextLink, preview_id: preview.id, preview });
        await d.flush();
      } else {
        d.update({ link: nextLink, preview_id: undefined, preview: null });
        await d.flush();
        setError(
          preview.message ||
            "Önizleme alınamadı. Bağlantıyı önizlemesiz paylaşabilirsiniz.",
        );
      }
    } catch (e) {
      if (request === previewGeneration.current) setError(message(e));
    } finally {
      // V72-C: meşgul bayrağı HER ZAMAN sıfırlanır. Link alanı bir istek
      // uçuştayken değişirse nesil sayacı artar; eski yanıtın VERİSİ yok
      // sayılmaya devam eder (yukarıdaki nesil koruması), ancak "Önizle" ve
      // "Paylaş" düğmeleri sonsuza dek kilitli kalamaz.
      setPreviewBusy(false);
    }
  }

  // V69 tek önizleme butonu: link varsa ve önizleme henüz yoksa/ Bayatsa
  // önce link önizlemesi alınır (paylaşım aynı önizlemeyi kullanır), ardından
  // gönderi önizleme penceresi her durumda açılır.
  async function openPreviewWindow() {
    if (lock.current || previewBusy || busy || d.draft.attempted) return;
    const url = d.draft.link.trim();
    if (url && !d.draft.preview_id) await previewLink();
    // V72-C: önizleme, akış kartı gibi her zaman ilk fotoğraftan başlar.
    setPreviewPage(0);
    setPreviewWindow(true);
  }

  async function post() {
    if (lock.current || previewBusy) return;
    if (d.draft.attempted) {
      // Retry path ('Tekrar dene'): the stored intent stays durable and the
      // SAME frozen idempotency key is reused; only the attempted flag is
      // cleared so the queue may resend it.
      d.update({ attempted: false });
    }
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const p = await d.send((v) => {
        // V72-C: kapak kuralı tek yerde tanımlıdır; önizleme penceresi ile
        // paylaşım aynı postCoverMediaId sonucunu görmek zorundadır.
        const coverMediaId = postCoverMediaId(
          v.link,
          v.cover_media_id,
          v.media_ids,
        );
        return api.createPost(token, {
          text: v.text,
          media_ids: v.media_ids,
          idempotency_key: v.id,
          ...(v.link.trim() ? { link_url: v.link.trim() } : {}),
          ...(v.preview_id ? { preview_id: v.preview_id } : {}),
          ...(coverMediaId ? { cover_media_id: coverMediaId } : {}),
        });
      });
      onPosted(p);
      onClose();
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  function removePhoto(id: number) {
    notifyImageRemoved();
    void saveMediaIds(d.draft.media_ids.filter((value) => value !== id));
  }

  const shareDisabled =
    busy ||
    previewBusy ||
    (!d.draft.text.trim() &&
      !d.draft.media_ids.length &&
      !d.draft.link.trim());
  const previewGalleryIds = effectiveCoverId
    ? d.draft.media_ids.filter((id) => id !== effectiveCoverId)
    : d.draft.media_ids;
  // V72-C: fotoğraf kaldırılınca (veya kapak değişince) önizleme sayfası yeni
  // uzunluğa toplanır; sayaç ve nokta göstergesi asla listenin dışına işaret
  // edemez. Sınır Math.min'li okumalar bunun yalnızca görüntü güvenliğiydi.
  useEffect(() => {
    setPreviewPage((p) =>
      Math.min(p, Math.max(0, previewGalleryIds.length - 1)),
    );
  }, [previewGalleryIds.length]);

  return (
    <Sheet
      title="Gönderi paylaş"
      onClose={() => {
        if (!lock.current) {
          previewGeneration.current++;
          onClose();
        }
      }}
    >
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={s.pad}
        style={{ flex: 1 }}
      >
        <Text style={s.meta}>
          Paylaşım doğrulanmış uzman hesapları içindir. Hasta kimliği ve izinsiz
          klinik görüntü paylaşmayın.
        </Text>
        {!d.ready ? (
          <View>
            <ActivityIndicator />
            <Text style={s.error}>{d.error}</Text>
            {!!d.error && (
              <Button title="Tekrar oku" onPress={d.retryRead} />
            )}
            {!!d.error && (
              <Button
                title="Bozuk taslağı temizle"
                onPress={() => {
                  previewGeneration.current++;
                  void d.clear().catch((e) => setError(message(e)));
                }}
              />
            )}
          </View>
        ) : (
          <>
            <TextInput
              accessibilityLabel="Gönderi metni"
              placeholder="Meslektaşlarınla paylaş…"
              multiline
              maxLength={5000}
              editable={!busy && !d.draft.attempted}
              value={d.draft.text}
              onChangeText={(text) => d.update({ text })}
              style={[s.input, { minHeight: 140 }]}
            />
            <TextInput
              accessibilityLabel="Bağlantı"
              placeholder="https://… (isteğe bağlı)"
              autoCapitalize="none"
              keyboardType="url"
              editable={!busy && !d.draft.attempted}
              value={d.draft.link}
              onChangeText={(link) => {
                previewGeneration.current++;
                setPreviewBusy(false);
                d.update({
                  link,
                  preview_id: undefined,
                  preview: null,
                  ...(link.trim() ? {} : { cover_media_id: undefined }),
                });
              }}
              style={s.input}
            />
            {/* V69: "Önizlemeyi getir" butonu kaldırıldı — link önizlemesi
                "Önizle" butonunda otomatik alınır (tek buton sözleşmesi). */}
            {d.draft.link.trim() && (
              <Pressable
                accessibilityRole="link"
                accessibilityLabel="Bağlantı önizlemesini aç"
                onPress={() => {
                  try {
                    const parsed = new URL(d.draft.link);
                    if (
                      parsed.protocol !== "https:" ||
                      !parsed.hostname ||
                      parsed.username ||
                      parsed.password ||
                      (parsed.port && parsed.port !== "443")
                    )
                      throw new Error();
                    void Linking.openURL(parsed.href).catch((e) =>
                      setError(message(e)),
                    );
                  } catch {
                    setError("Güvenli HTTPS bağlantısı açılamadı.");
                  }
                }}
                style={s.previewCard}
              >
                {previewCoverUrl && (
                  <Image
                    source={api.socialImageSource(previewCoverUrl, token)}
                    style={s.previewImage}
                    resizeMode="cover"
                  />
                )}
                <View style={{ flex: 1 }}>
                  <Text style={s.previewTitle}>
                    {d.draft.preview?.title ||
                      d.draft.preview?.site_name ||
                      d.draft.preview?.domain ||
                      d.draft.link}
                  </Text>
                  {!!d.draft.preview?.domain && (
                    <Text style={s.previewMeta}>{d.draft.preview.domain}</Text>
                  )}
                  {!!d.draft.preview?.description && (
                    <Text style={s.previewDescription} numberOfLines={3}>
                      {d.draft.preview.description}
                    </Text>
                  )}
                </View>
              </Pressable>
            )}
            <Text style={s.meta}>{d.draft.media_ids.length}/4 fotoğraf</Text>
            {d.draft.link.trim() && d.draft.media_ids.length === 4 && !selectedCoverId && (
              <Text style={s.meta}>
                Dört görsel yüklendiğinde ilk görsel otomatik bağlantı kapağı olur.
              </Text>
            )}
            {d.draft.media_ids.length > 0 &&
              (() => {
                const count = d.draft.media_ids.length;
                // V72-D: görsel altı ok satırı ve "Kaldır" düğmesi kaldırıldı.
                // Karusel kaydırmayla gezilir; her fotoğrafın sağ üst köşesinde
                // Instagram tarzı X düğmesi o fotoğrafı kaldırır. Fotoğraf
                // silinince sayfa sınıra toplanır.
                const active = Math.min(page, count - 1);
                const currentId = d.draft.media_ids[active];
                return (
                  <View
                    style={s.carouselWrap}
                    onLayout={(e) =>
                      setCarouselWidth(e.nativeEvent.layout.width)
                    }
                  >
                    <ScrollView
                      ref={carouselRef}
                      horizontal
                      pagingEnabled
                      showsHorizontalScrollIndicator={false}
                      scrollEnabled={!busy && !d.draft.attempted}
                      onMomentumScrollEnd={(e) =>
                        setPage(
                          Math.round(
                            e.nativeEvent.contentOffset.x /
                              (carouselWidth ||
                                e.nativeEvent.layoutMeasurement.width ||
                                1),
                          ),
                        )
                      }
                    >
                      {d.draft.media_ids.map((id, index) => (
                        <View
                          key={id}
                          style={{
                            width: carouselWidth || "100%",
                            height: carouselWidth || 300,
                          }}
                        >
                          <Image
                            accessibilityLabel={`Yüklenen fotoğraf ${index + 1}`}
                            source={api.socialImageSource(
                              `/api/expert-social/media/${id}`,
                              token,
                            )}
                            resizeMode="cover"
                            style={s.carouselImage}
                          />
                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel={`Fotoğrafı kaldır ${index + 1}`}
                            disabled={busy || d.draft.attempted}
                            hitSlop={8}
                            onPress={() => removePhoto(id)}
                            style={s.thumbRemove}
                          >
                            <Text style={s.thumbRemoveText}>×</Text>
                          </Pressable>
                        </View>
                      ))}
                    </ScrollView>
                    {count > 1 && (
                      <View style={s.dotRow}>
                        {d.draft.media_ids.map((id, i) => (
                          <View
                            key={id}
                            style={[s.dot, i === active && s.dotActive]}
                          />
                        ))}
                      </View>
                    )}
                    {d.draft.link.trim() && (
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={
                          selectedCoverId === currentId
                            ? `Bağlantı kapağı seçildi ${active + 1}`
                            : `Bağlantı kapağı yap ${active + 1}`
                        }
                        accessibilityState={{
                          selected: selectedCoverId === currentId,
                        }}
                        disabled={busy || d.draft.attempted}
                        onPress={() =>
                          d.update({
                            cover_media_id:
                              selectedCoverId === currentId
                                ? undefined
                                : currentId,
                          })
                        }
                        style={[
                          s.coverControl,
                          selectedCoverId === currentId && s.coverControlSelected,
                        ]}
                      >
                        <Text
                          style={[
                            s.coverControlText,
                            selectedCoverId === currentId &&
                              s.coverControlTextSelected,
                          ]}
                        >
                          {selectedCoverId === currentId
                            ? "Bağlantı kapağı"
                            : "Kapak yap"}
                        </Text>
                      </Pressable>
                    )}
                  </View>
                );
              })()}
            <Button
              title="Fotoğraf ekle"
              onPress={() => void image()}
              disabled={
                busy || d.draft.attempted || d.draft.media_ids.length >= 4
              }
            />
            {d.draft.attempted && (
              <Text style={s.meta}>
                Önceki gönderimin yanıtı alınamadı. Aynı paylaşımı güvenle
                tekrar deneyebilir veya taslağı silebilirsiniz.
              </Text>
            )}
            <Text style={s.error}>{error || d.error}</Text>
            {/* V69: link önizlemesi ayrı bir buton değildir; "Önizle" tek
                butonunda toplanır — link varsa ve önizleme henüz alınımadıysa
                önce otomatik alınır, sonra gönderi önizleme penceresi açılır. */}
            <Button
              title="Önizle"
              onPress={() => void openPreviewWindow()}
              disabled={
                busy ||
                previewBusy ||
                d.draft.attempted ||
                shareDisabled
              }
            />
            <Button
              title={
                busy
                  ? "Gönderiliyor…"
                  : d.draft.attempted
                    ? "Tekrar dene"
                    : "Paylaş"
              }
              onPress={post}
              disabled={shareDisabled}
            />
            <Button
              title="Taslağı sil"
              disabled={busy}
              onPress={() =>
                Alert.alert(
                  "Taslak silinsin mi?",
                  "Silinse bile sunucuya ulaşmış gönderi profilde görünebilir.",
                  [
                    { text: "Vazgeç" },
                    {
                      text: "Sil",
                      style: "destructive",
                      onPress: () => {
                        previewGeneration.current++;
                        void d.clear().catch((e) => setError(message(e)));
                      },
                    },
                  ],
                )
              }
            />
          </>
        )}
      </ScrollView>
      {previewWindow && (
        <Sheet
          title="Gönderi önizleme"
        onClose={() => {
          if (!lock.current) setPreviewWindow(false);
        }}
      >
        <ScrollView
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={s.pad}
          style={{ flex: 1 }}
        >
          <Text style={s.meta}>
            Gönderi akışta meslektaşlarına böyle görünecek. Paylaşmadan önce
            son kontrolü burada yapın.
          </Text>
          <View style={s.card}>
            <Text selectable={false} style={s.body}>
              {d.draft.text}
            </Text>
            {previewGalleryIds.length > 0 && (
              <View
                style={s.feedCarouselWrap}
                onLayout={(e) =>
                  setPreviewWidth(e.nativeEvent.layout.width)
                }
              >
                <ScrollView
                  horizontal
                  pagingEnabled
                  showsHorizontalScrollIndicator={false}
                  scrollEnabled={!busy && !d.draft.attempted}
                  onMomentumScrollEnd={(e) =>
                    setPreviewPage(
                      Math.round(
                        e.nativeEvent.contentOffset.x /
                          (previewWidth ||
                            e.nativeEvent.layoutMeasurement.width ||
                            1),
                      ),
                    )
                  }
                >
                  {previewGalleryIds.map((id, index) => (
                    <View
                      key={id}
                      style={{
                        width: previewWidth || "100%",
                        height: (previewWidth || 320) * 0.75,
                      }}
                    >
                      <Image
                        accessibilityLabel={`Önizleme fotoğrafı ${index + 1}`}
                        source={api.socialImageSource(
                          `/api/expert-social/media/${id}`,
                          token,
                        )}
                        style={s.feedCarouselImage}
                        resizeMode="cover"
                      />
                    </View>
                  ))}
                </ScrollView>
                {previewGalleryIds.length > 1 && (
                  <>
                    <View style={s.feedCount}>
                      <Text style={s.feedCountText}>
                        {`${Math.min(previewPage, previewGalleryIds.length - 1) + 1}/${previewGalleryIds.length}`}
                      </Text>
                    </View>
                    <View style={s.dotRow}>
                      {previewGalleryIds.map((id, i) => (
                        <View
                          key={id}
                          style={[
                            s.dot,
                            i ===
                              Math.min(previewPage, previewGalleryIds.length - 1) &&
                              s.dotActive,
                          ]}
                        />
                      ))}
                    </View>
                  </>
                )}
              </View>
            )}
            {!!d.draft.link.trim() && (
              <View style={s.previewCard}>
                {previewWindowCoverUrl && (
                  <Image
                    source={api.socialImageSource(previewWindowCoverUrl, token)}
                    style={s.previewImage}
                    resizeMode="cover"
                  />
                )}
                <View style={{ flex: 1 }}>
                  <Text style={s.previewTitle} numberOfLines={2}>
                    {d.draft.preview?.title ||
                      d.draft.preview?.site_name ||
                      d.draft.preview?.domain ||
                      d.draft.link}
                  </Text>
                  {!!d.draft.preview?.domain && (
                    <Text style={s.previewMeta}>
                      {d.draft.preview.domain}
                    </Text>
                  )}
                  {!!d.draft.preview?.description && (
                    <Text style={s.previewDescription} numberOfLines={3}>
                      {d.draft.preview.description}
                    </Text>
                  )}
                </View>
              </View>
            )}
          </View>
          <Button
            title={busy ? "Gönderiliyor…" : "Paylaş"}
            onPress={() => {
              setPreviewWindow(false);
              void post();
            }}
            disabled={busy || previewBusy || shareDisabled}
          />
          <Button
            title="Düzenlemeye dön"
            onPress={() => {
              if (!lock.current) setPreviewWindow(false);
            }}
            disabled={busy}
          />
        </ScrollView>
        </Sheet>
      )}
    </Sheet>
  );
}
function Sheet({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  // V77: TikTok birebir yorum sheet'i — ekranın ~%72'si yüksekliğinde,
  // üst köşeleri yuvarlak (16) beyaz panel; üstte kalan ~%28'lik alan
  // karanlık overlay'dir, tıklayınca panel kapanır. (V76'daki tam ekran
  // pageSheet yerine gerçek alttan-çıkma görünümü.)
  // V79: GERÇEK KÖK DÜZELTME (V78'in yetmediği yer). V78 yüksekliği
  // klavye dışı alana bağlamıştı ama panelin ALT KENARI ekranın dibine
  // sabitti — panel kısılıyor, YUKARI KALKMIYORDU; yazma kutusu yine
  // klavyenin altında kalıyordu (SS 22:26: kutu ekranda hiç yoktu).
  // Şimdi: (1) klavye yüksekliği ayrıca ölçülür ve panel MARJİN BOTTON
  // ile klavye kadar YUKARI İTİLİR (alt kenar klavyenin üstüne oturur);
  // (2) klavye kapalıyken alt safe-area (nav bar) marjı eklenir ki
  // yazma kutusu sistem gezinme çubuğuyla ÇAKIŞMASIN (SS 22:26:07'de
  // kutu nav bar ile üst üste binmişti); (3) panel yüksekliği daima
  // görünür alanın ~%72'si — klavye açıkken de kapalıyken de tutarlı.
  // V82: RootKeyboardShim (App.tsx) kök pencereye paddingBottom uygular;
  // klavye artık TÜM Modal-DIŞI ekranlarda içeriği iter. Sheet bir Modal
  // İÇİNDEDİR — Modal penceresi kök padding'i taşımaz; Sheet kendi klavye
  // ölçümünü korur. V81 taşıyıcısından repoya alınan çifte-itme koruması
  // da burada: resize UYGULANMIŞSA (pencere referanstan belirgin küçükse)
  // ek marj SIFIR — panel ile klavye arasında boşluk açılmaz; pencere
  // küçülmediyse V79'daki gibi klavye kadar manuel itilir.
  const [kbHeight, setKbHeight] = useState(0);
  // V81: klavyesiz TAM pencere yüksekliği ayrı tutulur (resize algısı için).
  const maxWinRef = useRef<number>(
    (() => {
      try {
        return Dimensions.get("window").height || 720;
      } catch {
        return 720;
      }
    })(),
  );
  const kbHeightRef = useRef(0);
  const [winHeight, setWinHeight] = useState(() => {
    try {
      return Dimensions.get("window").height || 720;
    } catch {
      return 720;
    }
  });
  // Cihazda nav bar'a binme (SS 22:26:07): klavye kapalıyken alt boşluk.
  // Expo Go dışında react-native-safe-area-context'ten insets alınırsa
  // kullanılır; alınamazsa (test harness) 0 kabul edilir.
  let bottomInset = 0;
  try {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const insets =
      require("react-native-safe-area-context").useSafeAreaInsets?.() ?? null;
    bottomInset = Number(insets?.bottom) || 0;
  } catch {
    bottomInset = 0;
  }
  // V83: resizeApplied artık yalnız panel YÜKSEKLİĞİNİ doğru tutar (pencere
  // küçükse yükseklik zaten küçük ölçülür); İTME gücü her durumda tam
  // klavye + nav bar (aşağıda sheetBottom). Bu, resize algısının gecikme
  // yanlış-pozitiflerinde kutunun klavye altında kalmasını KÖKTEN keser.
  const resizeApplied = kbHeight > 0 && maxWinRef.current - winHeight > 80;
  const visibleHeight = Math.max(
    240,
    kbHeight > 0
      ? Math.min(winHeight, Math.max(240, maxWinRef.current - kbHeight))
      : Math.max(maxWinRef.current, winHeight),
  );
  const sheetHeight = Math.round(visibleHeight * 0.72);
  useEffect(() => {
    const updateWindow = () => {
      try {
        const h = Dimensions.get("window").height || 720;
        setWinHeight(h);
        // Klavye kapalı ölçüm her zaman klavyesiz referansı tazeler.
        if (kbHeightRef.current <= 0) {
          maxWinRef.current = Math.max(maxWinRef.current, h);
        }
      } catch {
        /* ölçüm başarısızsa son değer kalır */
      }
    };
    const applyKb = (height: number) => {
      let current = winHeight;
      try {
        current = Dimensions.get("window").height || current;
      } catch {
        /* Modal penceresinde ölçüm bazen gecikir — son değer kalır */
      }
      kbHeightRef.current = height > 0 ? height : 0;
      setKbHeight(height > 0 ? height : 0);
      setWinHeight(current);
      if (height <= 0) {
        maxWinRef.current = Math.max(maxWinRef.current, current);
      } else {
        // resize bazı cihazlarda olaydan SONRA oturur: kısa gecikmeyle
        // pencereyi yeniden oku; küçüldüyse marj kendiliğinden sıfırlanır.
        setTimeout(() => {
          try {
            const h = Dimensions.get("window").height || current;
            setWinHeight(h);
          } catch {
            /* yoksay */
          }
        }, 120);
      }
    };
    const listeners = [
      Dimensions.addEventListener("change", updateWindow),
    ];
    // Android: keyboardDidShow/Hide her zaman gelir (Dimensions "change"
    // bazı cihazlarda ateşlenmez — translucent Modal + adjustResize).
    // iOS: keyboardWillShow/Hide (resize yok, kendimiz hesaplarız).
    const showEvent = Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow";
    const hideEvent = Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide";
    listeners.push(
      Keyboard.addListener(
        showEvent,
        (e: { endCoordinates: { height: number } }) =>
          applyKb(Number(e.endCoordinates?.height) || 0),
      ),
      Keyboard.addListener(hideEvent, () => applyKb(0)),
    );
    return () => listeners.forEach((l) => l.remove());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // V83 (kullanıcı SS 12:04: kutu klavye ALTINDA kalıyor): itme
  // matematiği GÜÇLENDİRİLDİ — (1) resizeApplied yanlış pozitifse bile
  // (pencere ölçümü gecikirse) klavye yüksekliği EKLENİR: pencere küçük
  // görünse bile panel alt kenarı klavyenin ÜSTÜNDE kalacak kadar itilir;
  // (2) klavye açıkken bottomInset de eklenir — klavye bazı cihazlarda
  // nav bar üstünde değil ÜSTÜNE biner, kutu klavyenin alt kenarına
  // takılırdı (SS'de kutunun sadece üst şeridi görünüyordu). ESKİ:
  // resizeApplied ? 0 : kbHeight — çift itme korkusuyla çok az itiyordu.
  // YENİ: kbHeight + bottomInset HER ZAMAN tam itme; panel yüksekliği
  // zaten klavye dışı alana göre hesaplanıyor, taşma yok.
  const sheetBottom =
    kbHeight > 0 ? kbHeight + bottomInset : bottomInset;
  // V92 (kullanıcı isteği: 'küçük çizgiyi yukarı çektim tam ekran olmadı,
  // tıkladım tam ekran olmadı'): tutamaç (grabber) artık HEM tıklanabilir
  // HEM sürüklenebilir — ikisi de paneli TAM EKRAN yapar (görünür alanın
  // ~%94'ü; klavye açıkken klavye üstü alan). Açıkken tutamacın üst
  // ucundaki ✕ ile veya tutamacı AŞAĞI çekerek normal yüksekliğe dönülür.
  const [expanded, setExpanded] = useState(false);
  const expandedHeight = Math.max(
    sheetHeight,
    Math.round(visibleHeight * 0.94) - Math.round(sheetBottom),
  );
  const grabberResponder = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponder: () => true,
        onMoveShouldSetPanResponder: (_e, g) => Math.abs(g.dy) > 6,
        onPanResponderRelease: (_e, g) => {
          // Tıklama (küçük hareket) veya yukarı çekme → tam ekran.
          // Açıkken belirgin aşağı çekme → normale dön.
          if (expanded ? g.dy > 24 : g.dy > -12) {
            if (expanded) setExpanded(false);
          } else {
            setExpanded(true);
          }
        },
      }),
    [expanded],
  );
  return (
    <Modal transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={s.ttSheetDim}>
        <Pressable
          accessibilityLabel="Pencereyi kapat (arka alan)"
          style={{ flex: 1 }}
          onPress={onClose}
        />
        {/* V79: marginBottom ile panel klavye kadar YUKARI İTİLİR —
            yükseklik kısmak yetmez, alt kenarın klavyenin üstüne
            OTURMASI gerekir. Klavye kapalıyken alt safe-area payı.
            V92: expanded ise yükseklik TAM EKRAN (aşağıdaki marginBottom
            korunur — klavye açıkken bile alt kenar doğru yerde). */}
        <View
          style={[
            s.ttSheetPanel,
            {
              height: expanded ? expandedHeight : sheetHeight,
              marginBottom: sheetBottom,
            },
          ]}
        >
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={expanded ? "Yorumları küçült" : "Yorumları tam ekrana aç"}
            hitSlop={{ top: 12, bottom: 12, left: 40, right: 40 }}
            onPress={() => setExpanded((v) => !v)}
          >
            <View style={s.ttSheetGrabber} {...(grabberResponder?.panHandlers || {})} />
          </Pressable>
          <View style={s.ttSheetHeader}>
            <View style={{ width: 40 }} />
            <Text style={s.ttSheetTitle}>{title}</Text>
            <Pressable
              accessibilityLabel="Pencereyi kapat"
              accessibilityRole="button"
              hitSlop={12}
              onPress={() => {
                // V92: tam ekran modu kapanışta sıfırlanır — bir sonraki
                // açılış normal ~%72 yükseklikle başlar.
                setExpanded(false);
                onClose();
              }}
              style={s.ttSheetClose}
            >
              <Text style={s.ttSheetCloseIcon}>✕</Text>
            </Pressable>
          </View>
          {/* V78: eski kaçınma katmanı kaldırıldı — panel yüksekliği zaten
              klavye dışı alanı temel aldığı için ekstra katman çifte kaymaya
              yol açıyordu. İçerik artık doğrudan yerleşir. */}
          {children}
        </View>
      </View>
    </Modal>
  );
}

function CommentThread({
  token,
  item,
  postId,
  canDeleteOthers,
  commentsClosed,
  autoOpenId,
  pendingReply,
  isReply,
  replyTargetName,
  onChange,
  onReply,
  onProfile,
  onCountChange,
}: {
  token: string;
  item: api.SocialComment;
  postId: number;
  canDeleteOthers: boolean;
  commentsClosed: boolean;
  autoOpenId?: number | null;
  pendingReply?: api.SocialComment | null;
  isReply?: boolean;
  replyTargetName?: string;
  onChange: (c: api.SocialComment | null, id: number) => void;
  onReply: (id: number, name: string) => void;
  onProfile: (id: number, name: string) => void;
  onCountChange: (count: number) => void;
}) {
  const [editing, setEditing] = useState(false),
    [editText, setEditText] = useState(item.text);
  const [open, setOpen] = useState(false),
    [replies, setReplies] = useState<api.SocialComment[]>([]),
    // V89: Instagram düzeni — görünen yanıt sayısı bütçe dolana kadar
    // büyür; uzun yanıt 3-4, kısa yanıt 8 sığar (kullanıcı isteği).
    [visibleCount, setVisibleCount] = useState(0),
    [next, setNext] = useState<number | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const replyGeneration = useRef(0), replyLock = useRef(false), commentEditLock = useRef(false), commentDeleteLock = useRef(false);
  const autoOpened = useRef(false);
  // V89: more() içinde en güncel replies değerini okumak için ref —
  // await sonrası setReplies eski closure'a bakmasın.
  const repliesRef = useRef<api.SocialComment[]>([]);
  // V80: sıfırlama yalnızca YENİ bir yorum satırına geçişte yapılır. Yanıt
  // gönderilip listede reply_count artınca (Instagram davranışı) AÇIK thread
  // KAPANMAZ — açık kalır, yeni yanıt kökün altında görünür. useLayout/
  // sayı değişimini tetikten çıkarmak için bağımlılık item.id'dedir.
  const resetKey = `${token}|${postId}|${item.id}`;
  const lastResetKey = useRef(resetKey);
  useEffect(() => {
    if (lastResetKey.current === resetKey) return;
    lastResetKey.current = resetKey;
    replyGeneration.current++;
    replyLock.current = false;
    setBusy(false);
    setReplies([]);
    repliesRef.current = [];
    setVisibleCount(0);
    setNext(null);
    setOpen(false);
    return () => {
      replyGeneration.current++;
      replyLock.current = false;
    };
  }, [resetKey]);
  // V77: yanıt gönderildikten sonra bu kök yorumun thread'i otomatik açılır —
  // yanıt "rastgele ayrı yorum" gibi değil, ana yorumun altında görünür.
  // V80: reply_count arttığında da açık kalır (yeni yanıt eklenince liste
  // yenilenir ama açık thread sıfırlanmaz — "yanıtları tekrar aç" yok).
  useEffect(() => {
    if (autoOpenId === item.id && !autoOpened.current && item.reply_count > 0) {
      autoOpened.current = true;
      setOpen(true);
      void more();
    }
  }, [autoOpenId, item.id, item.reply_count]);
  // V88: İYİMSER YANIT — bu köke yeni gönderilen yanıt (pendingReply)
  // sunucudan more() listesi gelmeden ÖNCE anında thread içinde görünür
  // (kullanıcı: 'yanıt anında gözükmüyor'). more() sonuçlandığında aynı
  // kimlik listede varsa iyimser satır zaten erir (birleşme); yoksa
  // kalıcı gerçek satırla değişir. Yanıt DENETİMDE (PENDING) ise
  // gösterilmez — sahte içerik görünmesin.
  useEffect(() => {
    if (
      pendingReply &&
      pendingReply.parent_id === item.id &&
      pendingReply.status === "PUBLISHED" &&
      !replies.some((r) => r.id === pendingReply.id)
    ) {
      const merged = repliesRef.current.some((r) => r.id === pendingReply.id)
        ? repliesRef.current
        : [...repliesRef.current, pendingReply];
      repliesRef.current = merged;
      setReplies(merged);
      // V89→V91: iyimser yanıt eklenince görünür sayı en az bu yanıtı
      // kapsasın (son yanıt hiçbir koşulda gizli kalmaz).
      setVisibleCount((v) => Math.max(v, merged.length));
      setOpen(true);
    }
  }, [pendingReply, item.id]);
  // V91 (kullanıcı isteği) + V91-düzeltme: SONSUZ OTOMATİK SAYFA AKIŞI —
  // thread açıkken bütçeye sığan kadar yanıt OTOMATİK görünür; gizli
  // kalanlar 'Diğer yanıtları gör (N)' ile alan-kadar bölüm hâlinde açılır
  // (tek tek değil). Fetch edilen sayfanın TAMAMI görünür olunca VE
  // sunucuda başka sayfa varsa (next) yeni sayfa KENDİLİĞİNDEN çekilir.
  // Dev 'Daha fazla yanıt yükle' düğmesi YOKTUR (kullanıcı isteği).
  // İki kollu çalışır: (a) görünen == fetch edilen ('Diğer yanıtları gör'
  // ile sayfanın tamamı açıldı) → yeni sayfa çek; (b) fetch edilen >
  // görünen (silme sonrası bolluk) → bütçeyle yeniden hesapla. Böylece
  // satır silinince alttaki gizli yanıtlar kendiliğinden yukarı kayar;
  // sayfa bittiğinde (next=null) akış durur. more() kendi
  // autoVisibleCount'unu yapar — (a) kolunda ikinci hesap gerekmez.
  useEffect(() => {
    if (!open) return;
    // (b) fetch edilen ama görünmeyen kalan var: alan boşaldı, yeniden doldur.
    if (visibleCount < replies.length) {
      try {
        const refit = autoVisibleCount({
          totalCount: replies.length,
          heights: replies.map((c) => estimateReplyRowHeight((c.text || "").length, { hasReplyTo: !!c.reply_target_name })),
          budget: budgetForWindow(Dimensions.get("window").height),
          visibleCount, // hiçe azaltma koruması: elle açılan kapanmaz
        });
        if (refit.visibleCount > visibleCount) setVisibleCount(refit.visibleCount);
      } catch { /* tahmin atarsa sessizce boşver — yanıt kaybolmaz */ }
    }
    // (a) görünen her şey tam görünüyor ve sayfa var: yeni sayfayı çek.
    if (!busy && next && visibleCount >= replies.length) {
      void more();
    }
    // V92 PREFETCH (kullanıcı: 'diğer yanıtı göster tuşuna tıklayınca
    // GEÇ açılıyor'): gizli kalan son 2 satıra yaklaşınca SONRAKİ sayfa
    // ARKA PLANDA çekilir — kullanıcı 'Diğer yanıtları gör'e bastığında
    // satırlar çoğu zaman zaten RAM'dedir, basış ANINDA görünür. Görsel
    // spinner YOK (sessiz); yalnızca fetch sonrası gerçek yüklemede
    // gösterilir. autoVisibleCount ilk açılışta da bu kolu tetikler:
    // açılış sayfası görünür kalırken 2. sayfa arka planda hazır olur.
    else if (
      !busy &&
      next &&
      replies.length - visibleCount <= 2 &&
      replies.length > 0
    ) {
      void more();
    }
  }, [open, busy, next, visibleCount, replies.length]);
  // V77: profil tıklama sözleşmesi — doğrulanmış uzmanSA uzman profili açılır;
  // doğrulanmamış kullanıcıDA "uzman unvanlarına sahip değil" bilgilendirme
  // mesajı çıkar, yorum satırı tıklanabilir ama sessiz kalmaz.
  function openProfile() {
    if (item.author_verified) {
      onProfile(item.author_id, item.author_name);
    } else {
      Alert.alert(
        "Uzman profili yok",
        `${item.author_name} adlı kullanıcı Dental AI uzman unvanlarından birine sahip değil; yalnızca üye profil bilgisi mevcut.`,
      );
    }
  }
  async function more() {
    if (replyLock.current) return;
    replyLock.current = true;
    const request = replyGeneration.current;
    setBusy(true);
    try {
      // V92 (kullanıcı: "diğer yanıtı göster tuşuna tıklayınca geç açılıyor"):
      // sayfa 10 yerine 30 (REPLY_PAGE_LIMIT) — basış başına yeni fetch
      // tetiklenmez; ayrıca thread açıkken son 2 görünen satıra yaklaşınca
      // SONRAKİ sayfa arka planda prefetch edilir (aşağıdaki effect).
      const page = await api.getComments(token, postId, next || 0, item.id, REPLY_PAGE_LIMIT);
      if (request !== replyGeneration.current) return;
      const merged = [
        ...repliesRef.current,
        ...page.items.filter((x) => !repliesRef.current.some((y) => y.id === x.id)),
      ];
      repliesRef.current = merged;
      setReplies(merged);
      // V91-düzeltme: görünen sayı SABİT DEĞİL — autoVisibleCount bölüm
      // alanına sığan KADARINI otomatik gösterir (kısa yanıtta 8, uzun
      // yanıtta 3-4; 'Daha fazlasını gör (4→3→2→1)' kademeli sayacı kalktı).
      // Fonksiyonel set + floor (prev): mevcut görünürlük ASLA KÜÇÜLMEZ —
      // sonsuz-akış (a) kolu yeni sayfa çektiğinde açılmış satırlar
      // kapanmaz; yeni sayfanın satırları 'Diğer yanıtları gör (N)'
      // ardında bekler. İlk açılışta prev=0 → SAF bütçe kadar görünür.
      // SAVUNMA: yükseklik tahmini/bütçe hesabı herhangi bir sebeple
      // atarsa (eksik mock, cihaz tuhaflığı) FALLBACK olarak fetch
      // edilenlerin TÜMÜ gösterilir — yanıt asla KAYBOLMAZ (kullanıcının
      // asıl şikâyeti buydu).
      setVisibleCount((prev) => {
        let expandedCount = merged.length;
        try {
          const expanded = autoVisibleCount({
            totalCount: merged.length,
            heights: merged.map((c) => estimateReplyRowHeight((c.text || "").length, { hasReplyTo: !!c.reply_target_name })),
            budget: budgetForWindow(Dimensions.get("window").height),
            visibleCount: prev, // V91-düzeltme: hiçe azaltma koruması
          });
          if (Number.isSafeInteger(expanded?.visibleCount) && expanded.visibleCount > 0) {
            expandedCount = expanded.visibleCount;
          }
        } catch {
          expandedCount = merged.length;
        }
        return expandedCount;
      });
      // Reply cursors advance by comment ID; reject repeated or invalid pages.
      setNext(
        page.next_cursor !== null &&
        Number.isSafeInteger(page.next_cursor) &&
        page.next_cursor > 0 &&
        (!next || page.next_cursor > next)
          ? page.next_cursor
          : null,
      );
      setOpen(true);
    } catch (e) {
      if (request === replyGeneration.current) setError(message(e));
    } finally {
      if (request === replyGeneration.current) {
        replyLock.current = false;
        setBusy(false);
      }
    }
  }
  async function like() {
    if (busy) return;
    setBusy(true);
    try {
      const result = await api.setCommentLike(token, item.id, !item.liked);
      onChange({ ...item, ...result }, item.id);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function menu() {
    const remove = () => {
      // V88: sahibi menüsünde kopyala burada sunulur — ana menüde Düzenle+
      // Sil zaten 2 fiilî buton; Android Alert 3 buton sınırı nedeniyle
      // kopyalama Sil onay adasında yer alır (Vazgeç / Metni kopyala / Sil).
      Alert.alert("Yorum silinsin mi?", "Bu işlem geri alınamaz.", [
        { text: "Vazgeç", style: "cancel" },
        {
          text: "Kopyala",
          onPress: () => {
            void Clipboard.setStringAsync(item.text).then(() => {
              if (Platform.OS === "android") {
                ToastAndroid.show("Yorum metni kopyalandı.", ToastAndroid.SHORT);
              } else {
                Alert.alert("Kopyalandı", "Yorum metni panoya kopyalandı.");
              }
            });
          },
        },
        {
          text: "Sil",
          style: "destructive",
          onPress: async () => {
            if (commentDeleteLock.current) return;
            commentDeleteLock.current = true;
            setBusy(true);
            try {
              const result = await api.deleteComment(token, item.id);
              onChange(null, item.id);
              onCountChange(result.comment_count);
            } catch (e) {
              setError(message(e));
            } finally {
              commentDeleteLock.current = false;
              setBusy(false);
            }
          },
        },
      ]);
    };
    // V88 (kullanıcı: 'yanıtları tek başına kaydıramıyorum'): yorum/yanıt
    // metnini panoya kopyalar — tek başına saklamanın (TikTok 'Kaydet'
    // paritesi) güvenli karşılığı. Android Alert EN FAZLA 3 buton gösterir
    // (RN kısıtı; mevcut sözleşme testi bunu koruyor) — kopyalama bu
    // yüzden ANA menüde değil, ikinci aşamada verilir: ana menüde 'Kopyala'
    // yok, kopyalamak için satırın ··· menüsündeki 'Metni kopyala' seçeneği
    // alt Alert'te sunulur. Sahibi olmayan yorumda: Vazgeç / Metni kopyala /
    // Bildir (3). Sahibinde: Vazgeç / Metni kopyala / Düzenle + Sil 4 olur —
    // Sil onay Alert'i zaten ayrı; bu yüzden sahibi menüsünde kopyala
    // BİRINCI onay adasında değil, Sil onayının yanında ikincil olarak
    // sunulur. Basit ve kısıta uyan düzen: kopyala daima İLK fiilî buton,
    // düzenle/sil/bildir koşullara göre en fazla 2 adet daha.
    const copyAction = {
      text: "Kopyala",
      onPress: () => {
        void Clipboard.setStringAsync(item.text).then(() => {
          if (Platform.OS === "android") {
            ToastAndroid.show("Yorum metni kopyalandı.", ToastAndroid.SHORT);
          } else {
            Alert.alert("Kopyalandı", "Yorum metni panoya kopyalandı.");
          }
        });
      },
    };
    const actions = [
      { text: "Vazgeç", style: "cancel" as const },
      ...(item.owned && !commentsClosed
        ? [
            {
              text: "Düzenle",
              onPress: () => {
                setEditText(item.text);
                setEditing(true);
              },
            },
          ]
        : []),
      ...(item.owned || canDeleteOthers
        ? [{ text: "Sil", style: "destructive" as const, onPress: remove }]
        : []),
      // V88: kopyalama ANA menüde yalnızca Sil YOKSA (sahibi olmayan normal
      // üye) görünür → Vazgeç / Metni kopyala / Bildir = 3 buton. Sil varsa
      // (sahibi veya gönderi sahibi) ana menü zaten 2 fiilî butonla dolu;
      // kopyalama Sil onay adasında sunulur (Vazgeç / Metni kopyala / Sil).
      ...(!item.owned && !canDeleteOthers
        ? [copyAction,
            {
              text: "Bildir",
              onPress: () => {
                api
                  .reportSocial(token, "COMMENT", item.id)
                  .then(() => Alert.alert("Bildirim alındı"))
                  .catch((e) => setError(message(e)));
              },
            },
          ]
        : []),
      ...(!item.owned && canDeleteOthers
        ? [
            {
              text: "Bildir",
              onPress: () => {
                api
                  .reportSocial(token, "COMMENT", item.id)
                  .then(() => Alert.alert("Bildirim alındı"))
                  .catch((e) => setError(message(e)));
              },
            },
          ]
        : []),
    ];
    Alert.alert("Yorum işlemleri", "", actions);
  }
  return (
    <View style={s.comment}>
      {/* V76: TikTok birebir yorum satırı — solda yuvarlak avatar; sağında
          üstte kalın gri küçük kullanıcı adı, altında siyah yorum metni,
          meta satırı (zaman · Yanıtla); EN SAĞDA dikey outline kalp + sayı.
          V77: profile tıklama — doğrulanmış UZMANSA uzman profili açılır;
          değilse bu kullanıcı uzman unvanlarına sahip DEĞİLDİR bilgilendirme
          mesajı çıkar (kullanıcı isteği; tıkla-yanıt ver davranışı). */}
      <View style={s.ttCommentRow}>
        <Pressable
          accessibilityLabel={`${item.author_name} profili`}
          onPress={() => openProfile()}
        >
          {item.author_photo ? (
            <Image
              source={api.socialImageSource(item.author_photo, token)}
              style={isReply ? s.ttAvatarReply : s.ttAvatar}
            />
          ) : (
            <View style={[isReply ? s.ttAvatarReply : s.ttAvatar, s.ttAvatarPlaceholder]}>
              <Text style={s.ttAvatarLetter}>{item.author_name[0] || "?"}</Text>
            </View>
          )}
        </Pressable>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Pressable onPress={() => openProfile()}>
            <Text style={s.ttAuthor} numberOfLines={1}>
              {item.author_name}
              {item.author_verified ? " ✓" : ""}
            </Text>
          </Pressable>
          {/* V78/V80: yanıt satırında TikTok "Yanıt → hedef" göstergesi —
              DOĞRUDAN yanıtlanan kişinin adı. Sunucu reply_to_user_id
              üzerinden reply_target_name üretir; yanıtların yanıtına yanıt
              verilirken hedef artık kök sahibi değil yanıtlanan yanıtı
              yazan kişidir (V79 öncesi kök sahibi görünüyordu — yanlış
              kişi seçimi şikâyetinin kökü). Eski satırlarda alan yoktur:
              gösterim geriye dönük olarak yorumun görünen hedefi olur. */}
          {isReply && (
            <Text style={s.ttReplyTo} numberOfLines={1}>
              Yanıt → {item.reply_target_name || replyTargetName}
            </Text>
          )}
          <Text selectable={false} style={s.ttText}>
            {item.text}
          </Text>
          {item.status !== "PUBLISHED" && (
            <Text style={s.meta}>İnceleme durumu: {(() => { const m: any = (item as any).moderation; return m?.wait_type === "OWNER_CHANGES" ? "Düzenleme gerekli" : item.status === "PENDING" ? (m?.state === "FAILED" ? (m?.retryable ? "Otomatik kontrol yeniden denenecek" : "Yönetici müdahalesi gerekiyor") : "İnceleme bekliyor") : "Yayınlanmadı"; })()}</Text>
          )}
          <View style={[s.row, { marginTop: 6, alignItems: "center" }]}>
            <Text style={s.ttMeta}>{tiktokAgeLabel(item.created_at)}</Text>
            {item.status === "PUBLISHED" && !commentsClosed && (
              // V85: Yanıtla yanıtlanan yorumun KENDİSİNİ taşır (item.id) —
              // kök değil. Sunucu (V80 port backend'i) parent_id'yi yanıta
              // verilen yorum olarak alır, kökü kendisi çözümler ve
              // reply_to_user_id'yi DOĞRUDAN yanıtlanan kişiden üretir.
              // Eski istemcilerde parent_id||id gönderilirdi → bir yanıtın
              // yanıtına yanıt verildiğinde hedef KÖK sahibi görünürdü
              // (Mehmet→Ceylan→Faruk zincirinde Faruk'un satırı
              // "Yanıt → Mehmet" derdi — Ceylan diyeceği yerde).
              <Pressable onPress={() => onReply(item.id, item.author_name)}>
                <Text style={s.ttReply}>Yanıtla</Text>
              </Pressable>
            )}
            <Pressable accessibilityLabel="Yorum işlemleri" onPress={menu} hitSlop={8}>
              <Text style={s.ttMeta}>···</Text>
            </Pressable>
          </View>
          <Text style={s.error}>{error}</Text>
          {!item.parent_id && item.reply_count > 0 && (
            <Pressable
              disabled={busy}
              onPress={() =>
                open
                  ? setOpen(false)
                  : replies.length
                    ? setOpen(true)
                    : void more()
              }
            >
              <Text style={s.ttSeeReplies}>
                {`— ${item.reply_count} yanıtı görüntüle ${open ? "⌃" : "⌄"}`}
              </Text>
            </Pressable>
          )}
        </View>
        <View style={s.ttLikeRail}>
          <Pressable disabled={busy || item.status !== "PUBLISHED"} onPress={() => void like()} hitSlop={10}>
            <Text style={item.liked ? s.ttHeartActive : s.ttHeart}>{item.liked ? "♥" : "♡"}</Text>
          </Pressable>
          <Text style={s.ttLikeCount}>{item.like_count}</Text>
        </View>
      </View>
      {open && (
        <View style={s.ttReplies}>
          {replies.slice(0, visibleCount).map((c) => (
            <CommentThread
              key={c.id}
              token={token}
              item={c}
              postId={postId}
              canDeleteOthers={canDeleteOthers}
              commentsClosed={commentsClosed}
              isReply
              replyTargetName={item.author_name}
              onProfile={onProfile}
              onReply={onReply}
              onChange={(v, id) => {
                const nextReplies = repliesRef.current.some((x) => x.id === id)
                  ? v
                    ? repliesRef.current.map((x) => (x.id === id ? v : x))
                    : repliesRef.current.filter((x) => x.id !== id)
                  : repliesRef.current;
                if (nextReplies === repliesRef.current) return;
                repliesRef.current = nextReplies;
                setReplies(nextReplies);
                // V89: satır silinirse görünürlük taşmasın (fetch edilen
                // sayfayı aşamaz zaten clamp eder, silinmede kısalmalı).
                setVisibleCount((k) => Math.min(k, nextReplies.length));
              }}
              onCountChange={onCountChange}
            />
          ))}
          {/* V91-düzeltme (kullanıcı: 'diğer yanıtları gör kısmını niye
              kaldırıyorsun — 500 yanıt olsa hepsi ekranda mı duracak'):
              fetch edilen ama bütçe dışı kalan yanıtlar için 'Diğer
              yanıtları gör (N)' GERİ GELDİ. Basınca TEK TEK değil, yine
              bölüm alanına (bütçeye) sığan kadar açılır (expandVisible);
              açılan satırlar asla kapanmaz. Sayfanın TAMAMI görünür olunca
              sonsuz-akış effect'i yeni sayfayı kendiliğinden çeker (alttaki
              spinner) — 500 yanıt hiçbir zaman hepsi birden ekrana gelmez. */}
          {replies.length > visibleCount && (
            <Pressable
              disabled={busy}
              accessibilityRole="button"
              accessibilityLabel="Diğer yanıtları göster"
              onPress={() => {
                // V92 HIZ (kullanıcı: 'geç açılıyor'): fetch edilmiş gizli
                // satırlar ANINDA açılır (expandVisible — asgari 3 adım,
                // bütçe kadar; ağ beklemesi YOK). Sunucudaki sayfa tükendi-
                // yse (next kalmadı VE kalan<=2) daha fazlası arka planda
                // çekilir; buton bu kez kalan sayacı gösterir.
                const expanded = expandVisible({
                  visibleCount,
                  totalCount: replies.length,
                  heights: replies.map((c) => estimateReplyRowHeight((c.text || "").length, { hasReplyTo: !!c.reply_target_name })),
                  budget: budgetForWindow(Dimensions.get("window").height),
                });
                setVisibleCount(expanded.visibleCount);
              }}
            >
              <Text style={s.ttSeeReplies}>{`Diğer yanıtları gör (${replies.length - visibleCount}) ⌄`}</Text>
            </Pressable>
          )}
          {/* V92 (kullanıcı isteği: 'yorumlar kısmında en sonda yanıtları
              gizle gelsin Instagram'daki gibi'): tüm fetch edilen yanıtlar
              görünürken thread sonunda gizleme düğmesi — basınca thread
              kapanır (açılıştaki özet görünüme döner). Instagram'daki
              'yorumları gizle' davranışının yanıtlar karşılığı. */}
          {open && visibleCount >= replies.length && replies.length > 0 && (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Yanıtları gizle"
              onPress={() => {
                setVisibleCount(0);
                setOpen(false);
              }}
            >
              <Text style={s.ttSeeReplies}>Yanıtları gizle ⌃</Text>
            </Pressable>
          )}
          {busy && next !== null && (
            <View style={{ paddingVertical: 8, alignItems: "center" }}>
              <ActivityIndicator size="small" />
            </View>
          )}
        </View>
      )}
      {editing && (
        <Sheet
          title="Yorumu düzenle"
          onClose={() => {
            if (busy || commentEditLock.current) return;
            if (editText !== item.text) {
              Alert.alert("Değişiklikler kaydedilmedi", "Yorumdaki değişiklikleri silmek istiyor musunuz?", [
                { text: "Düzenlemeye devam et", style: "cancel" },
                { text: "Değişiklikleri sil", style: "destructive", onPress: () => setEditing(false) },
              ]);
            } else setEditing(false);
          }}
        >
          <View style={s.pad}>
            <TextInput
              accessibilityLabel="Yorumu düzenle"
              multiline
              maxLength={1500}
              value={editText}
              onChangeText={setEditText}
              editable={!busy}
              style={[s.input, { minHeight: 120 }]}
            />
            <Text style={s.error}>{error}</Text>
            <Button
              title={busy ? "Kaydediliyor…" : "Kaydet"}
              disabled={busy || !editText.trim()}
              onPress={async () => {
                if (commentEditLock.current || !editText.trim()) return;
                commentEditLock.current = true;
                setBusy(true);
                try {
                  const next = await api.patchComment(token, item, editText.trim());
                  onChange(next, item.id);
                  if (typeof next.comment_count === "number" && Number.isSafeInteger(next.comment_count)) {
                    onCountChange(next.comment_count);
                  }
                  setEditing(false);
                  setError("");
                } catch (e) {
                  setError(message(e));
                } finally {
                  commentEditLock.current = false;
                  setBusy(false);
                }
              }}
            />
          </View>
        </Sheet>
      )}
    </View>
  );
}
function Comments({
  token,
  userId,
  post,
  onClose,
  onProfile,
  onCountChange,
}: {
  token: string;
  userId: number;
  post: api.SocialPost;
  onClose: () => void;
  onProfile: (id: number, name: string) => void;
  onCountChange: (postId: number, count: number) => void;
}) {
  const [items, setItems] = useState<api.SocialComment[]>([]),
    // V88: son gönderilen yanıt — ilgili kök thread'inde iyimser görünür.
    [pendingReply, setPendingReply] = useState<api.SocialComment | null>(null),
    [next, setNext] = useState<number | null>(null),
    [commentCount, setCommentCount] = useState(post.comment_count),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    // V81 (repoya alındı): liste yükleme hatası AYRI durum — yazma kutusunun
    // üstünde değil LİSTENİN üstünde görünür; "Henüz yorum yok." yanlış bilgi
    // olur (SS'lerde "7 yorum" başlığıyla birlikte görünüyordu).
    [loadError, setLoadError] = useState(""),
    [parent, setParent] = useState<number | undefined>(),
    // V78: yanıt hedefi İSİMLE gösterilir ("Yanıt: {ad} · İptal") —
    // "Yanıt #3" gibi isimsiz indeks yerine TikTok'taki gibi kime yanıt
    // verildiği görülür. Yanıtla'ya basınca input otomatik odaklanır.
    [replyTo, setReplyTo] = useState<{ id: number; name: string } | null>(null),
    composerInput = useRef<TextInput>(null),
    lock = useRef(false),
    commentLoadGeneration = useRef(0),
    // Keep the exact pagination request that owns the lease. A first-page
    // refresh invalidates an older page request without letting its finally
    // block release a newer page request's lock.
    commentPageRequest = useRef<number | null>(null);
  const d = useDraft(userId, `comment.${post.id}`);
  const load = useCallback(
    async (after = 0) => {
      if (after && commentPageRequest.current !== null) return;
      const request = ++commentLoadGeneration.current;
      if (after) commentPageRequest.current = request;
      else commentPageRequest.current = null;
      setBusy(true);
      setLoadError("");
      try {
        // V81 (repoya alındı): sunucu geçici 5xx'inde (Render deploy arası,
        // aşırı yük) liste KENDİLİĞİNDEN iyileşir — 2. deneme 2.5 sn sonra
        // gelir; kalıcı hata varsa "Yorumlar yüklenemedi." + Tekrar dene
        // görünür. Sosyal istek katmanı zaten uç/yedek denemesi yapıyor;
        // bu üst katmandır.
        let page: Awaited<ReturnType<typeof api.getComments>> | null = null;
        let lastError: unknown = null;
        for (let attempt = 0; attempt < 2; attempt++) {
          if (request !== commentLoadGeneration.current) return;
          try {
            page = await api.getComments(token, post.id, after);
            break;
          } catch (e) {
            lastError = e;
            const status = (e as { status?: number })?.status ?? 0;
            const transient =
              status === 408 || status === 429 || (status >= 500 && status < 600);
            if (!transient || attempt === 1) break;
            await new Promise((r) => setTimeout(r, 2500));
          }
        }
        if (!page) throw lastError;
        if (request !== commentLoadGeneration.current) return;
        setItems((v) =>
          after
            ? [...v, ...page.items.filter((x) => !v.some((y) => y.id === x.id))]
            : page.items,
        );
        // A non-advancing cursor would otherwise keep requesting the same page.
        setNext(
          page.next_cursor !== null &&
          Number.isSafeInteger(page.next_cursor) &&
          page.next_cursor > 0 &&
          (!after || page.next_cursor > after)
            ? page.next_cursor
            : null,
        );
        if (typeof page.comment_count === "number" && Number.isSafeInteger(page.comment_count) && page.comment_count >= 0) {
          setCommentCount(page.comment_count);
          onCountChange(post.id, page.comment_count);
        }
        setError("");
      } catch (e) {
        // V81 (repoya alındı): yükleme hatası LİSTENİN üstünde görünür;
        // "Henüz yorum yok." yalnız gerçekten boş liste için kalır.
        if (request === commentLoadGeneration.current) setLoadError(message(e));
      } finally {
        if (commentPageRequest.current === request) {
          commentPageRequest.current = null;
        }
        if (request === commentLoadGeneration.current) setBusy(false);
      }
    },
    [onCountChange, post.id, token],
  );
  useEffect(() => {
    commentPageRequest.current = null;
    void load();
    return () => {
      commentLoadGeneration.current++;
      commentPageRequest.current = null;
    };
  }, [load]);
  // V77: yanıt gönderildikten sonra ilgili ana yorumun thread'i OTOMATİK
  // açılır — yeni yanıt "rastgele ayrı yorum" gibi değil, ana yorumun
  // altında dikey çizgiyle iç içe görünür (TikTok'taki gibi).
  const autoOpenRef = useRef<number | null>(null);
  async function send() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      // V88: d.send, taslaktaki hedef kimliğini (v.link) sunucuya taşır —
      // backend yanıtsa kökünü kendisi çözümler ve döner. İstemci kökü
      // buradan tahmin ETMEZ (V87 hatası: draft.link yanıtın kendisiyse
      // kök sanılıyordu).
      const created = await d.send((v) =>
        api.createComment(
          token,
          post.id,
          v.text,
          v.id,
          v.link ? Number(v.link) : undefined,
        ),
      );
      if (typeof created.comment_count === "number" && Number.isSafeInteger(created.comment_count)) {
        setCommentCount(created.comment_count);
        onCountChange(post.id, created.comment_count);
      }
      // V88 (kullanıcı: 'yanıtım yorum gibi gitti, sonra kayboldu; yanıt
      // sayısı güncellenmedi'): V87'nin anında-ekleme mantığı yanıtları da
      // ÜST DÜZ LİSTEYE ekliyordu — parent_id'li bir yanıt üst listede
      // yoktur; liste yeniden yüklenince kaybolur, kökün "N yanıtı"
      // sayacı hiç artmaz. Doğru akış:
      //  (a) KÖK Kimliği daima sunucudan gelir: create response
      //      parent_id'si zaten KÖK kimliğidir (backend yanıtları tek
      //      seviyede saklar; yanıtsa kökü, değilse null). Taslaktaki
      //      hedef kimliği (draft.link) yanıtın KENDİSİ olabilir — kök
      //      değildir; kök çıkarmak için kullanılamaz (V87 hatası buydu).
      //  (b) YANIT üst listeye EKLENMEZ: autoOpenRef kökü işaret eder,
      //      CommentThread kökün altında açılır ve yanıt orada görünür.
      //  (c) Üst düzey yorum ise (parent_id === null) anında listeye
      //      girer (V87 davranışı korunur).
      const createdParentId =
        created.parent_id !== null && Number.isSafeInteger(created.parent_id)
          ? created.parent_id
          : null;
      const rootId = createdParentId ?? null;
      autoOpenRef.current = rootId;
      setParent(undefined);
      setReplyTo(null);
      if (createdParentId === null) {
        // Üst düzey yorum: anında listede (V87 sözleşmesi aynen).
        setItems((v) => (v.some((x) => x.id === created.id) ? v : [...v, created]));
      } else {
        // Yanıt: kök satırının sayaçlarını sunucu değerleriyle tazele ve
        // thread'i aç — yanıt (a) aşağıda autoOpen effect'inde more() ile
        // sunucudan çekilir (kesin sıra + kimlik) ya da (b) thread zaten
        // açıksa doğrudan görünecektir. Kökün reply_count'u sunucunun
        // döndürdüğü comment_count/post alanlarından değil, satırın kendi
        // sayacından +1 artar — kaybolma yok, çünkü satır listede kalır.
        setItems((v) =>
          v.map((x) =>
            x.id === createdParentId
              ? { ...x, reply_count: Math.max(0, Number(x.reply_count || 0) + 1) }
              : x,
          ),
        );
        // İyimser yanıt: ilgili kök thread'i anında göstersin (PENDING
        // yorumlar için pendingReply set edilmez — denetim sonrası görünür).
        if (created.status === 'PUBLISHED') setPendingReply(created);
      }
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  // V78: Yanıtla'ya basınca hedefi isimle hatırla ve input'u otomatik
  // odakla — klavye açılır, kullanıcı doğrudan yazmaya başlar (TikTok
  // davranışı; V77'de odak açılmıyordu, V76'da "mesaj kutusu açılıyordu").
  function beginReply(id: number, name: string) {
    if (d.draft.attempted) return;
    setParent(id);
    setReplyTo({ id, name });
    d.update({ link: String(id) });
    composerInput.current?.focus();
  }
  // V81 (repoya alındı): yanıt hedefinin GÖRÜNEN adı — (a) Yanıtla basılınca
  // seçilen ad; yoksa (b) taslaktaki hedef kimliğin listedeki satırından
  // çözülen yazar adı; o da yoksa boş ("Yanıt · İptal" kalır).
  const draftReplyId =
    d.draft.link && /^\d+$/.test(d.draft.link) ? Number(d.draft.link) : null;
  const replyToName = (
    replyTo?.name ||
    (draftReplyId !== null
      ? items.find((x) => x.id === draftReplyId)?.author_name
      : undefined) ||
    ""
  ).trim();
  return (
    <Sheet
      title={`${commentCount} yorum`}
      onClose={() => {
        if (!lock.current) onClose();
      }}
    >
      {/* V83 (kullanıcı SS 12:04): çİFT hata bloğu — üst bant +
          ListEmptyComponent'teki blok AYNI mesajı iki kez basıyordu
          ('Sunucu geçici...' + 'Yorumlar yüklenemedi' + 2 'Tekrar dene').
          Tek blok yeter: hata BANTTA gösterilir; liste boş durumunda yalnız
          kısa 'Yorumlar yüklenemedi.' metni kalır (buton bantta). */}
      {!!loadError && !busy && (
        <View style={s.ttLoadErrorBar}>
          <Text style={s.error} accessibilityRole="alert">
            {loadError}
          </Text>
          <Button title="Tekrar dene" disabled={busy} onPress={() => void load()} />
        </View>
      )}
      {/* V81 (repoya alındı): liste SINAIRLIDIR — flex:1 verilmezse çok
          yorumda liste içerik yüksekliğiyle uzayıp yazma alanını panelin
          ALTINDAN itiyordu (composer kaybolur). */}
      <FlatList
        style={s.ttCommentList}
        data={items}
        keyExtractor={(x) => String(x.id)}
        contentContainerStyle={s.pad}
        refreshing={busy}
        onRefresh={() => void load()}
        // V91 (kullanıcı isteği): 'Diğer yorumlar' düğmesi KALKTI — liste
        // sonuna yaklaşınca sonraki sayfa otomatik çekilir (TikTok/Instagram
        // sonsuz akışı). load(next) zaten çift isteği ve imleç tekrarını
        // reddediyor; burada yalnızca yaklaşım tetiği gerekir.
        onEndReached={() => {
          if (next && !busy) void load(next);
        }}
        onEndReachedThreshold={0.4}
        // V78: klavye açıkken liste öğesindeki Yanıtla tek dokunuşla çalışır
        // (klavye ilk dokunuşu "kapat" olarak yutuyordu).
        keyboardShouldPersistTaps="handled"
        renderItem={({ item }) => (
          <CommentThread
            token={token}
            item={item}
            postId={post.id}
            canDeleteOthers={post.owned}
            commentsClosed={post.comments_closed}
            autoOpenId={autoOpenRef.current}
            pendingReply={pendingReply}
            onProfile={onProfile}
            onCountChange={(count) => onCountChange(post.id, count)}
            onReply={(id, name) => beginReply(id, name)}
            onChange={(value, id) =>
              setItems((v) =>
                value
                  ? v.map((x) => (x.id === id ? value : x))
                  : v.filter((x) => x.id !== id),
              )
            }
          />
        )}
        ListEmptyComponent={
          // V83: hata ZATEN bantta gösteriliyor (Tekrar dene butonu orada) —
          // burada ikinci bir buton daha basılmaz (SS 12:04'teki çift hata
          // bloğunun ikincisi buydu). Yalnız kısa metin.
          busy ? (
            <Text style={s.meta}>Yükleniyor…</Text>
          ) : loadError ? (
            <Text style={s.meta}>Yorumlar yüklenemedi.</Text>
          ) : (
            <Text style={s.meta}>Henüz yorum yok.</Text>
          )
        }
        ListFooterComponent={
          // V91: 'Diğer yorumlar' düğmesi kalktı; sayfa varken küçük
          // arka plan yüklenme göstergesi kalır (sonsuz akış görsel geri bildirimi).
          next && busy ? (
            <View style={{ paddingVertical: 10, alignItems: "center" }}>
              <ActivityIndicator size="small" />
            </View>
          ) : null
        }
      />
      {/* V76: TikTok birebir alt yazma alanı — tek gri pill ("Yorum ekleyin..."
          placeholder), sağında gönderme aksiyonu; V77'de hızlı emoji satırı
          kullanıcı isteğiyle kaldırıldı. */}
      <View style={s.composer}>
        {/* V78: yanıt hedefi İSİMLE — "Yanıt: {ad} · İptal". V81 (repoya
            alındı): "Yanıt #12345" gibi HAM KİMLİKLER tamamen kalktı —
            hedef adı (a) Yanıtla basılınca seçilen ad, yoksa (b) taslakta
            saklanan hedef kimliğin listedeki satırından çözülen yazar adı,
            o da yoksa (c) yalnız "Yanıt" yazısıdır. Backend kimliği
            kullanıcıya asla görünmez; İptal yanıt modundan çıkıp odaklamayı
            bırakır. */}
        {(parent || d.draft.link) && (
          <Pressable
            disabled={d.draft.attempted}
            onPress={() => {
              setParent(undefined);
              setReplyTo(null);
              d.update({ link: "" });
            }}
          >
            <Text style={s.ttSeeReplies}>
              {replyToName ? `Yanıt: ${replyToName} · İptal` : "Yanıt · İptal"}
            </Text>
          </Pressable>
        )}
        <Text style={s.error}>{error || d.error}</Text>
        <View style={s.ttComposerRow}>
          <View style={s.ttComposerPill}>
            <TextInput
              accessibilityLabel="Yorum yaz"
              multiline
              maxLength={1500}
              placeholder={
                post.comments_closed ? "Yorumlar kapalı" : "Yorum ekleyin..."
              }
              placeholderTextColor="#8A8A8A"
              style={s.ttComposerInput}
              value={d.draft.text}
              editable={
                d.ready && !busy && !d.draft.attempted && !post.comments_closed
              }
              onChangeText={(text) => d.update({ text })}
              ref={composerInput}
            />
            <Pressable
              accessibilityLabel="Gönder"
              disabled={
                !d.ready ||
                busy ||
                !d.draft.text.trim() ||
                post.comments_closed
              }
              onPress={() => void send()}
            >
              <Text
                style={[
                  s.ttComposerSend,
                  (!d.ready || busy || !d.draft.text.trim() || post.comments_closed) &&
                    { opacity: 0.35 },
                ]}
              >
                Gönder
              </Text>
            </Pressable>
          </View>
        </View>
        {/* V77: hazır emoji şeridi kullanıcı isteğiyle kaldırıldı —
            TikTok'taki gibi yazma alanı yalnız gri pill + Gönder'den oluşur. */}
        {/* V84 (kullanıcı isteği, SS 12:39): "Taslağı sil" butonu yorum
            panelinin dibinde tam genişlikte gri blok olarak görünüyordu ve
            taslak yokken de yer kaplıyordu — KALDIRILDI. Başarısız gönderim
            taslağı kalmaya devam eder; kullanıcı metni gireç içinde elle
            temizler (girme alanı her zaman düzenlenebilir). Gönderi
            paylaş penceresindeki "Taslağı sil" (onay diyaloglu) yerinde
            kalır — yalnız buradan istendi. */}
      </View>
    </Sheet>
  );
}

function PostCard({
  token,
  userId,
  post,
  onUpdate,
  onComments,
  onProfile,
  onImage,
  onEdit,
  onFollow,
  onSupport,
  onLikers,
  showExpertActions,
}: {
  token: string;
  userId: number;
  post: api.SocialPost;
  onUpdate: (p: api.SocialPost | null) => void;
  onComments: () => void;
  onProfile: () => void;
  onImage: (media: api.SocialPost["media"], index: number) => void;
  onEdit: () => void;
  onFollow: (authorId: number, followed: boolean) => Promise<boolean>;
  onSupport: () => void;
  onLikers?: () => void;
  showExpertActions: boolean;
}) {
  const [busy, setBusy] = useState(false),
    [followBusy, setFollowBusy] = useState(false),
    [moderationBusy, setModerationBusy] = useState(false),
    [error, setError] = useState(""),
    // Instagram tarzı akış karuseli: tek görünen görsel + kaydırma + noktalar.
    [feedPage, setFeedPage] = useState(0),
    [feedWidth, setFeedWidth] = useState(0),
    feedRef = useRef<ScrollView | null>(null),
    lock = useRef(false),
    followLock = useRef(false),
    moderationLock = useRef(false);
  // V87 (kullanıcı: 'beğenme kaydetme bile çok yavaş, sitede hareket etmek
  // saatler sürüyor'): beğeni/kaydetme artık İYİMSER (optimistic) — tuşa
  // basıldığı AN sonuç ekrana yansır, sunucu isteği arka planda gider.
  // Sunucu onaylarsa kesin değerle düzeltilir; hata dönerse eski haline
  // GERİ ALINIR ve hata gösterilir. Bu, algılanan gecikmeyi sunucu
  // gidiş-dönüşünden UI anına indirir.
  const mutate = async (fn: () => Promise<api.SocialPost | null>) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      onUpdate(await fn());
      setError("");
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };
  // İyimser yerel geçiş: anında UI günceller; sunucu sonucu ile kesinleşir.
  const optimisticToggle = (
    optimistic: () => api.SocialPost,
    request: () => Promise<api.SocialPost | null>,
  ) => {
    if (lock.current || busy) return;
    const previous = post;
    onUpdate(optimistic()); // anında yansır — gidiş-dönüş beklenmez
    lock.current = true;
    setBusy(true);
    (async () => {
      try {
        onUpdate(await request());
        setError("");
      } catch (e) {
        onUpdate(previous); // hata: eski haline dön
        setError(message(e));
      } finally {
        lock.current = false;
        setBusy(false);
      }
    })();
  };
  async function refreshModeration() {
    if (!post.owned || moderationLock.current || busy || followBusy) return;
    moderationLock.current = true;
    setModerationBusy(true);
    setError("");
    try {
      const latest = await api.getPostModerationStatus(token, post.id);
      onUpdate({
        ...post,
        status: latest.status,
        version: latest.version,
        moderation: latest.moderation,
      });
    } catch (e) {
      setError(message(e));
    } finally {
      moderationLock.current = false;
      setModerationBusy(false);
    }
  }

  async function sharePost() {
    if (post.status !== "PUBLISHED") return;
    try {
      const url = api.socialPostUrl(post.author_id, post.id);
      // V80: paylaşılan içerik gönderi metni + bağlantı (kullanıcı SS
      // talebi). Oturum/uzman verisi, görsel blobu veya başka alan
      // PAYLAŞIMA GİRMEZ — yalnızca genel görünür metin ve genel URL.
      const excerpt = (post.text || "").trim().slice(0, 300);
      const message = excerpt
        ? `${excerpt}${excerpt.length < (post.text || "").trim().length ? "…" : ""}\n${url}`
        : url;
      await Share.share({ message, url, title: "Dental AI gönderisi" });
    } catch (e) {
      setError(message(e));
    }
  }
  async function toggleFollow() {
    if (followLock.current || busy) return;
    followLock.current = true;
    setFollowBusy(true);
    setError("");
    try {
      await onFollow(post.author_id, !post.author_followed);
    } catch (e) {
      setError(message(e));
    } finally {
      followLock.current = false;
      setFollowBusy(false);
    }
  }
  const [menuOpen, setMenuOpen] = useState(false);
  const menu = () => setMenuOpen(true);
  const choose = (action: () => void) => {
    setMenuOpen(false);
    action();
  };
  const coverMedia =
    post.link_url && post.cover_media_id
      ? post.media.find((item) => item.id === post.cover_media_id)
      : undefined;
  const gallery = post.media.filter(
    (item) => !(post.link_url && item.id === post.cover_media_id),
  );
  const createdAt = new Date(post.created_at);
  const createdAtLabel = Number.isNaN(createdAt.getTime())
    ? "Tarih bilinmiyor"
    : createdAt.toLocaleString("tr-TR", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
  return (
    <View style={s.card}>
      <View style={s.row}>
        <Pressable
          accessibilityLabel={`${post.author_name} profili`}
          onPress={onProfile}
          style={[s.row, { flex: 1 }]}
        >
          {post.author_photo ? (
            <Image
              source={api.socialImageSource(post.author_photo, token)}
              style={s.avatar}
            />
          ) : (
            <View style={[s.avatar, s.placeholder]}>
              <Text>{post.author_name[0]}</Text>
            </View>
          )}
          <View style={{ flex: 1 }}>
            <Text style={s.author}>{post.author_name}</Text>
            <Text style={s.verified}>✓ Mesleki belgesi doğrulanmış</Text>
            {!!post.author_specialty && (
              <Text style={s.meta}>{post.author_specialty}</Text>
            )}
            <Text style={s.meta}>{createdAtLabel}</Text>
          </View>
        </Pressable>
        {post.author_id !== userId &&
          typeof post.author_followed === "boolean" &&
          post.status === "PUBLISHED" && (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={post.author_followed ? "Takipten çık" : "Takip et"}
              accessibilityState={{ selected: post.author_followed }}
              disabled={busy || followBusy}
              onPress={() => void toggleFollow()}
              style={s.followButton}
            >
              <Text style={s.followButtonText}>
                {followBusy ? "…" : post.author_followed ? "Takip ediliyor" : "Takip et"}
              </Text>
            </Pressable>
          )}
        <Pressable
          accessibilityLabel="Gönderi işlemleri"
          disabled={busy || followBusy}
          onPress={menu}
        >
          <Text style={s.action}>•••</Text>
        </Pressable>
      </View>
      {post.pinned && <Text style={s.action}>📌 Sabit gönderi</Text>}
      <Text selectable={false} style={s.body}>
        {post.text}
      </Text>
      {gallery.length > 0 && (
        <View
          style={s.feedCarouselWrap}
          onLayout={(e) => setFeedWidth(e.nativeEvent.layout.width)}
        >
          <ScrollView
            ref={feedRef}
            horizontal
            pagingEnabled
            showsHorizontalScrollIndicator={false}
            onMomentumScrollEnd={(e) =>
              setFeedPage(
                Math.round(
                  e.nativeEvent.contentOffset.x /
                    (feedWidth || e.nativeEvent.layoutMeasurement.width || 1),
                ),
              )
            }
          >
            {gallery.map((item, index) => (
              <Pressable
                key={item.id}
                accessibilityRole="button"
                accessibilityLabel={`Gönderi görselini aç ${index + 1} / ${gallery.length}`}
                onPress={() => onImage(gallery, index)}
                style={{
                  width: feedWidth || "100%",
                  height: (feedWidth || 320) * 0.75,
                }}
              >
                <Image
                  source={api.socialImageSource(item.url, token)}
                  style={s.feedCarouselImage}
                  resizeMode="cover"
                />
              </Pressable>
            ))}
          </ScrollView>
          {gallery.length > 1 && (
            <>
              <View style={s.feedCount}>
                <Text style={s.feedCountText}>
                  {Math.min(feedPage, gallery.length - 1) + 1}/{gallery.length}
                </Text>
              </View>
              <View style={s.dotRow}>
                {gallery.map((item, i) => (
                  <View
                    key={item.id}
                    style={[
                      s.dot,
                      i === Math.min(feedPage, gallery.length - 1) && s.dotActive,
                    ]}
                  />
                ))}
              </View>
            </>
          )}
        </View>
      )}
      {!!post.link_url && (
        <Pressable
          accessibilityRole="link"
          accessibilityLabel="Bağlantı önizlemesi"
          onPress={() => {
            if (/^https:\/\//i.test(post.link_url!))
              void Linking.openURL(post.link_url!).catch((e) =>
                setError(message(e)),
              );
          }}
          style={s.previewCard}
        >
          {coverMedia?.url && (
            <Image
              source={api.socialImageSource(coverMedia.url, token)}
              style={s.previewImage}
              resizeMode="cover"
            />
          )}
          <View style={{ flex: 1 }}>
            <Text style={s.previewTitle} numberOfLines={2}>
              {post.preview?.title ||
                post.preview?.site_name ||
                post.preview?.domain ||
                post.link_url}
            </Text>
            {!!post.preview?.domain && (
              <Text style={s.previewMeta}>{post.preview.domain}</Text>
            )}
            {!!post.preview?.description && (
              <Text style={s.previewDescription} numberOfLines={3}>
                {post.preview.description}
              </Text>
            )}
          </View>
        </Pressable>
      )}
      {post.status !== "PUBLISHED" && (
        <View style={s.moderationBox}>
          <Text style={s.moderationTitle}>
            {post.moderation?.wait_type === "OWNER_CHANGES"
              ? "Düzenleme gerekli"
              : post.status === "PENDING"
                ? post.moderation?.state === "FAILED"
                  ? post.moderation.retryable
                    ? "Otomatik kontrol yeniden denenecek"
                    : "Yönetici müdahalesi gerekiyor"
                  : "İnceleme bekliyor"
                : "Yayınlanmadı"}
          </Text>
          <Text style={s.meta}>
            {post.moderation?.reason ||
              (post.status === "PENDING"
                ? "Gönderi yayınlanmadan önce inceleniyor."
                : "Gönderi yayınlanmadı.")}
          </Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Yayın durumunu yenile"
            disabled={moderationBusy || busy || followBusy}
            onPress={() => void refreshModeration()}
            style={s.moderationAction}
          >
            <Text style={s.moderationActionText}>
              {moderationBusy ? "Kontrol ediliyor…" : "Durumu yenile"}
            </Text>
          </Pressable>
        </View>
      )}
      <View style={s.row}>
        {/* V90 (kullanıcı isteği): kalp BEĞENMEYİ, sayaç BEĞENENLER LİSTESİNİ
            açar (Instagram tarzı). Kalp ile sayaç ayrı basılabilir alanlar;
            sayaca basmak beğeni durumunu DEĞİŞTİRMEZ. */}
        <View style={{ flexDirection: "row", alignItems: "center" }}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={post.liked ? "Beğenmekten vazgeç" : "Beğen"}
          disabled={busy || post.status !== "PUBLISHED"}
          onPress={() =>
            // V87 iyimser beğeni: kalp ANINDA dolar/boşalır; sunucu
            // arka planda onaylar, hata olursa geri alınır.
            optimisticToggle(
              () => ({
                ...post,
                liked: !post.liked,
                like_count: Math.max(0, post.like_count + (post.liked ? -1 : 1)),
              }),
              async () => ({
                ...post,
                ...(await api.setPostLike(token, post.id, !post.liked)),
              }),
            )
          }
        >
          <Text style={s.action}>{post.liked ? "♥" : "♡"}</Text>
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Beğenenler ${post.like_count}`}
          disabled={busy || !onLikers || post.status !== "PUBLISHED" || post.like_count === 0}
          onPress={onLikers}
          hitSlop={8}
        >
          <Text style={s.action}>{post.like_count}</Text>
        </Pressable>
        </View>
        {!post.comments_closed ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Yorumlar ${post.comment_count}`}
            disabled={busy || post.status !== "PUBLISHED"}
            onPress={onComments}
          >
            {/* V85: gönderi altındaki yorum göstergesi "Yorumlar · N" metni
                yerine Instagram'daki outline konuşma balonuna dönüşür —
                kalp ikonuyla aynı dil: ikon + sayı. Instagram'ın balonu
                yuvarlak köşeli kutu + köke dönen kuyruktur; rengi kalp
                ikonunun çizgi rengiyle aynı kalır. */}
            <View style={s.row}>
              <Svg width={18} height={18} viewBox="0 0 24 24" fill="none">
                <Path
                  d="M21 11.5c0 4.14-3.58 7.5-8 7.5-1.06 0-2.07-.2-3-.56-1.66.3-3.4.86-3.4.86s.86-1.74 1.1-3.23C6.64 14.52 5 13.18 5 11.5 5 7.36 8.58 4 13 4s8 3.86 8 7.5z"
                  stroke="#071B35"
                  strokeWidth={1.8}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              </Svg>
              <Text style={s.action}>{post.comment_count}</Text>
            </View>
          </Pressable>
        ) : (
          <Text style={s.meta}>Yorumlar kapalı</Text>
        )}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Gönderiyi paylaş"
          disabled={busy || post.status !== "PUBLISHED"}
          onPress={() => void sharePost()}
          hitSlop={8}
        >
          {/* V80: TikTok tarzı yatay EĞRİ paylaş oku (SS referans) —
              emoji yerine çizgi ikon; akademik yanıt satırıyla aynı. */}
          <ShareIcon size={20} color="#6B7A8F" />
        </Pressable>
        {/* V86: Instagram tarzı kaydet ikonu — EN SAĞDA (paylaş okundan
            sonra). Outline = kaydedilmemiş, dolu = kaydedilmiş. Kaydetme
            beğeniden bağımsızdır: sayaç yok, bildirim yok; gönderi
            "Kaydedilenler" listesine düşer. Uzman olmayan kullanıcılar da
            kaydedebilir (sunucu yalnızca oturum ister). */}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={post.bookmarked ? "Kaydedilenlerden çıkar" : "Gönderiyi kaydet"}
          disabled={busy}
          onPress={() =>
            // V87 iyimser kaydetme: bookmark ikonu ANINDA dolar/boşalır.
            optimisticToggle(
              () => ({ ...post, bookmarked: !post.bookmarked }),
              async () => {
                const r = await api.setPostSaved(token, post.id, !post.bookmarked);
                return { ...post, bookmarked: r.saved };
              },
            )
          }
          hitSlop={8}
        >
          <BookmarkIcon size={20} filled={!!post.bookmarked} />
        </Pressable>
      </View>
      {showExpertActions && post.status === "PUBLISHED" && (
        <View style={s.row}>
          <Pressable accessibilityRole="button" onPress={onProfile}>
            <Text style={s.action}>Uzman profili</Text>
          </Pressable>
          {post.author_id !== userId &&
            post.author_support_available === true && (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Uzmandan Destek Al"
                onPress={onSupport}
              >
                <Text style={s.action}>Uzmandan Destek Al</Text>
              </Pressable>
            )}
        </View>
      )}
      <Text style={s.error}>{error}</Text>
      {menuOpen && (
        <Sheet title="Gönderi işlemleri" onClose={() => setMenuOpen(false)}>
          <View style={s.pad}>
            {/* V93: gönderi gövdesinde uzun basma seçimi kapatıldı
                (selectable={false} — yanlışlıkla seçim menüsü çıkmıyor);
                kopyalama ⋯ menüsündeki 'Kopyala' üzerinden, yorum satırındaki
                V88 'Kopyala' sözleşmesiyle aynı. Herkes görebilir. */}
            <Button
              title="Kopyala"
              onPress={() =>
                choose(() => {
                  void Clipboard.setStringAsync(post.text).then(() => {
                    Alert.alert("Kopyalandı", "Gönderi metni panoya kopyalandı.");
                  });
                })
              }
            />
            {post.owned && showExpertActions ? (
              <Button
                title="Profilimde yönet"
                onPress={() => choose(onProfile)}
              />
            ) : post.owned ? (
              <>
                <Button title="Düzenle" onPress={() => choose(onEdit)} />
                <Button
                  title={post.pinned ? "Sabitlemeyi kaldır" : "Sabitle"}
                  onPress={() =>
                    choose(
                      () =>
                        void mutate(() =>
                          api.patchPost(token, post, { pinned: !post.pinned }),
                        ),
                    )
                  }
                />
                <Button
                  title={
                    post.comments_closed ? "Yorumları aç" : "Yorumları kapat"
                  }
                  onPress={() =>
                    choose(
                      () =>
                        void mutate(() =>
                          api.patchPost(token, post, {
                            comments_closed: !post.comments_closed,
                          }),
                        ),
                    )
                  }
                />
                <Button
                  title="Sil"
                  onPress={() =>
                    choose(() =>
                      Alert.alert("Gönderi silinsin mi?", "", [
                        { text: "Vazgeç" },
                        {
                          text: "Sil",
                          style: "destructive",
                          onPress: () =>
                            void mutate(async () => {
                              await api.deletePost(token, post.id);
                              return null;
                            }),
                        },
                      ]),
                    )
                  }
                />
              </>
            ) : (
              <Button
                title="Bildir"
                onPress={() =>
                  choose(() => {
                    api
                      .reportSocial(token, "POST", post.id)
                      .then(() => Alert.alert("Bildirim alındı"))
                      .catch((e) => setError(message(e)));
                  })
                }
              />
            )}
          </View>
        </Sheet>
      )}
    </View>
  );
}

// V99: referans görseldeki ayar (tune) ikonu — üç yatay çizgi, her birinde
// kaydırma topuzu (üsttekinde sağda, ortadakinde solda, altakinde solda-orta).
// Saf View'lerle çizilir; ikon fontu bağımlılığı yok.
function TuneGlyph({ color }: { color?: string }) {
  const ink = color || C.navy;
  const track = (knobLeft: number) => (
    <View style={s.tuneTrack}>
      <View style={[s.tuneLine, { backgroundColor: ink }]} />
      <View style={[s.tuneKnob, { left: knobLeft, borderColor: ink }]} />
    </View>
  );
  return (
    <View style={s.tuneGlyph} accessibilityLabel="Filtreler" accessibilityRole="image">
      {track(13)}
      {track(2)}
      {track(7)}
    </View>
  );
}

export function DentalFlow({
  token,
  user,
  navigation,
  expertId,
  expertName,
  expertHeader,
  canCompose,
  focusPostId,
  focusComments,
}: {
  token: string;
  user: User;
  navigation: any;
  expertId?: number;
  expertName?: string;
  expertHeader?: React.ReactNode;
  canCompose?: boolean;
  focusPostId?: number;
  focusComments?: boolean;
}) {
  const [sessionEpoch, setSessionEpoch] = useState(0);
  const [readySession, setReadySession] = useState({ userId: user.id, token });
  const sessionKey = socialSessionKey(user.id, sessionEpoch);
  const sessionReady = isSocialSessionCurrent(readySession, { userId: user.id, token });
  const followLocks = useRef(new Set<string>());
  const feedFollowLocks = useRef(new Set<number>());
  const editLocks = useRef(new Set<string>());
  const profileGeneration = useRef(0);
  const [mode, setMode] = useState<"discover" | "following">("discover"),
    [selectedSpecialty, setSelectedSpecialty] = useState(""),
    [specialties, setSpecialties] = useState<string[]>([]),
    [compose, setCompose] = useState(false),
    [comments, setComments] = useState<api.SocialPost | null>(null),
    [likers, setLikers] = useState<api.SocialPost | null>(null),
    [image, setImage] = useState<{ media: api.SocialPost["media"]; index: number } | null>(null),
    [editing, setEditing] = useState<api.SocialPost | null>(null),
    [editText, setEditText] = useState(""),
    [saving, setSaving] = useState(false),
    [error, setError] = useState(""),
    [stats, setStats] = useState<Awaited<
      ReturnType<typeof api.getSocialStats>
    > | null>(null);
  const pages = usePagedRecords<api.SocialPost>(
    `${sessionKey}.${mode}.${expertId || 0}.${expertId ? "" : selectedSpecialty}`,
    async (before) => {
      if (expertId) {
        const p = await api.getExpertPosts(token, expertId, before);
        return { items: p.items, next_before: p.next_cursor };
      }
      const p = await api.getFeed(token, mode, before, selectedSpecialty);
      if (before === undefined) setSpecialties(p.specialties);
      return { items: p.items, next_before: p.next_cursor };
    },
    false,
    true,
  );
  const moderationRefreshLocks = useRef(new Set<string>());
  const moderationResumeGate = useRef(createModerationResumeGate());
  const sessionScope = useRef({ userId: user.id, token });
  sessionScope.current = { userId: user.id, token };
  const updateCommentCount = useCallback((postId: number, count: number) => {
    if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
    pages.setItems((current) =>
      current.map((item) => item.id === postId ? { ...item, comment_count: count } : item),
    );
    setComments((current) =>
      current && current.id === postId ? { ...current, comment_count: count } : current,
    );
  }, [pages.setItems, token, user.id]);
  // V90 (kullanıcı isteği): bildirimden gelen odak — yorum bildirimi gönderiyi
  // VE yorum panelini açar (getPost ile tek gönderi çekilir; akış sayfalamasının
  // derinliğine bakılmaz). Beğeni bildiriminde panel AÇILMAZ: profil açılır,
  // gönderi listede görünür. Gönderi silinmişse sessizce boşverilir.
  const focusHandled = useRef<{ postId: number; token: string } | null>(null);
  useEffect(() => {
    if (focusPostId === undefined || !focusComments) return;
    if (focusHandled.current?.postId === focusPostId && focusHandled.current.token === token) return;
    focusHandled.current = { postId: focusPostId, token };
    void api.getPost(token, focusPostId).then((post) => {
      if (focusHandled.current?.postId !== focusPostId || focusHandled.current.token !== token) return;
      if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
      setComments(post);
    }).catch(() => { /* gönderi silinmiş/moderasyona takılmış olabilir */ });
  }, [focusPostId, focusComments, token, user.id]);
  const observedSession = useRef({ userId: user.id, token });
  useEffect(() => {
    // Advance only on a real identity change; do not duplicate the initial feed request.
    const nextSession = { userId: user.id, token };
    if (isSocialSessionCurrent(observedSession.current, nextSession)) return;
    observedSession.current = nextSession;
    setSessionEpoch((value) => value + 1);
  }, [user.id, token]);
  const refreshVisibleModeration = useCallback(async () => {
    if (!sessionReady || moderationRefreshLocks.current.has(sessionKey)) return;
    const candidates = selectOwnedModerationCandidates(pages.items);
    if (!candidates.length) return;
    moderationRefreshLocks.current.add(sessionKey);
    const requestUserId = user.id;
    const requestToken = token;
    try {
      // At most five owned, unpublished cards are checked, two requests at a time.
      // No timer/polling is used; this runs only after an app or navigation resume.
      for (let offset = 0; offset < candidates.length; offset += 2) {
        const batch = candidates.slice(offset, offset + 2);
        await Promise.all(
          batch.map(async (candidate) => {
            try {
              const latest = await api.getPostModerationStatus(
                requestToken,
                candidate.id,
              );
              if (!isSocialSessionCurrent(sessionScope.current, { userId: requestUserId, token: requestToken })) {
                return;
              }
              pages.setItems((current) =>
                current.map((item) =>
                  item.id === candidate.id &&
                  item.owned &&
                  item.version <= latest.version
                    ? {
                        ...item,
                        status: latest.status,
                        version: latest.version,
                        moderation: latest.moderation,
                      }
                    : item,
                ),
              );
            } catch {
              // Resume refresh is best-effort. The visible manual retry remains available.
            }
          }),
        );
      }
    } finally {
      moderationRefreshLocks.current.delete(sessionKey);
    }
  }, [pages.items, pages.setItems, sessionReady, sessionKey, token, user.id]);
  const requestResumeModerationRefresh = useCallback(() => {
    if (moderationResumeGate.current()) {
      void refreshVisibleModeration();
    }
  }, [refreshVisibleModeration]);
  useEffect(() => {
    let previousState = AppState.currentState;
    let hasBlurred = false;
    const resumeIfFocused = () => {
      if (navigation?.isFocused?.() === false) return;
      requestResumeModerationRefresh();
    };
    const appStateSubscription = AppState.addEventListener(
      "change",
      (nextState) => {
        const resumed = isSocialAppResume(previousState, nextState);
        previousState = nextState;
        if (resumed) resumeIfFocused();
      },
    );
    const removeBlur = navigation?.addListener?.("blur", () => {
      hasBlurred = true;
    });
    const removeFocus = navigation?.addListener?.("focus", () => {
      if (!hasBlurred) return;
      hasBlurred = false;
      resumeIfFocused();
    });
    return () => {
      appStateSubscription.remove();
      if (typeof removeBlur === "function") removeBlur();
      if (typeof removeFocus === "function") removeFocus();
    };
  }, [navigation, requestResumeModerationRefresh]);
  const update = (
    p: api.SocialPost | null,
    id: number,
    expectedSession = { userId: user.id, token },
  ) => {
    if (!isSocialSessionCurrent(sessionScope.current, expectedSession)) return;
    pages.setItems((v) =>
      p ? v.map((x) => (x.id === id ? p : x)) : v.filter((x) => x.id !== id),
    );
  };
  const updateFollow = async (
    authorId: number,
    followed: boolean,
  ): Promise<boolean> => {
    const requestSession = { userId: user.id, token };
    if (feedFollowLocks.current.has(authorId)) {
      throw new Error("Bu uzman için takip işlemi zaten sürüyor.");
    }
    feedFollowLocks.current.add(authorId);
    try {
      const result = await api.setFollow(token, authorId, followed);
      if (!isSocialSessionCurrent(sessionScope.current, requestSession)) return false;
      const next = result.following_by_viewer;
      if (mode === "following" && !followed) {
        // Web parity: unfollowing inside the following feed drops that
        // author's posts; when the feed empties, send the clinician to the
        // expert directory to pick someone new.
        const remaining = pages.items.filter(
          (x) => x.author_id !== authorId,
        ).length;
        pages.setItems((v) => v.filter((x) => x.author_id !== authorId));
        if (remaining === 0) navigation.navigate("ExpertDirectory");
      } else {
        pages.setItems((v) =>
          v.map((x) =>
            x.author_id === authorId ? { ...x, author_followed: next } : x,
          ),
        );
      }
      return next;
    } finally {
      feedFollowLocks.current.delete(authorId);
    }
  };
  useEffect(() => {
    // Hide and discard account-owned overlays before the new session can paint.
    moderationResumeGate.current = createModerationResumeGate();
    setReadySession({ userId: user.id, token });
    setCompose(false);
    setComments(null);
    setImage(null);
    setEditing(null);
    setEditText("");
    setSaving(false);
    setError("");
    setStats(null);
    setSpecialties([]);
  }, [sessionKey]);
  useEffect(() => {
    const request = ++profileGeneration.current;
    setStats(null);
    setError("");
    if (expertId)
      api
        .getSocialStats(token, expertId)
        .then((result) => { if (request === profileGeneration.current) setStats(result); })
        .catch((e) => { if (request === profileGeneration.current) setError(message(e)); });
    return () => { profileGeneration.current++; };
  }, [token, user.id, expertId]);
  const profile = (id: number, name: string) => {
    if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
    setComments(null);
    navigation.push("ExpertProfile", { id, name });
  };
  const header = expertHeader ? <View>{expertHeader}{expertId===user.id&&canCompose&&<Button title="Gönderi Paylaş" onPress={()=>setCompose(true)}/>}<Text style={s.error}>{error||pages.error}</Text>{pages.error&&<Button title="Tekrar dene" onPress={pages.refresh}/>}</View> : (
    <View>
      {/* V99 (kullanıcı isteği: 'Dental akış üst barını daraltıp attığım örnek
          görseldeki ile birebir yap'): başlık TEK satır — solda ← geri oku,
          'Dental Akış' kalın lacivert, sağda 'Uzmanları keşfet ↗' (önceden
          AYRI satırdaydı → üst alan ciddi daraldı). Stack başlığı da kapandı
          (App.tsx: headerShown:false) — kalan TEK başlık bu satır. */}
      <View style={s.flowTitleRow}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Geri dön"
          accessibilityHint="Önceki ekrana döner"
          hitSlop={10}
          onPress={() => {
            try {
              if (navigation?.canGoBack?.()) navigation.goBack();
              else navigation.navigate("AppTabs");
            } catch { try { navigation.goBack(); } catch { /* geri yok */ } }
          }}
          style={s.flowBackBtn}
        >
          <Text style={s.flowBackArrow}>←</Text>
        </Pressable>
        <Text style={s.flowTitle}>{expertName || "Dental Akış"}</Text>
        {expertId === user.id && canCompose && (
          <Pressable accessibilityRole="button" accessibilityLabel="Gönderi paylaş" onPress={() => setCompose(true)} hitSlop={8}>
            <Text style={s.flowDiscoverAction}>＋ Paylaş</Text>
          </Pressable>
        )}
        {expertId === undefined && (
          <Pressable accessibilityRole="button" accessibilityLabel="Uzmanları keşfet" onPress={() => navigation.navigate("ExpertDirectory")} hitSlop={8}>
            <Text style={s.flowDiscoverAction}>Uzmanları keşfet ↗</Text>
          </Pressable>
        )}
      </View>
      {expertId ? (
        <View style={s.card}>
          <Text style={s.meta}>
            {stats
              ? `${stats.followers} takipçi · ${stats.posts} gönderi · ${stats.publications} yayın`
              : "Profil yükleniyor…"}
          </Text>
          {stats && expertId !== user.id && (
            <Button
              title={stats.following_by_viewer ? "Takibi bırak" : "Takip et"}
              disabled={saving}
              onPress={async () => {
                const requestSession = { userId: user.id, token };
                if (followLocks.current.has(sessionKey)) return;
                const request = profileGeneration.current;
                followLocks.current.add(sessionKey);
                setSaving(true);
                try {
                  const r = await api.setFollow(
                    token,
                    expertId,
                    !stats.following_by_viewer,
                  );
                  if (request !== profileGeneration.current || !isSocialSessionCurrent(sessionScope.current, requestSession)) return;
                  // The follow write succeeded; retain its authoritative state even if refreshing counts fails.
                  setStats((previous) => previous ? {
                    ...previous,
                    following_by_viewer: r.following_by_viewer,
                  } : previous);
                  try {
                    const latest = await api.getSocialStats(token, expertId);
                    if (request === profileGeneration.current)
                      setStats({ ...latest, following_by_viewer: r.following_by_viewer });
                  } catch (refreshError) {
                    if (request === profileGeneration.current)
                      setError("Takip güncellendi; güncel sayaç alınamadı: " + message(refreshError));
                  }
                } catch (e) {
                  if (request === profileGeneration.current) setError(message(e));
                } finally {
                  followLocks.current.delete(sessionKey);
                  if (isSocialSessionCurrent(sessionScope.current, requestSession)) setSaving(false);
                }
              }}
            />
          )}
          {expertId !== user.id && (
            <Button
              title="Uzmandan destek al"
              onPress={() =>
                navigation.navigate("NewConsultation", {
                  expert: {
                    user_id: expertId,
                    display_name: expertName || "Uzman",
                  },
                })
              }
            />
          )}
        </View>
      ) : (
        // V99: sekmeler hap DEĞİL — referansta olduğu gibi yarı genişlik düz
        // metin; aktif olan kalın lacivert + alt kenarında kalın lacivert
        // çizgi, tüm satırın altında ince ayırıcı.
        <View style={s.flowTabsRow}>
          {(["discover", "following"] as const).map((m) => {
            const active = mode === m;
            return (
              <Pressable
                key={m}
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                onPress={() => setMode(m)}
                style={[s.flowTab, active && s.flowTabActive]}
              >
                <Text style={[s.flowTabText, active && s.flowTabTextActive]}>
                  {m === "discover" ? "Keşfet" : "Takip Ettiklerim"}
                </Text>
              </Pressable>
            );
          })}
        </View>
      )}
      {/* V99 (kullanıcı isteği: 'filtreler kısmına o orto tümü falan onları
          sıkıştırır oraya'): 'Filtreler' artık AYRI BİR GENİŞ satır değil —
          ayar (tune) ikonu + 'Filtreler' etiketi ve AYNI satırda sıkıştırılmış
          branş çipleri (referans görseldeki düzen). Çipler yatay kaydırılır. */}
      {expertId === undefined && specialties.length > 0 && (
        <View style={s.flowFiltersRow}>
          <TuneGlyph />
          <Text style={s.flowFiltersLabel}>Filtreler</Text>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={s.flowFiltersChips}
            accessibilityLabel="Branşa göre filtrele"
            style={{ flex: 1 }}
          >
          <Pressable
            key="all"
            accessibilityRole="button"
            accessibilityLabel="Branş filtresi: Tümü"
            accessibilityState={{ selected: selectedSpecialty === "" }}
            onPress={() => setSelectedSpecialty("")}
            style={[
              s.filterChip,
              selectedSpecialty === "" && s.filterChipSelected,
            ]}
          >
            <Text
              style={[
                s.filterChipText,
                selectedSpecialty === "" && s.filterChipTextSelected,
              ]}
            >
              Tümü
            </Text>
          </Pressable>
          {specialties.map((specialty) => {
            const selected = selectedSpecialty === specialty;
            return (
              <Pressable
                key={specialty}
                accessibilityRole="button"
                accessibilityLabel={`Branş filtresi: ${specialty}`}
                accessibilityState={{ selected }}
                onPress={() => setSelectedSpecialty(specialty)}
                style={[s.filterChip, selected && s.filterChipSelected]}
              >
                <Text
                  style={[
                    s.filterChipText,
                    selected && s.filterChipTextSelected,
                  ]}
                >
                  {specialty}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
        </View>
      )}
      <Text style={s.error}>{error || pages.error}</Text>
      {pages.error && <Button title="Tekrar dene" onPress={pages.refresh} />}
    </View>
  );
  return (
    <View style={s.page}>
      <FlatList
        key={sessionKey}
        data={sessionReady ? pages.items : []}
        keyExtractor={(p) => String(p.id)}
        contentContainerStyle={s.pad}
        initialNumToRender={5}
        maxToRenderPerBatch={5}
        windowSize={7}
        refreshing={sessionReady && pages.busy}
        onRefresh={sessionReady ? pages.refresh : undefined}
        ListHeaderComponent={sessionReady ? header : null}
        renderItem={({ item }) => (
          <PostCard
            token={token}
            userId={user.id}
            post={item}
            onFollow={updateFollow}
            showExpertActions={!expertId}
            onSupport={() => {
              if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
              navigation.navigate("NewConsultation", {
                expert: {
                  user_id: item.author_id,
                  display_name: item.author_name,
                },
              });
            }}
            onUpdate={(p) => update(p, item.id, { userId: user.id, token })}
            onComments={() => { if (isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) setComments(item); }}
            onLikers={() => { if (isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) setLikers(item); }}
            onProfile={() => profile(item.author_id, item.author_name)}
            onImage={(media, index) => setImage({ media, index })}
            onEdit={() => {
              if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
              setEditing(item);
              setEditText(item.text);
              setError("");
            }}
          />
        )}
        ListEmptyComponent={
          !sessionReady ? <ActivityIndicator color={C.navy} /> : (
            <Text style={s.meta}>
              {pages.busy ? "Yükleniyor…" : "Henüz gönderi yok."}
            </Text>
          )
        }
        ListFooterComponent={
          sessionReady && pages.hasMore ? (
            <Button
              title="Daha fazla gönderi"
              disabled={pages.busy}
              onPress={pages.loadMore}
            />
          ) : null
        }
      />
      {compose && sessionReady && (
        <Composer
          key={`${sessionKey}:composer`}
          token={token}
          userId={user.id}
          onClose={() => { if (isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) setCompose(false); }}
          onPosted={(p) => {
            if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
            pages.setItems((v) => [p, ...v.filter((x) => x.id !== p.id)]);
            setError("");
          }}
        />
      )}
      {comments && sessionReady && (
        <Comments
          key={`${sessionKey}:${comments.id}`}
          token={token}
          userId={user.id}
          post={comments}
          onCountChange={updateCommentCount}
          onClose={() => {
            if (!isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) return;
            setComments(null);
            void pages.refresh();
          }}
          onProfile={profile}
        />
      )}
      {likers && sessionReady && (
        <LikersSheet
          key={`${sessionKey}:likers:${likers.id}`}
          token={token}
          post={likers}
          navigation={navigation}
          onClose={() => { if (isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) setLikers(null); }}
        />
      )}
      {image && sessionReady && (
        <NativeSocialMediaViewer
          key={`${sessionKey}:media:${image.media.map((item) => item.id).join(",")}`}
          visible={!!image}
          token={token}
          media={image.media}
          initialIndex={image.index}
          onClose={() => { if (isSocialSessionCurrent(sessionScope.current, { userId: user.id, token })) setImage(null); }}
        />
      )}
      {editing && sessionReady && (
        <Sheet
          title="Gönderiyi düzenle"
          onClose={() => {
            if (saving || editLocks.current.has(sessionKey)) return;
            if (editText !== editing.text) {
              Alert.alert(
                "Değişiklikler kaydedilmedi",
                "Gönderi düzenlemesindeki değişiklikleri silmek istiyor musunuz?",
                [
                  { text: "Düzenlemeye devam et", style: "cancel" },
                  { text: "Değişiklikleri sil", style: "destructive", onPress: () => setEditing(null) },
                ],
              );
            } else {
              setEditing(null);
            }
          }}
        >
          <View style={s.pad}>
            <TextInput
              style={[s.input, { minHeight: 150 }]}
              multiline
              maxLength={5000}
              value={editText}
              onChangeText={setEditText}
              editable={!saving}
            />
            <Text style={s.error}>{error}</Text>
            <Button
              title={saving ? "Kaydediliyor…" : "Kaydet"}
              disabled={saving}
              onPress={async () => {
                const requestSession = { userId: user.id, token };
                if (editLocks.current.has(sessionKey) || !editText.trim()) return;
                editLocks.current.add(sessionKey);
                setSaving(true);
                try {
                  const p = await api.patchPost(token, editing, {
                    text: editText.trim(),
                  });
                  if (!isSocialSessionCurrent(sessionScope.current, requestSession)) return;
                  update(p, p.id, requestSession);
                  setEditing(null);
                  setError("");
                } catch (e) {
                  if (isSocialSessionCurrent(sessionScope.current, requestSession)) setError(message(e));
                } finally {
                  editLocks.current.delete(sessionKey);
                  if (isSocialSessionCurrent(sessionScope.current, requestSession)) setSaving(false);
                }
              }}
            />
          </View>
        </Sheet>
      )}
    </View>
  );
}

// V86: Kaydedilenler ekranı — Instagram'ın "Kaydedilen" sekmesi gibi.
// Kullanıcı gönderi altındaki bookmark ikonuyla kaydettiği gönderileri
// burada görür (kaydedilme zamanına göre yeniden eskiye). Uzman olmayan
// kullanıcılar da kaydedebilir; buradan profile ve yorumlara gidilir.
// Kaydet kaldırılınca (PostCard'taki ikon) satır listeden düşer.
export function SavedPosts({
  token,
  user,
  navigation,
}: {
  token: string;
  user: User;
  navigation: any;
}) {
  const pages = usePagedRecords<api.SocialPost>(
    `saved:${user.id}:${token}`,
    async (before) => {
      const p = await api.getSavedPosts(token, before);
      return { items: p.items, next_before: p.next_cursor };
    },
    false,
    true,
  );
  const [image, setImage] = useState<{ media: api.SocialPost["media"]; index: number } | null>(null);
  const [comments, setComments] = useState<api.SocialPost | null>(null);
  const [likers, setLikers] = useState<api.SocialPost | null>(null);
  const profile = (authorId: number, authorName: string) => {
    navigation.navigate("ExpertProfile", { id: authorId, name: authorName });
  };
  return (
    <View style={s.page}>
      <FlatList
        data={pages.items}
        keyExtractor={(p) => String(p.id)}
        contentContainerStyle={s.pad}
        initialNumToRender={5}
        maxToRenderPerBatch={5}
        windowSize={7}
        refreshing={pages.busy}
        onRefresh={pages.refresh}
        ListHeaderComponent={
          <View style={{ marginBottom: 10 }}>
            <Text style={s.title}>Kaydedilenler</Text>
            <Text style={s.meta}>
              Bookmark ikonuyla kaydettiğiniz gönderiler burada görünür.
            </Text>
          </View>
        }
        renderItem={({ item }) => (
          <PostCard
            token={token}
            userId={user.id}
            post={item}
            onFollow={async () => false}
            showExpertActions={false}
            onSupport={() => {}}
            onUpdate={(p) => {
              // Kaydet kaldırıldıysa satırı listeden çıkar; diğer
              // güncellemeler (beğeni vb.) yerinde günceller.
              pages.setItems((current) =>
                p === null || p.bookmarked === false
                  ? current.filter((row) => row.id !== (p ? p.id : item.id))
                  : current.map((row) => (row.id === p.id ? p : row)),
              );
            }}
            onComments={() => setComments(item)}
            onLikers={() => setLikers(item)}
            onProfile={() => profile(item.author_id, item.author_name)}
            onImage={(media, index) => setImage({ media, index })}
            onEdit={() => {}}
          />
        )}
        ListEmptyComponent={
          <Text style={s.meta}>
            {pages.busy ? "Yükleniyor…" : "Henüz kaydedilmiş gönderi yok."}
          </Text>
        }
        ListFooterComponent={
          pages.hasMore ? (
            <Button
              title="Daha fazla göster"
              disabled={pages.busy}
              onPress={pages.loadMore}
            />
          ) : null
        }
      />
      {comments && (
        <Comments
          key={`saved-comments:${comments.id}`}
          token={token}
          userId={user.id}
          post={comments}
          onCountChange={() => {}}
          onClose={() => setComments(null)}
          onProfile={profile}
        />
      )}
      {likers && (
        <LikersSheet
          key={`saved-likers:${likers.id}`}
          token={token}
          post={likers}
          navigation={navigation}
          onClose={() => setLikers(null)}
        />
      )}
      {image && (
        <NativeSocialMediaViewer
          key={`saved-media:${image.media.map((item) => item.id).join(",")}`}
          visible={!!image}
          token={token}
          media={image.media}
          initialIndex={image.index}
          onClose={() => setImage(null)}
        />
      )}
      {!!pages.error && (
        <View style={{ padding: 16 }}>
          <Text style={s.error}>{pages.error}</Text>
          <Button title="Tekrar dene" onPress={pages.refresh} />
        </View>
      )}
    </View>
  );
}
function LikersSheet({
  token,
  post,
  navigation,
  onClose,
}: {
  token: string;
  post: api.SocialPost;
  navigation: any;
  onClose: () => void;
}) {
  // V90 (kullanıcı isteği): beğeni sayısına dokununca açılan BEĞENENLER
  // LİSTESİ — Instagram tarzı. Satıra dokununca uzman profilini açar;
  // uzman olmayan üyeler dokunulamaz kalır (takip listeleriyle aynı kural).
  const [items, setItems] = useState<api.SocialLiker[] | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const scope = useRef(token + ":" + post.id);
  scope.current = token + ":" + post.id;
  useEffect(() => {
    const expected = scope.current;
    setItems(null);
    setError("");
    setBusy(true);
    void api.getPostLikers(token, post.id)
      .then((result) => {
        if (scope.current !== expected) return;
        setItems(result.items);
      })
      .catch((e) => {
        if (scope.current !== expected) return;
        setError(e instanceof Error ? e.message : "Beğenenler alınamadı.");
      })
      .finally(() => {
        if (scope.current === expected) setBusy(false);
      });
  }, [token, post.id]);
  return (
    <Sheet title="Gönderiyi Beğenenler" onClose={onClose}>
      <FlatList
        style={{ flex: 1 }}
        data={items ?? []}
        keyExtractor={(item) => String(item.user_id)}
        renderItem={({ item }) => (
          <Pressable
            accessibilityRole={item.is_expert ? "button" : "text"}
            disabled={!item.is_expert}
            onPress={item.is_expert ? () => {
              onClose();
              navigation.navigate("ExpertProfile", { id: item.user_id });
            } : undefined}
            style={s.likerRow}
          >
            {item.photo ? (
              <Image source={api.socialImageSource(item.photo, token)} style={s.likerPhoto} />
            ) : (
              <View style={[s.likerPhoto, { backgroundColor: "#E8F0FF", alignItems: "center", justifyContent: "center" }]}>
                <Text style={{ fontWeight: "800", color: "#1769AA" }}>{item.name[0] || "D"}</Text>
              </View>
            )}
            <View style={{ flex: 1 }}>
              <Text style={s.likerName} numberOfLines={1}>{item.name}</Text>
              <Text style={s.meta} numberOfLines={1}>{item.is_expert ? item.specialty || "Doğrulanmış uzman" : "Dental AI üyesi"}</Text>
            </View>
          </Pressable>
        )}
        ListEmptyComponent={
          busy ? <ActivityIndicator color={C.navy} style={{ marginTop: 24 }} /> :
            <Text style={[s.meta, { marginTop: 24 }]}>{error || "Henüz beğenen yok."}</Text>
        }
      />
    </Sheet>
  );
}
const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: C.bg },
  pad: { padding: 16, paddingBottom: 40 },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    padding: 12,
    gap: 8,
  },
  title: { fontSize: 23, fontWeight: "800", color: C.navy, flex: 1 },
  card: {
    padding: 14,
    backgroundColor: "white",
    borderRadius: 16,
    borderWidth: 1,
    borderColor: C.line,
    marginBottom: 12,
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 16,
    flexWrap: "wrap",
  },
  author: { fontSize: 14, fontWeight: "800", color: C.text },
  // V69: doğrulama rozeti yeşil — uzman profilindeki badge rengiyle aynı ton.
  verified: { fontSize: 11, fontWeight: "700", color: "#16784B", marginTop: 2 },
  moderationBox: { padding: 12, borderRadius: 12, borderWidth: 1, borderColor: "#F0D9A8", backgroundColor: "#FFF9ED", marginVertical: 8, gap: 6 },
  moderationTitle: { color: "#8A4B08", fontSize: 13, fontWeight: "800" },
  moderationAction: { alignSelf: "flex-start", minHeight: 40, justifyContent: "center", paddingHorizontal: 10, borderRadius: 9, backgroundColor: "#FCECCB" },
  moderationActionText: { color: "#75400B", fontSize: 12, fontWeight: "800" },
  body: { fontSize: 15, color: C.text, lineHeight: 23, marginVertical: 10 },
  meta: { fontSize: 12, color: C.muted, lineHeight: 18 },
  action: {
    fontSize: 14,
    color: C.navy,
    fontWeight: "700",
    paddingVertical: 10,
  },
  avatar: { width: 40, height: 40, borderRadius: 20 },
  // V90: beğenenler listesi satır stilleri (takip listeleriyle aynı boyutlar).
  likerRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, paddingHorizontal: 4 },
  likerPhoto: { width: 40, height: 40, borderRadius: 20 },
  likerName: { fontSize: 14, fontWeight: "700", color: C.text },
  placeholder: {
    backgroundColor: C.line,
    alignItems: "center",
    justifyContent: "center",
  },
  photo: {
    width: "100%",
    height: 250,
    backgroundColor: C.bg,
    borderRadius: 10,
    marginVertical: 6,
  },
  // Instagram tarzı karusel stilleri: composer + akış kartı paylaşımlı noktalar.
  carouselWrap: { marginTop: 10, borderRadius: 14, overflow: "hidden", backgroundColor: "#EEF3F8" },
  carouselImage: { width: "100%", height: "100%", backgroundColor: C.bg },
  feedCarouselWrap: { position: "relative", marginVertical: 8 },
  feedCarouselImage: { width: "100%", height: "100%", backgroundColor: C.bg },
  feedCount: { position: "absolute", top: 10, right: 10, backgroundColor: "rgba(16,32,51,0.75)", borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  feedCountText: { color: "white", fontSize: 11, fontWeight: "800" },
  dotRow: { flexDirection: "row", justifyContent: "center", gap: 6, paddingVertical: 8 },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: "#C9D6E4" },
  dotActive: { backgroundColor: C.navy },
  // V72-D: Instagram tarzı X düğmesi — köşeye sabit yarı saydam beyaz daire.
  thumbRemove: { position: "absolute", top: 8, right: 8, width: 32, height: 32, minHeight: 32, alignItems: "center", justifyContent: "center", borderRadius: 16, backgroundColor: "rgba(255,255,255,0.82)" },
  thumbRemoveText: { color: "#10233F", fontSize: 19, fontWeight: "900", lineHeight: 22 },
  coverControl: { paddingVertical: 8, paddingHorizontal: 10, alignItems: "center", backgroundColor: "#EEF3F8" },
  coverControlSelected: { backgroundColor: "#DCEAF5" },
  coverControlText: { color: C.navy, fontSize: 11, fontWeight: "700" },
  coverControlTextSelected: { color: "#075B75" },
  previewCard: { flexDirection: "row", gap: 12, alignItems: "center", padding: 10, borderWidth: 1, borderColor: C.line, borderRadius: 14, backgroundColor: "white", marginVertical: 8 },
  previewImage: { width: 88, height: 88, borderRadius: 10, backgroundColor: C.bg },
  previewTitle: { color: C.navy, fontSize: 14, fontWeight: "800", lineHeight: 19 },
  previewMeta: { color: C.muted, fontSize: 11, marginTop: 3 },
  previewDescription: { color: C.muted, fontSize: 12, lineHeight: 17, marginTop: 4 },
  button: {
    backgroundColor: C.navy,
    padding: 14,
    borderRadius: 12,
    alignItems: "center",
    marginTop: 8,
  },
  buttonText: { color: "white", fontWeight: "700" },
  // V99: Dental Akış referans üst barı — tek satır başlık (← + başlık +
  // 'Uzmanları keşfet ↗'), düz altı-çizgili sekmeler (hap değil), Filtreler
  // satırında sıkıştırılmış çipler.
  flowTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 10,
    paddingTop: 8,
    paddingBottom: 10,
    backgroundColor: "white",
  },
  flowBackBtn: { width: 36, height: 40, alignItems: "center", justifyContent: "center" },
  flowBackArrow: { fontSize: 27, lineHeight: 30, fontWeight: "900", color: C.navy },
  flowTitle: { fontSize: 26, fontWeight: "900", color: C.navy, flex: 1 },
  flowDiscoverAction: { fontSize: 14, fontWeight: "800", color: C.navy },
  flowTabsRow: {
    flexDirection: "row",
    backgroundColor: "white",
    borderBottomWidth: 1,
    borderBottomColor: "#D8DCE4",
  },
  flowTab: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 9,
    borderBottomWidth: 3,
    borderColor: "transparent",
  },
  flowTabActive: { borderColor: C.navy },
  flowTabText: { fontSize: 15, fontWeight: "500", color: "#5A6478" },
  flowTabTextActive: { fontWeight: "900", color: C.navy },
  flowFiltersRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingLeft: 14,
    paddingRight: 8,
    paddingVertical: 9,
  },
  flowFiltersLabel: { fontSize: 15, fontWeight: "900", color: C.navy },
  flowFiltersChips: { paddingVertical: 2, paddingRight: 4 },
  tuneGlyph: { gap: 3 },
  tuneTrack: { width: 19, height: 6, justifyContent: "center" },
  tuneLine: { position: "absolute", left: 0, right: 0, height: 2, borderRadius: 1 },
  tuneKnob: {
    position: "absolute",
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: "white",
    borderWidth: 1.5,
  },
  filterChip: {
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 13,
    borderWidth: 1,
    borderColor: C.line,
    backgroundColor: "white",
    marginRight: 6,
  },
  filterChipSelected: { backgroundColor: C.navy, borderColor: C.navy },
  filterChipText: { fontSize: 11, fontWeight: "700", color: C.navy },
  filterChipTextSelected: { color: "white" },
  followButton: {
    borderWidth: 1,
    borderColor: C.line,
    borderRadius: 16,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  followButtonText: { color: C.navy, fontSize: 12, fontWeight: "800" },
  input: {
    padding: 12,
    borderWidth: 1,
    borderColor: C.line,
    borderRadius: 12,
    marginVertical: 8,
    color: C.text,
    backgroundColor: "white",
    textAlignVertical: "top",
  },
  error: { color: "#B42318", fontSize: 13 },
  composer: {
    padding: 12,
    borderTopWidth: 1,
    borderColor: C.line,
    backgroundColor: "white",
  },
  comment: { borderBottomWidth: 1, borderColor: C.line, paddingVertical: 12 },
  replies: { paddingLeft: 16, borderLeftWidth: 2, borderColor: C.line },
  // V77: TikTok birebir yanıt düzeni — yanıt bloğu ana yorumun metnine
  // hizalı girintidedir, solda dikey bağlantı çizgisi; yanıt avatarı ~32'dir
  // (ana yorumdaki 40'ın altında, TikTok'taki gibi).
  ttReplies: {
  marginLeft: 50,
  paddingLeft: 10,
  borderLeftWidth: 2,
  borderLeftColor: "#E0E0E0",
},
  ttAvatarReply: { width: 32, height: 32, borderRadius: 16, backgroundColor: "#E7EAEF" },
  // V78: yanıt satırındaki "Yanıt → hedef" göstergesi — TikTok'taki gibi
  // gri küçük puntodur, isim tek satırda kırpılır.
  ttReplyTo: { color: "#8A8A8A", fontSize: 12, marginTop: 1 },
  // V76: TikTok birebir yorum satırı düzeni — beyaz zemin, yuvarlak avatar,
  // kalın gri küçük kullanıcı adı, siyah 16px metin, gri meta, sağ dikey
  // beğeni rayı (outline kalp + sayı), "— N yanıtı görüntüle ⌄" satırı.
  ttCommentRow: { flexDirection: "row", alignItems: "flex-start", gap: 10 },
  ttAvatar: { width: 40, height: 40, borderRadius: 20, backgroundColor: "#E7EAEF" },
  ttAvatarPlaceholder: { alignItems: "center", justifyContent: "center", backgroundColor: "#E0E0E0" },
  ttAvatarLetter: { color: "#FFFFFF", fontSize: 16, fontWeight: "800" },
  ttAuthor: { fontSize: 13, fontWeight: "700", color: "#616161", lineHeight: 17 },
  ttText: { fontSize: 15, color: "#161823", lineHeight: 21, marginTop: 2 },
  ttMeta: { fontSize: 12.5, color: "#8A8A8A", marginRight: 12, lineHeight: 17 },
  ttReply: { fontSize: 12.5, fontWeight: "600", color: "#161823", marginRight: 12, lineHeight: 17 },
  ttSeeReplies: { fontSize: 12.5, fontWeight: "600", color: "#161823", marginTop: 9, lineHeight: 17 },
  ttLikeRail: { alignItems: "center", justifyContent: "flex-start", paddingTop: 2, minWidth: 34 },
  ttHeart: { fontSize: 22, color: "#161823", lineHeight: 26 },
  ttHeartActive: { fontSize: 22, color: "#FE2C55", lineHeight: 26 },
  ttLikeCount: { fontSize: 12, color: "#8A8A8A", marginTop: 2 },
  // V81 (repoya alındı): yorum listesi sabit yükseklikli panel içinde
  // SINAIRLIDIR — listeye flex:1 verilmezse çok yorumda liste içerik
  // yüksekliğiyle uzayıp yazma alanını panelin ALTINDAN itiyordu.
  ttCommentList: { flex: 1 },
  // V81 (repoya alındı): yükleme hatası bandı listenin üstünde;
  // kutunun üstüne binmez.
  ttLoadErrorBar: {
    paddingHorizontal: 16,
    paddingTop: 6,
    paddingBottom: 2,
    borderBottomWidth: 1,
    borderBottomColor: "#F0D5D5",
  },
  // V76: TikTok birebir yazma alanı — tek satır gri pill, solda placeholder
  // "Yorum ekleyin...", sağda vurgulu Gönder yazısı.
  ttComposerRow: { marginTop: 8 },
  ttComposerPill: {
    flexDirection: "row",
    alignItems: "flex-end",
    backgroundColor: "#F0F0F0",
    borderRadius: 21,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  ttComposerInput: {
    flex: 1,
    minHeight: 38,
    maxHeight: 100,
    paddingVertical: 8,
    paddingHorizontal: 8,
    fontSize: 14.5,
    color: "#161823",
    backgroundColor: "transparent",
    textAlignVertical: "center",
  },
  ttComposerSend: {
    fontSize: 14,
    fontWeight: "700",
    color: "#161823",
    paddingVertical: 10,
    paddingHorizontal: 8,
  },
  // V76: TikTok birebir panel başlığı — ortada "N yorum", sağda yuvarlak X.
  // V77: panel artık ekranın ~%72'si — üst alan karanlık overlay, üst köşeler
  // yuvarlak, üstte ince tutamaç çubuğu.
  ttSheetDim: { flex: 1, backgroundColor: "rgba(0,0,0,0.45)" },
  ttSheetPanel: {
    flex: 0,
    backgroundColor: "#FFFFFF",
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
    overflow: "hidden",
  },
  ttSheetGrabber: {
    alignSelf: "center",
    width: 36,
    height: 4,
    borderRadius: 2,
    backgroundColor: "#E0E0E0",
    marginTop: 8,
  },
  ttSheetHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: "#F0F0F0",
  },
  ttSheetTitle: { fontSize: 15.5, fontWeight: "600", color: "#161823", textAlign: "center" },
  ttSheetClose: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: "#F0F0F0",
    alignItems: "center",
    justifyContent: "center",
  },
  ttSheetCloseIcon: { fontSize: 15, color: "#161823", fontWeight: "700" },
});

