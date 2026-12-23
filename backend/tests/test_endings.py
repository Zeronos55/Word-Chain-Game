"""An added -S or -ED never earns the creative bonus, whichever judge is active."""
import pytest

from app import judge, words
from app.brain import OfflineBrain, judge_word


@pytest.mark.parametrize("word,root", [
    ("tables", "table"), ("boxes", "box"), ("studies", "study"), ("wolves", "wolf"), ("cookies", "cookie"),
    ("abandoned", "abandon"), ("stopped", "stop"), ("robed", "robe"), ("studied", "study"), ("caresses", "caress"),
])
def test_added_endings_are_removed(word, root):
    assert words.strip_endings(word) == root


@pytest.mark.parametrize("word", ["glass", "princess", "sacred", "hundred", "seaweed", "species", "news", "always", "shed"])
def test_natural_endings_are_kept(word):
    assert words.strip_endings(word) == word


class RecordingBrain:
    """Stands in for Claude: calls every word creative and remembers what it was asked."""

    name = "claude"

    def __init__(self):
        self.asked = []

    def judge(self, word):
        self.asked.append(word)
        return True, "rare"


def test_claude_is_only_asked_about_the_root():
    brain = RecordingBrain()
    assert judge_word(brain, "zephyrs") == (True, "Judged as ZEPHYR: rare")
    assert judge_word(brain, "glass") == (True, "rare")
    assert brain.asked == ["zephyr", "glass"]


@pytest.mark.parametrize("frequency_backup", [False, True])
def test_ending_never_changes_the_verdict(monkeypatch, frequency_backup):
    if frequency_backup:
        def broken(word):
            raise FileNotFoundError("model missing")
        monkeypatch.setattr(judge, "judge", broken)
    brain = OfflineBrain()
    changed = [w for w in sorted(words.dictionary())[::40] if words.strip_endings(w) != w]
    assert len(changed) > 500
    for w in changed + ["tables", "vibes", "headings", "jazzed", "railroaded"]:
        assert judge_word(brain, w)[0] == judge_word(brain, words.strip_endings(w))[0], w


def test_length_bonus_still_counts_every_letter():
    from app.scoring import score_word
    assert score_word("tables", False, 0)["length_bonus"] == 1  # the brief's step 4 is unchanged
