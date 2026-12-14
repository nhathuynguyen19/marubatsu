"""Linh vat chatbot GIF v4 (Chu tich duyet 20:25 14/12/2026).

Maru do, mat xanh ><, giua/nen trong suot, mat luon phia truoc.
A11y tu dau: anh trang tri (alt rong, aria-hidden vi nut/link da co
nhan), prefers-reduced-motion dung anh tinh mat truoc, khong can
focus/Tab.
"""
import os

ROOT = os.path.join(os.path.dirname(__file__), '..')
JS = open(os.path.join(ROOT, 'frontend/assets/chatbot.js'),
          encoding='utf-8').read()
BOTTOM = open(os.path.join(ROOT, 'frontend/src/partials/bottomnav.html'),
              encoding='utf-8').read()
GEN_SW = open(os.path.join(ROOT, 'tools/gen-sw.py'), encoding='utf-8').read()
GIF = os.path.join(ROOT, 'frontend/assets/img/chatbot-mascot.gif')
PNG = os.path.join(ROOT, 'frontend/assets/img/chatbot-mascot-front.png')


def test_mascot_assets_light_and_animated():
    assert os.path.exists(GIF), 'thieu GIF linh vat'
    assert os.path.exists(PNG), 'thieu anh tinh reduced-motion'
    data = open(GIF, 'rb').read()
    assert data[:6] in (b'GIF87a', b'GIF89a')
    # Ban 96px nhe cho icon, khong lam nang trang.
    assert len(data) < 130_000, len(data)
    # Nhieu khung hinh (NETSCAPE loop + image descriptors).
    assert data.count(b'\x21\xf9') > 50
    assert open(PNG, 'rb').read(8) == b'\x89PNG\r\n\x1a\n'


def test_orb_uses_mascot_picture_reduced_motion_decorative():
    for src in (JS, BOTTOM):
        assert 'chatbot-mascot.gif' in src
        assert 'chatbot-mascot-front.png' in src
        assert '(prefers-reduced-motion: reduce)' in src
        assert 'alt=""' in src or "img.alt = ''" in src
    # Khong con orb chu あ cu o vi tri linh vat.
    assert "'mb-orb-core', 'あ'" not in JS
    assert 'mb-orb-core">あ' not in BOTTOM
    # Nut bong bong / tab van co nhan rieng cho trinh doc man hinh.
    assert "aria-label', 'Hỏi Marubatsu'" in JS
    assert 'aria-label="Chatbot"' in BOTTOM


def test_mascot_precached_deferred_not_critical():
    assert "'assets/img/chatbot-mascot.gif'" in GEN_SW
    assert "'assets/img/chatbot-mascot-front.png'" in GEN_SW
