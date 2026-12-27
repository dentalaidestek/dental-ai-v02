// KlinikArkadaşım ekranları — Dental Akış tasarım diliyle aynı paleti kullanır.
// Tüm ekranlar gerçek Android kullanımına göre: klavye güvenli formlar, yükleme/
// boş/hata durumları, dokunma alanları ve geri tuşu desteği.
import React,{useCallback,useEffect,useMemo,useRef,useState} from "react";
import {
  ActivityIndicator, Alert, FlatList, KeyboardAvoidingView, Modal, Platform,
  Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as SecureStore from "expo-secure-store";
import * as Crypto from "expo-crypto";
import Svg, { Circle, Path } from "react-native-svg";
import { getPublicExpert } from "./publicationsApi";
import { useKeyboardOverlap } from "./useKeyboardOverlap";
import { clearKeyboardPushOwner, setKeyboardPushOwner } from "./keyboardPushOwnership";

// Sekme pill ikonları (referans ekrandaki outline çizimler; stroke ikonlar).
function PillIcon({ kind, color }: { kind: "chat" | "people"; color: string }) {
  return (
    <Svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      {kind === "chat" ? (
        <>
          <Path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          <Path d="M8 9.5h.01M12 9.5h.01M16 9.5h.01" />
        </>
      ) : (
        <>
          <Path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
          <Circle cx="9" cy="7" r="4" />
          <Path d="M23 21v-2a4 4 0 0 0-3-3.87" />
          <Path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </>
      )}
    </Svg>
  );
}

// Profili İncele: önce yayınlanan uzman profili denenir; uzman profili olmayan
// (örn. yalnız başvuru yapmış) kullanıcıda temel kimlik kartı açılır — hata
// ekranı yerine her koşulda bir profil görünümü gösterilir.
export async function openBestProfile(token: string, userId: number, navigation: any) {
  try {
    await getPublicExpert(token, userId);
    navigation.navigate("ExpertProfile", { id: userId });
  } catch {
    navigation.navigate("ClinicPartnershipProfile", { userId });
  }
}
import { User } from "./api";
import * as clinic from "./clinicApi";
import {socialImageSource} from "./socialApi";
import {
  APPLICATION_STATUS_LABELS, HEKIM_TYPES, LISTING_STATUS_LABELS, OFFER_STATUS_LABELS,
  OFFER_TYPES, TR_CITIES, WORK_TYPES,
} from "./clinicApi";

const C = {
  navy: "#071B35",
  bg: "#F5F7FA",
  white: "#FFF",
  text: "#102033",
  muted: "#52647B",
  line: "#E5EAF0",
  blue: "#0878F9",
  soft: "#EAF3FD",
  green: "#16803C",
  red: "#B42318",
  amber: "#B45309",
  teal: "#0E7C6B",
  tealSoft: "#EAF6F2",
};

const message = (e: unknown) => (e instanceof Error ? e.message : "İşlem tamalanamadı. Tekrar deneyin.");
const statusLabel = (map: Record<string, string>, key?: string | null) =>
  (key && map[key]) || key || "";

function Button({ title, onPress, disabled, tone = "primary", compact }: {
  title: string; onPress: () => void; disabled?: boolean; tone?: "primary" | "outline" | "soft"; compact?: boolean;
}) {
  const style = [
    s.button, compact && s.buttonCompact,
    tone === "primary" && s.buttonPrimary,
    tone === "outline" && s.buttonOutline,
    tone === "soft" && s.buttonSoft,
    disabled && { opacity: 0.45 },
  ];
  return (
    <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={style}>
      <Text style={[s.buttonText, tone === "primary" && s.buttonTextPrimary, tone === "soft" && s.buttonTextSoft]}>
        {title}
      </Text>
    </Pressable>
  );
}

function Chip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ checked: active }} onPress={onPress} style={[s.chip, active && s.chipActive]}>
      <Text style={[s.chipText, active && s.chipTextActive]}>{label}</Text>
    </Pressable>
  );
}

function Field({ label, required, children, hint }: { label: string; required?: boolean; children: React.ReactNode; hint?: string }) {
  return (
    <View style={s.field}>
      <Text style={s.label}>
        {label}
        {required ? <Text style={{ color: C.red }}> *</Text> : null}
      </Text>
      {children}
      {!!hint && <Text style={s.hint}>{hint}</Text>}
    </View>
  );
}

function Picker({ value, options, onChange, placeholder }: {
  value: string; options: Array<{ value: string; label: string }>; onChange: (v: string) => void; placeholder?: string;
}) {
  const [open, setOpen] = useState(false);
  const current = options.find((o) => o.value === value);
  return (
    <View>
      <Pressable accessibilityRole="button" onPress={() => setOpen(true)} style={s.input}>
        <Text style={{ color: current ? C.text : C.muted, flex: 1 }} numberOfLines={1}>
          {current?.label || placeholder || "Seçin"}
        </Text>
        <Text style={{ color: C.muted }}>▾</Text>
      </Pressable>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable style={s.modalBackdrop} onPress={() => setOpen(false)}>
          <View style={s.modalSheet}>
            <Text style={s.modalTitle}>{placeholder || "Seçin"}</Text>
            <ScrollView style={{ maxHeight: 420 }}>
              {options.map((o) => (
                <Pressable key={o.value} accessibilityRole="button" onPress={() => { onChange(o.value); setOpen(false); }} style={s.modalRow}>
                  <Text style={[s.modalRowText, o.value === value && { color: C.blue, fontWeight: "800" }]}>{o.label}</Text>
                </Pressable>
              ))}
            </ScrollView>
            <Button title="Kapat" tone="outline" onPress={() => setOpen(false)} />
          </View>
        </Pressable>
      </Modal>
    </View>
  );
}

function EmptyState({ title, body, retry }: { title: string; body: string; retry?: () => void }) {
  return (
    <View style={s.emptyCard}>
      <Text style={s.emptyTitle}>{title}</Text>
      <Text style={s.emptyBody}>{body}</Text>
      {retry ? <Button title="Tekrar dene" tone="soft" onPress={retry} /> : null}
    </View>
  );
}

function Avatar({ name, photoUrl, token, size = 44 }: { name: string; photoUrl?: string | null; token?: string; size?: number }) {
  const initials = name.split(" ").map((p) => p[0] || "").join("").slice(0, 2).toUpperCase() || "?";
  const [failed, setFailed] = useState(false);
  const m = typeof photoUrl === "string" ? photoUrl.match(/account\/photo\/(\d+)/) : null;
  const photoRef = m ? "/api/expert-social/experts/" + m[1] + "/photo" : photoUrl;
  const source = photoRef ? socialImageSource(photoRef, token || "") : null;
  if (source && !failed && token) {
    const Image = require("react-native").Image;
    return (
      <Image
        source={{ uri: source.uri, headers: source.headers }}
        style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: C.soft }}
        onError={() => setFailed(true)}
        accessibilityIgnoresInvertColors
      />
    );
  }
  return (
    <View style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: C.soft, alignItems: "center", justifyContent: "center" }}>
      <Text style={{ fontWeight: "800", color: C.navy, fontSize: size * 0.36 }}>{initials}</Text>
    </View>
  );
}

function ListScreen({ token, load, renderItem, keyExtractor, refreshEvent, emptyTitle, emptyBody, header, headerRight, ListHeaderComponent }: {
  token: string;
  load: (before?: number | null) => Promise<{ items: any[]; next_before: number | null }>;
  renderItem: (item: any) => React.ReactElement | null;
  keyExtractor: (item: any) => string;
  refreshEvent?: string;
  emptyTitle: string; emptyBody: string;
  header?: string; headerRight?: React.ReactNode; ListHeaderComponent?: React.ReactNode;
}) {
  const { lastEvent } = require("./realtime").useRealtime();
  const [items, setItems] = useState<any[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const gen = useRef(0);
  const loadRef = useRef(load); loadRef.current = load;
  const refresh = useCallback(async (replace = true) => {
    const seq = ++gen.current;
    setBusy(true); setError("");
    try {
      const page = await loadRef.current(null);
      if (seq !== gen.current) return;
      if (!Array.isArray(page?.items)) throw new Error("Liste okunamadı. Tekrar deneyin.");
      setItems(page.items); setNext(page.next_before);
    } catch (e) {
      if (seq === gen.current) setError(message(e));
    } finally {
      if (seq === gen.current) setBusy(false);
    }
  }, []);
  useEffect(() => { void refresh(); }, [token]);
  useEffect(() => {
    const type = String((lastEvent as any)?.event_type || (lastEvent as any)?.type || "");
    if (refreshEvent && type === refreshEvent) void refresh();
  }, [lastEvent, refreshEvent, refresh]);
  const loadMore = async () => {
    if (next === null || busy) return;
    const seq = ++gen.current;
    setBusy(true);
    try {
      const page = await loadRef.current(next);
      if (seq !== gen.current) return;
      const known = new Set(items.map((i) => i.id ?? i.sort_id ?? i.user_id));
      const fresh = (page.items || []).filter((i: any) => !known.has(i.id ?? i.sort_id ?? i.user_id));
      setItems((old) => [...old, ...fresh]);
      setNext(page.next_before);
    } catch (e) {
      if (seq === gen.current) setError(message(e));
    } finally {
      if (seq === gen.current) setBusy(false);
    }
  };
  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <FlatList
        data={items}
        keyExtractor={keyExtractor}
        renderItem={({ item }) => renderItem(item)}
        contentContainerStyle={{ padding: 14, paddingBottom: 40 }}
        ListHeaderComponent={<>
          {header ? (
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
              <Text style={[s.screenTitle, { marginBottom: 0 }]}>{header}</Text>
              {headerRight}
            </View>
          ) : null}
          {ListHeaderComponent}
        </>}
        ListEmptyComponent={busy ? null : (error
          ? <EmptyState title="Liste yüklenemedi" body={error} retry={() => void refresh()} />
          : <EmptyState title={emptyTitle} body={emptyBody} />)}
        ListFooterComponent={busy ? <ActivityIndicator style={{ marginVertical: 12 }} /> : null}
        onEndReached={loadMore}
        onEndReachedThreshold={0.4}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await refresh(); setRefreshing(false); }} />}
      />
    </View>
  );
}

// === KlinikArkadaşım ana sayfa ===
export function ClinicFriendHome({ token, user, navigation }: {
  token: string; user: User; navigation: any;
}) {
  const [me, setMe] = useState<clinic.NetworkMe | null>(null);
  const [loadError, setLoadError] = useState("");
  const { lastEvent } = require("./realtime").useRealtime();
  const load = useCallback(async () => {
    try { setMe(await clinic.getNetworkMe(token)); setLoadError(""); }
    catch (e) { setLoadError(message(e)); }
  }, [token]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const type = String((lastEvent as any)?.event_type || (lastEvent as any)?.type || "");
    if (["CLINIC_OFFER_CREATED", "CLINIC_OFFER_DECIDED", "CLINIC_LISTING_APPLICATION", "CLINIC_MEMBERSHIP_ADDED"].includes(type)) void load();
  }, [lastEvent, load]);
  const opportunities = useMemo(() => (
    <View style={{ flex: 1 }}>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
        <Text style={s.section}>Yeni Fırsatlar</Text>
      </View>
      <OpportunitiesFeed token={token} navigation={navigation} />
    </View>
  ), [token, navigation]);
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={["top"]}>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 14, paddingBottom: 40 }}
        refreshControl={<RefreshControl refreshing={!me && !loadError} onRefresh={() => void load()} />}>
        {!!loadError && (
          <Pressable accessibilityRole="button" onPress={() => void load()} style={s.card}>
            <Text style={s.errorText}>{loadError} · Tekrar dene</Text>
          </Pressable>
        )}
        <View style={s.heroBanner}>
          <Text style={s.heroTitle}>Meslektaşlarını bul, kariyerine yön ver!</Text>
          <Text style={s.heroBody}>İş ilanları, ortaklık fırsatları ve profesyonel bağlantılar burada.</Text>
        </View>
        <View style={s.twoCards}>
          <Pressable accessibilityRole="button" accessibilityLabel="İş ilanlarını keşfet" style={[s.bigCard, { marginRight: 8 }]}
            onPress={() => navigation.navigate("ClinicJobListings")}>
            <View style={s.bigCardIcon}><Text style={{ fontSize: 22 }}>💼</Text></View>
            <Text style={s.bigCardTitle}>İş İlanları</Text>
            <Text style={s.bigCardBody}>Kliniklerin hekim aradığı ilanlar.</Text>
            <Text style={s.bigCardLink}>Keşfet ›</Text>
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="İş ortağı bul" style={s.bigCard}
            onPress={() => navigation.navigate("ClinicPartnerships")}>
            <View style={s.bigCardIcon}><Text style={{ fontSize: 22 }}>🤝</Text></View>
            <Text style={s.bigCardTitle}>İş Ortağını Bul</Text>
            <Text style={s.bigCardBody}>Birlikte klinik açacak hekimler.</Text>
            <Text style={s.bigCardLink}>Keşfet ›</Text>
          </Pressable>
        </View>
        <View style={{ marginTop: 16 }}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <Text style={s.section}>Kısayollar</Text>
          </View>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
            <Pressable accessibilityRole="button" onPress={() => navigation.navigate("ClinicOffers")} style={s.shortcut}>
              <Text style={s.shortcutText}>Tekliflerim</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => navigation.navigate("ClinicMyListings")} style={s.shortcut}>
              <Text style={s.shortcutText}>İlanlarım</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => navigation.navigate("ClinicMyClinics")} style={s.shortcut}>
              <Text style={s.shortcutText}>Klinik Bilgilerim</Text>
            </Pressable>
          </View>
        </View>
        <View style={{ marginTop: 16, flex: 1 }}>
          {opportunities}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function OpportunitiesFeed({ token, navigation }: { token: string; navigation: any }) {
  const [items, setItems] = useState<clinic.FeedEntry[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async (before?: number | null) => {
    setBusy(true); setError("");
    try {
      const page = await clinic.getOpportunitiesFeed(token, before);
      setItems((old) => before ? [...old, ...page.items] : page.items);
      setNext(page.next_before);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token]);
  useEffect(() => { void load(); }, [load]);
  return (
    <View>
      {!!error && <EmptyState title="Akış yüklenemedi" body={error} retry={() => void load()} />}
      {!error && !busy && !items.length && (
        <EmptyState title="Henüz fırsat yok" body="Yeni ilanlar ve ortaklık profilleri burada listelenecek." />
      )}
      {items.map((entry) => entry.kind === "LISTING" && entry.listing ? (
        <Pressable key={"l" + entry.id} accessibilityRole="button" style={s.feedCard}
          onPress={() => navigation.navigate("ClinicListingDetail", { id: entry.listing!.id })}>
          <View style={s.feedTag}><Text style={s.feedTagText}>İş İlanı</Text></View>
          <Text style={s.feedTitle} numberOfLines={1}>{entry.listing.title}</Text>
          <Text style={s.cardSub} numberOfLines={1}>{entry.listing.clinic_name}</Text>
          <Text style={s.cardSub}>📍 {entry.listing.city} · {entry.listing.district}</Text>
        </Pressable>
      ) : entry.partnership ? (
        <Pressable key={"p" + entry.id} accessibilityRole="button" style={s.feedCard}
          onPress={() => navigation.navigate("ClinicPartnershipProfile", { userId: entry.partnership!.user_id })}>
          <View style={[s.feedTag, { backgroundColor: "#F3EEFB" }]}><Text style={[s.feedTagText, { color: "#6B3FA0" }]}>Ortaklık</Text></View>
          <Text style={s.feedTitle} numberOfLines={1}>{entry.partnership.display_name}</Text>
          <Text style={s.cardSub} numberOfLines={1}>
            {entry.partnership.professional_title || ""} {entry.partnership.specialty ? "· " + entry.partnership.specialty : ""}
          </Text>
          <Text style={s.cardSub} numberOfLines={1}>{entry.partnership.seeking_label}</Text>
        </Pressable>
      ) : null)}
      {next !== null && !busy ? <Button title="Daha fazla" tone="soft" onPress={() => void load(next)} /> : null}
      {busy ? <ActivityIndicator style={{ marginVertical: 10 }} /> : null}
    </View>
  );
}

// === İş ilanları keşfet ===
export function ClinicJobListings({ token, navigation }: { token: string; navigation: any }) {
  const [filters, setFilters] = useState<clinic.ListingFilters>({});
  const [specialties, setSpecialties] = useState<string[]>([]);
  useEffect(() => {
    void clinic.getPartnershipProfile(token).then((r) => setSpecialties(r.options.specialties)).catch(() => {});
  }, [token]);
  const load = useCallback((before?: number | null) => clinic.getJobListings(token, filters, before), [token, filters]);
  const setFilter = (patch: Partial<clinic.ListingFilters>) => setFilters((f) => ({ ...f, ...patch }));
  const hasFilters = !!(filters.city || filters.district || filters.hekim_type || filters.work_type || filters.specialty || filters.q);
  return (
    <ListScreen
      token={token}
      load={load}
      refreshEvent="CLINIC_LISTING_APPLICATION"
      header="İş İlanları"
      emptyTitle="İlan bulunamadı"
      emptyBody="Filtreleri değiştirip tekrar deneyin veya ilk ilanı siz yayınlayın."
      ListHeaderComponent={
        <View>
          <TextInput
            accessibilityLabel="İlanlarda ara"
            style={[s.input, { marginBottom: 10 }]}
            placeholder="İlanlarda ara..."
            placeholderTextColor={C.muted}
            value={filters.q || ""}
            onChangeText={(v) => setFilter({ q: v })}
            maxLength={100}
            autoCorrect={false}
          />
          <View style={s.filterRow}>
            <View style={{ flex: 1, marginRight: 6 }}>
              <Picker value={filters.city || ""} placeholder="Şehir"
                options={[{ value: "", label: "Tüm iller" }, ...TR_CITIES.map((c) => ({ value: c, label: c }))]}
                onChange={(v) => setFilter({ city: v || undefined })} />
            </View>
            <View style={{ flex: 1 }}>
              <Picker value={filters.hekim_type || ""} placeholder="Uzmanlık"
                options={[{ value: "", label: "Tüm hekim türleri" }, ...HEKIM_TYPES]}
                onChange={(v) => setFilter({ hekim_type: v || undefined })} />
            </View>
          </View>
          <View style={s.filterRow}>
            <View style={{ flex: 1, marginRight: 6 }}>
              <Picker value={filters.work_type || ""} placeholder="Çalışma şekli"
                options={[{ value: "", label: "Tüm çalışma şekilleri" }, ...WORK_TYPES]}
                onChange={(v) => setFilter({ work_type: v || undefined })} />
            </View>
            <View style={{ flex: 1 }}>
              <Picker value={filters.specialty || ""} placeholder="Branş"
                options={[{ value: "", label: "Tüm branşlar" }, ...specialties.map((sp) => ({ value: sp, label: sp }))]}
                onChange={(v) => setFilter({ specialty: v || undefined })} />
            </View>
          </View>
          {hasFilters ? (
            <Pressable accessibilityRole="button" onPress={() => setFilters({})} style={{ alignSelf: "flex-end", padding: 8 }}>
              <Text style={{ color: C.blue, fontWeight: "800" }}>Filtreleri temizle ✕</Text>
            </Pressable>
          ) : null}
        </View>
      }
      renderItem={(listing: clinic.JobListing) => (
        <Pressable accessibilityRole="button" style={s.card} onPress={() => navigation.navigate("ClinicListingDetail", { id: listing.id })}>
          <View style={{ flexDirection: "row", alignItems: "center" }}>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={s.cardTitle} numberOfLines={1}>{listing.title}</Text>
              <Text style={s.cardSub} numberOfLines={1}>{listing.clinic_name}{listing.clinic_verified ? " ✓" : ""}</Text>
            </View>
            {listing.status === "PUBLISHED" && <View style={s.statusBadge}><Text style={s.statusBadgeText}>Yayında</Text></View>}
          </View>
          <Text style={s.cardSub}>📍 {listing.city} · {listing.district}</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginTop: 6 }}>
            <Chip label={statusLabel(Object.fromEntries(WORK_TYPES.map((w) => [w.value, w.label])), listing.work_type)} active={false} onPress={() => {}} />
            <Chip label={listing.specialty || (listing.hekim_type === "SPECIALIST" ? "Uzman" : "Genel Diş Hekimi")} active={false} onPress={() => {}} />
          </View>
        </Pressable>
      )}
      keyExtractor={(l: clinic.JobListing) => "l" + l.id}
    />
  );
}

