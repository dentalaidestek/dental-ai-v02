"""Central orchestrator: routes questions to specialist agents and merges their drafts.

Akış (tümü bütçeli, hiçbir adım kontrolsüz değil):
1. routing.route_question — deterministik uzmanlık seçimi (provider çağrısız)
2. Her seçili uzman için specialist_draft — kendi talimatı + kendi bilgi paketi +
   paylaşılan kanıt katmanı ile bağımsız değerlendirme (1 provider çağrısı/uzman)
3. Çelişki denetimi — anahtar iddialar deterministik karşılaştırılır; çelişki şüphesi
   varsa kaynak önceliği kuralı uygulanır ve gerekirse 1 arabuluculuk çağrısı yapılır
3b. Sorgulama katmanı (SPECIALIST_CHALLENGER_ENABLED=1, opsiyonel) — birincil taslağın
   ana iddiaları bağımsız bir SORGULAYICI ajanla sınanır ("dur bir dakika, şu da
   olabilir"), itirazlar HAKEM ajanla kanıt bağlamına karşı hükme bağlanır.
   Tartışma cevaba yeni bilgi EKLEMEZ; yalnızca iddiaları niteleyip alternatif
   sunar veya belirsizlik işaretler. En fazla 2 sağlayıcı çağrısı; hata olursa
   tartışmasız akışa dönülür.
4. Final cevap — birincil uzmanın yapısı korunur, diğer uzmanların katkıları eklenir,
   her iddia kaynak dosya/bölüm/sayfa ile etiketlenir
5. SpecialistConsultation kaydı (denetlenebilirlik)
"""
from __future__ import annotations

import json
import logging
import os

from app.specialists import knowledge_pack
from app.specialists.challenger import answer_notes as challenger_answer_notes
from app.specialists.challenger import challenger_enabled
from app.specialists.challenger import warn_caveats as challenger_warn_caveats
from app.specialists import debate as debate_module
from app.specialists.provider import SpecialistUnavailable, agents_enabled, extract_json_object, generate_text
from app.specialists.registry import SPECIALTIES, specialty
from app.specialists.routing import RouteDecision, RouteTarget, route_question


def _signalless_probe_enabled() -> bool:
    """Sinyalsiz soru sondası anahtarı (varsayılan AÇIK, kill-switch korunur)."""
    raw = (os.getenv("SPECIALIST_SIGNALLESS_PROBE") or "1").strip().lower()
    return raw in ("", "1", "true", "yes", "on")

logger = logging.getLogger(__name__)

_DRAFT_CONTRACT = (
    "Yalnızca JSON döndür. Alanlar: answer (kullanıcıya verilecek uzman değerlendirmesi, "
    "kaynak etiketleriyle), key_points (ayrıştırılmış ana iddia listesi, her biri tek cümle), "
    "sources (kullandığın kaynakların {\"file\",\"section\",\"page\",\"origin\"} listesi), "
    "confidence (0-1 arası sayı), caveats (belirsizlik/eksik kaynak uyarıları listesi). "
    "Bilgi tabanında olmayan iddiayı kesin bilgi gibi yazma; caveat olarak işaretle."
)


def _build_context(specialty_key: str, queries, runtime_session,
                   *, retrieved_items: list | None = None) -> tuple[str, list[dict], list]:
    """Sorguları ayrı arar; önceden getirilmiş birim verilirse ikinci retrieval yapmaz.

    Üçüncü dönüş değeri retrieval'in döndürdüğü KnowledgeItem listesidir; bilgi
    düzeyi çelişki tespiti (madde ③) ve kaynak seviyesi (madde ⑦) bunları kullanır.
    """
    items = retrieved_items if retrieved_items is not None else knowledge_pack.retrieve_multi(
        specialty_key, queries, top_k=12, include_shared=True,
        runtime_session=runtime_session
    )
    lines = [item.as_context_line() for item in items]
    context = "\n".join(f"- {line}" for line in lines) or "(bu uzmanlık için pakette kaynak bulunamadı)"
    # Bibliographic-only records remain visible as related references, but
    # cannot support clinical claims or enter the evidence citation allowlist.
    citations = [item.citation() for item in items if item.clinical_use]
    return context, citations, items


