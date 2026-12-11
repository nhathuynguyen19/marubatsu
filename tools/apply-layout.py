#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chuyen 6 trang Marubatsu sang layout dung chung (assets/layout.js).

Moi trang: sidebar + header + bottom nav cu bi thay bang 3 placeholder
+ loi goi MarubatsuLayout.*(); code theme/collapse rieng cua tung trang
bi xoa (gio nam het trong layout.js). Chay lai duoc (idempotent o muc
placeholder: neu trang da chuyen thi bo qua).
"""
import os
import re
import shutil
import sys

FE = os.path.expanduser('~/workspace/marubatsu/frontend')
BACKUP = '/tmp/layout-backup'
PAGES = ['index.html', 'ngu-phap.html', 'kien-thuc-nen.html',
         'tra-cuu.html', 'bo-sung-tu-vung.html', 'bang-chu-cai.html']

SIDEBAR_PH = ('<div id="layout-sidebar"></div>'
              '<script>MarubatsuLayout.sidebar();</script>')
HEADER_PH = ('<div id="layout-header"></div>'
             '<script>MarubatsuLayout.header();</script>')
BOTTOMNAV_PH = ('<div id="layout-bottomnav"></div>'
                '<script>MarubatsuLayout.bottomNav();</script>')
LAYOUT_SCRIPT = '<script src="assets/layout.js"></script>'

# Khoi theme/collapse trong <script> cuoi trang: (bat dau, ket thuc-giu-lai).
THEME_SPANS = {
    'index.html': ('    /* Chủ đề sáng/tối',
                    '    /* Dropdown chung'),
    'ngu-phap.html': ('  // ---- Theme ----',
                       '  // ---- Lọc ngữ pháp: chip'),
    'kien-thuc-nen.html': None,  # ca script chi co theme+collapse -> xoa ca <script>
    'tra-cuu.html': ('  // ---- Theme toggle (sidebar + mobile) ----',
                      '  // ---- Top search filters this page too ----'),
    'bo-sung-tu-vung.html': ('  // ---- Theme toggle (sidebar + mobile) ----',
                              '  // ---- Top search: Enter thì sang trang Tra cứu ----'),
    'bang-chu-cai.html': ('  // ---- Theme toggle (sidebar + mobile) ----',
                           '  // ---- Top search: Enter thì sang trang Tra cứu ----'),
}


def must_find(s, pat, name, count=1):
    n = len(re.findall(pat, s, re.S))
    assert n == count, '%s: tim thay %d lan, can %d: %s' % (name, n, count, pat[:60])


def sub_once(s, pat, rep, name):
    must_find(s, pat, name, 1)
    return re.sub(pat, rep, s, count=1, flags=re.S)


def convert(fn):
    path = os.path.join(FE, fn)
    s = open(path, encoding='utf-8').read()
    if 'id="layout-sidebar"' in s:
        print('%s: da chuyen, bo qua' % fn)
        return
    orig = s

    # 1. Nap layout.js dong bo trong <head>, ngay sau meta viewport.
    s = sub_once(s, r'(<meta name="viewport"[^>]*>\n)',
                 r'\1' + LAYOUT_SCRIPT + '\n', fn + ': chen layout.js')

    # 2. Xoa bootstrap theme inline trong <head> (chi 3 trang sb-* co).
    boot = re.search(
        r"<script>\n\(function\(\)\{try\{var t=localStorage\.getItem\('marubatsu-theme'\);.*?\}\)\(\);\n</script>\n",
        s, re.S)
    if boot:
        s = s[:boot.start()] + s[boot.end():]
    else:
        assert fn in ('index.html', 'ngu-phap.html', 'kien-thuc-nen.html'), \
            fn + ': khong tim thay bootstrap head (la?)'

    # 3. Xoa CSS thu gon sidebar cu.
    if fn == 'index.html':
        # <style> con ca rule dropdown -> chi xoa 7 dong collapse.
        for line in [
            r'  body\.sidebar-collapsed aside#sidebar \{ width: 72px !important; \}\n',
            r'  body\.sidebar-collapsed \.side-label,\n',
            r'  body\.sidebar-collapsed \.side-sub-label,\n',
            r'  body\.sidebar-collapsed \.side-tagline,\n',
            r'  body\.sidebar-collapsed \.side-total \{ display: none !important; \}\n',
            r'  body\.sidebar-collapsed \.side-nav-item \{ justify-content: center; padding-left: 0; padding-right: 0; \}\n',
            r'  body\.sidebar-collapsed \.side-logo-text \{ display: none; \}\n',
            r'  body\.sidebar-collapsed \.side-theme-pill \{ justify-content: center; padding-left: 0; padding-right: 0; \}\n',
        ]:
            s = sub_once(s, line, '', fn + ': xoa dong collapse')
    elif fn in ('ngu-phap.html', 'kien-thuc-nen.html'):
        # <style> chi co collapse -> xoa ca khoi.
        s = sub_once(s, r'<style>\n(?:  body\.sidebar-collapsed[^\n]*\n)+</style>\n',
                     '', fn + ': xoa style collapse')
    else:
        # sb-*: giu rule html/body, chi xoa khoi @media sb-collapsed.
        # (dung [^\n]* thay .* vi re.S lam . khop ca xuong dong -> treo regex)
        s = sub_once(s, r'  @media \(min-width: 1024px\) \{\n(?:    [^\n]*\n)*?  \}\n',
                     '', fn + ': xoa media sb-collapsed')

    # 4. Sidebar cu -> placeholder.
    s = sub_once(s, r'<aside id="sidebar".*?</aside>', SIDEBAR_PH,
                 fn + ': thay sidebar')
    # 5. Header cu -> placeholder.
    s = sub_once(s, r'<header.*?</header>', HEADER_PH, fn + ': thay header')
    # 6. Bottom nav mobile cu -> placeholder.
    s = sub_once(s, r'<nav class="md:hidden fixed bottom-0.*?</nav>',
                 BOTTOMNAV_PH, fn + ': thay bottom nav')
    # 7. Cot noi dung kieu sb-* (fixed sidebar + margin) -> kieu flex chung.
    if fn in ('tra-cuu.html', 'bo-sung-tu-vung.html', 'bang-chu-cai.html'):
        s = sub_once(
            s,
            r'<div id="maincol" class="flex-1 flex flex-col min-w-0 md:ml-\[72px\] lg:ml-\[232px\] pb-24 md:pb-0">',
            '<div class="flex-1 flex flex-col min-w-0">',
            fn + ': doi maincol')

    # 8. Xoa khoi theme/collapse trong script cuoi trang.
    span = THEME_SPANS[fn]
    if span is None:
        # kien-thuc-nen: ca <script> chi co theme+collapse.
        s = sub_once(s, r'<script>\n\(function \(\) \{\n  // ---- Theme ----.*?\}\)\(\);\n</script>\n',
                     '', fn + ': xoa ca script theme')
    else:
        start, end = span
        i = s.find(start)
        j = s.find(end, i)
        assert i != -1 and j != -1 and j > i, fn + ': khong tim thay khoi theme'
        assert s.count(start) == 1 and s.count(end) == 1, fn + ': marker theme lap lai'
        s = s[:i] + s[j:]

    # 9. Don comment cu cua sidebar/header (neu con).
    for pat in [r'<!-- =+ SIDEBAR.*?-->\n',
                r'<!-- Top bar -->\n',
                r'<!-- =+ CỘT NỘI DUNG =+ -->\n',
                r'<!-- =+ MAIN COLUMN =+ -->\n']:
        s = re.sub(pat, '', s, flags=re.S)

    # Kiem tra cuoi.
    assert 'themeToggleTop' not in s, fn + ': con sot themeToggleTop'
    assert 'sb-collapsed' not in s, fn + ': con sot sb-collapsed'
    assert 'marubatsu-theme' not in s, fn + ': con sot code theme rieng'
    assert 'layout.js' in s and 'layout-sidebar' in s \
        and 'layout-header' in s and 'layout-bottomnav' in s, fn + ': thieu placeholder'
    assert 'tab-shell.js' in s, fn + ': mat tab-shell.js'
    assert 'assets/fonts.css' in s and 'assets/app.css' in s, fn + ': mat CSS'
    assert s != orig
    open(path, 'w', encoding='utf-8').write(s)
    print('%s: OK (%d -> %d bytes)' % (fn, len(orig), len(s)))


def main():
    os.makedirs(BACKUP, exist_ok=True)
    for fn in PAGES:
        dst = os.path.join(BACKUP, fn)
        if not os.path.exists(dst):  # giu ban backup goc, khong ghi de
            shutil.copy2(os.path.join(FE, fn), dst)
    for fn in PAGES:
        convert(fn)
    print('backup o', BACKUP)


if __name__ == '__main__':
    main()
