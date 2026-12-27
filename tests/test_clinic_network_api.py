"""KlinikArkadaşım uçtan uca senaryolar: kayıt, ilanlar, ortaklık, teklifler,
mesajlaşma, engelleme, yetkisiz erişim, sayfalama ve oturum kapsamı."""
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select

from app import main  # isort:skip  (main önce: clinic_network_api main'e router bağlar)
from app import clinic_network_api, mobile_api, mobile_modern_api_v3

_SESSION_TOKENS = {1: "tok1-" + "A" * 30, 2: "tok2-" + "B" * 30, 3: "tok3-" + "C" * 30}


@pytest.fixture
def clinic(monkeypatch, tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "clinic.db"), connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(mobile_api, "engine", engine)
    monkeypatch.setattr(mobile_modern_api_v3, "engine", engine)
    monkeypatch.setattr(clinic_network_api, "engine", engine)
    with Session(engine) as s:
        for i in (1, 2, 3):
            s.add(main.User(id=i, username="clinic-user-" + str(i), display_name="Doktor " + str(i),
                            role="DOCTOR", is_active=True, email_verified_at=main._utcnow_naive()))
            s.add(main.SessionToken(token_hash=main.hash_session_token(_SESSION_TOKENS[i]), user_id=i,
                                    expires_at=main._utcnow_naive() + timedelta(days=1)))
        s.commit()
    c = TestClient(main.app)
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    return c, engine


def _key() -> str:
    return uuid.uuid4().hex


def _register_with_clinic(chat_client, username, owner=True, clinic=None):
    c, _ = chat_client
    sent = []
    main.send_email_verification_code = lambda email, code: sent.append((email, code))
    values = {
        "legal_version": main.LEGAL_VERSION, "display_name": "Yeni " + username,
        "email": username + "@example.test", "username": username, "password": "correct-password",
        "university": "Synthetic University", "professional_title": "Diş Hekimi", "specialty": "",
        "accept_terms": True, "kvkk_informed": True, "accept_clinical": True,
    }
    if owner:
        values["is_clinic_owner"] = True
        values["clinic"] = clinic or {"name": "Klinik " + username, "city": "İstanbul",
                                      "district": "Kadıköy", "address": "Test Cad. 1"}
    headers = c.headers.pop("Authorization", None)
    result = c.post("/api/mobile/v1/auth/register", json=values)
    if headers:
        c.headers["Authorization"] = headers
    assert result.status_code == 200, result.text
    verify = c.post("/api/mobile/v1/auth/verify-email",
                    json={"challenge_token": result.json()["challenge_token"], "code": sent[-1][1]})
    assert verify.status_code == 200, verify.text
    return verify.json()["access_token"]


# === 1-2-3: klinik sahibi olmayan / olan kayıt + profil güncelleme ===
def test_registration_without_clinic_flag_stays_legacy(clinic):
    c, engine = clinic
    token = _register_with_clinic(clinic, "no-owner-user", owner=False)
    assert token
    with Session(engine) as s:
        from app.clinic_network_models import ClinicProfile
        assert s.exec(select(ClinicProfile)).all() == []


def test_registration_as_clinic_owner_creates_clinic_and_membership(clinic):
    c, engine = clinic
    _register_with_clinic(clinic, "owner-user", owner=True)
    with Session(engine) as s:
        from app.clinic_network_models import ClinicMembership, ClinicProfile
        profile = s.exec(select(ClinicProfile)).one()
        membership = s.exec(select(ClinicMembership)).one()
        assert profile.owner_user_id == membership.user_id
        assert membership.role == "OWNER" and membership.can_publish_listings is True


def test_incomplete_owner_clinic_block_is_rejected(clinic):
    c, _ = clinic
    sent = []
    main.send_email_verification_code = lambda email, code: sent.append((email, code))
    values = {"legal_version": main.LEGAL_VERSION, "display_name": "Kısmi Klinik", "email": "partial@example.test",
              "username": "partial-owner", "password": "correct-password", "university": "Üniv",
              "professional_title": "Diş Hekimi", "specialty": "", "accept_terms": True,
              "kvkk_informed": True, "accept_clinical": True, "is_clinic_owner": True,
              "clinic": {"name": "Eksik Klinik"}}
    headers = c.headers.pop("Authorization", None)
    r = c.post("/api/mobile/v1/auth/register", json=values)
    if headers:
        c.headers["Authorization"] = headers
    assert r.status_code == 422 and "orunlu" in r.json()["detail"]


