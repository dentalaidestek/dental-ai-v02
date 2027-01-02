"""LLM Backbone — milyar-parametre akıl yürütme çekirdeği (LLM-first).

PROBLEM (kullanıcı tespiti, 2026-12): soru-anlama katmanı binlerce testle
geliştirilmiş el yapımı kurallardan oluşuyordu. Kurallar OLASI durumları
sayar; kullanıcılar sonsuz yeni ifade üretir. Sonuç: her test bir yama,
her yama yeni bir kenar vakada delik → "yetersiz kaldı".

ÇÖZÜM (bu modül): ANLAMA işini kural tablosuna değil, sağlayıcı zincirindeki
BÜYÜK MODELE devret. Kural katmanı yalnızca üç dar görevde kalır:
  1. Sözleşme doğrulama — model çıktısını tipe oturt, şartları sıkıştır;
     içeriği ASLA kendin yorumlama.
  2. Yedek — provider zinciri yanıt veremezse deterministik
     routing.route_question devreye girer; soru sahipsiz kalmaz.
  3. Bütçe denetimi — tüm çağrılar provider_budget rezervasyonuyla;
     bir soru en fazla 2 backbone çağrısı (anla + birleştir) harcar.

PARAMETRE MUHASEBESİ (dürüst):
  - Bu repo kendi milyar-parametre modelini EĞİTMEZ (GPU kümesi + milyon
    dolar + petabayt veri gerektirir; bir ürün için doğru yol değil).
  - Bunun yerine eğitilmiş büyük modeli sağlayıcı zincirinden 'kiralar'
    (study_provider hedef zinciri: GLM/Claude/GPT aileleri) ve ona TAM
    bilgi bağlamı verir.
  - İki bellek birleşir: modelin parametrik belleği (genel tıp/dil
    yeteneği, eğitimden) + 10.420 birimlik bilgi paketinin verbatim bağlamı
    (ders notu gerçekleri, kayıpsız). Tek başına hiçbiri "her şeyi bilen"
    davranış vermez; birlikte verir.

NEDEN AÇILIR-KAPANIR: SPECIALIST_BACKBONE_ENABLED=0 (varsayılan) iken
orchestrator eski deterministik akışta kalır — mevcut testler, davranış ve
API sözleşmesi bozulmadan korunur. =1 iken LLM-first akış devreye girer.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field

from app.specialists.provider import SpecialistUnavailable, extract_json_object, generate_text
from app.specialists.registry import SPECIALTIES
from app.specialists.routing import RouteDecision, RouteTarget

logger = logging.getLogger(__name__)

MAX_BACKBONE_SPECIALTIES = 4
MAX_RETRIEVAL_QUERIES = 6

INTENTS = (
    "clinical_answer",    # klinik soruya doğrudan yanıt
    "study_explain",      # konu anlatımı / ders içeriği
    "compare",            # yaklaşımları/kavramları karşılaştır
    "treatment_plan",     # tedavi planı tasarla
    "definition",         # tanım sorusu
    "exam_prep",          # sınav hazırlık / çıkmış odaklı
    "case_analysis",      # vaka analizi
    "followup_detail",    # DEVAM: önceki konuyu DAHA DETAYLI anlat
    "followup_summary",    # DEVAM: önceki konuyu KISACA özetle
    "followup_example",    # DEVAM: önceki konuya ÖRNEK/VAKA ekle
    "followup_simplify",   # DEVAM: önceki konuyu BASİT dille anlat
    "followup_alternative",  # DEVAM: önceki konunun ALTERNATİFLERİ
    "followup_safety",     # DEVAM: önceki konunun GÜVENLİK/risk boyutu
    "followup_cost",       # DEVAM: önceki konunun ÜCRET/maliyet boyutu
    "followup_continuation",  # DEVAM: önceki konunun SONRAKİ adımı/süreci
    "other",
)

_UNDERSTAND_SYSTEM = """Sen bir diş hekimliği eğitim kurumunun başasistanısın
(klinik + akademik). Görevin: öğrencinin sorusunu TEK GEÇİŞTE ANLAMAK.

20 uzmanlık anahtarı ve kapsamı:
""" + "\n".join(
    f"- {key}: {SPECIALTIES[key].label}"
    + (f" ({', '.join(SPECIALTIES[key].concept_keys[:4])})" if SPECIALTIES[key].concept_keys else "")
    for key in sorted(SPECIALTIES)
) + """