def specialist_draft(specialty_key: str, question: str, runtime_session=None,
                     *, retrieval_queries: list[str] | None = None,
                     retrieved_items: list | None = None) -> dict:
    """Bir uzman ajanın bağımsız değerlendirmesi.

    question: kullanıcıya gösterilen asıl soru (taslak promptuna aynen girer).
    retrieval_queries: bilgi paketi erişiminde kullanılacak sorgular; None ise
    [question] kullanılır. Backbone açıkken modelin ürettiği arama terimleri
    buraya gelir — soru metnini kirletmez, erişimi besler.
    """
    spec = specialty(specialty_key)
    context, citations, _items = _build_context(
        specialty_key, retrieval_queries or [question], runtime_session,
        retrieved_items=retrieved_items,
    )
    return _draft_from_context(specialty_key, question, context, citations)


def _draft_from_context(specialty_key: str, question: str,
                        context: str, citations: list[dict]) -> dict:
    """Sağlayıcı çağrısını yapar; bağlam önceden kurulmuş olmalı.

    Bölünme sebebi: answer_question bağlamı kendisi kurup BOŞ bağlamda
    (hiç kaynak çıkmadığında) sağlayıcı çağrısını atlayabilsin — sınav
    ölçümünde bilgi paketi olmayan hedefler için çağrı/süre israfı bulundu.
    """
    spec = specialty(specialty_key)
    system_prompt = spec.instructions
    prompt = (
        f"SORU: {question}\n\nBİLGİ TABANI (klinik güven hiyerarşisi: official > systematic > level_1 > reference > course_notes; bibliographic-only kayıtlar klinik kanıt değildir):\n"
        f"{context}\n\n{_DRAFT_CONTRACT}"
    )
    raw, model = generate_text(system_prompt=system_prompt, prompt=prompt,
                               max_output_tokens=2200, purpose=f"draft:{specialty_key}")
    data = extract_json_object(raw)
    answer = str(data.get("answer") or "").strip()
    if not answer:
        raise SpecialistUnavailable("empty specialist draft")
    key_points = [str(x).strip() for x in (data.get("key_points") or []) if str(x).strip()][:10]
    sources = citations[:10]
    extra_sources = data.get("sources")
    if isinstance(extra_sources, list):
        # Modelin uydurduğu/bağlam dışı kaynakları kabul etme; yalnız retrieval
        # allowlist'indeki tam dosya-bölüm-sayfa üçlüsü kullanılabilir.
        allowed = {(s.get("file"), s.get("section"), s.get("page")) for s in citations}
        seen = {(s.get("file"), s.get("section"), s.get("page")) for s in sources}
        for row in extra_sources:
            if isinstance(row, dict) and row.get("file"):
                key = (row.get("file"), row.get("section"), row.get("page"))
                if key in allowed and key not in seen:
                    sources.append(row)
                    seen.add(key)
    try:
        confidence = max(0.0, min(1.0, float(data.get("confidence") or 0.5)))
    except (TypeError, ValueError):
        confidence = 0.5
    caveats = [str(x).strip() for x in (data.get("caveats") or []) if str(x).strip()][:5]
    return {
        "specialty": specialty_key,
        "label": spec.label,
        "answer": answer,
        "key_points": key_points,
        "sources": sources[:12],
        "confidence": confidence,
        "caveats": caveats,
        "model": model,
    }


def _claim_tokens(text: str) -> set[str]:
    lowered = " ".join((text or "").casefold().split())
    return set(lowered.replace("(", " ").replace(")", " ").replace(",", " ").split())


def detect_contradictions(drafts: list[dict]) -> list[dict]:
    """Deterministik çelişki adayı tespiti: aynı konu terimlerini paylaşan zıt yönlü iddialar."""
    contradictions: list[dict] = []
    negations = ("değil", "yapılmamalı", "uygulanmaz", "kontrendike", "sakıncalı",
                 "kaçınılmalı", "yanlış", "imkansız", "olmaz")
    for i in range(len(drafts)):
        for j in range(i + 1, len(drafts)):
            left, right = drafts[i], drafts[j]
            for lp in left.get("key_points", ()):
                lp_tokens = _claim_tokens(lp)
                if not lp_tokens:
                    continue
                lp_negative = any(word in lp for word in negations)
                for rp in right.get("key_points", ()):
                    rp_tokens = _claim_tokens(rp)
                    overlap = lp_tokens & rp_tokens
                    if len(overlap) < 3:
                        continue
                    rp_negative = any(word in rp for word in negations)
                    if lp_negative != rp_negative and len(overlap) >= 4:
                        contradictions.append({
                            "specialties": [left["specialty"], right["specialty"]],
                            "left": lp, "right": rp,
                            "shared_terms": sorted(overlap)[:8],
                            "note": "zıt yönlü iddialar aynı terim kümesini paylaşıyor",
                        })
    return contradictions[:6]


