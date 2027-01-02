"""Academic Examiner & Knowledge Improvement Agent.

Uzman ajanları sınavdan geçiren bağımsız denetçi. Döngü (kullanıcı spesifikasyonu):
konu seçimi -> soru üretimi -> uzman ajana soru -> cevap analizi -> hata sınıflandırması
-> eksik bilgi tespiti -> kaynağa dayalı öğretim -> tekrar sınavı -> başarı takibi.

Mühendislik sınırları:
- Her çağrı bütçe nesnesiyle zapt edilir (dilim başına soru ve provider üst sınırı).
- Sorular kaynak referanslı ve hash'lidir; aynı soru tekrar üretilmez.
- Tüm kayıtlar kalıcıdır; süreç kesilirse kaldığı yerden devam eder.
"""
from __future__ import annotations

import json
import logging
import random
from dataclasses import dataclass, field

from app.specialists import grounding as grounding_module
from app.specialists.knowledge_pack import retrieve
from app.specialists.memory import (SpecialistExamAnswer, SpecialistExamQuestion, SpecialistGap,
                                    SpecialistKnowledgeUnit, SpecialistTopicRow, now, stamp,
                                    upsert_unit)
from app.specialists.provider import SpecialistUnavailable, extract_json_object, generate_text
from app.specialists.registry import QUESTION_KINDS, specialty

from sqlmodel import select

logger = logging.getLogger(__name__)

_QUESTION_SCHEMA_HINT = (
    "Yalnızca JSON döndur: {\"questions\": [{\"kind\", \"difficulty\" (1-5), \"topic\", \"subtopic\", "
    "\"stem\", \"expected_answer\", \"scoring_notes\", \"source_file\", \"source_page\"}]}. "
    "kind şu değerlerden biri: " + ", ".join(key for key, _label in QUESTION_KINDS) + ". "
    "stem uzman ajanın cevaplayacağı soru; expected_answer kanıta dayalı tam cevap; "
    "scoring_notes kısmi puan / ayırıcı kriterler. Soru kökü cevabı içermesin. "
    "Kaynakta bulunmayan senaryo/sayı icat etme."
)

_EXAM_CONTRACT = (
    "Sınav modundasın. Soruyu kendi bilgi tabanınla yanıtla. Yalnızca JSON döndur: "
    "{\"answer\" (tam, gerekçeli cevabın), \"cited_sources\" (kullandığın kaynakların dosya/sayfa "
    "listesi metin olarak), \"un certain\" (emin olmadığın noktalar listesi)}. "
    "Bilgi tabanında kaynak yoksa bunu açıkça belirt ve tahminle cevabı doldurmaya çalışma; "
    "yanlış cevap bilmemekten daha ağır bir hatadır."
)


class BudgetExhausted(RuntimeError):
    """Dilim bütçesi doldu; kalınan yer kalıcı kayıttan devam eder."""


@dataclass
class SliceBudget:
    max_questions: int = 8
    max_provider_calls: int = 24
    questions_left: int = field(default=0)
    provider_calls_left: int = field(default=0)

    def __post_init__(self) -> None:
        if self.questions_left <= 0:
            self.questions_left = self.max_questions
        if self.provider_calls_left <= 0:
            self.provider_calls_left = self.max_provider_calls

    def spend_provider(self) -> None:
        if self.provider_calls_left <= 0:
            raise BudgetExhausted("provider bütçesi doldu")
        self.provider_calls_left -= 1

    def spend_question(self) -> None:
        if self.questions_left <= 0:
            raise BudgetExhausted("soru bütçesi doldu")
        self.questions_left -= 1


# ---------------------------------------------------------------------------
# Hedef seçimi
# ---------------------------------------------------------------------------