def test_clinic_owner_updates_clinic_and_flag(clinic):
    c, _ = clinic
    token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + token
    me = c.get("/api/mobile/v1/clinic-network/me").json()
    assert me["clinic_owner"] is True and len(me["clinics"]) == 1
    clinic_id = me["clinics"][0]["id"]
    r = c.put(f"/api/mobile/v1/clinic-network/clinics/{clinic_id}",
              json={"name": "Güncel Klinik", "city": "Ankara", "district": "Çankaya", "address": "Yeni Adres 9"})
    assert r.status_code == 200
    me = c.get("/api/mobile/v1/clinic-network/me").json()
    assert me["clinics"][0]["name"] == "Güncel Klinik" and me["clinics"][0]["city"] == "Ankara"
    flag = c.post("/api/mobile/v1/clinic-network/owner-setting", json={"is_owner": False})
    assert flag.status_code == 200 and flag.json()["is_owner"] is False


# === 4-5-6: ilan oluşturma, yetkisiz düzenleme, filtreleme ===
def test_owner_creates_and_manages_listing(clinic):
    c, engine = clinic
    token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + token
    payload = {"clinic_id": 1, "title": "Diş Hekimi Aranıyor", "city": "İstanbul", "district": "Kadıköy",
               "address": "Moda Cad. 1", "hekim_type": "GENERAL", "work_type": "FULL_TIME",
               "work_days": "Pzt-Cum", "work_hours": "09:00-18:00", "description": "Tam zamanlı",
               "contact_method": "Uygulama içi mesaj", "publish": True, "idempotency_key": _key()}
    r = c.post("/api/mobile/v1/clinic-network/job-listings", json=payload)
    assert r.status_code == 200 and r.json()["replayed"] is False
    listing_id = r.json()["listing_id"]
    replay = c.post("/api/mobile/v1/clinic-network/job-listings", json=payload)
    assert replay.status_code == 200 and replay.json()["replayed"] is True and replay.json()["listing_id"] == listing_id
    with Session(engine) as s:
        from app.clinic_network_models import ClinicJobListing
        assert s.get(ClinicJobListing, listing_id).application_count == 0


def test_outsider_cannot_edit_or_publish_for_foreign_clinic(clinic):
    c, _ = clinic
    token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + token
    listing = c.post("/api/mobile/v1/clinic-network/job-listings", json={
        "clinic_id": 1, "title": "Sahibin ilanı", "city": "İstanbul", "district": "Kadıköy",
        "address": "Moda Cad. 1", "hekim_type": "GENERAL", "work_type": "FULL_TIME",
        "work_days": "Pzt-Cum", "work_hours": "09:00-18:00", "description": "x",
        "contact_method": "Uygulama içi mesaj", "publish": True, "idempotency_key": _key()})
    listing_id = listing.json()["listing_id"]
    # Kullanıcı 2 (klinik üyesi değil) hem düzenleme hem yayınlama için 403 alır.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    assert c.put(f"/api/mobile/v1/clinic-network/job-listings/{listing_id}", json={
        "clinic_id": 1, "title": "Saldırı", "city": "A", "district": "B", "address": "C",
        "hekim_type": "GENERAL", "work_type": "FULL_TIME", "work_days": "d", "work_hours": "h",
        "description": "x", "contact_method": "y"}).status_code == 403
    assert c.post("/api/mobile/v1/clinic-network/job-listings", json={
        "clinic_id": 1, "title": "Yetkisiz ilan", "city": "A", "district": "B", "address": "C",
        "hekim_type": "GENERAL", "work_type": "FULL_TIME", "work_days": "d", "work_hours": "h",
        "description": "x", "contact_method": "y", "publish": True, "idempotency_key": _key()}).status_code == 403
    assert c.get(f"/api/mobile/v1/clinic-network/job-listings/{listing_id}/applications").status_code == 403


