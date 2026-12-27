#!/usr/bin/env python3
"""Sınayıcı ÖĞRENME fazı — "yanlış yaptıklarında doğrusunu öğreniyorlar mı sürekli?"

Canlı fazın yanlış cevapladığı sorulardan gerçek öğrenme döngüsü koşar:
  1. SpecialistGap kaydı açılır (ajanın eksiği kalıcı hale gelir)
  2. teach_gap: kaynak temelli öğretim — SpecialistKnowledgeUnit (origin=runtime)
     bilgi hafızasına İŞLENİR (öğrenme kalıcıdır)
  3. retest_gap: aynı konu YENİ soruyla tekrar sınavlanır; gap durumu
     open → teaching → retest/closed izlenir
  4. Doğrulama: öğretilen birim sonraki erişimde knowledge_pack runtime
     katmanından ÇIKIYOR mu (yani ajan artık bu bilgiyi kullanabiliyor mu)

DB: sandbox SQLite dosyası — kalıcı tablolar gerçek şemayla oluşturulur.
"""
from __future__ import annotations

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

DB_PATH = os.environ.get("EXAMINER_LEARN_DB", os.path.join(REPO, ".examiner_learn.db"))

os.environ["SPECIALIST_AGENTS_ENABLED"] = "1"
os.environ["SPECIALIST_PACK_ROOT"] = os.path.join(REPO, "specialists_knowledge")

# --- Sandbox uyum kaması (YALNIZCA bu ölçüm koşusu; üretim kodu/kayıt sözleşmesi değişmez) ---
# Üretim memory.now() naive UTC datetime üretir (PostgreSQL'de sorunsuz). Sandbox
# SQLite'ı sqlmodel 0.0.44 UTCDateTime'i ile naive değerleri reddediyor; ölçümün
# akmasını sağlamak için değerleri UTC varsayarak bağlarız.
from datetime import timezone as _tz

from sqlmodel.sql.sqltypes import UTCDateTime as _UTCDT


def _utc_assumed_bind_param(value, dialect):  # noqa: ANN001
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=_tz.utc)


_UTCDT.process_bind_param = lambda self, value, dialect: _utc_assumed_bind_param(value, dialect)


def setup_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    from sqlmodel import create_engine
    import app.specialists.memory as mem
    engine = create_engine(f"sqlite:///{DB_PATH}")
    # yalnızca uzman ajan belleği tabloları
    tables = [mem.SpecialistKnowledgeUnit, mem.SpecialistKnowledgeUnitVersion,
              mem.SpecialistTopicRow, mem.SpecialistExamQuestion,
              mem.SpecialistExamAnswer, mem.SpecialistGap,
              mem.SpecialistLearningState, mem.SpecialistCoverageCell,
              mem.SpecialistConsultation]
    for t in tables:
        t.__table__.create(engine, checkfirst=True)
    return engine