def pick_exam_targets(session, specialty_key: str, count: int) -> list[dict]:
    """Sınav hedeflerini öncelik sırasıyla seç: (1) açık eksikler (tekrar sınavı),
    (2) hiç sınanmamış yapılandırılmış konular, (3) yapılandırılmamış konular (bilgi üretimi için)."""
    targets: list[dict] = []
    open_gaps = session.exec(select(SpecialistGap).where(
        SpecialistGap.specialty == specialty_key,
        SpecialistGap.status.in_(("open", "teaching", "retest")))
        .order_by(SpecialistGap.updated_at).limit(count)).all()
    for gap in open_gaps:
        targets.append({"topic": gap.topic, "subtopic": gap.subtopic, "gap_id": gap.id,
                        "mode": "retest" if gap.status != "open" else "teach_first"})
    if len(targets) >= count:
        return targets[:count]
    structured = session.exec(select(SpecialistTopicRow).where(
        SpecialistTopicRow.specialty == specialty_key,
        SpecialistTopicRow.status.in_(("structured", "verified")))
        .order_by(SpecialistTopicRow.updated_at).limit(200)).all()
    already = {(t["topic"], t["subtopic"]) for t in targets}
    for row in structured:
        if (row.topic, row.subtopic or "") in already:
            continue
        recently_examined = session.exec(select(SpecialistExamQuestion).where(
            SpecialistExamQuestion.specialty == specialty_key,
            SpecialistExamQuestion.topic == row.topic).limit(1)).first()
        if recently_examined:
            continue
        targets.append({"topic": row.topic, "subtopic": row.subtopic or "", "gap_id": None,
                        "mode": "exam"})
        if len(targets) >= count:
            return targets
    return targets[:count]


def _target_context(specialty_key: str, topic: str, subtopic: str, session) -> list:
    query = f"{topic} {subtopic}"
    return retrieve(specialty_key, query, top_k=10,
                    include_shared=True, runtime_session=session)


# ---------------------------------------------------------------------------
# Soru üretimi
# ---------------------------------------------------------------------------

def generate_questions(session, specialty_key: str, target: dict, budget: SliceBudget,
                       *, count: int = 3) -> list[SpecialistExamQuestion]:
    spec = specialty(specialty_key)
    context_items = _target_context(specialty_key, target["topic"], target["subtopic"], session)
    context = "\n".join(f"- {item.as_context_line()}" for item in context_items)
    if not context.strip():
        context = "(bu konu için pakette henüz kaynak birimi yok; soru üretme, boş JSON döndür)"
    kinds = [key for key, _label in QUESTION_KINDS]
    random.shuffle(kinds)
    focus_hint = "\n".join(f"- {item}" for item in spec.question_focus)
    prompt = (
        f"UZMANLIK: {spec.label}\nKONU: {target['topic']}"
        + (f" / {target['subtopic']}" if target['subtopic'] else "")
        + f"\n\nKANIT BAĞLAMI:\n{context}\n\n"
        f"Bu konu için {count} sınav sorusu üret. Öncelikli sınav odağı:\n{focus_hint}\n"
        f"Çeşitlilik için şu türleri kullan: {', '.join(kinds[:5])}.\n\n{_QUESTION_SCHEMA_HINT}"
    )
    budget.spend_provider()
    raw, model = generate_text(system_prompt=(
        "Sen bağımsız bir Akademik Denetim Ajanısın; diş hekimliği uzman ajanlarını sınavdan "
        "geçirirsin. Sorular yalnızca verilen kanıt bağlamından türetilir."),
        prompt=prompt, max_output_tokens=2600, purpose=f"exam-gen:{specialty_key}")
    data = extract_json_object(raw)
    rows: list[SpecialistExamQuestion] = []
    for item in (data.get("questions") or ())[:count]:
        stem = str(item.get("stem") or "").strip()
        expected = str(item.get("expected_answer") or "").strip()
        if not stem or not expected:
            continue
        kind = str(item.get("kind") or "definition")
        if kind not in {key for key, _ in QUESTION_KINDS}:
            kind = "definition"
        question_hash = stamp([specialty_key, target["topic"], target.get("subtopic") or "",
                               kind, " ".join(stem.casefold().split())])
        duplicate = session.exec(select(SpecialistExamQuestion).where(
            SpecialistExamQuestion.question_hash == question_hash).limit(1)).first()
        if duplicate is not None:
            continue  # aynı soruyu tekrar üretme
        try:
            difficulty = max(1, min(5, int(item.get("difficulty") or 2)))
        except (TypeError, ValueError):
            difficulty = 2
        source_file = str(item.get("source_file") or
                          (context_items[0].source_file if context_items else ""))
        source_page = item.get("source_page")
        if not isinstance(source_page, int):
            source_page = context_items[0].source_page if context_items else None
        row = SpecialistExamQuestion(
            specialty=specialty_key, topic=target["topic"], subtopic=target.get("subtopic") or "",
            question_kind=kind, difficulty=difficulty, stem=stem[:4000],
            expected_answer=expected[:6000],
            scoring_notes=str(item.get("scoring_notes") or "")[:2000],
            source_file=source_file[:300], source_page=source_page,
            question_hash=question_hash)
        session.add(row)
        rows.append(row)
    session.flush()
    return rows


