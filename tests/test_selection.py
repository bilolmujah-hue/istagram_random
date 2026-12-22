from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from app.errors import AppError
from app.services.selection import Entry, Filters, apply_filters, count_people, mentions, one_per_person, pick, top_liked

T = datetime(2026, 1, 1, tzinfo=UTC)


def e(i, user, text="salom", likes=0, minute=0):
    return Entry(str(i), user, text, likes, T + timedelta(minutes=minute))


def users(entries):
    return [x.username for x in entries]


def test_filters():
    data = [e(1, "ali", "Zo‘r video"), e(2, "vali", "ZO'R @a.b @c", 5), e(3, "egasi", "zoʻr", 9), e(4, "hasan", "yo'q")]
    assert users(apply_filters(data, Filters(keywords=["zo'r"]))) == ["ali", "vali", "egasi"]
    assert users(apply_filters(data, Filters(keywords=["yo‘q", "video"]))) == ["ali", "hasan"]
    assert users(apply_filters(data, Filters(min_mentions=2))) == ["vali"]
    assert users(apply_filters(data, Filters(min_likes=5))) == ["vali", "egasi"]
    assert users(apply_filters(data, Filters(exclude_owner=True, owner_username="@Egasi"))) == ["ali", "vali", "hasan"]
    assert users(apply_filters(data, Filters(exclude_usernames=["@ALI", "https://instagram.com/vali/"]))) == [
        "egasi", "hasan"]


def test_owner_must_be_given():
    with pytest.raises(AppError) as err:
        apply_filters([e(1, "a")], Filters(exclude_owner=True))
    assert err.value.code == "bad_request"


def test_mentions_are_distinct_people_and_not_self_or_email():
    assert mentions(e(1, "ali", "@vali @VALI @ali @hasan. mail@test.uz")) == {"vali", "hasan"}


def test_one_person_one_chance():
    data = [e(i, "spam") for i in range(99)] + [e(100, "halol")]
    wins = Counter(pick(data, Filters()).winners[0].username for _ in range(2000))
    assert 850 < wins["halol"] < 1150  # 50/50, 100 dan 1 emas
    wins = Counter(pick(data, Filters(**{"unique_people": False})).winners[0].username for _ in range(2000))
    assert wins["halol"] > 850  # eski sozlama ham adolatni o'chira olmaydi


def test_same_owner_id_is_one_person():
    data = [Entry(str(i), f"nom{i}", "x", i, T, owner_id="7") for i in range(50)] + [Entry("z", "halol", "x", 0, T, owner_id="8")]
    assert count_people(data) == 2 and pick(data, Filters()).participants == 2
    assert pick(data, Filters(), {"7"}).winners[0].username == "halol"
    assert [e.username for e in one_per_person(data, "likes")] == ["nom49", "halol"]


def test_nobody_wins_twice():
    data = [e(i, f"u{i % 8}") for i in range(80)]
    for _ in range(100):
        out = pick(data, Filters(winners=5, reserves=3))
        assert len(out.winners) == 5 and len(out.reserves) == 3
        assert len(set(users(out.winners + out.reserves))) == 8
        assert out.participants == 8 and out.eligible_comments == 80


def test_again_never_repeats_until_exhausted():
    data, seen = [e(i, f"u{i}") for i in range(5)], set()
    for _ in range(5):
        name = pick(data, Filters(), seen).winners[0].username
        assert name not in seen
        seen.add(name)
    with pytest.raises(AppError) as err:
        pick(data, Filters(), seen)
    assert err.value.code == "all_drawn"


def test_clear_errors():
    with pytest.raises(AppError) as err:
        pick([e(1, "a")], Filters(winners=2))
    assert err.value.code == "too_many_winners" and "1 ta" in err.value.message
    with pytest.raises(AppError) as err:
        pick([e(1, "a")], Filters(min_likes=3))
    assert err.value.code == "no_participants"


def test_top_tie_goes_to_earlier():
    data = [e(1, "kech", likes=9, minute=5), e(2, "oldin", likes=9, minute=1), e(3, "kam", likes=2)]
    ranked, tie = top_liked(data)
    assert users(ranked) == ["oldin", "kech", "kam"] and tie
    assert top_liked(data[1:])[1] is False
    assert len(top_liked([e(i, f"u{i}", likes=i) for i in range(30)])[0]) == 10
    ranked, tie = top_liked([e(i, "x", likes=9) for i in range(30)])  # bitta odam top'ni to'ldirmaydi
    assert len(ranked) == 1 and not tie


def test_zero_likes():
    data = [e(1, "a", likes=0), e(2, "b", likes=1), e(3, "a", likes=0)]
    zero = apply_filters(data, Filters(max_likes=0))
    assert users(zero) == ["a", "a"] and count_people(zero) == 1