def run_learn(questions: list[dict], key: dict, out: str) -> None:
    # canlı sonuçlardan yanlışları seç
    live_path = os.path.join(REPO, "eval", "benchmark", "examiner", "live_results.json")
    if not os.path.exists(live_path):
        print("canlı sonuç yok — önce --phase live koşun")
        sys.exit(1)
    with open(live_path, encoding="utf-8") as fh:
        live = json.load(fh)
    results = live.get("results") or []
    answered = [r for r in results if r.get("answered")]
    # başarısız: altın kaynak bulunamadı VEYA düşük erim
    failures = [r for r in answered if (not r.get("golden_src")) or (r.get("recall", 0) < 0.25)]
    if not failures:
        failures = sorted(answered, key=lambda r: r.get("recall", 0))[:2]
    print(f"öğrenme döngüsüne alınacak yanlışlar: {len(failures)}")

    # köprü + DB
    from run_examiner_live import install_bridge, StubSession
    install_bridge()
    engine = setup_db()
    from sqlmodel import Session
    from app.specialists import examiner
    from app.specialists.examiner import (SliceBudget, open_gap, teach_gap, retest_gap)
    from app.specialists.memory import SpecialistKnowledgeUnit
    from app.specialists import knowledge_pack
    from sqlmodel import select

    report: dict = {"cycles": []}
    with Session(engine) as session:
        for r in failures[:3]:
            qid = r["id"]
            k = key.get(qid)
            if not k:
                continue
            spec = r["specialty"]
            topic = (k["source"].get("section") or "genel")[:120] or "genel"
            t0 = time.time()
            cyc: dict = {"id": qid, "specialty": spec, "question": r["question"][:180],
                         "before": {"golden_src": r.get("golden_src"),
                                    "recall": r.get("recall")}}
            # 1) gap aç
            gap = open_gap(session, specialty_key=spec, topic=topic,
                           subtopic="", error_kind="retrieval_miss",
                           detail=("Sınav sorusu yanıtında altın kaynak bulunamadı / erim düşük. "
                                   f"Soru: {r['question'][:300]}"),
                           evidence={"question_id": qid,
                                     "expected": k["expected_verbatim"][:500]})
            session.commit()
            cyc["gap_status_open"] = gap.status
            # 2) öğret — kaynak temelli, kalıcı birim
            budget = SliceBudget(max_questions=6, max_provider_calls=16)
            try:
                gap = teach_gap(session, gap, budget)
                session.commit()
                cyc["gap_status_taught"] = gap.status
                taught_units = session.exec(select(SpecialistKnowledgeUnit).where(
                    SpecialistKnowledgeUnit.specialty == spec,
                    SpecialistKnowledgeUnit.origin == "runtime").order_by(
                    SpecialistKnowledgeUnit.id.desc()).limit(6)).all()
                cyc["taught_units"] = [{"statement": u.statement[:160],
                                        "topic": u.topic[:80],
                                        "status": u.status} for u in taught_units]
            except Exception as exc:
                cyc["teach_error"] = f"{type(exc).__name__}: {exc}"[:200]
                report["cycles"].append(cyc)
                continue
            # 3) tekrar sınav — YENİ soru, aynı konu
            try:
                q_row, record = retest_gap(session, gap, budget)
                session.commit()
                cyc.update({
                    "retest_verdict": getattr(record, "verdict", None),
                    "retest_answer": (getattr(record, "agent_answer", "") or getattr(record, "answer", "") or "")[:400],
                    "gap_status_after_retest": gap.status,
                })
            except Exception as exc:
                cyc["retest_error"] = f"{type(exc).__name__}: {exc}"[:200]
            # 4) doğrulama — öğretilen birim bundan sonraki erişimde çıkıyor mu?
            try:
                probe = k["expected_verbatim"][:200]
                items = knowledge_pack.retrieve(spec, probe, top_k=40,
                                                include_shared=False,
                                                runtime_session=session)
                runtime_hits = [it for it in items if it.origin == "runtime"]
                cyc["runtime_unit_now_retrievable"] = bool(runtime_hits)
                cyc["runtime_hit_statements"] = [it.statement[:120] for it in runtime_hits[:3]]
            except Exception as exc:
                cyc["verify_error"] = f"{type(exc).__name__}: {exc}"[:200]
            cyc["seconds"] = round(time.time() - t0, 1)
            report["cycles"].append(cyc)

    # özet
    cycles = report["cycles"]
    taught = [c for c in cycles if c.get("gap_status_taught") == "teaching"]
    closed = [c for c in cycles if c.get("gap_status_after_retest") in ("closed", "retest")]
    retrievable = [c for c in cycles if c.get("runtime_unit_now_retrievable")]
    report["summary"] = {
        "cycles": len(cycles),
        "taught": len(taught),
        "gap_closed_or_retest": len(closed),
        "taught_unit_now_retrievable": len(retrievable),
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print(json.dumps(report.get("summary", {}), ensure_ascii=False, indent=1))
    print(f"yaz: {out}")