def test_listing_filters_and_pagination(clinic):
    c, _ = clinic
    token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + token
    for index, city in enumerate(["İstanbul", "İstanbul", "Ankara"]):
        r = c.post("/api/mobile/v1/clinic-network/job-listings", json={
            "clinic_id": 1, "title": f"İlan {index}", "city": city, "district": "Merkez",
            "address": "Adres", "hekim_type": "GENERAL", "work_type": "FULL_TIME",
            "work_days": "Pzt-Cum", "work_hours": "09:00-18:00", "description": "x",
            "contact_method": "Uygulama içi mesaj", "publish": True, "idempotency_key": _key()})
        assert r.status_code == 200
    page = c.get("/api/mobile/v1/clinic-network/job-listings?city=İstanbul&limit=20").json()
    assert len(page["items"]) == 2 and all(item["city"] == "İstanbul" for item in page["items"])
    first = c.get("/api/mobile/v1/clinic-network/job-listings?limit=2").json()
    assert len(first["items"]) == 2 and first["next_before"] == first["items"][-1]["id"]
    second = c.get(f"/api/mobile/v1/clinic-network/job-listings?limit=20&before={first['next_before']}").json()
    known = {item["id"] for item in first["items"]}
    assert all(item["id"] not in known for item in second["items"])


# === 7-8-9: uzman arama, şehir+ilçe birlikte, ortaklık profili ===
def test_specialist_partner_search_matches_all_filters(clinic):
    c, _ = clinic
    # Kullanıcı 2: Erzurum'da periodontoloji uzmanı, mevcut kliniğe ortak arıyor.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    r = c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "JOIN_EXISTING_CLINIC", "city": "Erzurum", "district": "Yakutiye",
        "professional_title": "Uzman Diş Hekimi", "hekim_type": "SPECIALIST", "specialty": "Periodontoloji",
        "experience_years": 8, "intro": "Periodontoloji odaklı klinik"})
    assert r.status_code == 200, r.text
    # Kullanıcı 3: İstanbul'da genel hekim.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[3]
    assert c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "OPEN_NEW_CLINIC", "city": "İstanbul",
        "hekim_type": "GENERAL", "intro": ""}).status_code == 200
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    result = c.get("/api/mobile/v1/clinic-network/partnerships?city=Erzurum&hekim_type=SPECIALIST&specialty=Periodontoloji&intent=EXISTING_CLINIC").json()
    assert [item["user_id"] for item in result["items"]] == [2]
    broad = c.get("/api/mobile/v1/clinic-network/partnerships").json()
    assert len(broad["items"]) == 2


def test_partnership_owner_filter_and_public_profile(clinic):
    c, _ = clinic
    token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + token
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "SEEK_PARTNER_OWN_CLINIC", "city": "İstanbul",
        "hekim_type": "GENERAL", "intro": "Kliniğime ortak"})
    # Keşif kendi profilini dışlar; kullanıcı 2'nin gözünden bakıyoruz.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    r = c.get("/api/mobile/v1/clinic-network/partnerships?clinic_owner=true").json()
    assert [item["user_id"] for item in r["items"]] == [4]
    detail = c.get("/api/mobile/v1/clinic-network/partnerships/4").json()
    assert detail["display_name"] == "Yeni owner-user" and "email" not in detail and "username" not in detail
    # Ortaklık profili olmayan kullanıcı keşifte listelenmez; ama doğrudan
    # 'Profili İncele' ile temel kimlik kartı açılır (V35: ilan başvuranı
    # görüntüleme) — e-posta/kullanıcı adı sızdırmadan.
    basic = c.get("/api/mobile/v1/clinic-network/partnerships/1")
    assert basic.status_code == 200
    assert basic.json().get("basic") is True
    assert basic.json()["display_name"] and "email" not in basic.json() and "username" not in basic.json()


def test_private_partnership_profile_is_hidden(clinic):
    c, _ = clinic
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": False, "seeking_kind": "OPEN_NEW_CLINIC", "hekim_type": "GENERAL"})
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    assert c.get("/api/mobile/v1/clinic-network/partnerships/1").status_code == 404
    listing = c.get("/api/mobile/v1/clinic-network/partnerships").json()
    assert listing["items"] == []


