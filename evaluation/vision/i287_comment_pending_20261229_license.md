## SAHİP KARAR KAYDI — VERİ LİSANSLARI: KULLANIM AÇIK (2026-12-29)

Sahip bu oturumda açık karar verdi (birebir alıntı):

> "Lisansların bir önemi yok hepsinin iznini aldım ben de var izinler kullanabilirsiniz lisans gözetmeksizin"

**Karar:** Tüm veri kaynakları — NC / research-only / lisansı bilinmeyen (Unknown) dahil — sahibin izniyle eğitim ve test kullanımına açıktır; lisans şeridi kaynak KULLANIMINI engellemez.

### Bu kararın çözdüğü bekleyen kalemler

| Bekleyen kalem (rapor kaynağı) | Eski durum | Yeni durum |
|---|---|---|
| **dentalopg_sixclass_232 lisans çakışması** (kurum CC BY 4.0 vs ITU/Data Brief NC — 8164494277) | research_only bekliyordu | **KULLANIMA AÇIK** — 45 temiz BDC/BDR + 4 temiz FRACTURE dosyası eğitim havuzuna girebilir (9 dentalopg dosyası yine GİRMEZ: kilitli havuz test malzemesi — sızıntı ≠ lisans) |
| **Tufts TDD** (CC BY-NC-SA 3.0 IGO, research lane) | ticari havuza kapalıydı | ticari/üretim havuzu için de açık |
| **intraoral_lesion_200** (lisans artifact'ta gözlemlenmedi diye commercial-clean'dan çekilmişti) | dışarıda | havuza geri alınabilir |
| **DENTEX lisans çelişkisi** (research şeridine düşürülmüştü) | araştırma şeridi | eğitim havuzuna girebilir |
| LiteraDENT NC kaynakları (Ekip 20 bilgi paketi) | ticari havuz dışı | sahibin izniyle kullanım açık |

### Değişmeyen kurallar (lisans izni bunları GEÇERSİZ KILMAZ)

1. **Veri yeterliliği kapıları:** TOOTH_FRACTURE (~10 temiz görüntü) yeterli pozitif yok → eğitim yine YOK. Lisans ≠ veri bolluğu.
2. **Sızıntı kuralları:** kilitli holdout (v1 564 / v2 654 hash) eğitim/val'e giremez; `LEAKAGE_FREE_MANIFEST_COMPLETE` şartı aynen geçerli.
3. **Yeniden üretilebilirlik:** manifest + SHA-256 + pinned sürüm disiplini değişmez.
4. Katalogda lisans şeridi alanları **bilgi amaçlı** korunur (provenans dürüstlüğü) ama artık havuz- dışlama gerekçesi DEĞİLDİR; `license_matrix` ve `tests/test_training_sources.py` bölümleme testleri bu kararı yansıtacak şekilde güncellenir (no_silent_growth korunur — kaynak sayısı körlemesine büyütülmez).

Ekipler bu karar gereği NC/Unknown kaynakları sahibin açık izniyle (provenans kaydıyla) eğitim havuzlarına alabilir. Karar kaydı: bu yorum.
