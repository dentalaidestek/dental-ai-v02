"""GÖRSEL BULGU BİLGİ TABANI — 48 bulgunun ince ayrıntılı radyografik özellikleri
ve görünüm şekli (varyant) kütüphanesi. (v1)

Kullanıcı ihtiyacı: "bulguları en ince ayrıntısına kadar bilen görsel analiz,
her bulgunun olabildiğince fazla görünüm şekli ve örnekle kıyaslama."

Kurallar:
- Bu modül SADECE bilgidir: hiçbir tespit yapmaz, güven skoru üretmez.
- Her bulgu kodu FINDING_CATALOG içindeki bir koda karşılık gelir; her koda
  en az 2 varyant tanımlanır, görsel olarak zengin kodlara 4-8 varyant verilir.
- Sayısal prior'lar literatürden gelir; literatürsüz klinik ilişkiler
  nitel ("yaygın") olarak işaretlenir, uydurma yüzde kullanılmaz.
- profile alanları eşleşme için sayısal özellik aralıklarıdır:
  (alt, üst) kapalı aralık; "density" metinseldir; olmayan anahtar test edilmez.

Referanslar (sayısal dayanaklar):
- Pak JG et al. 2012: 28.881 kanal tedavili dişin %36'sında apikal radyolüsenlik.
- Özbaş H et al. 2011: kanal tedavili dişlerin %37.99'unda periapikal lezyon.
- Ali AH et al. 2022: panoramik %17.6 / periapikal %35.3 / CBCT %63.3.
- Hamad SA et al. 2024 + Eren İ 2025: gömülü 3. moların komşusu 2. molarda
  eksternal kök rezorpsiyonu ~%20-47.7 (modalya/örneğe göre).
- Enabulele JE 2017: gömülü 3. molar komşusu 2. molarda %44.7 çürük/servikal rezorpsiyon.
- ddmfr.org (Radicular cyst): iyi sınırlı radyolüsenlik, çoğunlukla sklerotik
  (kortikasyonlu) kenar; en büyük boyut genelde 1.5-2 cm, nadiren 5 cm'e kadar.
"""
from __future__ import annotations

LIBRARY_VERSION = "visual_variants_v1"

FEATURE_KEYS = (
    "density", "dark_fraction", "bright_fraction", "contrast",
    "border_contrast", "circularity", "linearity", "size_ratio",
    "edge_sharpness", "texture_entropy",
)

VARIANT_LIBRARY: dict[str, dict] = {}


def _v(variant_id, name_tr, summary_tr, profile, lookalikes_tr=None, exemplars_tr=None):
    entry = {
        "variant_id": variant_id,
        "name_tr": name_tr,
        "summary_tr": summary_tr,
        "profile": profile,
    }
    if lookalikes_tr:
        entry["lookalikes_tr"] = lookalikes_tr
    if exemplars_tr:
        entry["exemplars_tr"] = exemplars_tr
    return entry


