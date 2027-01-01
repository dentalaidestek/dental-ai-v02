from __future__ import annotations

"""Bulgu görünüm şekilleri kütüphanesi — her bulgunun radyografik görünüm
varyantları ve gözlenen özelliklerle örnek kıyası.

Bu kütüphane iki şey yapar:
1. `GORUNUMLER`: 48 canonical bulgunun panoramik grafide bilinen görünüm
   şekillerini (dansite, yerleşim, kontur, boyut) madde madde listeler.
   Bu bir bilgi öncelidir (radyoloji pratiğindeki tanımlı paternler);
   doğrulama sonucu ya da klinik iddia değildir.
2. `gorunum_kiyasi`: gözlenen bir aday kaydın ölçülebilir özelliklerini
   (diş kutusuna göre bölge ve boyut) varyantların beklentisiyle deterministik
   olarak kıyaslar. Ölçülemeyen özellik tahmin edilmez; `eksik_ozellikler`
   içinde dürüstçe raporlanır.

Fail-safe: hiçbir çıktı bulgu doğrulaması değildir; skor yalnızca görünüm
uyumunun tarifidir ve `confidence` ile karıştırılmaz.
"""

import math
from dataclasses import dataclass

from vision_service.cv_signals import apical_bbox, tooth_crown_bbox, tooth_root_bbox
from vision_service.motors.catalog import FINDING_CATALOG

VALID_BOLGE = {"KRON", "KOK", "APIKAL", "DIS_DISI", "ANATOMI"}
VALID_BOYUT = {"KUCUK", "ORTA", "BUYUK", "DEGISKEN"}


@dataclass(frozen=True)
class GorunumSekli:
    ad: str
    dansite: str
    yerlesim: str
    kontur: str
    tipik_boyut: str
    ayirt_edici_tr: str
    bolge: str        # makine-okur bölge beklentisi
    boyut_sinif: str  # makine-okur boyut beklentisi


def _g(ad, dansite, yerlesim, kontur, boyut, ayirt, bolge, boyut_sinif) -> GorunumSekli:
    return GorunumSekli(ad, dansite, yerlesim, kontur, boyut, ayirt, bolge, boyut_sinif)


