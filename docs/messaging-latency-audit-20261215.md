# Mesajlaşma denetimi ve gecikme kök nedeni — 2026-12-15

Sorum: "mesajlaşma mevcut mesajlaşma sistemine bağlanıyor mu yoksa yeni bir
sistem mi? uygulamada mesajlar geç gidiyor, anında yansımıyor — sebebini
çok detaylı araştır; emin olmayana kadar sallama; bir şeyi düzeltirken
başka şeyleri bozma."

Tüm iddialar bu daldaki kodla (HEAD dfc1be22 öncesi dc435432) satır
seviyesinde doğrulandı; tahmin yok.

## 1) Mimari cevabı: yeni tablolar, mevcut omurga

KlinikArkadaşım mesajlaşması **iki katmanlı**:

- **Veri katmanı YENİ ve izole:** `app/clinic_network_models.py`
  `ProfessionalConversation` + `ProfessionalMessage` (danışmanlığın
  `ConsultationCase`/`ConsultationMessage` tablolarından ayrı; uçlar
  `/api/mobile/v1/clinic-network/conversations/...`, 37 endpoint,
  `clinic_network_api.py`). Danışmanlık tabloları/ekranları hiç
  değiştirilmedi.
- **Dağıtım katmanı MEVCUT sistemle aynı:** olaylar mevcut durable
  `RealtimeEvent` kuyruğuna yazılır (`_record_realtime_event`,
  `main.py:9861-9868`) ve aynı `/ws/sync` WebSocket'i üzerinden
  iletilir (`realtime.ts` tek soket; cursor'lu resume). Push
  bildirimi KlinikArkadaşım için `NOTICE_CREATED` üzerinden yürür
  (`clinic_network_api.py:163-178 _notice_and_events`), yani mevcut
  web push + Expo mobile push hattına biner.

Kısacası: "yeni bir sistem kurulmadı; mevcut realtime omurgasına yeni
konuşma türü bağlandı." Görsel akış:

```
gönderen POST /clinic-network/.../messages
  → ProfessionalMessage + RealtimeEvent(NOTICE_CREATED, CLINIC_MESSAGE_CREATED)
  → commit → pg_notify + in-process hub
alıcı: /ws/sync canlı olay → ekran yenileme     (anlık yol)
alıcı: NOTICE_CREATED → Expo push               (uygulama kapalıyken yol)
```

## 2) "Mesajlar geç gidiyor" — kök nedenler (kanıtlı)

### R1 — Sunucu: gönderenin POST'u tüm push hattını bekliyordu (en büyük pay)

`_publish_realtime_event` (`main.py`, eski 10100-10107) WS tesliminden
SONRA web push + mobile push'u sırayla `await` ediyordu; çağıran her uç
`on_loop(...)` ile bu zincirin bitmesini bekliyordu:

- `clinic_network_api.py:186-190 _publish`: her olay için blokajlı.
- `main.py:9782-9786 expert_support_message` sonu: status + realtime +
  notification olayları sırayla bekleniyor.
- Expo HTTP zaman aşımı 8 sn (`mobile_push.py:19`); cihaz başına
  ayrı `urlopen`; bir olayda tipik 0.3-2 sn, tıkanmada 8+ sn.

Sonuç: gönderenin kendi mesajı ekranına, POST yanıtı dönmeden çizilmiyordu
(aşağıda R3'teki iyimser eko da yoktu). **Düzeltildi (83a936b3):** socket
teslimi beklenir; push detached `asyncio.create_task` ile arka plana
taşındı. Teslim semantiği (best-effort, delivery-claim ile tek atım) aynı.

### R2 — Sunucu tarafı canlı yol sağlamdı (dokunulmadı)

Doğrulanan noktalar (yanlış yeri "tutmayalım" diye not ediliyor):
olaylar commit'ten sonra yayınlanır (`send_message`: `session.commit()`
→ `_publish`) → bayat-okuma yarışı yok; Render tek worker
(`render.yaml:65 --workers 1`) → pg_notify çapraz-proses yolu teorik;
listener `select 0.5 sn` (`realtime_io.py:95`) → çok prosesli senaryoda
dahi ≤0.5 sn; uvicorn `websockets==15.0.1` ön plandaki boş soketi
protokol ping'iyle canlı tutar.

### R3 — Mobil: ClinicChat'te iyimser eko yok + 3 ardışık istek

`ClinicScreens.tsx ClinicChat.send()`: POST → `setContent("")` →
`await load()`; `load()` = getMessages → getConversations → markRead
**sıralı 3 RTT**. POST (R1 ile) + 3 RTT = balon en sonda.
**Düzeltildi (dfc1be22):** sunucu mesaj kimliğiyle iyimser eko (idempotent
replay'de mükerrer eklemiyor), uzlaştırma arka planda; load paralel tek
RTT. Danışmanlık ekranı (ModernScreens) zaten makbuz-temelli eko +
gap-tespitli `catchUpMessages` yapıyordu — dokunulmadı.

### R4 — Mobil: soket liveness yönetimi yoktu

`realtime.ts`'te app-level ping yoktu ve `AppState` dinleyicisi yoktu;
arka plan askıda ölün link ön plana dönüşte hiç resume/reconnect
tetiklemiyordu (App.tsx:491 yalnız push kaydını yeniliyor). Ölü-ama-açık
sokette olaylar, TCP ölümü fark edilene kadar akmıyordu → "anında
yansımıyor". **Düzeltildi (50cf5d32):** 25 sn'de bir ping, 70 sn
sessizlikte proaktif kapatma + sınırlı backoff; foreground'da OPEN
sokette cursor'dan `resume`, değilse anında reconnect.

### R5 — İş Ortağı ekranındaki ayrı konu (tekrar)

V25 saha 404'ünün kök nedeni hâlâ geçerli: prod Render servisi bu dalın
backend uçlarını içeren sürümle deploy edilmemiş (`dc435432` teşhisi).
KlinikArkadaşım mesaj ekranları prod'da uçlar deploy edilene kadar 404
Türkçe mesajı verir; bu gecikme düzeltmelerinden bağımsızdır ve ancak
prod deploy ile çözülür (bu dalın kapsamı dışında).

## 3) Doğrulama

- Backend: `test_clinic_network_api` 21/21; `consultation_completion_flow`
  + `consultation_deadline_queue` + `mobile_consultation_live_api` 29/29;
  `test_web_push` 18/18; `mobile_push`, `mobile_push_receipts`,
  `profile_photo_patient_realtime`, `realtime_messaging_contract` temiz.
- `realtime_messaging_contract`'ta 2 test (`test_http_message_reaches_room_
  and_both_global_sessions`, `test_notification_read_all_route_persists...`)
  **temiz HEAD dc435432'de de aynı şekilde düşüyor** (403 kaynak-denetimi)
  → ortam-bağımlı, ön-var olan durum; bu değişikliklerin etkisi değil.
- Mobil: `tsc --noEmit` temiz; `test:session` 22/22; tüm beta paketi
  **1078/1078** (`tests/realtime.cjs` 3 eski senaryo + 3 yeni kontrat:
  ping/probe, foreground resume/reconnect, teardown).

## 4) Sınırlar (dürüst notlar)

- Prod doğrulama bu dalda yapılmadı; sayılar yerel koşumdan.
- Push detached olduktan sonra uygulama kapanırsa yarıda kesilen Expo
  gönderimi tamamlanmayabilir — bunlar zaten best-effort'tu ve receipt
  tabloları tekrar-teslimi taşımıyor (davranış değişmedi, sadece zamanlama).
- Gerçek cihazda iki hesapla canlı ölçüm (saniye cinsinden) kullanıcı
  kabulüyle yapılmalı.