# ============================================================================
# MOTOR 1 — TOOTH / FDI
# ============================================================================
VARIANT_LIBRARY.update({
    "MISSING_TOOTH": {
        "definition_tr": "Ark üzerinde beklenen daimi dişin bulunmaması.",
        "features_tr": [
            "Diş kartelasında ilgili FDI pozisyonunda kapanan boşluk",
            "Uzun süreli kayıpta kret rezorpsiyonu ve komşu dişlerde deviasyon/tilting",
        ],
        "variants": [
            _v("MISSING-EXTRACTED", "Çekilmiş diş boşluğu", "Diş yok; kret düzeyi komşu dişlere göre aşağıda, segment açık.", {}),
            _v("MISSING-ATROPHIC", "Kret atrofisi ile uzun süreli kayıp", "Kret kenarına inen kemik seviyesi ve kalkan interdental septa kaybı.", {"dark_fraction": (0.55, 1.0)}),
            _v("MISSING-DEVIA", "Komşu deviasyonlu kayıp", "Komşu diş boşluğa doğru yatmış; kontakt ilişkisi bozulmuş.", {}),
        ],
    },
    "SUPERNUMERARY_TOOTH": {
        "definition_tr": "Normal seri dışında ek diş.",
        "features_tr": ["Ark dışında veya seri içinde fazladan diş formu", "Çoğunlukla maksilla ön bölgede (mesiodens)"],
        "variants": [
            _v("SUPERN-MESIODENS", "Mesiodens (koni şekilli)", "İki santral arasında koni formunda küçük radyoopak diş.", {"circularity": (0.55, 0.95)}),
            _v("SUPERN-DISTOMOLAR", "Distomolar", "Üst 3. moların distalinde ek molar formu.", {}),
            _v("SUPERN-NORMALFORM", "Normal formda ek diş", "Seride fazladan, morfolojisi normal dişe benzeyen element.", {}),
        ],
    },
    "RETAINED_PRIMARY_TOOTH": {
        "definition_tr": "Sürme yaşını geçmiş persistan süt dişi.",
        "features_tr": ["Küçük koron, ince kökler", "Daimi süksesör altta/üstte gömülü olabilir"],
        "variants": [
            _v("RETAINED-RESORB", "Kökü resorbe persistan süt dişi", "Kökte kısalma/düzensizlik; altında gömülü premolar.", {}),
            _v("RETAINED-INTACT", "Kökleri sağlam persistan süt dişi", "Kökler uzun ama ince ve seyrek; koron küçük.", {}),
            _v("RETAINED-ANOMAL", "Süksesörsüz persistan süt dişi", "Altta gömülü daimi diş yok; diş fonksiyonda kalıyor.", {}),
        ],
    },
    "UNERUPTED_TOOTH": {
        "definition_tr": "Kret altında kalan, sürmemiş daimi diş.",
        "features_tr": ["Tam formda, folikül boşluğu ince radyolüsen halka", "Kret üzerindeki kemik kapalı"],
        "variants": [
            _v("UNERUPTED-CLOSED", "Kapalı sürmemiş diş", "Kret altında tam diş formu; folikül ince radyolüsen şerit.", {}),
            _v("UNERUPTED-LATE", "Geç sürme şüphesi", "Kontralateral eşle karşılaştırmada aşamada gecikme.", {}),
            _v("UNERUPTED-ECTOPIC", "Ektopik konumlu sürmemiş diş", "Beklenen ark hattından uzakta (kanin palatinal vb.).", {}),
        ],
    },
    "IMPACTED_TOOTH": {
        "definition_tr": "Sürme yolu kapanmış, gömülü diş.",
        "features_tr": ["Diş formu tam, sürme eksik", "Folikül genişlemesi komşu köke baskı yapabilir"],
        "variants": [
            _v("IMPACT-VERTICAL", "Vertikal gömülü", "Diş uzun ekseni ark ekseniyle paralel, kret altında kapalı.", {}),
            _v("IMPACT-MESIOANG", "Mesioaçı gömülü", "Diş mesial yönüne yatık; koron komşu köke temas edebilir.", {}),
            _v("IMPACT-HORIZONTAL", "Horizontal gömülü", "Diş 90° yatık; koron komşu kökün radixine bakan.", {"linearity": (0.30, 1.0)}),
            _v("IMPACT-DEEP", "Derin gömülü", "Kretten uzak, derin konum; folikül geniş.", {}),
        ],
    },
    "IMPACTED_THIRD_MOLAR": {
        "definition_tr": "Gömülü 20 yaş dişi (3. molar).",
        "features_tr": ["Arktaki en distal element, sürme kapalı", "Komşu 2. molarda ERR veya distal çürük riski literatürde yüksek"],
        "variants": [
            _v("M3-MESIOANG", "Mesioaçı gömülü 3. molar", "En sık tip; koron 2. moların servikaline yönelik.", {}),
            _v("M3-DISTOANG", "Distoaçı gömülü 3. molar", "Koron distale yönelik; ramus sınırına yakın.", {}),
            _v("M3-HORIZONTAL", "Horizontal gömülü 3. molar", "Koron 2. molar radixine dik temas.", {}),
            _v("M3-DEEPB", "Derin gömülü (Pell-Gregory B/C)", "Kret hizası 2. moların altında; mandibular kanala yakınlık önemli.", {}),
        ],
    },
    "RESIDUAL_ROOT": {
        "definition_tr": "Kron kısmı olmayan izole kök kalıntısı.",
        "features_tr": ["Kron konturu yok; radix segmenti ark hattında kalıyor", "Çoğunlukla apikali kısa/resorbe"],
        "variants": [
            _v("RESROOT-SINGLE", "Tek izole kök fragmanı", "Kret hizasında tek radix; çevresinde kret rezorpsiyonu olabilir.", {"linearity": (0.10, 0.80)}),
            _v("RESROOT-MULTI", "Multipl kök fragmanları", "Aynı segmentte birden fazla kısa radyoopak radix parçası.", {}),
            _v("RESROOT-RESORBED", "Resorbe kısa kök kalıntısı", "Ucu düzensiz, kısal­mış; çevresinde radyolüsen hale olabilir.", {}),
        ],
    },
})

