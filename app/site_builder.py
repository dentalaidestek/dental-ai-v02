"""Hekim web sitesi üretim hattı: prefill + AI anlatı + statik paket render.

İlkeler:
- Olgusal alanlar (telefon, adres, unvan, kurum) veritabanından kelimesi
  kelimesine kopyalanır; LLM bu alanlara ASLA dokunmaz.
- LLM yalnızca anlatı metinleri üretir: hero alt başlık, hakkımda, hizmet
  açıklamaları, SEO açıklaması, blog taslağı. AI erişilemezse şablonun
  güvenli varsayılan metinleri kullanılır; site yine kurulur.
- Paket (bundle) saf statiktir: {dosya_yolu: içerik} sözlüğü DB'de saklanır,
  sunum katmanı (site_host) olduğu gibi servis eder.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.site_web_models import SitePost, SiteProject

_TEMPLATE_DIR = Path(__file__).parent / "site_templates"

# ---------------------------------------------------------------------------
# Şablon kataloğu: dört hazır görünüm — düzen (hero, tipografi, bölüm
# kurgusu) şablon başına GERÇEKTEN farklıdır; palet yalnızca renk verir.
# ---------------------------------------------------------------------------

TEMPLATES: dict[str, dict] = {
    "klinik": {
        "id": "klinik",
        "name": "Klasik Klinik",
        "description": "Sakin ve güven veren klinik tanıtımı; yeşil-çamtonu palet, net bölümler.",
        "palette": {
            "deep": "#0c352f", "accent": "#0d7264", "accent_hover": "#0a5a4e",
            "mint": "#e7f5f1", "bg": "#ffffff", "alt": "#f3f9f7",
            "ink": "#1c2b28", "muted": "#5b6b67", "line": "#dbe8e3", "gold": "#f2b544",
        },
        # accent, beyaz düğme metniyle WCAG AA (≥4.5:1) verecek şekilde koyu.
        "hero_style": "split",
    },
    "modern": {
        "id": "modern",
        "name": "Modern Minimal",
        "description": "Lacivert-slate tonlarında sade, teknoloji odaklı modern görünüm.",
        "palette": {
            "deep": "#0f172a", "accent": "#2563eb", "accent_hover": "#1d4ed8",
            "mint": "#e8eefc", "bg": "#ffffff", "alt": "#f4f7fd",
            "ink": "#111827", "muted": "#4b5563", "line": "#d8e0ee", "gold": "#f59e0b",
        },
        "hero_style": "center",
    },
    "kisisel": {
        "id": "kisisel",
        "name": "Kişisel Marka",
        "description": "Hekim odaklı kişisel marka; sıcak nötr tonlar, serif başlıklar.",
        "palette": {
            "deep": "#3a2e2a", "accent": "#8f5a44", "accent_hover": "#7a4a38",
            "mint": "#f6efe9", "bg": "#fffdfb", "alt": "#faf5f1",
            "ink": "#2c2320", "muted": "#6b5f59", "line": "#e8ddd5", "gold": "#c9a24b",
        },
        # accent, beyaz düğme metniyle WCAG AA (≥4.5:1) verecek şekilde koyu.
        "hero_style": "personal",
    },
    "butik": {
        "id": "butik",
        "name": "Butik Karanlık",
        "description": "Koyu zemin, altın vurgulu lüks butik sunum; görsel ağırlıklı.",
        "palette": {
            "deep": "#171310", "accent": "#7a4a22", "accent_hover": "#663d1c",
            "mint": "#2b241c", "bg": "#1e1a15", "alt": "#26211b",
            "ink": "#f2ebdd", "muted": "#c3b8a3", "line": "#3b332a", "gold": "#c9a24b",
        },
        # accent, beyaz düğme metniyle WCAG AA (≥4.5:1) verecek şekilde koyu bronz.
        "hero_style": "boutique",
    },
}

# ---------------------------------------------------------------------------
# Hizmet kataloğu: hekim seçer, AI açıklamayı yazar; varsayılanlar güvenli.
# ---------------------------------------------------------------------------

SERVICE_CATALOG: list[dict] = [
    {"key": "implant", "title": "İmplant Tedavisi",
     "default": "Eksik dişlerin yerine titanyum implantlarla kalıcı ve doğal görünümlü çözümler sunuyoruz."},
    {"key": "ortodonti", "title": "Ortodonti",
     "default": "Şeffaf plak ve tel tedavileriyle hem çocuk hem yetişkin hastalarda düzgün diş dizilimi sağlıyoruz."},
    {"key": "estetik", "title": "Estetik Diş Hekimliği",
     "default": "Porselen lamineler, zirkonyum kuronlar ve bonding ile gülüşünüzü tasarlıyoruz."},
    {"key": "kanal", "title": "Kanal Tedavisi",
     "default": "Mikroskop destekli, konforlu endodontik tedavilerle dişlerinizi kurtarıyoruz."},
    {"key": "protez", "title": "Protetik Tedaviler",
     "default": "Hareketli ve sabit protezlerle çiğneme fonksiyonunu ve estetiği geri kazandırıyoruz."},
    {"key": "pedodonti", "title": "Çocuk Diş Hekimliği",
     "default": "Çocukların diş hekimi korkusunu yenmesi için oyunlaştırılmış, sabırlı yaklaşım uyguluyoruz."},
    {"key": "temizlik", "title": "Diş Temizliği ve Bakım",
     "default": "Düzenli diş taşı temizliği ve polisaj ile ağız sağlığınızı koruyoruz."},
    {"key": "periodontoloji", "title": "Diş Eti Tedavileri",
     "default": "Diş eti kanaması ve çekilmesinde erken tanı ile ilerlemeyi durduruyoruz."},
    {"key": "cerrahi", "title": "Çene Cerrahisi",
     "default": "Gömülü yirmilik dişler ve cerrahi işlemler için güvenli, planlı yaklaşım uyguluyoruz."},
    {"key": "acil", "title": "Acil Diş Hekimliği",
     "default": "Ani diş ağrısı ve travmalarda aynı gün içinde hızlı müdahale imkânı sağlıyoruz."},
]

DEFAULT_ABOUT = (
    "Hastalarımızı her ziyaretinde dinler, tedavi planını şeffaf biçimde birlikte "
    "belirleriz. Amacımız; güven veren, ölçülü ve güncel bilimsel yaklaşımla "
    "ağız ve diş sağlığınızı uzun vadede korumaktır."
)
DEFAULT_HERO_SUBTITLE = (
    "Modern donanım, dürüst tedavi planı ve konforlu bir klinik deneyimi."
)
DEFAULT_SEO_DESCRIPTION = (
    "{site_name}: {city} bölgesinde modern donanımlı diş kliniği. Randevu ve "
    "bilgi için {phone}."
)

MAX_TEXT_LEN = 4000


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


# ---------------------------------------------------------------------------
# Slug: Türkçe karakter duyarlı, güvenli, benzersizleştirilebilir.
# ---------------------------------------------------------------------------

_TR_MAP = str.maketrans({
    "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "I": "i", "İ": "i",
    "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u",
})


def slugify(value: str, max_len: int = 40) -> str:
    value = unicodedata.normalize("NFKC", (value or "").strip())
    value = value.translate(_TR_MAP).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return re.sub(r"-{2,}", "-", value)[:max_len].strip("-") or "site"


def unique_site_slug(session, base: str) -> str:
    """Kullanıcı adından türeyen kısa, benzersiz ve okunabilir slug."""
    from sqlmodel import select

    base = slugify(base)
    if not base:
        base = "site"
    candidate = base
    for attempt in range(2, 100):
        exists = session.exec(select(SiteProject).where(SiteProject.slug == candidate)).first()
        if not exists:
            return candidate
        candidate = f"{base}-{attempt}"
    return f"{base}-{_utcnow_naive().strftime('%y%m%d%H%M')}"


# ---------------------------------------------------------------------------
# Prefill: olgusal alanlar DB'den kelimesi kelimesine.
# ---------------------------------------------------------------------------

def prefill_content(
    *,
    user,
    expert_profile=None,
    clinic_profile=None,
    professional_title: Optional[str] = None,
    template_id: str = "klinik",
    service_keys: Optional[list[str]] = None,
    gallery: Optional[list[str]] = None,
) -> dict:
    """ExpertProfile/ClinicProfile'dan olgusal prefill; anlatı alanları şablon varsayılanı."""

    display_name = (user.display_name or "").strip() if user else ""
    professional_title = (professional_title or "").strip()
    titles = [t for t in (professional_title, getattr(expert_profile, "academic_title", None) or "") if t]

    clinic_name = (getattr(clinic_profile, "name", "") or "").strip() if clinic_profile else ""
    institution = (getattr(expert_profile, "institution", "") or "").strip() if expert_profile else ""
    # Tercih sırası: klinik profili adı -> uzman kurumu -> hekim adından türetme.
    site_name = clinic_name or institution or ((display_name + " Diş Kliniği") if display_name else "Diş Kliniğim")

    city = (getattr(clinic_profile, "city", "") or "").strip() if clinic_profile else ""
    district = (getattr(clinic_profile, "district", "") or "").strip() if clinic_profile else ""
    address = (getattr(clinic_profile, "address", "") or "").strip() if clinic_profile else ""
    clinic_phone = (getattr(clinic_profile, "phone", "") or "").strip() if clinic_profile else ""
    profile_phone = (getattr(expert_profile, "phone", "") or "").strip() if expert_profile else ""

    chosen = [s for s in SERVICE_CATALOG if not service_keys or s["key"] in set(service_keys)]
    if not chosen:
        chosen = SERVICE_CATALOG[:5]

    named_clinic = bool(clinic_name or institution)
    if named_clinic:
        # Gerçek bir klinik/kurum adı varsa açılışta o görünür.
        hero_title = site_name
    elif titles and display_name:
        hero_title = f"{titles[0]} {display_name}".strip()
    else:
        hero_title = site_name

    about_seed = (getattr(expert_profile, "bio", "") or "").strip() if expert_profile else ""
    institution = (getattr(expert_profile, "institution", "") or "").strip() if expert_profile else ""
    about_text = about_seed or DEFAULT_ABOUT
    if institution and about_seed and institution not in about_seed:
        about_text = f"{about_text} ({institution})"

    phone = profile_phone or clinic_phone
    email = (getattr(user, "email", "") or "").strip() if user else ""
    seo_description = DEFAULT_SEO_DESCRIPTION.format(
        site_name=site_name, city=city or "Türkiye", phone=phone or "kliniğimizi arayabilirsiniz"
    )[:300]

    content = {
        "site_name": site_name,
        "template_id": template_id,
        "hero": {
            "title": hero_title,
            "subtitle": DEFAULT_HERO_SUBTITLE,
            "cta_label": "Randevu Al",
        },
        "about_title": "Hakkımızda",
        "about_text": about_text,
        "services": [
            {"key": s["key"], "title": s["title"], "description": s["default"]}
            for s in chosen
        ],
        "hours": [
            {"days": "Pazartesi – Cuma", "time": "09:00 – 19:00"},
            {"days": "Cumartesi", "time": "10:00 – 16:00"},
        ],
        "contact": {
            "phone": phone,
            "email": email,
            "address": address,
            "city": city,
            "district": district,
        },
        "social": {"instagram": "", "whatsapp": ""},
        "reviews": [],
        "seo": {
            "title": f"{site_name} | {city or 'Diş Kliniği'}",
            "description": seo_description,
        },
        "credentials": {
            "display_name": display_name,
            "professional_title": professional_title,
            "academic_title": (getattr(expert_profile, "academic_title", "") or "").strip() if expert_profile else "",
            "institution": institution,
            "specialty": (getattr(expert_profile, "specialty", "") or "").strip() if expert_profile else "",
            "publications_text": (getattr(expert_profile, "publications_text", "") or "").strip() if expert_profile else "",
        },
        # V73: klinik görselleri — yalnız klinik sahibi sitelerde dolu kalır;
        # şablonda "Klinik Görselleri" Instagram havasında yatay kayar şerit.
        "gallery": (gallery or [])[:10],
        # has_clinic: düzenleme ekranında "Görsellerim" alanının görünürlüğü.
        "has_clinic": bool(clinic_profile),
        # V74: blog'daki show_blog tarzı anahtar — "Siteden Kaldır" görselleri
        # silmez, yalnızca sitedeki bölümü gizler; geri ekleme korunur.
        "show_gallery": True,
    }
    return content


