from app.deck_queue import order_deck


def _items():
    return [
        {"id": "known", "mastery_level": "known", "lesson_id": "l1"},
        {"id": "unlearned", "mastery_level": None, "lesson_id": "l2"},
        {"id": "unknown", "mastery_level": "unknown", "due": True, "lesson_id": "l1"},
        {"id": "half", "mastery_level": "half", "lesson_id": "l2"},
        {"id": "forgotten", "mastery_level": "forgotten", "due": True, "lesson_id": "l1"},
        {"id": "due", "mastery_level": "known", "due": True, "lesson_id": "l2"},
    ]


def test_deck_priority_exact_levels():
    assert [x["id"] for x in order_deck(_items())] == [
        "due",
        "forgotten",
        "half",
        "unknown",
        "unlearned",
        "known",
    ]


def test_deck_modes_filter_and_recent():
    items = _items() + [
        {"id": "due2", "mastery_level": "half", "due": True, "lesson_id": "l1"}
    ]
    assert [x["id"] for x in order_deck(items, mode="sequential")] == [
        x["id"] for x in items
    ]
    assert {x["id"] for x in order_deck(items, deck_filter="unknown")} == {
        "unknown",
        "forgotten",
    }
    assert [x["id"] for x in order_deck(items, deck_filter="unlearned")] == [
        "unlearned"
    ]
    deck = order_deck(items, seed=7, recent_ids=["due", "due2"])
    assert deck[0]["id"] in {"due", "due2"}  # priority level wins over recent
    random_deck = order_deck(items, seed=7, mode="random", recent_ids=[items[0]["id"]])
    assert {x["id"] for x in random_deck} == {x["id"] for x in items}
