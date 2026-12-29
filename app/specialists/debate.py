"""Uzmanlar arası itiraz turu (challenge/debate round).

Kullanıcı spesifikasyonu: ajanlar birbirini sorgulamalı — "dur bir dakika,
şu da olabilir" tarzında alternatif önerilerle meslektaş değerlendirmesine
itiraz etmeli, itiraz edilen ajan da savunmalı/revize etmeli.

Akış (tümü bütçeli, bayrak kontrollü, sağlayıcı hatasında sorunsuz düşer):
1. İtiraz turu: her uzman, DİĞER uzmanların ana iddialarını görür; kendi
   bilgi paketi bağlamından dayanağı olan itirazlarını üretir
   (alternatif tanı / eksik değerlendirme / risk / yöntem itirazı).
   Ajan başına 1 sağlayıcı çağrısı; itiraz sayısı env ile sınırlı.
2. Savunma turu: itiraz alan her uzman itirazlara tek tek yanıt verir
   (kabul / kaynaklı ret / revize). Uzman başına 1 sağlayıcı çağrısı.
3. Özet: itirazlar ve yanıtlar "Tartışma notları" bölümüne dönüştürülür.

Mühendislik sınırları:
- SPECIALIST_DEBATE_ENABLED=0 (varsayılan) iken davranış öncekiyle birebir aynıdır.
- İtiraz kaynağı yalnızca itiraz eden ajanın kendi retrieval allowlist'inden kabul
  edilir (orkestratör kaynak filtresiyle aynı kural); uydurma itiraz taşınamaz.
- Bu katman bir tartışma kaydı üretir; yanıt kalitesinin arttığına dair ölçüm
  iddiası taşımaz — canlı isteklerde ayrıca ölçülmesi gerekir.
"""
from __future__ import annotations

import logging
import os

from app.specialists.knowledge_pack import retrieve as retrieve_units
from app.specialists.provider import extract_json_object, generate_text
from app.specialists.registry import specialty

logger = logging.getLogger(__name__)

_CHALLENGE_CONTRACT = (
    "İTİRAZ TURU. Meslektaş ajanların bu sorudaki ana iddiaları aşağıda. "
    "Kendi uzmanlık bakış açınla SORGULA: 'dur bir dakika, şu da olabilir mi?' "
    "Yalnızca JSON döndur: {\"objections\": [{\"target\": \"itiraz edilen uzmanlık "
    "anahtarı\", \"kind\": \"alternative|missing|risk|method\", \"point\": \"itirazının "
    "tek cümle özü\", \"reason\": \"kısa gerekçe\", \"source\": {\"file\", \"section\", \"page\"}}]}. "
    "kind: alternative=alternatif tanı/yaklaşım önerisi, missing=gözden kaçan değerlendirme, "
    "risk=risk/komplikasyon uyarısı, method=yöntem/eşik itirazı. İtirazını SADECE kendi "
    "bilgi tabanı bağlamındaki birimlere dayandır; source alanına bağlamdaki gerçek dosya/bölüm/sayfa "
    "yaz. Dayanağı olmayan itiraz üretme; itiraz edecek bir şey yoksa boş liste döndür. "
    "Hakaret/karalama değil, akademik meslektaş itirazı üret."
)

_RESPONSE_CONTRACT = (
    "SAVUNMA/REVİZE TURU. Meslektaş ajanlar senin değerlendirmene şu itirazları yaptı. "
    "Yalnızca JSON döndur: {\"responses\": [{\"objection_point\": \"yanıt verdiğin itirazın özü\", "
    "\"verdict\": \"accepted|rejected|refined\", \"reason\": \"kaynaklı gerekçe\", "
    "\"revised_point\": \"revize ettiysen yeni iddian, yoksa boş\"}]}. "
    "İtirazı kabul ediyorsan accepted, kaynağınla çürütüyorsan rejected, kısmen düzeltiyorsan "
    "refined seç. Gerekçesiz kabullenme; bilgi tabanınla çelişen itirazı kabul etme."
)