# ---------------------------------------------------------------------------
# Uzmanı sınama ve değerlendirme
# ---------------------------------------------------------------------------

def ask_specialist(session, specialty_key: str, question_row: SpecialistExamQuestion,
                   budget: SliceBudget) -> str:
    spec = specialty(specialty_key)
    items = retrieve(specialty_key, question_row.stem, top_k=10,
                     include_shared=True, runtime_session=session)
    context = "\n".join(f"- {item.as_context_line()}" for item in items) or "(kaynak yok)"
    kind_labels = dict(QUESTION_KINDS)
    prompt = (f"SINAV SORUSU ({kind_labels.get(question_row.question_kind, question_row.question_kind)}, "
              f"zorluk {question_row.difficulty}/5):\n{question_row.stem}\n\n"
              f"BİLGİ TABANIN:\n{context}\n\n{_EXAM_CONTRACT}")
    budget.spend_provider()
    raw, model = generate_text(system_prompt=spec.instructions, prompt=prompt,
                               max_output_tokens=1800, purpose=f"exam-ask:{specialty_key}")
    data = extract_json_object(raw)
    answer = str(data.get("answer") or "").strip()
    if not answer:
        raise SpecialistUnavailable("empty exam answer")
    return answer


def evaluate_answer(session, question_row: SpecialistExamQuestion, agent_answer: str,
                    budget: SliceBudget) -> SpecialistExamAnswer:
    prompt = (
        f"SINAV SORUSU:\n{question_row.stem}\n\n"
        f"BEKLENEN CEVAP (kaynak: {question_row.source_file}"
        + (f", sayfa {question_row.source_page}" if question_row.source_page else "") + "):\n"
        + question_row.expected_answer
        + (f"\n\nPuanlama notlari: {question_row.scoring_notes}" if question_row.scoring_notes else "")
        + f"\n\nUZMAN AJANIN CEVABI:\n{agent_answer[:4000]}\n\n"
        "Yalnızca JSON döndur: {\"verdict\": \"correct|partial|wrong|unverifiable\", "
        "\"error_kind\": \"none|missing_knowledge|misinterpretation|source_confusion|"
        "hallucination|contradiction\", \"analysis\": \"kısa gerekçe\", "
        "\"missing_point\": \"ajanın cevabında eksik kalan tek kritik bilgi (varsa)\"}. "
        "Değerlendirmeyi beklenen cevap ve kanıt bağlamına göre yap; cevap kaynak dışı bilgi "
        "uydurduysa hallucination, kaynağı yanlış aktardıysa source_confusion seç."
    )
    budget.spend_provider()
    raw, _model = generate_text(system_prompt=(
        "Sen bağımsız bir Akademik Denetim Ajanısın; uzman cevabını kaynakla karşılaştırıp "
        "kanıtlanabilir biçimde değerlendirirsin."),
        prompt=prompt, max_output_tokens=900, purpose=f"exam-eval:{question_row.specialty}")
    data = extract_json_object(raw)
    verdict = str(data.get("verdict") or "unverifiable").strip().lower()
    if verdict not in {"correct", "partial", "wrong", "unverifiable"}:
        verdict = "unverifiable"
    error_kind = str(data.get("error_kind") or "none").strip().lower()
    if error_kind not in {"none", "missing_knowledge", "misinterpretation",
                          "source_confusion", "hallucination", "contradiction"}:
        error_kind = "none" if verdict in {"correct"} else "missing_knowledge"
    record = SpecialistExamAnswer(
        question_id=question_row.id, specialty=question_row.specialty,
        agent_answer=agent_answer[:12000], verdict=verdict, error_kind=error_kind,
        analysis=str(data.get("analysis") or "")[:3000])
    session.add(record)
    question_row.last_used_at = now()
    session.add(question_row)
    session.flush()
    return record