# ============================================================================
# MOTOR 2 — RESTORATIVE / ENDO
# ============================================================================
VARIANT_LIBRARY.update({
    "FILLING": {
        "definition_tr": "Koronal radyoopak restoratif dolgu.",
        "features_tr": [
            "Kron konturu içinde, kavite sınırlarına uyumlu radyoopak dolgu",
            "Dansite materyale göre değişir: amalgam > metal > kompozit > geçici dolgu",
        ],
        "variants": [
            _v("FILL-AMALGAM", "Amalgam dolgu", "Çok yoğun, homojen, keskin sınırlı radyoopak blok.", {"bright_fraction": (0.35, 1.0), "contrast": (0.25, 1.0)}),
            _v("FILL-COMPOSITE", "Kompozit dolgu", "Orta dansite, diş dokusuna kısmen karışan, daha az kontrastlı.", {"bright_fraction": (0.10, 0.55)}),
            _v("FILL-TEMP", "Geçici dolgu", "Düşük dansite, sınırları belirsiz; pulpa tedavisi arası görüntü.", {"bright_fraction": (0.02, 0.25)}),
            _v("FILL-MULTI", "Çok yüzeyli dolgu", "Oklüzal+proksimal yüzeyleri kapsayan geniş radyoopak alan.", {}),
        ],
    },
    "CROWN": {
        "definition_tr": "Koronal kapsayan restorasyon (kron).",
        "features_tr": ["Dişin tam koronunu saran sürekli radyoopak bant", "Kron altında core/post olabilir"],
        "variants": [
            _v("CROWN-METAL", "Tam metal kron", "Homojen, çok yoğun, keskin kron formu.", {"bright_fraction": (0.45, 1.0)}),
            _v("CROWN-METALCERAMIC", "Metal-seramik kron", "Porselen gri gövde + servislerde opak bant;", {"bright_fraction": (0.15, 0.70)}),
            _v("CROWN-CERAMIC", "Tam seramik / zirkonyum kron", "Orta dansite, diş dokusundan hafif yoğun, homojen.", {"bright_fraction": (0.10, 0.45)}),
            _v("CROWN-WITHCORE", "Kron + çekirdek (core) görünümü", "Kron altında post veya core materyalinin radyoopak gövdesi.", {}),
        ],
    },
    "INLAY_ONLAY": {
        "definition_tr": "Kısmi kapatan restorasyon.",
        "features_tr": ["Kavite sınırları içinde kalır; cusp'ı aşmaz (inlay) veya bir cusp'ı kapsar (onlay)"],
        "variants": [
            _v("INLAY-METAL", "Metal inlay", "İntrakoronal, sınırlı, keskin kenarlı radyoopak blok.", {"bright_fraction": (0.20, 0.80)}),
            _v("ONLAY-CUSP", "Cusp kapatılan onlay", "Bir veya iki cusp üstünü kapatan daha geniş radyoopak yüzey.", {}),
            _v("INLAY-CERAMIC", "Seramik inlay", "Orta dansite; kompozit dolgudan homojen görünüm.", {}),
        ],
    },
    "BRIDGE": {
        "definition_tr": "Çok üyeli sabit protez.",
        "features_tr": ["Ardışık üyeler sürekli radyoopak gövde", "Pontik üye dişsiz segmentte askıda"],
        "variants": [
            _v("BRIDGE-CONTINUOUS", "Sürekli köprü gövdesi", "3+ üye, homojen radyoopak şerit; abutment dişlerde kronlar.", {"linearity": (0.35, 1.0)}),
            _v("BRIDGE-CANTILEVER", "Konsol köprü", "Tek taraflı abutment; diğer uçta askıda pontik.", {}),
        ],
    },
    "PONTIC": {
        "definition_tr": "Köprü ara gövdesi (dişsiz boşluktaki protez üyesi).",
        "features_tr": ["Diş yokluğunda oklüzal düzeyde radyoopak gövde; kret ile arasında boşluk"],
        "variants": [
            _v("PONTIC-OCCL", "Oklüzal temaspontik", "Kretten ayrı, oklüzal düzeye oturan radyoopak gövde.", {}),
            _v("PONTIC-HYG", "Hijyenik (kretten uzak) pontik", "Kret ile pontik arasında belirgin boşluk.", {"dark_fraction": (0.20, 0.70)}),
        ],
    },
    "IMPLANT": {
        "definition_tr": "Kemik içi diş implantı.",
        "features_tr": ["Vida dişli silindirik radyoopak gövde", "Çevresinde kemik uyumu (krista seviyesine kadar)"],
        "variants": [
            _v("IMPLANT-THREADED", "Vida dişli implant", "Düzenli vida iğneleri (threaded pattern) gövde boyunca.", {"linearity": (0.35, 1.0)}),
            _v("IMPLANT-ONEPIECE", "Tek parça implant", "Gövde+abutment tek sürekli radyoopak kolon.", {}),
            _v("IMPLANT-MINI", "Mini implant", "Küçük çaplı, kısa gövde; genelde geçici/ortodontik destek.", {"size_ratio": (0.05, 0.25)}),
        ],
    },
    "IMPLANT_SUPPORTED_CROWN": {
        "definition_tr": "İmplant üstü protez kron.",
        "features_tr": ["İmplant gövdesi üstünde abutment+kron", "İki ayrı dansite katmanı sık görülür"],
        "variants": [
            _v("ISCR-ABUTMENT", "Abutment üstü kron", "İmplant + abutment vidalı + kron katmanları ayırt edilebilir.", {}),
            _v("ISCR-ZIRCON", "Zirkonyum üstü yapı", "Orta dansiteli kron; implant gövdesinden farklı gri tonu.", {}),
        ],
    },
    "ROOT_CANAL_TREATED": {
        "definition_tr": "Kanal tedavisi yapılmış diş.",
        "features_tr": ["Kanal lümeni boyunca radyoopak gutta-percha kolonları", "Koron dolgu/kron eşlik eder"],
        "variants": [
            _v("RCT-COMPACT", "Kompakt/homojen kanal dolgusu", "Kanal boyunca düzgün, apex'e ulaşan radyoopak kolonlar.", {"linearity": (0.45, 1.0)}),
            _v("RCT-MULTICANAL", "Multipl kanal dolgusu", "Molar köklerde 2+ ayrı kolon; furkasyon split görüntüsü.", {}),
            _v("RCT-PUFF", "Sealer taşmalı dolgu", "Apikal bölgede hafif sealer bulutu; kök formu korunur.", {}),
            _v("RCT-WITHPOST", "Post ile birlikte", "Kanal dolgusu + koronal kısmında post radyoopaklığı.", {}),
        ],
    },
    "ENDO_POST": {
        "definition_tr": "Kanal içi (intra-radiküler) post.",
        "features_tr": ["Kanal içinde yüksek dansiteli uzun geometrik kolon", "Kanaldan ayrıştırılabilir düzgün kenarlar"],
        "variants": [
            _v("POST-PARALLEL", "Paralel duvarlı metal post", "Düz, paralel kenarlı; en yüksek dansite.", {"linearity": (0.55, 1.0), "bright_fraction": (0.30, 1.0)}),
            _v("POST-TAPERED", "Konik post", "Apikale doğru daralan konik form.", {}),
            _v("POST-SCREW", "Vida tipi post", "Düzensiz/çentikli kenar; threaded pattern.", {}),
            _v("POST-FIBER", "Fiber post", "Orta dansite; metalden daha gri, homojen kolon.", {"bright_fraction": (0.10, 0.50)}),
        ],
    },
    "UNDERFILLED_ROOT_CANAL": {
        "definition_tr": "Kanal dolgusunun tahmini apeks önünde bittiği şüphesi.",
        "features_tr": ["Kolon ucu ile tahmini apex arasında radyolüsen boşluk", "Şüphe bulgusudur; kesin tanı periapikal film ister"],
        "variants": [
            _v("SHORTFILL-2MM", "Kısa dolgu (~2 mm boşluk)", "Kolon apex'e yakın biter; küçük boşluk.", {}),
            _v("SHORTFILL-LONG", "Uzun boşluklu kısa dolgu", "Belirgin apikal radyolüsen boşluk; post-op lezyon riski.", {}),
            _v("SHORTFILL-VOID", "Void'lu dolgu", "Kolon içinde radyolüsen kopukluklar/porozite.", {"dark_fraction": (0.10, 0.45)}),
        ],
    },
    "OVERFILLED_ROOT_CANAL": {
        "definition_tr": "Kanal dolgusunun apeksi aştığı şüphesi.",
        "features_tr": ["Kolon ucu tahmini apex dışına taşar", "Periapikal dokuda ekstra materyal gölgesi"],
        "variants": [
            _v("OVERFILL-GP", "Apex aşan gutta-percha", "Kolon apeksi belirgin aşıyor; yuvarlak uçlu taşma.", {"linearity": (0.45, 1.0)}),
            _v("OVERFILL-SEALER", "Sealer puff taşması", "Apikale bakan bulanık radyoopak bulut; kolon sınırı belli belirsiz.", {}),
        ],
    },
    "BROKEN_ENDO_INSTRUMENT": {
        "definition_tr": "Kanal içinde kırık alet şüphesi.",
        "features_tr": ["İzole, kısa, yüksek dansiteli lineer fragment", "Kanal dolgusundan bağımsız, sınırlı uzunluk"],
        "variants": [
            _v("BRKINSTR-APICAL", "Apikal 1/3'te fragment", "Kök ucuna yakın kısa lineer yoğunluk.", {"linearity": (0.55, 1.0), "size_ratio": (0.03, 0.20)}),
            _v("BRKINSTR-MID", "Orta üçlüde fragment", "Kök orta üçünde izole yoğunluk; apikal dolgu altında kalabilir.", {}),
        ],
    },
    "APICAL_SURGERY": {
        "definition_tr": "Apikal cerrahi (rezeksiyon/retrofill) bulgusu.",
        "features_tr": ["Kök ucunun kesik düzlemi", "Retrograd dolgu materyali (plug)"],
        "variants": [
            _v("APSURG-RESECTION", "Apikal rezeksiyon düzlemi", "Kök ucu kesik/cila düzlemli; kısaltılmış radix.", {}),
            _v("APSURG-RETROFILL", "Retrograd dolgu plug'u", "Apikal düzlemde küçük, çok yoğun plug (MTA/amalgam).", {"bright_fraction": (0.25, 1.0)}),
            _v("APSURG-HEALED", "İyileşmiş apikal cerrahi", "Rezeksiyon + çevrede homojen iyileşmiş kemik pattern'i.", {}),
        ],
    },
})

