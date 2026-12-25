"""V87: Sabit gönderi yerleşim sözleşmesi.

Kullanıcı SS'leri: sabit gönderi Dental Akış'ta 1. sırada duruyor ve
Kaydedilenler'de de görünüyor. Beklenen davranış (Instagram/LinkedIn
paritesi): sabit gönderi yalnızca UZMAN PROFİLİNDE görünür ve orada HER
ZAMAN ilk sıradadır; ana akış (discover/following) yalnızca normal
gönderileri listeler.
"""

import uuid

from sqlmodel import Session, select

from app import main
from app.expert_social_models import SocialPost
from test_api import env, post


def _create(c, text):
    response = post(c, text=f"{text} {uuid.uuid4().hex}")
    assert response.status_code == 200, response.text
    item = response.json()
    assert item["status"] == "PUBLISHED", item
    return item


def test_pinned_post_excluded_from_discover_feed_but_first_on_profile(env):
    c, engine = env
    normal = _create(c, "Normal paylaşım")
    to_pin = _create(c, "Sabitlenecek paylaşım")
    latest = _create(c, "En son paylaşım")

    pin = c.patch(
        f"/api/expert-social/posts/{to_pin['id']}",
        json={"version": to_pin["version"], "pinned": True},
    )
    assert pin.status_code == 200, pin.text
    assert pin.json()["pinned"] is True

    # Ana akış (discover): sabit gönderi ÇIKMAZ; normal gönderiler kalır.
    discover = c.get("/api/expert-social/feed/discover").json()
    discover_ids = [row["id"] for row in discover["items"]]
    assert to_pin["id"] not in discover_ids, (
        "sabit gönderi Dental Akış ana akışında görünmemeli"
    )
    assert {normal["id"], latest["id"]} <= set(discover_ids)

    # Uzman profili: sabit gönderi HER ZAMAN 1. sıradadır — kendisinden
    # SONRA oluşturulan gönderiler (id yönünden büyük) olsa bile.
    profile = c.get("/api/expert-social/experts/1/posts").json()
    profile_ids = [row["id"] for row in profile["items"]]
    assert profile_ids[0] == to_pin["id"], (
        f"profilde sabit gönderi ilk sırada olmalı, gelen sıra: {profile_ids}"
    )
    assert profile_ids[1:] == sorted(
        profile_ids[1:], reverse=True
    ), "kalan gönderiler yeniden eskiye sıralanmalı"
    assert profile["items"][0]["pinned"] is True

    # Following akışı da aynı sözleşmeye tabidir (pinned yalnız profilde).
    with Session(engine) as s:
        # u1, u3'ü takip etsin.
        from app.expert_social_models import SocialFollow

        s.add(SocialFollow(follower_id=1, expert_id=3))
        s.commit()

    # u3 kendi gönderisini oluşturur ve sabitler (u3 kendi yazarıdır).
    c.cookies.set(main.SESSION_COOKIE, "t3")
    u3_item = _create(c, "u3 paylasimi")
    pin3 = c.patch(
        f"/api/expert-social/posts/{u3_item['id']}",
        json={"version": u3_item["version"], "pinned": True},
    )
    assert pin3.status_code == 200, pin3.text
    c.cookies.set(main.SESSION_COOKIE, "t1")

    following = c.get("/api/expert-social/feed/following").json()
    following_ids = [row["id"] for row in following["items"]]
    assert u3_item["id"] not in following_ids, (
        "sabit gönderi following akışında da görünmemeli"
    )


def test_profile_pinned_survives_pagination(env):
    c, engine = env
    # Sabit + sayfalama: 2. sayfada bile pinned tekrar gelmez; pinned
    # yalnızca ilk sayfanın başında bir kez görünür.
    pinned = _create(c, "Sabit sayfalama")
    assert (
        c.patch(
            f"/api/expert-social/posts/{pinned['id']}",
            json={"version": pinned["version"], "pinned": True},
        ).status_code
        == 200
    )
    others = [_create(c, "Sayfa gonderisi") for _ in range(3)]

    page1 = c.get("/api/expert-social/experts/1/posts").json()
    assert [row["id"] for row in page1["items"]][0] == pinned["id"]
    assert sum(1 for row in page1["items"] if row["pinned"]) == 1

    with Session(engine) as s:
        rows = s.exec(select(SocialPost).order_by(SocialPost.id)).all()
        assert len([row for row in rows if row.pinned]) == 1
