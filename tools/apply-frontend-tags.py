"""Gan lai cac the can thiet cho frontend Marubatsu (idempotent — chay lai an toan).
- Thay Tailwind Play CDN + tailwind.config inline + Google Fonts bang CSS local
  (assets/fonts.css + assets/app.css). Giu nguyen script chong nhap nhay theme.
- Dam bao co <script src="assets/tab-shell.js" defer></script> truoc </body> (moi trang).
- Rieng index.html: them <script src="assets/offline-data.js" defer></script> truoc tab-shell.js.
Chay: python3 ~/workspace/marubatsu/tools/apply-frontend-tags.py
Dung de gan lai sau moi lan Sửa UI viet lai file (vd index.html).
"""
import os, re

FE = '/home/hatch/workspace/marubatsu/frontend'
PAGES = ['index.html', 'ngu-phap.html', 'kien-thuc-nen.html',
         'tra-cuu.html', 'bo-sung-tu-vung.html', 'bang-chu-cai.html']
CSS_LINKS = ('<link rel="stylesheet" href="assets/fonts.css">\n'
             '<link rel="stylesheet" href="assets/app.css">')
CDN = re.compile(r'<script\s+src="https://cdn\.tailwindcss\.com"></script>\s*', re.I)
CONFIG = re.compile(r'<script>\s*tailwind\.config\s*=.*?</script>\s*', re.S)
GFONTS = re.compile(r'<link[^>]*fonts\.(googleapis|gstatic)\.com[^>]*>\s*', re.I)

for name in PAGES:
    p = os.path.join(FE, name)
    s = open(p, encoding='utf-8').read()
    orig = s
    # 1. CDN -> CSS local (chi 1 lan; neu da co app.css thi chi xoa CDN)
    if 'assets/app.css' not in s:
        s, n = CDN.subn(CSS_LINKS + '\n', s, count=1)
        if n == 0:
            print(name, ': KHONG thay CDN (can xem tay)');
    else:
        s = CDN.sub('', s)
    # 2. xoa khoi config inline + link Google Fonts
    s = CONFIG.sub('', s)
    s = GFONTS.sub('', s)
    # 3. the script truoc </body>
    tags = ''
    if name == 'index.html' and 'assets/offline-data.js' not in s:
        tags += '<script src="assets/offline-data.js" defer></script>\n'
    if 'assets/tab-shell.js' not in s:
        tags += '<script src="assets/tab-shell.js" defer></script>\n'
    if tags:
        s = s.replace('</body>', tags + '</body>', 1)
    if s != orig:
        open(p, 'w', encoding='utf-8').write(s)
        print(name, ': da cap nhat')
    else:
        print(name, ': khong doi')
