"""Chu tich bao 22:53 14/12/2026, iPhone 6s Safari iOS 15.8.

Bam input chatbot mobile: ban phim noi che het composer; toan giao
dien bi zoom, tat ban phim van zoom khong ve lai.

Nguyen nhan:
- O nhap composer 14.5px (<16px) -> iOS Safari tu zoom khi focus va
  giu nguyen muc zoom sau khi dong ban phim. Input cai dat 14px,
  doi ten phien 13.5px cung gay zoom.
- Modal mobile position:fixed top:0 bottom:66px theo layout viewport;
  ban phim iOS phu len tren, khong co visualViewport nen composer o
  day modal bi che.

Sua: font o nhap >=16px o mobile/tablet (khong khoa zoom viewport,
giu accessibility), panel mobile theo visualViewport khi ban phim mo
(composer + nut gui tren ban phim, vung chat co lai), dong ban phim
khoi phuc layout cu. Khong regex lookbehind (Safari 15.8).
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), '..')
JS = open(os.path.join(ROOT, 'frontend/assets/chatbot.js'),
          encoding='utf-8').read()
LAYOUT = open(os.path.join(ROOT, 'frontend/src/layout.html'),
              encoding='utf-8').read()


def test_input_font_at_least_16px_mobile_no_ios_auto_zoom():
    # Rule mobile/tablet nang font o nhap len 16px (nguong iOS khong zoom).
    m = re.search(r'@media\(max-width:1023px\)\{([^@]*)\}\n@media\(max-width:767px\)',
                  JS)
    assert m, 'thieu media max-width:1023px cho font o nhap'
    block = m.group(1)
    assert '.mb-composer textarea{font-size:16px}' in block
    assert '.mb-field input,.mb-field select{font-size:16px}' in block
    assert '.mb-field-row input[type="number"]{font-size:16px}' in block
    assert '.mb-sess-rename input{font-size:16px}' in block
    # Khong khoa zoom bang viewport (hai accessibility nguoi khiem thi).
    assert 'user-scalable=no' not in LAYOUT
    assert 'maximum-scale' not in LAYOUT
    assert 'width=device-width, initial-scale=1.0' in LAYOUT


def test_mobile_panel_follows_visual_viewport_keyboard():
    # Co ham dong bo panel theo visualViewport + class trang thai ban phim.
    assert 'function syncMobileKeyboardViewport()' in JS
    assert 'window.visualViewport' in JS
    assert 'mb-kb-open' in JS
    # Ban phim mo: panel cao dung visual viewport, neo theo offsetTop,
    # bo bottom co dinh 66px de composer nam tren ban phim.
    assert "els.panel.style.height = Math.round(vv.height) + 'px'" in JS
    assert "els.panel.style.top = Math.round(vv.offsetTop || 0) + 'px'" in JS
    assert "els.panel.style.bottom = 'auto'" in JS
    # Dong ban phim / dong modal: xoa inline style, ve layout CSS cu.
    assert "els.panel.style.height = ''" in JS
    assert "els.panel.style.top = ''" in JS
    assert "els.panel.style.bottom = ''" in JS
    # Lang nghe resize/scroll cua visualViewport (ban phim mo/dong,
    # xoay may), khong chi window resize.
    assert "vv.addEventListener('resize', syncMobileKeyboardViewport)" in JS
    assert "vv.addEventListener('scroll', syncMobileKeyboardViewport)" in JS
    # Chi ap dung khi modal mobile dang mo; tablet/desktop float giu nguyen.
    assert 'mb-chat-mobile-modal' in JS
    assert 'floatOpen' in JS


def test_no_regex_lookbehind_ios15():
    assert '(?<=' not in JS
    assert '(?<!' not in JS
