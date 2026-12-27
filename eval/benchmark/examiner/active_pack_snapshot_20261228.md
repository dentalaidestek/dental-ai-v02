# AI-MOTOR aktif bilgi paketi — sınayıcı yenilemesi

- Tarih: 2026-12-28
- Kaynak: aktif specialists_knowledge/specialties/*/units*.jsonl paketi
- Soru: 104,819
- Sınanan aktif bilgi birimi: 18,834
- Aktif/doğrulanmış tedavi referansı: 72
- Offline örneklem: 4,201
- Altın birim top-12: 0.8774
- Altın uzmanlık routed top-3: 0.5113

Bu çalışma sağlayıcı çağrısı yapmaz; yalnız deterministik routing ve bilgi paketi retrieval erişimini ölçer.
Cevap anahtarı yalnız runner'ın geçici dizininde tutuldu; repoya veya artifact'a yazılmadı.
Bu metrikler klinik yanıt doğruluğu/klinik validasyon değildir. Canlı sağlayıcı ölçümü ayrı ve hekim denetimli gerekir.

## Stil bazında erişim

| Stil | Hit@12 |
|---|---:|
| case | 0.8182 |
| colloquial | 0.7283 |
| detail | 0.9894 |
| plain | 0.8728 |
| typo | 0.8368 |
| verify | 1.0000 |
