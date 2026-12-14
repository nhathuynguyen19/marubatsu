"""Hotfix truc tiep Chu tich 21:58 14/12/2026 (3 anh).

Bo span orbit o bubble + brand topbar chatbot, thu bubble, GIF sat
vien khong nen/vien thua sang+toi. Giu idle/working B, reduced-motion
PNG, alt rong/aria-hidden/aria-live, focus/Tab/nhan nut. Chuan 15/12 bong bong mobile 54px, tablet/desktop 48px.
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), '..')
JS = open(os.path.join(ROOT, 'frontend/assets/chatbot.js'),
          encoding='utf-8').read()


def _rule(selector):
    m = re.search(re.escape(selector) + r'\{([^}]*)\}', JS)
    assert m, selector
    return m.group(1)


def test_no_orbit_span_in_bubble_or_brand_topbar():
    # orbNode() dung chung bubble + brand: khong tao orbit/dot nua.
    orb = JS.split('function orbNode()', 1)[1].split('function buildUi()', 1)[0]
    assert 'mb-orb-orbit' not in orb
    assert 'mb-orb-dot' not in orb
    assert 'mb-orb-core' in orb
    assert 'mascotNode()' in orb
    # CSS orbit thua trong chatbot.js da don het.
    assert '.mb-orb-orbit' not in JS
    assert '.mb-orb-dot' not in JS
    assert 'mbOrbSpin' not in JS
    assert 'mbOrbPulse' not in JS


def test_bubble_smaller_gif_flush_no_disc_border():
    m = re.search(r'#mbChatBubble\{position:fixed;right:16px;bottom:calc\(76px \+ env\(safe-area-inset-bottom,0px\)\);([^}]*)\}', JS)
    assert m, 'bubble rule'
    bubble = m.group(1)
    # Mobile 54px tren tabbar; tablet/desktop 48px goc duoi.
    assert 'width:54px;height:54px' in bubble
    assert '#mbChatBubble{right:24px;bottom:24px;width:48px;height:48px' in JS
    assert 'width:56px' not in JS
    # Khong dia nen/vien/bong tao border den dark / trang light.
    assert 'background:transparent' in bubble
    assert 'border:0' in bubble
    assert 'box-shadow:none' in bubble
    assert 'padding:0' in bubble
    hover = _rule('#mbChatBubble:hover')
    assert 'background:transparent' in hover
    assert 'var(--mb-surface' not in hover
    # GIF chiem toan bo bubble, khong khoang dem.
    orb = _rule('#mbChatBubble .mb-orb')
    assert 'width:100%;height:100%' in orb
    core = _rule('#mbChatBubble .mb-orb-core')
    assert 'inset:0' in core
    mascot = _rule('.mb-mascot')
    assert 'width:100%;height:100%' in mascot
    img = _rule('.mb-mascot img')
    assert 'width:100%;height:100%' in img
    assert 'object-fit:contain' in img


def test_brand_topbar_gif_flush_no_disc_border():
    brand_orb = _rule('.mb-brand .mb-orb')
    assert 'background:transparent' in brand_orb
    assert 'border:0' in brand_orb
    assert 'box-shadow:none' in brand_orb
    # Orb brand giu 38px, anh sat vien trong orb.
    assert '.mb-orb{position:relative;flex:none;display:inline-block;width:38px;height:38px}' in JS


def test_idle_working_reduced_motion_a11y_kept():
    for needle in [
        'chatbot-mascot-idle.gif', 'chatbot-mascot-working.gif',
        'chatbot-mascot-idle-front.png', 'chatbot-mascot-working-front.png',
        "(prefers-reduced-motion: reduce)",
        "img.alt = ''",
        "img.setAttribute('aria-hidden', 'true')",
        "orb.setAttribute('aria-hidden', 'true')",
        "status.setAttribute('aria-live', 'polite')",
        "bubble.setAttribute('aria-label', 'Hỏi Marubatsu')",
        "bubble.setAttribute('aria-expanded', 'false')",
        "bubble.setAttribute('aria-controls', 'mbChatPanel')",
        'function syncMascotState()',
        "state.processing && !(state.askRun && state.askRun.stopped)",
    ]:
        assert needle in JS, needle
    focus = _rule('#mbChatBubble:focus-visible')
    assert 'outline:2px solid var(--mb-accent)' in focus
    # Khong regex lookbehind (Safari iOS 15.8), khong Eruda.
    assert '(?<=' not in JS and '(?<!' not in JS
    assert 'eruda' not in JS.lower()