def refresh_has_clinic(content: dict, has_clinic: bool) -> dict:
    """V74: has_clinic'i ClinicProfile'dan güncel tutar.

    V73 bayrağı yalnız site kurulurken yazıyordu; daha önce kurulmuş bir
    siteye sonradan klinik kaydı eklenince (veya V73 öncesi içeriklerde
    alan hiç yokken) editör "Görsellerim"i yanlışlıkla gizliyordu. Okuma
    ve kayıt uçları bu fonksiyonla bayrağı her seferinde tazeler.
    """
    content["has_clinic"] = bool(has_clinic)
    return content


# ---------------------------------------------------------------------------
# AI anlatı metinleri: yalnızca serbest metin alanları.
# ---------------------------------------------------------------------------

_AI_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "hero_subtitle": {"type": "STRING"},
        "about_text": {"type": "STRING"},
        "seo_description": {"type": "STRING"},
        "service_descriptions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "key": {"type": "STRING"},
                    "description": {"type": "STRING"},
                },
                "required": ["key", "description"],
            },
        },
    },
    "required": ["hero_subtitle", "about_text", "seo_description", "service_descriptions"],
}


def _clean_text(value, max_len: int = MAX_TEXT_LEN) -> str:
    value = re.sub(r"\s+", " ", (value or "")).strip()
    return value[:max_len]


