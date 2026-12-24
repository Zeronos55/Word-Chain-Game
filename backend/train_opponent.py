"""Train the AI opponent to spell words.

    python train_opponent.py

Shows a small neural network thousands of example words for each difficulty, one letter at a time, until it can
continue a word by itself. Then tests what it makes and saves the model for the game. Needs nothing beyond
requirements.txt.
"""
from __future__ import annotations

import numpy as np

from app import speller, words

PER_LETTER = 200     # example words per difficulty and first letter, most familiar first
LETTER_SIZE = 16     # numbers that describe each letter
LEVEL_SIZE = 8       # numbers that describe each difficulty
HIDDEN = 1024
PASSES = 40          # times it sees every example
BATCH = 512
LEARNING_RATE = 0.003


def example_words() -> dict[str, list[str]]:
    """The words to learn from: the difficulty's length and commonness band, without dead-end last letters."""
    return {level: sorted(w for group in words._candidates(level).values() for w in group[:PER_LETTER]
                          if w[-1] not in "xqzj")
            for level in speller.LEVELS}


def as_steps(examples: dict[str, list[str]]) -> tuple[np.ndarray, np.ndarray]:
    """One row per letter: the word so far, and the letter that comes next."""
    X, y = [], []
    for level, group in examples.items():
        for word in group:
            letters = [ord(c) - 96 for c in word]
            for i in range(len(letters) + 1):
                if i == speller.MAX_LETTERS:
                    break  # the longest words stop by themselves
                X.append(speller.clues(speller.LEVELS.index(level), letters[:i]))
                y.append(letters[i] if i < len(letters) else speller.END)
    return np.array(X), np.array(y)


def new_model(rng: np.random.Generator) -> dict:
    inputs = LEVEL_SIZE + speller.MAX_LETTERS * LETTER_SIZE
    model = {
        "levels": rng.normal(0, 1, (len(speller.LEVELS), LEVEL_SIZE)),
        "letters": rng.normal(0, 1, (27, LETTER_SIZE)),
        "w1": rng.normal(0, np.sqrt(2 / inputs), (inputs, HIDDEN)),
        "b1": np.zeros(HIDDEN),
        "w2": rng.normal(0, 0.01, (HIDDEN, 27)),
        "b2": np.zeros(27),
    }
    return {k: v.astype(np.float32) for k, v in model.items()}


def gradients(model: dict, X: np.ndarray, y: np.ndarray) -> tuple[float, dict]:
    """How wrong the guesses are, and which way to nudge each number to make them less wrong."""
    n = len(X)
    inputs, hidden, scores = speller.forward(model, X)
    p = speller.softmax(scores)
    loss = -np.log(p[np.arange(n), y] + 1e-9).mean()
    p[np.arange(n), y] -= 1
    d2 = p / n
    d1 = (d2 @ model["w2"].T) * (hidden > 0)
    d0 = d1 @ model["w1"].T
    levels, letters = np.zeros_like(model["levels"]), np.zeros_like(model["letters"])
    np.add.at(levels, X[:, 0], d0[:, :LEVEL_SIZE])
    np.add.at(letters, X[:, 1:].ravel(), d0[:, LEVEL_SIZE:].reshape(-1, LETTER_SIZE))
    return float(loss), {"levels": levels, "letters": letters, "w1": inputs.T @ d1, "b1": d1.sum(0),
                         "w2": hidden.T @ d2, "b2": d2.sum(0)}


def train(X: np.ndarray, y: np.ndarray, passes: int = PASSES, seed: int = 0, verbose: bool = False) -> dict:
    """Adam: each number has its own step size, and steps shrink towards the end."""
    rng = np.random.default_rng(seed)
    model = new_model(rng)
    m = {k: np.zeros_like(v) for k, v in model.items()}
    v = {k: np.zeros_like(a) for k, a in model.items()}
    total, step = passes * -(-len(X) // BATCH), 0
    for number in range(1, passes + 1):
        losses = []
        order = rng.permutation(len(X))
        for i in range(0, len(X), BATCH):
            batch = order[i:i + BATCH]
            loss, grads = gradients(model, X[batch], y[batch])
            losses.append(loss)
            step += 1
            rate = LEARNING_RATE * (1 - (step - 1) / total) * np.sqrt(1 - 0.999 ** step) / (1 - 0.9 ** step)
            for k, g in grads.items():
                m[k] += 0.1 * (g - m[k])
                v[k] += 0.001 * (g * g - v[k])
                model[k] -= (rate * m[k] / (np.sqrt(v[k]) + 1e-8)).astype(np.float32)
        if verbose and (number in (1, 2, 5) or number % 10 == 0):
            print(f"  pass {number:>3}: average error {np.mean(losses):.3f}", flush=True)
    return model


def evaluate(model: dict, examples: dict[str, list[str]], tries: int = 1000, seed: int = 1) -> dict[str, dict]:
    """Let it make words from common first letters and count what the game's rules would accept."""
    rng = np.random.default_rng(seed)
    result = {}
    for level in speller.LEVELS:
        known = set(examples[level])
        made = []
        for _ in range(tries):
            letter = str(rng.choice(list("abcdefghilmnoprstw")))
            made.append((letter, speller.spell(level, letter, rng, model)))
        good = [w for letter, w in made if words.check_ai_word(w, level, letter, []) is None]
        result[level] = {
            "playable": len(good) / tries,
            "different": len(set(good)),
            "own": sorted({w for w in good if w not in known}),
            "rejected": [w for letter, w in made if words.check_ai_word(w, level, letter, []) is not None][:12],
            "sample": good[:12],
        }
    return result


def main() -> None:
    examples = example_words()
    X, y = as_steps(examples)
    print("Example words:", ", ".join(f"{len(g)} {level}" for level, g in examples.items()))
    print(f"Learning from {len(X)} letters:")
    model = train(X, y, verbose=True)

    print("\nWords it makes by itself (1,000 tries each):")
    for level, r in evaluate(model, examples).items():
        print(f"  {level:<6} {r['playable']:.0%} playable first time, {r['different']} different words, "
              f"{len(r['own'])} real words it was never shown")
        print(f"         plays: {', '.join(r['sample'])}")
        print(f"         never shown: {', '.join(r['own'][:12]) or 'none'}")
        print(f"         rejected: {', '.join(r['rejected']) or 'none'}")

    np.savez_compressed(speller.MODEL, **{k: v.astype(np.float16) for k, v in model.items()})
    print(f"\nSaved the model to {speller.MODEL.name} ({speller.MODEL.stat().st_size // 1024} KB). "
          "Restart the game to use it.")


if __name__ == "__main__":
    main()
