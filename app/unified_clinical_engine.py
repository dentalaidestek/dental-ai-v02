"""[AI-MOTOR 00] Unified Clinical Engine — tek orkestratör (shadow-only).

Girdi katmanı   : voice transcript olguları + yapılandırılmış anamnez + klinik analiz
                  + FDI/hekim bulguları + görsel motor çıktıları (ClinicalEvidenceBundle)
Orkestrasyon    : doğrulama/normalizasyon (pydantic) -> uzman seçimi (route, ≤5)
                  -> TEK retrieval (kaynaklar paylaşılır) -> çoklu uzman değerlendirmesi
                  -> deterministik kaynak uygunluğu + çelişki kontrolü -> final sentez
Çıktı katmanı   : EngineResult (aday değerlendirmeler, eksik bilgiler, sorular, uyarılar,
                  kaynaklar, abstain/uncertain) + ResourceTrace (token/latency/maliyet)

Sınırlar (bağlayıcı):
- Görsel model ile LLM tek model DEĞİLDİR: görsel kanıt bağımsızdır (candidate_only
  işaretli), LLM yalnız sentez bileşenidir.
- Kesin tanı/tedavi kararı sahiplenilmez; EngineResult.physician_review_required=True.
- Hasta dosyası, diş şeması ve tedavi planına OTOMATİK YAZMA YOKTUR; bu modül DB'ye
  ve kuyruğa yazmaz.
- Feature flag DENTAL_UNIFIED_ENGINE_ENABLED varsayılan KAPALIdır; production
  API'lerine trafiği yalnızca bu flag'in arkasındaki açık katman yönlendirir.
- 20 uzman çalıştırılmaz: en fazla MAX_SPECIALIST_CEILING (5) ilgili uzman; kaynak
  bir kez getirilir ve tüm uzmanlar arasında paylaşılır.
"""
from __future__ import annotations

import os
import time
from typing import Any, Callable, Protocol

from app.clinical_evidence_bundle import (
    AssessmentStatus,
    CandidateAssessment,
    ClinicalEntryKind,
    ClinicalEvidenceBundle,
    ClinicalFact,
    EngineResult,
    EvidenceUnit,
    FactVerification,
    LiteratureEvidence,
    ProviderCall,
    ResourceTrace,
    SpecialistAssessment,
    VisionEvidence,
)
from app.unified_engine_adapters import (
    DEFAULT_MAX_SPECIALISTS,
    literature_from_references,
    specialties_from_route,
)

try:  # Tek uzmanlık listesi (ikinci liste yok).
    from dental_rag.specialty_router import SPECIALTIES as _KNOWN_SPECIALTIES
except Exception:  # pragma: no cover
    _KNOWN_SPECIALTIES = {}

FEATURE_FLAG = "DENTAL_UNIFIED_ENGINE_ENABLED"
MAX_SPECIALIST_CEILING = 5


def unified_engine_enabled() -> bool:
    """Feature flag; varsayılan KAPALI. Production trafiği otomatik yönlendirilmez."""
    return str(os.getenv(FEATURE_FLAG, "")).strip().lower() in {"1", "true", "yes", "on"}


def max_specialists_from_env() -> int:
    raw = os.getenv("DENTAL_UNIFIED_ENGINE_MAX_SPECIALISTS", str(DEFAULT_MAX_SPECIALISTS))
    try:
        return max(1, min(MAX_SPECIALIST_CEILING, int(raw)))
    except ValueError:
        return DEFAULT_MAX_SPECIALISTS


class SpecialistAgent(Protocol):
    """20 numaralı ekibin uyacağı uzman ajan protokolü (tek arayüz)."""

    specialty: str

    def assess(
        self,
        facts: list[ClinicalFact],
        vision: list[VisionEvidence],
        literature: list[LiteratureEvidence],
    ) -> SpecialistAssessment:
        ...


_SPECIALIST_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "status": {"type": "STRING", "enum": ["support", "uncertain", "abstain"]},
        "summary": {"type": "STRING"},
        "evidence": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "source_id": {"type": "STRING"},
                    "source_quote": {"type": "STRING"},
                    "note": {"type": "STRING"},
                },
                "required": ["source_id", "source_quote"],
            },
        },
        "uncertainties": {"type": "ARRAY", "items": {"type": "STRING"}},
        "contradictions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "questions": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["status", "summary"],
}


