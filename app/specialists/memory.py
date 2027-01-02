"""Specialist agent memory: versioned knowledge units, exam records, gaps and learning state.

Yeni tablolar additive olarak oluşturulur (bkz. app.migrate._ensure_specialist_agents_tables).
Hiçbir mevcut tablo değiştirilmez; owner verisi içermezler (repo-seviyesi akademik içerik).
Kaynak önceliği: (1) kullanıcı ders notu bilgi birimleri, (2) ders notlarının atıf yaptığı
kaynaklar, (3) doğrulanmış kılavuz/yayın (dental_rag ADA pack'i), (4) diğer güvenilir kaynak.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def stamp(payload) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class SpecialistKnowledgeUnit(SQLModel, table=True):
    """Bir uzmanlığa ait yapılandırılmış bilgi birimi (sürümlemeli).

    Birim güncellendiğinde eski ifade SpecialistKnowledgeUnitVersion'a yazılır;
    ana satırın version alanı artar. status: draft/verified/contradicted/retired.
    last_exam_outcome: correct/partial/wrong/never/taught.
    """
    __tablename__ = "specialistknowledgeunit"

    id: int | None = Field(default=None, primary_key=True)
    specialty: str = Field(index=True)
    knowledge_key: str = Field(index=True)
    topic: str = Field(index=True)
    subtopic: str = ""
    unit_kind: str = Field(index=True)
    statement: str
    details: str = ""
    source_file: str = Field(index=True)
    source_section: str = ""
    source_page: int | None = None
    source_pack: str = ""
    origin: str = "notes"  # notes/shared/runtime
    status: str = Field(default="draft", index=True)
    version: int = 1
    last_exam_outcome: str = ""
    related_topics: str = "[]"
    extracted_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now, index=True)


class SpecialistKnowledgeUnitVersion(SQLModel, table=True):
    """Bilgi birimi geçmişi: eski sürümler asla silinmez, değişiklik izlenebilir."""
    __tablename__ = "specialistknowledgeunitversion"

    id: int | None = Field(default=None, primary_key=True)
    unit_id: int = Field(index=True)
    version: int
    statement: str
    details: str = ""
    status: str
    change_reason: str = ""
    changed_at: datetime = Field(default_factory=now)


class SpecialistTopicRow(SQLModel, table=True):
    """Konu envanteri satırı: her dosyanın her ana/alt başlığı ve işlenme durumu.

    status: inventoried (başlık tespit edildi) / extracted (metin çıkarıldı) /
    structured (bilgi birimleri üretildi) / verified (sınavla doğrulandı) / failed.
    """
    __tablename__ = "specialisttopicrow"

    id: int | None = Field(default=None, primary_key=True)
    specialty: str = Field(index=True)
    source_file: str = Field(index=True)
    topic_path: str = Field(index=True)
    topic: str
    subtopic: str = Field(default="", index=True)
    depth: int = 1
    status: str = Field(default="inventoried", index=True)
    unit_count: int = 0
    note: str = ""
    updated_at: datetime = Field(default_factory=now)


class SpecialistExamQuestion(SQLModel, table=True):
    """Denetim ajanının ürettiği sınav sorusu (kaynak referanslı, hash ile tekrarsız)."""
    __tablename__ = "specialistexamquestion"

    id: int | None = Field(default=None, primary_key=True)
    specialty: str = Field(index=True)
    topic: str = Field(index=True)
    subtopic: str = ""
    question_kind: str = Field(index=True)
    difficulty: int = 2
    stem: str
    expected_answer: str
    scoring_notes: str = ""
    source_file: str = Field(index=True)
    source_page: int | None = None
    question_hash: str = Field(index=True)
    created_at: datetime = Field(default_factory=now)
    last_used_at: datetime | None = None


class SpecialistExamAnswer(SQLModel, table=True):
    """Uzman ajanın sınav cevabı ve denetim değerlendirmesi.

    verdict: correct/partial/wrong/unverifiable
    error_kind: missing_knowledge/misinterpretation/source_confusion/hallucination/
                contradiction/none
    """
    __tablename__ = "specialistexamanswer"

    id: int | None = Field(default=None, primary_key=True)
    question_id: int = Field(index=True)
    specialty: str = Field(index=True)
    agent_answer: str
    verdict: str = Field(index=True)
    error_kind: str = ""
    analysis: str = ""
    provider_model: str = ""
    created_at: datetime = Field(default_factory=now, index=True)


class SpecialistGap(SQLModel, table=True):
    """Tespit edilen bilgi açığı ve kapanma durumu.

    status: open (eksik kaydı açıldı) / teaching (öğretim yapıldı, tekrar sınav bekliyor) /
    retest (yeniden sınanıyor) / closed (tekrar sınavı geçildi).
    """
    __tablename__ = "specialistgap"

    id: int | None = Field(default=None, primary_key=True)
    specialty: str = Field(index=True)
    topic: str = Field(index=True)
    subtopic: str = ""
    gap_kind: str = "missing_knowledge"
    detail: str
    evidence_json: str = "[]"
    teaching_json: str = "{}"
    status: str = Field(default="open", index=True)
    attempts: int = 0
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now, index=True)
    resolved_at: datetime | None = None


class SpecialistConsultationDebate(SQLModel, table=True):
    """Uzmanlar arası itiraz turu kaydı (denetlenebilirlik; additive tablo).

    debate_json: [{challenger, target, kind, point, reason, source, ...}] itirazları
    ve [{specialty, objection_point, verdict, reason, revised_point}] yanıtları birlikte tutar.
    """
    __tablename__ = "specialistconsultationdebate"

    id: int | None = Field(default=None, primary_key=True)
    owner_user_id: int = Field(index=True)
    question: str
    debate_json: str = "[]"
    created_at: datetime = Field(default_factory=now, index=True)


class SpecialistLearningState(SQLModel, table=True):
    """Uzman başına öğrenme döngüsü durumu; kalıcı, kesintiye uğradığında kaldığı yerden devam eder."""
    __tablename__ = "specialistlearningstate"

    id: int | None = Field(default=None, primary_key=True)
    specialty: str = Field(index=True, unique=True)
    cycle: int = 0
    questions_generated: int = 0
    questions_asked: int = 0
    correct: int = 0
    partial: int = 0
    wrong: int = 0
    provider_calls: int = 0
    gaps_open: int = 0
    gaps_closed: int = 0
    last_run_at: datetime | None = None
    updated_at: datetime = Field(default_factory=now)


class SpecialistCoverageCell(SQLModel, table=True):
    """Bilgi Kapsam Matrisi hücresi: uzmanlık x ana konu bazlı dürüst sayaçlar."""
    __tablename__ = "specialistcoveragecell"

    id: int | None = Field(default=None, primary_key=True)
    specialty: str = Field(index=True)
    topic: str = Field(index=True)
    subtopic_count: int = 0
    inventoried: int = 0
    extracted: int = 0
    structured: int = 0
    verified: int = 0
    missing: int = 0
    updated_at: datetime = Field(default_factory=now)


class SpecialistConsultation(SQLModel, table=True):
    """Orkestratör cevap kaydı: yönlendirme, uzman taslakları ve final cevap (denetlenebilirlik)."""
    __tablename__ = "specialistconsultation"

    id: int | None = Field(default=None, primary_key=True)
    owner_user_id: int = Field(index=True)
    question: str
    routed_json: str = "[]"
    drafts_json: str = "[]"
    contradictions_json: str = "[]"
    challenger_json: str = "{}"
    final_answer: str = ""
    created_at: datetime = Field(default_factory=now, index=True)


SPECIALIST_TABLE_MODELS = (
    SpecialistKnowledgeUnit,
    SpecialistKnowledgeUnitVersion,
    SpecialistTopicRow,
    SpecialistExamQuestion,
    SpecialistExamAnswer,
    SpecialistGap,
    SpecialistLearningState,
    SpecialistCoverageCell,
    SpecialistConsultation,
    SpecialistConsultationDebate,
)


def unit_key(specialty: str, topic: str, subtopic: str, unit_kind: str, statement: str) -> str:
    """Aynı bilgiyi iki kez yazmayı önleyen deterministik anahtar."""
    return stamp([specialty.casefold(), topic.casefold(), (subtopic or "").casefold(),
                  unit_kind.casefold(), " ".join(statement.casefold().split())])


def upsert_unit(session, *, specialty, topic, subtopic="", unit_kind="definition",
                statement="", details="", source_file="", source_section="",
                source_page=None, source_pack="", origin="notes", related=None,
                change_reason="") -> tuple[SpecialistKnowledgeUnit, bool]:
    """Bilgi birimini anahtarına göre ekler; varsa yeni sürüm üretip geçmişe yazar.

    Returns (unit, created).
    """
    from sqlmodel import select
    key = unit_key(specialty, topic, subtopic, unit_kind, statement)
    existing = session.exec(select(SpecialistKnowledgeUnit).where(
        SpecialistKnowledgeUnit.knowledge_key == key)).first()
    if existing is not None:
        if existing.status == "retired":
            session.add(SpecialistKnowledgeUnitVersion(
                unit_id=existing.id, version=existing.version,
                statement=existing.statement, details=existing.details,
                status=existing.status, change_reason="reactivate"))
            existing.status = "draft"
            existing.version += 1
            existing.updated_at = now()
            session.add(existing)
            return existing, False
        existing.updated_at = now()
        session.add(existing)
        return existing, False
    unit = SpecialistKnowledgeUnit(
        specialty=specialty, knowledge_key=key, topic=topic, subtopic=subtopic or "",
        unit_kind=unit_kind, statement=statement, details=details or "",
        source_file=source_file, source_section=source_section or "",
        source_page=source_page, source_pack=source_pack or "", origin=origin,
        related_topics=json.dumps(related or [], ensure_ascii=False))
    session.add(unit)
    session.flush()
    return unit, True


def get_or_create_learning_state(session, specialty_key: str) -> SpecialistLearningState:
    from sqlmodel import select
    state = session.exec(select(SpecialistLearningState).where(
        SpecialistLearningState.specialty == specialty_key)).first()
    if state is None:
        state = SpecialistLearningState(specialty=specialty_key)
        session.add(state)
        session.flush()
    return state


def approve_unit(session, unit_id: int, *, approver: str, note: str = "") -> tuple[SpecialistKnowledgeUnit, bool]:
    """Hekim onayıyla bilgi birimini kalıcılaştırır (madde 9 kapısı).

    MADDE 3 sözleşmesi: model kendi ürettiği öğretimi kendi başına klinik
    gerçek olarak onaylayamaz; 'verified' durumu yalnız BURADAN geçer —
    insan (hekim) onayı. Onay sürüm geçmişine yazılır; eski sürüm asla
    silinmez. Retired birim onaylanamaz (önce yeniden aktifleştirilmeli).

    Returns (unit, approved). approved=False: birim yok ya da retired.
    """
    unit = session.get(SpecialistKnowledgeUnit, unit_id)
    if unit is None or unit.status == "retired":
        return (unit, False)
    if unit.status != "verified":
        session.add(SpecialistKnowledgeUnitVersion(
            unit_id=unit.id, version=unit.version,
            statement=unit.statement, details=unit.details,
            status=unit.status,
            change_reason=f"physician_approved by {approver}"
                          + (f": {note[:200]}" if note else "")))
        unit.version += 1
        unit.status = "verified"
        unit.updated_at = now()
    session.add(unit)
    session.flush()
    return (unit, True)
