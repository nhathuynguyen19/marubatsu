"""Chu tich bao 10:07 15/12/2026: thanh tim kiem mobile bam vao bi zoom.

Cung nguyen nhan #715: iOS Safari tu zoom khi focus o nhap co
font-size < 16px va giu muc zoom sau khi dong ban phim. Ra toan bo
thanh tim kiem: Tra cuu/Ngu phap/Kanji/Kien thuc nen da 16px o
mobile nhung tut 14-15px tu sm/md (tablet van zoom); Ghi chep 14px,
Admin Kho/Tai khoan/Ngu phap 15px, loc context_id Gop y 14px moi co.
Bang chu cai khong co thanh tim kiem.

Sua: mot rule CSS theo ID trong tools/input.css (va ban app.css da
bien dich) nang font len 16px o max-width:1023px (mobile + tablet),
desktop giu nguyen. Khong khoa zoom bang viewport.
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), '..')

SEARCH_IDS = [
    'pageSearch',            # Tra cuu tu vung
    'grammarSearch',         # Ngu phap
    'kanjiSearch',           # Kanji
    'foundationsSearch',     # Kien thuc nen
    'listSearch',            # Ghi chep
    'wordSearchInput',       # Admin Kho
    'searchInput',           # Admin Tai khoan
    'grammarSearchInput',    # Admin Ngu phap
    'feedbackContextIdFilter',  # Admin Gop y loc context_id
]


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


def _search_rule(css):
    m = re.search(r'@media \(max-width: 1023px\) \{\s*([^{}]*)\{\s*'
                  r'font-size: 16px;?\s*\}\s*\}', css)
    assert m, 'thieu rule @media (max-width: 1023px) font-size:16px cho o tim kiem'
    return m.group(1)


def test_every_search_input_is_16px_on_mobile_and_tablet():
    for css in (_read('tools', 'input.css'),
                _read('frontend', 'assets', 'app.css')):
        selectors = _search_rule(css)
        for sid in SEARCH_IDS:
            assert '#' + sid in selectors, sid + ' chua duoc nang font 16px'


def test_no_search_input_left_out_of_the_rule():
    # Quet source: moi o input tim kiem/loc phai nam trong danh sach
    # SEARCH_IDS, de o tim kiem moi sau nay khong lot lai loi zoom.
    found = set()
    src = os.path.join(ROOT, 'frontend', 'src')
    for base, _dirs, files in os.walk(src):
        for name in files:
            if not name.endswith('.html'):
                continue
            html = open(os.path.join(base, name), encoding='utf-8').read()
            for tag in re.findall(r'<input\b[^>]*>', html, re.S):
                idm = re.search(r'id="([^"]+)"', tag)
                if not idm:
                    continue
                placeholder = re.search(r'placeholder="([^"]*)"', tag)
                label = re.search(r'aria-label="([^"]*)"', tag)
                text = ' '.join(x.group(1) for x in (placeholder, label) if x)
                if ('type="search"' in tag or text.startswith('Tìm')
                        or text.startswith('Lọc')):
                    found.add(idm.group(1))
    assert found == set(SEARCH_IDS), (
        'o tim kiem trong source khac danh sach rule: '
        + str(sorted(found ^ set(SEARCH_IDS))))


def test_zoom_not_locked_by_viewport():
    layout = _read('frontend', 'src', 'layout.html')
    assert 'user-scalable=no' not in layout
    assert 'maximum-scale' not in layout
    assert 'width=device-width, initial-scale=1.0' in layout
