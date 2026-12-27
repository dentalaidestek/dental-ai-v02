// V95 — "Uzmandan destek al" görüşme ekranı web (expert_case_room.html) paritesi:
// durum kartları mesajların üstünde, web renk/metin/konum/kaybolma davranışıyla
// birebir; ⋮ menüsü web "Vaka seçenekleri" içeriğine iner; Vaka Gönder ekranının
// gizlilik önizlemesi web case-privacy-preview iki sütunlu ızgarasına döner.
const fs=require('node:fs'),assert=require('node:assert/strict'),{test}=require('node:test');
const read=p=>fs.readFileSync(__dirname+'/../src/'+p,'utf8');
const room=read('WebCaseRoom.tsx'),screens=read('ModernScreens.tsx'),tools=read('NativeChatTools.tsx'),request=read('NativeConsultationRequest.tsx');
const webRoom=fs.readFileSync(__dirname+'/../../app/templates/expert_case_room.html','utf8');
const webCss=fs.readFileSync(__dirname+'/../../app/static/style.css','utf8');
const appJson=JSON.parse(fs.readFileSync(__dirname+'/../app.json','utf8'));

test('web paleti harfi harfine taşınır (style.css 5299-5306)',()=>{
 // state-wait #fffaf0/#fde7a8/#c98a08
 assert.ok(room.includes('pal("#fffaf0","#fde7a8","#c98a08")'));
 // state-proposed #f4f9ff/#bfdbfe/#2563eb
 assert.ok(room.includes('pal("#f4f9ff","#bfdbfe","#2563eb")'));
 // state-start #f7f5ff/#ddd6fe/#6d28d9
 assert.ok(room.includes('pal("#f7f5ff","#ddd6fe","#6d28d9")'));
 // state-active/completed #f2fcf7/#bbf7d0/#16a34a
 assert.ok(room.includes('pal("#f2fcf7","#bbf7d0","#16a34a")'));
 // state-dispute/rejected #fff5f5/#fecaca/#dc2626
 assert.ok(room.includes('pal("#fff5f5","#fecaca","#dc2626")'));
 // state-timeout #f8fafc/#dbe3ec/#64748b
 assert.ok(room.includes('pal("#f8fafc","#dbe3ec","#64748b")'));
 // state-expert-completed #fffaf0/#fde7a8/#b77900
 assert.ok(room.includes('pal("#fffaf0","#fde7a8","#b77900")'));
 // Kaynakta aynı sabitler var (sürüklenme kontrolü).
 for(const hex of ['#fffaf0','#fde7a8','#c98a08','#f4f9ff','#bfdbfe','#2563eb','#f7f5ff','#ddd6fe','#6d28d9','#f2fcf7','#bbf7d0','#16a34a','#fff5f5','#fecaca','#dc2626','#f8fafc','#dbe3ec','#64748b','#b77900'])
  assert.ok(webCss.includes(hex),'web css carries '+hex);
});

