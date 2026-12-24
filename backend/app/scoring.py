"""Round scoring, applied in the exact order of the brief (section 2)."""
from __future__ import annotations

from typing_extensions import TypedDict

BASE_SCORE = 10
CREATIVITY_BONUS = 5
CASCADE_MULTIPLIER = 2
CASCADE_THRESHOLD = 3
LENGTH_FREE_LETTERS = 5


class ScoreBreakdown(TypedDict):
    base: int
    creativity: int
    subtotal: int
    cascade_applied: bool
    multiplier: int
    after_cascade: int
    length_bonus: int
    round_score: int
    streak: int


def next_streak(previous_streak: int, creative: bool) -> int:
    """Consecutive creative words, including this one. A non-creative word resets it."""
    return previous_streak + 1 if creative else 0


def score_word(word: str, creative: bool, previous_streak: int) -> ScoreBreakdown:
    streak = next_streak(previous_streak, creative)
    base = BASE_SCORE                                       # step 1
    creativity = CREATIVITY_BONUS if creative else 0        # step 2
    subtotal = base + creativity
    cascade = streak >= CASCADE_THRESHOLD                   # step 3: on steps 1+2 only
    multiplier = CASCADE_MULTIPLIER if cascade else 1
    after_cascade = subtotal * multiplier
    length_bonus = max(0, len(word) - LENGTH_FREE_LETTERS)  # step 4: after the cascade
    return ScoreBreakdown(
        base=base,
        creativity=creativity,
        subtotal=subtotal,
        cascade_applied=cascade,
        multiplier=multiplier,
        after_cascade=after_cascade,
        length_bonus=length_bonus,
        round_score=after_cascade + length_bonus,
        streak=streak,
    )
