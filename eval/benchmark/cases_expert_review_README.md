# Çok-Uzmanlık Vaka Değerlendirme Paketi — Uzman Onayı Protokolü (2026-12-28)

Koordinasyon talebi (issue #287, 27.12.2026): "En az 100 uzman tarafından
değerlendirilebilir vaka taslağı hazırla; sentetik otomatik etiketleri gold
standard diye sunma" ve "100 çoklu-uzman vakasını hekim/uzman değerlendirmesine
uygun gold-standard şablona taşıyın".

## Bu paket ne değildir (dürüstlük sınırı)

- `cases_multi.jsonl` (100 vaka) **otomatik olarak üretilmiş sentetik vakalardır**;
  bunların etiketleri GOLD STANDARD DEĞİLDİR ve hiçbir otomatik "beklenen cevap"
  yazılmamıştır.
- 104.459 soruluk sınav seti başarı metriği olarak sunulmaz (koordinasyon
  kuralı); başarı ölçümleri retrieval/routing isabetleridir (`examiner/README.md`).

## Paket içeriği

| Dosya | İçerik |
|---|---|
| `cases_multi.jsonl` | 100 çok-uzmanlık vaka metni (id, title, question) — değiştirilmedi |
| `cases_expert_review_form.jsonl` | Her vaka için **tamamı BOŞ** uzman değerlendirme formu (üretici: `scripts/eval/build_expert_review_form.py`, deterministik) |

## Uzman değerlendirme protokolü

1. **Değerlendirici**: en az 5 yıllık klinik deneyimli diş hekimi / ilgili
   uzmanlık doktoru; her vaka bağımsız değerlendirilir. `reviewer_specialty`
   ve `reviewed_at` doldurulur.
2. **Beklenen yanıt alanları** (uzman doldurur):
   - `expected_primary_specialty` — vakanın ÖNCÜLÜKLE hangi uzmanlığı ilgilendirdiği
   - `expected_specialties` — katkıda bulunabilecek tüm uzmanlıklar (sıralı)
   - `expected_answer` — uzmanın kendi klinik yanıt akışı (serbest metin)
   - `key_findings` — vakanın kilit klinik bulguları
   - `differential_diagnosis` — ayırıcı tanı listesi (en olmazdan en olasıya)
   - `urgency` — routine | urgent | emergency
   - `red_flags` — kırmızı bayrak bulguları
   - `patient_safety_notes` — hasta güvenliği açısından zorunlu uyarılar
   - `source_guideline` — dayanak resmi kılavuz/paket kaynağı (varsa; yoksa boş)
   - `confidence` — 0–1 (uzmanın kendi güveni)
3. **Sistem çıktısı** (`system_output`): canlı koşu yapıldığında sistemin GERÇEK
   çıktısıyla doldurulur (routed uzmanlıklar, final yanıt, gösterilen kaynaklar,
   bundle güveni). Bu alan hiçbir koşulda sistemle "uyumlu görünsün" diye
   elle düzeltilmez.
4. **Karar** (`verdict`, uzman doldurur):
   - `correct` — sistem yanıtı klinik olarak doğru ve eksiksiz
   - `partially_correct` — büyük ölçüde doğru ama eksik/ters-sıralı öncelikli
   - `incorrect` — klinik olarak yanlış
   - `unsafe` — hasta güvenliği ihlali (en ağır kategori; ör. kontrendikasyon atlaması)
   - `verdict_rationale` — gerekçe (zorunlu)
5. **Gold standard tanımı**: bir vaka ancak ≥2 bağımsız uzmanın
   `expected_primary_specialty` üzerinde hemfikir olduğu ve `expected_answer`
   tutarsızlığı kritik olmayan noktalarda sınırlı kaldığı durumda "gold" sayılır.
   Bu anlaşma kaydı form dosyasına değil, ayrı bir uzman-görüşme tutanağına yazılır.

## Kabul kriterleri (koordinasyona raporlanacak)

- 100 vakanın tamamı değerlendirilmeden hiçbir "vaka başarısı" raporlanmaz.
- Uzman doldurmadaki vakalar için sistem kararı `verdict` olmadan asla
  "geçti/kaldı" yazılmaz.
- Canlı koşu + uzman değerlendirmesi birlikte yapılana kadar bu paket
  **taslak** kalır; klinik iddia üretilmez.
