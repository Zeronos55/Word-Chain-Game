from app.scoring import score_word


def test_remarkable_example_from_brief():
    # 10 letters, creative, 3rd consecutive creative word -> 35
    b = score_word("remarkable", creative=True, previous_streak=2)
    assert (b["base"], b["creativity"], b["subtotal"]) == (10, 5, 15)
    assert b["cascade_applied"] and b["after_cascade"] == 30
    assert b["length_bonus"] == 5
    assert b["round_score"] == 35
    assert b["streak"] == 3


def test_plain_short_word():
    b = score_word("cat", creative=False, previous_streak=0)
    assert b["round_score"] == 10 and b["length_bonus"] == 0 and b["streak"] == 0


def test_creative_without_cascade():
    b = score_word("zephyr", creative=True, previous_streak=1)  # 2nd in a row
    assert not b["cascade_applied"]
    assert b["round_score"] == 15 + 1


def test_cascade_continues_past_third():
    b = score_word("quixotic", creative=True, previous_streak=5)
    assert b["cascade_applied"] and b["round_score"] == 30 + 3 and b["streak"] == 6


def test_length_bonus_not_doubled():
    b = score_word("abcdefghijkl", creative=True, previous_streak=2)
    assert b["round_score"] == 30 + 7  # 7 extra letters added after x2


def test_non_creative_breaks_streak():
    b = score_word("table", creative=False, previous_streak=4)
    assert b["streak"] == 0 and not b["cascade_applied"] and b["round_score"] == 10


def test_exactly_five_letters_has_no_length_bonus():
    assert score_word("apple", False, 0)["length_bonus"] == 0
    assert score_word("apples", False, 0)["length_bonus"] == 1
