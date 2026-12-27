// V100 sözleşme testleri:
// (1) KlinikArkadaşım sohbet listesine Danışmanlıklar tarzı filtreler:
//     Tümü, Bekleyenler, Tekliflerim, İş İlanı, İş Ortağı, Reddedilenler
//     (kullanıcı: 'aynen danışmanlıklar kısmındaki gibi klinik arkadaşıma
//     da filtreler eklemeni istiyorum').
// (2) Filtre çubuğuna dokununca ekranın ORTASINDA küçük kare pencere açılır
//     (kullanıcı: 'Trendyol'daki filtre tarzı gibi ... ayarlanabilsin') —
//     radyo seçim + Uygula; arka plan dokunuşu kapatır.
// (3) İş İlanı / İş Ortağı görünümünde ilana/ortaklığa gelen GÖRÜŞME
//     TALEPLERİ sohbetlerden ÖNCE render edilir (kullanıcı: 'bir iş ilanına
//     gelen görüşme talebi en önde o olacak ... iş ortağı için de geçerli').
// (4) Reddedilenler: reddettiği Gelen teklifler + kendi başvurup reddedilen
//     işleri (kullanıcı: 'gelen reddettiği teklifler ... kendisinin
//     başvurduğu reddedilen işler').
// (5) Hasta profili Tedavi butonu formu MUTLAK ekran konumundan ölçülerek
//     tam formun üstüne kilitlenir (kullanıcı: 'tam oraya kadar
//     focuslanacak her zaman') — V100 measureInWindow hedefi.
// (6) Sürüm damgası V100 (100 / 0.2.23, artifact dental-ai-beta-V100).
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('node:path');
const root=path.join(__dirname,'..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');

const clinic=read('src/ClinicScreens.tsx');
const list=clinic.slice(clinic.indexOf('export function ClinicChatList('),clinic.indexOf('export function ClinicChatCompose('));
const profile=read('src/NativePatientProfile.tsx');

test('V100: KlinikArkadaşım filtre sabitleri — istenen beş filtre + Tümü',()=>{
  const start=clinic.indexOf('const CLINIC_CHAT_FILTERS=');
  assert.ok(start>0,'CLINIC_CHAT_FILTERS tanımı olmalı');
  const block=clinic.slice(start,clinic.indexOf('] as const;',start));
  for(const label of ['Tümü','Bekleyenler','Tekliflerim','İş İlanı','İş Ortağı','Reddedilenler'])
    assert.ok(block.includes(label),`filtre etiketi eksik: ${label}`);
});

test('V100: filtre çubuğu listede; kesitler istenen veriden türer',()=>{
  assert.ok(list.includes('accessibilityLabel="Filtreler"'),'filtre çubuğu erişilebilirlik etiketi');
  assert.ok(list.includes('setPickedFilter(filter); setFilterOpen(true);'),'çubuk dokunuşu pencereyi açar');
  // Bekleyenler: karar bekleyen başvurular (SENT/REVIEWED) + bekleyen teklifler.
  assert.ok(list.includes('application.status === "SENT" || application.status === "REVIEWED"'),'Bekleyenler: karar bekleyen başvurular');
  assert.ok(list.includes('offer.status === "PENDING"'),'bekleyen teklifler PENDING ile ayrılır');
  // Tekliflerim: gönderdiğim teklifler + durum etiketi.
  assert.ok(list.includes('clinic.getOffersSent(token)'),'Tekliflerim: gönderilen teklifler yüklenir');
  assert.ok(list.includes('Tekliflerim ({sentOffers.length})'),'Tekliflerim bölümü render edilir');
  // Reddedilenler: reddettiği gelen teklifler + kendi reddedilen başvuruları.
  assert.ok(list.includes('clinic.getMyApplications(token)'),'kendi başvuruları yüklenir (Reddedilenler)');
  assert.ok(list.includes('offer.status === "REJECTED"'),'reddedilen gelen teklifler REJECTED ile ayrılır');
  assert.ok(list.includes('myApplications.filter((application) => application.status === "REJECTED")'),'reddedilen kendi başvuruları ayrıştırılır');
  assert.ok(list.includes('Reddettiğim Teklifler'),'Reddedilenler: gelen reddedilen teklifler bölümü');
  assert.ok(list.includes('Reddedilen Başvurularım'),'Reddedilenler: kendi reddedilen işleri bölümü');
});

test('V100: Trendyol tarzı — ekranın ortasında küçük kare filtre penceresi',()=>{
  assert.ok(list.includes('<Modal transparent visible animationType="fade"'),'filtre penceresi şeffaf Modal ile açılır');
  assert.ok(list.includes('s.filterBackdrop'),'tam ekran karartma + ORTALAMA katmanı');
  assert.ok(clinic.includes('filterBackdrop: { flex: 1, backgroundColor: "rgba(7,27,53,.55)", alignItems: "center", justifyContent: "center"'),'arka plan pencereyi EKRANIN ORTASINA hizalar');
  assert.ok(clinic.includes('filterDialog: { width: "100%", maxWidth: 320'),'küçük kare pencere (maks 320px)');
  assert.ok(list.includes('accessibilityRole="radio"'),'seçenekler radyo rolü');
  assert.ok(list.includes('title="Uygula"'),'Uygula butonu (ayarlanabilir seçim)');
  assert.ok(list.includes('title="Vazgeç"'),'Vazgeç butonu');
  assert.ok(list.includes('onPress={() => setFilterOpen(false)}'),'arka plan/iptal pencereyi kapatır');
  assert.ok(list.includes('filterCounts'),'pencerede seçenek başına sayaç var');
});