// === İş ilanı detay ===
export function ClinicListingDetail({ token, user, route, navigation }: {
  token: string; user: User; route: any; navigation: any;
}) {
  const id = Number(route?.params?.id || 0);
  const [listing, setListing] = useState<clinic.JobListing | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [applyBusy, setApplyBusy] = useState(false);
  const [applied, setApplied] = useState(false);
  useEffect(() => {
    let active = true;
    setBusy(true);
    clinic.getJobListing(token, id)
      .then((l) => { if (active) { setListing(l); setError(""); } })
      .catch((e) => { if (active) setError(message(e)); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [token, id]);
  const apply = async () => {
    if (applyBusy) return;
    setApplyBusy(true);
    try {
      const key = await SecureStore.getItemAsync("dai.clinic.apply." + id);
      const requestKey = key || Crypto.randomUUID();
      if (!key) await SecureStore.setItemAsync("dai.clinic.apply." + id, requestKey);
      const result = await clinic.applyToListing(token, id, requestKey);
      setApplied(true);
      Alert.alert("Başvurunuz alındı", "İlan sahibi başvurunuzu inceleyip size dönecek." + (result.replayed ? " (Bu ilana zaten başvurmuştunuz.)" : ""));
    } catch (e) {
      Alert.alert("Başvuru tamamlanamadı", message(e));
    } finally { setApplyBusy(false); }
  };
  const openMessage = async () => {
    try {
      const conv = await clinic.openConversation(token, listing?.publisher_name ? (listing as any).publisher_user_id || 0 : 0);
      navigation.navigate("ClinicChat", { conversationId: conv.conversation_id });
    } catch (e) {
      Alert.alert("Konuşma açılamadı", message(e));
    }
  };
  if (busy) return <View style={s.center}><ActivityIndicator /></View>;
  if (error || !listing) return <View style={{ flex: 1, padding: 16, backgroundColor: C.bg }}><EmptyState title="İlan açılamadı" body={error || "İlan bulunamadı."} retry={() => navigation.goBack()} /></View>;
  const mine = listing.publisher_name === user.display_name; // detay ekranında düzenleme ilanlarım ekranından
  return (
    <ScrollView style={{ flex: 1, backgroundColor: C.bg }} contentContainerStyle={{ padding: 14, paddingBottom: 48 }}>
      <View style={s.card}>
        <Text style={[s.screenTitle, { marginBottom: 4 }]}>{listing.title}</Text>
        <Text style={s.cardSub}>{listing.clinic_name}{listing.clinic_verified ? " ✓" : ""}</Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 10 }}>
          <Chip label={"📍 " + listing.city + " · " + listing.district} active={false} onPress={() => {}} />
          <Chip label={statusLabel(Object.fromEntries(WORK_TYPES.map((w) => [w.value, w.label])), listing.work_type)} active={false} onPress={() => {}} />
          <Chip label={listing.hekim_type === "SPECIALIST" ? (listing.specialty || "Uzman") : "Genel Diş Hekimi"} active={false} onPress={() => {}} />
        </View>
        {!!listing.expires_at && (
          <Text style={s.cardSub}>Son başvuru: {new Date(listing.expires_at).toLocaleDateString("tr-TR")}</Text>
        )}
      </View>
      <View style={s.card}>
        <Text style={s.sectionTitle}>İş Detayları</Text>
        <Text style={s.body}>{listing.description}</Text>
        <Text style={s.cardSub}>Çalışma günleri: {listing.work_days}</Text>
        <Text style={s.cardSub}>Çalışma saatleri: {listing.work_hours}</Text>
        {!!listing.experience_required && <Text style={s.cardSub}>Deneyim: {listing.experience_required}</Text>}
        {!!listing.salary_range && <Text style={s.cardSub}>Ücret: {listing.salary_range}</Text>}
      </View>
      {!!listing.benefits && (
        <View style={s.card}>
          <Text style={s.sectionTitle}>Sunulan İmkanlar</Text>
          {listing.benefits.split("\n").filter((line) => line.trim()).map((line, index) => (
            <Text key={index} style={s.body}>✔ {line.replace(/^[-•]\s*/, "")}</Text>
          ))}
        </View>
      )}
      <View style={s.card}>
        <Text style={s.sectionTitle}>Başvuru</Text>
        <Text style={s.cardSub}>İletişim: {listing.contact_method}</Text>
        <Text style={s.cardSub}>{listing.application_count} başvuru</Text>
      </View>
      <View style={{ marginTop: 12 }}>
        {applied ? (
          <View style={s.successBox}><Text style={s.successText}>Başvurunuz alındı. Bildirimlerle takip edebilirsiniz.</Text></View>
        ) : (
          <Button title="Başvur" onPress={() => void apply()} disabled={applyBusy} />
        )}
      </View>
    </ScrollView>
  );
}

// === İş ilanı oluştur / düzenle ===
const LISTING_DRAFT_KEY = (userId: number) => "dai.clinic.listingDraft." + userId;
export function ClinicListingCreate({ token, user, route, navigation }: {
  token: string; user: User; route: any; navigation: any;
}) {
  const editId = route?.params?.editId ? Number(route.params.editId) : null;
  const [clinics, setClinics] = useState<clinic.Clinic[]>([]);
  const [specialties, setSpecialties] = useState<string[]>([]);
  const [form, setForm] = useState({
    clinic_id: 0, title: "", city: "", district: "", address: "",
    hekim_type: "GENERAL", specialty: "", work_type: "FULL_TIME",
    experience_required: "", work_days: "", work_hours: "", salary_range: "",
    description: "", benefits: "", contact_method: "Uygulama içi mesaj",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    void (async () => {
      try {
        const me = await clinic.getNetworkMe(token);
        setClinics(me.clinics.filter((c) => c.can_publish_listings));
      } catch (e) { setError(message(e)); }
      try {
        const options = await clinic.getPartnershipProfile(token);
        setSpecialties(options.options.specialties);
      } catch {}
      if (editId) {
        try {
          const listing = await clinic.getJobListing(token, editId);
          setForm((f) => ({
            ...f,
            clinic_id: listing.clinic_id, title: listing.title, city: listing.city,
            district: listing.district, address: listing.address || "",
            hekim_type: listing.hekim_type, specialty: listing.specialty || "",
            work_type: listing.work_type, experience_required: listing.experience_required || "",
            work_days: listing.work_days || "", work_hours: listing.work_hours || "",
            salary_range: listing.salary_range || "", description: listing.description || "",
            benefits: listing.benefits || "", contact_method: listing.contact_method || "",
          }));
        } catch (e) { setError(message(e)); }
      } else {
        // Taslak: son formla devam (yalnızca yeni ilan akışında).
        try {
          const raw = await SecureStore.getItemAsync(LISTING_DRAFT_KEY(user.id));
          if (raw) setForm((f) => ({ ...f, ...JSON.parse(raw), clinic_id: f.clinic_id || JSON.parse(raw).clinic_id || 0 }));
        } catch {}
      }
      setLoaded(true);
    })();
  }, [token, editId, user.id]);
  // Taslağı koru (yalnızca yeni ilan).
  useEffect(() => {
    if (!loaded || editId) return;
    void SecureStore.setItemAsync(LISTING_DRAFT_KEY(user.id), JSON.stringify(form)).catch(() => {});
  }, [form, loaded, editId, user.id]);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const required = [
    ["title", form.title], ["city", form.city], ["district", form.district], ["address", form.address],
    ["work_days", form.work_days], ["work_hours", form.work_hours],
    ["description", form.description], ["contact_method", form.contact_method],
  ] as const;
  const missing: string[] = required.filter(([, v]) => !String(v).trim()).map(([label]) => label);
  if (form.hekim_type === "SPECIALIST" && !form.specialty.trim()) missing.push("Uzmanlık branşı");
  const submit = async (publish: boolean) => {
    if (busy) return;
    if (!form.clinic_id) { setError("Önce bir klinik seçin veya Klinik Bilgilerim'den klinik ekleyin."); return; }
    if (missing.length) { setError("Zorunlu alanları doldurun: " + missing.join(", ")); return; }
    setBusy(true); setError("");
    try {
      if (editId) {
        await clinic.updateJobListing(token, editId, { ...form, publish: true, idempotency_key: "edit-" + Crypto.randomUUID().replace(/-/g, "") });
        Alert.alert("İlan güncellendi", "Değişiklikler kaydedildi.");
      } else {
        const key = Crypto.randomUUID().replace(/-/g, "");
        await clinic.createJobListing(token, { ...form, publish, expires_in_days: 30, idempotency_key: key });
        await SecureStore.deleteItemAsync(LISTING_DRAFT_KEY(user.id)).catch(() => {});
        Alert.alert(publish ? "İlan yayınlandı" : "Taslak kaydedildi", publish
          ? "İlanınız adaylara göründü. Başvurular İlanlarım ekranında."
          : "Taslağı İlanlarım ekranından yayına alabilirsiniz.");
      }
      navigation.goBack();
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  };
  if (!loaded) return <View style={s.center}><ActivityIndicator /></View>;
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: C.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
        <Text style={s.screenTitle}>{editId ? "İlanı Düzenle" : "İş İlanı Oluştur"}</Text>
        <Field label="Klinik" required>
          {clinics.length === 0 ? (
            <View style={s.emptyCard}>
              <Text style={s.emptyBody}>İlan yayınlamak için kliniğiniz olmalı. Klinik Bilgilerim'den kliniğinizi ekleyin.</Text>
              <Button title="Klinik Bilgilerim'e git" tone="soft" onPress={() => navigation.navigate("ClinicMyClinics")} />
            </View>
          ) : (
            <Picker value={form.clinic_id ? String(form.clinic_id) : ""} placeholder="Klinik seçin"
              options={clinics.map((c) => ({ value: String(c.id), label: c.name + " — " + c.city }))}
              onChange={(v) => {
                const clinicRow = clinics.find((c) => String(c.id) === v);
                set({ clinic_id: Number(v), city: clinicRow?.city || form.city, district: clinicRow?.district || form.district, address: clinicRow?.address || form.address });
              }} />
          )}
        </Field>
        <Field label="İlan başlığı" required>
          <TextInput style={s.input} value={form.title} onChangeText={(v) => set({ title: v })} maxLength={140} placeholder="Örn: Diş Hekimi Aranıyor" placeholderTextColor={C.muted} />
        </Field>
        <Field label="İl" required>
          <Picker value={form.city} placeholder="İl seçin" options={TR_CITIES.map((c) => ({ value: c, label: c }))} onChange={(v) => set({ city: v })} />
        </Field>
        <Field label="İlçe" required>
          <TextInput style={s.input} value={form.district} onChangeText={(v) => set({ district: v })} maxLength={60} placeholder="Örn: Kadıköy" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Açık adres" required>
          <TextInput style={s.input} value={form.address} onChangeText={(v) => set({ address: v })} maxLength={300} multiline placeholder="Kliniğin açık adresi" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Aranan hekim türü" required>
          <Picker value={form.hekim_type} options={HEKIM_TYPES} onChange={(v) => set({ hekim_type: v })} placeholder="Hekim türü" />
        </Field>
        {form.hekim_type === "SPECIALIST" && (
          <Field label="Uzmanlık branşı" required hint="Branşlar doğrulanmış listeden seçilir.">
            <Picker value={form.specialty} placeholder="Branş seçin"
              options={specialties.map((sp) => ({ value: sp, label: sp }))}
              onChange={(v) => set({ specialty: v })} />
          </Field>
        )}
        <Field label="Çalışma şekli" required>
          <Picker value={form.work_type} options={WORK_TYPES} onChange={(v) => set({ work_type: v })} placeholder="Çalışma şekli" />
        </Field>
        <Field label="Deneyim şartı">
          <TextInput style={s.input} value={form.experience_required} onChangeText={(v) => set({ experience_required: v })} maxLength={120} placeholder="Örn: En az 3 yıl" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Çalışma günleri" required>
          <TextInput style={s.input} value={form.work_days} onChangeText={(v) => set({ work_days: v })} maxLength={160} placeholder="Örn: Pazartesi - Cuma" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Çalışma saatleri" required>
          <TextInput style={s.input} value={form.work_hours} onChangeText={(v) => set({ work_hours: v })} maxLength={160} placeholder="Örn: 09:00 - 18:00" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Maaş / ücret aralığı" hint="İsteğe bağlı.">
          <TextInput style={s.input} value={form.salary_range} onChangeText={(v) => set({ salary_range: v })} maxLength={120} placeholder="Örn: Görüşülecek" placeholderTextColor={C.muted} />
        </Field>
        <Field label="İş tanımı" required>
          <TextInput style={[s.input, { minHeight: 110 }]} value={form.description} onChangeText={(v) => set({ description: v })} maxLength={4000} multiline textAlignVertical="top" placeholder="Kliniğiniz, beklentileriniz ve ekibiniz hakkında bilgi verin." placeholderTextColor={C.muted} />
        </Field>
        <Field label="Sunulan imkanlar" hint="Her satıra bir imkan yazın.">
          <TextInput style={[s.input, { minHeight: 80 }]} value={form.benefits} onChangeText={(v) => set({ benefits: v })} maxLength={1000} multiline textAlignVertical="top" placeholder="Örn: Özel sağlık sigortası" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Başvuru iletişim yöntemi" required>
          <TextInput style={s.input} value={form.contact_method} onChangeText={(v) => set({ contact_method: v })} maxLength={200} placeholder="Örn: Uygulama içi mesaj" placeholderTextColor={C.muted} />
        </Field>
        {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
        {editId ? (
          <Button title="Değişiklikleri Kaydet" onPress={() => void submit(true)} disabled={busy || !!missing.length} />
        ) : (
          <>
            <Button title="İlanı Yayınla" onPress={() => void submit(true)} disabled={busy || !!missing.length} />
            <Button title="Taslak Olarak Kaydet" tone="outline" onPress={() => void submit(false)} disabled={busy || !form.title.trim()} />
          </>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

// === İlanlarım: yönetim + başvurular ===
export function ClinicMyListings({ token, user, route, navigation }: {
  token: string; user: User; route: any; navigation: any;
}) {
  const [tab, setTab] = useState<"listings" | "applications">("listings");
  const openCreateChoice = () => {
    Alert.alert(
      "İlan türü seçin",
      "Nasıl bir ilan vermek istersiniz?",
      [
        { text: "İş İlanı", onPress: () => navigation.navigate("ClinicListingCreate") },
        { text: "İş Ortağı İlanı", onPress: () => navigation.navigate("ClinicPartnershipEditor") },
        { text: "Vazgeç", style: "cancel" },
      ],
    );
  };
  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={s.tabRow}>
        <Pressable accessibilityRole="button" onPress={() => setTab("listings")} style={[s.tabButton, tab === "listings" && s.tabActive]}>
          <Text style={[s.tabText, tab === "listings" && s.tabTextActive]}>İlanlarım</Text>
        </Pressable>
        <Pressable accessibilityRole="button" onPress={() => setTab("applications")} style={[s.tabButton, tab === "applications" && s.tabActive]}>
          <Text style={[s.tabText, tab === "applications" && s.tabTextActive]}>Başvurularım</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="Yeni ilan oluştur" onPress={openCreateChoice} style={s.fabSmall}>
          <Text style={s.fabSmallText}>+ İlan</Text>
        </Pressable>
      </View>
      {tab === "listings" ? <MyListingsList token={token} navigation={navigation} route={route} /> : <MyApplicationsList token={token} />}
    </View>
  );
}

function MyListingsList({ token, navigation, route }: { token: string; navigation: any; route: any }) {
  const [items, setItems] = useState<clinic.JobListing[]>([]);
  const [partner, setPartner] = useState<clinic.PartnershipProfile | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [openApplications, setOpenApplications] = useState<number | null>(null);
  const load = useCallback(async () => {
    setBusy(true); setError("");
    try {
      let all: clinic.JobListing[] = [];
      let before: number | null = null;
      for (let page = 0; page < 5; page++) {
        const result = await clinic.getMyJobListings(token, before);
        all = [...all, ...result.items];
        if (result.next_before === null) break;
        before = result.next_before;
      }
      setItems(all); setError("");
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token]);
  useEffect(() => { void load(); }, [load]);
  // Ortaklık ilanı (profil) ayrı yüklenir: hata ilan listesini etkilemesin.
  useEffect(() => {
    void (async () => {
      try { setPartner((await clinic.getPartnershipProfile(token)).profile); }
      catch { setPartner(null); }
    })();
  }, [token]);
  const changeStatus = async (listing: clinic.JobListing, status: string) => {
    try {
      await clinic.setListingStatus(token, listing.id, status);
      void load();
    } catch (e) { Alert.alert("Durum değiştirilemedi", message(e)); }
  };
  const statusActions = (listing: clinic.JobListing) => {
    const actions: Array<[string, string]> = [];
    if (listing.status === "DRAFT" || listing.status === "PAUSED") actions.push(["Yayına al", "PUBLISHED"]);
    if (listing.status === "PUBLISHED") actions.push(["Durdur", "PAUSED"], ["Dolduruldu", "FILLED"], ["Kapat", "CLOSED"]);
    return actions;
  };
  return (
    <View style={{ flex: 1 }}>
      {!!error && <EmptyState title="İlanlar yüklenemedi" body={error} retry={() => void load()} />}
      {!error && !busy && !items.length && (
        <EmptyState title="Henüz ilanınız yok" body="Yeni İlan düğmesiyle ilk ilanınızı yayınlayın." />
      )}
      {partner ? (
        <View style={[s.card, { backgroundColor: C.tealSoft, borderWidth: 1, borderColor: "#BFE3D9" }]}>
          <Pressable accessibilityRole="button" onPress={() => navigation.navigate("ClinicPartnershipEditor")}>
            <View style={{ flexDirection: "row", alignItems: "center", marginBottom: 6 }}>
              <View style={[s.typeBadge, { backgroundColor: C.teal }]}>
                <Text style={s.typeBadgeText}>İş Ortağı İlanı</Text>
              </View>
              <View style={[s.statusBadge, { marginLeft: "auto" }, partner.is_public !== false && { backgroundColor: "#E7F6EC" }]}>
                <Text style={[s.statusBadgeText, partner.is_public !== false && { color: C.green }]}>{partner.is_public !== false ? "Yayında" : "Gizli"}</Text>
              </View>
              <Pressable accessibilityRole="button" accessibilityLabel="İş ortağı ilanı düzenle" onPress={() => navigation.navigate("ClinicPartnershipEditor")} style={s.listingMenu}>
                <Text style={s.listingMenuText}>⋯</Text>
              </Pressable>
            </View>
            <Text style={s.cardTitle} numberOfLines={1}>{partner.professional_title || (partner.hekim_type === "SPECIALIST" ? "Uzman Diş Hekimi" : "Diş Hekimi")}</Text>
            <Text style={s.cardSub} numberOfLines={1}>🤝 {partner.seeking_label}{partner.city ? " · 📍 " + partner.city : ""}</Text>
            {partner.updated_at ? <Text style={s.cardSub}>Güncelleme: {new Date(partner.updated_at).toLocaleDateString("tr-TR")}</Text> : null}
          </Pressable>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
            <Button title="Düzenle" tone="outline" compact onPress={() => navigation.navigate("ClinicPartnershipEditor")} />
          </View>
        </View>
      ) : null}
      {items.map((listing) => (
        <View key={listing.id} style={s.card}>
          <Pressable accessibilityRole="button" onPress={() => navigation.navigate("ClinicListingDetail", { id: listing.id })}>
            <View style={{ flexDirection: "row", alignItems: "center", marginBottom: 4 }}>
              <View style={[s.typeBadge, { backgroundColor: C.blue }]}>
                <Text style={s.typeBadgeText}>İş İlanı</Text>
              </View>
              <View style={[s.statusBadge, { marginLeft: "auto" }, listing.status === "PUBLISHED" && { backgroundColor: "#E7F6EC" }, listing.status === "DRAFT" && { backgroundColor: "#EEF2F7" }, ["EXPIRED", "CLOSED"].includes(listing.status) && { backgroundColor: "#FDECEC" }]}>
                <Text style={[s.statusBadgeText, listing.status === "PUBLISHED" && { color: C.green }, ["EXPIRED", "CLOSED"].includes(listing.status) && { color: C.red }]}>{statusLabel(LISTING_STATUS_LABELS, listing.status)}</Text>
              </View>
            </View>
            <Text style={[s.cardTitle]} numberOfLines={1}>{listing.title}</Text>
            <Text style={s.cardSub}>{listing.clinic_name} · {listing.city} / {listing.district}</Text>
            <Text style={s.cardSub}>{listing.application_count} başvuru</Text>
          </Pressable>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
            <Button title="Düzenle" tone="outline" compact onPress={() => navigation.navigate("ClinicListingCreate", { editId: listing.id })} />
            <Button title="Başvurular" tone="soft" compact onPress={() => setOpenApplications(openApplications === listing.id ? null : listing.id)} />
            {statusActions(listing).map(([label, status]) => (
              <Button key={status} title={label} tone="soft" compact onPress={() => void changeStatus(listing, status)} />
            ))}
          </View>
          {openApplications === listing.id ? (
            <ListingApplications token={token} listingId={listing.id} />
          ) : null}
        </View>
      ))}
      {busy ? <ActivityIndicator style={{ margin: 14 }} /> : null}
    </View>
  );
}

function ListingApplications({ token, listingId }: { token: string; listingId: number }) {
  const [items, setItems] = useState<clinic.JobApplication[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setBusy(true); setError("");
    try { setItems((await clinic.getListingApplications(token, listingId)).items); }
    catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token, listingId]);
  useEffect(() => { void load(); }, [load]);
  const review = async (applicationId: number, status: string) => {
    try { await clinic.reviewApplication(token, applicationId, status); void load(); }
    catch (e) { Alert.alert("Değerlendirilemedi", message(e)); }
  };
  if (busy) return <ActivityIndicator style={{ margin: 8 }} />;
  if (error) return <Text style={s.errorText}>{error}</Text>;
  if (!items.length) return <Text style={s.cardSub}>Bu ilana henüz başvuru yok.</Text>;
  return (
    <View style={{ marginTop: 10, borderTopWidth: 1, borderTopColor: C.line, paddingTop: 10 }}>
      {items.map((application) => (
        <View key={application.id} style={s.applicationRow}>
          <Avatar name={application.applicant.display_name} photoUrl={application.applicant.photo_url} token={token} size={36} />
          <View style={{ flex: 1, marginLeft: 8 }}>
            <Text style={s.cardTitle} numberOfLines={1}>{application.applicant.display_name}</Text>
            <Text style={s.cardSub}>{statusLabel(APPLICATION_STATUS_LABELS, application.status)} · {new Date(application.created_at).toLocaleDateString("tr-TR")}</Text>
          </View>
          {["SENT", "REVIEWED"].includes(application.status) ? (
            <View style={{ flexDirection: "row", gap: 6 }}>
              <Button title="Kabul" tone="soft" compact onPress={() => void review(application.id, "ACCEPTED")} />
              <Button title="Reddet" tone="soft" compact onPress={() => void review(application.id, "REJECTED")} />
              {application.status === "SENT" ? (
                <Button title="İncelendi" tone="soft" compact onPress={() => void review(application.id, "REVIEWED")} />
              ) : null}
            </View>
          ) : null}
        </View>
      ))}
    </View>
  );
}

function MyApplicationsList({ token }: { token: string }) {
  const [items, setItems] = useState<clinic.MyApplication[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    void (async () => {
      setBusy(true); setError("");
      try { setItems((await clinic.getMyApplications(token)).items); }
      catch (e) { setError(message(e)); }
      finally { setBusy(false); }
    })();
  }, [token]);
  return (
    <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 40 }}>
      {!!error && <EmptyState title="Başvurular yüklenemedi" body={error} />}
      {!error && !busy && !items.length && (
        <EmptyState title="Henüz başvurunuz yok" body="İş İlanları ekranındaki ilanlara Başvur ile başvurabilirsiniz." />
      )}
      {items.map((application) => (
        <View key={application.id} style={s.card}>
          <Text style={s.cardTitle} numberOfLines={1}>{application.listing.title}</Text>
          <Text style={s.cardSub}>{application.listing.clinic_name} · {application.listing.city}</Text>
          <Text style={s.cardSub}>{statusLabel(APPLICATION_STATUS_LABELS, application.status)} · {new Date(application.created_at).toLocaleDateString("tr-TR")}</Text>
        </View>
      ))}
      {busy ? <ActivityIndicator style={{ margin: 14 }} /> : null}
    </ScrollView>
  );
}

// === İş Ortağını Bul ===
export function ClinicPartnerships({ token, navigation }: { token: string; navigation: any }) {
  const [filters, setFilters] = useState<clinic.PartnershipFilters>({});
  const [specialties, setSpecialties] = useState<string[]>([]);
  const [options, setOptions] = useState<clinic.PartnershipOptions | null>(null);
  useEffect(() => {
    void clinic.getPartnershipProfile(token)
      .then((r) => { setOptions(r.options); setSpecialties(r.options.specialties); })
      .catch(() => {});
  }, [token]);
  const load = useCallback((before?: number | null) => clinic.discoverPartnerships(token, filters, before), [token, filters]);
  const setFilter = (patch: Partial<clinic.PartnershipFilters>) => setFilters((f) => ({ ...f, ...patch }));
  const hasFilters = !!(filters.city || filters.district || filters.hekim_type || filters.specialty || filters.seeking_kind || filters.intent || filters.partnership_model || filters.clinic_owner !== undefined || filters.q);
  return (
    <ListScreen
      token={token}
      load={load}
      header="İş Ortağını Bul"
      headerRight={
        <Button title="İlan Ver" compact onPress={() => navigation.navigate("ClinicPartnershipEditor")} />
      }
      emptyTitle="Profil bulunamadı"
      emptyBody="Filtreleri değiştirin veya ortaklık profilinizi oluşturun."
      ListHeaderComponent={
        <View>
          <TextInput
            accessibilityLabel="Profil ara"
            style={[s.input, { marginBottom: 10 }]}
            placeholder="Profil ara..."
            placeholderTextColor={C.muted}
            value={filters.q || ""}
            onChangeText={(v) => setFilter({ q: v })}
            maxLength={100}
          />
          <View style={s.filterRow}>
            <View style={{ flex: 1, marginRight: 6 }}>
              <Picker value={filters.city || ""} placeholder="Şehir"
                options={[{ value: "", label: "Tüm iller" }, ...TR_CITIES.map((c) => ({ value: c, label: c }))]}
                onChange={(v) => setFilter({ city: v || undefined })} />
            </View>
            <View style={{ flex: 1 }}>
              <Picker value={filters.hekim_type || ""} placeholder="Hekim türü"
                options={[{ value: "", label: "Tüm hekim türleri" }, ...HEKIM_TYPES]}
                onChange={(v) => setFilter({ hekim_type: v || undefined })} />
            </View>
          </View>
          <View style={s.filterRow}>
            <View style={{ flex: 1, marginRight: 6 }}>
              <Picker value={filters.specialty || ""} placeholder="Branş"
                options={[{ value: "", label: "Tüm branşlar" }, ...specialties.map((sp) => ({ value: sp, label: sp }))]}
                onChange={(v) => setFilter({ specialty: v || undefined })} />
            </View>
            <View style={{ flex: 1 }}>
              <Picker value={filters.intent || ""} placeholder="Amaç"
                options={[
                  { value: "", label: "Tüm amaçlar" },
                  { value: "NEW_CLINIC", label: "Yeni klinik açmak" },
                  { value: "EXISTING_CLINIC", label: "Mevcut kliniğe ortak olmak" },
                ]}
                onChange={(v) => setFilter({ intent: v || undefined })} />
            </View>
          </View>
          <View style={s.filterRow}>
            <View style={{ flex: 1, marginRight: 6 }}>
              <Picker value={filters.partnership_model || ""} placeholder="Ortaklık modeli"
                options={[{ value: "", label: "Tüm modeller" }, ...(options?.partnership_models || [])]}
                onChange={(v) => setFilter({ partnership_model: v || undefined })} />
            </View>
            <View style={{ flex: 1 }}>
              <Picker value={filters.clinic_owner === undefined ? "" : String(filters.clinic_owner)} placeholder="Klinik sahipliği"
                options={[
                  { value: "", label: "Tümü" },
                  { value: "true", label: "Klinik sahibi" },
                  { value: "false", label: "Klinik sahibi değil" },
                ]}
                onChange={(v) => setFilter({ clinic_owner: v === "" ? undefined : v === "true" })} />
            </View>
          </View>
          {hasFilters ? (
            <Pressable accessibilityRole="button" onPress={() => setFilters({})} style={{ alignSelf: "flex-end", padding: 8 }}>
              <Text style={{ color: C.blue, fontWeight: "800" }}>Filtreleri temizle ✕</Text>
            </Pressable>
          ) : null}
        </View>
      }
      renderItem={(profile: clinic.PartnershipProfile) => (
        <View style={s.card}>
          <Pressable accessibilityRole="button" onPress={() => navigation.navigate("ClinicPartnershipProfile", { userId: profile.user_id })}>
            <View style={{ flexDirection: "row", alignItems: "center" }}>
              <Avatar name={profile.display_name} photoUrl={profile.photo_url} token={token} />
              <View style={{ flex: 1, marginLeft: 10, minWidth: 0 }}>
                <Text style={s.cardTitle} numberOfLines={1}>{profile.display_name}</Text>
                <Text style={s.cardSub} numberOfLines={1}>
                  {profile.professional_title || (profile.hekim_type === "SPECIALIST" ? "Uzman Diş Hekimi" : "Diş Hekimi")}
                  {profile.specialty ? " · " + profile.specialty : ""}
                </Text>
                <Text style={s.cardSub} numberOfLines={1}>
                  📍 {profile.city || "—"}{profile.experience_years != null ? " · " + profile.experience_years + " yıl deneyim" : ""}
                </Text>
              </View>
            </View>
            <View style={{ marginTop: 8 }}>
              <Chip label={profile.seeking_label} active onPress={() => {}} />
            </View>
            {!!profile.intro && <Text style={[s.cardSub, { marginTop: 6 }]} numberOfLines={2}>{profile.intro}</Text>}
          </Pressable>
          <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
            <View style={{ flex: 1 }}>
              <Button title="Profili Gör" tone="outline" onPress={() => navigation.navigate("ClinicPartnershipProfile", { userId: profile.user_id })} />
            </View>
            <View style={{ flex: 1 }}>
              <Button title="Teklif Et" onPress={() => navigation.navigate("ClinicOfferCompose", { receiverUserId: profile.user_id })} />
            </View>
          </View>
        </View>
      )}
      keyExtractor={(p: clinic.PartnershipProfile) => "p" + p.user_id}
    />
  );
}

// === Ortaklık profili (herkese açık görünüm) ===
export function ClinicPartnershipProfileScreen({ token, route, navigation }: {
  token: string; route: any; navigation: any;
}) {
  const userId = Number(route?.params?.userId || 0);
  const [profile, setProfile] = useState<clinic.PartnershipProfile | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setBusy(true);
    clinic.getPartnershipPublic(token, userId)
      .then((p) => { if (active) { setProfile(p); setError(""); } })
      .catch((e) => { if (active) setError(message(e)); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [token, userId]);
  if (busy) return <View style={s.center}><ActivityIndicator /></View>;
  if (error || !profile) {
    return (
      <View style={{ flex: 1, padding: 16, backgroundColor: C.bg }}>
        <EmptyState title="Profil açılamadı" body={error || "Profil bulunamadı."} retry={() => navigation.goBack()} />
      </View>
    );
  }
  return (
    <ScrollView style={{ flex: 1, backgroundColor: C.bg }} contentContainerStyle={{ padding: 14, paddingBottom: 48 }}>
      <View style={s.card}>
        <View style={{ flexDirection: "row", alignItems: "center" }}>
          <Avatar name={profile.display_name} photoUrl={profile.photo_url} token={token} size={64} />
          <View style={{ flex: 1, marginLeft: 12 }}>
            <Text style={s.screenTitle}>{profile.display_name}</Text>
            <Text style={s.cardSub}>
              {profile.professional_title || (profile.hekim_type === "SPECIALIST" ? "Uzman Diş Hekimi" : "Diş Hekimi")}
              {profile.specialty ? " · " + profile.specialty : ""}
            </Text>
            {!profile.basic && <Text style={s.cardSub}>📍 {profile.city || "—"}{profile.experience_years != null ? " · " + profile.experience_years + " yıl deneyim" : ""}</Text>}
          </View>
        </View>
        {!profile.basic && (
          <View style={{ marginTop: 10 }}>
            <Chip label={profile.seeking_label} active onPress={() => {}} />
            {profile.is_clinic_owner ? <Text style={[s.cardSub, { marginTop: 6 }]}>Klinik sahibi</Text> : null}
          </View>
        )}
      </View>
      {!!profile.intro && (
        <View style={s.card}>
          <Text style={s.sectionTitle}>Hakkında</Text>
          <Text style={s.body}>{profile.intro}</Text>
        </View>
      )}
      {!!profile.partnership_expectation && (
        <View style={s.card}>
          <Text style={s.sectionTitle}>Ortaklık Beklentisi</Text>
          <Text style={s.body}>{profile.partnership_expectation}</Text>
        </View>
      )}
      {!profile.basic && (
      <View style={s.card}>
        <Text style={s.sectionTitle}>Ortaklık Bilgileri</Text>
        {!!profile.planned_opening && <Text style={s.cardSub}>Planlanan açılış: {profile.planned_opening}</Text>}
        {!!profile.partnership_model_label && <Text style={s.cardSub}>Ortaklık modeli: {profile.partnership_model_label}</Text>}
        {!!profile.interested_cities && <Text style={s.cardSub}>İlgilendiği şehirler: {profile.interested_cities}</Text>}
        {!profile.planned_opening && !profile.partnership_model_label && !profile.interested_cities && (
          <Text style={s.cardSub}>Ortaklık ayrıntısı paylaşılmamış.</Text>
        )}
      </View>
      )}
      <View style={{ marginTop: 12 }}>
        {!profile.basic && <Button title="Teklif Et" onPress={() => navigation.navigate("ClinicOfferCompose", { receiverUserId: profile.user_id })} />}
        <Button title="Mesaj Gönder" tone="outline" onPress={() => navigation.navigate("ClinicChatCompose", { otherUserId: profile.user_id, title: profile.display_name })} />
        <Button title="Profili Şikayet Et" tone="soft" onPress={() => {
          Alert.alert("Profili şikayet et", "Bu profili neden şikayet ediyorsunuz?", [
            { text: "İptal", style: "cancel" },
            { text: "Yanıltıcı bilgi", onPress: () => void clinic.reportContent(token, "PROFILE", profile.user_id, "WRONG_INFO").catch(() => {}) },
            { text: "Kötüye kullanım", style: "destructive", onPress: () => void clinic.reportContent(token, "PROFILE", profile.user_id, "ABUSE").catch(() => {}) },
          ]);
        }} />
      </View>
    </ScrollView>
  );
}

// === Teklif gönder ===
export function ClinicOfferCompose({ token, route, navigation }: {
  token: string; route: any; navigation: any;
}) {
  const receiverUserId = route?.params?.receiverUserId ? Number(route.params.receiverUserId) : 0;
  const listingId = route?.params?.listingId ? Number(route.params.listingId) : null;
  const listingTitle = route?.params?.listingTitle ? String(route.params.listingTitle) : null;
  const [profile, setProfile] = useState<clinic.PartnershipProfile | null>(null);
  const [form, setForm] = useState({
    offer_type: listingId ? "WORK_AT_YOUR_CLINIC" : "OPEN_CLINIC_TOGETHER",
    title: listingTitle ? "Ortaklık Teklifi: " + listingTitle : "",
    description: "", city: "", meeting_at: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (receiverUserId) {
      void clinic.getPartnershipPublic(token, receiverUserId)
        .then(setProfile).catch(() => {});
    }
  }, [token, receiverUserId]);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const submit = async () => {
    if (busy) return;
    if (!receiverUserId) { setError("Bu ekran bir profilden veya ilandan açılmalı."); return; }
    if (!form.title.trim() || !form.description.trim()) { setError("Teklif başlığı ve açıklama zorunludur."); return; }
    setBusy(true); setError("");
    try {
      const key = Crypto.randomUUID().replace(/-/g, "");
      const result = await clinic.createOffer(token, {
        receiver_user_id: receiverUserId,
        offer_type: form.offer_type,
        title: form.title.trim(),
        description: form.description.trim(),
        city: form.city.trim() || undefined,
        meeting_at: form.meeting_at.trim() || undefined,
        listing_id: listingId || undefined,
        idempotency_key: key,
      });
      if (result.replayed) Alert.alert("Teklif zaten gönderilmiş", "Bu alıcıya aynı teklifi daha önce gönderdiniz.");
      else Alert.alert("Teklif gönderildi", "Alıcı bildirim alacak; yanıtı Tekliflerim ekranından görebilirsiniz.");
      navigation.goBack();
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  };
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: C.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
        <Text style={s.screenTitle}>Teklif Gönder</Text>
        {profile ? (
          <View style={s.card}>
            <View style={{ flexDirection: "row", alignItems: "center" }}>
              <Avatar name={profile.display_name} photoUrl={profile.photo_url} token={token} />
              <View style={{ marginLeft: 10 }}>
                <Text style={s.cardTitle}>{profile.display_name}</Text>
                <Text style={s.cardSub}>{profile.seeking_label}</Text>
              </View>
            </View>
          </View>
        ) : null}
        {listingTitle ? (
          <View style={s.card}><Text style={s.cardSub}>İlgili ilan: {listingTitle}</Text></View>
        ) : null}
        <Field label="Teklif türü" required>
          <Picker value={form.offer_type} options={OFFER_TYPES} onChange={(v) => set({ offer_type: v })} placeholder="Teklif türü" />
        </Field>
        <Field label="Teklif başlığı" required>
          <TextInput style={s.input} value={form.title} onChangeText={(v) => set({ title: v })} maxLength={140} placeholder="Örn: Ortak Klinik Teklifi" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Açıklama" required>
          <TextInput style={[s.input, { minHeight: 120 }]} value={form.description} onChangeText={(v) => set({ description: v })} maxLength={3000} multiline textAlignVertical="top" placeholder="Merhaba, birlikte modern bir klinik açmayı çok isterim. Görüşmek dileğiyle." placeholderTextColor={C.muted} />
        </Field>
        <Field label="Şehir">
          <Picker value={form.city} placeholder="Şehir seçin (isteğe bağlı)" options={[{ value: "", label: "Şehir seçilmedi" }, ...TR_CITIES.map((c) => ({ value: c, label: c }))]} onChange={(v) => set({ city: v })} />
        </Field>
        <Field label="Görüşme zamanı (isteğe bağlı)" hint="Örn: 2026-12-20 14:30">
          <TextInput style={s.input} value={form.meeting_at} onChangeText={(v) => set({ meeting_at: v })} maxLength={40} autoCapitalize="none" placeholder="YYYY-AA-GG SS:DD" placeholderTextColor={C.muted} />
        </Field>
        {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
        <Button title="Teklifi Gönder" onPress={() => void submit()} disabled={busy} />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

// === Tekliflerim ===
export function ClinicOffers({ token, route }: { token: string; route: any }) {
  const initial = route?.params?.tab === "sent" ? "sent" : "received";
  const [tab, setTab] = useState<"received" | "sent">(initial);
  const [items, setItems] = useState<clinic.Offer[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setBusy(true); setError("");
    try {
      setItems(tab === "sent" ? (await clinic.getOffersSent(token)).items : (await clinic.getOffersReceived(token)).items);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token, tab]);
  useEffect(() => { void load(); }, [load]);
  const decide = async (offer: clinic.Offer, decision: "ACCEPT" | "REJECT") => {
    try {
      const result = await clinic.decideOffer(token, offer.id, decision);
      Alert.alert(decision === "ACCEPT" ? "Teklif kabul edildi" : "Teklif reddedildi",
        decision === "ACCEPT" ? "Genel konuşma açıldı; Mesajlar sekmesinden yazışabilirsiniz."
          : "Karşı taraf bu kararı bildirim olarak alır.");
      void load();
    } catch (e) { Alert.alert("İşlem tamamlanamadı", message(e)); }
  };
  const withdraw = async (offer: clinic.Offer) => {
    try { await clinic.withdrawOffer(token, offer.id); void load(); }
    catch (e) { Alert.alert("Geri çekilemedi", message(e)); }
  };
  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={s.tabRow}>
        <Pressable accessibilityRole="button" onPress={() => setTab("received")} style={[s.tabButton, tab === "received" && s.tabActive]}>
          <Text style={[s.tabText, tab === "received" && s.tabTextActive]}>Gelen Teklifler</Text>
        </Pressable>
        <Pressable accessibilityRole="button" onPress={() => setTab("sent")} style={[s.tabButton, tab === "sent" && s.tabActive]}>
          <Text style={[s.tabText, tab === "sent" && s.tabTextActive]}>Gönderdiklerim</Text>
        </Pressable>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 40 }}>
        {!!error && <EmptyState title="Teklifler yüklenemedi" body={error} retry={() => void load()} />}
        {!error && !busy && !items.length && (
          <EmptyState title="Teklif yok" body={tab === "received" ? "Size gelen teklif burada listelenecek." : "Profellerden veya ilanlardan teklif gönderebilirsiniz."} />
        )}
        {items.map((offer) => (
          <View key={offer.id} style={s.card}>
            <Text style={s.cardTitle}>{offer.offer_type_label}</Text>
            <Text style={s.cardSub} numberOfLines={1}>{offer.title}</Text>
            <Text style={s.body} numberOfLines={3}>{offer.description}</Text>
            <Text style={s.cardSub}>
              {offer.direction === "SENT"
                ? "Alıcı: " + (offer.receiver?.display_name || "—")
                : "Gönderen: " + (offer.sender?.display_name || "—")}
              {offer.city ? " · " + offer.city : ""}
            </Text>
            <Text style={s.cardSub}>
              {statusLabel(OFFER_STATUS_LABELS, offer.status)} · {new Date(offer.created_at).toLocaleDateString("tr-TR")}
            </Text>
            {offer.direction === "RECEIVED" && offer.status === "PENDING" ? (
              <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
                <View style={{ flex: 1 }}><Button title="Kabul et" onPress={() => void decide(offer, "ACCEPT")} /></View>
                <View style={{ flex: 1 }}><Button title="Reddet" tone="outline" onPress={() => void decide(offer, "REJECT")} /></View>
                <View style={{ flex: 1 }}><Button title="Daha sonra" tone="soft" onPress={() => {}} /></View>
              </View>
            ) : null}
            {offer.direction === "SENT" && offer.status === "PENDING" ? (
              <View style={{ marginTop: 10 }}>
                <Button title="Geri çek" tone="soft" compact onPress={() => void withdraw(offer)} />
              </View>
            ) : null}
            {offer.direction === "SENT" && offer.status === "ACCEPTED" && offer.conversation_id ? (
              <View style={s.successBox}><Text style={s.successText}>Teklifiniz kabul edildi — konuşma açıldı.</Text></View>
            ) : null}
          </View>
        ))}
        {busy ? <ActivityIndicator style={{ margin: 14 }} /> : null}
      </ScrollView>
    </View>
  );
}

// === Klinik Bilgilerim ===
export function ClinicMyClinics({ token, user, navigation }: {
  token: string; user: User; navigation: any;
}) {
  const [me, setMe] = useState<clinic.NetworkMe | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<clinic.Clinic | "new" | null>(null);
  const load = useCallback(async () => {
    setBusy(true); setError("");
    try { setMe(await clinic.getNetworkMe(token)); }
    catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token]);
  useEffect(() => { void load(); }, [load]);
  const remove = (clinicRow: clinic.Clinic) => {
    Alert.alert("Kliniği kaldır", `"${clinicRow.name}" profilinizden kaldırılacak. Yayındaki ilanları kapanır.`, [
      { text: "Vazgeç", style: "cancel" },
      { text: "Kaldır", style: "destructive", onPress: async () => {
        try { await clinic.removeClinic(token, clinicRow.id); void load(); }
        catch (e) { Alert.alert("Kaldırılamadı", message(e)); }
      } },
    ]);
  };
  if (busy && !me) return <View style={s.center}><ActivityIndicator /></View>;
  return (
    <ScrollView style={{ flex: 1, backgroundColor: C.bg }} contentContainerStyle={{ padding: 14, paddingBottom: 48 }}>
      <Text style={s.screenTitle}>Klinik Bilgilerim</Text>
      {!!error && <EmptyState title="Bilgiler yüklenemedi" body={error} retry={() => void load()} />}
      <View style={[s.card, { flexDirection: "row", alignItems: "center" }]}>
        <View style={{ flex: 1 }}>
          <Text style={s.cardTitle}>Klinik sahibiyim</Text>
          <Text style={s.cardSub}>İlan yayınlayabilmek ve ortaklık ilanları için.</Text>
        </View>
        <Pressable accessibilityRole="switch" accessibilityState={{ checked: !!me?.clinic_owner }}
          onPress={async () => {
            if (!me) return;
            try { await clinic.setOwnerSetting(token, !me.clinic_owner); void load(); }
            catch (e) { Alert.alert("Değiştirilemedi", message(e)); }
          }} style={[s.switchTrack, me?.clinic_owner && { backgroundColor: C.blue }]}>
          <View style={[s.switchKnob, me?.clinic_owner && { alignSelf: "flex-end" }]} />
        </Pressable>
      </View>
      {(me?.clinics || []).map((clinicRow) => (
        <View key={clinicRow.id} style={s.card}>
          <Text style={s.cardTitle}>{clinicRow.name}</Text>
          <Text style={s.cardSub}>📍 {clinicRow.city} · {clinicRow.district}</Text>
          {!!clinicRow.address && <Text style={s.cardSub}>{clinicRow.address}</Text>}
          {!!clinicRow.phone && <Text style={s.cardSub}>☎ {clinicRow.phone}</Text>}
          {!!clinicRow.website && <Text style={s.cardSub}>{clinicRow.website}</Text>}
          <Text style={s.cardSub}>
            {clinicRow.verification_status === "VERIFIED" ? "✓ Doğrulanmış klinik" : "Doğrulama bekliyor"}
            {clinicRow.membership_role === "OWNER" ? " · Sahibi" : " · Üye"}
          </Text>
          <View style={{ flexDirection: "row", gap: 8, marginTop: 8 }}>
            <View style={{ flex: 1 }}><Button title="Düzenle" tone="outline" compact onPress={() => setEditing(clinicRow)} /></View>
            {clinicRow.membership_role === "OWNER" ? (
              <View style={{ flex: 1 }}><Button title="Kaldır" tone="soft" compact onPress={() => remove(clinicRow)} /></View>
            ) : null}
          </View>
        </View>
      ))}
      {!busy && me && !me.clinics.length ? (
        <EmptyState title="Kayıtlı kliniğiniz yok" body="Klinik ekleyerek iş ilanı yayınlayabilir, ortaklık ilanı verebilirsiniz." />
      ) : null}
      {!editing ? <Button title="+ Klinik Ekle" onPress={() => setEditing("new")} /> : null}
      {editing ? (
        <ClinicForm token={token} clinic={editing === "new" ? null : editing}
          onDone={() => { setEditing(null); void load(); }}
          onCancel={() => setEditing(null)} />
      ) : null}
    </ScrollView>
  );
}

function ClinicForm({ token, clinic: existing, onDone, onCancel }: {
  token: string; clinic: clinic.Clinic | null; onDone: () => void; onCancel: () => void;
}) {
  const [form, setForm] = useState({
    name: existing?.name || "", city: existing?.city || "", district: existing?.district || "",
    address: existing?.address || "", phone: existing?.phone || "", website: existing?.website || "",
    clinic_type: existing?.clinic_type || "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const submit = async () => {
    if (busy) return;
    const missing = (["name", "city", "district", "address"] as const).filter((k) => !String((form as any)[k] || "").trim());
    if (missing.length) { setError("Zorunlu alanları doldurun: Klinik adı, il, ilçe, adres."); return; }
    setBusy(true); setError("");
    try {
      if (existing) await clinic.updateClinic(token, existing.id, form);
      else await clinic.createClinic(token, form);
      Alert.alert(existing ? "Klinik güncellendi" : "Klinik eklendi", "Klinik bilgileriniz kaydedildi.");
      onDone();
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  };
  return (
    <View style={[s.card, { marginTop: 12 }]}>
      <Text style={s.sectionTitle}>{existing ? "Kliniği Düzenle" : "Yeni Klinik"}</Text>
      <Field label="Klinik adı" required>
        <TextInput style={s.input} value={form.name} onChangeText={(v) => set({ name: v })} maxLength={160} placeholder="Örn: Smile Dental Clinic" placeholderTextColor={C.muted} />
      </Field>
      <Field label="Klinik ili" required>
        <Picker value={form.city} placeholder="İl seçin" options={TR_CITIES.map((c) => ({ value: c, label: c }))} onChange={(v) => set({ city: v })} />
      </Field>
      <Field label="Klinik ilçesi" required>
        <TextInput style={s.input} value={form.district} onChangeText={(v) => set({ district: v })} maxLength={60} placeholder="Örn: Kadıköy" placeholderTextColor={C.muted} />
      </Field>
      <Field label="Klinik adresi" required>
        <TextInput style={s.input} value={form.address} onChangeText={(v) => set({ address: v })} maxLength={300} multiline placeholder="Açık adres" placeholderTextColor={C.muted} />
      </Field>
      <Field label="Klinik telefonu">
        <TextInput style={s.input} value={form.phone} onChangeText={(v) => set({ phone: v })} maxLength={32} keyboardType="phone-pad" placeholder="İsteğe bağlı" placeholderTextColor={C.muted} />
      </Field>
      <Field label="Klinik web sitesi">
        <TextInput style={s.input} value={form.website} onChangeText={(v) => set({ website: v })} maxLength={200} keyboardType="url" autoCapitalize="none" placeholder="İsteğe bağlı" placeholderTextColor={C.muted} />
      </Field>
      <Field label="Klinik türü">
        <Picker value={form.clinic_type} placeholder="İsteğe bağlı"
          options={[{ value: "", label: "Seçilmedi" }, { value: "Özel Klinik", label: "Özel Klinik" }, { value: "Poliklinik", label: "Poliklinik" }, { value: "Hastane", label: "Hastane" }, { value: "Ağız ve Diş Sağlığı Merkezi", label: "Ağız ve Diş Sağlığı Merkezi" }]}
          onChange={(v) => set({ clinic_type: v })} />
      </Field>
      {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
      <Button title={existing ? "Kaydet" : "Klinik Ekle"} onPress={() => void submit()} disabled={busy} />
      <Button title="Vazgeç" tone="soft" onPress={onCancel} />
    </View>
  );
}

// === Ortaklık Profilim ===
export function ClinicPartnershipEditor({ token, user, navigation }: {
  token: string; user: User; navigation: any;
}) {
  const [options, setOptions] = useState<clinic.PartnershipOptions | null>(null);
  const [form, setForm] = useState({
    is_public: true, seeking_kind: "OPEN_NEW_CLINIC", city: "", district: "",
    professional_title: "", hekim_type: "GENERAL", specialty: "",
    experience_years: "" as string, intro: "", partnership_expectation: "",
    planned_opening: "", partnership_model: "", interested_cities: "",
  });
  const [busy, setBusy] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    void (async () => {
      try {
        const result = await clinic.getPartnershipProfile(token);
        setOptions(result.options);
        if (result.profile) {
          setForm((f) => ({
            ...f,
            is_public: result.profile!.is_public !== false,
            seeking_kind: result.profile!.seeking_kind || f.seeking_kind,
            city: result.profile!.city || "", district: result.profile!.district || "",
            professional_title: result.profile!.professional_title || "",
            hekim_type: result.profile!.hekim_type || "GENERAL",
            specialty: result.profile!.specialty || "",
            experience_years: result.profile!.experience_years != null ? String(result.profile!.experience_years) : "",
            intro: result.profile!.intro || "",
            partnership_expectation: (result.profile as any).partnership_expectation || "",
            planned_opening: (result.profile as any).planned_opening || "",
            partnership_model: result.profile!.partnership_model || "",
            interested_cities: (result.profile as any).interested_cities || "",
          }));
        } else {
          setForm((f) => ({ ...f, professional_title: user.professional_title || "", specialty: user.specialty || "" }));
        }
      } catch (e) { setError(message(e)); }
      finally { setBusy(false); }
    })();
  }, [token, user.professional_title, user.specialty]);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const submit = async () => {
    if (saving) return;
    setSaving(true); setError("");
    try {
      await clinic.savePartnershipProfile(token, {
        ...form,
        experience_years: form.experience_years ? Number(form.experience_years) : null,
      });
      Alert.alert("İş ortağı ilanı kaydedildi", "İlanınız ortaklık filtrelerine girdi. İstediğinizde gizleyebilirsiniz.");
      navigation.goBack();
    } catch (e) { setError(message(e)); }
    finally { setSaving(false); }
  };
  if (busy) return <View style={s.center}><ActivityIndicator /></View>;
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: C.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
        <Text style={s.screenTitle}>İş Ortağı İlanı</Text>
        <View style={[s.card, { flexDirection: "row", alignItems: "center" }]}>
          <View style={{ flex: 1 }}>
            <Text style={s.cardTitle}>Profil herkese açık</Text>
            <Text style={s.cardSub}>Kapatırsanız profiliniz keşifte görünmez.</Text>
          </View>
          <Pressable accessibilityRole="switch" accessibilityState={{ checked: form.is_public }}
            onPress={() => set({ is_public: !form.is_public })}
            style={[s.switchTrack, form.is_public && { backgroundColor: C.blue }]}>
            <View style={[s.switchKnob, form.is_public && { alignSelf: "flex-end" }]} />
          </Pressable>
        </View>
        <Field label="Ortaklık arama durumu" required>
          <Picker value={form.seeking_kind} placeholder="Durum seçin"
            options={options?.seeking_kinds || []} onChange={(v) => set({ seeking_kind: v })} />
        </Field>
        <Field label="Şehir">
          <Picker value={form.city} placeholder="Şehir seçin (isteğe bağlı)"
            options={[{ value: "", label: "Seçilmedi" }, ...TR_CITIES.map((c) => ({ value: c, label: c }))]}
            onChange={(v) => set({ city: v })} />
        </Field>
        <Field label="İlçe">
          <TextInput style={s.input} value={form.district} onChangeText={(v) => set({ district: v })} maxLength={60} placeholder="İsteğe bağlı" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Mesleki unvan">
          <TextInput style={s.input} value={form.professional_title} onChangeText={(v) => set({ professional_title: v })} maxLength={80} placeholder="Örn: Uzman Diş Hekimi" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Hekim türü" required>
          <Picker value={form.hekim_type} options={HEKIM_TYPES} onChange={(v) => set({ hekim_type: v })} placeholder="Hekim türü" />
        </Field>
        {form.hekim_type === "SPECIALIST" ? (
          <Field label="Uzmanlık alanı" hint="Doğrulanmış branş listesinden seçilir.">
            <Picker value={form.specialty} placeholder="Branş seçin"
              options={[{ value: "", label: "Seçilmedi" }, ...(options?.specialties || []).map((sp) => ({ value: sp, label: sp }))]}
              onChange={(v) => set({ specialty: v })} />
          </Field>
        ) : null}
        <Field label="Mesleki deneyim (yıl)">
          <TextInput style={s.input} value={form.experience_years} onChangeText={(v) => set({ experience_years: v.replace(/\D/g, "") })} maxLength={2} keyboardType="number-pad" placeholder="Örn: 8" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Kısa tanıtım">
          <TextInput style={[s.input, { minHeight: 90 }]} value={form.intro} onChangeText={(v) => set({ intro: v })} maxLength={1000} multiline textAlignVertical="top" placeholder="Kendinizi kısaca tanıtın." placeholderTextColor={C.muted} />
        </Field>
        <Field label="Ortaklık beklentisi">
          <TextInput style={[s.input, { minHeight: 90 }]} value={form.partnership_expectation} onChangeText={(v) => set({ partnership_expectation: v })} maxLength={1000} multiline textAlignVertical="top" placeholder="Neler düşünüyorsunuz?" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Planlanan klinik açılış zamanı">
          <TextInput style={s.input} value={form.planned_opening} onChangeText={(v) => set({ planned_opening: v })} maxLength={80} placeholder="Örn: 2027 ilk çeyrek" placeholderTextColor={C.muted} />
        </Field>
        <Field label="Ortaklık modeli">
          <Picker value={form.partnership_model} placeholder="İsteğe bağlı"
            options={[{ value: "", label: "Seçilmedi" }, ...(options?.partnership_models || [])]}
            onChange={(v) => set({ partnership_model: v || "" })} />
        </Field>
        <Field label="İlgilendiği şehirler">
          <TextInput style={s.input} value={form.interested_cities} onChangeText={(v) => set({ interested_cities: v })} maxLength={300} placeholder="Örn: Erzurum, Ankara, İstanbul" placeholderTextColor={C.muted} />
        </Field>
        {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
        <Button title="Profilimi Kaydet" onPress={() => void submit()} disabled={saving} />
        <Text style={s.hint}>İstemediğiniz özel bilgileri boş bırakabilirsiniz; yalnızca doldurduklarınız görünür.</Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

// === Profesyonel sohbet ===
// V100 (kullanıcı isteği: 'aynen danışmanlıklar kısmındaki gibi klinik
// arkadaşıma da filtreler eklemeni istiyorum — bekleyenler, tekliflerim,
// iş ilanı, iş ortağı, reddedilenler'; 'iş ilanı kısmına tıklayınca ... bir
// iş ilanına gelen görüşme talebi en önde o olacak ... iş ortağı için de
// geçerli'; 'reddedilenler kısmında ise gelen reddettiği teklifler ...
// kendisinin başvurduğu reddedilen işler'; 'filtre çubuğuna dokununca
// ekranın ortasına küçük bir kare pencere olarak açılsın ve ayarlanabilsin,
// Trendyol'daki filtre tarzı gibi').
const CLINIC_CHAT_FILTERS=[
  {key:"all",label:"Tümü"},
  {key:"waiting",label:"Bekleyenler"},
  {key:"myOffers",label:"Tekliflerim"},
  {key:"listing",label:"İş İlanı"},
  {key:"partner",label:"İş Ortağı"},
  {key:"rejected",label:"Reddedilenler"},
] as const;
type ClinicChatFilter=(typeof CLINIC_CHAT_FILTERS)[number]["key"];
const CLINIC_OFFER_STATUS_COLORS:Record<string,{bg:string;fg:string}>={
  PENDING:{bg:"#FFF7ED",fg:"#C2410C"},
  ACCEPTED:{bg:"#ECFDF5",fg:"#047857"},
  REJECTED:{bg:"#FEF2F2",fg:"#B91C1C"},
  WITHDRAWN:{bg:"#EEF2F7",fg:"#52647B"},
  EXPIRED:{bg:"#EEF2F7",fg:"#52647B"},
};
const byNewest=(a:{created_at?:string|null},b:{created_at?:string|null})=>Date.parse(b.created_at||"")-Date.parse(a.created_at||"");
function OfferStatusPill({status}:{status:string}){
  const color=CLINIC_OFFER_STATUS_COLORS[status]||{bg:"#EEF2F7",fg:"#52647B"};
  return <View style={[s.offerStatusPill,{backgroundColor:color.bg}]}><Text style={[s.offerStatusText,{color:color.fg}]}>{statusLabel(OFFER_STATUS_LABELS,status)||status}</Text></View>;
}
function meetingLabel(meetingAt?:string|null){
  if(!meetingAt)return null;
  const value=new Date(meetingAt);
  return Number.isNaN(value.getTime())?null:"Görüşme: "+value.toLocaleString("tr-TR",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"});
}
export function ClinicChatList({ token, navigation, onOpenProfile, onUnreadChange }: { token: string; navigation: any; onOpenProfile?: (userId: number) => void; onUnreadChange?: (unread: number) => void }) {
  const [items, setItems] = useState<clinic.ConversationSummary[]>([]);
  const [receivedOffers, setReceivedOffers] = useState<clinic.Offer[]>([]);
  const [pendingOffers, setPendingOffers] = useState<clinic.Offer[]>([]);
  const [sentOffers, setSentOffers] = useState<clinic.Offer[]>([]);
  const [incomingApplications, setIncomingApplications] = useState<clinic.IncomingApplication[]>([]);
  const [myApplications, setMyApplications] = useState<clinic.MyApplication[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  // V100: filtre çubuğu + ortada açılan kare filtre penceresi (Trendyol tarzı).
  const [filter, setFilter] = useState<ClinicChatFilter>("all");
  const [filterOpen, setFilterOpen] = useState(false);
  const [pickedFilter, setPickedFilter] = useState<ClinicChatFilter>("all");
  const { lastEvent } = require("./realtime").useRealtime();
  const load = useCallback(async () => {
    setBusy(true); setError("");
    try {
      // V100: Tekliflerim (gönderilen teklifler) ve kendi başvurularım
      // (Reddedilenler: başvurup reddedilen işler) aynı paralel pakette gelir;
      // bir uç nokta hata verirse yalnız o kesit boş düşer, liste ölmez.
      const [conversations, offers, applications, sent, mine] = await Promise.all([
        clinic.getConversations(token),
        clinic.getOffersReceived(token).catch(() => ({ items: [] as clinic.Offer[] })),
        clinic.getIncomingApplications(token).catch(() => ({ items: [] as clinic.IncomingApplication[] })),
        clinic.getOffersSent(token).catch(() => ({ items: [] as clinic.Offer[] })),
        clinic.getMyApplications(token).catch(() => ({ items: [] as clinic.MyApplication[] })),
      ]);
      setItems(conversations.items);
      setReceivedOffers(offers.items);
      setPendingOffers(offers.items.filter((offer) => offer.status === "PENDING"));
      setSentOffers(sent.items);
      setMyApplications(mine.items);
      // Sohbeti açılmış başvurular artık sohbetin İÇİNDEKİ kartla karara bağlanır;
      // bu listede yalnız sohbetsiz (henüz konuşma açılmamış) başvurular kalır.
      const otherUserIds = new Set(conversations.items.map((row) => row.other?.user_id));
      setIncomingApplications(applications.items.filter((application) => application.status !== "REJECTED" && !otherUserIds.has(application.applicant.user_id)));
      onUnreadChange?.(conversations.items.reduce((sum, row) => sum + (row.unread || 0), 0));
    }
    catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token, onUnreadChange]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const type = String((lastEvent as any)?.event_type || (lastEvent as any)?.type || "");
    if (type === "CLINIC_MESSAGE_CREATED" || type === "CLINIC_OFFER_CREATED" || type === "CLINIC_OFFER_DECIDED" || type === "CLINIC_LISTING_APPLICATION" || type === "CLINIC_APPLICATION_REVIEWED") void load();
  }, [lastEvent, load]);
  const startApplicationChat = async (application: clinic.IncomingApplication) => {
    try {
      const conversation = await clinic.openConversation(token, application.applicant.user_id);
      navigation.navigate("ClinicChat", { conversationId: conversation.conversation_id });
    } catch (e) { Alert.alert("Konuşma açılamadı", message(e)); }
  };
  const reviewApplication = async (application: clinic.IncomingApplication, status: "ACCEPTED" | "REJECTED") => {
    try {
      await clinic.reviewApplication(token, application.id, status);
      Alert.alert(status === "ACCEPTED" ? "Başvuru kabul edildi" : "Başvuru reddedildi",
        status === "ACCEPTED"
          ? "Aşağıdaki Kartı Aç ile konuşma başlatabilirsiniz; başvuran da bildirim alır."
          : "Başvurana reddedildi bildirimi gider.");
      void load();
    } catch (e) { Alert.alert("İşlem tamamlanamadı", message(e)); }
  };
  const decide = async (offer: clinic.Offer, decision: "ACCEPT" | "REJECT") => {
    try {
      const result = await clinic.decideOffer(token, offer.id, decision);
      Alert.alert(decision === "ACCEPT" ? "Teklif kabul edildi" : "Teklif reddedildi",
        decision === "ACCEPT"
          ? (result.conversation_id ? "Genel konuşma açıldı; bu listeden yazışabilirsiniz." : "Konuşma açıldı.")
          : "Karşı taraf bu kararı bildirim olarak alır.");
      void load();
    } catch (e) { Alert.alert("İşlem tamamlanamadı", message(e)); }
  };
  // V91 (kullanıcı isteği): KlinikArkadaşım sohbet listesinde de arama var —
  // "Sohbette ara". Danışmanlıklar sekmesindeki "Sohbetlerde ara" ile aynı
  // davranış: yazıldıkça liste canlı filtrelenir (bulunana kadar beklemek yok).
  const [search, setSearch] = useState("");
  // V100 filtre kesitleri (aynı verinin farklı görünümleri — kart akışları korunur):
  // Bekleyenler — kararımı bekleyen başvurular + bekleyen gelen teklifler.
  const waitingApplications = incomingApplications.filter((application) => application.status === "SENT" || application.status === "REVIEWED").sort(byNewest);
  // İş İlanı — ilana gelen GÖRÜŞME TALEPLERİ (başvurular + ilana bağlı gelen
  // teklifler) EN ÖNDE, altında ilan sohbetleri.
  const listingApplications = [...incomingApplications].sort(byNewest);
  const listingMeetingOffers = pendingOffers.filter((offer) => !!offer.listing_id).sort(byNewest);
  // İş Ortağı — ortaklık görüşme talepleri (görüşme saati önerilen teklifler
  // önde) EN ÖNDE, altında ortaklık sohbetleri.
  const partnerMeetingOffers = pendingOffers.filter((offer) => !offer.listing_id).sort((a, b) => {
    const aMeet = a.meeting_at ? Date.parse(a.meeting_at) : null;
    const bMeet = b.meeting_at ? Date.parse(b.meeting_at) : null;
    if (aMeet !== null && bMeet !== null) return aMeet - bMeet;
    if (aMeet !== null) return -1;
    if (bMeet !== null) return 1;
    return byNewest(a, b);
  });
  // Reddedilenler — reddettiğim Gelen teklifler + başvurup REDDEDİLEN işlerim.
  const rejectedReceivedOffers = receivedOffers.filter((offer) => offer.status === "REJECTED").sort(byNewest);
  const rejectedApplications = myApplications.filter((application) => application.status === "REJECTED").sort(byNewest);
  const visibleConversations = items
    // V100: İş İlanı / İş Ortağı filtresi sohbetleri türe göre daraltır;
    // diğer görünümler tüm sohbetleri korur (Tümü = mevcut davranış).
    .filter((conversation) => filter === "listing" ? conversation.related_listing_id != null : filter === "partner" ? conversation.related_offer_id != null : true)
    .filter((conversation) =>
      [conversation.other?.display_name, conversation.last_message, conversation.related_listing_title]
        .some((value) => String(value || "").toLocaleLowerCase("tr-TR").includes(search.trim().toLocaleLowerCase("tr-TR")))
    );
  // V100: pencerede her seçeneğin sayacı — ayarlanabilir seçim için.
  const filterCounts: Record<ClinicChatFilter, number> = {
    all: 0,
    waiting: waitingApplications.length + pendingOffers.length,
    myOffers: sentOffers.length,
    listing: listingApplications.length + listingMeetingOffers.length + items.filter((conversation) => conversation.related_listing_id != null).length,
    partner: partnerMeetingOffers.length + items.filter((conversation) => conversation.related_offer_id != null).length,
    rejected: rejectedReceivedOffers.length + rejectedApplications.length,
  };
  const filterLabel = (key: ClinicChatFilter) => CLINIC_CHAT_FILTERS.find((entry) => entry.key === key)?.label || "";
  const showConversations = filter === "all" || filter === "listing" || filter === "partner";
  const hasFilterContent =
    filter === "waiting" ? waitingApplications.length + pendingOffers.length > 0 :
    filter === "myOffers" ? sentOffers.length > 0 :
    filter === "listing" ? listingApplications.length + listingMeetingOffers.length + visibleConversations.length > 0 :
    filter === "partner" ? partnerMeetingOffers.length + visibleConversations.length > 0 :
    filter === "rejected" ? rejectedReceivedOffers.length + rejectedApplications.length > 0 : true;
  // Kartların içi ve karar akışları değişmedi — yalnızca hangi kesitin
  // gösterildiği filtrelenir.
  const renderApplicationCard = (application: clinic.IncomingApplication) => (
    <View key={application.id} style={s.card}>
      <Pressable accessibilityRole="button" accessibilityLabel={(application.applicant.display_name || "Başvuran") + " profilini incele"} onPress={() => onOpenProfile && onOpenProfile(application.applicant.user_id)} style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
        <Avatar name={application.applicant.display_name || "?"} photoUrl={application.applicant.photo_url} token={token} />
        <View style={{ flex: 1 }}>
          <Text style={s.cardTitle} numberOfLines={1}>{application.applicant.display_name || "Başvuran"}</Text>
          <Text style={s.cardSub} numberOfLines={1}>{application.listing.title}</Text>
          <Text style={s.cardSub}>{statusLabel(APPLICATION_STATUS_LABELS, application.status)} · {new Date(application.created_at).toLocaleDateString("tr-TR")}</Text>
        </View>
      </Pressable>
      <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
        {application.status === "SENT" || application.status === "REVIEWED" ? (
          <>
            <View style={{ flex: 1 }}><Button title="Kabul et" onPress={() => void reviewApplication(application, "ACCEPTED")} /></View>
            <View style={{ flex: 1 }}><Button title="Reddet" tone="outline" onPress={() => void reviewApplication(application, "REJECTED")} /></View>
          </>
        ) : application.status === "ACCEPTED" ? (
          <View style={{ flex: 1 }}><Button title="Sohbete Başla" onPress={() => void startApplicationChat(application)} /></View>
        ) : null}
        <View style={{ flex: 1 }}><Button title="Profili İncele" tone="soft" onPress={() => onOpenProfile && onOpenProfile(application.applicant.user_id)} /></View>
      </View>
    </View>
  );
  const renderPendingOfferCard = (offer: clinic.Offer) => (
    <View key={offer.id} style={s.card}>
      <Text style={s.cardTitle}>{offer.offer_type_label}</Text>
      <Text style={s.cardSub} numberOfLines={1}>{offer.title}</Text>
      <Text style={s.body} numberOfLines={3}>{offer.description}</Text>
      <Text style={s.cardSub}>Gönderen: {offer.sender?.display_name || "—"}{offer.city ? " · " + offer.city : ""}</Text>
      {!!offer.meeting_at && !!meetingLabel(offer.meeting_at) && <Text style={s.cardSub}>{meetingLabel(offer.meeting_at)}</Text>}
      <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
        <View style={{ flex: 1 }}><Button title="Kabul et" onPress={() => void decide(offer, "ACCEPT")} /></View>
        <View style={{ flex: 1 }}><Button title="Reddet" tone="outline" onPress={() => void decide(offer, "REJECT")} /></View>
      </View>
    </View>
  );
  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      {/* V91 (kullanıcı isteği): üst satır — arama kutusu + ＋ karesi.
          ＋ YALNIZ İlan Bul yapar (ClinicFriendHome: ilan/partnerlık arama
          ekranı); uzman arama Danışmanlıklar sekmesinin ＋ karesinde. */}
      <View style={{ flexDirection: "row", alignItems: "center", gap: 8, paddingHorizontal: 14, paddingTop: 12, marginBottom: 4 }}>
        <TextInput
          accessibilityLabel="Sohbette ara"
          placeholder="Sohbette ara"
          placeholderTextColor={C.muted}
          value={search}
          onChangeText={setSearch}
          autoCorrect={false}
          style={{ flex: 1, backgroundColor: C.white, borderWidth: 1, borderColor: C.line, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: C.text }}
        />
        <Pressable accessibilityRole="button" accessibilityLabel="İlan bul" onPress={() => navigation.navigate("ClinicFriendHome")} style={{ width: 44, height: 44, minHeight: 44, borderRadius: 12, borderWidth: 1, borderColor: C.line, backgroundColor: C.white, alignItems: "center", justifyContent: "center" }}>
          <Text style={{ fontSize: 24, fontWeight: "900", color: C.navy, lineHeight: 28 }}>＋</Text>
        </Pressable>
      </View>
      {/* V100 (kullanıcı isteği: 'aynen danışmanlıklar kısmındaki gibi ... bu
          filtre çubuğuna dokununca ekranın ortasına küçük bir kare pencere
          olarak açılsın, Trendyol'daki filtre tarzı gibi'): Filtreler çubuğu —
          Danışmanlıklar satırıyla aynı dil; dokununca ortada kare pencere
          açılır, seçim + Uygula ile kesinleşir. Aktif filtre lacivert. */}
      <View style={{ paddingHorizontal: 14, paddingTop: 8, marginBottom: 4 }}>
        <Pressable accessibilityRole="button" accessibilityLabel="Filtreler" accessibilityState={{ expanded: filterOpen }} onPress={() => { setPickedFilter(filter); setFilterOpen(true); }} style={[s.filterBar, filter !== "all" && s.filterBarActive]}>
          <Text style={[s.filterBarText, filter !== "all" && s.filterBarTextActive]}>Filtreler{filter !== "all" ? " · " + filterLabel(filter) : ""}{filterCounts[filter] > 0 ? ` (${filterCounts[filter] > 99 ? "99+" : filterCounts[filter]})` : ""}</Text>
          <Text style={[s.filterBarIcon, filter !== "all" && s.filterBarTextActive]}>⌄</Text>
        </Pressable>
      </View>
      {!!error && <View style={{ padding: 14 }}><EmptyState title="Konuşmalar yüklenemedi" body={error} retry={() => void load()} /></View>}
      {/* V100 · Bekleyenler: karar bekleyen başvurular + teklifler. */}
      {filter === "waiting" && !!waitingApplications.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Bekleyen Başvurular ({waitingApplications.length})</Text>
          {waitingApplications.map(renderApplicationCard)}
        </View>
      )}
      {filter === "waiting" && !!pendingOffers.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Bekleyen Teklifler ({pendingOffers.length})</Text>
          {pendingOffers.map(renderPendingOfferCard)}
        </View>
      )}
      {/* V100 · İş İlanı: ilana gelen GÖRÜŞME TALEPLERİ en önde (kullanıcı:
          'iş ilanı kısmına tıklayınca ... bir iş ilanına gelen görüşme talebi
          en önde o olacak'), altında ilan sohbetleri. */}
      {filter === "listing" && !!listingApplications.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Görüşme Talepleri ({listingApplications.length})</Text>
          {listingApplications.map(renderApplicationCard)}
        </View>
      )}
      {filter === "listing" && !!listingMeetingOffers.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>İlanına Gelen Teklifler ({listingMeetingOffers.length})</Text>
          {listingMeetingOffers.map(renderPendingOfferCard)}
        </View>
      )}
      {/* V100 · İş Ortağı: ortaklık görüşme talepleri (görüşme saatliler önde)
          en önde, altında ortaklık sohbetleri. */}
      {filter === "partner" && !!partnerMeetingOffers.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Görüşme Talepleri ({partnerMeetingOffers.length})</Text>
          {partnerMeetingOffers.map(renderPendingOfferCard)}
        </View>
      )}
      {/* V100 · Tekliflerim: gönderdiğim teklifler + durumları. */}
      {filter === "myOffers" && !!sentOffers.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Tekliflerim ({sentOffers.length})</Text>
          {sentOffers.map((offer) => (
            <View key={offer.id} style={s.card}>
              <Text style={s.cardTitle}>{offer.offer_type_label}</Text>
              <Text style={s.cardSub} numberOfLines={1}>{offer.title}</Text>
              <Text style={s.body} numberOfLines={3}>{offer.description}</Text>
              <Text style={s.cardSub}>Gönderilen: {offer.receiver?.display_name || "—"}{offer.city ? " · " + offer.city : ""}</Text>
              {!!offer.meeting_at && !!meetingLabel(offer.meeting_at) && <Text style={s.cardSub}>{meetingLabel(offer.meeting_at)}</Text>}
              <Text style={s.cardSub}>Gönderim: {new Date(offer.created_at).toLocaleDateString("tr-TR")}</Text>
              <OfferStatusPill status={offer.status} />
            </View>
          ))}
        </View>
      )}
      {/* V100 · Reddedilenler (kullanıcı: 'reddedilenler kısmında ise gelen
          reddettiği teklifler ... kendisinin başvurduğu reddedilen işler'). */}
      {filter === "rejected" && !!rejectedReceivedOffers.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Reddettiğim Teklifler ({rejectedReceivedOffers.length})</Text>
          {rejectedReceivedOffers.map((offer) => (
            <View key={offer.id} style={s.card}>
              <Text style={s.cardTitle}>{offer.offer_type_label}</Text>
              <Text style={s.cardSub} numberOfLines={1}>{offer.title}</Text>
              <Text style={s.body} numberOfLines={3}>{offer.description}</Text>
              <Text style={s.cardSub}>Gönderen: {offer.sender?.display_name || "—"}{offer.city ? " · " + offer.city : ""}</Text>
              <Text style={s.cardSub}>Karar: {new Date(offer.decided_at || offer.created_at).toLocaleDateString("tr-TR")}</Text>
              <OfferStatusPill status={offer.status} />
            </View>
          ))}
        </View>
      )}
      {filter === "rejected" && !!rejectedApplications.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Reddedilen Başvurularım ({rejectedApplications.length})</Text>
          {rejectedApplications.map((application) => (
            <View key={application.id} style={s.card}>
              <Text style={s.cardTitle} numberOfLines={1}>{application.listing.title}</Text>
              <Text style={s.cardSub} numberOfLines={1}>{application.listing.clinic_name}{application.listing.city ? " · " + application.listing.city : ""}</Text>
              <Text style={s.cardSub}>Başvuru: {new Date(application.created_at).toLocaleDateString("tr-TR")}</Text>
              <OfferStatusPill status={application.status} />
            </View>
          ))}
        </View>
      )}
      {/* Tümü (mevcut görünüm): yeni başvurular + gelen teklifler + sohbetler. */}
      {filter === "all" && !!incomingApplications.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Yeni Başvurular ({incomingApplications.length})</Text>
          {incomingApplications.map(renderApplicationCard)}
        </View>
      )}
      {filter === "all" && !!pendingOffers.length && (
        <View style={{ paddingHorizontal: 14, paddingTop: 12 }}>
          <Text style={s.sectionTitle}>Gelen Teklifler ({pendingOffers.length})</Text>
          {pendingOffers.map(renderPendingOfferCard)}
        </View>
      )}
      {filter === "all" && !error && !busy && !items.length && !pendingOffers.length && !incomingApplications.length && !search.trim() && (
        <View style={{ padding: 14 }}>
          <EmptyState title="Henüz konuşma yok" body="İlan başvuruları, gelen teklifler ve kabul edilen konuşmalar burada görünür." />
        </View>
      )}
      {/* V100: seçili filtrede hiç kayıt yoksa dürüst boş durum. */}
      {filter !== "all" && !error && !busy && !hasFilterContent && !search.trim() && (
        <View style={{ padding: 14 }}>
          <EmptyState title="Bu filtrede kayıt yok" body={
            filter === "waiting" ? "Şu anda karar bekleyen başvuru veya teklif yok."
            : filter === "myOffers" ? "Henüz ortaklık teklifi göndermediniz."
            : filter === "listing" ? "İş ilanınıza gelen görüşme talebi veya ilan sohbeti yok."
            : filter === "partner" ? "İş ortağı görüşme talebi veya ortaklık sohbeti yok."
            : "Reddedilen teklif veya başvuru yok."
          } />
        </View>
      )}
      {/* V91: liste arama sonucuna göre — visibleConversations (Sohbette ara). */}
      {showConversations && visibleConversations.map((conversation) => {
        const kindLabel = conversation.related_listing_title
          ? "İlan · " + conversation.related_listing_title
          : conversation.related_offer_id
            ? "Ortaklık teklifi"
            : "KlinikArkadaşım";
        return (
        <Pressable key={conversation.id} accessibilityRole="button" style={s.conversationRow}
          onPress={() => navigation.navigate("ClinicChat", { conversationId: conversation.id })}>
          <Avatar name={conversation.other?.display_name || "?"} photoUrl={conversation.other?.photo_url} token={token} />
          <View style={{ flex: 1, marginLeft: 10, minWidth: 0 }}>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <Text style={s.cardTitle} numberOfLines={1}>{conversation.other?.display_name || "Kullanıcı"}</Text>
              {!!conversation.last_message_at && <Text style={s.conversationTime}>{new Date(conversation.last_message_at).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}</Text>}
            </View>
            <Text style={s.cardSub} numberOfLines={1}>{conversation.last_message || "Konuşma başlatın"}</Text>
            <Text style={s.conversationKind} numberOfLines={1}>{kindLabel}</Text>
          </View>
          {conversation.unread > 0 ? (
            <View style={s.unreadBadge}><Text style={s.unreadBadgeText}>{conversation.unread > 99 ? "99+" : conversation.unread}</Text></View>
          ) : null}
        </Pressable>
        );
      })}
      {/* V91: arama sonuç vermedi — kullanıcıya neden boş olduğunu söyle. */}
      {!busy && !error && search.trim() && !visibleConversations.length && !incomingApplications.length && !pendingOffers.length ? (
        <View style={{ padding: 14 }}><EmptyState title="Eşleşen sohbet yok" body={`"${search.trim()}" ile eşleşen KlinikArkadaşım sohbeti bulunamadı.`} /></View>
      ) : null}
      {/* V100 (kullanıcı isteği: 'bu filtre çubuğuna dokununca ekranın
          ortasına küçük bir kare pencere olarak açılsın ve ayarlanabilsin,
          Trendyol'daki filtre tarzı gibi'): ortalanmış kare filtre penceresi —
          radyo seçim + Uygula; arka plana dokunmak kapatır; sayaçlar seçime
          yardımcı olur. */}
      {filterOpen && (
        <Modal transparent visible animationType="fade" onRequestClose={() => setFilterOpen(false)}>
          <Pressable style={s.filterBackdrop} onPress={() => setFilterOpen(false)} accessibilityLabel="Filtreleri kapat">
            <Pressable style={s.filterDialog}>
              <Text style={s.filterDialogTitle}>Filtreler</Text>
              {CLINIC_CHAT_FILTERS.map((entry) => (
                <Pressable key={entry.key} accessibilityRole="radio" accessibilityState={{ checked: pickedFilter === entry.key }} onPress={() => setPickedFilter(entry.key)} style={s.filterOptionRow}>
                  <Text style={[s.filterOptionText, pickedFilter === entry.key && s.filterOptionTextActive]}>{entry.label}</Text>
                  {filterCounts[entry.key] > 0 ? (
                    <View style={s.filterCountBadge}><Text style={s.filterCountText}>{filterCounts[entry.key] > 99 ? "99+" : filterCounts[entry.key]}</Text></View>
                  ) : null}
                  {pickedFilter === entry.key ? <Text style={s.filterCheck}>✓</Text> : null}
                </Pressable>
              ))}
              <View style={{ flexDirection: "row", gap: 8, marginTop: 14 }}>
                <View style={{ flex: 1 }}><Button title="Uygula" onPress={() => { setFilter(pickedFilter); setFilterOpen(false); }} /></View>
                <View style={{ flex: 1 }}><Button title="Vazgeç" tone="outline" onPress={() => setFilterOpen(false)} /></View>
              </View>
            </Pressable>
          </Pressable>
        </Modal>
      )}
      {busy ? <ActivityIndicator style={{ margin: 14 }} /> : null}
    </View>
  );
}

