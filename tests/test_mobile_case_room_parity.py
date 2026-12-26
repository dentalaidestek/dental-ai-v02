"""V95 case-room parity: the native consultation screen renders the web
expert_case_room.html state cards. The room endpoint must therefore expose the
same anchors the web template uses: the live completion countdown, the
report/delete retention deadlines (retention start +3 / +7 days) and the
compact payment row."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine

from app import main, mobile_api

_SESSION_TOKEN = {1: "token1-" + "B" * 28, 2: "token2-" + "B" * 28}


@pytest.fixture
def room(monkeypatch, tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "room.db"),
                           connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(mobile_api, "engine", engine)
    now = main._utcnow_naive()
    with Session(engine) as s:
        for i in (1, 2):
            s.add(main.User(id=i, username="room-user-" + str(i), display_name="Synthetic " + str(i),
                            role="DOCTOR", is_active=True, email_verified_at=now))
            s.add(main.SessionToken(token_hash=main.hash_session_token(_SESSION_TOKEN[i]), user_id=i,
                                    expires_at=now + timedelta(days=1)))
        s.add(main.ConsultationCase(
            id=1, requester_user_id=1, expert_user_id=2, specialty="Endodonti",
            clinical_summary="Synthetic", question="Synthetic", status="ACTIVE",
            expert_response_deadline=now + timedelta(hours=1)))
        s.add(main.ConsultationCase(
            id=2, requester_user_id=1, expert_user_id=2, specialty="Endodonti",
            clinical_summary="Synthetic", question="Synthetic", status="COMPLETED",
            completed_at=now - timedelta(days=1),
            expert_response_deadline=now - timedelta(days=2)))
        s.add(main.ConsultationPayment(case_id=1, provider="iyzico", amount=250, status="NOT_STARTED"))
        s.add(main.ConsultationPayment(case_id=2, provider="iyzico", amount=180, status="REFUNDED"))
        s.commit()
    c = TestClient(main.app)
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKEN[1]
    return c


def test_active_case_exposes_payment_and_parity_anchors(room):
    case = room.get("/api/mobile/v1/consultations/1").json()["case"]
    # Compact payment row (web case-payment-compact mirror).
    assert case["payment"] == {"status": "NOT_STARTED", "amount": 250}
    assert isinstance(case["iyzico_enabled"], bool)
    # An ACTIVE case has no retention clock running yet.
    assert case["chat_report_deadline"] is None
    assert case["chat_delete_deadline"] is None
    assert case["completion_confirmation_deadline"] is None


def test_completed_case_exposes_web_retention_deadlines(room):
    case = room.get("/api/mobile/v1/consultations/2").json()["case"]
    assert case["payment"] == {"status": "REFUNDED", "amount": 180}
    completed_at = main._utcnow_naive() - timedelta(days=1)
    retention_start = main._consultation_retention_start(
        main.ConsultationCase(id=2, completed_at=completed_at))
    # The web room shows: report until retention start +3 days, permanent
    # delete at retention start +7 days (Türkiye local display on the client).
    assert case["chat_report_deadline"][:16] == (retention_start + timedelta(days=3)).isoformat()[:16]
    assert case["chat_delete_deadline"][:16] == (retention_start + timedelta(days=7)).isoformat()[:16]
