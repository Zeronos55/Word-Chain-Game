"""The opponent's thinking: compare ideas by the letter they leave the player, then choose."""
import pytest
from fastapi.testclient import TestClient

from app import strategy
from app.brain import OfflineBrain
from app.main import create_app

IDEAS = ["planes", "plenty", "planet"]  # leave S (most answers), Y (fewest) and T (in between)


def test_letters_with_fewer_answers_are_harder():
    assert strategy.answers()["s"][0] > strategy.answers()["t"][0] > strategy.answers()["y"][0] > 0
    assert strategy.difficulty_of("s") == 0 < strategy.difficulty_of("t") < strategy.difficulty_of("y") < 1


@pytest.mark.parametrize("level, word", [("easy", "planes"), ("medium", "plenty"), ("hard", "plenty")])
def test_choice_suits_the_difficulty(level, word):
    chosen, thinking = strategy.choose(IDEAS, level, 0, [])
    assert chosen == word
    assert [c["word"] for c in thinking["considered"]] == IDEAS
    assert word[-1].upper() in thinking["reason"]


def test_does_not_keep_giving_the_same_letter():
    chosen, thinking = strategy.choose(IDEAS, "hard", 0, ["y", "y", "y"])
    assert chosen == "planet" and "already given you Y" in thinking["reason"]


@pytest.mark.parametrize("level, tries_to_stop_it", [("easy", False), ("medium", True), ("hard", True)])
def test_streak_about_to_double_changes_the_plan(level, tries_to_stop_it):
    assert "streak" not in strategy.choose(IDEAS, level, 1, [])[1]["reason"]
    assert ("streak" in strategy.choose(IDEAS, level, 2, [])[1]["reason"]) is tries_to_stop_it


def test_one_idea_or_one_letter_is_not_dressed_up_as_a_choice():
    assert "only word" in strategy.choose(["plenty"], "hard", 0, [])[1]["reason"]
    assert "All my ideas" in strategy.choose(["plenty", "pantry"], "hard", 0, [])[1]["reason"]


def test_hard_plays_a_common_word_only_for_its_letter():
    # INDUSTRY and SAVAGERY both leave Y, so Hard takes the uncommon one. The common word
    # is still right when it leaves a harder letter than the others.
    assert strategy.choose(["industry", "savagery"], "hard", 0, [])[0] == "savagery"
    assert strategy.choose(["savagery", "industry"], "hard", 0, [])[0] == "savagery"
    assert strategy.choose(["industry", "platypus", "elephant"], "hard", 0, [])[0] == "industry"


def test_thinking_is_saved_with_the_ai_word(tmp_path):
    c = TestClient(create_app(str(tmp_path / "t.db"), brain=OfflineBrain()))
    s = c.post("/game/start", json={"username": "ann", "difficulty": "hard"}).json()["session"]
    opening = s["history"][0]
    assert opening["word"] in [i["word"] for i in opening["thinking"]["considered"]]
    assert opening["thinking"]["reason"]
    assert "ai_ideas" not in s
    assert c.get(f"/game/{s['game_id']}/state").json()["session"]["history"][0] == opening
