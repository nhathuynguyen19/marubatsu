from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def read(p): return (ROOT/p).read_text(encoding='utf-8')
def test_menu_item_a():
    a = read('frontend/assets/auth.js')
    assert 'feedbackMenuBtn' in a and 'Báo lỗi hoặc đề xuất' in a
    assert a.index('id="syncBtn"') < a.index('id="feedbackMenuBtn"') < a.index('id="logoutBtn"')
    # min-height inline: class min-h-[44px] chua co trong app.css da bien dich
    assert 'min-height:44px' in a and 'MarubatsuOpenFeedback' in a
def test_guest_footer_only_entry():
    # Chu tich chot 12/12: khach gop y o footer, dang nhap o dropdown
    # profile; khong con nut noi/sidebar trung loi vao.
    f = read('frontend/src/partials/footer.html')
    assert 'id="feedbackFooterBtn"' in f and 'Góp ý / Báo lỗi' in f
    assert 'min-height:44px' in f
    for p in ['frontend/src/partials/sidebar.html',
              'frontend/src/partials/bottomnav.html',
              'frontend/src/content/study/index.html',
              'frontend/assets/layout.js']:
        t = read(p)
        assert 'feedbackBtn' not in t and 'feedbackFab' not in t, p
    a = read('frontend/assets/auth.js')
    assert "getElementById('feedbackFooterBtn')" in a
    assert "classList.toggle('hidden', !!user)" in a
    assert "classList.toggle('inline-flex', !user)" in a
    l = read('frontend/assets/layout.js')
    assert "getElementById('feedbackFooterBtn')" in l
    assert 'footerBtn.addEventListener' in l
    # Chong spam giu nguyen: rate limit 5/hour o API feedback.
    assert '@limiter.limit("5/hour")' in read('app/routers/feedback.py')
def test_context_chip_payload():
    l = read('frontend/assets/layout.js'); s = read('frontend/src/partials/feedback-modal.html')
    assert 'feedbackContextChip' in s and 'feedbackContextClear' in s
    # Modal phai tren ke sach/header (z-20)/sidebar (z-30)/bottomnav (z-50):
    # z-index inline vi class z-[90] khong ton tai trong app.css da build.
    assert 'id="feedbackModal" style="z-index:90"' in s
    assert 'inset-0 z-[90]' not in s
    assert 'snapshotContext' in l and 'study_word' in l and "type: 'page'" in l
    assert 'payload.context_type = fbContext.type' in l
    assert 'fb-ctx-btn' not in l and 'feedback-context.js' not in l
def test_exact_sequence_profile_feedback_not_overwritten():
    # Hoi quy #655: release port auth.js tu dev chua co #644 da ghi de
    # main, lam mat nut/handler/toggle du footer/modal van con. Khoa dung
    # trinh tu: avatar -> menu -> Gop y dong menu -> mo modal ngu canh;
    # khach chi footer, dang nhap chi dropdown.
    a = read('frontend/assets/auth.js')
    assert 'feedback:' in a and 'MENU_ICONS.feedback' in a
    click = a.index("feedbackMenuBtn.addEventListener('click'")
    close_menu = a.index("menu.classList.add('hidden')", click)
    collapse = a.index("btn.setAttribute('aria-expanded', 'false')", click)
    open_modal = a.index('window.MarubatsuOpenFeedback()', click)
    assert click < close_menu < collapse < open_modal
    footer_toggle = a.index("getElementById('feedbackFooterBtn')")
    guest_branch = a.index('if (!user)', footer_toggle)
    menu_button = a.index('id="feedbackMenuBtn"')
    assert footer_toggle < guest_branch < menu_button
    # Asset generated ma trang that tai cung phai co nut, khong chi source.
    import re
    index = read('frontend/index.html')
    auth_asset = re.search(r'assets/(auth\.[0-9a-f]+\.js)', index)
    assert auth_asset, 'index khong tham chieu auth asset co hash'
    built_auth = read('frontend/assets/' + auth_asset.group(1))
    assert 'id="feedbackMenuBtn"' in built_auth
    assert "feedbackMenuBtn.addEventListener('click'" in built_auth
    assert "getElementById('feedbackFooterBtn')" in built_auth
def test_built():
    t = read('frontend/index.html')
    assert 'feedbackContextChip' in t and 'feedbackFooterBtn' in t
    assert 'id="feedbackModal" style="z-index:90"' in t
    assert 'id="feedbackFab"' not in t and 'id="feedbackBtn"' not in t
