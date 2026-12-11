"""Hàng đợi deck nhiều bài: đến hạn, 50-50, chưa học, xáo tránh lặp."""

from __future__ import annotations

import random

_PRIORITY = {"forgotten": 0, "half": 1, "unknown": 2, None: 3, "known": 4}


def order_deck(items, *, seed=0):
    """items: dict có mastery_level, due; xáo trong cùng mức."""
    rng = random.Random(seed)
    shuffled = list(items)
    rng.shuffle(shuffled)
    return sorted(
        shuffled,
        key=lambda x: (
            0 if x.get("due") else 1,
            _PRIORITY.get(x.get("mastery_level"), 3),
        ),
    )
