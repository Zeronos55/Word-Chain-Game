"""Dictionary, word rules and the offline word picker."""
from __future__ import annotations

import random
import re
from functools import lru_cache
from pathlib import Path

from wordfreq import zipf_frequency

DATA = Path(__file__).parent / "data" / "words.txt"
EXTRA = Path(__file__).parent / "data" / "extra_words.txt"  # modern and British words the main list lacks
WORD_RE = re.compile(r"^[a-z]+$")

# Word length and commonness per difficulty (Zipf scale: ~7 = "the", ~1 = very rare)
DIFFICULTY_RULES = {
    "easy": {"min": 4, "max": 6, "zipf_min": 4.0, "zipf_max": 9.0},
    "medium": {"min": 6, "max": 8, "zipf_min": 3.0, "zipf_max": 4.6},
    "hard": {"min": 8, "max": 12, "zipf_min": 1.5, "zipf_max": 3.4},
}

# The creativity cutoff: words rarer than this count as creative. 4.3 is about 20 uses per
# million words, chosen so that the brief's example of a creative word, REMARKABLE (4.29), counts.
# The offline judge applies it directly; the AI judge is given it as a guide.
CREATIVE_ZIPF = 4.3

# Words the AI never plays, even if they are in the dictionary: slurs, profanity, words that read as slurs,
# and sexual or violent words that would be awkward in a game. Matched as prefixes so inflections are covered too.
BLOCKED_PREFIXES = (
    "nigg", "fag", "dyke", "kike", "spic", "chink", "gook", "wetback", "retard", "tranny",
    "fuck", "shit", "cunt", "bitch", "bastard", "whore", "slut", "twat", "wank", "pussy",
    "piss", "asshole", "molest", "nazi", "porn", "jizz", "rapist",
    "sexual", "erotic", "nipple", "titt", "penis", "vagina", "genital", "testic", "scrotum", "clitor", "foreskin",
    "orgas", "masturbat", "ejaculat", "erectil", "semen", "dildo", "fetish", "bondage", "fondl", "horny", "boob",
    "kinki", "nude", "nudit", "hooker", "prostitut", "brothel", "pedophil", "bestial", "incest", "homoerotic",
    "goddam", "genocid", "slave", "enslave",
)
# Exact words only, so cocktail, arsenal, analysis and condominium stay playable.
BLOCKED_WORDS = frozenset({"cock", "cocks", "dick", "dicks", "arse", "arses", "rape", "raped", "rapes", "raping",
                           "anal", "tits", "condom", "condoms", "orgy", "orgies", "lynching", "lynchings"})


def is_blocked(word: str) -> bool:
    return word in BLOCKED_WORDS or word.startswith(BLOCKED_PREFIXES)


# (ending, what to put back) for endings a player can add to a root: -S and -ED in their spellings
ROOT_ENDINGS = [("ies", ("y",)), ("ves", ("f", "fe")), ("es", ("",)), ("s", ("",)),
                ("ied", ("y",)), ("ed", ("", "e"))]
MAX_ROOT_GAP = 1.0  # Zipf: a root may be up to 10 times rarer than the word, which keeps SPECIES and "specie" apart
# One-syllable stems that double their last letter before -ED: rob, stop, plan
SHORT_STEM_RE = re.compile(r"^[^aeiou]*[aeiou][^aeiouwxy]$")
# Words that only look like a root plus an ending, or whose meaning has nothing to do with it
NOT_ENDINGS = frozenset({
    "crooked", "dogged", "incensed", "jaded", "jagged", "learned", "moped", "mores", "naked", "news", "ragged",
    "rugged", "sacred", "shed", "sped", "theses", "wicked", "worsted", "wretched",
})


@lru_cache(maxsize=1)
def dictionary() -> frozenset[str]:
    lines = DATA.read_text().splitlines() + EXTRA.read_text().splitlines()
    return frozenset(w.strip() for w in lines if w.strip() and not w.startswith("#"))


def normalise(word: str) -> str:
    return (word or "").strip().lower()


def is_word(word: str) -> bool:
    return bool(WORD_RE.match(word)) and word in dictionary()


def zipf(word: str) -> float:
    return zipf_frequency(word, "en")