# ============================================================================
# MOTOR 3 — PATHOLOGY (en zengin varyant seti)
# ============================================================================
VARIANT_LIBRARY.update({
    "CARIES": {
        "definition_tr": "Radyografik çürük şüphesi.",
        "features_tr": [
            "Mine/dentin dansitesinde yerel radyolüsen kayıp",
            "Klasik formlar: proksimalde koni (bazı DEJ'de), oklüzalde fossadan genişleyen koni",
        ],
        "variants": [
            _v("CARIES-OCCL", "Oklüzal çürük", "Oklüzal fossa'da başlayıp dentine genişleyen koni radyolüsenlik; mine yüzeyi dar.", {"dark_fraction": (0.12, 0.60), "contrast": (0.06, 0.60)}),
            _v("CARIES-PROX", "İnterproksimal (proksimal) çürük", "Temas noktası altında V/koni formu; DEJ'de yana yayılır.", {"circularity": (0.15, 0.70)}),
            _v("CARIES-EARLY", "Erken (yüzeysel) proksimal çürük", "Sadece mine katmanında ince radyolüsen bant; dentin sağlam.", {"size_ratio": (0.02, 0.12), "contrast": (0.03, 0.20)}),
            _v("CARIES-ROOT", "Kök/servikal çürük", "CEJ hizasında oval radyolüsen; komşu septa üstünde.", {"circularity": (0.45, 0.90)}),
            _v("CARIES-BUCCAL", "Bukkal/lingual kaldıraç çürürü", "Dik projeksiyonda süperimpoze; yuvarlak, kontrastı düşük.", {"circularity": (0.55, 0.95), "contrast": (0.02, 0.15)}),
            _v("CARIES-HIDDEN", "Restorasyon altında gizli çürük", "Dolgu/kron çevresinde görünür radyolüsen hale (RECURRENT_CARIES ile ilişkili).", {}),
        ],
    },
    "DEEP_CARIES": {
        "definition_tr": "Pulpaya yakın/ulaşan derin çürük şüphesi.",
        "features_tr": ["Radyolüsen pulpa boynuzuna/hornuna yaklaşır", "Kavite geniş, ikincil dentin yanıtı eşlik edebilir"],
        "variants": [
            _v("DEEPCAR-PROX", "Pulpaya uzanan proksimal derin çürük", "Koni pulpa boynuzuna değecek kadar derin.", {"size_ratio": (0.15, 0.70)}),
            _v("DEEPCAR-OCCL", "Pulpa tabanına oturan oklüzal derin çürük", "Oklüzal radyolüsen geniş, tabanı pulpaya yakın.", {}),
            _v("DEEPCAR-HIDDEN", "Restorasyon altı gizli derin çürük", "Dolgu altında görünmeyen, pulpaya inen radyolüsen.", {}),
        ],
    },
    "RECURRENT_CARIES": {
        "definition_tr": "Mevcut restorasyon kenarında sekonder çürük şüphesi.",
        "features_tr": ["Restorasyon marjında radyolüsen boşluk/hale", "Kron altında gizli kalabilir"],
        "variants": [
            _v("RECCAR-MARGIN", "Dolgu marjı çürüğü", "Dolgu kenarında ince radyolüsen ayrışma bandı.", {"size_ratio": (0.03, 0.25)}),
            _v("RECCAR-UNDERCROWN", "Kron altı marjinal çürük", "Kron servis marjında radyolüsen; koron dansitesi içinde gizli.", {}),
            _v("RECCAR-BRIDGE", "Köprü abutment kenarı çürüğü", "Abutment kron marjında radyolüsen ayrışma.", {}),
        ],
    },
    "PERIAPICAL_RADIOLUCENCY": {
        "definition_tr": "Kök ucu çevresinde radyolüsen lezyon (apikal patoloji).",
        "features_tr": [
            "Apikal kemik dansitesinde yerel kayıp; lamina dura genişlemesi/kaybı eşlik eder",
            "Endo tedavili dişlerde yaygın eşlik: panoramikte ~%18-38 (Pak 2012 %36; Özbaş 2011 %38; Ali 2022 panoramik %17.6)",
        ],
        "variants": [
            _v("PAR-ACUTE-DIFFUSE", "Erken diffüz radyolüsenlik (akut apikal periodontit)", "Sınırsız, hafif dansite kaybı; lamina dura geniş.", {"border_contrast": (0.0, 0.30), "circularity": (0.05, 0.55)}),
            _v("PAR-GRANULOMA", "Apikal granülom benzeri", "Orta boy (<10-15 mm), sınırları orta belirgin, kortikasyonsuz.", {"circularity": (0.50, 0.85), "border_contrast": (0.10, 0.45)}),
            _v("PAR-CYST", "Radiküler kist benzeri", "İyi sınırlı, kortikasyonlu (sklerotik kenar) yuvarlak/oval; genelde 1.5-2 cm'e dek.", {"circularity": (0.65, 1.0), "border_contrast": (0.35, 1.0)}),
            _v("PAR-CONDENSED", "Kondanse osteitis eşlikli", "Lezyon çevresinde diffüz sklerotik kemik yanıtı.", {"border_contrast": (0.30, 1.0)}),
            _v("PAR-AGGRESSIVE", "Agresif/irregüler geniş lezyon", "2 cm+, sınır belirsiz; OKC/ameloblastom ayrımı gerekir (lookalike).", {"size_ratio": (0.45, 1.0), "circularity": (0.05, 0.50)}),
            _v("PAR-TEARDROP", "Damla/kalp formu", "İnter-radiküler uzanım gösteren pear-shape formu.", {"circularity": (0.40, 0.80)}),
            _v("PAR-MULTI", "Multipl apikal radyolüsenlikler", "Birden fazla dişte apikal lezyonlar; sistemik faktör düşünülür.", {}),
            _v("PAR-RESORB", "Kök rezorpsiyonu eşlikli", "Lezyon içine düzensiz kök ucu kaybı eklenmiş.", {}),
        ],
        "exemplars_tr": [
            "Radiküler kist örneği: apeksin üzerinde kortikasyonlu yuvarlak karanlık alan, kök içine basmayıp itiyor.",
            "Granülom örneği: apekte bulanık kenarlı küçük karanlık oval, kortikasyon izlenmiyor.",
        ],
        "lookalikes_tr": ["Nası palatinus (üst santraller arası)", "Mental foramen (mandibular premolar apekleri)", "Submandibular fossa", "OKC/ameloblastom (agresif formlarda)"],
    },
    "PERIAPICAL_RADIOPACITY": {
        "definition_tr": "Apikal bölgede yerel radyoopak anomalı.",
        "features_tr": ["Kök ucunda kemik dansitesi artışı veya foreign yoğunluk", "Kök ile ilişki ayrıştırıcıdır (yapışık mı ayrı mı)"],
        "variants": [
            _v("PARO-CONDENSING", "Kondanse osteitis benzeri diffüz skleroz", "Apekte diffüz dansite artışı; sınırları yumuşak.", {"border_contrast": (0.0, 0.35)}),
            _v("PARO-CEMENTOBL", "Sementoblastom benzeri", "Kök ucuna yapışık, ekspansif, çevresinde ince radyolüsen hale.", {}),
            _v("PARO-IDIOSTEOSCL", "İdiopatik osteoskleroz (füzyon yok)", "Kökten ayrı, iyi sınırlı kompakt yoğunluk.", {}),
            _v("PARO-FOREIGN", "Foreign/retrofill materyali", "Geometrik, çok yoğun küçük parça (MTA/amalgam plug).", {"bright_fraction": (0.45, 1.0)}),
        ],
    },
    "WIDENED_PDL": {
        "definition_tr": "Periodontal ligament aralığında genişleme.",
        "features_tr": ["Kök konturu boyunca ince radyolüsen bant genişler", "Lokalize (tek diş) veya geniş (sistemik) olabilir"],
        "variants": [
            _v("PDL-APICAL", "Apikal lokus genişlemesi", "Sadece apekte PDL geniş; akut inflamasyon.", {"size_ratio": (0.02, 0.15)}),
            _v("PDL-TRAUMA", "Okluzal travmada fokal genişleme", "Tek dişte tüm kök boyunca uniform genişlik.", {}),
            _v("PDL-DIFFUSE", "Geniş/difüz genişleme", "Çok dişte PDL genişlemesi; sistemik (hiperparatiroidi) şüphesi.", {}),
        ],
    },
    "LOSS_OF_LAMINA_DURA": {
        "definition_tr": "Lamina dura bütünlüğünde kayıp.",
        "features_tr": ["Kök çevresinde radyoopak ince çizginin kopması/kaybolması"],
        "variants": [
            _v("LLD-APICAL", "Apikal lamina dura kaybı", "Apektte ince radyoopak sınır kesiliyor; inflamatuvar.", {}),
            _v("LLD-FOCAL", "Fokal/travmatik kayıp", "Lateral kök yüzeyinde küçük kopma.", {}),
            _v("LLD-EXTENSIVE", "Geniş agresif kayıp", "Çok segmentte bütünlük kaybı; lezyon eşlik ediyor.", {}),
        ],
    },
    "CONDENSING_OSTEITIS_PATTERN": {
        "definition_tr": "Apikal bölgede diffüz sklerotik kemik yanıtı.",
        "features_tr": ["Kemik dansitesi artışı, trabeküller kalınlaşır", "Pulpal inflamasyonla ilişkili; köke bitişik"],
        "variants": [
            _v("COND-FOCAL", "Fokal apikal skleroz", "Apekte sınırlı dansite artışı.", {}),
            _v("COND-SEGMENTAL", "Segmental geniş skleroz", "Birkaç diş kaplayan geniş sklerotik alan.", {"size_ratio": (0.40, 1.0)}),
            _v("COND-WITHRADIOLUC", "Radyolüsen karışımı", "Skleroz içinde küçük radyolüsen odaklar (aktif inflamasyon).", {}),
        ],
    },
    "EXTERNAL_ROOT_RESORPTION": {
        "definition_tr": "Kök dış yüzeyinden başlayan rezorpsiyon.",
        "features_tr": ["Kök konturunda indentasyon/kısalma; kanal lümeni yerinde kalır"],
        "variants": [
            _v("ERR-APICAL", "Apikal rezorpsiyon (kısalma)", "Kök ucu kısalıp küntleşmiş; genelde ortodontik/endo öykü.", {}),
            _v("ERR-LATERAL", "Lateral indentasyon", "Komşu gömülü diş baskısıyla kök yüzeyinde konkavite.", {}),
            _v("ERR-CERVICAL", "Servikal invaziv rezorpsiyon", "CEJ hizasında mozaik/mottled radyolüsen; kanal yerinde.", {}),
            _v("ERR-INFLAM", "İnflamatuar rezorpsiyon", "Periapikal lezyon içinde düzensiz kök kaybı.", {}),
        ],
    },
    "INTERNAL_ROOT_RESORPTION": {
        "definition_tr": "Kanal lümeninden içe doğru genişleme.",
        "features_tr": ["Kanal konturu simetrik genişler; kök dış konturu korunur"],
        "variants": [
            _v("IRR-BALLOON", "Balon formu", "Kanalın lokalize simetrik genişlemesi; yuvarlak iç boşluk.", {"circularity": (0.60, 0.95)}),
            _v("IRR-FOCAL", "Fokal genişleme", "Kısa segmentte hafif genişleme.", {}),
            _v("IRR-PERFORAT", "Perforasyon şüpheli", "Dış kontura yaklaşan geniş iç rezorpsiyon.", {}),
        ],
    },
    "ROOT_DILACERATION": {
        "definition_tr": "Kök ekseninde ani kıvrım/açı.",
        "features_tr": ["Kök uzun ekseninde açı sapması", "Çekim/endo planlamada önemli"],
        "variants": [
            _v("DILAC-APICAL", "Apikal 1/3 kıvrımı", "Kök ucunda keskin kıvrım.", {}),
            _v("DILAC-MID", "Orta üçlüde açı", "Kök ortasında açı; gradyan merkez hattı sapması.", {"linearity": (0.20, 0.70)}),
            _v("DILAC-SHARP", "Geniş açılı dilaserasyon", "Neredeyse 90° kıvrım.", {}),
        ],
    },
    "TOOTH_FRACTURE": {
        "definition_tr": "Koron kırığı şüphesi.",
        "features_tr": ["Kron konturunda kopma/çizgi", "Kesin tanı klinik; radyografik görünümde sınırlı"],
        "variants": [
            _v("FRAC-LINE", "Kron çizgisi", "Kron içinde ince radyolüsen hat.", {"linearity": (0.45, 1.0)}),
            _v("FRAC-CUSP", "Cusp kırığı", "Kron konturunda kesik cusp kaybı.", {}),
            _v("FRAC-COMPLET", "Tam kron-kök kırığı", "Kron ve kök segmentinin ayrık görünümü.", {}),
        ],
    },
    "ROOT_FRACTURE": {
        "definition_tr": "Kök kırığı şüphesi.",
        "features_tr": ["Kök içinde yatay/oblik radyolüsen hat", "Segment ayrışması travma gücüyle ilişkili"],
        "variants": [
            _v("ROOTFRAC-HORIZONTAL", "Yatay kök kırığı (orta üçlü)", "Kök orta üçünde yatay hat; segmentler kaymış olabilir.", {"linearity": (0.55, 1.0)}),
            _v("ROOTFRAC-OBLIQUE", "Oblik kırık", "Açılı hat; apikal veya koronal oblik.", {}),
            _v("ROOTFRAC-COMMINUTED", "Çok parçalı kırık", "Birden fazla hat/fragment.", {}),
        ],
    },
    "JAW_RADIOLUCENT_LESION": {
        "definition_tr": "Çenelerde diş-dışı radyolüsent lezyon.",
        "features_tr": ["Dişin dışında büyük karanlık komponent", "Kortikal sınır/kortikasyon ayrıştırıcı"],
        "variants": [
            _v("JRL-CYSTIC", "Kistik (kortikasyonlu uniloküler)", "İyi sınırlı, kortikasyonlu tek lokül; odontojenik kist görünümü.", {"circularity": (0.60, 1.0), "border_contrast": (0.35, 1.0)}),
            _v("JRL-AGGRESSIVE", "Agresif sınırsız", "Sınır belirsiz, septa kaybı; malign/agresif ayrımı gerekir.", {"border_contrast": (0.0, 0.25)}),
            _v("JRL-MULTILOC", "Multiloküler", "İçinde septalar; balonlu kortikal expansiyon (ameloblastom/OKC).", {"circularity": (0.30, 0.75)}),
            _v("JRL-PERICORONAL", "Gömülü diş folikülü çevresinde", "Korona saran radyolüsen hale; dentigeröz ilişki.", {}),
        ],
        "lookalikes_tr": ["Anatomik radyolüsenlikler (mental foramen, fossa)", "Kemik iliği pattern'i"],
    },
    "JAW_RADIOPAQUE_LESION": {
        "definition_tr": "Çenelerde diş-dışı radyoopak lezyon.",
        "features_tr": ["Diş restorasyonu olmayan bölgede yoğun komponent"],
        "variants": [
            _v("JRLP-COMPACT", "Kompakt/homojen", "İyi sınırlı homojen yoğun (osteoma benzeri).", {"bright_fraction": (0.55, 1.0)}),
            _v("JRLP-HETEROGEN", "Heterojen/odontojenik", "Diş dokusu benzeri mikst yoğunluk.", {}),
            _v("JRLP-FOD", "Fokal osseous dysplasia erken", "Periapikal alanda yavaş, kapsül izlenimli yoğunluk.", {}),
        ],
    },
    "MIXED_DENSITY_JAW_LESION": {
        "definition_tr": "Radyolüsen+radyoopak karışık dansiteli çene lezyonu.",
        "features_tr": ["Tek lezyon içinde iki dansite bileşeni", "Fibro-osseous spektrumda sık"],
        "variants": [
            _v("MJL-PDL-ODS", "Periapikal osseous dysplasia", "Apektte erken mikst; diş vital olabilir.", {}),
            _v("MJL-FIBROOSSEOUS", "Geniş fibro-osseous mikst", "Büyük alan, kortikal expansiyon; florid form olabilir.", {"size_ratio": (0.45, 1.0)}),
            _v("MJL-AGGRESSIVE", "Agresif mikst", "Sınırsız, kortikal kalınlaşma/erozyon eşlikli.", {"border_contrast": (0.0, 0.30)}),
        ],
    },
})

