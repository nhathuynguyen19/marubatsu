"""Hàng đợi deck nhiều bài: ưu tiên ôn, ngẫu nhiên hoặc theo thứ tự.

Mức ưu tiên đúng thứ tự: đến hạn, quên, thuộc 50-50, chưa thuộc,
chưa học, đã thuộc. Xáo trong cùng mức, trộn bài và tránh từ vừa học
đứng đầu khi còn lựa chọn cùng mức.
"""

from __future__ import annotations

import random
from collections import Counter

_MODES = {"priority", "random", "sequential"}
_FILTERS = {"all", "due", "unknown", "half", "unlearned", "known"}


def _level(item):
    mastery = item.get("mastery_level")
    if mastery == "forgotten":
        return 1
    if mastery == "unknown":
        return 3
    if mastery == "half":
        return 0 if item.get("due") else 2
    if mastery == "known":
        return 0 if item.get("due") else 5
    return 4


def _matches(item, deck_filter):
    mastery = item.get("mastery_level")
    if deck_filter == "all":
        return True
    if deck_filter == "unlearned":
        return mastery is None
    if deck_filter == "due":
        return mastery in {"unknown", "forgotten"} or (
            mastery in {"known", "half"} and bool(item.get("due"))
        )
    if deck_filter == "unknown":
        return mastery in {"unknown", "forgotten"}
    if deck_filter == "half":
        return mastery == "half"
    if deck_filter == "known":
        return mastery == "known" and not item.get("due")
    return True


def _interleave(items, rng):
    pool = list(items)
    rng.shuffle(pool)
    out = []
    previous_lesson = None
    while pool:
        counts = Counter(item.get("lesson_id") for item in pool)
        candidates = [
            item
            for item in pool
            if item.get("lesson_id") != previous_lesson
            or len(pool) == counts[previous_lesson]
        ]
        picked = max(candidates, key=lambda item: counts[item.get("lesson_id")])
        pool.remove(picked)
        out.append(picked)
        previous_lesson = picked.get("lesson_id")
    return out


def order_deck(items, *, seed=0, mode="priority", deck_filter="all", recent_ids=()):
    """Sắp hàng đợi; ``deck_order`` là [item["id"] for item in kết quả]."""
    mode = mode if mode in _MODES else "priority"
    deck_filter = deck_filter if deck_filter in _FILTERS else "all"
    selected = [item for item in items if _matches(item, deck_filter)]
    if mode == "sequential":
        return selected
    rng = random.Random(seed)
    if mode == "random":
        deck = _interleave(selected, rng)
    else:
        deck = []
        for level in range(6):
            deck.extend(
                _interleave([item for item in selected if _level(item) == level], rng)
            )
    recent = {str(item_id) for item_id in recent_ids}
    if len(deck) > 1 and str(deck[0].get("id")) in recent:
        for index in range(1, len(deck)):
            if str(deck[index].get("id")) in recent:
                continue
            if mode == "priority" and _level(deck[index]) != _level(deck[0]):
                break
            deck[0], deck[index] = deck[index], deck[0]
            break
    return deck