def ai_enhance_content(ask_ai_fn, content: dict) -> tuple[dict, bool]:
    """LLM anlatı metinlerini günceller; olgusal alanlara dokunmaz.

    ask_ai_fn kullanılamaz veya hata verirse içerik olduğu gibi döner ve
    False döner; site kurulmaya devam eder.
    """
    if ask_ai_fn is None:
        return content, False

    service_menu = "\n".join(f"- {s['key']}: {s['title']}" for s in content["services"])
    name = content.get("site_name", "")
    city = (content.get("contact", {}) or {}).get("city", "")
    phone = (content.get("contact", {}) or {}).get("phone", "")

    prompt = f"""Bir diş kliniği web sitesi için TÜRKÇE tanıtım metinleri üret.
Klinik/hekim: {name or 'Diş kliniği'}{(' — ' + city) if city else ''}.
Bu hasta karşılama metinleri samimi, dürüst ve abartısız olmalı; tıbbi iddia
içermemeli (en iyi, garantili gibi ifadeler yasak), kanuna aykırı reklam
tıbbi vaat içermemeli. Telefon: yalnızca metinde verilen biçimiyle geçebilir.

Mevcut hizmet listesi (anahtar: başlık):
{service_menu}

Üretilecekler:
1) hero_subtitle: 1-2 cümle kısa tanıtım (maks 160 karakter).
2) about_text: 3-5 cümle hakkımızda paragrafı.
3) seo_description: maks 155 karakter meta açıklaması.
4) service_descriptions: her hizmet anahtarı için 1-2 cümle açıklama.

Yanıtı yalnızca istenen JSON şemasıyla ver."""

    try:
        raw = ask_ai_fn(prompt, response_schema=_AI_RESPONSE_SCHEMA)
        data = json.loads(raw)
    except Exception:
        return content, False

    if not isinstance(data, dict):
        return content, False

    ok = False
    subtitle = _clean_text(data.get("hero_subtitle"), 300)
    about = _clean_text(data.get("about_text"))
    seo = _clean_text(data.get("seo_description"), 300)

    if subtitle:
        content["hero"]["subtitle"] = subtitle
        ok = True
    if about and len(about) >= 80:
        content["about_text"] = about
    if seo:
        content["seo"]["description"] = seo
    if phone and phone not in (content["seo"]["description"] or ""):
        # SEO metninde telefon kaybolduysa olgusal bilgiyi geri ekle.
        content["seo"]["description"] = (seo + f" Tel: {phone}").strip()[:300]

    by_key = {}
    for item in data.get("service_descriptions") or []:
        if isinstance(item, dict) and isinstance(item.get("key"), str) and item.get("description"):
            by_key[item["key"].strip()] = _clean_text(item["description"], 600)
    for service in content["services"]:
        improved = by_key.get(service["key"])
        if improved and len(improved) >= 40:
            service["description"] = improved
            ok = True
    return content, ok


