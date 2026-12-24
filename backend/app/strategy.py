"""How the AI opponent thinks before it plays.

It has several possible words. For each one it looks one move ahead: which letter would the player get, and
how many familiar words could they answer with? Then it picks one to suit the difficulty and says why.

- Easy plays kindly and leaves the player plenty of answers.
- Medium pushes a little.
- Hard looks for the letters with the fewest answers.
- Medium and Hard also try to stop a creative streak before it earns, or keeps earning, the x2.
- Between words that leave the same letter, it plays one as common (or uncommon) as the difficulty asks for. So Hard
  only plays a common word when that word leaves the player a harder letter.
"""
from __future__ import annotations

from functools import lru_cache
from math import log

from . import judge, words

FAMILIAR_ZIPF = 3.0  # words a player is likely to know (used at least once per million words)
PRESSURE = {"easy": -1.0, "medium": 0.4, "hard": 1.0}  # above 0 makes it harder for the player, below 0 easier
STREAK_AT_RISK = 2   # one more creative word and the player scores x2
REPEAT_COST = 0.15   # for each time the player was already given this letter, so games stay varied


@lru_cache(maxsize=1)
def answers() -> dict[str, tuple[int, int]]:
    """For each letter: how many familiar words start with it, and how many of those are creative.

    Forms with an added -S or -ED are not counted separately.
    """
    counts = {letter: [0, 0] for letter in "abcdefghijklmnopqrstuvwxyz"}
    for w in words.dictionary():
        if len(w) >= 3 and words.zipf(w) >= FAMILIAR_ZIPF and words.strip_endings(w) == w:
            try:
                creative = judge.judge(w)[0]
            except Exception:  # the judge's files are missing: use the same backup as the game
                creative = words.offline_is_creative(w)[0]
            counts[w[0]][0] += 1
            counts[w[0]][1] += creative
    return {letter: (n, c) for letter, (n, c) in counts.items()}


def difficulty_of(letter: str, creative_only: bool = False) -> float:
    """0 for the letter with the most answers, rising towards 1 as answers run out."""
    column = int(creative_only)
    most = max(a[column] for a in answers().values())
    return 1 - log(answers()[letter][column] + 1) / log(most + 1)


def choose(ideas: list[str], level: str, streak: int, given: list[str]) -> tuple[str, dict]:
    """Pick one of the ideas. `given` is every letter the player has already had to start from.

    Returns the word and the thinking behind it: every idea considered, and the reason for the choice.
    """
    breaking = streak >= STREAK_AT_RISK and PRESSURE[level] > 0

    def value(word: str, count_repeats: bool = True) -> float:
        letter = word[-1]
        v = PRESSURE[level] * difficulty_of(letter)
        if breaking:
            v += difficulty_of(letter, creative_only=True)
        return v - REPEAT_COST * given.count(letter) * count_repeats

    best = max(ideas, key=lambda w: (value(w), words.suits(w, level)))
    first_choice = max(ideas, key=lambda w: value(w, count_repeats=False))
    letter, total = best[-1].upper(), answers()[best[-1]][0]
    if len(ideas) == 1:
        reason = "It was the only word I came up with."
    elif len({w[-1] for w in ideas}) == 1:
        reason = f"All my ideas ended in {letter}, so any of them would do."
    elif first_choice[-1] != best[-1]:
        reason = f"I had already given you {first_choice[-1].upper()}, so I chose {letter} for a change."
    elif breaking:
        # Players are not told how creativity is judged, so the reason does not go into it.
        reason = f"You had {streak} creative words in a row, so I chose {letter} to try to stop the streak."
    elif PRESSURE[level] < 0:
        reason = f"{letter} gives you the most to work with: about {total:,} familiar words start with it."
    else:
        reason = f"{letter} is the hardest letter I could give you: about {total:,} familiar words start with it."
    considered = [{"word": w, "answers": answers()[w[-1]][0]} for w in ideas]
    return best, {"considered": considered, "reason": reason}