# ============================================================================
# MOTOR 4 — PERIODONTAL
# ============================================================================
VARIANT_LIBRARY.update({
    "HORIZONTAL_BONE_LOSS": {
        "definition_tr": "Krest kemik seviyesinin arklar boyunca yatay kaybı.",
        "features_tr": ["Komşu dişler arasında interdental septa seviyesi birlikte iner", "Şiddet: hafif (<%33), orta (%33-50), ileri (>%50) kök uzunluğuna göre"],
        "variants": [
            _v("HBL-MILD", "Hafif horizontal kayıp (<%33)", "Krest biraz apikale inmiş; septalar korunmuş.", {"size_ratio": (0.05, 0.30)}),
            _v("HBL-MODERATE", "Orta horizontal kayıp (%33-50)", "Belirgin kret inmesi; septalar kortikal sınırlarını koruyor.", {}),
            _v("HBL-SEVERE", "İleri horizontal kayıp (>%50)", "Uzun kret kaybı; kök çıplaklığı artmış.", {"size_ratio": (0.45, 1.0)}),
        ],
    },
    "VERTICAL_BONE_LOSS": {
        "definition_tr": "Tek/az dişte açısal (angular) kemik kaybı.",
        "features_tr": ["Interdental defekt bir tarafta derin", "Diğer septa seviyelerinden farklı"],
        "variants": [
            _v("VBL-INTRAOSSEOUS", "İntraosseöz (1-2 duvarlı) defekt", "Kretten apeks yönünde açı yapan defekt.", {}),
            _v("VBL-ANGLE2", "Açısal derin defekt", "Belirgin angular çukur; komşu septa normal.", {}),
            _v("VBL-COMPLEX", "Kompleks/3 duvarlı görünümlü", "Derin, dar, çember gibi defekt.", {}),
        ],
    },
    "FURCATION_BONE_LOSS": {
        "definition_tr": "Molar furkasyon bölgesinde kemik kaybı.",
        "features_tr": ["Kökler arası triangleda radyolüsenlik", "Furka bölgesinde dansite kaybı"],
        "variants": [
            _v("FBL-EARLY", "Erken furka invazyonu", "Furka noktasında hafif dansite kaybı.", {"size_ratio": (0.03, 0.15)}),
            _v("FBL-ESTABLISHED", "Belirgin furka radyolüsenliği", "Kökler arası açık karanlık alan.", {"dark_fraction": (0.20, 0.70)}),
            _v("FBL-THROUGH", "Through-and-through görünümlü", "Tüm furka boyunca geçen kayıp; kretten görünür.", {}),
        ],
    },
    "CALCULUS": {
        "definition_tr": "Radyografik diş taşı.",
        "features_tr": ["Servikal/interproksimal küçük yüksek dansiteli çıkıntılar", "Diş yüzeyine yapışık"],
        "variants": [
            _v("CALC-SUPRA", "Supragingival çıkıntı", "Servikal bölgede görünür mahmuz formu.", {"size_ratio": (0.02, 0.15)}),
            _v("CALC-SUB", "Subgingival bant", "Kret altında ince radyoopak şerit.", {}),
            _v("CALC-MASS", "İnterproksimal kütle", "Temas bölgesinde birikmiş büyük taş kütlesi.", {"size_ratio": (0.15, 0.50)}),
        ],
    },
    "PERI_IMPLANT_BONE_LOSS": {
        "definition_tr": "İmplant çevresinde kemik kaybı.",
        "features_tr": ["İmplant gövdesi çevresinde krest seviyesi iner", "Krater/saucerization formları"],
        "variants": [
            _v("PIBL-CRATER", "Krater formu", "İmplant çevresinde lokalize çukur.", {}),
            _v("PIBL-SAUCER", "Uniform saucerization", "Gövde boyunca simetrik inme.", {}),
            _v("PIBL-ADVANCED", "İleri peri-implantitis", "Vertical + plateau kayıp; gövdenin üst yarısı açıkta.", {"size_ratio": (0.40, 1.0)}),
        ],
    },
})