_SPECIALIST_SYSTEM_PROMPT = """Sen DentalAI birleşik klinik motorunun "{specialty}" uzman değerlendirme katmanısın.

SINIRLAR:
- Kesin tanı veya tedavi kararı verme; değerlendirme hekim onayına sunulacak ADAYDIR.
- Görsel kanıt motor çıktısıdır: candidate_only=true bulgu kesin tanı değildir; görüntüyü
  "gördüğünü" asla iddia etme.
- MODEL_GENERATED olgular hasta/hekim onaylı DEĞİLDİR; değerlendirmede bu ayrımı belirt.\n- FAMILY/OTHER_PERSON/UNKNOWN konuşmacılarını hastaya ait doğrulanmış olgu gibi yorumlama.\n- HISTORICAL güncel değildir; PLANNED yapılmış işlem değildir; NEGATED olguyu olumluya çevirme. FDI diş numarasını ve zaman damgasını koru.
- Yalnız verilen kaynaklardan birebir alıntı yap (source_id + source_quote). Kaynakta olmayan
  bilgiyle support durumu üretme; dayanak yoksa uncertain veya abstain ol.
- clinical_use=false kaynakları klinik dayanak yapma.
- Doz başlatma/kesme kararı verme; hastaya yönelik talimat verme.
- Kimlik bilgisi üretme veya tekrar etme.

ÇIKTI: yalnız istenen JSON şeması."""