def _resolve_with_source_precedence(contradictions: list[dict], drafts: list[dict]) -> list[dict]:
    """Çelişki çözüm önceliği (madde ⑦ klinik güven ekseni + eğitim kökeni):

    1) Klinik kanıt seviyesi (grading): resmi kılavuz > sistematik derleme >
       düzey-1 > referans > ders notu — taslağın kaynak DOSYALARI paketten
       seviyelenir.
    2) Eşitlikte eğitim kökeni: ders notu > runtime > paylaşılan.

    Bu çözüm OTOMATİK karar üretmez; yanıt metnine hangi görüşün esas
    alındığına dair not düşer (hekim onayı delegasyonu yoktur).
    """
    from app.specialists import grading
    resolutions: list[dict] = []
    origin_rank = {"notes": 3, "runtime": 2, "shared": 1}
    for conflict in contradictions:
        scores: dict[str, tuple[int, int]] = {}
        for draft in drafts:
            if draft["specialty"] not in conflict["specialties"]:
                continue
            tier, tier_rank = grading.resolve_tier_precedence(
                [str(source.get("file") or "") for source in draft.get("sources", ())])
            origin = max((origin_rank.get(source.get("origin"), 0)
                          for source in draft.get("sources", ())), default=0)
            scores[draft["specialty"]] = (tier_rank, origin)
        preferred = None
        if scores:
            preferred = min(scores, key=scores.get)
            best_tier_rank = scores[preferred][0]
            tier_name = grading.TIER_LABELS.get(
                next((t for t in grading.TIERS if grading.tier_rank(t) == best_tier_rank), ""),
                "bilinmeyen")
            conflict["resolution"] = (
                f"Kaynak önceliği kuralı uygulandı: '{preferred}' ajanının değerlendirmesi "
                f"(en güçlü kaynak seviyesi: {tier_name}) esas alındı; farklı klinik "
                "yaklaşım olabilir ve karar hekimindir.")
        else:
            conflict["resolution"] = "Çelişki çözülemedi; her iki görüş de ayrı ayrı sunuldu."
        conflict["resolution_tier"] = preferred
        resolutions.append(conflict)
    return resolutions