# 48 bulgu × görünüm şekilleri. Her varyant standart panoramik radyoloji
# pratiğinde tarif edilen bir paterni özetler; tanı geçerliliği ayrı olarak
# validation_matrix/readiness izlenir.
GORUNUMLER: dict[str, tuple[GorunumSekli, ...]] = {
    "MISSING_TOOTH": (
        _g("Boş alveol boşluğu", "mikst (kemik iyileşmesiyle soluk)", "diş arkasında diş eksikliği boşluğu", "arkada bitişik dişlerle sınırlı boşluk", "bir diş boşluğu", "Bölgede diş gölgesi yok; bitişik dişler meyilli olabilir.", "KOK", "ORTA"),
        _g("Uzun süreli boşluk", "radyolüsent, yassılaşmış kret", "alveoler kret üzerinde geniş boşluk", "kret düzeyi düşmüş", "bir dişten geniş", "Kret rezorpsiyonu eşlik eder; komşu dişlerde eğilme olabilir.", "KOK", "BUYUK"),
        _g("Yeni çekim boşluğu", "mikst, kaba trabekül", "ark üzerinde taze boşluk", "kenarları keskin, granülasyon dokusu", "bir diş boşluğu", "Kret hizası henüz korunmuş; taze kemik paterni.", "KOK", "ORTA"),
    ),
    "SUPERNUMERARY_TOOTH": (
        _g("Meziodens", "diş dansiteli", "ön bölgede iki santral diş arasında", "diş şeklinde, kortikalize", "küçük diş boyutunda", "Diş arkı dışında ek diş formu; normal dizilim dışında.", "DIS_DISI", "KUCUK"),
        _g("Konkresan ek diş", "diş dansiteli", "ark içinde veya ark dışı", "biçimsiz diş öbeği", "değişken", "Diş formu bulanık; gömülü kalabilir.", "DIS_DISI", "ORTA"),
    ),
    "RETAINED_PRIMARY_TOOTH": (
        _g("Persistan süt dişi", "diş dansiteli, kökü kısa/rezorbe", "ark üzerinde kalıcı diş boyutundan küçük", "küçük kron + rezorbe kök", "süt dişi boyutunda", "Aynı FDI'de kalıcı diş yok veya sürmemiş; kökler rezorbe.", "KRON", "KUCUK"),
        _g("Kök rezorbsiyonlu persistan süt dişi", "mikst", "ark üzerinde", "kök uçları erimiş", "süt dişi boyutunda", "Altında gömülü kalıcı diş gölgesi aranır.", "KOK", "KUCUK"),
    ),
    "UNERUPTED_TOOTH": (
        _g("Ark altında sürmemiş kalıcı diş", "diş dansiteli", "alveol içinde, ark hizasının altında", "folikül boşluğuyla çevrili olabilir", "diş boyutunda", "Diş formu tam ama ark yüzeyinde değil; IMPACTED'dan surme düzeyiyle ayrılır.", "KOK", "ORTA"),
        _g("Folikül genişlemeli sürmemiş diş", "diş + radyolüsent çevre", "alveol içinde derin konum", "çevresinde ince radyolüsent kese", "diş boyutunda", "Geniş folikül alanı JAW_RADIOLUCENT_LESION'dan küçüktür.", "KOK", "ORTA"),
    ),
    "IMPACTED_TOOTH": (
        _g("Gömülü diş (ark dışı konum)", "diş dansiteli", "ark dışında, mandibula/maksilla içinde", "diş formu net", "diş boyutunda", "Sürme yönü bozuk; komşu köklere bası gölgesi olabilir.", "DIS_DISI", "ORTA"),
        _g("Yatay gömülü diş", "diş dansiteli", "ark seviyesinde yatay eksen", "yatay dönmüş diş formu", "diş boyutunda", "Eksen komşu kök hizasını kesiyor; 20 yaş dişinde sık.", "DIS_DISI", "ORTA"),
        _g("Folikül çevrili gömülü diş", "diş + ince radyolüsent çevre", "ark dışı derin konum", "geniş foliküler radyolüsent çevre", "diş boyutundan geniş", "Çevre radyolüsent alan genişse JAW_RADIOLUCENT_LESION kıyası yapılır.", "DIS_DISI", "BUYUK"),
    ),
    "IMPACTED_THIRD_MOLAR": (
        _g("Mezial açılı gömülü 20 yaş dişi", "diş dansiteli", "ark ucunda 7. diş distalinde", "mezial yönde eğimli diş formu", "diş boyutunda", "FDI 18/28/38/48 bölgesinde; 2. molar köküne yaslanmış.", "DIS_DISI", "ORTA"),
        _g("Yatay gömülü 20 yaş dişi", "diş dansiteli", "ark ucunda", "yatay eksenli diş formu", "diş boyutunda", "Mandibular kanal üst sınırına yakın olabilir; kanal kortikali kontrol edilir.", "DIS_DISI", "ORTA"),
    ),
    "RESIDUAL_ROOT": (
        _g("İzole kök ucu", "diş dansiteli", "ark hizasında kronu olmayan kök", "kısa kök parçası, kron yok", "kök parçası boyutunda", "Kron yapısı yok; dolgu/kanal dolgusu kalıntısı olabilir.", "KOK", "KUCUK"),
        _g("Apikali aşan rezidüel kök", "diş dansiteli", "kret altında derin kök parçası", "kök formu, uç kısmı kret altında", "küçük-orta", "Apikal çevresinde radyolüsent alan aranır.", "KOK", "KUCUK"),
    ),
    "FILLING": (
        _g("İnterproksimal dolgu", "radyoopak (amalgam) / hafif radyoopak (kompozit)", "kontak noktası hizasında kron", "keskin sınırlı kutu paterni", "küçük", "Kron bölgesinde, uçkuşaginda; kanal anatomisini izlemez.", "KRON", "KUCUK"),
        _g("Oklüzal dolgu", "radyoopak", "kron oklüzal bölgesi", "yamalı keskin kontur", "küçük", "Oklüzal yerleşim; kron kaplaması yok.", "KRON", "KUCUK"),
        _g("Kırık/eksik dolgu", "radyoopak, düzensiz", "kron içinde eksik kenarlı", "kenarı kopuk dolgu kalıntısı", "küçük", "Dolgu gövdesinde kesinti; RECURRENT_CARIES kıyası yapılır.", "KRON", "KUCUK"),
    ),
    "CROWN": (
        _g("Metal altı kron", "yüksek radyoopak", "diş kron bölgesini kaplar", "düz dış hat, gövdeyi saran", "kron boyutunda", "Kron/kök sınırında kesin hat; kök anatomisi korunur.", "KRON", "ORTA"),
        _g("Seramik kron", "hafif radyoopak, gradyanlı", "diş kron bölgesi", "daha soluk, düşük kontrast", "kron boyutunda", "Metal alt yapı hattı yoksa amalgam dolgudan büyüklüğüyle ayrılır.", "KRON", "ORTA"),
        _g("Kırık kron", "mikst", "kron bölgesi, parçalı", "kron konturu eksik/kesik", "kron boyutunda", "Kron hatlarında kopma; altta gövde yapısı korunur.", "KRON", "ORTA"),
    ),
    "INLAY_ONLAY": (
        _g("İnley", "radyoopak", "kron içinde kısmi boşluk dolumu", "küçük keskin hatlı", "küçük", "Kron yüzeyini sarmaz; FILLING'ten sınırların düzeniyle ayrışır.", "KRON", "KUCUK"),
        _g("Onley", "radyoopak", "kron oklüzal + proksimal kısmi", "kısmi kaplama hattı", "küçük-orta", "Bir veya iki yüzeyi kaplar; CROWN'dan kronun tamamını sarmamasıyla ayrılır.", "KRON", "ORTA"),
    ),
    "BRIDGE": (
        _g("Köprü gövdesi + ayaklar", "yüksek radyoopak", "birden çok dişi ve boşluğu kapsayan hat", "sürekli metalik hat", "birden çok diş boyutu", "Boşluk üzerinde sürekli gövde; uçlarda ayak kronları.", "DIS_DISI", "BUYUK"),
        _g("Metal altı köprü", "radyoopak, kısmen soluk", "ark segmenti", "gövde + pontik konturu", "birden çok diş boyutu", "Pontik bölgesi diş kökü içermez.", "DIS_DISI", "BUYUK"),
    ),
    "PONTIC": (
        _g("Köprü pontiği", "radyoopak (metal) veya hafif radyoopak", "eksik diş boşluğu üzerinde", "kron benzeri gövde, kök yok", "kron boyutunda", "Altında kök yapısı yok; MISSING_TOOTH boşluğu üzerinde.", "DIS_DISI", "ORTA"),
    ),
    "IMPLANT": (
        _g("Vida implant gövdesi", "yüksek radyoopak, metallik", "alveol kemiği içinde dikey gövde", "vidalı/işaretli gövde hattı", "kök boyutunda dar gövde", "Yapay düzenli vidalı yapı; kök anatomisi yok.", "KOK", "ORTA"),
        _g("Kemik entegrasyonu olgun implant", "yüksek radyoopak", "alveol içinde", "gövde çevresinde homojen kemik", "kök boyutunda", "Gövde-kemik sınırında aydınlanma bantı yoksa entegrasyon uyumlu.", "KOK", "ORTA"),
    ),
    "IMPLANT_SUPPORTED_CROWN": (
        _g("İmplant üstü kron", "radyoopak", "implant gövdesinin oklüzal ucunda", "kron formu + altında implant gövdesi", "kron + implant", "Aynı dişte IMPLANT ile birlikte; abutment geçişi görünür.", "KRON", "ORTA"),
        _g("Abutment geçişli implant üstü kron", "yüksek radyoopak", "implant-kron geçiş bölgesi", "abutment hattı + kron gövdesi", "kron + implant", "Geçiş hattında abutment hattı görülür; vidalı/simentli ayrım imgesel düzeyde tarif edilir.", "KRON", "ORTA"),
    ),
    "ROOT_CANAL_TREATED": (
        _g("Kanal dolgusu (gutta-perka)", "yüksek radyoopak", "kök kanalını uca kadar izler", "ince, düzenli şerit", "kanal boyutunda", "Kanal anatomisini ucuza kadar izler; FILLING'ten yerleşimle ayrılır.", "KOK", "KUCUK"),
        _g("Post destekli kanal tedavisi", "yüksek radyoopak", "koronal kanal üçlüsünde daha geniş", "koronalda geniş dense segment + apikal ince şerit", "kanal boyutunda", "Koronal geniş segment ENDO_POST kıyası yapılır.", "KOK", "ORTA"),
        _g("Çoklu kök kanal dolgusu", "yüksek radyoopak", "aynı dişte birden çok kök kanalı", "aynı kron kökünde paralel şeritler", "çoklu kanal boyutu", "Multi-köklü dişte birden fazla dolgulu kanal.", "KOK", "ORTA"),
    ),
    "ENDO_POST": (
        _g("Post-core gövdesi", "yüksek radyoopak", "kökün koronal yarısı içinde", "geniş, silindirik dense gövde", "kök genişliğinde dar segment", "ROOT_CANAL_TREATED + CROWN ile birlikte; apikale uzanmaz.", "KOK", "ORTA"),
        _g("Çift post", "yüksek radyoopak", "multi-köklü dişte iki kökte", "paralel iki dense gövde", "iki dar segment", "Aynı dişte iki kök içinde post gövdeleri.", "KOK", "ORTA"),
    ),
    "UNDERFILLED_ROOT_CANAL": (
        _g("Kısa kanal dolgusu", "yüksek radyoopak", "kanalda, uca ulaşmayan şerit", "şerit ucu ile apikal arası boş kanal", "kanal boyutunda", "Dolgu ucu ile radyografik apikal arasında boşluk kalır.", "KOK", "KUCUK"),
        _g("Homojen olmayan kısa dolgu", "radyoopak, boşluklu", "kanalda kesintili şerit", "segment segment dolgu", "kanal boyutunda", "Dolgu gövdesinde boşluklar; apikale kısa kalır.", "KOK", "KUCUK"),
    ),
    "OVERFILLED_ROOT_CANAL": (
        _g("Apikali aşan dolgu", "yüksek radyoopak", "apikal dışına taşan şerit", "uçtan dışarı doğru taşma", "küçük taşma segmenti", "Dolgu apikal foramen dışında görülür; çevresinde radyolüsent alan kontrol edilir.", "APIKAL", "KUCUK"),
        _g("Çoklu kökte taşma", "yüksek radyoopak", "birden çok kök ucunda taşma", "apikal dışı paralel taşmalar", "orta", "Multi-köklü dişte birden fazla kökte taşma; periapikal reaksiyon kontrol edilir.", "APIKAL", "ORTA"),
    ),
    "BROKEN_ENDO_INSTRUMENT": (
        _g("Kırık alet fragmanı", "yüksek radyoopak", "kanal içinde izole kısa segment", "keskin uçlu kısa çizgi", "çok küçük", "Kanal hattı içinde kopuk, kısa segment; kanal dolgusundan kopukluğuyla ayrılır.", "KOK", "KUCUK"),
        _g("Kanal dolgusu içinde kırık segment", "yüksek radyoopak", "dolgulu kanal içinde", "dolgu şeridinde kesinti + yoğun öbek", "çok küçük", "Dolgu hat bölgesinde daha yoğun kopuk parça.", "KOK", "KUCUK"),
    ),
    "APICAL_SURGERY": (
        _g("Retrograd dolgu / rezeksiyon paterni", "yüksek radyoopak", "kök ucunda kesilmiş apikal + retrograd dolgu", "apikal kesim hattı + küçük dolgu öbeği", "küçük", "ROOT_CANAL_TREATED ile birlikte; apikal 1/3 kesik görünüm.", "APIKAL", "KUCUK"),
        _g("Yalnız rezeksiyon paterni", "mikst", "apikal 1/3 kesik", "kök ucu düz kesilmiş, retro dolgu belirsiz", "küçük", "Apikal kesim hattı var; dolgu materyali görünmeyebilir.", "APIKAL", "KUCUK"),
    ),
    "CARIES": (
        _g("İnterproksimal çürük", "radyolüsent", "kontak noktası altında uçkuşağı", "ters üçgen, dıştan içe", "küçük", "Embrasure altında üçgen radyolüsent; dolgu kenarı yok.", "KRON", "KUCUK"),
        _g("Oklüzal çürük", "radyolüsent", "kron oklüzal/servikal çukur bölgesi", "yuvarlak veya yumuşak kenarlı", "küçük", "Oklüzal dentin içinde soluk alan; oklüzal dolgu yoksa.", "KRON", "KUCUK"),
        _g("Servikal/servikte çürük", "radyolüsent", "kron servikal üçlüsü", "kafes görünümünde soluk bant", "küçük", "Servikal bölgede; CALCULUS'un radyoopak spuruyla karşıt.", "KRON", "KUCUK"),
        _g("Kök yüzeyi çürüğü", "radyolüsent", "kök yüzeyi, kret altında", "servikal altında soluk saçak", "küçük", "Kron değil kök bölgesinde; CALCULUS ile aynı bölge, dansite karşıt.", "KOK", "KUCUK"),
    ),
    "DEEP_CARIES": (
        _g("Pulpaya uzanan derin çürük", "radyolüsent", "uçkuşağından pulpa boynuzuna", "üçgen, ucu pulpaya yönelik", "orta-büyük", "CARIES'ten pulpaya yakınlıkla ayrılır; pulpa boynuzu teması.", "KRON", "ORTA"),
        _g("Geniş dentin tutulumu", "radyolüsent", "kron dentininde geniş alan", "dış konturu aşan geniş soluk alan", "büyük", "Kron içinde geniş alan; restorasyon yoksa.", "KRON", "BUYUK"),
    ),
    "RECURRENT_CARIES": (
        _g("Dolgu kenarı sekonder çürük", "radyolüsent", "mevcut dolgu kenarı boyunca", "kenar boyunca ince soluk bant", "küçük", "FILLING/CROWN bbox'ı ile bitişik; kenar aydınlanması.", "KRON", "KUCUK"),
        _g("Kron altı sekonder çürük", "radyolüsent", "kron-hazırlık sınırı altında", "kron kenarı altında soluk alan", "küçük-orta", "CROWN ile bitişik; kron altı bölgede.", "KRON", "ORTA"),
    ),
    "PERIAPICAL_RADIOLUCENCY": (
        _g("Apikal granülom paterni", "radyolüsent", "kök ucu çevresi", "sınırları orta netlikte yuvarlak", "küçük (≈<1 cm)", "Lamina dura kaybı eşlik eder; kök ucu merkezli.", "APIKAL", "KUCUK"),
        _g("Apikal kist paterni", "radyolüsent", "kök ucu çevresi", "iyice sınırlı, kortikalize kenar", "orta-büyük", "Geniş, kortikalize kontur; komşu köklere baskı gölgesi.", "APIKAL", "BUYUK"),
        _g("Apikal apseler paterni", "radyolüsent", "kök ucu çevresi", "belirsiz, buğulu sınırlar", "değişken", "Sınır belirsiz; kondanse çevre bandı olabilir.", "APIKAL", "ORTA"),
    ),
    "PERIAPICAL_RADIOPACITY": (
        _g("Kondanse kemik odaklı apikal opasite", "radyoopak", "kök ucu çevresi kemik", "soluk-dense, sınırı yumuşak", "orta", "Kök ucu çevresinde homojen yoğun artış; trabekül paterni kaybolur.", "APIKAL", "ORTA"),
        _g("Retrograd dolgu opasitesi", "yüksek radyoopak", "kök ucu içinde/ucunda", "küçük keskin dolgu öbeği", "küçük", "APICAL_SURGERY ile birlikte; metalik dansite.", "APIKAL", "KUCUK"),
    ),
    "WIDENED_PDL": (
        _g("Apikal PDL genişlemesi", "ince radyolüsent bant", "kök yüzeyi boyunca lamina dura içi", "paralel çift bant görünümü", "ince bant", "Kök konturu boyunca simetrik genişleme; TR türü travmada sık.", "KOK", "KUCUK"),
        _g("Lokalize apikal üçlüde genişleme", "ince radyolüsent", "yalnız apikal üçlüsü", "apikalde genişleyen bant", "çok ince", "Yalnız kök ucunda bant genişler; orta kök normal.", "APIKAL", "KUCUK"),
    ),
    "LOSS_OF_LAMINA_DURA": (
        _g("Apikal lamina dura kaybı", "radyolüsent bant kaybı", "kök ucu çevresi radyoopak çizgisi kesilir", "kopuk/eksik beyaz çizgi", "ince", "Radyoopak lamina dura hattı apikalde kopuk.", "APIKAL", "KUCUK"),
        _g("Geniş lamina dura kaybı", "bant kaybı", "kök boyunca", "uzun segmentte kopukluk", "orta", "Kök yüzeyinin uzun bölümünde hattın kaybı.", "KOK", "ORTA"),
    ),
    "CONDENSING_OSTEITIS_PATTERN": (
        _g("Apikal kondanse paterni", "radyoopak, diffüz", "kök ucu çevresi trabekül", "artmış dansite, trabeküller kalınlaşmış", "orta", "PERIAPICAL_RADIOLUCENCY kaynak alanıyla birlikte; sınırsız geçiş.", "APIKAL", "ORTA"),
        _g("Geniş kondanse alan", "radyoopak, diffüz", "interdental septum dahil geniş", "birden çok kökü kapsayan yoğunluk", "büyük", "Komşu dişler arasında uzanır; sınırlar geçişli.", "DIS_DISI", "BUYUK"),
    ),
    "EXTERNAL_ROOT_RESORPTION": (
        _g("Kök yüzeyi çentik rezorpsiyonu", "radyolüsent çentik", "kök dış yüzeyi", "kök konturunda girinti", "küçük", "Kök dış konturunda lokal girinti; kanal hattı korunur.", "KOK", "KUCUK"),
        _g("Apikal kısalma rezorpsiyonu", "radyolüsent", "kök ucu", "apikal kesilmiş/kısalara", "küçük", "Kök ucu düzleşmiş; ortodontik öykü ile ilişkili olabilir.", "APIKAL", "KUCUK"),
    ),
    "INTERNAL_ROOT_RESORPTION": (
        _g("Kanal içinde genişleme", "radyolüsent", "kanal hattı içinde", "kanal konturunun simetrik genişlemesi", "küçük-orta", "Kanal lümeni balon gibi genişler; dış kontur korunur.", "KOK", "KUCUK"),
        _g("Koronal kanal genişlemesi", "radyolüsent", "kanal koronal üçlüsü", "koronalde odaklı genişleme", "küçük", "Genişleme koronalde odaklı; apikale doğru normale döner.", "KOK", "KUCUK"),
    ),
    "ROOT_DILACERATION": (
        _g("Kök eksen sapması", "diş dansiteli", "kök orta/uygulama üçlüsü", "kök ekseninde belirgin kıvrım", "kök boyutunda", "Kök merkez hattı belirgin açı ile sapar; çekim/başvuru komplikasyon öyküsü uyumlu.", "KOK", "ORTA"),
        _g("Apikal dilaserasyon", "diş dansiteli", "yalnız apikal üçlüsü", "kök ucunda kanca benzeri kıvrım", "küçük", "Sapma yalnız apikal üçlüsünde; kanal dolgusu takibinde önemli.", "APIKAL", "KUCUK"),
    ),
    "TOOTH_FRACTURE": (
        _g("Kron kırığı hattı", "radyolüsent ince hat", "kron bölgesi", "keskin ince çizgi", "küçük", "Kron içinde lineer hat; dolgu hatlarından rastgele yönüyle ayrılır.", "KRON", "KUCUK"),
        _g("Kron parça kaybı", "mikst", "kron oklüzal-proksimal", "kron formu eksik/kesik", "küçük-orta", "Kron konturunda kayıp parça; keskin yeni kenar.", "KRON", "ORTA"),
    ),
    "ROOT_FRACTURE": (
        _g("Yatay kök kırığı", "radyolüsent hat", "kök ortasında transvers hat", "kök enine keskin hat", "ince hat", "Kök içinde enine hat; fragman ayrılma boşluğu olabilir.", "KOK", "KUCUK"),
        _g("Eğik kök kırığı", "radyolüsent hat", "kök içinde oblik hat", "oblik çizgi", "ince hat", "Oblik yön; kron kırığı hattı kökde değildir.", "KOK", "KUCUK"),
    ),
    "JAW_RADIOLUCENT_LESION": (
        _g("İyi sınırlı radyolüsent lezyon", "radyolüsent", "ark dışı veya ark içi çene bölgesi", "kortikalize, net sınır", "birden çok diş boyutu", "Diş arkı dışında büyük alan; sklerotik kenar bantı.", "DIS_DISI", "BUYUK"),
        _g("Belirsiz sınırlı radyolüsent alan", "radyolüsent", "çene gövdesi/ramus", "geçişli, buğulu sınır", "büyük", "Sınır belirsiz; agresif patern kıyası gerekir.", "DIS_DISI", "BUYUK"),
    ),
    "JAW_RADIOPAQUE_LESION": (
        _g("Fokal radyoopak çene lezyonu", "radyoopak", "çene gövdesi", "sınırlı dense alan", "orta-büyük", "Diş/restorasyon dışı dense alan; kompakt kütle.", "DIS_DISI", "BUYUK"),
        _g("Benzer kondense kemik alanı", "radyoopak, diffüz", "alveol/çene gövdesi", "trabekül kalınlaşması", "orta", "Trabeküller korunur; odontojenik kütle değil.", "DIS_DISI", "ORTA"),
    ),
    "MIXED_DENSITY_JAW_LESION": (
        _g("Mikst dansiteli lezyon", "mikst", "çene bölgesi", "radyolüsent zeminde radyoopak adacıklar", "büyük", "Tek lezyon içinde iki dansite; odontojenik mikst lezyon paterni.", "DIS_DISI", "BUYUK"),
    ),
    "HORIZONTAL_BONE_LOSS": (
        _g("Genel horizontal kret kaybı", "radyolüsent (kret hizası düşük)", "birden çok dişte alveoler kret", "kret düzeyi apikal yönde düz ve eşit", "bölgesel", "Komşu dişlerde benzer kret düzeyi; CEJ-kret mesafesi artmış.", "KOK", "ORTA"),
        _g("İleri horizontal kayıp", "radyolüsent", "ark boyunca geniş", "kret düzeyi kök orta üçlüsünde", "geniş", "Köklerin uzun kısmı destekten yoksun; diş hareketliliği öyküsü.", "KOK", "BUYUK"),
    ),
    "VERTICAL_BONE_LOSS": (
        _g("Angular (dikey) defekt", "radyolüsent, V şekilli", "tek diş komşuluğu interdental", "kök paralel V/U defekt", "lokal", "Tek bölgede kök boyunca derin defekt; horizontal kayıptan lokalliğiyle ayrılır.", "KOK", "ORTA"),
        _g("Derin intraosseöz defekt", "radyolüsent", "interdental, kök orta üçlüsüne kadar", "kemik duvarları belirgin V/U", "lokal-derin", "Defekt dibi kök orta üçlüsüne ulaşır; furkasyon kontrolü yapılır.", "KOK", "ORTA"),
    ),
    "FURCATION_BONE_LOSS": (
        _g("Furkasyon tutulumu", "radyolüsent", "molar kök ayrım (furka) bölgesi", "kökler arasında koyulaşma", "küçük", "Multi-köklü dişte kök ayrımında dansite düşüşü.", "KOK", "KUCUK"),
        _g("İleri furkasyon tutulumu", "radyolüsent", "furka bölgesi, kökler boyunca", "geniş koyulaşma, kökler ayrık görünür", "orta", "Tutulum kökler boyunca uzanır; sağlam kemik septumu kalır.", "KOK", "ORTA"),
    ),
    "CALCULUS": (
        _g("Servikal radyoopak spur", "radyoopak", "kron servikal/kök boynu bölgesi", "küçük çıkıntı/spur", "çok küçük", "Diş yüzeyine yapışık küçük radyoopak çıkıntı; CARIES'ten dansiteyle karşıt.", "KRON", "KUCUK"),
        _g("İnterproksimal diş taşı", "radyoopak", "kontak bölgeleri", "küçük üçgen çıkıntılar", "çok küçük", "Kontak noktalarında yerleşik küçük opasite", "KRON", "KUCUK"),
    ),
    "PERI_IMPLANT_BONE_LOSS": (
        _g("İmplant boyun bölgesi kaybı", "radyolüsent", "implant gövdesinin boyun (koronal) çevresi", "gövde çevresinde krater/bant", "küçük", "IMPLANT ile aynı dişte; gövde-kemik sınırında aydınlanma.", "KOK", "KUCUK"),
        _g("Halka şekilli peri-implant kayıp", "radyolüsent", "implant gövdesi çevresi boyunca", "gövdeyi saran aydınlanma halkası", "orta", "Kayıp gövdenin uzun bölümünü sarar; peri-implantitis şüphe paterni.", "KOK", "ORTA"),
    ),
    "MAXILLARY_SINUS_MUCOSAL_THICKENING": (
        _g("Sinüs tabanında mukozal bant", "radyoopak bant", "maksiller sinüs tabanı boyunca", "tabana paralel homojen bant", "bant", "Sinüs zemini boyunca uzanan yumuşak doku dansitesi.", "ANATOMI", "DEGISKEN"),
        _g("Pan-sinüzal mukozal kalınlaşma", "radyoopak", "sinüs periferi", "sinüs duvarını saran kalın bant", "geniş", "Sinüs lümeni çevresel daralır.", "ANATOMI", "BUYUK"),
    ),
    "MAXILLARY_SINUS_OPACIFICATION": (
        _g("Sinüs total/parsiyel opasifikasyon", "radyoopak, homojen", "maksiller sinüs lümeni", "lümen dansitesi artmış", "sinüs boyutu", "Sinüs boşluğunun havalanması kaybolur.", "ANATOMI", "BUYUK"),
    ),
    "MANDIBULAR_CANAL_PROXIMITY": (
        _g("Kanal kortikali komşuluğu", "radyoopak kanal çizgisi + yakınlık", "mandibula gövdesinde kanal hattı", "çift radyoopak kortikal hat", "kanal hattı", "Diş kökü/implant gövdesi kanal üst çizgisine yakın.", "ANATOMI", "DEGISKEN"),
        _g("Kanal kesilmesi/temas paterni", "radyoopak hat + temas", "kanal üst kortikali", "üst kortikal hat kök tarafından kesilmiş", "kanal hattı", "Kanal üst çizgisi kök/implant gölgesi içinde kaybolur; cerrahi plan notu.", "ANATOMI", "DEGISKEN"),
    ),
    "CONDYLAR_FLATTENING": (
        _g("Kondil üst yüzeyi düzleşmesi", "kemik dansiteli", "mandibula kondil üst konturu", "üst konturda düzleşme", "kondil bölgesi", "Sağlıklı konveks üst kontur kaybolur.", "ANATOMI", "DEGISKEN"),
        _g("Bilateral kondil düzleşmesi", "kemik dansiteli", "her iki kondil üst konturu", "karşılıklı düzleşme", "kondil bölgesi", "Sağ-sol simetrik düzleşme; fonksiyonel yük paterni öyküsü.", "ANATOMI", "DEGISKEN"),
    ),
    "CONDYLAR_EROSION": (
        _g("Kondil kontur erozyonu", "mikst", "kondil üst/ön konturu", "düzensiz, erimiş kontur", "küçük odaklar", "Konturda girintiler ve düzensizlik.", "ANATOMI", "DEGISKEN"),
        _g("Geniş kondil erozyonu", "mikst", "kondil üst konturunda geniş", "kontur kaybı + kemikleşme karışımı", "orta", "Erozyon alanı kondil üst yüzeyinin büyük bölümünü alır.", "ANATOMI", "DEGISKEN"),
    ),
    "CONDYLAR_ASYMMETRY": (
        _g("Sağ-sol kondil boyut farkı", "kemik dansiteli", "iki kondil karşılaştırması", "asimetrik boyut/alan", "kondil bölgesi", "Karşılıklı kondil yükseklik/alan farkı.", "ANATOMI", "DEGISKEN"),
        _g("Kondil yükseklik farkı", "kemik dansiteli", "kondil başları", "bir kondil belirgin kısa/uzun", "kondil bölgesi", "Yükseklik farkı alan farkından baskın; asimetri ölçümü ile uyumlu.", "ANATOMI", "DEGISKEN"),
    ),
    "ORTHODONTIC_APPLIANCE": (
        _g("Braket + tel dizisi", "yüksek radyoopak", "ark boyunca diş yüzeyleri", "düzenli küçük kareler + tel hattı", "ark segmenti", "Düzenli dizilim; diş yapısından ayrı yapay patern.", "KRON", "BUYUK"),
        _g("Retainer/bant elemanları", "yüksek radyoopak", "lingual/oklüzal yüzeyler", "hat veya bant paterni", "küçük-orta", "Tel retainer lingual hatta; bantlar molarlarda.", "KRON", "ORTA"),
    ),
}

