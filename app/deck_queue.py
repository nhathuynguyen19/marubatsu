"""Hàng đợi một đường cho một hoặc nhiều bài.

``deck_filter`` là giá trị duy nhất của dropdown Hàng đợi:
``default``/``all`` cùng tập FSRS (đến hạn hoặc chưa từng thuộc,
loại đã thuộc/đã quên chưa đến hạn): ``default`` tuần tự, ``all`` chỉ xáo trộn, ``unlearned``/``unknown``/``due`` tuần tự.
``mode`` chỉ còn để đọc state cũ: ``all`` + ``random`` là Ngẫu nhiên;
``all`` với mode khác và filter cũ ``half``/``known`` về Tuần tự.
Mặc định ban đầu phía client (chưa có state) là Ngẫu nhiên; fallback
normalize cho state cũ không đổi.
"""

from __future__ import annotations

import random
from collections import Counter

_FILTERS = {"default", "all", "unlearned", "unknown", "due"}


def normalize_deck_filter(deck_filter, mode=None):
    if deck_filter in {"default", "unlearned", "unknown", "due"}:
        return deck_filter
    if deck_filter == "all":
        return "all" if mode == "random" else "default"
    return "default"


def _ever_known(item):
    # Du lieu cu co the ever_known=False du mastery known/forgotten.
    return bool(item.get("ever_known")) or item.get("mastery_level") in {
        "known",
        "forgotten",
    }


def _matches(item, deck_filter):
    mastery = item.get("mastery_level")
    if deck_filter == "unlearned":
        return mastery is None
    if deck_filter in {"default", "all"}:
        return mastery is None or not _ever_known(item) or bool(item.get("due"))
    if mastery is None:
        return False
    if deck_filter == "due":
        return bool(item.get("due"))
    if deck_filter == "unknown":
        return mastery == "unknown"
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


def order_deck(items, *, seed=0, mode=None, deck_filter="default", recent_ids=()):
    """Sắp hàng đợi; ``deck_order`` là [item["id"] for item in kết quả]."""
    deck_filter = normalize_deck_filter(deck_filter, mode)
    selected = [item for item in items if _matches(item, deck_filter)]
    if deck_filter != "all":
        return selected
    deck = _interleave(selected, random.Random(seed))
    recent = {str(item_id) for item_id in recent_ids}
    if len(deck) > 1 and str(deck[0].get("id")) in recent:
        for index in range(1, len(deck)):
            if str(deck[index].get("id")) in recent:
                continue
            deck[0], deck[index] = deck[index], deck[0]
            break
    return deck