# ---------------------------------------------------------------------------
# Eksik bilgi döngüsü: gap -> öğretim -> tekrar sınav
# ---------------------------------------------------------------------------

def open_gap(session, *, specialty_key, topic, subtopic, error_kind, detail,
             evidence) -> SpecialistGap:
    gap = SpecialistGap(
        specialty=specialty_key, topic=topic, subtopic=subtopic or "",
        gap_kind=error_kind, detail=detail[:4000],
        evidence_json=json.dumps(evidence, ensure_ascii=False)[:8000])
    session.add(gap)
    session.flush()
    return gap


def teach_gap(session, gap: SpecialistGap, budget: SliceBudget) -> SpecialistGap:
    """Kaynağa dayalı öğretim: ilgili kaynak birimlerinden öğretim paketi oluşturur ve
    bilgi hafızasına işler; gap 'teaching' durumuna geçer."""
    spec = specialty(gap.specialty)
    items = retrieve(gap.specialty, f"{gap.topic} {gap.subtopic} {gap.detail}",
                     top_k=8, include_shared=True, runtime_session=session)
    teaching_context = "\n".join(f"- {item.as_context_line()}" for item in items)
    prompt = (
        f"UZMANLIK: {spec.label}\nKONU: {gap.topic}" + (f" / {gap.subtopic}" if gap.subtopic else "")
        + f"\nAJANIN EKSİĞİ: {gap.detail}\n\nKAYNAK BAĞLAMI:\n{teaching_context}\n\n"
        "Bu eksikliği kapatacak öğretim içeriğini üret. Yalnızca JSON döndur: "
        "{\"teaching_summary\": \"eksik bilgiyi açıklayan kısa öğretim metni\", "
        "\"units\": [{\"unit_kind\", \"statement\", \"details\", \"source_file\", \"source_section\", "
        "\"source_page\"}]}. units alanındaki her birim kanıttan türetilmiş olmalı; "
        "kanıtta olmayan bilgi ekleme."
    )
    budget.spend_provider()
    raw, _model = generate_text(system_prompt=(
        "Sen Akademik Denetim ve Öğretim Ajanısın; uzman ajanın bilgi açığını kaynak temelli "
        "öğretimle kapatırsın."),
        prompt=prompt, max_output_tokens=1800, purpose=f"teach:{gap.specialty}")
    data = extract_json_object(raw)
    teaching = {
        "summary": str(data.get("teaching_summary") or "")[:4000],
        "units": [],
    }
    for unit in (data.get("units") or ())[:6]:
        statement = str(unit.get("statement") or "").strip()
        if not statement:
            # Model can omit the mandatory statement key. Preserve the teaching
            # content deterministically instead of silently dropping the unit.
            fallback = max(
                (str(unit.get(key) or "").strip()
                 for key in ("details", "text", "summary", "content")),
                key=len,
                default="",
            )
            if not fallback:
                continue
            statement = fallback[:600]
        details_text = str(unit.get("details") or "").strip()
        if details_text == statement:
            details_text = ""
        if not details_text:
            details_text = str(teaching["summary"])[:2000]
        source_file = str(unit.get("source_file") or "").strip()
        # --- MADDE 3: kaynak bağlama denetimi (deterministik) ---------------
        # Beyan edilen kaynak gerçekten öğretim bağlamındaki bir birime ait mi
        # ve ifade o birimde kökleniyor mu? Köklenmeyen birim SAHTE ATIF
        # TAŞIMAZ: en iyi gerçek köklenme aranır, bulunamazsa birim kaynaksize
        # işaretlenir (uydurma atıf yazılmaz).
        grounded = grounding_module.unit_grounded(
            statement, details_text, source_file, items)
        if not grounded:
            best = grounding_module.best_grounding_item(
                statement, details_text, items)
            if best is not None:
                source_file = best.source_file
                page = best.source_page
                grounded = True
            else:
                source_file = ""
                page = None
                details_text = ("[kaynak bağı doğrulanamadı — hekim onayı bekler] "
                                + details_text)[:4000]
        else:
            page = unit.get("source_page")
            if not isinstance(page, int):
                page = items[0].source_page if items else None
        unit_kind = str(unit.get("unit_kind") or "definition")
        if unit_kind not in {"definition", "classification", "etiology", "indication",
                             "contraindication", "treatment", "technique", "complication",
                             "clinical_finding", "diagnostic_method", "differential_diagnosis",
                             "decision_rule", "exception", "material", "prognosis"}:
            unit_kind = "definition"
        unit_row, created = upsert_unit(
            session, specialty=gap.specialty, topic=gap.topic,
            subtopic=gap.subtopic or "", unit_kind=unit_kind,
            statement=statement, details=details_text[:4000],
            source_file=source_file, source_section=str(unit.get("source_section") or ""),
            source_page=page, origin="runtime", change_reason=f"teach gap {gap.id}")
        # MADDE 3: öğretilen birim kendi sınavıyla ASLA 'verified' olamaz;
        # 'draft' kalır, kalıcılaşma yalnız hekim onayıyla (approve_unit).
        if unit_row.status != "verified":
            unit_row.status = "draft"
            session.add(unit_row)
        teaching["units"].append({"statement": statement, "source_file": source_file,
                                  "source_page": page, "grounded": grounded})
    gap.teaching_json = json.dumps(teaching, ensure_ascii=False)[:12000]
    gap.status = "teaching"
    gap.updated_at = now()
    session.add(gap)
    session.flush()
    return gap