test('durum kartları: web başlık/metin/düğme kopyaları kelimesi kelimesine',()=>{
 // REQUESTED (uzman): başlık + kopya + kabul/red
 assert.ok(webRoom.includes('Yeni danışmanlık talebi'));
 assert.ok(room.includes('Yeni danışmanlık talebi'));
 assert.ok(room.includes('Hekim size bir danışmanlık talebi gönderdi. Başlangıç zamanını seçerek kabul edin veya reddedin.'));
 assert.ok(room.includes('"✓ Kabul Et"'));
 assert.ok(room.includes('"× Reddet"'));
 // Web başlangıç seçenekleri aynı beş değer + etiket
 for(const label of ['Şimdi','30 dakika içinde','1 saat içinde','3 saat içinde','Bugün içinde'])
  assert.ok(room.includes(label),'start option '+label);
 assert.ok(room.includes('Hekime kısa bir açıklama (isteğe bağlı)'));
 // REQUESTED (talep eden)
 assert.ok(room.includes('Teklifiniz bekleniyor'));
 assert.ok(room.includes('Danışmanlık talebiniz uzmana iletildi. Uzmanın yanıtı bekleniyor.'));
 // PROPOSED
 assert.ok(room.includes('Süre onayı bekleniyor'));
 assert.ok(room.includes('"✓ Süreyi Onayla"'));
 assert.ok(room.includes('Onaydan sonra görüşme belirtilen başlangıç süresine göre açılır.'));
 // WAITING_START
 assert.ok(room.includes('Başlama zamanı bekleniyor'));
 assert.ok(room.includes('Görüşme başladığında mesajlaşma aktif hale gelecektir.'));
 // EXPERT_COMPLETED
 assert.ok(room.includes('Uzman danışmanlığı sonlandırdı'));
 assert.ok(room.includes('Devam etmek istiyorum'));
 assert.ok(room.includes('Hekim onayı bekleniyor'));
 // DISPUTE
 assert.ok(room.includes('"Sorun bildirildi" kart başlığı')||room.includes('title="Sorun bildirildi"'));
 assert.ok(room.includes('Sorun incelemeye alındı. Mesajlar otomatik silinmez; yalnız yönetici kalıcı olarak silebilir.'));
 // COMPLETED
 assert.ok(room.includes('Danışmanlık tamamlandı'));
 assert.ok(room.includes('3 gün içerisinde bu sohbeti bildirmeniz gerekiyor'));
 assert.ok(room.includes('7 gün sonra mesajlaşma kalıcı olarak silinecektir'));
 assert.ok(room.includes('Değerlendirme yap'));
 assert.ok(room.includes('Değerlendirmeyi Kaydet'));
 assert.ok(room.includes('Kalıcı silme tarihi:'));
 // REJECTED / TIMEOUT
 assert.ok(room.includes('Talep reddedildi'));
 assert.ok(room.includes('Başka uzman seç'));
 assert.ok(room.includes('Süre doldu'));
 assert.ok(room.includes('Yeni talep oluştur'));
 // Info satır etiketleri (Konu/Bölge/Kalan süre/Önerilen süre)
 for(const label of ['Konu','Bölge','Kalan süre','Önerilen süre'])
  assert.ok(room.includes('label:"'+label+'"'),'info row '+label);
});

test('kartlar kaybolur: ⓧ kapatma + durum değişince kart değişir (web is-dismissible paritesi)',()=>{
 assert.ok(room.includes('Bilgilendirmeyi kapat'),'web dismiss aria-label birebir');
 assert.ok(room.includes('consult-state-dismiss')===false,'web sınıf adları sızmaz');
 assert.ok(room.includes('setDismissed'),'dismiss kalıcı durum yönetimi');
 assert.ok(room.includes('onDismiss=')||room.includes('onDismiss:'),'kart dismiss props');
 // Web'de kapatılabilir kartlar: DISPUTE, REJECTED/PROPOSAL_REJECTED, TIMEOUT, COMPLETED (talep eden olmayan)
 assert.ok(webRoom.includes('is-dismissible'));
 // Süre dolduğunda web 'expired' tonlaması
 assert.ok(webRoom.includes('expired'));
});

test('canlı geri sayım web case-live-countdown formatında',()=>{
 // MM:SS; 60 dk üstü SS:DD; bitince 00:00; saniyede bir tik
 assert.ok(room.includes('setInterval(()=>setTick(v=>v+1),1000)'));
 assert.ok(room.includes('"00:00"'));
 assert.ok(room.includes('Date.parse(deadline+"Z")'),'web gibi naive UTC + Z');
 assert.ok(webRoom.includes('case-live-countdown'));
});

test('düğme renkleri web state-btn sabitleri (style.css 5323-5326)',()=>{
 assert.ok(room.includes('bg:"#22c55e",border:"#16a34a",color:"#ffffff"'),'state-btn-primary');
 assert.ok(room.includes('border:"#2563eb",color:"#1d4ed8"'),'state-btn-blue');
 assert.ok(room.includes('border:"#ef4444",color:"#dc2626"'),'state-btn-danger');
 assert.ok(room.includes('border:"#94a3b8",color:"#475569"'),'state-btn-muted');
});

