# TYT Türkçe Gerçek Paragraf Soruları — Kaynak Envanteri

**Sınav:** TYT Türkçe Testi (ÖSYM YKS 1. Oturum), 2018-2025 (8 yıl)
**Politika (sahibi talimatı, 2026-12-31):** Havuz YALNIZCA paragraf/okuma sorularıdır.

## Kapsam

| Yıl | Paragraf sorusu (anahtarlı) |
|---|---|
| 2018 | 14 |
| 2019 | 26 |
| 2020 | 19 |
| 2021 | 20 |
| 2022 | 25 |
| 2023 | 25 |
| 2024 | 24 |
| 2025 | 27 |
| **Toplam** | **180 gerçek ÖSYM paragraf sorusu — 180 resmî anahtarlı (held-out)** |

Tür dağılımı: uzun metin anlama 146, çıkarım 16, diğer 14, sözcük-bağlam 2, cümle sıralama 2.
Aktif sınav havuzu: kalite kapısı 180'in 178'ini alır (2 `cop_kok` damgalı kayıt hariç).

## Bağımsız denetim (2026-12-31, sahibi şikâyeti üzerine)

Sahibin "matematik / din kültürü sorusu koymuşsun" itirazı **veriyle test edildi**:
- matematik kaydı: **0**; din kültürü kaydı: **0**
- Bilim/tarih KONULU paragraf metinleri (balina ölümleri, servi ağacı vb.) Türkçe
  okuma sorularıdır — ders bulaşması değildir.
- Esaslı bulgu: eski havuzda 53 dil bilgisi/yazım/noktalama sorusu vardı; paragraf-only
  politika gereği **aktif havuzdan çıkarıldı** (soru üretimi YOK, yalnız filtre).

## Deneme havuzu (özel kaynak — sahibi talimatı: "ÖSYM olmasa da olur")

- **Kabul:** isleronline.com TYT TÜRKÇE DENEME 1-1 (öğretmen kaynak sitesi, OCR):
  10 soru ayıklandı (7 paragraf), anahtar PDF son sayfasından. 1. sorunun anahtarı
  OCR'da okunamadığı için puanlamaya ALINMADI. Telif nedeniyle soru metinleri repoya
  işlenmez; kayıtlar LOCAL `work/exam_data/tyt_deneme_records_LOCAL.jsonl` içinde.
- **Reddedilenler** (detay: `verification_manifest.json`): evvelcevap (yoz anahtar deseni
  + AI-oturum dili), benzersor (anahtar uygulama-kilitli), lisedestek (bot koruması),
  archive.org (erişim yok), scribd (oturum duvarı).

## Altın disiplin

- `evaluation/answer_keys/` — repo içinde BOŞ kalır; ÖSYM anahtarı koşu ortamında
  `work/exam_data/answer_keys/tyt_keys_LOCAL.jsonl` yolundadır (held-out; ÖSYM PDF'lerinden
  deterministik türetilir — `scripts/derive_answer_keys.py`).
- Koşucu (`scripts/eval/run_tyt_paragraph_exam.py`) anahtarı YALNIZ FAZ 2'de açar
  (`tests/test_real_exam_integrity.py` 8/8 denetler).
- TYT bir DİL görevidir: LLM katmanı ölçülür; radyografik Vision motoru kasıtlı olarak
  kullanılmaz (bütünlük testi denetler).