def answer_question(session, owner_user_id: int, question: str,
                    *, max_targets: int = 3, dialogue: str = "",
                    vision_evidence: list | None = None) -> dict:
    """Orkestratör ana girdi noktası. Returns tam yapılandırılmış yanıt dict'i.

    Backbone (SPECIALIST_BACKBONE_ENABLED=1): soru önce büyük modelle anlaşılır,
    yönlendirme LLM yorumundan gelir ve final yanıt büyük modelle sentezlenir.
    Backbone herhangi bir adımda başarısız olursa deterministik akış (kural
    yönlendirmesi + dikiş birleştirme) sorunsuz devreye girer; soru sahipsiz
    kalmaz. Kapalıyken (varsayılan) davranış öncekiyle birebir aynıdır.

    Türkçe devam (takip) sorusu desteği (2026-12-31, turkish_followup şartnamesi):
    - "bunu anlamadım / onun yerine / özetle" gibi bağlam gerektiren sorular
      önce tespit edilir. Bağlam (dialogue) YOKSA → tek cümlelik netleştirme
      sorusu döner (uydurma konuya yönlendirme/asla tam tur harcanmaz).
    - Bağlam VARSA → takip sorusu, önceki somut kullanıcı konusuyla ARA-SORU'ya
      çözümlenir; yönlendirme/erişim/taslak/sentez ara-soruyla çalışır.
    """
    if not agents_enabled():
        raise SpecialistUnavailable("Uzmanlık ajanları bu dağıtımda etkin değil "
                                    "(SPECIALIST_AGENTS_ENABLED=0).")

    # Türkçe devam (takip) sorusu tespiti — niyet, yönlendirmeden ÖNCE gelir.
    from app.specialists import turkish_followup
    followup_intent = turkish_followup.detect_followup(question)
    resolved_question = question
    resolution_source = ""
    if followup_intent and not (dialogue or "").strip():
        # Devam niyeti + bağlam yok → netleştirme (şartname m.4):
        # hiçbir uzmanlık/erişim çağrısı yapılmaz, konu UYDURULMAZ.
        return _clarification_record(question, followup_intent)
    if followup_intent:
        # Academic AI köprüsü (2026-12-31): çözümleme önce Academic v2'nin
        # olgun çok-turlu çözümleyicisine gider (hitap/sarmal temizliği, konu
        # geçişi, soru referansı); çözümleyemezse deterministik omurga yedek.
        from app.specialists import academic_bridge
        resolved_question, resolution_source = academic_bridge.resolve_followup(
            question, dialogue, followup_intent)
        logger.info("followup resolved source=%s intent=%s resolved_question=%.120s",
                    resolution_source, followup_intent, resolved_question)

    understanding = None
    decision: RouteDecision = route_question(resolved_question, max_targets=max_targets)
    retrieval_queries: list[str] | None = None
    backbone_mode = "deterministic"
    backbone_model = ""
    try:
        from app.specialists import backbone
        if backbone.backbone_enabled():
            understanding = backbone.understand(resolved_question, dialogue=dialogue)
            decision = backbone.route_from_understanding(
                understanding, resolved_question, max_targets=max_targets)
            retrieval_queries = understanding.retrieval_context_queries(resolved_question)
            backbone_mode = "llm"
            backbone_model = understanding.model
    except Exception as exc:
        logger.info("backbone understanding unavailable, deterministic routing: %s", exc)
        backbone_mode = "deterministic_fallback" if _backbone_flag_on() else "deterministic"

    # Sinyalsiz soru sondası (beyin geliştirme turu 2027-01-02):
    # Yönlendirme hiçbir uzmanlık sinyali bulamadığında primary
    # 'general_dentistry' olur ve o uzmanlıkta bilgi paketi YOKTUR — soru
    # boş bağlam çıkmazıyla taslaksız/hata ile sonlanıyordu. Sonda, sorunun
    # KENDİ İÇERİĞİYLE en iyi eşleşen uzmanlıkları (retrieval kanıtıyla)
    # hedef yapar. Sinyallı sorularda probe HİÇ devreye girmez; mevcut
    # yönlendirme davranışı birebir korunur. Uydurma yok: kanıt skoru
    # min_score altındaysa hedef değişmez, dürüst boşluk korunur.
    probe_info: list[dict] = []
    if decision.primary == "general_dentistry" and _signalless_probe_enabled():
        try:
            probe_info = knowledge_pack.probe_specialties(resolved_question)
        except Exception:
            logger.exception("signalless probe failed")
        if probe_info:
            probe_targets = []
            for cand in probe_info:
                spec_obj = SPECIALTIES.get(cand["specialty"])
                if spec_obj is None:
                    continue
                probe_targets.append(RouteTarget(
                    cand["specialty"], spec_obj.label, float(cand["score"]),
                    [f"sonda: en iyi eşleşme skoru {cand['score']:.2f}"]))
            if probe_targets:
                decision = RouteDecision(probe_targets[0].specialty,
                                          tuple(probe_targets), True)
                probe_info = [{"specialty": t.specialty, "score": t.score}
                              for t in probe_targets]

    # Hasta dili genişletmesi (motor turu 3 bağlaması): hasta anlatımındaki
    # kalıplar ('elektrik çarpması gibi') klinik terimlere ('trigeminal
    # nevralji') çevrilip DESTEK sorgusu olarak retrieval'a girer. Sorunun
    # kendisi daima ilk sorgudur (retrieve_multi: ilk sorgunun top-k'sı
    # tam garanti); genişletme yalnızca ek slotları besler. Backbone'un
    # ürettiği arama terimlerinin yanına eklenir, onları ezmez.
    from app.specialists import patient_language
    language_terms = patient_language.expand_query(resolved_question)
    if language_terms:
        base_queries = retrieval_queries if retrieval_queries is not None else [question]
        retrieval_queries = base_queries + [
            term for term in language_terms if term not in base_queries]

    # Görsel kanıt girişi (madde 8): yalnız HEKİM-ONAYLI bulgular kabul
    # edilir; etiketli bağlam satırı + bulgu terimi destek sorgusu olur.
    # Citation listesine ASLA girmez; parametre yoksa davranış birebir önceki.
    vision_accepted: list[dict] = []
    vision_rejected: list[dict] = []
    if vision_evidence:
        from app.specialists import vision_context
        vision_accepted, vision_rejected = vision_context.validate_vision_evidence(
            vision_evidence)
        if vision_rejected:
            logger.info("vision evidence rejected: %s",
                        [r.get("reason") for r in vision_rejected][:3])

    drafts: list[dict] = []
    errors: list[str] = []
    retrieved_items: list = []
    for target in decision.targets:
        try:
            context, citations, items = _build_context(target.specialty,
                                                        retrieval_queries or [question], session)
            retrieved_items.extend(items)
            if vision_accepted:
                from app.specialists import vision_context
                vision_block = vision_context.enrich_context(
                    target.specialty,
                    vision_context.support_queries(vision_accepted),
                    vision_context.context_lines(vision_accepted),
                    runtime_session=session)
                if vision_block:
                    context = vision_block + "\n\n" + context
            if not citations and drafts:
                # Kaynak bağlamı boş hedef: sağlayıcı çağrısı israf olur ve
                # kaynaksız taslak halüsinasyon riski taşır. Soru sahipsiz
                # kalmaz — eldeki taslaklar yeter; hiç taslak yoksa ilk hedef
                # yine çağrılır.
                errors.append(f"{target.specialty}: boş bilgi bağlamı — taslak atlandı")
                logger.info("empty context, draft skipped specialty=%s", target.specialty)
                continue
            drafts.append(_draft_from_context(target.specialty, resolved_question,
                                               context, citations))
        except SpecialistUnavailable as exc:
            errors.append(f"{target.specialty}: {exc}")
            logger.info("specialist draft failed specialty=%s", target.specialty)
    if not drafts:
        raise SpecialistUnavailable("Hiçbir uzman ajan yanıt üretemedi: " + "; ".join(errors[:2]))

    contradictions = detect_contradictions(drafts)
    if contradictions:
        contradictions = _resolve_with_source_precedence(contradictions, drafts)

    # Bilgi düzeyi çelişki adayları (madde ③): retrieval'in döndürdüğü birimler
    # arasında zıt yönlü/sayısal iddia çiftleri — otomatik çözüm YOK, adaylar
    # bundle ve denetim kaydına taşınır; hekim değerlendirmesine sunulur.
    knowledge_contradictions = knowledge_pack.detect_unit_contradictions(retrieved_items)

    # Güven kalibrasyonu + kanıt eskimesi (madde 10, deterministik): model
    # beyanı kaynak katmanı tavanıyla sınırlanır; çelişki cezaları uygulanır.
    from app.specialists import calibration as calibration_module
    calibration_details = [
        calibration_module.calibrate_draft(
            draft,
            has_contradiction=bool(contradictions),
            has_knowledge_contradiction=bool(knowledge_contradictions))
        for draft in drafts]
    staleness = calibration_module.staleness_warning(resolved_question, drafts)

    # Uzmanlar arası itiraz turu (madde: meslektaş sorgulaması): her ajan diğerinin
    # ana iddialarını görür, kendi kaynağından dayanaklı itiraz üretir; itiraz edilen
    # savunur/revize eder. Bayrak kapalıyken veya tek taslakta hiç çalışmaz; her
    # hatası tartışmasız cevaba düşer — yanıt üretilmesini engellemez.
    challenges: list[dict] = []
    responses: list[dict] = []
    debate_mode = "off"
    peer_debate_active = debate_module.debate_enabled() and len(drafts) >= 2
    if peer_debate_active:
        debate_mode = "on"
        challenges = debate_module.run_challenge_round(session, resolved_question, drafts)
        responses = debate_module.run_response_round(session, resolved_question, drafts, challenges)
        if not challenges:
            debate_mode = "on_no_objections"

    # Sorgulama katmanı (madde 3b): birincil taslağı bağımsız bir sorgulayıcı
    # ajan sınamaya alır; hükümler hakem ajanla kanıt bağlamına bağlanır.
    # Kapalıyken veya hata verdiğinde tamamen devre dışıdır — davranış
    # öncekiyle birebir aynı kalır, soru sahipsiz kalmaz.
    challenger_outcome = None
    challenger_summary = None
    # Use exactly one review layer per request: multi-specialist peer-debate
    # takes precedence when it is enabled; otherwise an enabled challenger still
    # reviews the primary draft, including a multi-specialist legacy merge.
    if challenger_enabled() and not peer_debate_active:
        try:
            from app.specialists import challenger as challenger_module
            primary_specialty = drafts[0]["specialty"]
            challenger_context, _cites, _items = _build_context(
                primary_specialty, retrieval_queries or [question], session)
            challenger_outcome = challenger_module.run_challenger(
                primary_specialty, resolved_question, drafts[0], challenger_context)
            challenger_summary = challenger_outcome.summary()
        except Exception as exc:
            logger.info("challenger layer skipped: %s", exc)
            challenger_outcome = None
            challenger_summary = None

    synthesized: str | None = None
    if understanding is not None:
        try:
            from app.specialists import backbone
            synthesized = backbone.synthesize(resolved_question, drafts, contradictions,
                                               challenger=challenger_summary,
                                               challenges=challenges, responses=responses)
        except Exception as exc:
            logger.info("backbone synthesize unavailable, legacy merge: %s", exc)
            synthesized = None

    if synthesized is not None:
        final_answer = synthesized.strip()
    else:
        final_answer = _legacy_merge(resolved_question, drafts, contradictions,
                                     challenger=challenger_outcome)
    if challenges:
        final_answer = debate_module.append_debate_section(final_answer, challenges, responses)

    # Kanıt eskimesi uyarısı (madde 10): kaynak bölümünden ÖNCE eklenir.
    if staleness:
        marker = "Kullanılan kaynaklar:"
        if marker in final_answer:
            head, tail = final_answer.rsplit(marker, 1)
            final_answer = (head.rstrip() + "\n\n" + staleness + "\n\n"
                             + marker + tail)
        else:
            final_answer = final_answer.rstrip() + "\n\n" + staleness

    # Aktif soru sorma (madde 6): şikayet sorularında eksik muayene
    # eksenleri motor tarafından sorulur; bilgi soruları tetiklenmez.
    from app.specialists import active_questioner
    active_questions = active_questioner.build_questions(question)
    active_section = active_questioner.section_text(question)
    if active_section:
        final_answer = final_answer.rstrip() + "\n" + active_section

    sources = []
    seen_sources = set()
    for draft in drafts:
        for source in draft.get("sources", ()):
            key = (source.get("file"), source.get("section"), source.get("page"))
            if key not in seen_sources:
                seen_sources.add(key)
                sources.append(source)
    if "Kullanılan kaynaklar" not in final_answer:
        # Hem backbone sentezi hem deterministik/legacy yedek aynı kaynak
        # sözleşmesini korur. Kaynaklar yalnız retrieval allowlist'inden gelir.
        final_answer = _append_sources_section(final_answer, sources)

    bibliography_only = []
    seen_bibliography = set()
    for item in retrieved_items:
        if not item.is_bibliographic_only:
            continue
        key = (item.source_file, item.source_section, item.source_page)
        if key not in seen_bibliography:
            seen_bibliography.add(key)
            bibliography_only.append(item.citation())

    record = {
        "question": question,
        "routed": [{"specialty": t.specialty, "score": t.score, "reasons": t.reasons}
                   for t in decision.targets],
        "probe": probe_info,
        "drafts": drafts,
        "contradictions": contradictions,
        "knowledge_contradictions": knowledge_contradictions,
        "debate": {"mode": debate_mode, "challenges": challenges, "responses": responses},
        "bibliography_only": bibliography_only[:20],
        "challenger": challenger_summary,
        "final_answer": final_answer,
        "specialties": [d["specialty"] for d in drafts],
        "errors": errors,
        "calibration": calibration_module.summarize(calibration_details, staleness),
        "active_questions": active_questions,
        "vision_evidence": {"accepted": len(vision_accepted),
                            "rejected": vision_rejected[:5]},
        "backbone": {"mode": backbone_mode, "model": backbone_model,
                     "intent": getattr(understanding, "intent", "") or "",
                     "retrieval_queries": getattr(understanding, "retrieval_queries", []) or []},
        "clarification": False,
        "followup_intent": followup_intent or "",
        "resolved_question": "" if resolved_question == question else resolved_question,
        "resolution_source": (resolution_source if followup_intent else ""),
    }
    try:
        from app.specialists.memory import SpecialistConsultation, SpecialistConsultationDebate
        session.add(SpecialistConsultation(
            owner_user_id=owner_user_id, question=question[:2000],
            routed_json=json.dumps(record["routed"], ensure_ascii=False),
            drafts_json=json.dumps(drafts, ensure_ascii=False)[:60000],
            contradictions_json=json.dumps(contradictions, ensure_ascii=False)[:8000],
            challenger_json=json.dumps(challenger_summary or {}, ensure_ascii=False)[:16000],
            final_answer=final_answer[:60000]))
        if challenges:
            session.add(SpecialistConsultationDebate(
                owner_user_id=owner_user_id, question=question[:2000],
                debate_json=json.dumps({"challenges": challenges,
                                        "responses": responses},
                                       ensure_ascii=False)[:60000]))
        session.commit()
    except Exception:
        logger.exception("consultation persist failed")
        session.rollback()
    return record


