from app.deck_queue import order_deck


def test_deck_priority_due_half_unlearned():
    items = [
        {"id": 1, "mastery_level": "known"},
        {"id": 2, "mastery_level": None},
        {"id": 3, "mastery_level": "half"},
        {"id": 4, "mastery_level": "unknown", "due": True},
    ]
    assert [x["id"] for x in order_deck(items)] == [4, 3, 2, 1]
