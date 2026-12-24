"""The trained opponent: it spells its own words, and the game's checks catch its mistakes."""
import numpy as np
import pytest

import train_opponent
from app import brain as brain_mod
from app import speller, words
from app.brain import OfflineBrain, find_words

LEVELS = ["easy", "medium", "hard"]


@pytest.mark.parametrize("difficulty", LEVELS)
def test_most_words_are_playable_first_time(difficulty):
    rng = np.random.default_rng(3)
    made = [(letter, speller.spell(difficulty, letter, rng)) for letter in "abcdefghilmnoprstw" for _ in range(15)]
    assert all(w.startswith(letter) for letter, w in made)
    good = {w for letter, w in made if words.check_ai_word(w, difficulty, letter, []) is None}
    assert len(good) > 0.7 * len(made)  # mostly real words, and mostly different ones


@pytest.mark.parametrize("difficulty", LEVELS)
def test_played_words_always_follow_the_rules(difficulty):
    used = []
    for letter in ["", *"abcdefghijklmnopqrstuvwyz"] * 4:
        ideas, _ = find_words(OfflineBrain(), difficulty, letter, used, wanted=6)
        assert ideas and len(set(ideas)) == len(ideas)
        assert all(words.check_ai_word(w, difficulty, letter, used) is None for w in ideas)
        used.append(ideas[0])


def test_misspelling_is_rejected_and_retried(monkeypatch):
    made = iter(["naster", "elephants", "elephant"])
    monkeypatch.setattr(speller, "spell", lambda *a: next(made))
    assert find_words(OfflineBrain(), "hard", "e", []) == (["elephant"], 3)


@pytest.mark.parametrize("broken", ["always misspells", "model file missing"])
def test_dictionary_steps_in_when_the_model_cannot_answer(monkeypatch, broken):
    def spell(*a):
        if broken == "model file missing":
            raise FileNotFoundError(speller.MODEL)
        return "qqqq"
    monkeypatch.setattr(speller, "spell", spell)
    (word,), _ = find_words(OfflineBrain(), "medium", "t", [], wanted=6)
    assert words.check_ai_word(word, "medium", "t", []) is None


def test_no_key_means_the_trained_models_play(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "WORDCHAIN_OFFLINE"):
        monkeypatch.delenv(name, raising=False)
    assert isinstance(brain_mod.make_brain(), OfflineBrain)


def test_training_learns_to_spell():
    X, y = train_opponent.as_steps({"easy": ["apple", "bread"], "medium": [], "hard": []})
    assert len(X) == 12  # five letters and an ending, twice
    model = train_opponent.train(X, y, passes=60)
    rng = np.random.default_rng(0)
    assert {speller.spell("easy", c, rng, model) for c in "ab"} == {"apple", "bread"}


def test_training_words_are_suitable():
    for level, group in train_opponent.example_words().items():
        assert len(group) > 2000
        assert all(words.check_ai_word(w, level, "", []) is None for w in group)


def test_awkward_words_are_blocked_but_lookalikes_are_not():
    assert all(words.is_blocked(w) for w in ["nipples", "erotica", "genocide", "slavery", "condom"])
    assert not any(words.is_blocked(w) for w in ["analysis", "condominium", "button", "canal", "title"])