# 48 bulgunun beklenen bölge kümesi (diş kutusuna göre). ANATOMI: diş kutusu
# dışı yapı. Beklenti; görünüm varyantlarının yerleşim tarifiyle tutarlıdır.
BOLGE_BEKLENTISI: dict[str, frozenset[str]] = {
    "MISSING_TOOTH": frozenset({"KOK", "DIS_DISI"}),
    "SUPERNUMERARY_TOOTH": frozenset({"KRON", "KOK", "DIS_DISI"}),
    "RETAINED_PRIMARY_TOOTH": frozenset({"KRON", "KOK"}),
    "UNERUPTED_TOOTH": frozenset({"KOK", "DIS_DISI"}),
    "IMPACTED_TOOTH": frozenset({"KOK", "DIS_DISI"}),
    "IMPACTED_THIRD_MOLAR": frozenset({"KOK", "DIS_DISI"}),
    "RESIDUAL_ROOT": frozenset({"KOK"}),
    "FILLING": frozenset({"KRON"}),
    "CROWN": frozenset({"KRON"}),
    "INLAY_ONLAY": frozenset({"KRON"}),
    "BRIDGE": frozenset({"KRON", "KOK", "DIS_DISI"}),
    "PONTIC": frozenset({"KRON", "DIS_DISI"}),
    "IMPLANT": frozenset({"KOK"}),
    "IMPLANT_SUPPORTED_CROWN": frozenset({"KRON", "KOK"}),
    "ROOT_CANAL_TREATED": frozenset({"KOK"}),
    "ENDO_POST": frozenset({"KOK"}),
    "UNDERFILLED_ROOT_CANAL": frozenset({"KOK"}),
    "OVERFILLED_ROOT_CANAL": frozenset({"KOK", "APIKAL", "DIS_DISI"}),
    "BROKEN_ENDO_INSTRUMENT": frozenset({"KOK"}),
    "APICAL_SURGERY": frozenset({"APIKAL", "KOK"}),
    "CARIES": frozenset({"KRON"}),
    "DEEP_CARIES": frozenset({"KRON"}),
    "RECURRENT_CARIES": frozenset({"KRON"}),
    "PERIAPICAL_RADIOLUCENCY": frozenset({"APIKAL"}),
    "PERIAPICAL_RADIOPACITY": frozenset({"APIKAL"}),
    "WIDENED_PDL": frozenset({"KOK", "APIKAL"}),
    "LOSS_OF_LAMINA_DURA": frozenset({"KOK", "APIKAL"}),
    "CONDENSING_OSTEITIS_PATTERN": frozenset({"APIKAL", "KOK"}),
    "EXTERNAL_ROOT_RESORPTION": frozenset({"KOK"}),
    "INTERNAL_ROOT_RESORPTION": frozenset({"KOK"}),
    "ROOT_DILACERATION": frozenset({"KOK"}),
    "TOOTH_FRACTURE": frozenset({"KRON"}),
    "ROOT_FRACTURE": frozenset({"KOK"}),
    "JAW_RADIOLUCENT_LESION": frozenset({"DIS_DISI", "ANATOMI"}),
    "JAW_RADIOPAQUE_LESION": frozenset({"DIS_DISI", "ANATOMI"}),
    "MIXED_DENSITY_JAW_LESION": frozenset({"DIS_DISI", "ANATOMI"}),
    "HORIZONTAL_BONE_LOSS": frozenset({"KOK", "DIS_DISI"}),
    "VERTICAL_BONE_LOSS": frozenset({"KOK", "DIS_DISI"}),
    "FURCATION_BONE_LOSS": frozenset({"KOK"}),
    "CALCULUS": frozenset({"KRON", "KOK"}),
    "PERI_IMPLANT_BONE_LOSS": frozenset({"KOK", "KRON"}),
    "MAXILLARY_SINUS_MUCOSAL_THICKENING": frozenset({"ANATOMI"}),
    "MAXILLARY_SINUS_OPACIFICATION": frozenset({"ANATOMI"}),
    "MANDIBULAR_CANAL_PROXIMITY": frozenset({"ANATOMI", "KOK"}),
    "CONDYLAR_FLATTENING": frozenset({"ANATOMI"}),
    "CONDYLAR_EROSION": frozenset({"ANATOMI"}),
    "CONDYLAR_ASYMMETRY": frozenset({"ANATOMI"}),
    "ORTHODONTIC_APPLIANCE": frozenset({"KRON", "KOK", "DIS_DISI", "ANATOMI"}),
}

