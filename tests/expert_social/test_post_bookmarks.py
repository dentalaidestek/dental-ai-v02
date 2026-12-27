"""V86: Instagram tarzı gönderi kaydetme (bookmark) API sözleşmesi.

- PUT /posts/{id}/save kaydeder/kaldırır; yanıt yalnızca {"saved": bool}.
- Kaydetme beğeniden bağımsızdır: sayaç YOK, bildirim YOK.
- Feed ve gönderi detayı "bookmarked" boolean'ını taşır (yalnızca kaydeden
  kullanıcı için true; başkaları için false).
- GET /posts/saved yalnızca kaydeden kullanıcının listesini döner; kayıt
  sırasına göre yeniden eskiye; "before" imleciyle sayfalanır.
- Kayıt kaldırılınca listeden düşer; satırı başka kullanıcı göremez.
"""

import uuid

from sqlmodel import Session, select

from app import main
from app.expert_social_models import SocialBookmark, SocialLike
from test_api import env, post


def _published(c, n=0):
    """Gönderiyi oluştur ve otomatik moderasyonun PUBLISHED halini bekle.

    n: benzersiz metin üretmek için sayaç — aynı metin kısa süre içinde
    ikinci kez paylaşılırsa sunucu 429 "kısa süre önce paylaştınız"
    verir; her gönderi benzersiz olmalı.
    """
    response = post(c, text=f"Bilimsel bir paylaşım {n} {uuid.uuid4()}")
    assert response.status_code == 200, response.text
    item = response.json()
    # Test ortamında otomatik moderasyon PUBLISHED üretir; değilse
    # sözleşme zaten bozuktur (feed görünürlüğü kaydedilebilirliği koşular).
    assert item["status"] == "PUBLISHED", item
    return item


def test_save_toggle_and_feed_bookmarked_flag(env):
    c, engine = env
    item = _published(c)
    assert "bookmarked" in item, "gönderi yanıtı bookmarked alanını taşımalı"
    assert item["bookmarked"] is False

    on = c.put(f"/api/expert-social/posts/{item['id']}/save", json={"saved": True})
    assert on.status_code == 200, on.text
    assert on.json() == {"saved": True}

    detail = c.get(f"/api/expert-social/posts/{item['id']}").json()
    assert detail["bookmarked"] is True
    # Kaydetme beğeniden bağımsız: like_count değişmez.
    assert detail["like_count"] == 0
    assert detail["liked"] is False

    off = c.put(f"/api/expert-social/posts/{item['id']}/save", json={"saved": False})
    assert off.status_code == 200, off.text
    assert off.json() == {"saved": False}
    assert c.get(f"/api/expert-social/posts/{item['id']}").json()["bookmarked"] is False

    # Idempotent ikinci kaldırma da sessizce başarı döner.
    again = c.put(f"/api/expert-social/posts/{item['id']}/save", json={"saved": False})
    assert again.status_code == 200


def test_bookmark_is_private_and_independent_of_like(env):
    c, engine = env
    item = _published(c)
    # u1 kaydeder ve beğenir; ikisi bağımsız kayıtlardır.
    assert c.put(f"/api/expert-social/posts/{item['id']}/save", json={"saved": True}).status_code == 200
    assert c.put(f"/api/expert-social/posts/{item['id']}/like", json={"liked": True}).status_code == 200
    with Session(engine) as s:
        assert s.exec(select(SocialBookmark)).all().__len__() == 1
        assert s.exec(select(SocialLike)).all().__len__() == 1

    # u3 (başka kullanıcı) kendi görünümünde kaydedilmemiş görür.
    c.cookies.set(main.SESSION_COOKIE, "t3")
    other = c.get(f"/api/expert-social/posts/{item['id']}").json()
    assert other["bookmarked"] is False
    saved_list = c.get("/api/expert-social/posts/saved").json()
    assert saved_list["items"] == [], "başka kullanıcının kaydı görünmez"

    # u3 beğenirse bile u1'in kaydı u3'e ait olmaz.
    assert c.put(f"/api/expert-social/posts/{item['id']}/like", json={"liked": True}).status_code == 200
    assert c.get(f"/api/expert-social/posts/{item['id']}").json()["bookmarked"] is False


def test_saved_posts_list_orders_by_recency_and_pages(env):
    c, engine = env
    first = _published(c, 1)
    second = _published(c, 2)
    for ident in (first["id"], second["id"]):
        assert c.put(f"/api/expert-social/posts/{ident}/save", json={"saved": True}).status_code == 200

    page = c.get("/api/expert-social/posts/saved").json()
    ids = [row["id"] for row in page["items"]]
    assert set(ids) == {first["id"], second["id"]}
    # Kaydedilme zamanına göre yeniden eskiye: en son kaydedilen üstte.
    assert ids == [second["id"], first["id"]]
    assert all(row["bookmarked"] is True for row in page["items"])
    assert page["next_before"] is None

    # Kaldırınca listeden düşer.
    assert c.put(f"/api/expert-social/posts/{second['id']}/save", json={"saved": False}).status_code == 200
    page = c.get("/api/expert-social/posts/saved").json()
    assert [row["id"] for row in page["items"]] == [first["id"]]

    # Silinen gönderi listede görünmez (status DELETED filtresi).
    assert c.delete(f"/api/expert-social/posts/{first['id']}").status_code == 200
    page = c.get("/api/expert-social/posts/saved").json()
    assert page["items"] == []