# ============================================================================
# MOTOR 5 — ANATOMY / EXTRA
# ============================================================================
VARIANT_LIBRARY.update({
    "MAXILLARY_SINUS_MUCOSAL_THICKENING": {
        "definition_tr": "Maksiller sinüs tabanında mukozal kalınlaşma.",
        "features_tr": ["Sinüs tabanını takip eden yumuşak doku bantı", "Tek veya bilateral"],
        "variants": [
            _v("SINMT-BASAL", "Bazal bant kalınlaşması", "Sinüs tabanı boyunca homojen ince bant.", {}),
            _v("SINMT-BILATERAL", "Bilateral ince bant", "Her iki sinüste simetrik ince kalınlaşma.", {}),
            _v("SINMT-POLYP", "Polipoid lokalize kalınlaşma", "Tabandan yumru/yuvarlak çıkıntı.", {"circularity": (0.50, 0.90)}),
        ],
    },
    "MAXILLARY_SINUS_OPACIFICATION": {
        "definition_tr": "Maksiller sinüste içeriği opasifikasyon.",
        "features_tr": ["Sinüs havasının yerini gri/yoğun doku alır", "Odontojenik kök ilişkisi araştırılır"],
        "variants": [
            _v("SINOP-DIFFUSE", "Difüz opasifikasyon", "Tüm sinüs içeriği yoğunlaşmış.", {}),
            _v("SINOP-PARTIAL", "Kısmi opasifikasyon", "Alt bölümde seviye/katı görünümü.", {}),
            _v("SINOP-ODONTOGENIC", "Odontojenik ilişkili opasifikasyon", "Kök ucu sinüs içinde/içine taşan; periapikal lezyon ilişkisi.", {}),
        ],
    },
    "MANDIBULAR_CANAL_PROXIMITY": {
        "definition_tr": "Kök/implant ile mandibular kanal arasında yakınlık.",
        "features_tr": ["Kanal kortikal çizgisine en küçük mesafe", "Çakışma/süperimpozisyon ayrımı"],
        "variants": [
            _v("MCANAL-CONTACT", "Kanal-kök teması", "Kök ucu kanal çizgisine değiyor.", {}),
            _v("MCANAL-SUPERIMPOSE", "Süperimpozisyon (çakışma)", "Projeksiyon nedeniyle çakışıyor; gerçek temas şüphesi.", {}),
            _v("MCANAL-INTERRUPT", "Kanal kortikal tavan kesintisi izlenimi", "Kanal çizgisi kök/implant seviyesinde kesiliyor.", {}),
        ],
    },
    "CONDYLAR_FLATTENING": {
        "definition_tr": "Kondil üst kontüründe düzleşme.",
        "features_tr": ["Kondil başının üst/yumak kontürü düzleşir", "Bilateral karşılaştırma şart"],
        "variants": [
            _v("CONDFLAT-UNILAT", "Tek taraflı düzleşme", "Bir kondil üst kontürü komşusuna göre düz.", {}),
            _v("CONDFLAT-BILAT", "Bilateral simetrik düzleşme", "İki kondil de düz; kronik yüklenme.", {}),
            _v("CONDFLAT-OA", "Dejeneratif pattern eşlikli", "Düzleşme + subkondral yoğunlaşma.", {}),
        ],
    },
    "CONDYLAR_EROSION": {
        "definition_tr": "Kondil kontüründe erozyon/düzensizlik.",
        "features_tr": ["Kortikal kontürde kopukluk/girit", "Osteofit eşlik edebilir"],
        "variants": [
            _v("CONDER-FOCAL", "Fokal anterior erozyon", "Kondilin üst ön kontüründe küçük girit.", {}),
            _v("CONDER-DIFFUSE", "Difüz düzensiz kontür", "Geniş alan boyunca kopuk kontür.", {"texture_entropy": (0.35, 1.0)}),
            _v("CONDER-OSTEOFIT", "Osteofit eşlikli erozyon", "Erozyon + gaga benzeri çıkıntı.", {}),
        ],
    },
    "CONDYLAR_ASYMMETRY": {
        "definition_tr": "Kondiller arası boy/şekil/pozisyon asimetrisi.",
        "features_tr": ["Sol-sağ alan/yükseklik/paralellik farkı"],
        "variants": [
            _v("CONDASYM-HEIGHT", "Boy asimetrisi", "Bir kondil belirgin kısa/uzun.", {}),
            _v("CONDASYM-AREA", "Alan/şekil asimetrisi", "Alan farkı veya form farkı.", {}),
            _v("CONDASYM-POSITION", "Pozisyon asimetrisi", "Kondilin fossa içinde konum farkı.", {}),
        ],
    },
    "ORTHODONTIC_APPLIANCE": {
        "definition_tr": "Ortodontik aparey radyoopaklıkları.",
        "features_tr": ["Braket/wire/TAD/band görünümleri"],
        "variants": [
            _v("ORTHO-BRACKETS", "Braket + tel", "Diş yüzeylerinde dizili küçük radyoopak kutular + sürekli tel.", {"linearity": (0.55, 1.0)}),
            _v("ORTHO-TAD", "TAD mini vida", "İzole küçük vida radyoopaklığı.", {"size_ratio": (0.02, 0.12)}),
            _v("ORTHO-RETAINER", "Kalıcı retainer wire", "Servikal bölgede ince sürekli tel.", {"linearity": (0.60, 1.0)}),
        ],
    },
})


def validate_library(catalog_codes) -> list[str]:
    """Kütüphane tutarlılık denetimi: her katalog kodu kapsanmış, profile geçerli."""
    problems: list[str] = []
    for code in catalog_codes:
        entry = VARIANT_LIBRARY.get(code)
        if entry is None:
            problems.append(f"Eksik kod: {code}")
            continue
        if not entry.get("variants"):
            problems.append(f"Varyantsız kod: {code}")
        for variant in entry.get("variants", []):
            for key, value in variant.get("profile", {}).items():
                if key not in FEATURE_KEYS:
                    problems.append(f"Bilinmeyen özellik: {code}:{variant['variant_id']}:{key}")
                elif key != "density" and isinstance(value, tuple):
                    if len(value) != 2 or not (0.0 <= value[0] <= value[1] <= 1.0):
                        problems.append(f"Geçersiz aralık: {code}:{variant['variant_id']}:{key}")
    return problems


TOTAL_VARIANT_COUNT = sum(len(entry["variants"]) for entry in VARIANT_LIBRARY.values())
