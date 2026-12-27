"""V90: Instagram tarzı sosyal bildirim toplulaştırması + beğenenler listesi.

Sözleşmeler (kullanıcı isteği: "bir gönderi için binlerce beğeni gelirse hepsi
ayrı ayrı bildirimler yerine ... en son beğenen kişi ve N kişi daha ..."):
1. Aynı gönderiye gelen ARDIŞIK beğeniler ayrı satırlar biriktirmez;
   OKUNMAMIŞ bildirim son beğeneni ve penceredeki kişi sayısını yansıtır
   ("Gönderinizi X beğendi." → "Gönderinizi Y ve N kişi daha beğendi.").
2. Bildirim okunduğunda pencere kapanır; sonraki beğeni YENİ (normal) satır
   açar — eski okunmuş satırın metni değişmez.
3. Gönderiye gelen yorum bildirimleri de aynı şekilde toplanır; N ayrı
   KİŞİ sayısıdır (aynı kişinin ikinci yorumu sayıyı artırmaz).
4. Beğeniden dönüp tekrar beğenme yeni satır DOĞURMAZ (V89 dedup korunur)
   ve beğenenler sayısını şişirmez.
5. GET /posts/{id}/likes beğenenleri herkese açık profil alanlarıyla listeler
   (e-posta/kullanıcı adı yok), en son beğenen üstte; göremediği gönderi için
   404 döner (IDOR koruması).
"""

import uuid

from sqlmodel import Session, select

from app import main
from test_api import env, post

PREFIX = "/api/expert-social"


def _notices(engine, user_id):
    with Session(engine) as s:
        return [
            (n.notice_type, n.title, n.message, n.read_at is None)
            for n in s.exec(
                select(main.AdminNotice)
                .where(
                    main.AdminNotice.user_id == user_id,
                    main.AdminNotice.notice_type.startswith("SOCIAL_"),
                )
                .order_by(main.AdminNotice.created_at.desc(), main.AdminNotice.id.desc())
            ).all()
        ]


def _like_notices(engine, user_id):
    return [row for row in _notices(engine, user_id) if row[0] == "SOCIAL_POST_LIKE"]


def _mark_all_read(engine, user_id):
    # Mobil "okundu" işaretlemesi: read_at + is_read birlikte yazılır.
    with Session(engine) as s:
        for n in s.exec(
            select(main.AdminNotice).where(main.AdminNotice.user_id == user_id)
        ).all():
            n.read_at = main._utcnow_naive()
            n.is_read = True
            s.add(n)
        s.commit()


def test_consecutive_likes_aggregate_into_one_unread_row(env):
    c, engine = env
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]  # sahibi u1

    # u3 ilk beğeniyi yapar → tek satır, tek kişi.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()
    rows = _like_notices(engine, 1)
    assert len(rows) == 1, "ilk beğeni tek bildirim satırı açar"
    assert rows[0][2] == "Gönderinizi Uzm. Dt. Üye 3 beğendi."
    assert rows[0][3] is True, "satır okunmamış kalır"

    # u2 ikinci beğeniyi yapar → YENİ SATIR AÇILMAZ; mevcut satır toplanır.
    c.cookies.set(main.SESSION_COOKIE, "t2")
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()
    rows = _like_notices(engine, 1)
    assert len(rows) == 1, "ardışık beğeniler yeni satır biriktirmez"
    assert rows[0][2] == "Gönderinizi Üye 2 ve 1 kişi daha beğendi."
    assert rows[0][3] is True

    # Beğeniden dönüp geri dönmek de yeni satır doğurmaz; sayı aynı kalır.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": False}).raise_for_status()
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()
    rows = _like_notices(engine, 1)
    assert len(rows) == 1, "yeniden beğeni yeni satır doğurmaz"
    assert rows[0][2] == "Gönderinizi Uzm. Dt. Üye 3 ve 1 kişi daha beğendi."


def test_read_notice_closes_the_window_and_next_like_opens_a_new_row(env):
    c, engine = env
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]

    c.cookies.set(main.SESSION_COOKIE, "t3")
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()
    _mark_all_read(engine, 1)  # kullanıcı bildirimi görür

    c.cookies.set(main.SESSION_COOKIE, "t2")
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()
    rows = _like_notices(engine, 1)
    assert len(rows) == 2, "okunduktan sonraki beğeni yeni satır açar"
    assert rows[0][2] == "Gönderinizi Üye 2 beğendi.", "yeni pencere yalnız yeni beğeniyi sayar"
    assert rows[0][3] is True
    assert rows[1][3] is False, "eski okunmuş satır okunmuş kalır"
    assert rows[1][2] == "Gönderinizi Uzm. Dt. Üye 3 beğendi.", "eski satırın metni değişmez"