def motor_evidence_units(topic: str, *, per_specialty: int = 8) -> list[tuple[str, str]]:
    """Blog taslağı için motor kanıt birimleri: (birim, künye) listesi.

    Motor turu 5 hibrit (2027-01-02): sağlayıcı VARKEN de beyin devrede —
    LLM yazıyı Tek Bilgi Deposu'ndan gelen birimlerin ÜZERİNE yazar
    (uydurma alanı daralır); sağlayıcı YOKSA motor_draft_post zaten
    tam-motor taslağı üretir. Konu → uzmanlık yönlendirmesi + hasta dili
    genişletmesi + tur-4 sıralama kalitesi filtreleri aynı hatta çalışır.
    Depo yüklenemezse boş liste döner (hibrit sessizce salt-LLM'e düşer).
    """
    topic = _clean_text(topic, 300)
    if not topic:
        return []
    try:
        from app.specialists import knowledge_pack, routing, patient_language
        knowledge_pack.ensure_loaded()
        decision = routing.route_question(topic)
        primary = decision.primary if (decision and decision.primary) else ""
        if not primary:
            return []
        expansions = [t for t in patient_language.expand_query(topic) if t and t != topic][:3]
        items = knowledge_pack.retrieve_multi(
            primary, [topic] + expansions, top_k=per_specialty)
        units = []
        for item in items:
            statement = " ".join(((item.statement or "").strip()).split())
            if not 30 <= len(statement) <= 420:
                continue
            if statement.endswith("?"):  # soru-birimi kanıt değil (tur-4)
                continue
            src = item.source_file or item.specialty or "-"
            page = f" s.{item.source_page}" if item.source_page else ""
            units.append((statement, f"{src}{page}"))
        return units[:per_specialty]
    except Exception:
        return []


def ai_draft_post(ask_ai_fn, topic: str, site_name: str,
                  evidence: Optional[list[tuple[str, str]]] = None) -> Optional[str]:
    """Blog taslağı: konu -> 350-600 kelimelik bilgilendirici yazı.

    Hibrit (tur 5): ``evidence`` verilirse (motor kanıt birimleri) yazı bu
    birimlerin ÜZERİNE kurulur — LLM serbest uydurma yerine depo bilgisi
    yazar; künyeler Kaynaklar bölümüne girer.
    """
    if ask_ai_fn is None:
        return None
    topic = _clean_text(topic, 300)
    if not topic:
        return None
    evidence_block = ""
    if evidence:
        lines = "\n".join(f"- {stmt} [{src}]" for stmt, src in evidence[:8])
        evidence_block = f"""
YAZININ TEMELİ: aşağıdaki bilgi birimleri kliniğin bilgi deposundan
seçildi. Yazı bu birimlerin İÇERİĞİNE SADIK kalarak kurulacak; birimlerde
olmayan tıbbi iddia ekleme. Her birimi birebir kopyalama; hasta dilinde
bağla. Künyeleri yazının sonunda '## Kaynaklar' bölümünde listele.
BİLGİ BİRİMLERİ:
{lines}
"""
    prompt = f"""\"{site_name or 'Diş kliniği'}\" web sitesi için TÜRKÇE bilgilendirici
blog yazısı taslağı yaz. Konu: {topic}{evidence_block}

Kurallar: hasta bilgilendirme tonunda ol; tıbbi tavsiye yerine bilgilendirme yap,
\"hekiminize danışın\" cümlesi geçir; garantili sonuç/en iyi gibi iddialar yok;
350-600 kelime; başlıklar için satır başına \"## \" kullan; madde için \"- \" kullan."""
    try:
        text = ask_ai_fn(prompt)
    except Exception:
        return None
    text = (text or "").strip()
    return text[:20000] or None


