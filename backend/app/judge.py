"""The trained creativity judge: a small model that learned from labelled example words.

It decides one thing, whether a word is creative (uncommon) or everyday. It is a logistic
regression: each clue about the word is multiplied by a learned weight, the results are added
up, and the total becomes a probability. Train it with `python train_judge.py`.

Word length is deliberately not a clue, because the brief scores length separately.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import words

DATA = Path(__file__).parent / "data"
LABELS = DATA / "creativity_labels.csv"
MODEL = DATA / "creativity_model.json"
VECTORS = DATA / "word_vectors.npz"

# Endings used to find the more common relatives of a word, on top of words.ROOT_ENDINGS
RELATED = words.ROOT_ENDINGS + [("ing", ("", "e")), ("ier", ("y",)), ("er", ("", "e")), ("est", ("", "e")),
                                ("ily", ("y",)), ("ly", ("", "e"))]


def base_form(word: str) -> str:
    """TABLES -> table, ABANDONED -> abandon, WALKING -> walk."""
    return words.strip_endings(word, words.ROOT_ENDINGS + [("ing", ("", "e"))])


def family_zipf(word: str) -> float:
    """Frequency of the most common close relative, so QUICKLY gets some credit for QUICK."""
    return max(words.zipf(w) for w in [word, *words.possible_roots(word, RELATED)])


@lru_cache(maxsize=1)
def _vectors() -> tuple[dict[str, int], np.ndarray]:
    with np.load(VECTORS) as data:
        # words are sorted and newline-joined, which keeps the file small and free of pickles
        index = {w: i for i, w in enumerate(data["words"].tobytes().decode().split("\n"))}
        return index, data["vectors"]


def features(word: str) -> np.ndarray:
    """The clues: frequency, family frequency, "no meaning on file", then 25 meaning numbers.

    They describe the base form, so TABLE and TABLES always get the same verdict.
    """
    word = base_form(word)
    index, vectors = _vectors()
    row = index.get(word)
    meaning = np.zeros(vectors.shape[1]) if row is None else vectors[row] / 127
    return np.concatenate([[words.zipf(word), family_zipf(word), float(row is None)], meaning])


def predict(model: dict, X: np.ndarray) -> np.ndarray:
    """Probability that each row of clues describes a creative word."""
    scaled = (X - np.array(model["mean"])) / np.array(model["scale"])
    return 1 / (1 + np.exp(-(scaled @ np.array(model["weights"]) + model["bias"])))


@lru_cache(maxsize=1)
def load_model() -> dict:
    return json.loads(MODEL.read_text())


def judge(word: str) -> tuple[bool, str]:
    p = float(predict(load_model(), features(word)[None, :])[0])
    creative = p >= 0.5
    sure = min(99, round(100 * (p if creative else 1 - p)))
    return creative, f"{'Uncommon' if creative else 'Everyday'} word (trained judge, {sure}% sure)"
