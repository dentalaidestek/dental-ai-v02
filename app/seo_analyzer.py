"""SEO uyum denetimi: yüzde puanlı kontrol listesi (site + blog yazısı).

Hosting sağlayıcılarının site denetim araçları modelinde çalışır: her kontrol
'ok / uyari / hata' durumlarıyla listelenir, kategori ağırlıkları 0-100
arası tek bir uyum yüzdesine toplanır ve her eksik için Türkçe bir düzeltme
önerisi verilir.

Modül saf fonksiyonlardan oluşur: ağ çağrısı, veritabanı ya da framework
bağımlılığı yoktur. Yönetim paneli uçları (seo_web_api) ve testler doğrudan
kullanır. Olgusal alanlara (telefon/adres) dokunmaz, yalnızca denetler.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

# Türkçe harfleri de sayan kelime ayıklayıcı.
_WORD_RE = re.compile(r"[0-9A-Za-zÇĞİÖŞÜçğıöşü]+")

_TR_STOPWORDS = {
    "ve", "veya", "ile", "için", "bir", "bu", "şu", "da", "de", "mi", "mı",
    "ne", "nasıl", "daha", "en", "çok", "az", "her", "kadar", "gibi", "ama",
    "fakat", "ancak", "çünkü", "hem", "ya", "değil", "olan", "olarak", "sonra",
    "önce", "yeni", "yine", "size", "siz", "biz", "var", "yok", "the", "içinde",
    "sonrası", "öncesi", "hakkında", "nedir", "mi", "mu", "mü",
}


def _lower_tr(text: str) -> str:
    """Türkçe duyarlı küçük harf: İ -> i, I -> ı (Python .lower() ikisini de bozar)."""
    return (text or "").replace("İ", "i").replace("I", "ı").lower()


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(_lower_tr(text))


def _keyword_words(keyword: str) -> list[str]:
    return [w for w in _words(keyword) if w not in _TR_STOPWORDS and len(w) > 2]


def derive_keyword(title: str, limit: int = 3) -> str:
    """Başlıktan anlamlı ilk kelimelerden hedef anahtar kelime türet."""
    picked: list[str] = []
    for word in _keyword_words(title or ""):
        if word not in picked:
            picked.append(word)
        if len(picked) >= limit:
            break
    return " ".join(picked)


def _check(key: str, label: str, status: str, points: int, max_points: int,
           detail: str, fix: str = "") -> dict:
    return {
        "key": key,
        "label": label,
        "status": status,          # ok | warn | error
        "points": int(points),
        "max_points": int(max_points),
        "detail": detail,
        "fix": fix,
    }


def _ratio_in_text(keyword: str, text: str) -> float:
    """Anahtar kelimenin kelimelerinin metinde bulunma oranı (0-1)."""
    words = _keyword_words(keyword)
    if not words or not text:
        return 0.0
    bag = set(_words(text))
    hit = sum(1 for w in words if w in bag)
    return hit / len(words)


def _finalize(keyword: str, categories: list[dict]) -> dict:
    for cat in categories:
        cat["points"] = sum(c["points"] for c in cat["checks"])
        cat["max"] = sum(c["max_points"] for c in cat["checks"])
    total = sum(c["points"] for cat in categories for c in cat["checks"])
    max_total = sum(c["max_points"] for cat in categories for c in cat["checks"])
    score = round(100 * total / max_total) if max_total else 0
    counts = {"ok": 0, "warn": 0, "error": 0}
    for cat in categories:
        for c in cat["checks"]:
            counts[c["status"]] += 1
    if score >= 90:
        level, grade = "good", "Çok İyi"
    elif score >= 75:
        level, grade = "ok", "İyi"
    elif score >= 50:
        level, grade = "warn", "Geliştirilmeli"
    else:
        level, grade = "bad", "Zayıf"
    return {
        "score": score,
        "grade": grade,
        "level": level,            # good | ok | warn | bad
        "keyword": keyword,
        "categories": categories,
        "counts": counts,
    }


# ---------------------------------------------------------------------------
# Site (ana sayfa) denetimi.
# ---------------------------------------------------------------------------

def analyze_site(content: Optional[dict], bundle: Optional[dict] = None,
                 keyword: str = "") -> dict:
    """İçerik JSON'u (+ yayın paketi) -> 0-100 SEO uyum raporu.

    bundle verilmezse teknik kontroller 'uyarı' yarım puanla değerlendirilir
    ("yayınlayınca kesinleşir"); panel uçları hep güncel paketi üretip verir.
    """
    content = content or {}
    hero = content.get("hero") or {}
    contact = content.get("contact") or {}
    seo = content.get("seo") or {}
    services = content.get("services") or []
    hours = content.get("hours") or []
    reviews = content.get("reviews") or []

    site_name = (content.get("site_name") or "").strip()
    keyword = (keyword or site_name).strip()
    title = (seo.get("title") or "").strip()
    description = (seo.get("description") or "").strip()
    about = (content.get("about_text") or "").strip()
    hero_title = (hero.get("title") or "").strip()

    # --- Temel bilgiler (30) -------------------------------------------------
    checks = []
    if title:
        checks.append(_check("title_exists", "Sayfa başlığı (title) tanımlı", "ok", 8, 8,
                             f"Başlık: {title[:80]}{'…' if len(title) > 80 else ''}"))
    else:
        checks.append(_check("title_exists", "Sayfa başlığı (title) tanımlı", "error", 0, 8,
                             "Google sonuçlarında görünen başlık boş.",
                             "İçerik > SEO sekmesinden sayfa başlığı girin."))
    if 30 <= len(title) <= 60:
        checks.append(_check("title_len", "Başlık uzunluğu ideal aralıkta", "ok", 5, 5,
                             f"{len(title)} karakter (ideal 30-60)."))
    elif 20 <= len(title) <= 75:
        checks.append(_check("title_len", "Başlık uzunluğu ideal aralıkta", "warn", 3, 5,
                             f"{len(title)} karakter; önerilen 30-60.",
                             "Başlığı 30-60 karaktere getirin; kısa başlıklar sonuçta kesilmez."))
    else:
        checks.append(_check("title_len", "Başlık uzunluğu ideal aralıkta", "error" if title else "warn", 0, 5,
                             f"{len(title)} karakter.",
                             "Başlığı 30-60 karakter aralığına getirin."))

    ratio = _ratio_in_text(keyword, title)
    if not keyword:
        checks.append(_check("title_keyword", "Anahtar kelime başlıkta", "warn", 0, 6,
                             "Hedef anahtar kelime belirlenemedi (site adı boş).",
                             "Site adını doldurun; anahtar kelime site adından türetilir."))
    elif ratio >= 0.99:
        checks.append(_check("title_keyword", "Anahtar kelime başlıkta", "ok", 6, 6,
                             f"\"{keyword}\" başlıkta geçiyor."))
    elif ratio >= 0.5:
        checks.append(_check("title_keyword", "Anahtar kelime başlıkta", "warn", 3, 6,
                             f"\"{keyword}\" kelimelerinin bir kısmı başlıkta.",
                             "Klinik/Marka adınızı başlığın başına alın."))
    else:
        checks.append(_check("title_keyword", "Anahtar kelime başlıkta", "error", 0, 6,
                             f"\"{keyword}\" başlıkta hiç geçmiyor.",
                             "Sayfa başlığına klinik adınızı ekleyin."))
    checks.append(_check("desc_exists", "Meta açıklaması tanımlı",
                         "ok" if description else "error", 7 if description else 0, 7,
                         f"{len(description)} karakter." if description else "Meta açıklaması boş.",
                         "SEO sekmesinden 70-160 karakterlik açıklama girin."))
    if 70 <= len(description) <= 160:
        checks.append(_check("desc_len", "Meta açıklaması uzunluğu", "ok", 4, 4,
                             f"{len(description)} karakter (ideal 70-160)."))
    elif 50 <= len(description) <= 190:
        checks.append(_check("desc_len", "Meta açıklaması uzunluğu", "warn", 2, 4,
                             f"{len(description)} karakter; önerilen 70-160.",
                             "Açıklamayı 70-160 karaktere tamamlayın."))
    else:
        checks.append(_check("desc_len", "Meta açıklaması uzunluğu", "error", 0, 4,
                             f"{len(description)} karakter.",
                             "Açıklamayı 70-160 karakter aralığına getirin."))
    temel = {"key": "temel", "name": "Temel Bilgiler", "checks": checks}

    # --- İçerik (26) ---------------------------------------------------------
    checks = []
    checks.append(_check("hero_title", "Açılış başlığı (H1) dolu",
                         "ok" if hero_title else "error", 6 if hero_title else 0, 6,
                         f"H1: {hero_title[:60]}{'…' if len(hero_title) > 60 else ''}" if hero_title else "Açılış başlığı boş.",
                         "Genel sekmesinden açılış başlığı girin."))
    if len(about) >= 200:
        checks.append(_check("about_rich", "Hakkımızda metni yeterli", "ok", 8, 8,
                             f"{len(about)} karakter; tanıtım için yeterli."))
    elif len(about) >= 80:
        checks.append(_check("about_rich", "Hakkımızda metni yeterli", "warn", 4, 8,
                             f"{len(about)} karakter; biraz daha genişletilebilir (200+ önerilir).",
                             "Klinik yaklaşımınızı anlatan 3-5 cümle ekleyin."))
    else:
        checks.append(_check("about_rich", "Hakkımızda metni yeterli", "error", 0, 8,
                             f"{len(about)} karakter.",
                             "Hakkımızda metnini en az 200 karakter yapın."))
    if len(services) >= 3:
        checks.append(_check("services_min", "En az 3 hizmet listelenmiş", "ok", 6, 6,
                             f"{len(services)} hizmet seçili."))
    elif len(services) == 2:
        checks.append(_check("services_min", "En az 3 hizmet listelenmiş", "warn", 3, 6,
                             "Yalnızca 2 hizmet seçili.",
                             "Verdiğiniz ana tedavileri işaretleyin."))
    else:
        checks.append(_check("services_min", "En az 3 hizmet listelenmiş", "error", 0, 6,
                             f"{len(services)} hizmet seçili.",
                             "Hizmetler sekmesinden en az 3 tedavi seçin."))
    if len(services) >= 5:
        checks.append(_check("services_rich", "Hizmet çeşitliliği", "ok", 3, 3,
                             f"{len(services)} hizmet; arama çeşitliliği için iyi."))
    elif len(services) >= 3:
        checks.append(_check("services_rich", "Hizmet çeşitliliği", "warn", 2, 3,
                             f"{len(services)} hizmet.",
                             "5+ hizmet, uzun kuyruklu aramalarda görünme şansını artırır."))
    else:
        checks.append(_check("services_rich", "Hizmet çeşitliliği", "error", 0, 3,
                             f"{len(services)} hizmet seçili.",
                             "Hizmetler sekmesinden sunduğunuz tedavileri ekleyin."))
    checks.append(_check("reviews", "Hasta yorumu yayınlanmış",
                         "ok" if reviews else "warn", 3 if reviews else 0, 3,
                         f"{len(reviews)} yorum." if reviews else "Henüz yorum yok.",
                         "İzinli gerçek yorumlar güven sinyalidir; 1-3 yorum ekleyin."))
    icerik = {"key": "icerik", "name": "İçerik", "checks": checks}

    # --- Yerel SEO (26) ------------------------------------------------------
    checks = []
    checks.append(_check("phone", "Telefon görünür (tel: bağlantısı)",
                         "ok" if (contact.get("phone") or "").strip() else "error",
                         8 if (contact.get("phone") or "").strip() else 0, 8,
                         f"Tel: {contact.get('phone')}" if (contact.get("phone") or "").strip() else "Telefon boş.",
                         "İletişim sekmesinden telefonunuzu girin; randevu dönüşümünü artırır."))
    checks.append(_check("city", "İl bilgisi",
                         "ok" if (contact.get("city") or "").strip() else "error",
                         6 if (contact.get("city") or "").strip() else 0, 6,
                         contact.get("city") or "İl boş.",
                         "\"diş kliniği + il\" aramalarında görünmek için il bilgisini girin."))
    checks.append(_check("address", "Adres bilgisi",
                         "ok" if (contact.get("address") or "").strip() else "error",
                         6 if (contact.get("address") or "").strip() else 0, 6,
                         (contact.get("address") or "Adres boş.")[:80],
                         "Haritalar ve yerel aramalar için açık adres girin."))
    checks.append(_check("hours", "Çalışma saatleri",
                         "ok" if hours else "error", 6 if hours else 0, 6,
                         f"{len(hours)} satır." if hours else "Çalışma saati girilmemiş.",
                         "Çalışma saatlerini ekleyin; JSON-LD şemasına da işlenir."))
    yerel = {"key": "yerel", "name": "Yerel SEO", "checks": checks}

    # --- Teknik (18): yayın paketinden ---------------------------------------
    index_html = ""
    if bundle:
        index_html = bundle.get("index.html") or ""
    tech_pending = not bundle
    checks = []

    def _tech(key, label, ok, points, max_points, ok_detail, fix):
        if tech_pending:
            return _check(key, label, "warn", max_points // 2, max_points,
                          "Yayın paketi hazır değil; yayınlayınca kesinleşir.",
                          "Sitenizi yayınlayın, ardından raporu yenileyin.")
        if ok:
            return _check(key, label, "ok", points, max_points, ok_detail)
        return _check(key, label, "error", 0, max_points, ok_detail.replace("mevcut", "yok").replace("hazır", "eksik") or fix, fix)

    has_jsonld = '"@type":"Dentist"' in index_html.replace(" ", "")
    checks.append(_tech("json_ld", "Dentist yapısal verisi (JSON-LD)", has_jsonld, 5, 5,
                        "Schema.org Dentist işaretlemesi mevcut.",
                        "Yeniden yayınlayın; paket otomatik JSON-LD üretir."))
    checks.append(_tech("canonical", "Canonical bağlantısı", 'rel="canonical"' in index_html, 4, 4,
                        "Kopya içerik riskine karşı canonical etiketi var.",
                        "Yeniden yayınlayın; canonical otomatik eklenir."))
    checks.append(_tech("social_meta", "Sosyal paylaşım etiketleri (OG)", 'og:title' in index_html, 3, 3,
                        "Open Graph etiketleri mevcut.",
                        "Yeniden yayınlayın; OG etiketleri otomatik eklenir."))
    checks.append(_tech("sitemap", "sitemap.xml", "sitemap.xml" in (bundle or {}), 3, 3,
                        "sitemap.xml pakette hazır.",
                        "Yeniden yayınlayın; sitemap otomatik üretilir."))
    has_robots = "robots.txt" in (bundle or {}) and "Sitemap:" in (bundle or {}).get("robots.txt", "")
    checks.append(_tech("robots", "robots.txt", has_robots, 3, 3,
                        "robots.txt hazır ve sitemap'a bağlanmış.",
                        "Yeniden yayınlayın; robots.txt otomatik üretilir."))
    teknik = {"key": "teknik", "name": "Teknik", "checks": checks}

    return _finalize(keyword, [temel, icerik, yerel, teknik])


# ---------------------------------------------------------------------------
# Blog yazısı denetimi.
# ---------------------------------------------------------------------------

def analyze_post(title: str, body_text: str, excerpt: str = "", keyword: str = "") -> dict:
    """Yazı başlık + gövde (+ özet + hedef kelime) -> 0-100 SEO uyum raporu."""
    title = (title or "").strip()
    body = (body_text or "").strip()
    excerpt = (excerpt or "").strip()
    keyword = (keyword or "").strip() or derive_keyword(title)
    words = _words(body)
    word_count = len(words)

    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    h2_count = sum(1 for ln in lines if ln.startswith("## "))
    bullet_count = sum(1 for ln in lines if ln.startswith("- "))
    paragraphs = [ln for ln in lines if not ln.startswith(("#", "- "))]
    sentences = [s for s in re.split(r"[.!?…]+", body) if s.strip()]
    avg_sentence = round(word_count / len(sentences)) if sentences else word_count

    # --- Başlık & anahtar kelime (34) ----------------------------------------
    checks = []
    checks.append(_check("title_exists", "Başlık dolu", "ok" if title else "error",
                         6 if title else 0, 6,
                         title[:80] or "Başlık boş.", "Yazıya açıklayıcı bir başlık girin."))
    if 35 <= len(title) <= 65:
        checks.append(_check("title_len", "Başlık uzunluğu", "ok", 8, 8,
                             f"{len(title)} karakter (ideal 35-65)."))
    elif 25 <= len(title) <= 80:
        checks.append(_check("title_len", "Başlık uzunluğu", "warn", 4, 8,
                             f"{len(title)} karakter; önerilen 35-65.",
                             "Başlığı 35-65 karakter aralığına getirin."))
    else:
        checks.append(_check("title_len", "Başlık uzunluğu", "error" if title else "warn", 0, 8,
                             f"{len(title)} karakter.", "Başlığı 35-65 karakter yapın."))
    ratio = _ratio_in_text(keyword, title)
    if not keyword:
        checks.append(_check("keyword_title", "Anahtar kelime başlıkta", "warn", 0, 12,
                             "Hedef anahtar kelime belirlenemedi.",
                             "Sağdaki 'Hedef kelime' alanına anahtar kelimeyi yazın."))
    elif ratio >= 0.99:
        checks.append(_check("keyword_title", "Anahtar kelime başlıkta", "ok", 12, 12,
                             f"\"{keyword}\" başlıkta geçiyor."))
    elif ratio >= 0.5:
        checks.append(_check("keyword_title", "Anahtar kelime başlıkta", "warn", 6, 12,
                             f"\"{keyword}\" kelimelerinin bir kısmı başlıkta.",
                             "Hedef kelimeyi başlığın başına yerleştirin."))
    else:
        checks.append(_check("keyword_title", "Anahtar kelime başlıkta", "error", 0, 12,
                             f"\"{keyword}\" başlıkta geçmiyor.",
                             "Başlığı hedef kelimeyi içerecek biçimde düzenleyin."))
    first_100 = " ".join(words[:100])
    if _ratio_in_text(keyword, first_100) >= 0.99 and keyword:
        checks.append(_check("keyword_early", "Anahtar kelime girişte", "ok", 8, 8,
                             "Hedef kelime ilk paragrafta geçiyor."))
    elif keyword and _ratio_in_text(keyword, first_100) >= 0.5:
        checks.append(_check("keyword_early", "Anahtar kelime girişte", "warn", 4, 8,
                             "Hedef kelime ilk paragrafta kısmen geçiyor.",
                             "Giriş paragrafında hedef kelimeyi doğal biçimde kullanın."))
    else:
        checks.append(_check("keyword_early", "Anahtar kelime girişte", "warn", 0, 8,
                             "Hedef kelime ilk 100 kelimede yok.",
                             "Giriş paragrafında hedef kelimeyi kullanın."))
    baslik = {"key": "baslik", "name": "Başlık & Anahtar Kelime", "checks": checks}

    # --- İçerik (36) ---------------------------------------------------------
    checks = []
    if word_count >= 300:
        checks.append(_check("words_min", "Metin uzunluğu", "ok", 12, 12,
                             f"{word_count} kelime (ideal 300+)."))
    elif word_count >= 150:
        checks.append(_check("words_min", "Metin uzunluğu", "warn", 6, 12,
                             f"{word_count} kelime; önerilen 300+.",
                             "Konuyu derinleştirerek metni 300+ kelimeye çıkarın."))
    else:
        checks.append(_check("words_min", "Metin uzunluğu", "error", 0, 12,
                             f"{word_count} kelime.", "Metni en az 300 kelimeye tamamlayın."))
    if word_count >= 500:
        checks.append(_check("words_rich", "Kapsam derinliği", "ok", 6, 6,
                             f"{word_count} kelime; kapsamlı."))
    elif word_count >= 300:
        checks.append(_check("words_rich", "Kapsam derinliği", "warn", 3, 6,
                             f"{word_count} kelime.", "Sık sorular/bakım önerileri ekleyerek derinleştirin."))
    else:
        checks.append(_check("words_rich", "Kapsam derinliği", "error", 0, 6,
                             f"{word_count} kelime.",
                             "Konuyu sık sorular ve pratik önerilerle genişletin."))
    if h2_count >= 2:
        checks.append(_check("headings", "Alt başlıklar (##)", "ok", 8, 8,
                             f"{h2_count} alt başlık."))
    elif h2_count == 1:
        checks.append(_check("headings", "Alt başlıklar (##)", "warn", 4, 8,
                             "Yalnızca 1 alt başlık.",
                             "Konuyu bölümlere ayırın: her bölüme '## Başlık' yazın."))
    else:
        checks.append(_check("headings", "Alt başlıklar (##)", "error", 0, 8,
                             "Alt başlık yok.",
                             "Metne '## ' ile başlayan alt başlıklar ekleyin."))
    checks.append(_check("lists", "Madde listesi kullanımı",
                         "ok" if bullet_count >= 2 else "warn", 4 if bullet_count >= 2 else 0, 4,
                         f"{bullet_count} madde." if bullet_count else "Madde listesi yok.",
                         "Ipucu/bakım maddelerini '- ' ile listeye dönüştürün."))
    if 70 <= len(excerpt) <= 160:
        checks.append(_check("excerpt", "Özet (meta açıklama)", "ok", 6, 6,
                             f"{len(excerpt)} karakter (ideal 70-160)."))
    elif 40 <= len(excerpt) <= 200:
        checks.append(_check("excerpt", "Özet (meta açıklama)", "warn", 3, 6,
                             f"{len(excerpt)} karakter; önerilen 70-160.",
                             "Özeti 70-160 karaktere tamamlayın."))
    else:
        checks.append(_check("excerpt", "Özet (meta açıklama)", "warn", 0, 6,
                             f"{len(excerpt)} karakter.",
                             "Arama sonucunda görünecek 70-160 karakterlik özet yazın."))
    icerik = {"key": "icerik", "name": "İçerik", "checks": checks}

    # --- Yapı (12) -----------------------------------------------------------
    checks = []
    if len(paragraphs) >= 3:
        checks.append(_check("paragraphs", "Paragraf yapısı", "ok", 6, 6,
                             f"{len(paragraphs)} paragraf."))
    elif paragraphs:
        checks.append(_check("paragraphs", "Paragraf yapısı", "warn", 3, 6,
                             f"{len(paragraphs)} paragraf.",
                             "Metni okunabilir paragraflara bölün."))
    else:
        checks.append(_check("paragraphs", "Paragraf yapısı", "error", 0, 6,
                             "Paragraf yok.", "Metni boş satırlarla okunabilir paragraflara bölün."))
    if 0 < avg_sentence <= 25:
        checks.append(_check("sentence_len", "Cümle uzunluğu", "ok", 6, 6,
                             f"Ortalama {avg_sentence} kelime (ideal <= 25)."))
    elif avg_sentence <= 32:
        checks.append(_check("sentence_len", "Cümle uzunluğu", "warn", 3, 6,
                             f"Ortalama {avg_sentence} kelime.",
                             "Uzun cümleleri ikiye bölün."))
    else:
        checks.append(_check("sentence_len", "Cümle uzunluğu", "warn", 0, 6,
                             f"Ortalama {avg_sentence} kelime; çok uzun.",
                             "Cümleleri kısaltın; okunabilirlik tarama oranını artırır."))
    yapi = {"key": "yapi", "name": "Okunabilirlik & Yapı", "checks": checks}

    # --- Teknik (18) ---------------------------------------------------------
    checks = []
    from app.site_builder import slugify

    slug = slugify(title, max_len=60)
    slug_words = set(slug.split("-"))
    kw_words = _keyword_words(keyword)
    kw_in_slug = bool(kw_words) and all(any(w in s or s in w for s in slug_words) for w in kw_words)
    if kw_in_slug and 3 <= len(slug_words) <= 8:
        checks.append(_check("slug", "Adres (slug) kalitesi", "ok", 9, 9,
                             f"/blog/{slug}"))
    elif slug:
        checks.append(_check("slug", "Adres (slug) kalitesi", "warn", 5, 9,
                             f"/blog/{slug}",
                             "Başlığı sadeleştirin; adres kısa ve anahtar kelimeli olur."))
    else:
        checks.append(_check("slug", "Adres (slug) kalitesi", "error", 0, 9,
                             "Başlıktan adres üretilemedi.", "Başlığa harf/rakam içeren kelimeler yazın."))
    if word_count and keyword:
        phrase = " ".join(_words(keyword))
        text_low = " ".join(words)
        phrase_hits = text_low.count(phrase) if phrase else 0
        density = (phrase_hits * len(kw_words)) / word_count * 100 if kw_words else 0
        if 0.4 <= density <= 2.5:
            checks.append(_check("density", "Anahtar kelime yoğunluğu", "ok", 9, 9,
                                 f"%{density:.1f} (ideal 0.4-2.5)."))
        elif density < 0.4:
            checks.append(_check("density", "Anahtar kelime yoğunluğu", "warn", 5, 9,
                                 f"%{density:.1f}; hedef kelime seyrek geçiyor.",
                                 "Hedef kelimeyi alt başıklarda ve girişte doğal biçimde tekrarlayın."))
        elif density <= 3.5:
            checks.append(_check("density", "Anahtar kelime yoğunluğu", "warn", 4, 9,
                                 f"%{density:.1f}; biraz yoğun.",
                                 "Bazı tekrarları eş anlamlı ifadelerle değiştirin."))
        else:
            checks.append(_check("density", "Anahtar kelime yoğunluğu", "error", 0, 9,
                                 f"%{density:.1f}; aşırı yoğun (spam riski).",
                                 "Hedef kelime tekrarlarını azaltın."))
    else:
        checks.append(_check("density", "Anahtar kelime yoğunluğu", "warn", 0, 9,
                             "Metin ya da hedef kelime yok.",
                             "Metin yazıp hedef kelime belirleyin."))
    teknik = {"key": "teknik", "name": "Teknik", "checks": checks}

    return _finalize(keyword, [baslik, icerik, yapi, teknik])