def _clarification_record(question: str, followup_intent: str) -> dict:
    """Bağlamsız Türkçe devam sorusu için netleştirme yanıtı (şartname m.4).

    Tam tur (yönlendirme + erişim + taslak + sentez) HARCANMAZ; uydurma konu
    üretilmez. Yanıt biçimi normal kayıtla aynıdır ki arayan taraf sözleşme
    değişikliği yaşamasın; backbone.mode='followup_clarification' ile ayırt edilir.
    """
    from app.specialists import turkish_followup
    return {
        "question": question,
        "routed": [{"specialty": "general_dentistry", "score": 0.0,
                    "reasons": [f"Türkçe devam niyeti ({followup_intent}) ancak "
                                "sohbet bağlamı yok → netleştirme sorusu"]}],
        "drafts": [],
        "contradictions": [],
        "knowledge_contradictions": [],
        "debate": {"mode": "off", "challenges": [], "responses": []},
        "bibliography_only": [],
        "final_answer": turkish_followup.clarification_text(followup_intent),
        "specialties": ["general_dentistry"],
        "errors": [],
        "backbone": {"mode": "followup_clarification", "model": "",
                     "intent": followup_intent, "retrieval_queries": []},
        "clarification": True,
        "followup_intent": followup_intent,
        "resolved_question": "",
    }