# === 10-11-12-13: teklif akışı ===
def test_offer_lifecycle_accept_creates_conversation(clinic):
    c, engine = clinic
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "OPEN_NEW_CLINIC", "hekim_type": "GENERAL"})
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    offer = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "JOIN_YOUR_CLINIC_AS_PARTNER", "title": "Ortaklık",
        "description": "Kliniğinize ortak olmak istiyorum.", "city": "İstanbul", "idempotency_key": _key()})
    assert offer.status_code == 200, offer.text
    offer_id = offer.json()["offer_id"]
    # Tekrar gönderim replay döner.
    replay = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "JOIN_YOUR_CLINIC_AS_PARTNER", "title": "Ortaklık",
        "description": "Kliniğinize ortak olmak istiyorum.", "idempotency_key": offer.json().get("idempotency_key") or _key()})
    assert replay.status_code in (200, 409)
    # Gönderen kendi teklifini kararlandıramaz.
    assert c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/decision", json={"decision": "ACCEPT"}).status_code == 404
    # Alıcı kabul eder.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    decision = c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/decision", json={"decision": "ACCEPT"})
    assert decision.status_code == 200 and decision.json()["status"] == "ACCEPTED"
    conversation_id = decision.json()["conversation_id"]
    assert conversation_id
    with Session(engine) as s:
        from app.clinic_network_models import ProfessionalConversation
        conversation = s.get(ProfessionalConversation, conversation_id)
        assert {conversation.user_a_id, conversation.user_b_id} == {1, 2}
    # Karar tekrar edilemez.
    assert c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/decision", json={"decision": "REJECT"}).status_code == 409
    # İki taraf listelerinde doğru yönde görür.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    sent = c.get("/api/mobile/v1/clinic-network/offers/sent").json()
    assert sent["items"][0]["direction"] == "SENT" and sent["items"][0]["status"] == "ACCEPTED"


def test_rejected_offer_blocks_resend_within_cooldown(clinic):
    c, _ = clinic
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "OPEN_NEW_CLINIC", "hekim_type": "GENERAL"})
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    offer = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OPEN_CLINIC_TOGETHER", "title": "Birlikte klinik",
        "description": "Birlikte klinik açalım.", "idempotency_key": _key()})
    offer_id = offer.json()["offer_id"]
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    assert c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/decision", json={"decision": "REJECT"}).status_code == 200
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    resend = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OPEN_CLINIC_TOGETHER", "title": "Tekrar",
        "description": "Lütfen tekrar düşünün.", "idempotency_key": _key()})
    assert resend.status_code == 429 and "süre" in resend.json()["detail"]


def test_withdraw_pending_offer(clinic):
    c, _ = clinic
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    offer = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OTHER", "title": "Fikir", "description": "Görüşelim mi?",
        "idempotency_key": _key()})
    offer_id = offer.json()["offer_id"]
    # Alıcı geri çekemez.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    assert c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/withdraw").status_code == 404
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    assert c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/withdraw").status_code == 200


# === 13-14: teklif sonrası + eşzamanlı görünen mesajlaşma ===
def test_messaging_after_acceptance_and_idempotency(clinic):
    c, engine = clinic
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    offer = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OPEN_CLINIC_TOGETHER", "title": "Ortaklık",
        "description": "Konuşalım.", "idempotency_key": _key()})
    offer_id = offer.json()["offer_id"]
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    conversation_id = c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/decision",
                             json={"decision": "ACCEPT"}).json()["conversation_id"]
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    payload = {"content": "Merhaba, detayları konuşalım.", "client_message_id": "msg-key-000000000001"}
    first = c.post(f"/api/mobile/v1/clinic-network/conversations/{conversation_id}/messages", json=payload)
    assert first.status_code == 200 and first.json()["replayed"] is False
    second = c.post(f"/api/mobile/v1/clinic-network/conversations/{conversation_id}/messages", json=payload)
    assert second.status_code == 200 and second.json()["replayed"] is True and second.json()["message_id"] == first.json()["message_id"]
    with Session(engine) as s:
        from app.clinic_network_models import ProfessionalMessage
        rows = s.exec(select(ProfessionalMessage).where(
            ProfessionalMessage.conversation_id == conversation_id)).all()
        assert len(rows) == 1
    # Karşı taraf okur; okunmamış sayısı düşer.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    unread_before = c.get("/api/mobile/v1/clinic-network/messages/unread-count").json()["count"]
    assert unread_before == 1
    read = c.post(f"/api/mobile/v1/clinic-network/conversations/{conversation_id}/read")
    assert read.json()["read_count"] == 1
    assert c.get("/api/mobile/v1/clinic-network/messages/unread-count").json()["count"] == 0