export function ClinicChatCompose({ token, route, navigation }: {
  token: string; route: any; navigation: any;
}) {
  const otherUserId = route?.params?.otherUserId ? Number(route.params.otherUserId) : 0;
  const listingId = route?.params?.listingId ? Number(route.params.listingId) : null;
  const title = route?.params?.title ? String(route.params.title) : "";
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async () => {
    if (busy) return;
    if (!content.trim()) { setError("Mesaj yazın."); return; }
    setBusy(true); setError("");
    try {
      let conversationId: number;
      if (otherUserId) {
        const result = await clinic.openConversation(token, otherUserId);
        conversationId = result.conversation_id;
      } else if (listingId) {
        // İlan üzerinden mesaj: ilan sahibi profili ile açılır; ilan sahibi bilgisi
        // ilan detayından alınır. Bu ekran profillerden ve tekliflerden kullanılır.
        throw new Error("İlan sahibine mesaj için önce teklif gönderin veya profili açın.");
      } else {
        throw new Error("Bu ekran bir profil veya ilan bağlamında açılmalı.");
      }
      await clinic.sendMessage(token, conversationId, content.trim(), Crypto.randomUUID().replace(/-/g, ""), listingId ? { listing_id: listingId } : undefined);
      navigation.replace("ClinicChat", { conversationId });
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  };
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: C.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 40 }} keyboardShouldPersistTaps="handled">
        <Text style={s.screenTitle}>{title ? "Mesaj: " + title : "Yeni Mesaj"}</Text>
        <Field label="Mesajınız" required>
          <TextInput style={[s.input, { minHeight: 120 }]} value={content} onChangeText={setContent} maxLength={4000} multiline textAlignVertical="top" autoFocus placeholder="Merhaba, uygun musunuz?" placeholderTextColor={C.muted} />
        </Field>
        {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
        <Button title="Gönder" onPress={() => void submit()} disabled={busy} />
        <Text style={s.hint}>Teklif kabul edilene kadar konuşma başına günde 5 mesaj sınırı uygulanır.</Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

export function ClinicChat({ token, user, route, navigation }: {
  token: string; user: User; route: any; navigation: any;
}) {
  const conversationId = Number(route?.params?.conversationId || 0);
  const [items, setItems] = useState<clinic.ProfessionalMessageItem[]>([]);
  const [other, setOther] = useState<string>("");
  const [otherUserId, setOtherUserId] = useState<number>(0);
  const [blockedByMe, setBlockedByMe] = useState(false);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [content, setContent] = useState("");
  const [sending, setSending] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [reportForm, setReportForm] = useState(false);
  const [reportReason, setReportReason] = useState("OTHER");
  const [reportDetail, setReportDetail] = useState("");
  const [menuBusy, setMenuBusy] = useState(false);
  // İyimser gönderim: tuş basıldığı an balon görünür ("gönderiliyor…" durumuyla),
  // sunucu onayı gelince gerçek kimlikle değiştirilir — danışmanlık sohbetindeki
  // bekleme hissinin KlinikArkadaşım karşılığı.
  const [optimistic, setOptimistic] = useState<{ id: number; text: string } | null>(null);
  const listRef = useRef<FlatList<clinic.ProfessionalMessageItem>>(null);
  const { lastEvent } = require("./realtime").useRealtime();
  const load = useCallback(async () => {
    setError("");
    try {
      // Mesajlar tek gidiş-dönüşte; başlık/okundu işareti arkada —
      // mesaj listesi ilk paketle çizilir, sohbet açılışı hızlanır.
      const page = await clinic.getMessages(token, conversationId);
      setItems([...page.items].reverse());
      void clinic.getConversations(token).then((conversations) => {
        const row = conversations.items.find((c) => c.id === conversationId);
        setOther(row?.other?.display_name || "");
        setOtherUserId(Number(row?.other?.user_id || 0));
        return clinic.markConversationRead(token, conversationId);
      }).catch(() => {});
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }, [token, conversationId]);
  // Bu konuşmadaki karşı tarafın ilan başvurusu (varsa): kabul/reddet kartı
  // mesajların altında gösterilir — karar akışı artık sohbetin içinde.
  const [application, setApplication] = useState<clinic.IncomingApplication | null>(null);
  useEffect(() => {
    void (async () => {
      try {
        const apps = await clinic.getIncomingApplications(token);
        setApplication(apps.items.find((a) => a.applicant.user_id === Number(otherUserId)) || null);
      } catch { setApplication(null); }
    })();
  }, [token, otherUserId]);
  const reviewApplication = async (status: "ACCEPTED" | "REJECTED") => {
    if (!application || menuBusy) return;
    setMenuBusy(true);
    try {
      await clinic.reviewApplication(token, application.id, status);
      setApplication({ ...application, status });
      Alert.alert(
        status === "ACCEPTED" ? "Başvuru kabul edildi" : "Başvuru reddedildi",
        status === "ACCEPTED"
          ? "Sohbet artık tamamen açık; günlük mesaj sınırı kalktı."
          : "Karşı taraf bildirimle bilgilendirildi.",
      );
    } catch (e) { Alert.alert("İşlem tamamlanamadı", message(e)); }
    finally { setMenuBusy(false); }
  };
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    void (async () => {
      try {
        const blocked = await clinic.getBlockedUsers(token);
        setBlockedByMe(blocked.items.some((entry) => entry.user_id === Number(otherUserId)));
      } catch { setBlockedByMe(false); }
    })();
  }, [token, otherUserId]);
  useEffect(() => {
    const type = String((lastEvent as any)?.event_type || (lastEvent as any)?.type || "");
    const payloadConversation = Number((lastEvent as any)?.payload?.conversation_id || 0);
    if (type === "CLINIC_MESSAGE_CREATED" && (!payloadConversation || payloadConversation === conversationId)) void load();
  }, [lastEvent, conversationId, load]);
  // Yeni mesaj geldikçe en sona otomatik in (WhatsApp düzeni: eski üstte, yeni altta).
  useEffect(() => {
    if (busy) return;
    const timer = setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 60);
    return () => clearTimeout(timer);
  }, [items.length, optimistic, busy]);
  const send = async () => {
    if (sending || !content.trim()) return;
    const text = content.trim();
    setContent("");
    setSending(true);
    setOptimistic({ id: -Date.now(), text });
    try {
      const result = await clinic.sendMessage(token, conversationId, text, Crypto.randomUUID().replace(/-/g, ""));
      setItems((prev) => prev.some((m) => m.id === result.message_id) ? prev : [...prev, {
        id: result.message_id, sender_user_id: user.id, is_mine: true,
        message_type: "TEXT", content: text, related_listing_id: null,
        related_offer_id: null, created_at: new Date().toISOString(), read_at: null,
      }].sort((a, b) => a.id - b.id));
      setOptimistic(null);
      void load();
    } catch (e) {
      setOptimistic(null);
      setContent(text);
      Alert.alert("Gönderilemedi", message(e));
    }
    finally { setSending(false); }
  };
  const toggleBlock = async () => {
    if (!otherUserId || menuBusy) return;
    setMenuBusy(true);
    try {
      if (blockedByMe) await clinic.unblockUser(token, otherUserId);
      else await clinic.blockUser(token, otherUserId);
      const nowBlocked = !blockedByMe;
      setBlockedByMe(nowBlocked);
      Alert.alert(nowBlocked ? "Kullanıcı engellendi" : "Engel kaldırıldı",
        nowBlocked ? "Bu kullanıcı size artık mesaj gönderemez." : "Bu kullanıcıdan yeni mesajlar alabilirsiniz.");
      setMenuOpen(false);
      void load();
    } catch (e) { Alert.alert("İşlem tamamlanamadı", message(e)); }
    finally { setMenuBusy(false); }
  };
  const submitReport = async () => {
    if (!otherUserId || menuBusy) return;
    setMenuBusy(true);
    try {
      await clinic.reportContent(token, "USER", otherUserId, reportReason, reportDetail.trim() || undefined);
      Alert.alert("Bildirim alındı", "Raporunuz moderasyon ekibine iletildi.");
      setReportForm(false); setReportDetail(""); setReportReason("OTHER"); setMenuOpen(false);
    } catch (e) { Alert.alert("Bildirilemedi", message(e)); }
    finally { setMenuBusy(false); }
  };
  const REPORT_REASONS = [["HARASSMENT", "Taciz"], ["PROFANITY", "Küfür"], ["SPAM", "Spam"], ["INAPPROPRIATE", "Uygunsuz içerik"], ["OTHER", "Diğer"]] as const;
  // V99 (kullanıcı SS 27.12 10:07 — Danışmanlık sohbetindeki composer klavyenin
  // altında kalmıştı): itmeyi ölçülmüş örtüşme + nefes payıyla yaparız.
  // useKeyboardOverlap kökün MUTLAK pencere alt kenarını measureInWindow ile
  // ölçer (rootBottom − klavye screenY; SafeAreaView üst payı gibi koordinat
  // uzayı karışması yok) ve klavye açıkken nav bottom inset eklenir (beğenilen
  // yorum sayfası SS 10:12 formülü: klavye yüksekliği + bottomInset).
  // Ekran klavye sahipliğini alır (V97 sözleşmesi); App.tsx kök shim'i geri çeker.
  const { overlap: kbOverlap, open: kbOpen, rootRef: onChatRootRef } = useKeyboardOverlap();
  const chatOwner = "ClinicFriendChat";
  useEffect(() => { setKeyboardPushOwner(chatOwner); return () => clearKeyboardPushOwner(chatOwner); }, [chatOwner]);
  const navBottomInset = (() => { try { const insets = require("react-native-safe-area-context").useSafeAreaInsets?.(); return Math.max(0, Number(insets?.bottom) || 0); } catch { return 0; } })();
  const composePad = kbOpen ? kbOverlap + navBottomInset : navBottomInset;
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: C.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined} keyboardVerticalOffset={90}>
      {/* V98'de KeyboardAvoidingView kullanıcının onLayout'ünü YUTTUĞU için
          ölçüm iç View'da onLayout'la yapılıyordu; V99'da ölçüm
          measureInWindow'a taşındı — ref yutulmaz, konum her zaman gerçek. */}
      <View style={{ flex: 1 }} ref={onChatRootRef}>
      <View style={[s.chatHeader, { flexDirection: "row", alignItems: "center", justifyContent: "space-between" }]}>
        <Text style={[s.chatHeaderTitle, { flex: 1 }]} numberOfLines={1}>{other || "Konuşma"}</Text>
        <Pressable accessibilityRole="button" accessibilityLabel="Konuşma işlemleri" onPress={() => setMenuOpen(true)} style={{ paddingHorizontal: 10, paddingVertical: 6 }}>
          <Text style={{ fontSize: 20, fontWeight: "800", color: C.navy }}>⋯</Text>
        </Pressable>
      </View>
      <FlatList
        ref={listRef}
        style={{ flex: 1 }}
        contentContainerStyle={{ paddingVertical: 8 }}
        data={items}
        keyExtractor={(m) => "m" + m.id}
        onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: false })}
        renderItem={({ item }) => (
          <View style={[s.chatBubbleRow, item.is_mine ? { justifyContent: "flex-end" } : null]}>
            <View style={[s.chatBubble, item.is_mine ? s.chatBubbleMine : s.chatBubbleOther]}>
              {!!item.related_listing_id && <Text style={[s.chatRelated, !item.is_mine && { color: "#6C8FB5" }]}>İlan #{item.related_listing_id}</Text>}
              {!!item.related_offer_id && <Text style={[s.chatRelated, !item.is_mine && { color: "#6C8FB5" }]}>Teklif #{item.related_offer_id}</Text>}
              <Text style={[s.chatText, item.is_mine && { color: "#FFFFFF" }]}>{item.content}</Text>
              <Text style={[s.chatTime, item.is_mine && { color: "#D7E4F5" }]}>
                {new Date(item.created_at).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}
                {item.is_mine && item.read_at ? " · okundu" : ""}
              </Text>
            </View>
          </View>
        )}
        ListFooterComponent={<>
          {optimistic ? (
            <View style={[s.chatBubbleRow, { justifyContent: "flex-end" }]}>
              <View style={[s.chatBubble, s.chatBubbleMine, { opacity: 0.65 }]}>
                <Text style={[s.chatText, { color: "#FFFFFF" }]}>{optimistic.text}</Text>
                <Text style={[s.chatTime, { color: "#D7E4F5" }]}>gönderiliyor…</Text>
              </View>
            </View>
          ) : null}
          {application && (application.status === "PENDING" || application.status === "REVIEWED") ? (
            <View style={[s.card, { margin: 12, backgroundColor: "#F5F8FC" }]}>
              <Text style={s.sectionTitle}>İlan Başvurusu</Text>
              <Text style={s.cardSub} numberOfLines={2}>{application.listing.title}{application.listing.city ? " · " + application.listing.city : ""}</Text>
              <Text style={s.cardSub}>Başvuran: {application.applicant.display_name} · {new Date(application.created_at).toLocaleDateString("tr-TR")}</Text>
              <Text style={[s.cardSub, application.status === "REVIEWED" && { fontWeight: "800" }]}>
                {application.status === "REVIEWED" ? "İncelemeye alındı — yanıt bekleniyor" : "Yanıt bekleniyor"}
              </Text>
              {(application.status === "PENDING" || application.status === "REVIEWED") && (
                <View style={{ flexDirection: "row", gap: 8, marginTop: 10 }}>
                  <View style={{ flex: 1 }}><Button title="Kabul et" onPress={() => void reviewApplication("ACCEPTED")} /></View>
                  <View style={{ flex: 1 }}><Button title="Reddet" tone="outline" onPress={() => void reviewApplication("REJECTED")} /></View>
                </View>
              )}
            </View>
          ) : null}
        </>}
        ListEmptyComponent={busy ? null : <Text style={[s.cardSub, { textAlign: "center", margin: 20 }]}>Henüz mesaj yok.</Text>}
      />
      {!!error && <Text style={[s.errorText, { paddingHorizontal: 14 }]}>{error}</Text>}
      <View style={{ marginBottom: composePad }}>
      <View style={s.composer}>
        <TextInput style={s.composerInput} value={content} onChangeText={setContent} maxLength={4000} multiline placeholder="Mesaj yazın..." placeholderTextColor={C.muted} />
        <Pressable accessibilityRole="button" accessibilityLabel="Gönder" onPress={() => void send()} disabled={sending || !content.trim()} style={[s.sendButton, (!content.trim() || sending) && { opacity: 0.4 }]}>
          <Text style={{ color: "#FFF", fontWeight: "800" }}>↑</Text>
        </Pressable>
      </View>
      </View>
      <Modal visible={menuOpen} transparent animationType="slide" onRequestClose={() => { if (!menuBusy) setMenuOpen(false); }}>
        <View style={{ flex: 1, backgroundColor: "rgba(7,27,53,.6)", justifyContent: "flex-end" }}>
          <ScrollView keyboardShouldPersistTaps="handled" style={{ maxHeight: "85%", backgroundColor: C.white }} contentContainerStyle={{ padding: 20, paddingBottom: 40 }}>
            <Text style={{ fontSize: 20, fontWeight: "800", color: C.navy }}>Konuşma işlemleri</Text>
            <Text style={[s.cardSub, { marginTop: 4 }]}>{other || "Konuşma"}</Text>
            {!reportForm ? (
              <View style={{ marginTop: 10 }}>
                <Button title={blockedByMe ? "Engeli kaldır" : "Kullanıcıyı engelle"} disabled={menuBusy} onPress={() => void toggleBlock()} />
                <Button title="Sorun bildir" tone="outline" disabled={menuBusy} onPress={() => setReportForm(true)} />
                <Button title="Kapat" tone="soft" disabled={menuBusy} onPress={() => setMenuOpen(false)} />
              </View>
            ) : (
              <View style={{ marginTop: 10 }}>
                {REPORT_REASONS.map(([value, label]) => (
                  <View key={value}><Button title={(reportReason === value ? "✓ " : "") + label} tone={reportReason === value ? "soft" : "outline"} disabled={menuBusy} onPress={() => setReportReason(value)} /></View>
                ))}
                <Field label="Açıklama (isteğe bağlı)">
                  <TextInput style={[s.input, { minHeight: 80 }]} value={reportDetail} onChangeText={setReportDetail} multiline maxLength={1000} textAlignVertical="top" placeholder="Ne olduğuna dair kısa açıklama" placeholderTextColor={C.muted} />
                </Field>
                <Button title={menuBusy ? "Gönderiliyor…" : "Bildirimi gönder"} disabled={menuBusy} onPress={() => void submitReport()} />
                <Button title="Vazgeç" tone="soft" disabled={menuBusy} onPress={() => { setReportForm(false); setReportReason("OTHER"); setReportDetail(""); }} />
              </View>
            )}
          </ScrollView>
        </View>
      </Modal>
      </View>
    </KeyboardAvoidingView>
  );
}