def _backbone_flag_on() -> bool:
    try:
        from app.specialists.backbone import backbone_enabled
        return backbone_enabled()
    except Exception:
        return False


def _append_sources_section(final_answer: str, sources: list[dict]) -> str:
    if not sources:
        return final_answer
    citation_lines = []
    for source in sources[:12]:
        location = source.get("file") or "?"
        if source.get("section"):
            location += f" > {source['section']}"
        if source.get("page"):
            location += f", s.{source['page']}"
        origin = {"notes": "ders notu", "shared": "paylaşılan kanıt",
                  "runtime": "öğrenme hafızası"}.get(source.get("origin"), source.get("origin"))
        citation_lines.append(f"- {location} ({origin})")
    return final_answer + "\n\nKullanılan kaynaklar:\n" + "\n".join(citation_lines)


def _legacy_merge(question: str, drafts: list[dict], contradictions: list[dict],
                  *, challenger=None) -> str:
    """Backbone kapalıyken/başarısızken kullanılan dikiş birleştirme (eski akış).

    challenger: app.specialists.challenger.ChallengerOutcome | None. Sorgulama
    katmanının yanıt metnine giren kısmı (niteleme + uyarı) sorgulama olmadan
    akışla aynı şekilde buraya eklenir.
    """
    primary = drafts[0]
    sections: list[str] = []
    sections.append(primary["answer"])
    for draft in drafts[1:]:
        contribution = draft["answer"].strip()
        if contribution and contribution != primary["answer"]:
            sections.append(f"\n\n{draft['label']} uzmanının ek değerlendirmesi:\n{contribution}")
    for conflict in contradictions:
        sections.append(f"\n\nÇelişki notu ({', '.join(specialty(x).label for x in conflict['specialties'])}): "
                        + conflict["resolution"])
    caveats = sorted({c for d in drafts for c in d.get("caveats", ())})
    for extra in challenger_warn_caveats(challenger):
        if extra not in caveats:
            caveats.append(extra)
    if caveats:
        sections.append("\n\nBelirsizlik/uyarılar:\n- " + "\n- ".join(caveats[:8]))
    notes = challenger_answer_notes(challenger)
    if notes:
        sections.append(f"\n\n{notes}")
    sources = []
    seen_sources = set()
    for draft in drafts:
        for source in draft.get("sources", ()):
            key = (source.get("file"), source.get("section"), source.get("page"))
            if key not in seen_sources:
                seen_sources.add(key)
                sources.append(source)
    if sources:
        citation_lines = []
        for source in sources[:12]:
            location = source.get("file") or "?"
            if source.get("section"):
                location += f" > {source['section']}"
            if source.get("page"):
                location += f", s.{source['page']}"
            origin = {"notes": "ders notu", "shared": "paylaşılan kanıt",
                      "runtime": "öğrenme hafızası"}.get(source.get("origin"), source.get("origin"))
            citation_lines.append(f"- {location} ({origin})")
        sections.append("\n\nKullanılan kaynaklar:\n" + "\n".join(citation_lines))
    return "".join(sections).strip()