def test_comment_notices_aggregate_by_distinct_people(env):
    c, engine = env
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]
    endpoint = f"{PREFIX}/posts/{post_id}/comments"

    c.cookies.set(main.SESSION_COOKIE, "t3")
    c.post(endpoint, json={
        "text": "Bilimsel katkı", "idempotency_key": str(uuid.uuid4()),
    }).raise_for_status()
    rows = [row for row in _notices(engine, 1) if row[0] == "SOCIAL_COMMENT"]
    assert len(rows) == 1
    assert rows[0][2] == "Gönderinize Uzm. Dt. Üye 3 yorum yaptı."

    # Farklı kişi yorum atar → aynı satır "1 kişi daha" olarak güncellenir.
    c.cookies.set(main.SESSION_COOKIE, "t2")
    c.post(endpoint, json={
        "text": "Kaynak için teşekkürler", "idempotency_key": str(uuid.uuid4()),
    }).raise_for_status()
    rows = [row for row in _notices(engine, 1) if row[0] == "SOCIAL_COMMENT"]
    assert len(rows) == 1, "yorum bildirimleri de yeni satır biriktirmez"
    assert rows[0][2] == "Gönderinize Üye 2 ve 1 kişi daha yorum yaptı."

    # AYNI kişinin yeni yorumu kişi sayısını değiştirmez.
    c.post(endpoint, json={
        "text": "Ek not", "idempotency_key": str(uuid.uuid4()),
    }).raise_for_status()
    rows = [row for row in _notices(engine, 1) if row[0] == "SOCIAL_COMMENT"]
    assert len(rows) == 1
    assert rows[0][2] == "Gönderinize Üye 2 ve 1 kişi daha yorum yaptı."

    # Kendi gönderine kendi yorumun bildirim doğurmaz (V89 sözleşmesi korunur).
    c.cookies.set(main.SESSION_COOKIE, "t1")
    before = len(_notices(engine, 1))
    c.post(endpoint, json={
        "text": "Sahibin yanıtı", "idempotency_key": str(uuid.uuid4()),
    }).raise_for_status()
    assert len(_notices(engine, 1)) == before, "kendi yorumu bildirim doğurmaz"


def test_post_likers_endpoint_lists_public_fields_only(env):
    c, engine = env
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]
    for token in ("t3", "t2"):
        c.cookies.set(main.SESSION_COOKIE, token)
        c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()

    c.cookies.set(main.SESSION_COOKIE, "t3")
    data = c.get(f"{PREFIX}/posts/{post_id}/likes").json()
    assert data["like_count"] == 2
    assert len(data["items"]) == 2
    # En son beğenen üstte: u2 (ikinci beğenen) birinci sırada.
    assert data["items"][0]["user_id"] == 2
    assert data["items"][0]["name"] == "Üye 2"
    assert data["items"][0]["is_expert"] is False
    assert data["items"][1]["user_id"] == 3
    assert data["items"][1]["is_expert"] is True
    assert data["items"][1]["name"].startswith("Uzm. Dt.")
    for row in data["items"]:
        assert set(row.keys()) == {
            "user_id", "name", "photo", "is_expert", "specialty", "liked_at"
        }, "payload yalnız herkese açık profil alanlarını taşır"

    # IDOR: göremediği (incelemedeki) gönderiyi beğenilen listesiyle de göremez.
    c.cookies.set(main.SESSION_COOKIE, "t1")
    private = post(c, text="Hasta adı: Ayşe Yılmaz, 0532 123 45 67").json()
    c.cookies.set(main.SESSION_COOKIE, "t2")
    assert (
        c.get(f"{PREFIX}/posts/{private['id']}/likes").status_code == 404
    ), "görünmeyen gönderinin beğenenleri 404 döner"

    # Girişsiz istek kimliği doğrulanmaz.
    c.cookies.clear()
    assert c.get(f"{PREFIX}/posts/{post_id}/likes").status_code == 401
