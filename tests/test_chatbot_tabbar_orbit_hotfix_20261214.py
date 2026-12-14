"""Hotfix truc tiep Chu tich 22:17 14/12/2026 (anh image-15d5c0ff.png).

Chuan 15/12: tabbar khong con Chatbot, bong bong GIF mobile +
tablet/desktop la vi tri icon duy nhat ngoai brand topbar. Bo het
orbit/dot moi vi tri, GIF sat vien khong border/nen/box-shadow. Giu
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


def test_bubble_gif_flush_no_border_disc():
    assert 'data-nav="chatbot"' not in BOTTOMNAV
    assert 'mb-chat-tab' not in BOTTOMNAV
    for needle in [
        '#mbChatBubble{position:fixed;right:16px;bottom:calc(76px + env(safe-area-inset-bottom,0px));width:54px;height:54px',
        'background:transparent', 'border:0', 'box-shadow:none',
        '#mbChatBubble .mb-orb-core{inset:0}',
        '.mb-bubble-new-badge',
    ]:
        assert needle in JS, needle


def test_bubble_idle_reduced_motion_a11y_badge_kept():
    assert 'data-nav="chatbot"' not in BOTTOMNAV
    assert 'mb-tab-new-badge' not in BOTTOMNAV
    # Working B + trang thai dong bo bong bong giu trong chatbot.js.
    for needle in [
        'chatbot-mascot-working.gif', 'chatbot-mascot-working-front.png',
        "status.setAttribute('aria-live', 'polite')",
        "bubble.setAttribute('aria-expanded', 'false')",
        "bubble.setAttribute('aria-controls', 'mbChatPanel')",
        "els.bubble.querySelector('.mb-bubble-new-badge')",
        'function syncMascotState()',
    ]:
        assert needle in JS, needle
    # Khong regex lookbehind (Safari iOS 15.8), khong Eruda.
    assert '(?<=' not in JS and '(?<!' not in JS
    assert 'eruda' not in JS.lower()