def motor_draft_post(topic: str, site_name: str = "") -> Optional[str]:
    """Blog taslağı — MOTOR: TEK BİLGİ DEPOSU'ndan (knowledge_unified) kaynaklı.

    Gemini anahtarı olmadan da çalışır (deterministik, ağsız): konu uzmanlık
    motoruna yönlendirilir (app.specialists.routing), 114.563 birimlik tek
    depodan en ilgili bilgi birimleri alınır ve 350-600 kelimelik hasta
    bilgilendirme yazısı kurulur. ai_draft_post ile AYNI kurallara uyar:
    hasta bilgilendirme tonu, "hekiminize danışın", garantili/en iyi iddiası
    yok, ## başlık, "- " madde. Motora özgü artı: her yazı Kaynaklar bölümü
    taşır (dosya + sayfa). Depoya erişilemezse None döner (arayan taraf
    kendi hata mesajını üretir).
    """
    topic = _clean_text(topic, 300)
    if not topic:
        return None
    try:
        from app.specialists import knowledge_pack, routing
        knowledge_pack.ensure_loaded()
        decision = routing.route_question(topic)
        primary = decision.primary if (decision and decision.primary) else 'general'
        # İlk iki hedef uzmanlığın havuzları birleşir: yönlendirme tek uzmanlığa
        # saparsa (ör. 'diş eti kanaması' -> surgical_disease) doğru dalın
        # içeriği (periodontology) yine taslağa girer.
        specialties = [primary]
        for target in (getattr(decision, 'targets', None) or [])[1:2]:
            if getattr(target, 'specialty', None) and target.specialty != primary:
                specialties.append(target.specialty)
        items = []
        for spec in specialties[:2]:
            try:
                items.extend(knowledge_pack.retrieve_multi(
                    spec, [topic, f"{topic} belirtileri", f"{topic} tedavisi"], top_k=14))
            except Exception:
                continue
    except Exception:
        return None
    # Konu örtüşme filtresi: konunun anlamlı token'larıyla ortak sözcüğü
    # olmayan birim taslağa girmez (sistemik sapmayı keser).
    items_raw = list(items)
    import re as _re_top
    topic_tokens = {t for t in _re_top.findall(r'[a-zçğıöşü0-9]+', topic.casefold())
                    if len(t) >= 4}

    def _overlap(statement):
        folded = statement.casefold()
        return sum(1 for token in topic_tokens if token in folded)
    # Bibliyografik-tek, garantili iddialı VE SINAV SORUSU birimler taslağa girmez.
    banned = ('garantili', '%100 sonuç', 'kesinlikle iyileş')
    question_like = ('hangisi', 'aşağıdakilerden', 'aşağıdaki', 'doğru mu', 'yanlış mı')

    def _usable(item, strict=True):
        statement = ' '.join(((item.statement or '').strip()).split())
        if not getattr(item, 'clinical_use', True):
            return False
        if not 25 <= len(statement) <= 420:
            return False
        lowered = statement.lower()
        if statement.endswith('?') or any(word in lowered for word in banned + question_like):
            return False
        # TUR-4 DERSİ (2027-01-02): LiteraDENT KÜNYE KARTLARI ('… (dental):
        # 2 kaynak — PMID … · Dergi 2018') madde DEĞİL Kaynaklar bölümü malzemesidir;
        # sıralama değişince ince havuz yedeğiyle madde olarak sızıyorlardı.
        if 'PMID' in statement or 'kaynak —' in statement or 'kaynak—' in statement:
            return False
        if getattr(item, 'origin', 'notes') != 'notes':
            # literature/reference havuzu: hasta yazısında gövde olmaz,
            # künyesi Kaynaklar bölümünde listelenir.
            return False
        if strict:
            # yarıda kesik cümle (sonunda nokta yok) taslağa girmez
            if not statement[0].isupper() or not statement.rstrip('"\')').endswith(('.', ':', '!', ';')):
                return False
            # bozuk kodlama adayı: iki+ tek harfli token ('de', 'i', 'ş' kopukları)
            singles = [t for t in statement.split() if len(t.strip('.,;:')) == 1]
            if len(singles) >= 2:
                return False
        return True

    min_overlap = 1 if topic_tokens else 0
    items = [item for item in items if _usable(item)
             and _overlap(item.statement or '') >= min_overlap]
    if len(items) < 6:
        # ince havuz yedeği: nokta/sayı filtresi gevşer, örtüşme kalır
        extra = [item for item in items_raw if _usable(item, strict=False)
                 and _overlap(item.statement or '') >= min_overlap
                 and item not in items]
        items.extend(extra[:8])
    # örtüşme sayısına göre sırala (çok ortak sözcüklü birim öne), kararlı sıra
    items.sort(key=lambda item: -_overlap(item.statement or ''))
    # yinelenen ifadeleri ayıkla (iki havuzdan gelen aynı cümleler)
    _seen_statements: list[str] = []

    def _fresh(item):
        key = ' '.join(((item.statement or '').strip()).split())[:160]
        if key in _seen_statements:
            return False
        _seen_statements.append(key)
        return True

    items = [item for item in items if _fresh(item)][:14]
    if not items:
        return None

    import re as _re

    def _statement(item):
        text = ' '.join(((item.statement or '').strip()).split())
        text = _re.sub(r'^[^A-Za-zÇĞİÖŞÜçğıöşü]+', '', text)
        text = _re.sub(r'^[A-E]\)\s*', '', text)   # sınav seçenek harfi kalıntısı
        if len(text) > 400:  # kelime sınırında kes (yarım kelime kalmasın)
            cut = text[:400].rsplit(' ', 1)[0]
            text = cut.rstrip('.,;:') + '.'
        return text

    def _heading(item):
        raw = (item.topic or '').strip()
        raw = _re.sub(r'\.(pdf|docx?|pptx?|txt|md)\b.*$', '', raw, flags=_re.IGNORECASE)
        raw = _re.sub(r'\([^)]*\)', '', raw).replace('_', ' ')
        raw = _re.sub(r'^[\s\-–0-9.]+', '', raw).strip()
        raw = ' '.join(raw.split())
        letters = [ch for ch in raw if ch.isalpha()]
        # rakam kalıntısı veya harf oranı düşük başlık dosya adı artığıdır → konu başlığına düş
        if (len(raw) < 5 or len(letters) < max(4, len(raw) // 2)
                or any(ch.isdigit() for ch in raw)):
            return None
        return raw[:70]

    # Konu kümeleme: her bilgi birimi kendi başlığı altında madde olur.
    sections: list[tuple[str, list[str]]] = []
    for item in items:
        statement = _statement(item)
        if not statement:
            continue
        heading = _heading(item) or topic
        if heading.lower() == topic.strip().lower():
            heading = f'{heading} — temel bilgiler'
        for section_heading, bullets in sections:
            if section_heading.lower() == heading.lower():
                if statement not in bullets:
                    bullets.append(statement)
                break
        else:
            sections.append((heading, [statement]))

    lines: list[str] = []

    def _tr_lower(text):
        return text.replace('İ', 'i').replace('I', 'ı').lower()

    title = (topic.strip()[:1].upper() + topic.strip()[1:]) if topic.strip() else topic
    lines.append(f"## {title}")
    intro = (f"{site_name or 'Diş kliniğimiz'} için hazırlanan bu yazı {_tr_lower(topic)} "
             f"konusunda hastalarımızı bilgilendirmek amacıyla derlenmiştir; tıbbi tavsiye "
             "değildir. Aşağıdaki bilgiler ders notları, kılavuzlar ve yayın kaynaklı "
             "bilgi birimlerinden seçilmiştir.")
    lines.append(intro)
    used: set[str] = set()

    def _emit_sections(limit):
        for heading, bullets in sections[:limit]:
            picked = [b for b in bullets if b not in used][:5]
            if not picked:
                continue
            used.update(picked)
            lines.append(f"## {_clean_text(heading, 70) or title}")
            for bullet in picked:
                lines.append(f"- {bullet}")

    _emit_sections(3)
    # Kelime bütçesi: 350-600 hedefi; kalan birimler ek bölümde değerlendirilir.
    if len('\n'.join(lines).split()) < 350:
        _emit_sections(len(sections))
    if len('\n'.join(lines).split()) < 350:
        extra = [_statement(item) for item in items if _statement(item) not in used][:6]
        if extra:
            lines.append("## Bilmenizde fayda var")
            for bullet in extra:
                lines.append(f"- {bullet}")
    lines.append("## Sonuç")
    lines.append(f"Bu yazı {_tr_lower(topic)} konusunda genel bilgilendirme sağlar; "
                 "tedavi planınız için mutlaka hekiminize danışın.")
    lines.append("## Kaynaklar")
    seen_sources: list[str] = []
    for item in items[:6]:
        source = item.source_file or item.specialty or 'bilgi deposu'
        if item.source_page:
            source = f"{source} s.{item.source_page}"
        if source not in seen_sources:
            seen_sources.append(source)
            lines.append(f"- {source}")
    text = "\n\n".join(lines)
    return text[:20000] or None


# ---------------------------------------------------------------------------
# Basit güvenli metin -> HTML (blog gövdesi; bağımlılık eklemeden).
# ---------------------------------------------------------------------------

def render_body_html(text: str, asset_prefix: str = "") -> str:
    """Metni güvenli HTML'e çevirir. asset_prefix: site görselleri için taban yol.

    Görseller body_text içinde `![alt](asset:anahtar)` işaretiyle durur; yayın
    paketinde asset_prefix + "/g/" + anahtar adresine çözümlenir. asset_prefix
    yol önizlemede "/s/slug", özel alan adında "https://domain" olur.
    """
    import html as _html

    lines = (text or "").splitlines()
    out, bullets = [], []

    def flush_bullets():
        if bullets:
            out.append("<ul>" + "".join(f"<li>{b}</li>" for b in bullets) + "</ul>")
            bullets.clear()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_bullets()
            continue
        asset = _ASSET_MARKER_RE.match(stripped)
        if asset:
            flush_bullets()
            alt = _html.escape(asset.group(1))
            key = _html.escape(asset.group(2), quote=True)
            prefix = _html.escape(asset_prefix or "", quote=True)
            # V69: "@w80" eki → görsel genişlik yüzdesi (40-100 aralığı).
            # Genişlik yazının ortasında ayarlanabilir; küçük görseller ortalanır.
            raw_width = asset.group(3)
            width_pct = 100
            if raw_width:
                try:
                    candidate = int(raw_width)
                    if 40 <= candidate <= 100:
                        width_pct = candidate
                except ValueError:
                    pass
            margin = "0 auto" if width_pct < 100 else "0"
            out.append(
                f'<img src="{prefix}/g/{key}" alt="{alt}" loading="lazy" '
                f'style="max-width:{width_pct}%;width:{width_pct}%;height:auto;'
                f'border-radius:12px;display:block;margin:{margin}">'
            )
            continue
        if stripped.startswith("### "):
            flush_bullets()
            out.append(f"<h3>{_html.escape(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            flush_bullets()
            out.append(f"<h2>{_html.escape(stripped[3:])}</h2>")
        elif stripped.startswith("- "):
            bullets.append(_html.escape(stripped[2:]))
        else:
            flush_bullets()
            out.append(f"<p>{_html.escape(stripped)}</p>")
    flush_bullets()
    return "\n".join(out) or "<p></p>"


# ---------------------------------------------------------------------------
# Blog blokları: mobil blok editörü <-> body_text serileştirme.
#
# Blok türleri: paragraph (metin), heading (## başlık), subheading (### alt
# başlık), bullets (- madde listesi), image (site görseli). Mobil editör
# yapıyı bloklarla gönderir; sunucu body_text'e serileştirir ve geri okurken
# çözümler — tek doğru kaynak body_text kalır, web editörü değişmez.
# ---------------------------------------------------------------------------

# V69: "@w80" ekiyle genişlik yüzdeli görsel satırı (mobil editörden gelir).
_ASSET_MARKER_RE = re.compile(r"^!\[([^\]]{0,200})\]\(asset:([A-Za-z0-9._-]{1,120})(?:@w(\d{1,3}))?\)$")
_ASSET_URL_RE = re.compile(r"^/s/([a-z0-9][a-z0-9-]{0,79})/g/([A-Za-z0-9._-]{1,120})$")


def _clean_block_text(value, max_len: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:max_len]


def blocks_to_body_text(blocks) -> str:
    """Mobil editör bloklarını body_text'e serileştirir; geçersiz bloklar atlanır."""
    if not isinstance(blocks, list):
        return ""
    lines: list[str] = []
    for block in blocks[:200]:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "paragraph":
            text = _clean_block_text(block.get("text"), MAX_TEXT_LEN)
            if text:
                lines.append(text)
        elif kind == "heading":
            text = _clean_block_text(block.get("text"), 300)
            if text:
                lines.append(f"## {text}")
        elif kind == "subheading":
            text = _clean_block_text(block.get("text"), 300)
            if text:
                lines.append(f"### {text}")
        elif kind == "bullets":
            items = []
            for raw in (block.get("items") or [])[:30]:
                item = _clean_block_text(raw, 600)
                if item:
                    items.append(item)
            if items:
                lines.extend(f"- {item}" for item in items)
        elif kind == "image":
            key = asset_key_from_url(block.get("url"))
            if key:
                alt = _clean_block_text(block.get("alt"), 200)
                lines.append(f"![{alt}](asset:{key})")
    return "\n".join(lines)[:20000]


_ASSET_KEY_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}\.[A-Za-z0-9]{2,5}$")


def asset_key_from_url(url) -> str:
    """/s/{slug}/g/{anahtar} adresinden görsel anahtarını çıkarır; değilse boş.

    V76: bare anahtar da kabul edilir — ANCAK yükleme ucunun ürettiği biçimde
    (token + nokta + uzantı, örn '3f2b1c9d7e.jpg'). Uzantısız serbest kelimeler
    ('gecersiz' gibi) elenmeye devam eder. content'te gallery ANAHTAR listesi
    olarak durur; mobil editör bunu aynen geri gönderdiğinde eski kod
    '/s/.../g/...' biçimini beklediği için anahtarı çözemedi ve HERHANGİ
    bir içerik kaydı galeriyi sessizce boşaltıyordu ("kaldır/geri ekle"
    bağımsız kayıp).
    """
    text = str(url or "").strip()
    match = _ASSET_URL_RE.match(text)
    if match:
        return match.group(2)
    if _ASSET_KEY_RE.match(text):
        return text
    return ""


def gallery_keys_from_urls(values) -> list[str]:
    """Görsel URL listesini benzersiz asset anahtarlarına çevirir (maks 10).

    Hem tam görüntüleme adresini (/s/slug/g/x.jpg) hem bare asset:anahtar
    biçimini kabul eder; sıra korunur, geçersiz ve tekrar girdiler atılır.
    """
    keys: list[str] = []
    for row in (values or [])[:10] if isinstance(values, list) else []:
        text = str(row or "").strip()
        if text.startswith("asset:"):
            key = text[6:]
        else:
            key = asset_key_from_url(text)
        if key and key not in keys:
            keys.append(key)
    return keys[:10]


def parse_body_blocks(body_text: str, site_slug: str = "") -> list[dict]:
    """body_text'i mobil editör bloklarına çözümler.

    Görsel anahtarları /s/{site_slug}/g/{anahtar} görüntüleme adresine dönüşür;
    site_slug boşsa /g/{anahtar} döner (yalnızca tanı amaçlı).
    """
    blocks: list[dict] = []
    bullets: list[str] = []

    def flush_bullets():
        if bullets:
            blocks.append({"type": "bullets", "items": bullets[:]})
            bullets.clear()

    for line in (body_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            flush_bullets()
            continue
        asset = _ASSET_MARKER_RE.match(stripped)
        if asset:
            flush_bullets()
            key = asset.group(2)
            url = f"/s/{site_slug}/g/{key}" if site_slug else f"/g/{key}"
            blocks.append({"type": "image", "url": url, "alt": asset.group(1)})
            continue
        if stripped.startswith("### "):
            flush_bullets()
            blocks.append({"type": "subheading", "text": stripped[4:].strip()[:300]})
        elif stripped.startswith("## "):
            flush_bullets()
            blocks.append({"type": "heading", "text": stripped[3:].strip()[:300]})
        elif stripped.startswith("- "):
            bullets.append(stripped[2:].strip()[:600])
        else:
            flush_bullets()
            blocks.append({"type": "paragraph", "text": stripped[:MAX_TEXT_LEN]})
    flush_bullets()
    return blocks


# ---------------------------------------------------------------------------
# Statik paket render.
# ---------------------------------------------------------------------------

_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
_env.globals["render_body_html"] = render_body_html
_env.filters["quote"] = quote


def _hours_schema_spec(hours: list[dict]) -> list[dict]:
    day_map = {
        "pzt": "Monday", "sal": "Tuesday", "çar": "Wednesday", "car": "Wednesday",
        "per": "Thursday", "cum": "Friday", "cmt": "Saturday", "sat": "Saturday",
        "paz": "Sunday", "sun": "Sunday",
    }
    # Demet günler (ör. "Pazartesi – Cuma") JSON-LD için ayrıştırılamaz;
    # şemaya sadece tek gün satırları eklenir, geri kalanı sayfada görünür.
    specs = []
    for row in hours or []:
        days_low = (row.get("days") or "").lower()
        opens, closes = "", ""
        match = re.search(r"(\d{1,2}[:.]\d{2})\s*[–-]\s*(\d{1,2}[:.]\d{2})", row.get("time") or "")
        if match:
            opens = match.group(1).replace(".", ":")
            closes = match.group(2).replace(".", ":")
        days = [day_map[key] for key in day_map if key in days_low]
        if opens and closes and days:
            specs.append({"days": days, "opens": opens, "closes": closes})
    return specs


def _json_ld(content: dict, base_url: str) -> str:
    contact = content.get("contact") or {}
    data = {
        "@context": "https://schema.org",
        "@type": "Dentist",
        "name": content.get("site_name"),
        "url": base_url,
    }
    if contact.get("phone"):
        data["telephone"] = contact["phone"]
    if contact.get("address") or contact.get("city"):
        address = {"@type": "PostalAddress", "addressCountry": "TR"}
        if contact.get("address"):
            address["streetAddress"] = contact["address"]
        if contact.get("district"):
            address["addressLocality"] = contact["district"]
        elif contact.get("city"):
            address["addressLocality"] = contact["city"]
        if contact.get("city"):
            address["addressRegion"] = contact["city"]
        data["address"] = address
    specs = _hours_schema_spec(content.get("hours") or [])
    if specs:
        data["openingHoursSpecification"] = [
            {"@type": "OpeningHoursSpecification", "dayOfWeek": s["days"], "opens": s["opens"], "closes": s["closes"]}
            for s in specs
        ]
    # <script> bloğuna gömme güvenliği: tag-breakout ve satır ayırıcıları kaçışla.
    raw = json.dumps(data, ensure_ascii=False)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _xml_escape(value: str) -> str:
    return (value or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def public_base_url(content: dict, site: SiteProject) -> str:
    """Canonical taban: aktif özel domain varsa onu, yoksa /s/slug adresini kullan."""
    domain = (site.custom_domain or "").strip().lower()
    if site.domain_status == "ACTIVE" and domain:
        return f"https://{domain}"
    return f"/s/{site.slug}"


def whatsapp_href(raw: Optional[str]) -> str:
    """WhatsApp alanını tıklanabilir bağlantıya normalleştirir.

    Kullanıcı '+90 555 ...' biçiminde telefon da girebilir, hazır 'wa.me/…'
    bağlantısı da; ham telefon href'e yazılırsa tarayıcı göreli yol olarak
    çözümler ve düğme kırık olur.
    """
    value = (raw or "").strip()
    if not value:
        return ""
    lowered = value.lower()
    if lowered.startswith(("http://", "https://")):
        return value
    if lowered.startswith(("wa.me/", "api.whatsapp.com/")):
        return "https://" + value
    digits = "".join(ch for ch in value if ch.isdigit())
    if digits:
        return f"https://wa.me/{digits}"
    return value


def render_bundle(site: SiteProject, content: dict, posts: list[SitePost]) -> dict:
    """{dosya_yolu: içerik} statik paketi üretir (index, blog, sitemap, robots, 404).

    V69: content["show_blog"] False ise site sahibi blog bölümünü KALDIRMIŞTIR —
    index.html'de blog bölümü render edilmez (t Şablonu if show_blog ile), blog
    yazısı sayfaları ve sitemap girdileri de pakete girmez. Tek doğru kaynak
    content'tir; alan eksikse varsayılan True'dur (geriye dönük uyumluluk).
    """
    template_id = content.get("template_id") or site.template_id or "klinik"
    template_def = TEMPLATES.get(template_id, TEMPLATES["klinik"])
    base = public_base_url(content, site)
    show_blog = bool(content.get("show_blog", True))

    published_posts = [
        {
            "slug": p.slug,
            "title": p.title,
            "excerpt": p.excerpt or "",
            "cover_url": (f"/s/{site.slug}/g/{p.cover_asset}" if getattr(p, "cover_asset", None) else ""),
            "body_html": render_body_html(p.body_text, base),
            "published_at": p.published_at,
            "url": f"{base}/blog/{p.slug}",
        }
        for p in posts if p.status == "PUBLISHED"
    ] if show_blog else []
    published_posts.sort(key=lambda item: item["published_at"] or _utcnow_naive(), reverse=True)

    context = {
        "content": content,
        "t": template_def,
        "base": base,
        "site_slug": site.slug,
        "json_ld": _json_ld(content, base),
        "whatsapp_href": whatsapp_href((content.get("social") or {}).get("whatsapp")),
        "posts": published_posts,
        "show_blog": show_blog,
        # V73+V74: klinik görselleri — /s/{slug}/g/{anahtar} görünüm adresleriyle.
        # show_gallery False ise site sahibi bölümü KALDIRMIŞTIR (blog'daki
        # show_blog tarzı): fotoğraflar content'te korunur, bölüm render
        # edilmez; geri eklenebilir. Eski içeriklerde alan yoktur → görünür.
        "gallery": [f"/s/{site.slug}/g/{key}" for key in (content.get("gallery") or [])[:10]]
        if content.get("show_gallery", True) else [],
        "has_gallery": bool(content.get("gallery")) and content.get("show_gallery", True),
        "year": _utcnow_naive().year,
    }

    bundle: dict[str, str] = {}
    bundle["index.html"] = _env.get_template("site.html").render(**context)
    for post in published_posts:
        ctx = dict(context)
        ctx["post"] = post
        bundle[f"blog/{post['slug']}.html"] = _env.get_template("post.html").render(**ctx)

    urls = [base + "/"] + [p["url"] for p in published_posts]
    today = _utcnow_naive().strftime("%Y-%m-%d")
    sitemap_items = "\n".join(
        "  <url><loc>" + _xml_escape(u) + "</loc><lastmod>" + today + "</lastmod></url>"
        for u in urls
    )
    bundle["sitemap.xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + sitemap_items + "\n</urlset>"
    )
    bundle["robots.txt"] = "User-agent: *\nAllow: /\nSitemap: " + base + "/sitemap.xml\n"
    return bundle


# ---------------------------------------------------------------------------
# Alan adı doğrulama + RDAP müsaitlik kontrolü (anahtar gerektirmez).
# ---------------------------------------------------------------------------

_DOMAIN_RE = re.compile(r"^(?=.{3,63}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?$")


def validate_domain_name(raw: str) -> tuple[str, Optional[str]]:
    """'ad.com' -> normalize; geçersizse hata mesajı döner. Yalnız .com (ilk faz)."""
    name = (raw or "").strip().lower()
    if name.startswith("http://") or name.startswith("https://"):
        name = name.split("//", 1)[1]
    name = name.split("/", 1)[0].strip(".")
    if not name:
        return "", "Alan adı boş olamaz."
    if "@" in name:
        return "", "Alan adı e-posta değil; örn. drdemet.com gibi yazın."
    if not name.endswith(".com"):
        if "." in name and name.rsplit(".", 1)[-1].isalpha():
            return "", "İlk fazda yalnızca .com uzantılı alan adları destekleniyor."
        name = name + ".com"
    label = name[:-4]
    if not _DOMAIN_RE.match(label):
        return "", "Geçersiz alan adı: yalnızca harf, rakam ve tire kullanılabilir (başta/sonda tire olamaz)."
    return name, None


def check_domain_availability(domain: str) -> tuple[str, Optional[str]]:
    """Verisign RDAP ile .com müsaitlik kontrolü.

    Dönüş: (durum, mesaj); durum: available | taken | unknown.
    Anahtar gerektirmez; ağ hatası 'unknown' döner ve sipariş yine açılabilir.
    """
    import urllib.error
    import urllib.request

    url = "https://rdap.verisign.com/com/v1/domain/" + quote(domain)
    request = urllib.request.Request(url, headers={"Accept": "application/rdap+json", "User-Agent": "DentalAI-SiteBuilder/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=6) as response:
            if response.status == 200:
                return "taken", "Bu alan adı alınmış görünüyor."
            return "unknown", None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "available", None
        if exc.code == 429:
            return "unknown", None
        return "unknown", None
    except Exception:
        return "unknown", None