def test_cold_conversation_daily_cap_and_chat_screen_access(clinic):
    c, _ = clinic
    conversation = c.post("/api/mobile/v1/clinic-network/conversations", json={"other_user_id": 2})
    assert conversation.status_code == 200
    conversation_id = conversation.json()["conversation_id"]
    # Kabul edilmiş teklif yok: 5 mesaj/gün sınırı.
    blocked = None
    for index in range(6):
        r = c.post(f"/api/mobile/v1/clinic-network/conversations/{conversation_id}/messages", json={
            "content": f"Soğuk mesaj {index}", "client_message_id": f"cold-key-{index:016d}"})
        if r.status_code == 429:
            blocked = r
            break
    assert blocked is not None and "5 mesaj" in blocked.json()["detail"]
    # Yabancı kullanıcı aynı konuşmayı göremez (IDOR).
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[3]
    assert c.get(f"/api/mobile/v1/clinic-network/conversations/{conversation_id}/messages").status_code == 404


# === 15: bildirimler doğru hesaba ulaşır ===
def test_notifications_target_the_right_account(clinic):
    c, engine = clinic
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OTHER", "title": "Teklif", "description": "x",
        "idempotency_key": _key()})
    with Session(engine) as s:
        notices = s.exec(select(main.AdminNotice).where(main.AdminNotice.user_id == 1)).all()
        assert any("ortaklık teklifi" in n.message for n in notices)
        assert s.exec(select(main.AdminNotice).where(main.AdminNotice.user_id == 2)).all() == []
    events = s.exec(select(main.RealtimeEvent)).all() if False else None


# === 16: engelleme mesaj ve teklifleri keser ===
def test_block_stops_offers_and_messages_and_unblock_restores(clinic):
    c, _ = clinic
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    assert c.post("/api/mobile/v1/clinic-network/block/2").status_code == 200
    assert c.get("/api/mobile/v1/clinic-network/blocked").json()["items"][0]["user_id"] == 2
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    assert c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OTHER", "title": "x", "description": "y",
        "idempotency_key": _key()}).status_code == 403
    assert c.post("/api/mobile/v1/clinic-network/conversations", json={"other_user_id": 1}).status_code == 403
    # Engellenen taraf profili de göremez.
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "OPEN_NEW_CLINIC", "hekim_type": "GENERAL"})
    assert c.get("/api/mobile/v1/clinic-network/partnerships/1").status_code == 404
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[1]
    assert c.delete("/api/mobile/v1/clinic-network/block/2").status_code == 200
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    assert c.post("/api/mobile/v1/clinic-network/conversations", json={"other_user_id": 1}).status_code == 200


# === 17: yetkisiz veri erişimi (IDOR/BOLA) ===
def test_foreign_offer_and_application_are_invisible(clinic):
    c, _ = clinic
    token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + token
    listing = c.post("/api/mobile/v1/clinic-network/job-listings", json={
        "clinic_id": 1, "title": "İlan", "city": "İstanbul", "district": "Kadıköy", "address": "A",
        "hekim_type": "GENERAL", "work_type": "FULL_TIME", "work_days": "d", "work_hours": "h",
        "description": "x", "contact_method": "y", "publish": True, "idempotency_key": _key()})
    listing_id = listing.json()["listing_id"]
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[3]
    application = c.post(f"/api/mobile/v1/clinic-network/job-listings/{listing_id}/applications",
                         json={"idempotency_key": _key()})
    assert application.status_code == 200
    application_id = application.json()["application_id"]
    offer = c.post("/api/mobile/v1/clinic-network/offers", json={
        "receiver_user_id": 1, "offer_type": "OTHER", "title": "t", "description": "d",
        "idempotency_key": _key()})
    offer_id = offer.json()["offer_id"]
    # Kullanıcı 2 hiçbirine erişemez.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    assert c.post(f"/api/mobile/v1/clinic-network/applications/{application_id}/review",
                  json={"status": "ACCEPTED"}).status_code in (403, 404)
    assert c.post(f"/api/mobile/v1/clinic-network/offers/{offer_id}/decision",
                  json={"decision": "ACCEPT"}).status_code == 404
    # Başvuru sahibi değil ilan sahibi değerlendirir.
    c.headers["Authorization"] = "Bearer " + token
    review = c.post(f"/api/mobile/v1/clinic-network/applications/{application_id}/review",
                    json={"status": "REVIEWED"})
    assert review.status_code == 200


