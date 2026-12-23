"""Rebuild app/data/word_vectors.npz. Only needed if the dictionary changes.

    npm pack wink-embeddings-sg-100d@1.1.0 && tar xzf wink-embeddings-sg-100d-1.1.0.tgz
    python build_vectors.py package/wink-embeddings-sg-100d.json

Source: GloVe word vectors (public domain, PDDL 1.0) as packaged by wink-embeddings-sg-100d (MIT).
Keeps only words in the game's dictionary and squeezes 100 numbers per word down to 25.
"""
import json
import sys

import numpy as np

from app import judge, words

DIMENSIONS = 25

if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        source = json.load(f)["vectors"]
    known = [w for w in sorted(words.dictionary()) if w in source]
    full = np.array([source[w][:100] for w in known], np.float64)
    full /= np.linalg.norm(full, axis=1, keepdims=True)
    full -= full.mean(0)
    _, axes = np.linalg.eigh(full.T @ full)  # principal components, smallest first
    small = full @ axes[:, ::-1][:, :DIMENSIONS]
    small = np.round(small / np.abs(small).max() * 127).astype(np.int8)
    np.savez_compressed(judge.VECTORS, words=np.frombuffer("\n".join(known).encode(), np.uint8), vectors=small)
    print(f"Saved vectors for {len(known)} words")