test('V100: İş İlanı / İş Ortağı — görüşme talepleri sohbetlerden ÖNDE',()=>{
  // Görüşme talebi bölümleri sohbet listesinden önce render edilir.
  const meetingIndex=list.indexOf('Görüşme Talepleri');
  const conversationsIndex=list.indexOf('visibleConversations.map');
  assert.ok(meetingIndex>0&&conversationsIndex>0,'bölümler bulunmalı');
  assert.ok(meetingIndex<conversationsIndex,'görüşme talepleri sohbetlerden ÖNDE olmalı');
  assert.ok(list.indexOf('listingApplications.map')<conversationsIndex,'İş İlanı: başvuru kartları (görüşme talepleri) sohbetlerden önce');
  assert.ok(list.indexOf('listingMeetingOffers.map')<conversationsIndex,'İş İlanı: ilana bağlı teklif kartları sohbetlerden önce');
  assert.ok(list.indexOf('partnerMeetingOffers.map')<conversationsIndex,'İş Ortağı: görüşme talebi teklifleri sohbetlerden önce');
  // Filtre sohbetleri türe göre daraltır.
  assert.ok(list.includes('filter === "listing" ? conversation.related_listing_id != null'),'İş İlanı: yalnız ilan sohbetleri');
  assert.ok(list.includes('filter === "partner" ? conversation.related_offer_id != null'),'İş Ortağı: yalnız ortaklık sohbetleri');
  // Arama sözleşmesi korunur (V91): liste hâlâ visibleConversations ile akar.
  assert.ok(list.includes('visibleConversations.map'),'sohbet listesi visibleConversations ile render edilir (V91 regresyonu)');
  // V91 ＋/arama sözleşmeleri aynen durur.
  assert.ok(list.includes('Sohbette ara')&&list.includes('accessibilityLabel="İlan bul"'),'V91 arama + İlan bul korunur');
});

test('V100: Tedavi butonu formu tam kendi üstüne kilitler (measureInWindow hedefi)',()=>{
  // Mutlak ekran konumu ölçümü — koordinat sistemi karışımı imkansız.
  assert.ok(profile.includes('form.measureInWindow'),'form mutlak ekran konumundan ölçülmeli');
  assert.ok(profile.includes('(scrollRef.current as any).measureInWindow'),'ScrollView mutlak ekran konumu ölçülmeli');
  assert.ok(profile.includes('scrollOffsetRef.current+(fy-sy)'),'hedef = mevcut kaydırma + (form ekran y − ScrollView ekran y)');
  // Eski iki hata kapatıldı: kart-içi y + scrollOffset karışımı ve 400ms dedup.
  assert.ok(!profile.includes('scrollOffsetRef.current+y-20'),'eski karışık-koordinat hedefi kalmamalı');
  assert.ok(!profile.includes('treatmentLayoutYRef'),'eski kart-içi y önbelleği kalmamalı');
  assert.ok(!profile.includes('lastTreatmentScrollRef'),'eski 400ms dedup damgası kalmamalı');
  // Yerleşim oturana dek ölçüm tazelenir; sonra kullanıcı etkileşimi dokunulmaz.
  assert.ok(profile.includes('treatmentAutoScrollUntilRef'),'otomatik kaydırma penceresi damgalanmalı');
  assert.ok(profile.includes('if(Date.now()>treatmentAutoScrollUntilRef.current)return;'),'pencere dışında form yerleşimi kaydırma tetiklemez');
  assert.ok(profile.includes('Math.max(0,'),'kaydırma hedefi asla negatif olamaz');
});

test('Sürüm damgası V100: app.json 100 / 0.2.23 ve package.json 0.2.23',()=>{
  const appJson=JSON.parse(read('app.json'));
  assert.equal(appJson.expo.android.versionCode,100,'versionCode 100 (artifact dental-ai-beta-V100)');
  assert.equal(appJson.expo.version,'0.2.23');
  const pkg=JSON.parse(read('package.json'));
  assert.equal(pkg.version,'0.2.23');
  // Bildirim zinciri guard'ı derlemeye gömülü kalmalı (kullanıcı koşulu).
  assert.equal(pkg.scripts.postinstall,'node tests/notificationGuard.cjs','notificationGuard postinstall\'da kalmalı');
  assert.ok(pkg.scripts['test:beta'].includes('tests/v100clinicFiltersAndTreatmentFocus.cjs'),'V100 sözleşmeleri beta paketinde koşmalı');
});
