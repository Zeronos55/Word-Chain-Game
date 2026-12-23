import csv

import numpy as np
import pytest

import train_judge
from app import judge, words
from app.brain import OfflineBrain, judge_word


@pytest.mark.parametrize("word,creative", [
    ("remarkable", True),  # the brief's own example
    ("zephyr", True), ("homeostasis", True), ("quixotic", True),
    ("table", False), ("house", False),
    ("salad", False), ("tables", False),  # below the frequency cutoff, but everyday words
    ("entertainment", False), ("international", False),  # long but common
])
def test_trained_judge(word, creative):
    verdict, reason = judge.judge(word)
    assert verdict is creative
    assert "trained judge" in reason


def test_word_with_no_meaning_on_file_still_gets_a_verdict():
    index, _ = judge._vectors()
    word = next(w for w in sorted(words.dictionary()) if w not in index)
    assert judge.judge(word)[0] is True


def test_judge_beats_frequency_rule_on_unseen_words():
    rows = train_judge.load_labels()
    _, result = train_judge.evaluate(rows, *train_judge.as_arrays(rows))
    assert result["test_words"] >= 100
    assert result["judge_correct"] > result["frequency_rule_correct"]


def test_saved_model_matches_the_labels():
    """Fails if the labels were edited without running train_judge.py again."""
    rows = train_judge.load_labels()
    fresh, _ = train_judge.evaluate(rows, *train_judge.as_arrays(rows))
    assert np.allclose(fresh["weights"], judge.load_model()["weights"], atol=1e-6)


@pytest.mark.parametrize("family", [
    ("table", "tables"), ("snail", "snails"), ("walk", "walks", "walked", "walking"), ("study", "studies", "studied"),
    ("abandon", "abandoned", "abandoning"), ("run", "running"), ("navigate", "navigated", "navigating"),
])
def test_forms_of_one_word_get_the_same_verdict(family):
    assert len({judge.judge(w) for w in family}) == 1


def test_lookalikes_are_not_treated_as_forms():
    assert [judge.base_form(w) for w in ("shed", "king", "glass")] == ["shed", "king", "glass"]


def test_bad_label_is_reported(tmp_path, monkeypatch):
    bad = tmp_path / "labels.csv"
    with bad.open("w", newline="") as f:
        csv.writer(f).writerows([["word", "creative", "labelled_by", "set"], ["apple", "maybe", "me", "train"]])
    monkeypatch.setattr(judge, "LABELS", bad)
    with pytest.raises(SystemExit, match="must be yes or no"):
        train_judge.load_labels()


def test_fallback_order(monkeypatch):
    class BrokenClaude:
        name = "claude"

        def judge(self, word):
            raise RuntimeError("no internet")

    assert "trained judge" in judge_word(BrokenClaude(), "salad")[1]

    def broken(word):
        raise FileNotFoundError("model missing")

    monkeypatch.setattr(judge, "judge", broken)
    for brain in (BrokenClaude(), OfflineBrain()):
        assert "frequency score" in judge_word(brain, "zephyr")[1]
