#!/usr/bin/env python3
"""Tach cac trang .html hien tai thanh file content nguon cho build-pages.py.

Moi trang duoc tach thanh:
  <!-- @@TITLE@@ -->...        (noi dung <title>)
  <!-- @@HEAD@@ -->...         (CSS rieng cua trang + head phu, VD <style>, meta referrer)
  <!-- @@CONTENT@@ -->...      (khoi <main>...</main>)
  <!-- @@MODALS@@ -->...       (khoi modal rieng, neu co — hien chua co trang nao tach rieng)
  <!-- @@SCRIPTS@@ -->...      (cac <script> sau bottomnav, toi </body>)

Ghi ra frontend/src/content/<slug>/index.html. Chi chay 1 lan khi chuyen doi;
sau do sua truc tiep file src/content, khong sua file build.
"""
import os
import re
import sys

FE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'frontend')
# Thu muc dich LUON la src/content cua frontend that (khong doi theo nguon doc).
OUT = os.path.join(FE, 'src', 'content')
# Cho phep tach lai tu ban backup: python3 extract-content.py /tmp/pages-backup-before-build
if len(sys.argv) > 1:
    FE = sys.argv[1]

# Ten file dich -> slug content. 404 dung slug '404'.
PAGES = {
    'index.html': 'study',
    'ngu-phap.html': 'grammar',
    'kien-thuc-nen.html': 'foundations',
    'tra-cuu.html': 'lookup',
    'bo-sung-tu-vung.html': 'add-words',
    'bang-chu-cai.html': 'kana',
    'home.html': 'home',
    'dang-nhap.html': 'login',
    'dang-ky.html': 'register',
    'quen-mat-khau.html': 'forgot-password',
    'dat-lai-mat-khau.html': 'reset-password',
    'xac-thuc-email.html': 'verify-email',
    'ho-so.html': 'profile',
    'quan-tri.html': 'admin',
    '404.html': '404',
}

# Cac dong head chung (nam trong layout.html, khong dua vao HEAD rieng).
COMMON_HEAD = [
    '<meta charset="UTF-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
    '<script src="assets/layout.js"></script>',
    '<link rel="icon" type="image/png" href="assets/img/icon-marubatsu-64.png">',
    '<link rel="stylesheet" href="assets/fonts.css">',
    '<link rel="stylesheet" href="assets/app.css">',
]


def extract(fname):
    text = open(os.path.join(FE, fname), encoding='utf-8').read()
    # TITLE
    m = re.search(r'<title>(.*?)</title>', text, re.S)
    title = m.group(1).strip() if m else ''
    # HEAD: noi dung trong <head> tru cac dong chung + <title>.
    hm = re.search(r'<head>(.*?)</head>', text, re.S)
    head = ''
    if hm:
        head = hm.group(1)
        for line in COMMON_HEAD:
            head = head.replace(line, '')
        head = re.sub(r'<title>.*?</title>', '', head, flags=re.S)
        head = head.strip('\n')
        # Bo cac dong trong thua o dau/cuoi, giu nguyen noi dung con lai.
        head = '\n'.join(ln for ln in head.split('\n') if ln.strip() != '')
        head = head.strip()
    # CONTENT: khoi <main ...>...</main> (lay ca comment "Noi dung chinh" truoc no).
    cm = re.search(r'(<!-- Nội dung chính -->\s*)?(<main\b.*?</main>)', text, re.S)
    content = ''
    if cm:
        content = (cm.group(1) or '') + cm.group(2)
        content = content.strip()
    else:
        raise ValueError('%s: khong tim thay <main>' % fname)
    # MODALS: HTML nam giua dong bottomnav placeholder va <script> dau tien
    # (cac khoi modal dung rieng, VD wordModal/deleteModal/kanaModal).
    # Footer o doan nay (neu co) da bi layout thay the nen khong lay.
    bnav = text.find('layout-bottomnav')
    if bnav < 0:
        raise ValueError('%s: khong tim thay bottomnav' % fname)
    bnav_line_end = text.find('\n', bnav)
    # <script> dau tien SAU dong bottomnav (dong bottomnav tu no da chua 1
    # <script> goi bottomNav() nen phai tim tu sau xuong dong do).
    first_script = text.find('<script', bnav_line_end)
    modals = ''
    if first_script > bnav_line_end:
        seg = text[bnav_line_end:first_script]
        # Bo dong placeholder bottomnav (neu con sot) + comment thua.
        seg = re.sub(r'<div id="layout-bottomnav"></div><script>MarubatsuLayout\.bottomNav\(\);</script>', '', seg)
        seg = seg.strip()
        if seg:
            modals = seg
    # SCRIPTS: moi <script ...>...</script> sau dong bottomnav placeholder.
    tail = text[bnav:]
    scripts = re.findall(r'<script\b.*?</script>', tail, re.S)
    # Bo script goi MarubatsuLayout.bottomNav() (layout moi khong con placeholder).
    scripts = [s for s in scripts
               if 'MarubatsuLayout.bottomNav' not in s]
    scripts_txt = '\n'.join(s.strip() for s in scripts)
    return title, head, content, modals, scripts_txt


def main():
    os.makedirs(OUT, exist_ok=True)
    for fname, slug in sorted(PAGES.items()):
        title, head, content, modals, scripts = extract(fname)
        out = []
        out.append('<!-- @@TITLE@@ -->%s' % title)
        out.append('<!-- @@HEAD@@ -->')
        if head:
            out.append(head)
        out.append('<!-- @@CONTENT@@ -->')
        out.append(content)
        out.append('<!-- @@MODALS@@ -->')
        if modals:
            out.append(modals)
        out.append('<!-- @@SCRIPTS@@ -->')
        if scripts:
            out.append(scripts)
        os.makedirs(os.path.join(OUT, slug), exist_ok=True)
        open(os.path.join(OUT, slug, 'index.html'), 'w', encoding='utf-8').write(
            '\n'.join(out) + '\n')
        print('%-24s -> src/content/%s/index.html (title=%r, head=%d chu, content=%d chu, modals=%d chu, scripts=%d khoi)'
              % (fname, slug, title, len(head), len(content), len(modals), scripts.count('<script')))
    print('xong, %d file content' % len(PAGES))


if __name__ == '__main__':
    main()
