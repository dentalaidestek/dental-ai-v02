# TYT Türkçe Gerçek Paragraf Soruları — Kaynak Envanteri

**Sınav:** TYT Türkçe Testi (ÖSYM YKS 1. Oturum), 2018-2025 (8 yıl)
**Kaynak:** ÖSYM doküman sunucusu — kamuya açık TYT kitapçıkları + son sayfa cevap anahtarları
**Kural:** Yapay soru üretimi SIFIR. Paragraf sorusu tespiti ve tür etiketi deterministiktir.

## Kapsam

| Yıl | Soru | Paragraf | Anahtarlı |
|---|---|---|---|
| 2018 | 21 | 14 | 21 |
| 2019 | 31 | 26 | 31 |
| 2020 | 28 | 19 | 28 |
| 2021 | 31 | 20 | 31 |
| 2022 | 30 | 25 | 30 |
| 2023 | 30 | 25 | 30 |
| 2024 | 31 | 24 | 31 |
| 2025 | 31 | 27 | 31 |

**Toplam: 233 gerçek TYT Türkçe sorusu — 180 paragraf sorusu — 233 resmî anahtarlı.**

Tür dağılımı: uzun metin anlama 234, çıkarım 29, sözcük-bağlam 5, cümle sıralama 4,
çeldirici ayırt 2, diğer 24 (2018-2025 birleşik).

## Dürüst boşluklar

- Yılda 40 sorudan ~29-31: tablo/cümle-tamamlama ızgarası güvenilir ayrıştırılamıyor
  (paragraf soruları etkilenmiyor — hedef kitlemiz).
- 2026 YKS kitapçığı sunucu erişim engeli nedeniyle alınamadı.

## Motor-görev eşleşmesi

TYT paragraf anlama bir DİL görevidir: LLM katmanı (glm-4-plus) sınanır;
radyografik Vision motoru BU koşuda kasıtlı olarak kullanılmaz (bütünlük testi denetler).