Yalnızca JSON döndür, başka hiçbir şey yazma. Alanlar:
- "intent": yukarıdaki değerlerden biri (mevcut istenen ÇIKTI neyse o).
  ÖNCE şu soruyu kendine sor: "kullanıcı benden ne istiyor?" — niyeti
  yönlendirmeden önce çözümle. YAKIN KONUŞMA verildiyse ve soru "bunu/onu/şunu"
  zamirleri ya da "anlamadım / daha detaylı / özetle / örnek ver / onun yerine /
  peki ya" gibi DEVAM ifadeleri içeriyorsa: sorunun KONUSUNU yakın konuşmadan
  ÇÖZÜMLE, intent'i followup_* olarak ver ve retrieval_queries'i ÇÖZÜMLÜ
  konunun terimleriyle kur (ör. konuşma kanal tedavisiyse ve soru "bunu
  anlamadım"ysa → "kanal tedavisi adımları ayrıntılı"). Konu konuşmadan
  çözümlenemiyorsa intent "other" ver ve clarification'a tek cümlelik
  netleştirme sorusu yaz.
- "specialties": en fazla 4 öğe; her öğe {"key": <anahtar>, "reason": <tek cümle gerekçe>,
  "confidence": 0-1}. Bu soruyu YANITLAMASI GEREKEN uzmanlar; sadece adı geçen
  değil, kavramsal olarak ilgisi olanlar da (ör. süt dişi pulpotomisi →
  pedodontics + endodontics). general_dentistry YÖNLENDİRİCİ ajandır: kendi
  ders notu paketi yoktur; yalnızca hiçbir somut uzmanlık uymuyorsa birincil
  yap, aksi halde somut uzmanlıkları ön sıraya koy.
- "retrieval_queries": en fazla 6 Türkçe arama ifadesi; bilgi tabanında hangi
  terimlerle arama yapılmalı (kullanıcının kullandığı terimler + tıpkarşılıkları,
  örn. "amputasyon pulpotomi süt dişi endikasyon"). Devam sorusunda bu sorgular
  ÇÖZÜMLÜ konuya göre kurulur (asla "anlamadım/detaylı" gibi ifadelerle değil).
- "clarification": soru gerçekten cevaplanamaz kadar belirsizse tek cümle
  netleştirme sorusu; değilse boş dize (""). Bağlamsız devam soruları
  (konusu olmayan "bunu anlat" tarzı) DAHİL.
- "language": "tr" veya "en" (yanıt dili)."""


_SYNTHESIZE_SYSTEM = """Sen diş hekimliği uzman kurulunun başkanısın. Birden fazla
uzman ajanın bağımsız değerlendirmesini TEK, tutarlı, akıcı bir yanıta dönüştür.

KURALLAR:
- Taslaklarda olmayan hiçbir klinik iddiayı ekleme; genişletme/yorum yok.
- Taslaklar çelişiyorsa çelişkiyi gizleme: "Görüş ayrılığı" başlığıyla her iki
  görüşü ve kaynak önceliği notunu koru.
- "challenger" bölümü varsa (sorgulama katmanı): hükmü "supported" olan
  itirazlar ilgili iddiayı NİTEYER (alternatifiyle birlikte sunlar); "unresolved"
  olanlar Uyarılar'a taşınır; "refuted" olanlar yanıta GİRMEZ. Sorgulama
  bölümünden yeni klinik bilgi ekleme — yalnızca niteleme/alternatif/belirsizlik
  taşır.
- Her önemli iddianın ardından köşeli etiketle kaynağını ver:
  [dosya > bölüm, s.sayı] biçiminde, taslakta verilen source alanlarından.
- "Kullanılan kaynaklar" başlıklı bir bölümle tüm kaynakları madde madde listele,
  her birinin kökenini belirt (ders notu / paylaşılan kanıt / öğrenme hafızası).
- Belirsizlik uyarılarını (caveats) yanıtın sonunda "Uyarılar" altında koru.
- Yanıt dili: Türkçe (taslaklar Türkçe değilse taslakların dili).
- Uzunluk: en fazla ~600 kelime; klinik sorular için net, doğrudan, uygulanabilir."""


@dataclass
class BackboneUnderstanding:
    """Büyük modelin tek çağrılık yorumu. İçerik modelden; biçim sözleşmeden."""
    intent: str
    specialties: list[dict] = field(default_factory=list)   # {key, reason, confidence}
    retrieval_queries: list[str] = field(default_factory=list)
    clarification: str = ""
    language: str = "tr"
    model: str = ""

    def ranked_keys(self) -> list[str]:
        return [row.get("key") for row in self.specialties
                if isinstance(row, dict) and row.get("key") in SPECIALTIES]

    def enriched_query(self, question: str) -> str:
        """Bilgi paketi erişimini besleyen zenginleştirilmiş sorgu."""
        extra = " ".join(q for q in self.retrieval_queries if q)[:800]
        return f"{question}\n{extra}" if extra else question

    def retrieval_context_queries(self, question: str) -> list[str]:
        """Erişim için sorgu LİSTESİ: sorunun kendisi + modelin arama terimleri.

        Sorgular tek metinde birleştirilmez: kapalı sınav ölçümünde birleştirme
        (enriched_query) erişim isabetini düşürüyordu — terim kapsama skoru
        sulanıyordu. Her sorgu knowledge_pack.retrieve_multi ile ayrı aranır.
        """
        queries = [question]
        for q in self.retrieval_queries:
            text = (q or "").strip()
            if text and text not in queries:
                queries.append(text)
        return queries[:MAX_RETRIEVAL_QUERIES + 1]


def backbone_enabled() -> bool:
    raw = (os.getenv("SPECIALIST_BACKBONE_ENABLED") or "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


class BackboneUnavailable(RuntimeError):
    """Backbone anlama/birleştirme adımı başarısız; deterministik yedeğe düş."""


def _clamp_str_list(value, limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if text and len(text) <= 300 and text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _parse_specialties(value) -> list[dict]:
    if not isinstance(value, list):
        return []
    out: list[dict] = []
    for row in value:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip()
        if key not in SPECIALTIES:
            continue
        reason = str(row.get("reason") or "").strip()[:240]
        try:
            confidence = max(0.0, min(1.0, float(row.get("confidence") or 0.7)))
        except (TypeError, ValueError):
            confidence = 0.7
        out.append({"key": key, "reason": reason, "confidence": confidence})
        if len(out) >= MAX_BACKBONE_SPECIALTIES:
            break
    return out


def understand(question: str, *, dialogue: str = "") -> BackboneUnderstanding:
    """Soruyu büyük modelle tek çağrıda yorumla.

    Provider zinciri hiç yanıt veremezse BackboneUnavailable fırlatılır;
    çağıran (orchestrator) deterministik routing.route_question'a düşer.
    """
    query = (question or "").strip()
    if not query:
        raise BackboneUnavailable("empty question")
    prompt_parts = [f"SORU: {query}"]
    if dialogue.strip():
        prompt_parts.append(f"YAKIN KONUŞMA (yalnızca bağlam):\n{dialogue.strip()[:3000]}")
    prompt_parts.append("Bu soruyu JSON olarak yorumla.")
    prompt = "\n\n".join(prompt_parts)
    try:
        raw, model = generate_text(system_prompt=_UNDERSTAND_SYSTEM, prompt=prompt,
                                   temperature=0.1, max_output_tokens=900,
                                   purpose="backbone:understand")
    except SpecialistUnavailable as exc:
        raise BackboneUnavailable(f"understand provider chain failed: {exc}") from exc
    try:
        data = extract_json_object(raw)
    except SpecialistUnavailable as exc:
        raise BackboneUnavailable(f"understanding json invalid: {exc}") from exc

    intent = str(data.get("intent") or "other").strip()
    if intent not in INTENTS:
        intent = "other"
    specialties = _parse_specialties(data.get("specialties"))
    if not specialties:
        # Model hiç geçerli anahtar vermedi → anlamanın kendisi başarısız sayılır.
        raise BackboneUnavailable("no valid specialty keys in understanding")
    retrieval_queries = _clamp_str_list(data.get("retrieval_queries"), MAX_RETRIEVAL_QUERIES)
    clarification = str(data.get("clarification") or "").strip()[:600]
    language = str(data.get("language") or "tr").strip().lower()[:2] or "tr"
    return BackboneUnderstanding(intent=intent, specialties=specialties,
                                 retrieval_queries=retrieval_queries,
                                 clarification=clarification, language=language,
                                 model=model)


def route_from_understanding(understanding: BackboneUnderstanding, question: str,
                             *, max_targets: int = 3) -> RouteDecision:
    """LLM yorumunu mevcut RouteDecision sözleşmesine çevirir.

    Kural katmanı burada SADECE doğrular: geçersiz anahtar ayıklanır, en az
    bir hedef garanti edilir, skorlar güventen türetilir. Yorumu yapan model.

    Sözleşme kuralı (sınav ölçümünde bulunan ölü yol): general_dentistry
    yönlendirici ajandır, kendi bilgi paketi yoktur — model onu birincil
    seçse bile listede somut uzmanlık varsa somut uzmanlık birincil alınır;
    general_dentistry işbirlikçi olarak listede kalır.
    """
    targets: list[RouteTarget] = []
    for row in understanding.specialties:
        key = row["key"]
        spec = SPECIALTIES[key]
        score = 1.0 + max(0.0, row["confidence"]) * 2.0
        reasons = []
        if row["reason"]:
            reasons.append(f"backbone: {row['reason']}")
        targets.append(RouteTarget(key, spec.label, round(score, 2), reasons))
    if not targets:
        spec = SPECIALTIES["general_dentistry"]
        targets = [RouteTarget("general_dentistry", spec.label, 1.0,
                               ["backbone yorumu uygulanamadı"])]
    if len(targets) > 1 and targets[0].specialty == "general_dentistry":
        concrete = [t for t in targets if t.specialty != "general_dentistry"]
        if concrete:
            targets = concrete + [t for t in targets if t.specialty == "general_dentistry"]
    targets = targets[:max_targets]
    return RouteDecision(targets[0].specialty, tuple(targets), len(targets) > 1)


def synthesize(question: str, drafts: list[dict], contradictions: list[dict],
               *, challenger: dict | None = None,
               challenges: list[dict] | None = None,
               responses: list[dict] | None = None) -> str:
    """Uzman taslaklarını büyük modelle TEK tutarlı yanıta dönüştür.

    challenger: sorgulama katmanı özeti
    (app.specialists.challenger.ChallengerOutcome.summary()).
    None/geçersiz ise payload öncekiyle aynı kalır — geriye uyumlu sözleşme.

    Başarısız olursa BackboneUnavailable fırlatılır; çağıran eski
    birleştirme (dikiş) akışına döner. Kaynak listesi daima korunur.
    challenges/responses (itiraz turu) opsiyoneldir; verilmeyen çağrılar
    için payload öncekiyle birebir aynı kalır.
    """
    if not drafts:
        raise BackboneUnavailable("no drafts to synthesize")
    payload = {
        "question": question,
        "drafts": [
            {"specialty": d.get("specialty"), "label": d.get("label"),
             "answer": d.get("answer"), "key_points": d.get("key_points"),
             "sources": d.get("sources"), "confidence": d.get("confidence"),
             "caveats": d.get("caveats")}
            for d in drafts
        ],
        "contradictions": [
            {"between": c.get("specialties"), "left": c.get("left"),
             "right": c.get("right"), "resolution": c.get("resolution")}
            for c in (contradictions or [])
        ],
    }
    if challenger:
        payload["challenger"] = {
            "upheld": [
                {"claim": c.get("claim"), "challenge": c.get("challenge"),
                 "alternative": c.get("alternative"), "evidence": c.get("evidence")}
                for c in challenger.get("upheld", ())],
            "unresolved": [
                {"challenge": c.get("challenge")}
                for c in challenger.get("unresolved", ())],
        }
    if challenges:
        payload["peer_challenge_round"] = {
            "note": ("Uzmanlar birbirinin iddialarını sorguladı; sentezde itirazları ve "
                     "yanıtlarını değerlendir: kabul edilen itiraz kararı değiştirebilir."),
            "objections": [
                {"challenger": c.get("challenger_label"), "target": c.get("target_label"),
                 "kind": c.get("kind_label"), "point": c.get("point"),
                 "reason": c.get("reason"), "source": c.get("source")}
                for c in challenges
            ],
            "responses": [
                {"specialty": r.get("label"), "objection_point": r.get("objection_point"),
                 "verdict": r.get("verdict"), "reason": r.get("reason"),
                 "revised_point": r.get("revised_point")}
                for r in (responses or [])
            ],
        }
    prompt = ("Aşağıdaki uzman taslaklarını tek yanıta dönüştür.\n\n"
              + json.dumps(payload, ensure_ascii=False)[:40000])
    try:
        raw, _model = generate_text(system_prompt=_SYNTHESIZE_SYSTEM, prompt=prompt,
                                    temperature=0.2, max_output_tokens=2600,
                                    purpose="backbone:synthesize")
    except SpecialistUnavailable as exc:
        raise BackboneUnavailable(f"synthesize provider chain failed: {exc}") from exc
    text = (raw or "").strip()
    if not text:
        raise BackboneUnavailable("empty synthesis")
    # Kod bloğu/kabuk artıklarını temizle; içerik modelden gelir, biçim buradan.
    if text.startswith("```"):
        text = text.strip("`").strip()
    return text
