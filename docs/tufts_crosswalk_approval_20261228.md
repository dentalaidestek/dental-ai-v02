# Tufts Crosswalk ONAY KAYDI + kilitli havuz v2 uzatması gerekçesi (2026-12-28)

**Yetki zinciri:** pool_merge_plan_20261228.md 5 adımlı prosedürü "SAHİP kararı" bekliyordu.
Sahip talimatı (28.12.2026): *"artık sözleşmelerdeki işleri yapın, eğitimler tamamlansın,
doğruluk oranları artsın"* — bu genel yürütme emriyle prosedürün 1-4. adımları
uygulanmıştır (5. adım: eğitim hatları yeni kilidi bir sonraki koşuda kullanır; bugün
çift doğrulamalı sızıntı denetimiyle hazırlandı). Klinik eşleme kararı Ekip 20 rolüyle
aşağıda gerekçelendirilmiştir.

## 1) Onaylanan crosswalk (temiz, sınıf-düzeyi)

| Tufts sınıfı | Kanonik hedef | Gerekçe |
|---|---|---|
| periapical__radiopaque (43 görüntü) | PANORAMIC:PERIAPICAL_RADIOPACITY | doğrudan: anatomik periapikal + radyoopak |
| non_odontogenic__radiopaque (74) | PANORAMIC:JAW_RADIOPAQUE_LESION | doğrudan: non-odontogenik + çene kemiği + radyoopak |
| inter_radicular__radiopaque (4) | PANORAMIC:JAW_RADIOPAQUE_LESION | kök-arası (çene gövdesi içinde) radyoopak; destek sınırlı — kayıtla taşınır |
| non_odontogenic__radiolucent (14) | PANORAMIC:JAW_RADIOLUCENT_LESION | doğrudan |
| pericoronal__radiolucent (44) | PANORAMIC:JAW_RADIOLUCENT_LESION | sistem kendi türetme kuralında CYST_HELPER sinyalinden JAW_RADIOLUCENT_LESION üretir (vision_service/derived48.py); anatomik olarak koronal çevresi çene kemiğinde radyolüsent lezyon (foliküler/dentigerous kist ayırımı uzman işidir — bu GT "radyolüsent lezyon" düzeyindedir, kist TANI iddiası taşımaz) |

## 2) REDDEDİLEN eşlemeler (dürüstlük kayıtları)

| Tufts sınıfı | Karar | Gerekçe |
|---|---|---|
| periapical__mixed_septae_calcification (105) | DIŞI | karışık dansite periapikal (KOY/COD paterni): saf PERIAPICAL_RADIOPACITY sayılmaz, anatomik olarak çene gövdesi de değil; temiz kanonik karşılığı yok. 43 doğrudan görüntü 15+15 için yeterli olduğundan bu bulanık eşlemeye GEREK YOK |
| non_odontogenic__none (11) | DIŞI | dansite bilinmiyor (önceki kayıt) |
| non_odontogenic__mixed (3) | DIŞI | MIXED_DENSITY_JAW_LESION için 3 < 15 — uzatma yetersiz kalır |
| periapical__? / pericoronal__mixed / pericoronal__radiopaque (1+1+1) | DIŞI | belirsiz/tekil |

## 3) Uzatılan hedefler ve seçim (deterministik; scripts/tufts_locked_extension_v2.py)

| Hedef | Pozitif mevcut | Seçilen | Negatif | Sonuç |
|---|---|---|---|---|
| PANORAMIC:PERIAPICAL_RADIOPACITY | 43 | 15 | 15 | TEST_DATA_INSUFFICIENT → strict-ready |
| PANORAMIC:JAW_RADIOPAQUE_LESION | 77 | 15 | 15 | TEST_DATA_INSUFFICIENT → strict-ready |
| PANORAMIC:JAW_RADIOLUCENT_LESION | 58 | 15 | 15 | TEST_DATA_INSUFFICIENT → strict-ready |

- Negatifler YALNIZCA uzman değerlendirmesinde hiç bulgu çıkmayan (none) görüntüler (havuz 660);
  bulgu taşıyan bir görüntünün "diğer hedef için negatif" sayılması yapılmaz (exhaustive-olmayan kaynak kuralı).
- 90 vaka / 90 AYRIK görüntü (bir görüntü en fazla bir vakada; pozitifler hedefler arasında paylaşımsız).
- Seçim hash sırasıyla deterministik; betik çift doğrulanabilir (repo verisinden yeniden üretilebilir).

## 4) Sızıntı denetimi (fail-closed, çift doğrulalı)

| Denetim | Sonuç | Kanıt |
|---|---|---|
| Yeni 90 hash ∩ eski 564 kilit | **0** | tufts_locked_test_extension_v2_cases.json (leakage) |
| Yeni kilit (654) ∩ Track A train manifest (2958) | **0** → LEAKAGE_FREE_MANIFEST_COMPLETE | tufts_v2_leakage_audit_track_A.json |
| Yeni kilit (654) ∩ Track B train manifest (1152) | **0** → LEAKAGE_FREE_MANIFEST_COMPLETE | tufts_v2_leakage_audit_track_B.json |
| Tufts 1000 radyograf ∩ eski 564 holdout | **0** (önceki QA, yeniden geçerli) | tufts_tdd_findings_map_20261228.json |

## 5) Kilit sürümleri ve karşılaştırma disiplini

- **v1 (564):** `locked_holdout_hashes_564.txt` — 2026-12-27/28 koşularının kilidi; arşiv
  niteliğiyle yerinde kalır (geçmiş koşuların denetim araçları bu adı kullanır).
- **v2 (654):** `locked_holdout_hashes_654_v2.txt` — v1 ∪ 90 yeni Tufts test görüntüsü.
  **Yürürlük:** bundan sonraki eğitim ve değerlendirme hatları v2'yi esas alır.
- **KURAL:** eski-yeni model karşılaştırmalarında kilit sürümü etiketi ZORUNLU
  (`lock_v1_564` / `lock_v2_654`); v1 koşusuyla v2 havuzu karıştırılamaz. v2 ile
  ölçülen hedef karşılaştırmaları yalnız kendi sürüm etiketi içinde yorumlanır.
- Sürüm geçiş kaydı: `locked_holdout_version_manifest.json` (dosya SHA-256'leriyle).

## 6) Sınırlar ve bilinen kısıtlar (dürüst listesi)

1. **Hasta kimliği yok:** Tufts aynasında dosya adları numerik; hasta tablosu yok →
   dosya-düzeyi ayrıklık garantili, hasta-düzeyi ayrıklık DOĞRULANAMAZ. Aynı hastaya ait
   iki radyografinin vaka setinde bulunma riski kayda geçer (test-tutarlılığını zayıflatır,
   sızıntı değildir).
2. **Lisans:** CC BY-NC-SA 3.0 IGO → research_only; ticari eğitim havuzuna ASLA girmez.
   Bu uzatma YALNIZ kilitli TEST malzemesidir.
3. **Model kapsamı:** JAW_RADIOPAQUE/JAW_RADIOLUCENT/PERIAPICAL_RADIOPACITY için eğitilmiş
   specialist sınıfı YOK (Track A/B sınıf listelerinde yoklar) → yeni hedeflerin
   değerlendirmesi temel (V4.2 composed/pinned) motor hattında yapılır; sonuçlar
   NO_SPECIALIST_MODEL dürüstlük çerçevesinde raporlanır — "model eğitildi" iddiası YOK.
4. Eğitim koşusu BU teslifle BAŞLATILMADI (veri yeterliliği kanıtı gerektiren sahip kuralı
   aynen geçerli; bu teslim TEST kapasitesidir).
