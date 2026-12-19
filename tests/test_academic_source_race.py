"""Arka plan indeks profili yükseltmesi tamamlanmış bir yanıtı çöpe atmamalı.

Canlı bulgu (V52 sistem incelemesi): taze indekslenmiş derste İLK gerçek soru
409 'Ders kaynakları değişti' ile düştü (55,6 sn sonra FAILED). Hazır olma
yoklamaları (index-status — uygulama sürekli atar) worker parmak izi farkını
görünce aynı dosyalar için profili yükseltmeyi kuyruğa alır; worker bu
yükseltmeyi yanıt hazırlanırken bitirirse kaydetme anındaki sürüm kontrolü
bunu kullanıcı kaynak değişikliği sanıyordu. Planlayıcı + tarama + üretim
(40-60 sn iş) tek satırlık hatayla çöpe gidiyordu ve kullanıcı aynı soruyu
yeniden göndermek zorunda kalıyordu.
"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import BackgroundTasks
from fastapi.responses import JSONResponse
from sqlmodel import Session, create_engine
from sqlalchemy import update

from app.academic_request_understanding import StudyRequest, UnderstandingResult
from app.study_retrieval_v2 import RetrievalResult


def _versions(active='v1', building=None, size=100, path='/files/a.pdf', count=1):
    return [(i + 1, path, size, active, building) for i in range(count)]


def test_identical_versions_are_never_a_conflict():
    from app.main import _source_versions_conflict
    assert _source_versions_conflict(_versions(), _versions()) is False


def test_background_upgrade_completion_is_not_a_conflict():
    from app.main import _source_versions_conflict
    # Worker aynı dosyayı yeniden indeksledi: active sürüm değişti, rezervasyon temizlendi.
    assert _source_versions_conflict(_versions(active='v1'), _versions(active='upgrade-abc-v2')) is False


def test_pending_upgrade_reservation_is_not_a_conflict():
    from app.main import _source_versions_conflict
    # Yükseltme kuyruğa alındı ama henüz bitmedi; aktif kanıt sürümü aynı.
    assert _source_versions_conflict(_versions(active='v1'), _versions(active='v1', building='upgrade-abc-v2')) is False


def test_added_or_removed_material_is_a_conflict():
    from app.main import _source_versions_conflict
    assert _source_versions_conflict(_versions(count=1), _versions(count=2)) is True
    assert _source_versions_conflict(_versions(count=2), _versions(count=1)) is True


def test_replaced_file_is_a_conflict():
    from app.main import _source_versions_conflict
    assert _source_versions_conflict(_versions(size=100), _versions(size=999)) is True
    assert _source_versions_conflict(_versions(path='/files/a.pdf'), _versions(path='/files/b.pdf')) is True


def _ask_pipeline(monkeypatch, mid_answer_mutation):
    """Uçtan uca soru akışı: planlayıcı → tarama → üretim. Üretim SIRASINDA
    veritabanına mid_answer_mutation uygulanır (worker yarışını simüle eder)."""
    from app import main as web

    engine = create_engine('sqlite:///:memory:')
    web.User.__table__.create(engine)
    web.StudyCourse.__table__.create(engine)
    web.StudyChatMessage.__table__.create(engine)
    web.StudyMaterial.__table__.create(engine)
    monkeypatch.setattr(web, 'engine', engine)
    with Session(engine) as s:
        s.add(web.User(id=1, username='u1', email='a@b.c', display_name='U',
                       role='USER', is_active=True))
        s.add(web.StudyCourse(id=3, owner_user_id=1, title='Protetik Ders Notları', description=''))
        s.add(web.StudyMaterial(id=1, course_id=3, owner_user_id=1,
                                original_filename='a.pdf', display_name='a', stored_filename='a.pdf',
                                file_path='/files/a.pdf', material_type='note', mime_type='application/pdf',
                                size_bytes=100, index_status='READY', active_index_version='v1'))
        s.commit()

    monkeypatch.setattr(web, 'classify_course_scope', lambda *a, **k: 'DENTAL')
    monkeypatch.setattr(web, 'course_v2_ready', lambda *a, **k: True)
    monkeypatch.setattr(web, '_study_learning_context', lambda *a, **k: {})
    monkeypatch.setattr(web, '_prepare_study_pdf', lambda *a, **k: None)

    def fake_understanding(question, history, *, source_outline=None):
        return UnderstandingResult(
            plan=StudyRequest('Stafne kisti nedir?', 'answer', 'topic', None, None, '', ('stafne kisti',)),
            attempted=True, outcome='interpreted')

    def fake_retrieval(session, **kwargs):
        return RetrievalResult(evidence_sufficient=True, resolved_query='Stafne kisti nedir?', study_task={})

    def racing_generation(course_title, message, history, rag_result):
        with Session(web.engine) as worker:
            mid_answer_mutation(worker, web)
            worker.commit()
        return 'Stafne kisti, mandibulanın alt polunda görülen ...'

    monkeypatch.setattr('app.academic_request_understanding.understand_study_request', fake_understanding)
    monkeypatch.setattr('app.academic_request_understanding.retrieve_understood_course_context', fake_retrieval)
    monkeypatch.setattr('app.academic_dense_retrieval.prepare_query_embedding', lambda *a, **k: None)
    monkeypatch.setattr('app.academic_chunk_links.planner_source_outline', lambda *a, **k: {})
    monkeypatch.setattr('app.academic_pdf_revision.planner_pdf_outline', lambda *a, **k: {})
    monkeypatch.setattr('app.academic_learning.remember', lambda *a, **k: None)
    monkeypatch.setattr(web, 'ask_study_ai_v2', racing_generation)

    request = SimpleNamespace(state=SimpleNamespace(academic_run_id=None))
    user = SimpleNamespace(id=1, is_active=True, role='USER')
    response = web._run_owned_study_request(request, 3, BackgroundTasks(), 'Stafne kisti nedir?', user=user)
    return engine, web, response


def test_worker_upgrade_mid_answer_does_not_discard_the_answer(monkeypatch):
    """Worker yanıt hazırlanırken aynı dosyanın indeksini yükseltirse yanıt
    kaydedilmeli (önceden: 409 'Ders kaynakları değişti' ve tüm iş çöpe)."""
    def upgrade(worker, web):
        worker.execute(update(web.StudyMaterial).where(web.StudyMaterial.id == 1)
                       .values(active_index_version='upgrade-abc-v2', building_index_version=None))
    engine, web, response = _ask_pipeline(monkeypatch, upgrade)
    assert response.status_code == 200
    payload = __import__('json').loads(response.body)
    assert payload['ok'] is True and payload['answer'].startswith('Stafne')
    with Session(engine) as s:
        rows = s.exec(web.select(web.StudyChatMessage)).all()
        assert [row.role for row in rows] == ['USER', 'ASSISTANT']
        assert rows[1].content.startswith('Stafne')
        material = s.get(web.StudyMaterial, 1)
        assert material.active_index_version == 'upgrade-abc-v2'


def test_user_replacing_the_file_mid_answer_still_conflicts(monkeypatch):
    """Gerçek kullanıcı kaynak değişikliği (dosya değiştirme) çakışma olarak
    kalır: eski kanıtla yazılmış yanıt kaydedilmez."""
    def replace(worker, web):
        worker.execute(update(web.StudyMaterial).where(web.StudyMaterial.id == 1)
                       .values(size_bytes=999, file_path='/files/replaced.pdf'))
    engine, web, response = _ask_pipeline(monkeypatch, replace)
    assert response.status_code == 409
    payload = __import__('json').loads(response.body)
    assert payload['ok'] is False and 'Ders kaynakları değişti' in payload['error']
    with Session(engine) as s:
        rows = s.exec(web.select(web.StudyChatMessage)).all()
        assert rows == []
