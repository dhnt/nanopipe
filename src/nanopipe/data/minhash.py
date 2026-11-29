# Origin: huggingface/datatrove @ 13700b8a016cc8b03b2f8326c8409b435660c2a8 (Apache-2.0)
"""Adapted MinhashDedupSignature permutations and band minima for a local run."""
from collections import defaultdict
from hashlib import blake2b

import numpy as np


def windows(words, size):
    return (" ".join(words[i:i + size]) for i in range(len(words) - size + 1))


class MinHash:
    def __init__(self, seed):
        prime = np.uint64(2**61 - 1)
        gen = np.random.RandomState(seed % 2**32)
        self.a = gen.randint(1, prime, dtype=np.uint64, size=(1, 128))
        self.b = gen.randint(0, prime, dtype=np.uint64, size=(1, 128))
        self.prime = prime
        self.bands = defaultdict(list)
        self.documents = []

    def duplicate(self, words):
        shingles = {int.from_bytes(blake2b(s.encode(), digest_size=8).digest(), "little")
                    for s in windows(words, min(5, len(words)))}
        hashes = np.fromiter(shingles, dtype=np.uint64)
        minima = np.full(128, self.prime, dtype=np.uint64)
        for start in range(0, len(hashes), 1024):
            block = hashes[start:start + 1024, None]
            values = (block * self.a + self.b) % self.prime
            minima = np.minimum(minima, values.min(axis=0))
        bands = [(i, band.tobytes()) for i, band in enumerate(minima.reshape(16, 8))]
        candidates = {doc for key in bands for doc in self.bands.get(key, ())}
        for doc in candidates:
            prior = self.documents[doc]
            if len(prior & shingles) >= 0.8 * len(prior | shingles):
                return True
        for key in bands:
            self.bands[key].append(len(self.documents))
        self.documents.append(shingles)
        return False