_KIND_LABELS = {
    "alternative": "alternatif öneri",
    "missing": "eksik değerlendirme",
    "risk": "risk uyarısı",
    "method": "yöntem itirazı",
}
_VERDICT_LABELS = {
    "accepted": "KABUL",
    "rejected": "RET",
    "refined": "REVİZE",
}


def debate_enabled() -> bool:
    """SPECIALIST_DEBATE_ENABLED bayrağı (varsayılan kapalı; davranış öncekiyle birebir)."""
    raw = (os.getenv("SPECIALIST_DEBATE_ENABLED") or "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def max_objections_per_agent() -> int:
    try:
        value = int(os.getenv("SPECIALIST_DEBATE_MAX_OBJECTIONS", "3"))
    except ValueError:
        value = 3
    return max(0, min(6, value))


# ---------------------------------------------------------------------------
# 1. İtiraz turu
# ---------------------------------------------------------------------------

def run_challenge_round(session, question: str, drafts: list[dict]) -> list[dict]:
    """Her uzman diğerlerinin iddialarını sorgular. Dönen liste öğesi:
    {"challenger": key, "challenger_label": ..., "target": key, "target_label": ...,
     "kind": ..., "kind_label": ..., "point": ..., "reason": ..., "source": {...}}
    Sağlayıcı hatası/JSON bozuk olsa da istisna fırlatmaz; o ajanın itirazı atlanır.
    """
    if len(drafts) < 2:
        return []  # tek ajan: tartışma tanım gereği yok
    challenges: list[dict] = []
    for challenger in drafts:
        others = [d for d in drafts if d["specialty"] != challenger["specialty"]]
        if not others:
            continue
        try:
            challenges.extend(_challenge_as(challenger, others, question, session))
        except Exception as exc:  # SpecialistUnavailable, JSON hataları — tartışma katmanı düşer
            logger.info("debate challenge skipped specialty=%s reason=%s",
                        challenger["specialty"], type(exc).__name__)
            continue
    return challenges


def _challenge_as(challenger: dict, others: list[dict], question: str, session) -> list[dict]:
    spec = specialty(challenger["specialty"])
    parts: list[str] = []
    for other in others:
        points = "\n- ".join(other.get("key_points") or [])
        parts.append(f"[{other['label']} uzmanının ana iddiaları]\n- "
                     + (points if points.strip() else "(ana iddia çıkarılamadı)"))
    others_view = "\n\n".join(parts)
    claims_query = question + " " + " ".join(
        " ".join(other.get("key_points") or []) for other in others)
    items = retrieve_units(challenger["specialty"], claims_query, top_k=10,
                           include_shared=True, runtime_session=session)
    context = "\n".join(f"- {item.as_context_line()}" for item in items) or "(kaynak yok)"
    allowlist = {(item.source_file, item.source_section, item.source_page) for item in items}
    prompt = (
        f"SORU: {question}\n\n{others_view}\n\n"
        f"SENİN BİLGİ TABANIN (itiraz dayanağı yalnızca buradan):\n{context}\n\n"
        f"{_CHALLENGE_CONTRACT}"
    )
    raw, _model = generate_text(system_prompt=spec.instructions, prompt=prompt,
                                max_output_tokens=1400,
                                purpose=f"debate-challenge:{challenger['specialty']}")
    data = extract_json_object(raw)
    valid_targets = {other["specialty"] for other in others}
    rows: list[dict] = []
    for item in (data.get("objections") or ())[:max_objections_per_agent()]:
        target = str(item.get("target") or "").strip()
        point = str(item.get("point") or "").strip()
        if target not in valid_targets or not point:
            continue  # var olmayan hedefe/boş itiraza yer yok
        kind = str(item.get("kind") or "alternative").strip().lower()
        if kind not in _KIND_LABELS:
            kind = "alternative"
        source = _validated_source(item.get("source"), allowlist)
        if source is None:
            continue  # kaynağı allowlist'te değil → uydurma itiraz taşınamaz
        target_label = next(o["label"] for o in others if o["specialty"] == target)
        rows.append({
            "challenger": challenger["specialty"],
            "challenger_label": challenger["label"],
            "target": target,
            "target_label": target_label,
            "kind": kind,
            "kind_label": _KIND_LABELS[kind],
            "point": point[:600],
            "reason": str(item.get("reason") or "").strip()[:600],
            "source": source,
        })
    return rows


def _validated_source(raw_source, allowlist: set) -> dict | None:
    """İtiraz kaynağı yalnızca challenger'ın retrieval allowlist'inden kabul edilir."""
    if not isinstance(raw_source, dict):
        return None
    key = (str(raw_source.get("file") or ""),
           str(raw_source.get("section") or ""),
           raw_source.get("page") if isinstance(raw_source.get("page"), int) else None)
    if key not in allowlist:
        return None
    return {"file": key[0], "section": key[1], "page": key[2],
            "origin": "challenger_retrieval"}


# ---------------------------------------------------------------------------
# 2. Savunma/revize turu
# ---------------------------------------------------------------------------

def run_response_round(session, question: str, drafts: list[dict],
                       challenges: list[dict]) -> list[dict]:
    """İtiraz alan her uzman tek sağlayıcı çağrısıyla yanıt verir. Dönen öğe:
    {"specialty": key, "label": ..., "objection_point": ..., "verdict": ...,
     "verdict_label": ..., "reason": ..., "revised_point": ...}
    """
    if not challenges:
        return []
    by_target: dict[str, list[dict]] = {}
    for challenge in challenges:
        by_target.setdefault(challenge["target"], []).append(challenge)
    responses: list[dict] = []
    for draft in drafts:
        objections = by_target.get(draft["specialty"]) or []
        if not objections:
            continue
        try:
            responses.extend(_respond_as(draft, objections, question, session))
        except Exception as exc:
            logger.info("debate response skipped specialty=%s reason=%s",
                        draft["specialty"], type(exc).__name__)
            continue
    return responses


def _respond_as(draft: dict, objections: list[dict], question: str, session) -> list[dict]:
    spec = specialty(draft["specialty"])
    objections_view = "\n".join(
        f"- [{o['challenger_label']}] ({o['kind_label']}) {o['point']} — gerekçe: {o['reason']}"
        for o in objections)
    claims_query = question + " " + " ".join(o["point"] for o in objections)
    items = retrieve_units(draft["specialty"], claims_query, top_k=8,
                            include_shared=True, runtime_session=session)
    context = "\n".join(f"- {item.as_context_line()}" for item in items) or "(kaynak yok)"
    own_points = "\n- ".join(draft.get("key_points") or []) or "(ana iddia çıkarılamadı)"
    prompt = (
        f"SORU: {question}\n\nSENİN ANA İDDİALARIN:\n- {own_points}\n\n"
        f"İTİRAZLAR:\n{objections_view}\n\n"
        f"SENİN BİLGİ TABANIN:\n{context}\n\n{_RESPONSE_CONTRACT}"
    )
    raw, _model = generate_text(system_prompt=spec.instructions, prompt=prompt,
                                max_output_tokens=1400,
                                purpose=f"debate-respond:{draft['specialty']}")
    data = extract_json_object(raw)
    objection_points = {o["point"] for o in objections}
    rows: list[dict] = []
    for item in (data.get("responses") or [])[:len(objections) + 1]:
        objection_point = str(item.get("objection_point") or "").strip()
        matched = _match_objection(objection_point, objection_points)
        if matched is None:
            continue  # var olmayan itiraza yanıt taşınamaz
        verdict = str(item.get("verdict") or "rejected").strip().lower()
        if verdict not in _VERDICT_LABELS:
            verdict = "rejected"
        rows.append({
            "specialty": draft["specialty"],
            "label": draft["label"],
            "objection_point": matched,
            "verdict": verdict,
            "verdict_label": _VERDICT_LABELS[verdict],
            "reason": str(item.get("reason") or "").strip()[:600],
            "revised_point": str(item.get("revised_point") or "").strip()[:600],
        })
    return rows


def _match_objection(objection_point: str, points: set[str]) -> str | None:
    """Modelin özetlediği itiraz özünü gerçek itiraza eşler (tam veya en yakın önek)."""
    if objection_point in points:
        return objection_point
    folded = " ".join(objection_point.casefold().split())
    for point in points:
        point_folded = " ".join(point.casefold().split())
        if point_folded.startswith(folded) or folded.startswith(point_folded):
            return point
    return None


# ---------------------------------------------------------------------------
# 3. Özet ve final yanıta ekleme
# ---------------------------------------------------------------------------

def debate_summary_lines(challenges: list[dict], responses: list[dict]) -> list[str]:
    """Tartışma notları için deterministik satırlar (yanıt eşleşmesi itiraz metniyle yapılır)."""
    response_by_point: dict[str, list[dict]] = {}
    for response in responses:
        response_by_point.setdefault(response["objection_point"], []).append(response)
    lines: list[str] = []
    for challenge in challenges:
        line = (f"{challenge['challenger_label']} → {challenge['target_label']} "
                f"[{challenge['kind_label']}]: {challenge['point']}"
                + (f" ({challenge['reason']})" if challenge["reason"] else ""))
        source = challenge.get("source") or {}
        if source.get("file"):
            location = source["file"]
            if source.get("section"):
                location += f" > {source['section']}"
            if source.get("page"):
                location += f", s.{source['page']}"
            line += f" [dayanak: {location}]"
        for response in response_by_point.get(challenge["point"], ()):
            line += (f" ⇒ {response['label']} yanıtı {response['verdict_label']}"
                     + (f": {response['reason']}" if response["reason"] else ""))
            if response["verdict"] == "refined" and response.get("revised_point"):
                line += f" → revize: {response['revised_point']}"
        lines.append(line)
    return lines


def append_debate_section(final_answer: str, challenges: list[dict],
                          responses: list[dict]) -> str:
    """Final cevaba 'Tartışma notları' bölümünü ekler (backbone sentezinde bölüm yoksa)."""
    lines = debate_summary_lines(challenges, responses)
    if not lines:
        return final_answer
    section = ("Uzmanlar arası itiraz turu (meslektaş sorgulaması):\n- "
               + "\n- ".join(lines)
               + "\nNot: İtirazlar ajanların kendi kaynaklarından gelir; nihai değerlendirme hekimindir.")
    if "Uzmanlar arası itiraz turu" in final_answer:
        return final_answer  # bölüm zaten varsa (backbone sentezi taşdıysa) tekrar ekleme
    return final_answer.rstrip() + "\n\n" + section


def public_debate_view(challenges: list[dict], responses: list[dict]) -> list[dict]:
    """API görünümü: taslak ham verisi hariç sadeleştirilmiş itiraz/yanıt listesi."""
    response_by_point: dict[str, list[dict]] = {}
    for response in responses:
        response_by_point.setdefault(response["objection_point"], []).append(response)
    view = []
    for challenge in challenges:
        row = {
            "challenger": challenge["challenger_label"],
            "target": challenge["target_label"],
            "kind": challenge["kind_label"],
            "point": challenge["point"],
            "responses": [
                {"specialty": r["label"], "verdict": r["verdict_label"],
                 "reason": r["reason"],
                 **({"revised_point": r["revised_point"]}
                    if r.get("revised_point") else {})}
                for r in response_by_point.get(challenge["point"], ())
            ],
        }
        view.append(row)
    return view