def _challenger_view(challenger_summary: dict | None) -> dict:
    """API'ya giden sorgulama özeti: sayılar + cevabı etkileyen hükümler.

    'refuted' itirazlar yalnızca sayı olarak taşınır — cevabı etkilemedikleri
    için API tüketicisini şişirmezler; tam kayıt SpecialistConsultation'dadır.
    """
    if not challenger_summary:
        return {"enabled": False, "considered": 0, "upheld": [], "unresolved": []}
    return {
        "enabled": True,
        "considered": challenger_summary.get("considered", 0),
        "refuted": len(challenger_summary.get("refuted", ())),
        "upheld": [
            {"claim": c.get("claim", ""), "challenge": c.get("challenge", ""),
             "alternative": c.get("alternative", ""), "evidence": c.get("evidence", "")}
            for c in challenger_summary.get("upheld", ())],
        "unresolved": [
            {"challenge": c.get("challenge", "")}
            for c in challenger_summary.get("unresolved", ())],
    }


def public_answer(record: dict) -> dict:
    """API yanıtına giden sadeleştirilmiş görünüm (taslak ham verisi hariç)."""
    backbone = record.get("backbone") or {}
    return {
        "answer": record["final_answer"],
        "specialties": [specialty(key).label for key in record["specialties"]],
        "routing": [{"specialty": specialty(item["specialty"]).label,
                     "reasons": item["reasons"]} for item in record["routed"]],
        "contradictions": [{"between": [specialty(s).label for s in c["specialties"]],
                            "resolution": c.get("resolution", "")}
                           for c in record["contradictions"]],
        "debate": debate_module.public_debate_view(
            (record.get("debate") or {}).get("challenges") or [],
            (record.get("debate") or {}).get("responses") or []),
        "knowledge_contradictions": [
            {"between": [f"{u.get('file', '')} > {u.get('section', '')}" for u in c.get("between", ())],
             "kind": c.get("kind", ""), "note": c.get("note", "")}
            for c in record.get("knowledge_contradictions", ())],
        "challenger": _challenger_view(record.get("challenger")),
        "calibration": record.get("calibration") or {},
        "active_questions": record.get("active_questions") or [],
        "sources": sorted({(s.get("file") or "") + (f" > {s['section']}" if s.get("section") else "")
                           for d in record["drafts"] for s in d.get("sources", ())}),
        "reasoning": {"mode": backbone.get("mode") or "deterministic",
                      "model": backbone.get("model") or "",
                      "intent": backbone.get("intent") or ""},
        "clarification": bool(record.get("clarification")),
        "followup_intent": record.get("followup_intent") or "",
        "resolved_question": record.get("resolved_question") or "",
    }
