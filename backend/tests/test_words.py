import random

import pytest

from app import words


def test_player_word_rules():
    assert words.check_player_word("apple", "a", []) is None
    assert "start with" in words.check_player_word("banana", "a", [])
    assert "already been used" in words.check_player_word("apple", "a", ["apple"])
    assert "dictionary" in words.check_player_word("asdfgh", "a", [])
    assert "letters" in words.check_player_word("a-b", "a", [])
    assert words.check_player_word("", "a", []) == "No word entered."


@pytest.mark.parametrize("difficulty,lo,hi", [("easy", 4, 6), ("medium", 6, 8), ("hard", 8, 12)])
def test_offline_pick_meets_difficulty(difficulty, lo, hi):
    rng = random.Random(1)
    for letter in "abcdefghilmnoprstuw":
        w = words.offline_pick(difficulty, letter, [], rng)
        assert w is not None
        assert words.check_ai_word(w, difficulty, letter, []) is None
        assert lo <= len(w) <= hi


def test_hard_never_ends_in_s():
    rng = random.Random(7)
    used = []
    for _ in range(200):
        w = words.offline_pick("hard", rng.choice("abcdefghilmnoprst"), used, rng)
        assert not w.endswith("s")
        used.append(w)


def test_ai_check_rejects_s_on_hard_only():
    assert "ends in S" in words.check_ai_word("elephants", "hard", "e", [])
    assert words.check_ai_word("elephant", "hard", "e", []) is None


@pytest.mark.parametrize("word,creative", [
    ("zephyr", True), ("homeostasis", True), ("quixotic", True),
    ("remarkable", True),  # the brief's own example
    ("table", False), ("house", False),
    ("entertainment", False), ("international", False),  # long but common: length is scored separately
])
def test_offline_creativity_is_rarity_only(word, creative):
    assert words.offline_is_creative(word)[0] is creative


def test_ai_never_plays_blocked_words():
    assert words.check_ai_word("niggardly", "hard", "n", []) is not None
    for d in ("easy", "medium", "hard"):
        for pool in words._candidates(d).values():
            assert not any(words.is_blocked(w) for w in pool)


def test_modern_and_british_words_are_playable():
    for w in ["internet", "email", "online", "website", "app", "wifi", "selfie", "favourite", "neighbourhood"]:
        assert words.check_player_word(w, w[0], []) is None


def test_names_and_comments_are_not_words():
    assert not any(words.is_word(w) for w in ["london", "google"])
    assert all(words.WORD_RE.match(w) for w in words.dictionary())