// === Mesajlar sekmesi: Danışmanlık / KlinikArkadaşım geçişi ===
export function ClinicMessagesSwitch({ token, navigation, consultations }: {
  token: string; navigation: any;
  // Consultations düğümü App.tsx'te kurulup değişmez kimlikle aktarılır; böylece
  // danışmanlık girişinin sahiplik/kimlik zinciri (parite kontratı) korunur.
  consultations: React.ReactNode;
}) {
  const [tab, setTab] = useState<"consultations" | "clinic">("consultations");
  // KlinikArkadaşım tarafındaki toplam okunmamış mesaj: pill ucunda kırmızı
  // rozetle gösterilir; kullanıcı mesajın hangi sekmeden geldiğini anlar.
  const [clinicUnread, setClinicUnread] = useState(0);
  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={s.pillRow}>
        <Pressable accessibilityRole="button" onPress={() => setTab("consultations")} style={[s.pillTab, tab === "consultations" && s.pillTabActive]}>
          <PillIcon kind="chat" color={tab === "consultations" ? "#FFFFFF" : "#4A5568"} />
          <Text style={[s.pillText, tab === "consultations" && s.pillTextActive]}>Danışmanlıklar</Text>
        </Pressable>
        <Pressable accessibilityRole="button" onPress={() => setTab("clinic")} style={[s.pillTab, tab === "clinic" && s.pillTabActive]}>
          <PillIcon kind="people" color={tab === "clinic" ? "#FFFFFF" : "#4A5568"} />
          <Text style={[s.pillText, tab === "clinic" && s.pillTextActive]}>KlinikArkadaşım</Text>
          {clinicUnread > 0 ? (
            <View style={s.pillBadge} accessibilityLabel={"KlinikArkadaşım " + clinicUnread + " okunmamış mesaj"}>
              <Text style={s.pillBadgeText}>{clinicUnread > 99 ? "99+" : clinicUnread}</Text>
            </View>
          ) : null}
        </Pressable>
      </View>
      {tab === "consultations" ? (
        consultations
      ) : (
        <ClinicChatList
          token={token}
          navigation={navigation}
          onOpenProfile={(userId) => void openBestProfile(token, userId, navigation)}
          onUnreadChange={setClinicUnread}
        />
      )}
    </View>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: C.bg },
  screenTitle: { fontSize: 22, fontWeight: "900", color: C.navy, marginBottom: 10 },
  section: { fontSize: 16, fontWeight: "800", color: C.navy },
  sectionTitle: { fontSize: 15, fontWeight: "800", color: C.navy, marginBottom: 6 },
  card: { backgroundColor: C.white, borderRadius: 16, borderWidth: 1, borderColor: C.line, padding: 14, marginBottom: 10 },
  cardTitle: { fontSize: 15, fontWeight: "800", color: C.text },
  cardSub: { fontSize: 12, color: C.muted, marginTop: 3, lineHeight: 17 },
  body: { fontSize: 13, color: C.text, lineHeight: 20, marginBottom: 6 },
  errorText: { color: C.red, lineHeight: 20, marginVertical: 8 },
  successBox: { backgroundColor: "#E7F6EC", borderRadius: 12, padding: 12, marginTop: 10 },
  successText: { color: C.green, fontWeight: "700", fontSize: 13, lineHeight: 19 },
  hint: { fontSize: 11, color: C.muted, lineHeight: 16, marginTop: 8 },
  heroBanner: { backgroundColor: "#155FA8", borderRadius: 18, padding: 18, marginBottom: 14 },
  heroTitle: { fontSize: 19, fontWeight: "900", color: "#FFFFFF", lineHeight: 26 },
  heroBody: { fontSize: 12, color: "#D7E4F5", marginTop: 6, lineHeight: 18 },
  twoCards: { flexDirection: "row" },
  bigCard: { flex: 1, backgroundColor: C.white, borderRadius: 16, borderWidth: 1, borderColor: C.line, padding: 14 },
  bigCardIcon: { width: 42, height: 42, borderRadius: 12, backgroundColor: C.soft, alignItems: "center", justifyContent: "center", marginBottom: 8 },
  bigCardTitle: { fontSize: 15, fontWeight: "900", color: C.navy },
  bigCardBody: { fontSize: 11, color: C.muted, lineHeight: 16, marginTop: 4 },
  bigCardLink: { fontSize: 13, fontWeight: "800", color: C.blue, marginTop: 8 },
  shortcut: { backgroundColor: C.white, borderRadius: 12, borderWidth: 1, borderColor: C.line, paddingHorizontal: 12, paddingVertical: 10 },
  shortcutText: { fontSize: 12, fontWeight: "800", color: C.text },
  feedCard: { backgroundColor: C.white, borderRadius: 14, borderWidth: 1, borderColor: C.line, padding: 12, marginBottom: 8 },
  feedTag: { alignSelf: "flex-start", backgroundColor: "#E7F6EC", borderRadius: 8, paddingHorizontal: 8, paddingVertical: 3, marginBottom: 6 },
  feedTagText: { fontSize: 10, fontWeight: "800", color: C.green },
  feedTitle: { fontSize: 14, fontWeight: "800", color: C.text },
  chip: { borderRadius: 12, borderWidth: 1, borderColor: C.line, backgroundColor: C.white, paddingHorizontal: 10, paddingVertical: 6, marginRight: 6, marginBottom: 6, alignSelf: "flex-start" },
  chipActive: { backgroundColor: "#E5EEFF", borderColor: "#B9D4F7" },
  chipText: { fontSize: 12, color: C.muted, fontWeight: "700" },
  chipTextActive: { color: C.blue },
  filterRow: { flexDirection: "row", marginBottom: 8 },
  input: { minHeight: 48, borderWidth: 1, borderColor: "#DCE3EB", borderRadius: 10, padding: 12, color: C.text, backgroundColor: C.white, fontSize: 14 },
  field: { marginBottom: 12 },
  label: { fontWeight: "700", color: C.text, marginBottom: 6, fontSize: 13 },
  button: { minHeight: 46, borderRadius: 12, alignItems: "center", justifyContent: "center", paddingHorizontal: 16, marginTop: 8 },
  buttonCompact: { minHeight: 38, marginTop: 0, paddingHorizontal: 12 },
  buttonPrimary: { backgroundColor: C.navy },
  buttonOutline: { backgroundColor: C.white, borderWidth: 1.5, borderColor: C.navy },
  buttonSoft: { backgroundColor: C.soft },
  buttonText: { color: C.navy, fontWeight: "800", fontSize: 14, textAlign: "center" },
  buttonTextPrimary: { color: "#FFFFFF" },
  buttonTextSoft: { color: "#155FA8" },
  tabRow: { flexDirection: "row", alignItems: "center", padding: 10, gap: 8 },
  tabButton: { paddingHorizontal: 14, paddingVertical: 9, borderRadius: 16, backgroundColor: C.white, borderWidth: 1, borderColor: C.line },
  tabActive: { backgroundColor: C.navy, borderColor: C.navy },
  tabText: { fontSize: 13, fontWeight: "800", color: C.muted },
  tabTextActive: { color: "#FFFFFF" },
  fabSmall: { marginLeft: "auto", backgroundColor: C.blue, borderRadius: 16, paddingHorizontal: 12, paddingVertical: 9 },
  fabSmallText: { color: "#FFFFFF", fontWeight: "800", fontSize: 13 },
  statusBadge: { borderRadius: 10, backgroundColor: "#E7F6EC", paddingHorizontal: 8, paddingVertical: 4 },
  statusBadgeText: { fontSize: 11, fontWeight: "800", color: C.green },
  listingMenu: { marginLeft: 6, minWidth: 32, height: 32, borderRadius: 16, alignItems: "center", justifyContent: "center", backgroundColor: "#EEF2F7" },
  listingMenuText: { fontSize: 18, fontWeight: "800", color: "#333F55", marginTop: -4 },
  typeBadge: { borderRadius: 10, paddingHorizontal: 8, paddingVertical: 4 },
  typeBadgeText: { fontSize: 11, fontWeight: "800", color: C.white },
  applicationRow: { flexDirection: "row", alignItems: "center", marginBottom: 10 },
  modalBackdrop: { flex: 1, backgroundColor: "rgba(7,27,53,.55)", justifyContent: "flex-end" },
  modalSheet: { backgroundColor: C.white, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 26 },
  modalTitle: { fontSize: 16, fontWeight: "800", color: C.navy, marginBottom: 8 },
  modalRow: { paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: "#EEF2F7" },
  modalRowText: { fontSize: 14, color: C.text },
  emptyCard: { backgroundColor: C.white, borderRadius: 16, borderWidth: 1, borderColor: C.line, padding: 18, alignItems: "center" },
  emptyTitle: { fontSize: 15, fontWeight: "800", color: C.text, marginBottom: 6 },
  emptyBody: { fontSize: 13, color: C.muted, lineHeight: 19, textAlign: "center", marginBottom: 8 },
  switchTrack: { width: 52, height: 32, borderRadius: 16, backgroundColor: "#CBD5E1", padding: 3 },
  switchKnob: { width: 26, height: 26, borderRadius: 13, backgroundColor: "#FFFFFF" },
  conversationRow: { flexDirection: "row", alignItems: "center", backgroundColor: C.white, borderBottomWidth: 1, borderBottomColor: C.line, padding: 14 },
  unreadBadge: { backgroundColor: "#D92D20", minWidth: 22, height: 22, borderRadius: 11, alignItems: "center", justifyContent: "center", paddingHorizontal: 6 },
  unreadBadgeText: { color: "#FFFFFF", fontSize: 11, fontWeight: "800" },
  pillRow: { flexDirection: "row", paddingHorizontal: 14, paddingTop: 10, paddingBottom: 8, gap: 10 },
  pillTab: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, minHeight: 56, paddingHorizontal: 20, borderRadius: 28, backgroundColor: "#FFFFFF", shadowColor: "#1B2A5E", shadowOpacity: 0.12, shadowRadius: 8, shadowOffset: { width: 0, height: 3 }, elevation: 3 },
  pillTabActive: { backgroundColor: "#1E2B5C" },
  pillText: { fontSize: 16, fontWeight: "800", color: "#333F55" },
  pillTextActive: { color: "#FFFFFF" },
  pillBadge: { marginLeft: 2, minWidth: 20, height: 20, borderRadius: 10, backgroundColor: "#D32F2F", alignItems: "center", justifyContent: "center", paddingHorizontal: 5 },
  pillBadgeText: { color: "#FFFFFF", fontSize: 10, fontWeight: "900" },
  conversationTime: { fontSize: 11, color: C.muted, fontWeight: "600" },
  conversationKind: { fontSize: 11, fontWeight: "800", color: "#1769AA", backgroundColor: "#E8F0FF", alignSelf: "flex-start", paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, marginTop: 4 },
  chatHeader: { paddingHorizontal: 16, paddingVertical: 10, backgroundColor: C.white, borderBottomWidth: 1, borderBottomColor: C.line },
  chatHeaderTitle: { fontSize: 15, fontWeight: "800", color: C.navy },
  chatBubbleRow: { flexDirection: "row", paddingHorizontal: 12, marginVertical: 4 },
  chatBubble: { maxWidth: "82%", borderRadius: 16, padding: 10 },
  chatBubbleMine: { backgroundColor: C.navy, borderBottomRightRadius: 4 },
  chatBubbleOther: { backgroundColor: "#EEF2F7", borderBottomLeftRadius: 4 },
  chatRelated: { fontSize: 10, fontWeight: "800", color: "#B9D4F7", marginBottom: 2 },
  chatText: { fontSize: 14, color: C.text, lineHeight: 19 },
  chatTime: { fontSize: 10, color: C.muted, marginTop: 4, textAlign: "right" },
  composer: { flexDirection: "row", alignItems: "flex-end", padding: 10, backgroundColor: C.white, borderTopWidth: 1, borderTopColor: C.line },
  composerInput: { flex: 1, minHeight: 42, maxHeight: 110, borderWidth: 1, borderColor: "#DCE3EB", borderRadius: 21, paddingHorizontal: 14, paddingVertical: 10, color: C.text, backgroundColor: C.bg, fontSize: 14 },
  sendButton: { width: 42, height: 42, borderRadius: 21, backgroundColor: C.blue, alignItems: "center", justifyContent: "center", marginLeft: 8 },
  // V100: KlinikArkadaşım filtre çubuğu + ortada kare filtre penceresi (Trendyol tarzı)
  filterBar: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, paddingHorizontal: 14, paddingVertical: 10, borderRadius: 20, borderWidth: 1, borderColor: C.line, backgroundColor: C.white },
  filterBarActive: { borderColor: C.navy, backgroundColor: C.navy },
  filterBarText: { fontSize: 13, fontWeight: "700", color: C.text },
  filterBarTextActive: { color: "#FFFFFF" },
  filterBarIcon: { fontSize: 16, fontWeight: "900", color: C.navy },
  filterBackdrop: { flex: 1, backgroundColor: "rgba(7,27,53,.55)", alignItems: "center", justifyContent: "center", padding: 28 },
  filterDialog: { width: "100%", maxWidth: 320, backgroundColor: C.white, borderRadius: 18, padding: 18 },
  filterDialogTitle: { fontSize: 16, fontWeight: "900", color: C.navy, marginBottom: 6 },
  filterOptionRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: "#EEF2F7" },
  filterOptionText: { flex: 1, fontSize: 14, fontWeight: "700", color: C.text },
  filterOptionTextActive: { color: C.blue },
  filterCheck: { fontSize: 16, fontWeight: "900", color: C.blue },
  filterCountBadge: { minWidth: 24, height: 18, borderRadius: 9, backgroundColor: "#EEF2F7", alignItems: "center", justifyContent: "center", paddingHorizontal: 6 },
  filterCountText: { fontSize: 10, fontWeight: "900", color: C.muted },
  offerStatusPill: { alignSelf: "flex-start", borderRadius: 8, paddingHorizontal: 8, paddingVertical: 3, marginTop: 8 },
  offerStatusText: { fontSize: 11, fontWeight: "800" },
});
