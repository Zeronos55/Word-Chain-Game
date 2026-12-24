"""The AI's judgement: two models trained for this game, or Claude when a key is set.

Neither is trusted for rules: every word they propose is checked in code
(app.words.check_ai_word) before it is played.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Protocol

from . import judge as trained_judge
from . import speller, strategy, words

log = logging.getLogger(__name__)

MAX_AI_RETRIES = 5

STYLE = {
    "easy": "a common everyday English word",
    "medium": "an interesting but well-known English word",
    "hard": "an uncommon English word that must NOT end in the letter S",
}


class Brain(Protocol):
    name: str
    ideas: int  # how many words to come up with before choosing one

    def judge(self, word: str) -> tuple[bool, str]: ...

    def propose(self, difficulty: str, last_letter: str, used: list[str], feedback: str | None) -> str | None: ...


class OfflineBrain:
    """The game's own trained models: one makes the AI's words, the other judges creativity. No key or internet."""

    name = "offline"
    ideas = 6  # its words take about a millisecond each, so it can afford to compare several

    def __init__(self) -> None:
        strategy.answers()  # counting them takes about 2 seconds, so do it before the first game

    def judge(self, word: str) -> tuple[bool, str]:
        return trained_judge.judge(word)

    def propose(self, difficulty, last_letter, used, feedback=None):
        return speller.spell(difficulty, last_letter)


class ClaudeBrain:
    """Uses the official Anthropic SDK. Model is configurable via ANTHROPIC_MODEL."""

    name = "claude"
    ideas = 1  # each word is a paid API call

    def __init__(self, client=None) -> None:
        import anthropic

        self.client = client or anthropic.Anthropic()
        self.model = os.getenv("ANTHROPIC_MODEL", "claude-opus-5-5")
        self.effort = os.getenv("ANTHROPIC_EFFORT", "low")

    def _ask_json(self, prompt: str, schema: dict) -> dict:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=2000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            messages=[{"role": "user", "content": prompt}],
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("model declined")
        text = next(b.text for b in response.content if b.type == "text")
        return json.loads(text)

    def judge(self, word: str) -> tuple[bool, str]:
        z = words.zipf(word)
        frequency = f"about {words.per_million(z):.3g} times per million words" if z else "too rarely to measure"
        data = self._ask_json(
            f"In a word chain game, a player played the English word '{word}'. "
            "Is it uncommon or rare (creative) rather than an everyday word? "
            f"Evidence: it appears {frequency} of English text. As a guide, words used less than "
            f"{words.per_million(words.CREATIVE_ZIPF):.3g} times per million are uncommon, but the decision is yours. "
            "Judge only how uncommon the word is. Ignore its length, which is scored separately. "
            "Give a verdict and one short reason (under 12 words).",
            {
                "type": "object",
                "properties": {"creative": {"type": "boolean"}, "reason": {"type": "string"}},
                "required": ["creative", "reason"],
                "additionalProperties": False,
            },
        )
        return bool(data["creative"]), str(data["reason"])

    def propose(self, difficulty, last_letter, used, feedback=None):
        rules = words.DIFFICULTY_RULES[difficulty]
        start = f"starting with the letter '{last_letter.upper()}'" if last_letter else "to open the game"
        prompt = (
            f"You are playing a word chain game. Give {STYLE[difficulty]} {start}, "
            f"{rules['min']} to {rules['max']} letters long, a single word with letters only. "
            f"Do not use any of these words: {', '.join(used) or 'none'}."
        )
        if feedback:
            prompt += f" Your previous answer was rejected: {feedback}."
        data = self._ask_json(
            prompt,
            {
                "type": "object",
                "properties": {"word": {"type": "string"}},
                "required": ["word"],
                "additionalProperties": False,
            },
        )
        return words.normalise(data["word"])


def make_brain() -> Brain:
    if os.getenv("WORDCHAIN_OFFLINE") == "1":
        return OfflineBrain()
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        try:
            return ClaudeBrain()
        except Exception as exc:  # pragma: no cover
            log.warning("Claude unavailable, using offline brain: %s", exc)
    return OfflineBrain()


def judge_word(brain: Brain, word: str) -> tuple[bool, str]:
    """Creative or not, whichever judge is active.

    An added -S or -ED never earns the bonus: the judge only ever sees the root, so TABLES is judged as TABLE.
    """
    root = words.strip_endings(word)
    creative, reason = _judge_root(brain, root)
    return creative, reason if root == word else f"Judged as {root.upper()}: {reason}"


def _judge_root(brain: Brain, word: str) -> tuple[bool, str]:
    try:
        return brain.judge(word)
    except Exception as exc:
        log.warning("judge failed (%s); falling back", exc)
    if not isinstance(brain, OfflineBrain):
        try:
            return trained_judge.judge(word)
        except Exception as exc:
            log.warning("trained judge failed (%s); falling back to word frequency", exc)
    return words.offline_is_creative(word)


def find_words(brain: Brain, difficulty: str, last_letter: str, used: list[str],
               wanted: int = 1) -> tuple[list[str], int]:
    """Ask the brain for words until `wanted` of them meet every rule, or MAX_AI_RETRIES have been rejected.

    Returns (words, attempts). If the brain finds none, the dictionary supplies one; empty means nobody can.
    """
    found: list[str] = []
    rejected = 0
    feedback = None
    while len(found) < wanted and rejected < MAX_AI_RETRIES:
        try:
            candidate = brain.propose(difficulty, last_letter, used + found, feedback)
        except Exception as exc:
            log.warning("propose failed (%s)", exc)
            break
        if candidate is None:
            break
        feedback = words.check_ai_word(candidate, difficulty, last_letter, used + found)
        if feedback is None:
            found.append(candidate)
        else:
            rejected += 1
            log.info("AI word rejected (%d so far): %s", rejected, feedback)
    if not found:
        backup = words.offline_pick(difficulty, last_letter, used)
        return [backup] if backup else [], MAX_AI_RETRIES
    return found, len(found) + rejected
