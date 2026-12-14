"""Hotfix truc tiep Chu tich 22:17 14/12/2026 (anh image-15d5c0ff.png).

Mobile tab Chatbot (tabbar/bottomnav) con span orbit/cham trang sot sau
hotfix bubble/topbar #701/#702. Bo het orbit/dot o moi vi tri icon
chatbot (tabbar mobile, bubble tablet/desktop, brand topbar, sidebar
neu co), GIF sat vien khong border/nen/box-shadow thua. Giu
idle/working B, reduced-motion PNG, alt rong/aria-hidden/aria-live,
aria-label/expanded/controls, focus/Tab, badge Moi, logic chatbot.
"""
import glob
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), '..')
BOTTOMNAV = open(os.path.join(
    ROOT, 'frontend/src/partials/bottomnav.html'), encoding='utf-8').read()
SIDEBAR = open(os.path.join(
    ROOT, 'frontend/src/partials/sidebar.html'), encoding='utf-8').read()
JS = open(os.path.join(ROOT, 'frontend/assets/chatbot.js'),
          encoding='utf-8').read()


def _bn_rule(selector):
    m = re.search(re.escape(selector) + r'\{([^}]*)\}', BOTTOMNAV)
    assert m, selector
    return m.group(1)


def test_no_orbit_dot_anywhere_chatbot_icon():
    # Tabbar mobile: khong span orbit/dot, khong CSS/keyframes/bien thua.
    for needle in ['mb-orb-orbit', 'mb-orb-dot', 'mbTabOrbSpin',
                   '--mb-dot', '--mb-surface', '--mb-bubble']:
        assert needle not in BOTTOMNAV, needle
    # Bubble + brand topbar (chatbot.js orbNode) van sach nhu #701.
    for needle in ['mb-orb-orbit', 'mb-orb-dot', 'mbOrbSpin', 'mbOrbPulse']:
        assert needle not in JS, needle
    # Sidebar khong co icon chatbot/orbit.
    assert 'mb-orb' not in SIDEBAR
    assert 'chatbot-mascot' not in SIDEBAR
    # Generated pages da rebuild khong con orbit/dot o bat ky trang nao.
    for page in glob.glob(os.path.join(ROOT, 'frontend/*.html')):
        html = open(page, encoding='utf-8').read()
        assert 'mb-orb-orbit' not in html, page
        assert 'mb-orb-dot' not in html, page


def test_tabbar_gif_flush_no_border_disc():
    # Orb tab 28px, khong dia nen/vien/bong tao cham/vien thua.
    orb = _bn_rule('.mb-chat-tab .mb-orb')
    assert 'width:28px;height:28px' in orb
    assert 'background:transparent' in orb
    assert 'border:0' in orb
    assert 'box-shadow:none' in orb
    core = _bn_rule('.mb-chat-tab .mb-orb-core')
    assert 'inset:0' in core
    mascot = _bn_rule('.mb-chat-tab .mb-mascot')
    assert 'width:100%;height:100%' in mascot
    img = _bn_rule('.mb-chat-tab .mb-mascot img')
    assert 'width:100%;height:100%' in img
    assert 'object-fit:contain' in img
    assert 'border' not in img and 'box-shadow' not in img
    # Vung bam tab >=44px giu nguyen.
    tab = _bn_rule('.mb-chat-tab')
    assert 'min-height:48px' in tab and 'min-width:44px' in tab


def test_tabbar_idle_reduced_motion_a11y_badge_kept():
    for needle in [
        'href="/chatbot"', 'aria-label="Chatbot"',
        'chatbot-mascot-idle.gif', 'chatbot-mascot-idle-front.png',
        '(prefers-reduced-motion: reduce)',
        'alt=""', 'aria-hidden="true"',
        'mb-tab-new-badge', 'data-mascot-state="idle"',
    ]:
        assert needle in BOTTOMNAV, needle
    # Working B + trang thai dong bo tab giu trong chatbot.js.
    for needle in [
        'chatbot-mascot-working.gif', 'chatbot-mascot-working-front.png',
        "status.setAttribute('aria-live', 'polite')",
        "bubble.setAttribute('aria-expanded', 'false')",
        "bubble.setAttribute('aria-controls', 'mbChatPanel')",
        "tab.querySelector('.mb-tab-new-badge')",
        'function syncMascotState()',
    ]:
        assert needle in JS, needle
    # Khong regex lookbehind (Safari iOS 15.8), khong Eruda.
    assert '(?<=' not in BOTTOMNAV and '(?<!' not in BOTTOMNAV
    assert 'eruda' not in BOTTOMNAV.lower()
