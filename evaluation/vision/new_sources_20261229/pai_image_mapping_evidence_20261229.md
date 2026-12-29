# Apical3926 PAI — görüntü↔XML eşleştirmesinin çözümü ve eğitim paketinin kurulması (2026-12-29)

Sahip emri: *"kagglede koştur ve eğitim için kullan"*. Bu kayıt, `panoramic_apical_3926` PAI
eğitim paketinin nasıl kurulduğunu ve neden güvenilir olduğunu kanıtlar.

## Sorun
Mendeley kx52tk2ddj v3'te orijinal görüntüler ve anotasyonlar **yeniden adlandırılmış**:
görüntüler `00011.jpg…39261.jpg` (id ≡ 1 mod 10), XML'ler `000014.xml…` karışık desenli
17.004 dosya; XML içi `<filename>` alanları ise gerçek adları (`PN0004.jpg`, `PN712333.jpg`)
taşıyor. Ad ile eşleştirme imkânsız; sıra-bazlı varsayımlar kanıtsız kalıyordu.

## Çözüm — kimlik kuralı (kanıtlı)
1. **XML id ≡ görüntü id (birebir):** id ≡ 1 (mod 10) XML'leri tam 3.926 adet ve görüntü
   id'leriyle birebir örtüşüyor. Eksik iki id (16091, 16131) her iki tarafta da yok —
   tek yönlü kayıp YOK, kural 3.924/3.924 görüntüde çalışıyor.
2. **Boyut doğrulaması (fail-closed):** her görüntünün JPEG boyutu, anchor XML'in
   `<size>` değeriyle **3.924/3.924 birebir** karşılaştırıldı (0 uyuşmazlık).
3. **Türetilmiş XML'lerin ayıklanması:** aynı iç ada sahip ama farklı boyut bildiren
   3.035 XML, kırpılmış/türetilmiş kopyaların anotasyonlarıdır → eğitim etiketlerinden
   çıkarıldı (bunlar önceki taslakta 3.511 geçersiz kutu dalgasının kaynağıydı).
4. **Koordinat onarımı:** yer değiştirmiş köşeler (2.256 kutu) sıralanarak kurtarıldı;
   tuval dışına çizilmiş 2.197 kutu dürüstçe atıldı (kayda geçti).

## Sonuç paketi (pinned)
- **Kaggle veri seti:** `cihanakak47/dentalai-apical3926-pai-training`
  (zip sha256 `56082d152dc2759a2eb099b86c79a0c5d5827226c78220d9fb2a6769901da1ce`, 804MB)
- 3.532 train / 392 val görüntü; **21.833 kutu**: PAI-3 13.836 · PAI-4 5.671 · PAI-5 2.326
  (ordinal 3<4<5; sınıflar 0/1/2)
- **Sızıntı denetimi:** her görüntünün SHA-256'si lock v1 (564) ve lock v2 (654) ile
  karşılaştırıldı: **kesişim 0/0 → LEAKAGE_FREE_MANIFEST_COMPLETE**
- Split kuralı: iç ada göre deterministik sıralama, ilk %10 val.
- Provenans: RAR SHA'ları birebir doğrulandı
  (orijinal `e0aa741e…`, anotasyon `b263c7be…`); CC BY 4.0 (sayfa v3 canlı).

## Neden önemli
- 62 TEST_DATA_INSUFFICIENT hedefi arasında en büyük klinik hedef **PERIAPICAL_RADIOLUCENCY**
  için ilk kez 20 bin+ kutuluk tek-kurum eğitim havuzu + halka açık ilk PAI-şiddet GT'si.
- Eğitim kerneli `dentalai-vision48-specialists-v3` Track P bu paketi kullanır; OOD sınaması
  apico_715 sınıf1 (başka kurum) + kilitli havuz üzerinden eval kernelinde yapılacaktır.
- Bu paket *eğitim* malzemesidir; hiçbir kilitli test malzemesi içermez.
