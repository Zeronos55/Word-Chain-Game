"""Train the creativity judge from app/data/creativity_labels.csv.

    python train_judge.py

1. Trains on the "train" words and is tested on the "test" words, which it has not seen.
2. Trains again on every labelled word and saves that model for the game.

To teach it your taste, change yes/no in the CSV (or add rows) and run this again.
"""
from __future__ import annotations

import csv
import json

import numpy as np

from app import judge, words

STEPS = 1500
LEARNING_RATE = 1.0
SHRINK = 0.1  # keeps the weights small so the model learns patterns instead of memorising words
BRIEF_WEIGHT = 10  # the brief's own example (REMARKABLE) is a rule, not an opinion, so it counts as 10 words


def load_labels() -> list[dict]:
    with judge.LABELS.open(newline="") as f:
        rows = [{k: (v or "").strip().lower() for k, v in r.items()} for r in csv.DictReader(f)]
    seen = set()
    for r in rows:
        if r["creative"] not in ("yes", "no"):
            raise SystemExit(f"'{r['word']}': the creative column must be yes or no, not '{r['creative']}'")
        if r["set"] not in ("train", "test"):
            raise SystemExit(f"'{r['word']}': the set column must be train or test, not '{r['set']}'")
        if not words.is_word(r["word"]):
            raise SystemExit(f"'{r['word']}' is not in the game's dictionary")
        if r["word"] in seen:
            raise SystemExit(f"'{r['word']}' is listed twice")
        seen.add(r["word"])
    return rows


def as_arrays(rows: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The clues, the right answers (1 = creative) and how much each word counts."""
    X = np.array([judge.features(r["word"]) for r in rows])
    y = np.array([r["creative"] == "yes" for r in rows], float)
    counts = np.array([BRIEF_WEIGHT if r["labelled_by"] == "brief" else 1 for r in rows], float)
    return X, y, counts


def train(X: np.ndarray, y: np.ndarray, counts: np.ndarray, verbose: bool = False) -> dict:
    mean, scale = X.mean(0), X.std(0)
    scale[scale == 0] = 1
    Z = (X - mean) / scale
    weights, bias = np.zeros(X.shape[1]), 0.0
    for step in range(STEPS):
        p = 1 / (1 + np.exp(-(Z @ weights + bias)))  # guess
        error = (p - y) * counts                     # compare with the labels
        weights -= LEARNING_RATE * (Z.T @ error / counts.sum() + SHRINK * weights)  # nudge
        bias -= LEARNING_RATE * error.sum() / counts.sum()
        if verbose and step in (0, 1, 5, 20, 100, STEPS - 1):
            loss = -np.mean(np.log(np.where(y == 1, p, 1 - p)))
            print(f"  round {step + 1:>4}: average error {loss:.3f}, {np.mean((p >= 0.5) == y):.0%} right")
    return {"mean": mean.tolist(), "scale": scale.tolist(), "weights": weights.tolist(), "bias": float(bias)}


def evaluate(rows: list[dict], X: np.ndarray, y: np.ndarray, counts: np.ndarray, verbose: bool = False) -> dict:
    """Train on the train words only, then compare with the plain frequency rule on the test words."""
    test = np.array([r["set"] == "test" for r in rows])
    model = train(X[~test], y[~test], counts[~test], verbose)
    guess = judge.predict(model, X[test]) >= 0.5
    rule = X[test][:, 0] < words.CREATIVE_ZIPF
    truth = y[test] == 1
    return {
        "train_words": int((~test).sum()),
        "test_words": int(test.sum()),
        "judge_correct": int((guess == truth).sum()),
        "frequency_rule_correct": int((rule == truth).sum()),
        "wrongly_creative": [r["word"] for r, g, t in zip(np.array(rows)[test], guess, truth) if g and not t],
        "wrongly_everyday": [r["word"] for r, g, t in zip(np.array(rows)[test], guess, truth) if t and not g],
    }


def main() -> None:
    rows = load_labels()
    X, y, counts = as_arrays(rows)

    print(f"{len(rows)} labelled words, {int(y.sum())} of them creative\n\nLearning from the train words:")
    result = evaluate(rows, X, y, counts, verbose=True)
    n = result["test_words"]
    print(f"\nTest on {n} words it has not seen:")
    print(f"  trained judge   {result['judge_correct']}/{n} = {result['judge_correct'] / n:.0%}")
    print(f"  frequency rule  {result['frequency_rule_correct']}/{n} = {result['frequency_rule_correct'] / n:.0%}")
    print("  wrongly called creative:", ", ".join(result["wrongly_creative"]) or "none")
    print("  wrongly called everyday:", ", ".join(result["wrongly_everyday"]) or "none")

    model = train(X, y, counts)
    model["test_result"] = {k: v for k, v in result.items() if not isinstance(v, list)}
    judge.MODEL.write_text(json.dumps(model, indent=1) + "\n")
    print(f"\nSaved the model, trained on all {len(rows)} words, to {judge.MODEL.name}. Restart the game to use it.")


if __name__ == "__main__":
    main()