assert set(GORUNUMLER) == set(FINDING_CATALOG), "Görünüm kütüphanesi 48/48 bulguyu kapsamalıdır"
assert set(BOLGE_BEKLENTISI) == set(FINDING_CATALOG)
for _kod, _varyantlar in GORUNUMLER.items():
    assert len(_varyantlar) >= 1, _kod
    for _v in _varyantlar:
        assert _v.bolge in VALID_BOLGE and _v.boyut_sinif in VALID_BOYUT, _kod
        assert _v.ad and _v.dansite and _v.yerlesim and _v.kontur and _v.tipik_boyut and _v.ayirt_edici_tr, _kod
for _kod, _beklenti in BOLGE_BEKLENTISI.items():
    assert _beklenti <= frozenset(VALID_BOLGE), _kod


def _merkez(bbox) -> tuple[float, float] | None:
    if not bbox or len(bbox) != 4:
        return None
    try:
        x1, y1, x2, y2 = (float(v) for v in bbox)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
        return None
    if x2 <= x1 or y2 <= y1:
        return None
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def _icinde(m: tuple[float, float], bbox) -> bool:
    if not bbox or len(bbox) != 4:
        return False
    x1, y1, x2, y2 = (float(v) for v in bbox)
    return x1 <= m[0] <= x2 and y1 <= m[1] <= y2


