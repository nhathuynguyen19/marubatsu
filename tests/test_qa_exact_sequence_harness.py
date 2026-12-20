"""Stage-0 guardrails: matrix completeness + historical failure fixtures.

Pure-data tests (no DB/network): they pin the exact-sequence matrix so a
case cannot silently drop out, and model the historical queue-skip bug
against the correct by-id behaviour the live harness asserts.
"""
from tests.qa_harness.cases import CASES, HISTORICAL, THEMES, VIEWPORTS, matrix


def test_matrix_covers_sizes_and_themes():
    rows = matrix()
    assert {(w, h) for _, w, h, _ in rows} == set(VIEWPORTS)
    assert {t for *_, t in rows} == set(THEMES)
    # 12 cases x (3 sizes x light/dark + 2 sizes x minimal)
    assert len(rows) == len(CASES) * 8


def test_every_case_has_steps_and_assertions():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    for c in CASES:
        assert c["steps"] and c["assert"], c["id"]


def test_historical_classes_present():
    classes = {h["class"] for h in HISTORICAL}
    assert classes == {"queue-index-drift", "contract-drift",
                       "generated-artifact", "responsive", "offline"}


def _buggy_next(queue, index):
    """Historical bug: grade removes current item, index kept, next = index+1."""
    queue = list(queue)
    queue.pop(index)
    return queue[index + 1]


def _correct_next(queue, current_id):
    """Required behaviour: successor by word id after removal."""
    i = queue.index(current_id)
    return queue[i + 1]


def test_word_skip_fixture_reproduces_and_correct_model_passes():
    queue = ["A", "B", "C", "D"]
    assert _buggy_next(queue, 0) == "C"       # B skipped: historical bug
    assert _correct_next(queue, "A") == "B"   # harness assertion