class LLMSpecialistAgent:
    """Varsayılan uzman ajanı: sınırlı bir LLM çağrısı + deterministik kaynak doğrulaması.

    `ask_fn(prompt, schema) -> dict` imzası testlerde stub'lanır; canlı bağlamda
    mevcut provider altyapısına (ai_provider.ask_ai + provider_budget.reservation)
    bağlanır. Ajan kendisi ağ çağrısı yapmaz — sağlayıcı takası inject edilir.
    """

    def __init__(self, specialty: str, ask_fn: Callable[[str, dict], dict], *, label: str = ""):
        if specialty not in _KNOWN_SPECIALTIES:
            raise ValueError(f"Bilinmeyen uzmanlık: {specialty}")
        self.specialty = specialty
        self.label = label or _KNOWN_SPECIALTIES.get(specialty, specialty)
        self._ask = ask_fn

    def _build_prompt(
        self,
        facts: list[ClinicalFact],
        vision: list[VisionEvidence],
        literature: list[LiteratureEvidence],
    ) -> str:
        verified = [f for f in facts if f.verification in
                    {FactVerification.PATIENT_STATED, FactVerification.CLINICIAN_VERIFIED}]
        unverified = [f for f in facts if f.verification == FactVerification.MODEL_GENERATED]

        def render_fact(f: ClinicalFact) -> str:
            speaker = getattr(f.speaker, "value", str(f.speaker))
            state = getattr(f.data_state, "value", str(f.data_state))
            kind = getattr(f.entry_kind, "value", str(f.entry_kind))
            attribution = getattr(f.speaker_attribution, "value", str(f.speaker_attribution))
            verification_status = getattr(f.verification_status, "value", str(f.verification_status))
            uncertainty = getattr(f.uncertainty_level, "value", str(f.uncertainty_level))
            tags = [
                f"speaker={speaker}",
                f"data_state={state}",
                f"entry_kind={kind}",
                f"verification={f.verification.value}",
                f"verification_status={verification_status}",
                f"speaker_attribution={attribution}",
                f"uncertainty_level={uncertainty}",
            ]
            if f.negated or state == "NEGATED":
                tags.append("OLUMSUZ BEYAN — pozitif bulguya çevrilmez")
            if state == "HISTORICAL":
                tags.append("GEÇMİŞ — güncel durum olarak kabul edilmez")
            elif state == "PLANNED":
                tags.append("PLANLANMIŞ — yapılmış işlem olarak kabul edilmez")
            elif state == "UNKNOWN":
                tags.append("ZAMANSAL DURUM BELİRSİZ")
            if speaker == "family":
                tags.append("AİLE KONUŞMACISI — hastanın kendi beyanı değildir")
            elif speaker == "other_person":
                tags.append("DİĞER KİŞİ KONUŞMACISI — hastaya ait olgu değildir")
            elif speaker == "unknown":
                tags.append("KONUŞMACI BELİRSİZ — hastaya atfedilmez")
            if f.fdi_tooth:
                tags.append(f"FDI={f.fdi_tooth}")
            if f.timestamp:
                tags.append(f"timestamp={f.timestamp}")
            if f.source_reference:
                tags.append(f"source_reference={f.source_reference}")
            if f.uncertainty_note:
                tags.append(f"belirsizlik_notu={f.uncertainty_note}")
            if f.provenance_note:
                tags.append(f"provenance={f.provenance_note}")
            return f"- {f.field}: {f.value} | " + " | ".join(tags) + (f" | birebir alıntı: {f.quote}" if f.quote else "")

        lines: list[str] = []
        lines.append("DOĞRULANMIŞ OLGULAR (yalnız hasta/hekim doğrulama statüsü taşıyanlar):")
        if verified:
            lines.extend(render_fact(f) for f in verified)
        else:
            lines.append("- (yok)")
        if unverified:
            lines.append("ONAYSIZ / MODEL-ÇIKIMLI OLGULAR (hasta/hekim onayı değildir; ihtiyatla ele al):")
            lines.extend(render_fact(f) for f in unverified)
        if vision:
            lines.append("GÖRSEL MOTOR BULGULARI (candidate_only kesin tanı değildir):")
            for v in vision:
                lines.append(
                    f"- {v.finding_code}" + (f" (diş {v.tooth_fdi})" if v.tooth_fdi else "")
                    + (f" skor={v.score:.2f}" if isinstance(v.score, float) else "")
                    + (" [aday]" if v.candidate_only else "")
                )
        else:
            lines.append("GÖRSEL MOTOR BULGULARI: yok")
        lines.append("KAYNAKLAR (yalnız clinical_use=true kaynaklardan birebir alıntı yapabilirsin):")
        for item in literature:
            if not item.usable_for_clinical_use:
                continue
            lines.append(f"- id={item.source_id} başlık={item.title or ''}")
            for passage in item.passages:
                lines.append(f"  pasaj: {passage[:400]}")
        return _SPECIALIST_SYSTEM_PROMPT.format(specialty=self.label) + "\n\n" + "\n".join(lines)

    def assess(
        self,
        facts: list[ClinicalFact],
        vision: list[VisionEvidence],
        literature: list[LiteratureEvidence],
    ) -> SpecialistAssessment:
        payload = self._ask(self._build_prompt(facts, vision, literature), _SPECIALIST_RESPONSE_SCHEMA)
        return _validated_assessment(self.specialty, payload, literature, facts)


def _validated_assessment(
    specialty: str,
    payload: dict,
    literature: list[LiteratureEvidence],
    facts: list[ClinicalFact],
) -> SpecialistAssessment:
    """LLM çıktısını deterministik olarak doğrular (kaynak uygunluğu + güvenilirlik).

    grounded_items (voice_exam_clinical) sözleşmesiyle aynı ankorlama: source_quote
    pasajın içinde birebir geçmeli; dayanaksız support düşürülür.
    """
    payload = payload if isinstance(payload, dict) else {}
    status_raw = str(payload.get("status") or "uncertain").strip().lower()
    status = status_raw if status_raw in {"support", "uncertain", "abstain"} else "uncertain"
    summary = str(payload.get("summary") or "").strip()[:4000]
    literature_by_id = {item.source_id: item for item in literature}
    fact_ids = {fact.id for fact in facts}

    evidence: list[EvidenceUnit] = []
    for unit in (payload.get("evidence") or [])[:8]:
        if not isinstance(unit, dict):
            continue
        source_id = str(unit.get("source_id") or "").strip()[:80]
        source_quote = str(unit.get("source_quote") or "").strip()[:1800]
        source = literature_by_id.get(source_id)
        if not source or not source.usable_for_clinical_use or not source_quote:
            continue
        if not any(source_quote in passage for passage in source.passages):
            continue  # birebir alıntı değil -> dayanak reddedilir
        evidence.append(EvidenceUnit(
            source_id=source_id,
            source_quote=source_quote,
            note=str(unit.get("note") or "").strip()[:800] or None,
        ))

    if status == "support" and not evidence:
        status = "uncertain"  # kaynaksız support kabul edilmez

    questions = [str(q).strip()[:300] for q in (payload.get("questions") or [])[:8] if str(q).strip()]
    uncertainties = [str(u).strip()[:300] for u in (payload.get("uncertainties") or [])[:8] if str(u).strip()]
    contradictions = [str(c).strip()[:300] for c in (payload.get("contradictions") or [])[:8] if str(c).strip()]

    assessment = SpecialistAssessment(
        specialty=specialty,
        status=status,
        summary=summary,
        evidence=evidence,
        supported_fact_ids=[fid for fid in (payload.get("supported_fact_ids") or [])[:8]
                             if isinstance(fid, str) and fid in fact_ids],
        uncertainties=uncertainties,
        contradictions=contradictions,
        questions=questions,
    )
    if status == "abstain":
        assessment = assessment.model_copy(update={
            "evidence": [],
            "summary": summary or "Yeterli kanıt yok; motor uzak duruyor (abstain).",
        })
    return assessment