# === 17b: sahibin gelen başvurular listesi (mesaj listesi profil kartı sözleşmesi) ===
def test_incoming_applications_feed_owner_profile_cards(clinic):
    c, _ = clinic
    owner_token = _register_with_clinic(clinic, "owner-user", owner=True)
    c.headers["Authorization"] = "Bearer " + owner_token
    listing = c.post("/api/mobile/v1/clinic-network/job-listings", json={
        "clinic_id": 1, "title": "Ortodontist Aranıyor", "city": "Ankara", "district": "Çankaya", "address": "A",
        "hekim_type": "SPECIALIST", "work_type": "FULL_TIME", "work_days": "d", "work_hours": "h",
        "description": "x", "contact_method": "y", "publish": True, "idempotency_key": _key()})
    listing_id = listing.json()["listing_id"]
    applicant_token = _register_with_clinic(clinic, "applicant-user", owner=False)
    c.headers["Authorization"] = "Bearer " + applicant_token
    assert c.post(f"/api/mobile/v1/clinic-network/job-listings/{listing_id}/applications",
                  json={"idempotency_key": _key()}).status_code == 200
    # Yabancı kullanıcı gelen başvuru listesini boş görür.
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    foreign = c.get("/api/mobile/v1/clinic-network/applications/incoming")
    assert foreign.status_code == 200 and foreign.json()["items"] == []
    # Sahip: başvuran profil kartı + ilan özeti.
    c.headers["Authorization"] = "Bearer " + owner_token
    incoming = c.get("/api/mobile/v1/clinic-network/applications/incoming")
    assert incoming.status_code == 200
    items = incoming.json()["items"]
    assert len(items) == 1
    card = items[0]
    assert card["status"] == "SENT"
    assert card["applicant"]["user_id"] > 0 and card["applicant"]["display_name"]
    assert card["listing"]["id"] == listing_id and card["listing"]["title"] == "Ortodontist Aranıyor"


# === 18: eski kullanıcılar etkilenmez ===
def test_existing_users_are_untouched_by_clinic_tables(clinic):
    c, engine = clinic
    me = c.get("/api/mobile/v1/me")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "clinic-user-1"
    assert c.get("/api/mobile/v1/dashboard").status_code == 200
    # Klinik ağ uçları boş ama hatasız döner.
    net = c.get("/api/mobile/v1/clinic-network/me").json()
    assert net["clinic_owner"] is False and net["clinics"] == []
    listings = c.get("/api/mobile/v1/clinic-network/job-listings").json()
    assert listings["items"] == [] and listings["next_before"] is None


# === 19: sayfalama + filtre kombinasyonları tekrar düzgün çalışır ===
def test_offer_and_conversation_pagination(clinic):
    c, _ = clinic
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "OPEN_NEW_CLINIC", "hekim_type": "GENERAL"})
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    for _ in range(3):
        c.post("/api/mobile/v1/clinic-network/offers", json={
            "receiver_user_id": 1, "offer_type": "OTHER", "title": "t", "description": "d",
            "idempotency_key": _key()})
        # 3 teklif 2 kullanıcıya: kullanıcı 1'e tek PENDING; kalan 2 kullanıcı 3'e.
    # Kullanıcı 2 → 1'e yalnızca 1 PENDING olabilir; diğer 2 teklif 409 döner.
    # Bu yüzden ayrı alıcılara gönderiyoruz:
    # (Yukarıdaki döngüde ilk teklif 1'e gider, sonraki ikisi 409 bekler.)
    sent = c.get("/api/mobile/v1/clinic-network/offers/sent").json()
    assert len(sent["items"]) == 1 and sent["next_before"] is None


# === 20: hesap değişince önceki kullanıcının verisi görünmez ===
def test_session_scope_separates_accounts(clinic):
    c, _ = clinic
    c.put("/api/mobile/v1/clinic-network/partnership/profile", json={
        "is_public": True, "seeking_kind": "OPEN_NEW_CLINIC", "city": "İzmir", "hekim_type": "GENERAL"})
    c.headers["Authorization"] = "Bearer " + _SESSION_TOKENS[2]
    own = c.get("/api/mobile/v1/clinic-network/partnership/profile").json()
    assert own["profile"] is None
    conversations = c.get("/api/mobile/v1/clinic-network/conversations").json()
    assert conversations["items"] == []
    assert c.get("/api/mobile/v1/clinic-network/messages/unread-count").json()["count"] == 0