def retest_gap(session, gap: SpecialistGap, budget: SliceBudget) -> tuple[SpecialistExamQuestion, SpecialistExamAnswer | None]:
    """Öğretilen eksiği yeni bir soruyla tekrar sınar; gap durumu güncellenir."""
    target = {"topic": gap.topic, "subtopic": gap.subtopic, "gap_id": gap.id, "mode": "retest"}
    questions = generate_questions(session, gap.specialty, target, budget, count=1)
    if not questions:
        gap.attempts += 1
        gap.updated_at = now()
        session.add(gap)
        session.flush()
        raise SpecialistUnavailable("retest sorusu üretilemedi")
    question_row = questions[0]
    budget.spend_question()
    answer_text = ask_specialist(session, gap.specialty, question_row, budget)
    record = evaluate_answer(session, question_row, answer_text, budget)
    gap.attempts += 1
    gap.updated_at = now()
    if record.verdict in {"correct"}:
        gap.status = "closed"
        gap.resolved_at = now()
        # MADDE 3: konu satırı 'verified' işaretlenemez — kendisi üretilen
        # soruyla geçilen sınav bağımsız kanıt DEĞİLDİR. 'structured' kalır;
        # kalıcılaşma hekim onayıyla (approve_unit) olur.
    elif record.verdict == "partial":
        gap.status = "retest"
    else:
        gap.status = "open"
        if record.error_kind not in {"none"}:
            gap.gap_kind = record.error_kind
    session.add(gap)
    session.flush()
    return question_row, record


def _mark_topic_verified(session, specialty_key: str, topic: str, subtopic: str) -> None:
    rows = session.exec(select(SpecialistTopicRow).where(
        SpecialistTopicRow.specialty == specialty_key,
        SpecialistTopicRow.topic == topic,
        SpecialistTopicRow.subtopic == subtopic).limit(5)).all()
    for row in rows:
        row.status = "verified"
        row.updated_at = now()
        session.add(row)


def mark_units_examined(session, specialty_key: str, topic: str, verdict: str) -> None:
    """Sınav sonucuna göre bilgi birimlerinin son sınav çıktısını güncelle.

    MADDE 3 (kendi kendini onaylama yasağı): runtime kökenli (öğretilmiş)
    birimler sınav geçse bile 'verified' OLAMAZ — yalnız son sınav çıktısı
    yazılır. Notes/shared kökenli birimler gerçek kaynak içeriği olduğu için
    sınav geçişinde verified kalabilir (önceki davranış korunur).
    """
    outcome = {"correct": "correct", "partial": "partial", "wrong": "wrong"}.get(verdict, "")
    if not outcome:
        return
    rows = session.exec(select(SpecialistKnowledgeUnit).where(
        SpecialistKnowledgeUnit.specialty == specialty_key,
        SpecialistKnowledgeUnit.topic == topic).limit(50)).all()
    for row in rows:
        row.last_exam_outcome = outcome
        row.updated_at = now()
        if outcome == "correct" and row.status == "draft" and row.origin != "runtime":
            row.status = "verified"
        session.add(row)
