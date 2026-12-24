"""The AI opponent's word maker: a small neural network that spells words one letter at a time.

It is given the difficulty and the letters so far, and gives a probability for each possible next letter
(or "the word ends here"). A letter is drawn from those probabilities, added to the word, and the network is
asked again. It learned this from example words; train it with `python train_opponent.py`.

It has no word list, so it can misspell. Every word it makes is checked in code (words.check_ai_word)
before it is played.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from . import words

MODEL = Path(__file__).parent / "data" / "opponent_model.npz"

LEVELS = ["easy", "medium", "hard"]
MAX_LETTERS = max(r["max"] for r in words.DIFFICULTY_RULES.values())
END = 0  # letters are 1 to 26; 0 is "the word ends here" as an answer, and "no letter yet" in the clues
BOLDNESS = 0.5  # below 1 favours the letters the network is surest of: fewer misspellings, less variety


def clues(level: int, letters: list[int]) -> np.ndarray:
    """What the network sees: the difficulty, then the letter at each position (0 where there is none yet)."""
    return np.array([level] + letters + [END] * (MAX_LETTERS - len(letters)))


def forward(model: dict, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns (inputs, hidden layer, score for each next letter) for rows of clues."""
    looked_up = model["letters"][X[:, 1:]].reshape(len(X), -1)
    inputs = np.concatenate([model["levels"][X[:, 0]], looked_up], axis=1)
    hidden = np.maximum(0, inputs @ model["w1"] + model["b1"])
    return inputs, hidden, hidden @ model["w2"] + model["b2"]


def softmax(scores: np.ndarray) -> np.ndarray:
    e = np.exp(scores - scores.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


@lru_cache(maxsize=1)
def load_model() -> dict:
    with np.load(MODEL) as data:
        return {k: data[k].astype(np.float32) for k in data.files}


def spell(difficulty: str, first_letter: str = "", rng: np.random.Generator | None = None,
          model: dict | None = None) -> str:
    """Make up one word. It may not be a real one, so check it before playing it."""
    rng = rng or np.random.default_rng()
    model = model or load_model()
    level = LEVELS.index(difficulty)
    letters = [ord(first_letter) - 96] if first_letter else []
    while len(letters) < MAX_LETTERS:
        scores = forward(model, clues(level, letters)[None, :])[2][0].astype(float)
        letter = int(rng.choice(27, p=softmax(scores / BOLDNESS)))
        if letter == END:
            break
        letters.append(letter)
    return "".join(chr(96 + n) for n in letters)
