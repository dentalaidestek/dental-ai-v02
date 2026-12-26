"""Deterministic specialty routing: zero-provider signals first.

Mevcut altyapı sinyalleri birleştirilir (ikinci kopya kurulmaz):
- app.dental_semantics.analyze_dental_text  (kavram grafi düğümleri + uzmanlık özellikleri)
- app.dental_knowledge_graph.matched_nodes  (düğüm -> uzmanlık eşlemesi)
- app.specialists.registry anahtar kelime paketleri
- dental_rag.classify_specialties (varsa; bağımsız modül, opsiyonel import)

Amaç: soruyu SADECE gereken uzman ajanlara götürmek (maliyet/latency kontrolü).
Belirsizse en yüksek sinyalli ajan + işbirlikçileri seçilir; hiç sinyal yoksa
genel diş hekimliği ajanı devreye girer; hiçbir soru sahipsiz kalmaz.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.specialists.registry import SPECIALTIES, SpecialtySpec

_WORD = re.compile(r"[a-zçğıöşü0-9\-.:]+")

# Kavram paketi anahtarları -> ajan anahtarları (registry sahipliğinden türetilir).
_CONCEPT_TO_AGENT: dict[str, str] = {}
for _agent_key, _spec in SPECIALTIES.items():
    for _concept_key in _spec.concept_keys:
        _CONCEPT_TO_AGENT.setdefault(_concept_key, _agent_key)


def _fold(text: str) -> str:
    return " ".join((text or "").casefold().split())


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(_fold(text)))


@dataclass
class RouteTarget:
    specialty: str
    label: str
    score: float
    reasons: list[str] = field(default_factory=list)


@dataclass
class RouteDecision:
    primary: str
    targets: tuple[RouteTarget, ...]
    multi: bool


def _graph_specialties(query: str) -> dict[str, int]:
    """Kavram grafi düğümlerinden uzmanlık sinyali (provider çağrısız)."""
    scores: dict[str, int] = {}
    try:
        from app.dental_semantics import analyze_dental_text
        features = analyze_dental_text(_fold(query))
        for specialty in getattr(features, "specialties", ()) or ():
            agent_key = _CONCEPT_TO_AGENT.get(specialty)
            if agent_key:
                scores[agent_key] = scores.get(agent_key, 0) + 3
        node_ids = getattr(features, "node_ids", ()) or ()
        if node_ids:
            try:
                from app.dental_knowledge_graph import matched_nodes
                for node in matched_nodes(query):
                    raw = getattr(node, "specialty", "") or ""
                    agent_key = raw if raw in SPECIALTIES else _CONCEPT_TO_AGENT.get(raw)
                    if agent_key:
                        scores[agent_key] = scores.get(agent_key, 0) + 2
            except Exception:
                pass
    except Exception:
        pass
    return scores


def _keyword_scores(query: str) -> dict[str, tuple[int, list[str]]]:
    folded = _fold(query)
    tokens = _tokens(query)
    result: dict[str, tuple[int, list[str]]] = {}
    for key, spec in SPECIALTIES.items():
        hits: list[str] = []
        for keyword in spec.keywords:
            needle = keyword.strip().casefold()
            if not needle:
                continue
            if " " in needle or len(needle) > 5:
                if needle in folded:
                    hits.append(keyword)
            elif needle in tokens:
                hits.append(keyword)
        if hits:
            result[key] = (min(len(hits), 4), hits[:6])
    return result


def _clinical_router_scores(query: str) -> dict[str, int]:
    """dental_rag bağımsız klinik router'ı (opsiyonel; import edilemezse atlanır)."""
    try:
        from dental_rag.specialty_router import classify_specialties
        ranked = classify_specialties(clinical_notes=query, top_k=5)
        items = ranked.get("ranked") or ranked.get("specialties") or []
        scores: dict[str, int] = {}
        for item in items:
            key = item.get("specialty") or item.get("key") or ""
            score = float(item.get("score") or 0)
            if key in SPECIALTIES and score > 0:
                scores[key] = scores.get(key, 0) + min(int(score), 3)
        return scores
    except Exception:
        return {}


def route_question(question: str, *, max_targets: int = 3, min_score: float = 1.0) -> RouteDecision:
    """Soruyu uzmanlıklara yönlendir. Provider çağrısı yapılmaz."""
    query = (question or "").strip()
    if not query:
        return RouteDecision("general_dentistry", (RouteTarget(
            "general_dentistry", SPECIALTIES["general_dentistry"].label, 1.0,
            ["boş soru"]), ), False)

    totals: dict[str, float] = {}
    reasons: dict[str, list[str]] = {}

    for specialty, score in _graph_specialties(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 1.5
        reasons.setdefault(specialty, []).append(f"kavram grafi sinyali (x{score})")

    for specialty, (score, hits) in _keyword_scores(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 2.0
        reasons.setdefault(specialty, []).append("anahtar: " + ", ".join(hits[:3]))

    for specialty, score in _clinical_router_scores(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 0.5
        reasons.setdefault(specialty, []).append("klinik router sinyali")

    # Tek kelimelik çok genel sorularda kelime paketleri aşırı tetiklenmesin:
    # birden çok uzmanlık doğal olarak daha yüksek skor alır.
    ordered = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    targets: list[RouteTarget] = []
    for specialty, score in ordered:
        if score < min_score:
            break
        spec: SpecialtySpec = SPECIALTIES[specialty]
        targets.append(RouteTarget(specialty, spec.label, score,
                                   reasons.get(specialty, [])[:4]))
        if len(targets) >= max_targets:
            break
    if not targets:
        targets.append(RouteTarget("general_dentistry",
                                   SPECIALTIES["general_dentistry"].label, 1.0,
                                   ["net uzmanlık sinyali yok"]))
    primary = targets[0].specialty
    # İşbirlikçi ajan ciddi sinyal aldıysa listeye ekle (ör. endo+restoratif vaka).
    for extra in SPECIALTIES[primary].collaborators:
        if len(targets) >= max_targets:
            break
        if all(t.specialty != extra for t in targets) and totals.get(extra, 0) >= 2.0:
            targets.append(RouteTarget(extra, SPECIALTIES[extra].label,
                                       totals[extra], reasons.get(extra, ["işbirlikçi sinyali"])[:3]))
    return RouteDecision(primary, tuple(targets), len(targets) > 1)
