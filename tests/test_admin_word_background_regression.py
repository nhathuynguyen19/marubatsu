from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/admin/index.html").read_text()
GEN = (ROOT / "frontend/quan-tri.html").read_text()


def test_admin_word_ops_are_optimistic_background_with_rollback_retry():
    for text in (SRC, GEN):
        assert "vocabPendingOps" in text
        assert "vocabStatusBox" in text
        assert "vocabRetryBtn" in text
        assert "runVocabWordOp" in text
        assert "rollbackVocabWordOp" in text
        # Save closes modal before API settles; row shows pending state.
        assert "Đang lưu…" in text
        assert "Đang xóa…" in text
        # Soft-delete response has no is_deleted: preserve optimistic state.
        assert "is_deleted: op.kind === 'soft-delete'" in text
        # Same word cannot be submitted twice while pending.
        assert "if (vocabPendingOps[id]) return" in text


def test_admin_word_hard_delete_removes_occurrences_and_can_restore_indexes():
    for text in (SRC, GEN):
        assert "removedOccurrences" in text
        assert "catalogFullCache.occurrences" in text
        assert "restoreRemovedVocabWord" in text