test('ekartışma ekranı: kartlar mesajların üstünde + ödeme satırı + Soru kartı',()=>{
 assert.ok(screens.includes('<CaseStateCards token={token} userId={userId} conversation={visibleData?.case} navigation={navigation} onChanged={load}/>'),'state cards mounted');
 assert.ok(screens.indexOf('CaseStateCards')<screens.indexOf('FlatList'),'kartlar liste üstünde');
 // V97 (kullanıcı isteği: 'ödeme sonradan eklenecektir yazısı şimdilik mobilden
 // kaldırılsın'): ödeme satırı mobilden KALDIRILDI — web'de kalır.
 assert.ok(!screens.includes('<CasePaymentRow'),'V97: payment row mobilden kaldırıldı');
 assert.ok(!require('fs').readFileSync(require.resolve('../src/WebCaseRoom.tsx'),'utf8').includes('CasePaymentRow'),'V97: WebCaseRoom payment row dışarı aldı');
 assert.ok(screens.includes('<CaseQuestionCard'),'question card mounted');
 assert.ok(screens.includes('Paylaşılan görüntüler'),'web shared media title');
 // Web kilit metni
 assert.ok(screens.includes('Mesajlaşma, belirtilen başlangıç süresi dolduğunda açılacak.'));
 // Başlık web expert-room-head düzeni: Uzman/Hekim · branş · bölge · durum (ACTIVE yeşil #15803d)
 assert.ok(screens.includes('?\"Uzman\":\"Hekim\"'));
 assert.ok(screens.includes('#15803d'));
});

test('⋮ menü web "Vaka seçenekleri" içeriğine iner (durum aksiyonları kartlara taşındı)',()=>{
 // V96: tetikleyici tam genişlik düğmeden ⋮ köşe kutusuna döndü (web .case-room-menu summary)
 assert.ok(tools.includes('accessibilityLabel="Vaka seçenekleri"'),'⋮ köşe kutusu (web summary aria-label birebir)');
 assert.ok(/width:38,height:38/.test(tools),'⋮ kutusu web ölçüsü 38×38 (10 radius)');
 assert.ok(tools.includes('>Vaka seçenekleri</Text>'),'sheet title');
 assert.ok(tools.includes('requester?"Danışmayı bitir":"Danışmanlığı bitir"'),'web COMPLETE label');
 assert.ok(tools.includes('Kullanıcıyı şikâyet et'),'web report submit label');
 assert.ok(tools.includes('Taciz / zorbalık')&&tools.includes('Hakaret / küfür'),'web report reasons');
 assert.ok(tools.includes('Kısa açıklama'),'web report placeholder');
 assert.ok(tools.includes('conversation.blocked_by_me?"Engeli kaldır":"Kullanıcıyı engelle"'),'block toggle korunur');
 // Eski alt-tablo aksiyonları menüden kalktı (kartlarda)
 assert.ok(!tools.includes('Talebi kabul et'));
 assert.ok(!tools.includes('Başlangıç önerisini kabul et'));
 assert.ok(!tools.includes('Uzmanı değerlendir'));
 assert.ok(!tools.includes('Kabul ederseniz'));
});

test('Vaka Gönder gizlilik önizlemesi web case-privacy-preview ızgarası',()=>{
 assert.ok(request.includes('Uzmanla paylaşılacak bilgiler'));
 assert.ok(request.includes('Göndermeden önce uzmanın ne göreceğini kontrol edin.'));
 assert.ok(request.includes('Uzman görecek'));
 assert.ok(request.includes('Gizli kalacak'));
 assert.ok(request.includes('Ad ve soyad'));
 assert.ok(request.includes('T.C./kimlik bilgileri'));
 assert.ok(request.includes('Adres ve hasta profilindeki tanımlayıcı bilgiler'));
 assert.ok(request.includes('Dental AI analiz sonucu otomatik paylaşılmaz.'));
 assert.ok(request.includes('Yalnız seçtikleriniz uzmana açılır.'));
 // Web ızgara renkleri
 assert.ok(request.includes('#cfe3f7')&&request.includes('#e8f3ff')&&request.includes('#166534'));
});

test('backend parite alanları: geri sayım, retention tarihleri ve ödeme satırı',()=>{
 const api=fs.readFileSync(__dirname+'/../../app/mobile_api.py','utf8');
 assert.ok(api.includes('"completion_confirmation_deadline": case.completion_confirmation_deadline'));
 assert.ok(api.includes('"chat_report_deadline"'));
 assert.ok(api.includes('"chat_delete_deadline"'));
 assert.ok(api.includes('"payment": None if payment is None else {"status": payment.status, "amount": payment.amount}'));
 assert.ok(api.includes('"iyzico_enabled"'));
});

test('versionCode damgası V101 (0.2.24) — V101 sonrası sürüm satırı güncellendi',()=>{
 assert.equal(appJson.expo.android.versionCode,101);
 assert.equal(appJson.expo.version,'0.2.24');
 const pkg=JSON.parse(fs.readFileSync(__dirname+'/../package.json','utf8'));
 assert.equal(pkg.version,'0.2.24');
});