def gozlenen_bolge(bulgu: dict, dis: dict | None) -> str | None:
    """Adayın diş kutusuna göre bölgesi: KRON | KOK | APIKAL | DIS_DISI | ANATOMI.

    Diş bağlamı yoksa (dis=None) bölge TAHMİN EDİLMEZ; None döner ve kıyasta
    `eksik_ozellikler` içinde raporlanır. ANATOMI yalnızca diş bağlamı var ama
    kayıt hiçbir dişe atanmamışsa (fdi'siz) döner.
    """
    m = _merkez(bulgu.get("bbox"))
    if m is None or dis is None:
        return None
    if _icinde(m, dis.get("bbox")):
        if _icinde(m, tooth_crown_bbox(dis)):
            return "KRON"
        if _icinde(m, apical_bbox(dis)):
            return "APIKAL"
        if _icinde(m, tooth_root_bbox(dis)):
            return "KOK"
        return "KOK"
    return "DIS_DISI" if dis.get("fdi") is not None else "ANATOMI"


def _boyut_sinifi(bulgu: dict, dis: dict | None) -> str | None:
    if dis is None:
        return None
    bb = bulgu.get("bbox") or []
    tb = dis.get("bbox") or []
    if len(bb) != 4 or len(tb) != 4:
        return None
    try:
        b_alan = max(0.0, float(bb[2]) - float(bb[0])) * max(0.0, float(bb[3]) - float(bb[1]))
        t_alan = max(1.0, (float(tb[2]) - float(tb[0])) * (float(tb[3]) - float(tb[1])))
    except (TypeError, ValueError):
        return None
    oran = b_alan / t_alan
    if oran < 0.12:
        return "KUCUK"
    if oran < 0.45:
        return "ORTA"
    return "BUYUK"