def possible_roots(word: str, endings) -> list[str]:
    """Dictionary words that `word` could be built from by adding one of the endings."""
    if word in NOT_ENDINGS or word.endswith(("ss", "eed")):
        return []
    found = []
    for ending, replacements in endings:
        if not word.endswith(ending):
            continue
        stem = word[: -len(ending)]
        if ending == "es" and not stem.endswith(("s", "x", "z", "ch", "sh", "o")):
            continue  # BOXES comes from box, but RUNES comes from rune, not run
        if ending[0] == "e" and SHORT_STEM_RE.match(stem) and stem + "e" in dictionary():
            replacements = ("e",)  # ROBED comes from robe; rob would double its B
        found += [stem + r for r in replacements if len(stem + r) > 2]
        doubled = len(stem) > 3 and stem[-1] == stem[-2] and stem not in dictionary()
        if doubled and ending in ("es", "ed", "ing", "er", "est"):
            found.append(stem[:-1])  # STOPPED comes from stop
    return [r for r in found if r in dictionary()]


def strip_endings(word: str, endings=ROOT_ENDINGS) -> str:
    """The root of a word with -S or -ED added: TABLES -> table, ABANDONED -> abandon, GLASS -> glass."""
    roots = [r for r in possible_roots(word, endings) if zipf(r) > zipf(word) - MAX_ROOT_GAP]
    return strip_endings(max(roots, key=zipf), endings) if roots else word


def per_million(zipf_score: float) -> float:
    """Zipf score as uses per million words of English."""
    return 10 ** (zipf_score - 3)


def suits(word: str, difficulty: str) -> bool:
    """Is the word as common, or as uncommon, as the difficulty asks for?"""
    rules = DIFFICULTY_RULES[difficulty]
    return rules["zipf_min"] <= zipf(word) <= rules["zipf_max"]


def check_player_word(word: str, last_letter: str, used: list[str]) -> str | None:
    """Return None if the word is playable, else the reason it is not."""
    if not word:
        return "No word entered."
    if not WORD_RE.match(word):
        return "Words may only contain letters A to Z."
    if last_letter and not word.startswith(last_letter):
        return f"'{word}' does not start with '{last_letter.upper()}'."
    if word in used:
        return f"'{word}' has already been used."
    if word not in dictionary():
        return f"'{word}' is not in the dictionary."
    return None


def check_ai_word(word: str, difficulty: str, last_letter: str, used: list[str]) -> str | None:
    """Rules the AI's word must meet. None means compliant."""
    if not is_word(word):
        return f"'{word}' is not a dictionary word"
    if is_blocked(word):
        return f"'{word}' is not allowed"
    rules = DIFFICULTY_RULES[difficulty]
    if not rules["min"] <= len(word) <= rules["max"]:
        return f"'{word}' must be {rules['min']}-{rules['max']} letters long"
    if last_letter and not word.startswith(last_letter):
        return f"'{word}' must start with '{last_letter}'"
    if word in used:
        return f"'{word}' was already used"
    if difficulty == "hard" and word.endswith("s"):
        return f"'{word}' ends in S, which Hard mode forbids"
    return None


@lru_cache(maxsize=3)
def _candidates(difficulty: str) -> dict[str, list[str]]:
    rules = DIFFICULTY_RULES[difficulty]
    by_letter: dict[str, list[tuple[float, str]]] = {}
    for w in dictionary():
        if not rules["min"] <= len(w) <= rules["max"]:
            continue
        if difficulty == "hard" and w.endswith("s"):
            continue
        if is_blocked(w):
            continue
        z = zipf(w)
        if rules["zipf_min"] <= z <= rules["zipf_max"]:
            by_letter.setdefault(w[0], []).append((z, w))
    # most familiar first within the band, so picks feel natural
    return {k: [w for _, w in sorted(v, reverse=True)] for k, v in by_letter.items()}


def offline_pick(difficulty: str, last_letter: str, used: list[str], rng: random.Random | None = None) -> str | None:
    """Pick a compliant word from the dictionary, or None if there is none."""
    rng = rng or random.Random()
    letters = [last_letter] if last_letter else list("abcdefghilmnoprstw")
    pool: list[str] = []
    for letter in letters:
        pool.extend(w for w in _candidates(difficulty).get(letter, [])[:400] if w not in used)
    # avoid handing the player a dead-end letter when possible
    friendly = [w for w in pool if w[-1] not in "xqzj"]
    pool = friendly or pool
    if not pool:
        # widen the commonness band but keep every hard rule
        for w in sorted(dictionary()):
            if (not last_letter or w.startswith(last_letter)) and check_ai_word(w, difficulty, last_letter, used) is None:
                pool.append(w)
                if len(pool) >= 50:
                    break
    return rng.choice(pool) if pool else None


def offline_is_creative(word: str) -> tuple[bool, str]:
    z = zipf(word)
    if z < CREATIVE_ZIPF:
        return True, f"Uncommon word (frequency score {z:.1f})"
    return False, f"Common word (frequency score {z:.1f})"
