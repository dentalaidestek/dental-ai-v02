"""V80: yanıt hedefi TikTok paritesi + sosyal etkileşim bildirimleri.

Sözleşmeler:
1. Bir yoruma verilen yanıt DOĞRUDAN yanıtlanan kişiyi "reply_target_name"
   olarak döner (kök sahibini değil, TikTok'taki gibi).
2. Yanıta yanıt: parent_id yine KÖKÜ işaret eder (tek seviye depolama)
   ama reply_target_name yanıtlanan YANITIN sahibini gösterir.
3. Gönderiye yorum gelince gönderi sahibine, yoruma yanıt gelince
   yanıtlanan yorumun sahibine, beğenide içerik sahibine bildirim gider;
   kendi içeriğine kendi etkileşimi bildirim ÜRETMEZ.
"""

import uuid

from sqlmodel import Session, select

from app import main
from test_api import env, post

PREFIX = "/api/expert-social"


def _notice_rows(engine, user_id):
    with Session(engine) as s:
        return [
            (n.notice_type, n.title)
            for n in s.exec(
                select(main.AdminNotice).where(
                    main.AdminNotice.user_id == user_id,
                    main.AdminNotice.notice_type.startswith("SOCIAL_"),
                )
            ).all()
        ]


def test_reply_target_name_points_to_the_directly_replied_person(env):
    c, engine = env
    # u1 doğrulanmış uzmandır (test_api env'i u1'e APPROVED/VERIFIED profil
    # verir) → gönderi yazar. u3 de doğrulanmıştır: unvanlı görünen adı
    # "Uzm. Dt. Üye 3" tarzıdır; u2 sıradan üyedir (profilsiz).
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]
    endpoint = f"{PREFIX}/posts/{post_id}/comments"

    # u3 kök yorum yazar.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    root = c.post(endpoint, json={
        "text": "Kök yorum", "idempotency_key": str(uuid.uuid4()),
    }).json()

    # u1 köke yanıt verir → reply_target_name = kökün sahibi (u3).
    c.cookies.set(main.SESSION_COOKIE, "t1")
    reply = c.post(endpoint, json={
        "text": "Köke yanıt", "parent_id": root["id"],
        "idempotency_key": str(uuid.uuid4()),
    }).json()
    assert reply["parent_id"] == root["id"]
    assert reply["reply_target_name"] == "Uzm. Dt. Üye 3"

    # u3 u1'in YANITINA yanıt verir → parent_id KÖKÜ işaret eder ama
    # reply_target_name = doğrudan yanıtlanan kişi = u1.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    deep = c.post(endpoint, json={
        "text": "Yanıta yanıt", "parent_id": reply["id"],
        "idempotency_key": str(uuid.uuid4()),
    }).json()
    assert deep["parent_id"] == root["id"], "depolama tek seviye kalır (kök)"
    assert deep["reply_target_name"] == "Uzm. Dt. Üye 1", "hedef doğrudan yanıtlanan kişidir"

    # Liste görünümü de aynı ismi döner.
    items = c.get(f"{PREFIX}/posts/{post_id}/comments", params={
        "parent_id": root["id"],
    }).json()["items"]
    by_id = {i["id"]: i for i in items}
    assert by_id[reply["id"]]["reply_target_name"] == "Uzm. Dt. Üye 3"
    assert by_id[deep["id"]]["reply_target_name"] == "Uzm. Dt. Üye 1"


def test_comment_and_reply_notify_the_right_owners(env):
    c, engine = env
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]  # sahibi u1
    endpoint = f"{PREFIX}/posts/{post_id}/comments"

    # u3 gönderiye kök yorum atar → u1'e SOCIAL_COMMENT bildirimi.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    root = c.post(endpoint, json={
        "text": "Bilimsel katkı", "idempotency_key": str(uuid.uuid4()),
    }).json()
    notices_u1 = _notice_rows(engine, 1)
    assert ("SOCIAL_COMMENT", "Gönderinize yeni bir yorum geldi") in notices_u1

    # u3 kendi yorumuna kendi yanıtı bildirim DOĞURMAZ (self-suppression).
    c.post(endpoint, json={
        "text": "Kendine yanıt", "parent_id": root["id"],
        "idempotency_key": str(uuid.uuid4()),
    })
    assert len(_notice_rows(engine, 3)) == 0, "kendi yorumuna kendi yanıtı bildirim doğurmaz"

    # u1, u3'ün kök yorumuna yanıt verir → u3'e SOCIAL_COMMENT_REPLY.
    c.cookies.set(main.SESSION_COOKIE, "t1")
    c.post(endpoint, json={
        "text": "Yanıtınız için teşekkürler", "parent_id": root["id"],
        "idempotency_key": str(uuid.uuid4()),
    })
    notices_u3 = _notice_rows(engine, 3)
    assert ("SOCIAL_COMMENT_REPLY", "Yorumunuza yeni bir yanıt geldi") in notices_u3


def test_likes_notify_owner_once_and_never_on_unlike(env):
    c, engine = env
    c.cookies.set(main.SESSION_COOKIE, "t1")
    post_id = post(c).json()["id"]  # sahibi u1

    # u3 gönderiyi beğenir → u1'e SOCIAL_POST_LIKE.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True}).raise_for_status()
    assert ("SOCIAL_POST_LIKE", "Gönderiniz beğenildi") in _notice_rows(engine, 1)
    before = len(_notice_rows(engine, 1))

    # Beğeniden dönmek VE tekrar beğenmek yeni bildirim DOĞURMAZ (dedup).
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": False})
    c.put(f"{PREFIX}/posts/{post_id}/like", json={"liked": True})
    assert len(_notice_rows(engine, 1)) == before, "beğeni bildirimi bir kez doğar"

    # Yorum beğenisi de yorum sahibine gider.
    c.cookies.set(main.SESSION_COOKIE, "t1")
    root = c.post(f"{PREFIX}/posts/{post_id}/comments", json={
        "text": "Beğenilecek kök", "idempotency_key": str(uuid.uuid4()),
    }).json()
    c.cookies.set(main.SESSION_COOKIE, "t3")
    c.put(f"{PREFIX}/comments/{root['id']}/like", json={"liked": True})
    assert ("SOCIAL_COMMENT_LIKE", "Yorumunuz beğenildi") in _notice_rows(engine, 1)

    # u1 kendi gönderisini beğenir → u1'e bildirim DOĞMAZ (self).
    # (post() yardımcısı sabit metinle 2dk içi tekrarına 429 verdiğinden
    # ikinci gönderi farklı metinle atılır.)
    c.cookies.set(main.SESSION_COOKIE, "t1")
    own = post(c, text="Kendi beğenisi denetimi").json()["id"]
    before_u1 = len(_notice_rows(engine, 1))
    c.put(f"{PREFIX}/posts/{own}/like", json={"liked": True})
    assert len(_notice_rows(engine, 1)) == before_u1, "kendi beğenisi bildirim doğurmaz"