def detect_fact_contradictions(facts: list[ClinicalFact]) -> list[str]:
    """Deterministik çelişki tespiti: aynı alanda pozitif ve olumsuz beyan birlikte varsa."""
    grouped: dict[str, list[ClinicalFact]] = {}
    for fact in facts:
        grouped.setdefault(fact.field, []).append(fact)
    contradictions: list[str] = []
    for field, group in grouped.items():
        has_positive = any(not fact.negated for fact in group)
        has_negated = any(fact.negated for fact in group)
        if has_positive and has_negated and len(group) > 1:
            contradictions.append(f"Çelişkili beyan: '{field}' alanında hem olumlu hem olumsuz ifade var.")
    return contradictions


def _retrieval_query(facts: list[ClinicalFact], vision: list[VisionEvidence], specialty_keys: list[str]) -> str:
    verified_values = [
        fact.value for fact in facts
        if fact.verification in {FactVerification.PATIENT_STATED, FactVerification.CLINICIAN_VERIFIED}
        and fact.value.strip()
    ]
    parts = verified_values + [item.finding_code for item in vision]
    query = " ".join(parts[:12])
    return (query + " " + " ".join(specialty_keys)).strip()


class UnifiedClinicalEngine:
    """Tek orkestratör. Durumsuzdur; aynı girdi + aynı sağlayıcı sonuçları = aynı çıktı.

    retrieve_fn(query) -> {"references": [...]}: mevcut voice_exam_research.retrieve
    arayüzüyle uyumlu; testlerde stub'lanır. ask_fn(prompt, schema) -> dict.
    """

    def __init__(
        self,
        *,
        retrieve_fn: Callable[[str], dict] | None = None,
        ask_fn: Callable[[str, dict], dict] | None = None,
        max_specialists: int = DEFAULT_MAX_SPECIALISTS,
        specialist_agents: list[SpecialistAgent] | None = None,
    ):
        self._retrieve_fn = retrieve_fn
        self._ask_fn = ask_fn
        self._max_specialists = max(1, min(MAX_SPECIALIST_CEILING, int(max_specialists)))
        self._specialist_agents = specialist_agents

    # -- girdi doğrulama ve normalization: ClinicalEvidenceBundle zaten pydantic --
    def assess_case(self, bundle: ClinicalEvidenceBundle, *, route: dict | None = None) -> ClinicalEvidenceBundle:
        started = time.perf_counter()
        calls: list[ProviderCall] = []
        known_sources = {item.source_id for item in bundle.literature}

        # Keep non-FACT voice entries for audit/clinician display, but never feed
        # risk flags, questions or contradictions to specialist LLMs as patient facts.
        clinical_facts = [fact for fact in bundle.facts if fact.entry_kind == ClinicalEntryKind.FACT]
        special_entries = [fact for fact in bundle.facts if fact.entry_kind != ClinicalEntryKind.FACT]

        specialty_keys = specialties_from_route(route, max_specialists=self._max_specialists)
        agents = self._resolve_agents(specialty_keys)

        # 1) Tek retrieval; kaynaklar tüm uzmanlar arasında paylaşılır.
        literature = list(bundle.literature)
        retrieval_ms: float | None = None
        if self._retrieve_fn is not None:
            retrieval_started = time.perf_counter()
            try:
                result = self._retrieve_fn(
                    _retrieval_query(clinical_facts, bundle.vision, specialty_keys)
                )
                references = (result or {}).get("references") or []
                for item in literature_from_references(references):
                    if item.source_id not in known_sources:
                        literature.append(item)
                        known_sources.add(item.source_id)
            except Exception as exc:
                calls.append(ProviderCall(
                    provider="retrieval", model="voice_exam_research", purpose="clinical_evidence",
                    fallback=True, error=type(exc).__name__,
                ))
            finally:
                retrieval_ms = round((time.perf_counter() - retrieval_started) * 1000, 1)
            if not any(call.purpose == "clinical_evidence" and call.fallback for call in calls):
                calls.append(ProviderCall(
                    provider="retrieval", model="voice_exam_research", purpose="clinical_evidence",
                    latency_ms=retrieval_ms,
                ))

        # 2) Çoklu uzman değerlendirmesi (sınırlı sayıda).
        assessments: list[SpecialistAssessment] = []
        used_source_ids: set[str] = set()
        for agent in agents:
            agent_started = time.perf_counter()
            try:
                assessment = agent.assess(clinical_facts, bundle.vision, literature)
            except Exception as exc:
                assessment = SpecialistAssessment(
                    specialty=agent.specialty, status="abstain",
                    summary=f"Uzman değerlendirmesi başarısız: {type(exc).__name__}.",
                    uncertainties=["Bu uzmandan güvenilir değerlendirme alınamadı."],
                )
            latency_ms = round((time.perf_counter() - agent_started) * 1000, 1)
            if isinstance(agent, LLMSpecialistAgent):
                calls.append(ProviderCall(
                    provider="llm", model="specialist-agent", purpose=f"specialist:{agent.specialty}",
                    latency_ms=latency_ms,
                ))
            assessments.append(assessment)
            used_source_ids.update(unit.source_id for unit in assessment.evidence)

        # 3) Çelişki tespiti (deterministik + uzman raporları).
        warnings = detect_fact_contradictions(clinical_facts)
        warnings.extend(
            f"Risk flag (hekim değerlendirmesi gerekli): {item.field} — {item.value}"
            for item in special_entries if item.entry_kind == ClinicalEntryKind.RISK_FLAG
        )
        warnings.extend(
            f"Çelişki bildirimi: {item.field} — {item.value}"
            for item in special_entries if item.entry_kind == ClinicalEntryKind.CONTRADICTION
        )
        for assessment in assessments:
            warnings.extend(f"[{assessment.specialty}] {item}" for item in assessment.contradictions)

        # 4) Final sentez — kesin tanı yok; hekim onayına adaylar.
        candidates: list[CandidateAssessment] = []
        missing_information: list[str] = [
            item.value for item in special_entries
            if item.entry_kind == ClinicalEntryKind.MISSING_INFORMATION and item.value.strip()
        ]
        clarifying_questions: list[str] = [
            item.value for item in special_entries
            if item.entry_kind == ClinicalEntryKind.CLARIFICATION_QUESTION and item.value.strip()
        ]
        fact_id_index = {fact.id for fact in clinical_facts}
        for assessment in assessments:
            if not assessment.summary:
                continue
            supported = [fid for fid in assessment.supported_fact_ids if fid in fact_id_index]
            candidates.append(CandidateAssessment(
                description=assessment.summary,
                status=(
                    AssessmentStatus.SUPPORT if assessment.status == AssessmentStatus.SUPPORT and assessment.evidence
                    else AssessmentStatus.ABSTAIN if assessment.status == AssessmentStatus.ABSTAIN
                    else AssessmentStatus.UNCERTAIN
                ),
                supported_by=supported,
                cautions=[],
                open_questions=assessment.questions[:4],
            ))
            missing_information.extend(assessment.uncertainties[:4])
            clarifying_questions.extend(assessment.questions[:4])

        status = "abstain"
        if any(candidate.status == AssessmentStatus.SUPPORT for candidate in candidates):
            status = "support"
        elif candidates or clarifying_questions:
            status = "uncertain"
        engine_result = EngineResult(
            status=status,
            candidates=candidates[:6],
            missing_information=list(dict.fromkeys(missing_information))[:12],
            clarifying_questions=list(dict.fromkeys(clarifying_questions))[:8],
            warnings=list(dict.fromkeys(warnings))[:8],
            source_ids=sorted(used_source_ids),
            abstain_reason=(
                "İlgili uzmanlardan kaynaklı destek toplanamadı; motor tanı önermez."
                if status == "abstain" else None
            ),
        )

        trace = ResourceTrace(
            calls=calls,
            retrieval_ms=retrieval_ms,
            orchestration_ms=round((time.perf_counter() - started) * 1000, 1),
            total_latency_ms=round((time.perf_counter() - started) * 1000, 1),
        )

        # 5) Tam yeniden doğrulama (PII guard dahil); bu modül hiçbir yere yazmaz.
        return ClinicalEvidenceBundle.model_validate({
            **bundle.model_dump(mode="json"),
            "specialists": [a.model_dump(mode="json") for a in assessments],
            "literature": [item.model_dump(mode="json") for item in literature],
            "engine_result": engine_result.model_dump(mode="json"),
            "resource_trace": trace.model_dump(mode="json"),
        })

    def _resolve_agents(self, specialty_keys: list[str]) -> list[SpecialistAgent]:
        if self._specialist_agents is not None:
            by_specialty = {agent.specialty: agent for agent in self._specialist_agents}
            return [by_specialty[key] for key in specialty_keys if key in by_specialty]
        if self._ask_fn is None:
            return []
        return [LLMSpecialistAgent(key, self._ask_fn) for key in specialty_keys]


