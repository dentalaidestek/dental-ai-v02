# Boş kalan 3 uzmanlık için literatür kanıtı (2026-12-29)

500 gerçek-vaka setinde (PR #296) yalnızca bu üç uzmanlık boş kalmıştı: **dental_materials, dental_public_health, forensic_dentistry** ("uydurulmadı" kaydı). Bu dosya, söz konusu boşlukların HAM MADDESİNİN var olduğunu kanıtlar.

## PubMed canlı sorgu sonuçları (E-utilities, tekrar üretilebilir)

| Uzmanlık | Sorgu | Eşleşen vaka raporu | Doğrulanmış örnek PMID |
|---|---|---|---|
| dental_materials | (dental materials[MeSH Major Topic]) AND case reports[pt] AND 2015:2026[dp] | **1.381** | 39334018 (BMC Oral Health, tam ağız rehablitasyon, amelogenesis imperfecta), 40574665 (J Esthet Restor Dent, multilayer flowable injection), 36295521 (Medicina, mock-up rehberliği) |
| dental_public_health | "public health dentistry"[MeSH] AND case reports[pt] | **199** | 42765579 (Spec Care Dentist, refrakter diş eti kanaması), 41810621 (Braz Oral Res, malokluzyon ve yaşam kalitesi), 39037121 (Clin Adv Periodontics, çift/üçlü abutment vaka takibi) |
| forensic_dentistry | (forensic dentistry[MeSH Major Topic]) AND case reports[pt] AND 2015:2026[dp] | **23** | 32017090 (J Forensic Sci, körsız adli odontoloji analizi), 26126345, 40045922 (Indian J Dent Res, virdentopy vaka raporu) |

## Kullanım

- Vaka çıkarımı, 500-set sözleşmesini izler: girdi = yaş/cinsiyet/şikayet/bulgu; cevap anahtarı held-out kalır.
- Halk sağlığında tek-hastalık olgu sunumu yapısal olarak seyrektir (199 sonuç bunun üst sınırı); bu gerçek, dürüstlük kaydı olarak 500-set README'siyle uyumludur.
- Tam JSON: `empty_specialties_case_reports_20261229.json` (sorgu tanımları + doğrulanmış PMID kayıtları).