def gorunum_kiyasi(bulgu: dict, dis: dict | None = None) -> dict:
    """Aday kaydın ölçülebilir özelliklerini görünüm varyantlarıyla kıyaslar.

    - Ölçülemeyen özellikler tahmin edilmez; `eksik_ozellikler` içinde döner.
    - `uyum_skoru` [0,1]; yalnızca mevcut özelliklerden hesaplanır.
    - Kod bulunamazsa ValueError (fail-closed).
    """
    kod = str(bulgu.get("finding_code") or "").upper()
    if kod not in GORUNUMLER:
        raise ValueError(f"Katalog dışı bulgu kodu: {kod}")
    varyantlar = GORUNUMLER[kod]
    beklenti = BOLGE_BEKLENTISI[kod]

    bolge = gozlenen_bolge(bulgu, dis)
    boyut = _boyut_sinifi(bulgu, dis)
    eksik = []
    if bolge is None:
        eksik.append("bolge")
    if boyut is None:
        eksik.append("boyut")

    def _ozellik_skoru(v: GorunumSekli) -> tuple[float, int]:
        puanlar = 0.0
        sayi = 0
        if bolge is not None:
            sayi += 1
            if bolge in beklenti:
                puanlar += 1.0
        if boyut is not None:
            sayi += 1
            if v.boyut_sinif == "DEGISKEN" or v.boyut_sinif == boyut:
                puanlar += 1.0
        return (puanlar, sayi)

    en_iyi_i = 0
    en_iyi_skor = -1.0
    for i, v in enumerate(varyantlar):
        puanlar, sayi = _ozellik_skoru(v)
        skor_i = puanlar / sayi if sayi else 0.5
        # Aynı skorda ilk varyant kalır (deterministik).
        if skor_i > en_iyi_skor:
            en_iyi_i = i
            en_iyi_skor = skor_i
    skor = en_iyi_skor
    secili = varyantlar[en_iyi_i]
    return {
        "finding_code": kod,
        "gorunum_sayisi": len(varyantlar),
        "degerlendirilen_ozellikler": {
            "bolge": bolge,
            "bolge_beklentisi": sorted(beklenti),
            "boyut": boyut,
        },
        "eksik_ozellikler": eksik,
        "en_uygun_gorunum": secili.ad,
        "gorunum": {
            "ad": secili.ad,
            "dansite": secili.dansite,
            "yerlesim": secili.yerlesim,
            "kontur": secili.kontur,
            "tipik_boyut": secili.tipik_boyut,
            "ayirt_edici": secili.ayirt_edici_tr,
        },
        "uyum_skoru": round(skor, 4),
        "not": "Bilgi önceli kıyas; doğrulama sonucu veya klinik iddia değildir.",
    }
