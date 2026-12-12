from app.deck_queue import normalize_deck_filter, order_deck


def _items():
    return [
        {"id": "known", "mastery_level": "known", "ever_known": True, "due": False, "lesson_id": "l1"},
        {"id": "unlearned", "mastery_level": None, "ever_known": False, "due": False, "lesson_id": "l2"},
        {"id": "unknown", "mastery_level": "unknown", "ever_known": False, "due": False, "lesson_id": "l1"},
        {"id": "half", "mastery_level": "half", "ever_known": False, "due": False, "lesson_id": "l2"},
        {"id": "forgotten", "mastery_level": "forgotten", "ever_known": True, "due": False, "lesson_id": "l1"},
        {"id": "due-known", "mastery_level": "known", "ever_known": True, "due": True, "lesson_id": "l2"},
        {"id": "due-forgotten", "mastery_level": "forgotten", "ever_known": True, "due": True, "lesson_id": "l1"},
        {"id": "due-unknown", "mastery_level": "unknown", "ever_known": False, "due": True, "lesson_id": "l2"},
    ]


def test_default_queue_is_sequential_due_or_never_known():
    assert [x["id"] for x in order_deck(_items())] == [
        "unlearned",
        "unknown",
        "half",
        "due-known",
        "due-forgotten",
        "due-unknown",
    ]


def test_named_filters_are_sequential_and_unknown_excludes_forgotten():
    items = _items()
    assert [x["id"] for x in order_deck(items, deck_filter="unlearned")] == ["unlearned"]
    assert [x["id"] for x in order_deck(items, deck_filter="unknown")] == [
        "unknown",
        "due-unknown",
    ]
    assert [x["id"] for x in order_deck(items, deck_filter="due")] == [
        "due-known",
        "due-forgotten",
        "due-unknown",
    ]


def test_all_queue_is_random_same_fsrs_set_as_default():
    items = _items()
    deck = order_deck(items, seed=7, mode="random", deck_filter="all", recent_ids=[items[0]["id"]])
    sequential = order_deck(items)
    # Cung tap FSRS voi Tuan tu: loai known/forgotten chua den han,
    # giu chua hoc/chua thuoc/50-50/den han; chi khac thu tu xao tron.
    assert {x["id"] for x in deck} == {x["id"] for x in sequential}
    assert "known" not in {x["id"] for x in deck}
    assert "forgotten" not in {x["id"] for x in deck}
    assert deck[0]["id"] != items[0]["id"]


def test_legacy_state_mapping():
    assert normalize_deck_filter("all", "random") == "all"
    assert normalize_deck_filter("all", "priority") == "default"
    assert normalize_deck_filter("all", "sequential") == "default"
    assert normalize_deck_filter("half", "priority") == "default"
    assert normalize_deck_filter("known", "priority") == "default"
    assert normalize_deck_filter("due", "priority") == "due"


def test_default_excludes_known_forgotten_even_if_ever_known_false():
    items = [
        {"id": "known", "mastery_level": "known", "ever_known": False, "due": False},
        {"id": "forgotten", "mastery_level": "forgotten", "ever_known": False, "due": False},
        {"id": "due-known", "mastery_level": "known", "ever_known": False, "due": True},
        {"id": "new", "mastery_level": None, "ever_known": False, "due": False},
    ]
    assert [x["id"] for x in order_deck(items)] == ["due-known", "new"]