def run_shadow(
    bundle: ClinicalEvidenceBundle,
    *,
    legacy_result: dict | None = None,
    claude_review: dict | None = None,
    route: dict | None = None,
    engine: UnifiedClinicalEngine | None = None,
) -> dict:
    """Shadow karşılaştırması: eski akış + Claude + yeni motor; kullanıcıya yazma YOK.

    Feature flag'den bağımsızdır (yalnız test/harness çağrısıyla çalışır); production
    akışının hiçbir çıktısı değişmez. Karşılaştırma dürüstlüğü: legacy sonuç kaynaksızdır.
    """
    from app.unified_engine_adapters import from_claude_review, from_legacy_analysis

    engine = engine or UnifiedClinicalEngine()
    new_bundle = engine.assess_case(bundle, route=route)
    legacy_engine_result = from_legacy_analysis(legacy_result)
    claude_engine_result = from_claude_review(
        claude_review,
        fact_ids={fact.id for fact in bundle.facts if fact.entry_kind == ClinicalEntryKind.FACT},
    )

    def _shape(result: EngineResult) -> dict:
        return {
            "status": result.status,
            "candidate_count": len(result.candidates),
            "candidates": [candidate.description for candidate in result.candidates],
            "question_count": len(result.clarifying_questions),
            "warning_count": len(result.warnings),
            "source_count": len(result.source_ids),
            "physician_review_required": result.physician_review_required,
        }

    return {
        "case_ref": bundle.encounter.case_ref,
        "data_version": bundle.encounter.data_version,
        "feature_flag_default": False,
        "legacy": _shape(legacy_engine_result),
        "claude": _shape(claude_engine_result),
        "unified": _shape(new_bundle.engine_result or EngineResult(status="abstain", abstain_reason="yok")),
        "unified_resource_trace": new_bundle.resource_trace.model_dump(mode="json"),
        "comparison_notes": [
            "Legacy sonuç kaynak bağlamaz; unified sonuç her adayı literature source_id'ye ankreler.",
            "Claude review adayları patient_field -> fact id eşleşmesiyle ankrelenir.",
            "Motor çıktısı adaydır; kesin tanı/tedavi kararı hekim onayına bağlıdır.",
        ],
        "bundle": new_bundle,
    }


__all__ = [
    "FEATURE_FLAG",
    "LLMSpecialistAgent",
    "MAX_SPECIALIST_CEILING",
    "SpecialistAgent",
    "UnifiedClinicalEngine",
    "detect_fact_contradictions",
    "max_specialists_from_env",
    "run_shadow",
    "unified_engine_enabled",
]
