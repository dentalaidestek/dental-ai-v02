# Ørstavik Periapical Index (PAI) — Radyografik Apikal Periodontitis Şiddet Ordinali

KAYNAK DÜZEYİ: Birincil skorlama sistemi (orijinal doğrulama çalışması) + güncel derin öğrenme uygulama makalesi (projedeki apical3926 veri setinin kaynak yayını).
KAYNAK: Ørstavik D, Kerekes K, Eriksen HM. The periapical index: a scoring system for radiographic assessment of apical periodontitis. Endodontics & Dental Traumatology 1986;2(1):20-34. DOI: 10.1111/j.1600-9657.1986.tb00119.x
KAYNAK 2: Oztekin F, et al. Automated Detection and Ordinal Severity Grading of Apical Periodontitis (Diagnostics 2026;16(17):2778) — 3924 panoramik radyografi, 6741 lezyon; yalnız PAI 3/4/5 dereceleri pozitif sayılır.
URL: https://pubmed.ncbi.nlm.nih.gov/3457698/ · https://www.mdpi.com/2075-4418/16/17/2778

RAG ETİKETLERİ: PAI, periapical index, periapikal indeks, apikal periodontitis şiddeti, PAI 3, PAI 4, PAI 5, ordinal şiddet, radyolusensi şiddeti, apical3926, periapikal lezyon skoru, radyografik şiddet.

KLİNİK ÖZET:
- PAI, apikal periodontitisin radyografik şiddetini sıralayan 5 puanlık bir ORDİNAL ölçektir: yüksek skor = daha geniş ve daha yıkıcı lezyon. Histolojik doğrulanmış referans radyografilerle geliştirilmiştir.
- PAI 1: normal periapikal yapılar. PAI 2: kemik yapısında patolojik anlam taşımayabilen küçük değişiklikler. Bu iki derece sağlıklı kabul edilir.
- PAI 3: kemik yapısında bazı mineral kaybıyla birlikte değişiklikler (erken lezyon imzası).
- PAI 4: iyi tanımlanmış radyolusent alanla seyreden periodontitis (belirgin lezyon).
- PAI 5: alevlenme özellikleriyle şiddetli periodontitis (ileri kemik yıkımı; yaygın/geniş radyolusensi).
- Ordinal mantık klinik yönetim için kritiktir: komşu iki derece arasındaki karışıklık (ör. 3↔4) seçilecek yönetimi seyrek değiştirir; ancak ŞİDDETLİ bir lezyonun (PAI 5) ERKEN (PAI 3) olarak okunması, hastalığın gerektirdiği endodontik veya cerrahi girişimi GECİKTİREBİLİR. Bu asimetri nedeniyle PAI çıktısı "en düşük makul şiddet" değil, ölçülen şiddet olarak aktarılmalı ve sınır vakalarda üst derece eşiği yakınysa klinik bulgularla doğrulanmalıdır.
- PAI radyografik bir şiddet ölçeğidir; kesin histolojik tanı DEĞİLDİR. 2D görüntüleme apikal hastalığı her zaman göstermeyebilir (bkz. ESE_APICAL_PERIODONTITIS_IMAGING_2023): negatif radyografi, apikal periodontitisin yokluğunu kanıtlamaz. Semptomlar, perküsyon/palpasyon, pulpa vitalite testleri ve tedavi öyküsüyle birlikte yorumlanmalıdır.
- SİSTEM BAĞLAMI: Bu projenin vision48 P hattı (vision48_pai_apical3926_best.pt) apical3926 veri setiyle (3924 panoramik görüntü, PAI 3/4/5 sınıfları; 21.833 ordinal kutu) eğitilmiştir; PAI 1/2 kaynakta negatif/sağlıklı sayılır. Model çıktısındaki PAI 3/4/5 etiketleri bu dosyadaki klinik karşılıklarıyla eşleşir.

RAG KURALI: Model PERIAPICAL_RADIOLUCENCY + PAI çıktısı ürettiğinde: PAI 3 → "kemik yapısında mineral kaybı ile erken değişiklikler", PAI 4 → "iyi tanımlanmış radyolusent alan / belirgin lezyon", PAI 5 → "alevlenme özellikleriyle şiddetli yıkım; girişim gecikmemeli" olarak çevir. PAI'yi kesin histolojik tanı gibi sunma; 2D negatifliği hastalık yokluğu gibi sunma; derece karışıklığında komşu-derece belirsizliğini açıkça belirt ve klinik korelasyon öner.
