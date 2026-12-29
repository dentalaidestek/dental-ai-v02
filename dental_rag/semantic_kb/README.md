# Semantik Bilgi Tabanı (Semantic Knowledge Base)

Sahibin verdiği **~20.000+ bilgi** (dişhekimliği okul notu PDF'lerinden çıkarılan birimler
+ LiteraDent hastalık/ilaç/referans kayıtları) tek birleştirilmiş semantik depoda
işlenir. Bu katman **konu başlığı eşleştirmesi değil** — içerik tabanlı anlama kurar.

## Depo içeriği (build_semantic_kb.py üretir)

| Dosya | İçerik | Kaynak |
|---|---|---|
| `semantic_units.jsonl.gz` | 18.371 birleşik semantik birim | 19 uzmanlık `units*.jsonl` + LiteraDent maddeleri |
| `entities.json.gz` | 2.114 hastalık kartı (PMID'li) + 2.227 ilaç kartı (ATC'li) + 28.437 varlık köprüsü | `literadent_references/` |
| `stats.json` | sayım/kalite istatistikleri | — |

## Ne anlama geliyor: 18.371 birim nasıl okunur?

Her birim şu anlamsal alanlarla işlenir:

- **Klinik rol** (`role`): bu bilgi hangi soruya cevap verir — TANIM (nedir),
  ENDİKASYON (ne zaman uygulanır), KONTRENDİKASYON (ne zaman uygulanmaz),
  TEDAVİ, TEKNİK, MATERYAL (ağız içi hangi madde), KOMPLİKASYON, TEŞHİS...
- **Varlık köprüleri** (`drug_links`, `disease_links`): birimin metninde
  geçen gerçek ilaç/hastalık adları → ATC/PMID kanıt kartlarına bağlı
  (ayırt edicilik kuralıyla: katyon/taşıyıcı kelimeler ve yüksek sıklıklı
  genel kelimeler köprü kuramaz)
- **Kaynak** (`source_file`, `source_page`): hangi ders notu, hangi sayfa

## Katmanlar

```
SemanticKB            → depo yükleme + BM25 (Türkçe stemmer'lı) + varlık köprüsü sorgusu
ClinicalReasoner      → klinik soru anlama (niyet + uzmanlık) + yapılandırılmış cevap
build_semantic_kb.py  → (scripts/semantic_kb/) depoyu ham veriden yeniden üretir
```

## Kullanım

```python
from dental_rag.semantic_kb import ClinicalReasoner

r = ClinicalReasoner()
print(r.render("protetik tedavide hangi ilaçlar kullanılır"))
print(r.render("amoksisilin ne için kullanılır"))
```

## Neden "başlık eşleştirmesi değil"?

1. **BM25 içerik ağırlıklı**: alan ağırlıkları statement 3 / details 2 / topic 1.5 —
   asıl puan birimin metninden gelir
2. **Türkçe stemmer**: "stomatiti" = "stomatit", "ilaçlar" = "ilaç" (aglutinatif dil)
3. **Soru kelimesi filtresi**: "nasıl/hangi/nedir" puanlamaya girmez; bunlar niyet
   tespitinde kullanılır
4. **Niyet + uzmanlık yönlendirme**: aynı kelime farklı niyetle farklı rol filtresiyle
   aranır ("ne zaman" → ENDİKASYON, "risk" → KOMPLİKASYON)
5. **Kademeli gevşetme**: uzmanlık+rol → uzmanlık → tüm korpus+rol → tüm korpus;
   her zaman dürüst — içerik yoksa yok der, uydurmaz

## Testler

`pytest tests/test_semantic_kb.py` — 17 test: depo doluluğu, içerik-üzerinden-erişim
kanıtı (başlıkta olmayan kelimeyle bulma), niyet/uzmanlık tespiti, ATC kart dönüşü,
kaynak doğrulama.
