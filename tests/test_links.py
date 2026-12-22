import pytest

from app.errors import AppError
from app.links import parse_link

C = "DUrk3XbjO-4"


@pytest.mark.parametrize("url,clean,owner", [
    (f"https://www.instagram.com/p/{C}/", f"https://www.instagram.com/p/{C}/", None),
    (f"https://www.instagram.com/reel/{C}/?igsh=MWx0&utm_source=x", f"https://www.instagram.com/reel/{C}/", None),
    (f"instagram.com/reels/{C}", f"https://www.instagram.com/reel/{C}/", None),
    (f"http://m.instagram.com/tv/{C}/#x", f"https://www.instagram.com/tv/{C}/", None),
    (f"https://instagram.com/Some.User_1/p/{C}/", f"https://www.instagram.com/p/{C}/", "some.user_1"),
    (f"https://www.instagram.com/shop/reel/{C}/?a=1", f"https://www.instagram.com/reel/{C}/", "shop"),
    (f"Mana ko'r: https://www.instagram.com/p/{C}/?igsh=1 zo'r", f"https://www.instagram.com/p/{C}/", None),
    (f"  HTTPS://WWW.INSTAGRAM.COM/p/{C}  ", f"https://www.instagram.com/p/{C}/", None),
])
def test_valid(url, clean, owner):
    link = parse_link(url)
    assert (link.shortcode, link.url, link.owner) == (C, clean, owner)


@pytest.mark.parametrize("url,code", [
    ("", "bad_link"), ("salom", "bad_link"), ("https://instagram.com/", "bad_link"),
    ("https://youtube.com/watch?v=1", "bad_link"), (f"https://notinstagram.com/p/{C}/", "bad_link"),
    (f"https://evil.com/instagram.com/p/{C}/", "bad_link"), (f"https://instagram.com.evil.com/p/{C}/", "bad_link"),
    (f"https://instagram.com@evil.com/p/{C}/", "bad_link"), (f"https://x@instagram.com/p/{C}/", "bad_link"),
    (f"https://evil.instagram.com/p/{C}/", "bad_link"),
    ("https://instagram.com/p/", "bad_link"), ("https://instagram.com/reels/audio/123456/", "bad_link"),
    ("https://instagram.com/explore/tags/uz/", "bad_link"),
    ("https://www.instagram.com/cristiano/", "profile_link"), ("instagram.com/cristiano?igsh=1", "profile_link"),
    ("https://www.instagram.com/stories/cristiano/123/", "story_link"),
    ("https://www.instagram.com/s/aGlnaGxpZ2h0/", "story_link"),
    ("https://www.instagram.com/share/reel/ABCDEF/", "share_link"),
])
def test_invalid(url, code):
    with pytest.raises(AppError) as e:
        parse_link(url)
    assert e.value.code == code
