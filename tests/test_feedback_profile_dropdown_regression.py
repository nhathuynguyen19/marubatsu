from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def read(p): return (ROOT/p).read_text(encoding='utf-8')
def test_menu_item_a():
    a = read('frontend/assets/auth.js')
    assert 'feedbackMenuBtn' in a and 'Báo lỗi hoặc đề xuất' in a
    assert a.index('id="syncBtn"') < a.index('id="feedbackMenuBtn"') < a.index('id="logoutBtn"')
    assert 'min-h-[44px]' in a and 'MarubatsuOpenFeedback' in a
    # logged-in hides floating/sidebar, guest keeps entry
    assert "['feedbackBtn', 'feedbackFab']" in a
def test_context_chip_payload():
    l = read('frontend/assets/layout.js'); s = read('frontend/src/partials/sidebar.html')
    assert 'feedbackContextChip' in s and 'feedbackContextClear' in s and 'z-[90]' in s
    assert 'snapshotContext' in l and 'study_word' in l and "type: 'page'" in l
    assert 'payload.context_type = fbContext.type' in l
    assert 'fb-ctx-btn' not in l and 'feedback-context.js' not in l
def test_built():
    for p in ['frontend/index.html']:
        t = read(p)
        assert 'feedbackContextChip' in t
