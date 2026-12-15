#!/usr/bin/env python3
"""Build cac trang .html phuc vu tu src/ (layout + partials + content).

Kien truc (anh chi 10/12):
  frontend/src/layout.html            — khung trang (header, footer, sidebar,
                                        tabbar, o content la block) — CHI
                                        dung cho trang chinh (Hoc, Tra cuu,
                                        Bo sung, Bang chu cai, Home, Profile
                                        + Ngu phap/Kien thuc nen thuoc nhom
                                        Hoc).
  frontend/src/layout-standalone.html — khung trang doc lap (KHONG sidebar/
                                        header/tabbar/footer, KHONG layout.js)
                                        — dung cho trang login, dang ky, quen/
                                        dat lai mat khau, admin, 404 (anh dan
                                        10/12 ~12:00: cac trang nay mo trang
                                        rieng, doc lap). Theme bootstrap nho
                                        nam inline trong <head> (cung key
                                        'marubatsu-theme'); SW van dang ky
                                        qua sw-register.js.
  frontend/src/partials/*.html        — muc tai su dung (sidebar, header,
                                        bottomnav, footer, page-header,
                                        dropdown, buttons)
  frontend/src/content/<slug>/index.html — block content cua tung trang/tab
                                        (title, head, content, modals, scripts)
                                        (moi tab 1 thu muc, index.html la content)

Cach dung:  python3 tools/build-pages.py
  Doc src/layout.html (+ layout-standalone.html), nap partials, ghep content
  tung trang, ghi ra frontend/<ten-file>.html. File build co dong dau
  "DO NOT EDIT" — sua o src/, khong sua truc tiep file build.

Co che:
  - Slot trong layout: @@TITLE@@ @@HEAD@@ @@SIDEBAR@@ @@HEADER@@
    @@CONTENT@@ @@FOOTER@@ @@BOTTOMNAV@@ @@SCRIPTS@@.
  - Section trong file content, mo dau bang comment:
      <!-- @@TITLE@@ -->...  <!-- @@HEAD@@ -->...  <!-- @@CONTENT@@ -->...
      <!-- @@MODALS@@ -->... <!-- @@SCRIPTS@@ -->...
    (MODALS hien chua co trang nao dung rieng; de san cho sau.)
  - Include partial trong content: <!-- @include:partials/ten.html -->
    Tham so cho partial: <!-- @param TEN: gia tri --> (thay @@TEN@@).
    Include rieng co the ghi de tham so: <!-- @include:partials/x.html |
    TEN: gia tri | TEN2: gia tri2 --> (chi ap cho include do, de dung
    cung partial nhieu lan trong 1 file voi gia tri khac nhau; gia tri
    viet tren 1 dong, co the chua '>' va ':' — build doc toi ' -->'.
  - Partial dropdown (partials/dropdown.html) — dung chung cho tab Hoc
    (compact) va Tra cuu (lon). Tham so (gia tri KHONG co dau cach dau,
    khoang cach nam trong template cua partial):
      DROPDOWN_WRAPPER_CLASS, DROPDOWN_WRAPPER_ATTRS (vd "data-dropdown"),
      DROPDOWN_BTN_ID_ATTR (vd 'id="filterBtn"'), DROPDOWN_BTN_ARIA,
      DROPDOWN_BTN_ATTRS (vd "disabled"), DROPDOWN_BTN_CLASS,
      DROPDOWN_LABEL_ID_ATTR, DROPDOWN_LABEL_CLASS, DROPDOWN_LABEL,
      DROPDOWN_CHEVRON_CLASS, DROPDOWN_MENU_TAG ("div" hay "ul"),
      DROPDOWN_MENU_ID_ATTR, DROPDOWN_MENU_CLASS, DROPDOWN_ITEMS
      (HTML cac muc, 1 dong; khoang trang giua cac muc khong anh huong
      hien thi vi cac muc deu full-width).
  - Nav active: partial sidebar/bottomnav de link o trang thai idle kem
    data-nav="<id>"; build thay lop idle bang lop active cho trang dang
    build (id lay theo bang PAGES). Nhom Hoc (vocab/grammar/foundations)
    kich hoat ca muc cha "study-parent".
"""
import html as html_lib
import os
import re
import sys
import json

from jinja2 import Environment, FileSystemLoader, StrictUndefined

# Hash JS/CSS/font theo noi dung (muc cache 2, anh chot 11/12): build-pages.py
# doi tham chieu assets/<ten goc> sang assets/<ten>.<hash12>.<ext> theo
# manifest do tools/hash-assets.py sinh (tools/asset-hashes.json). Neu chua
# chay hash-assets.py (khong co manifest) thi giu ten goc — build van chay,
# chi mat loi cache vinh vien. Thu tu build dung: hash-assets.py TRUOC
# build-pages.py (hash-assets.py sinh manifest + file hash; build-pages.py
# dung manifest de viet ten hash vao HTML).
def load_asset_hashes():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'asset-hashes.json')
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


ASSET_HASHES = load_asset_hashes()


def apply_asset_hashes(html):
    if not ASSET_HASHES:
        return html
    for orig, hashed in ASSET_HASHES.items():
        html = html.replace('assets/' + orig, 'assets/' + hashed)
    return html

HERE = os.path.dirname(os.path.abspath(__file__))
FE = os.path.join(HERE, '..', 'frontend')
SRC = os.path.join(FE, 'src')
PARTIALS = os.path.join(SRC, 'partials')
CONTENT = os.path.join(SRC, 'content')

# slug -> (file dich, page id dung cho nav active)
PAGES = {
    'study': ('index.html', 'vocab'),
    'grammar': ('ngu-phap.html', 'grammar'),
    'foundations': ('kien-thuc-nen.html', 'foundations'),
    'lookup': ('tra-cuu.html', 'lookup'),
    'add-words': ('bo-sung-tu-vung.html', 'add-words'),
    'kana': ('bang-chu-cai.html', 'kana'),
    'chatbot': ('chatbot.html', 'chatbot'),
    'kanji': ('kanji.html', 'kanji'),
    'ranking': ('xep-hang.html', 'ranking'),
    'home': ('home.html', 'home'),
    'login': ('dang-nhap.html', 'login'),
    'register': ('dang-ky.html', 'register'),
    'forgot-password': ('quen-mat-khau.html', 'forgot-password'),
    'reset-password': ('dat-lai-mat-khau.html', 'reset-password'),
    'verify-email': ('xac-minh-email.html', 'verify-email'),
    'profile': ('ho-so.html', 'profile'),
    'admin': ('quan-tri.html', 'admin'),
    'privacy-policy': ('chinh-sach-bao-mat.html', 'privacy-policy'),
    'terms-of-use': ('dieu-khoan-su-dung.html', 'terms-of-use'),
    'gioi-thieu': ('gioi-thieu.html', 'gioi-thieu'),
    '404': ('404.html', '404'),
}

STUDY_GROUP = {'vocab', 'grammar', 'foundations', 'kanji', 'kana'}

# 12 view tab-shell (khop VIEWS trong assets/tab-shell.js): xuat them
# ban content-only (chi main + head rieng + modals + scripts trang,
# khong layout/sidebar/header/bottomnav) vao frontend/content-only/
# de shell dung chung thay content khi chuyen tab (quyet dinh 12/12).
CONTENT_ONLY_SLUGS = (
    'home', 'study', 'grammar', 'foundations', 'kanji', 'ranking',
    'lookup', 'add-words', 'kana', 'chatbot', 'admin', 'profile',
)
CONTENT_ONLY_DIR = os.path.join(FE, 'content-only')

# Trang auth (login, dang ky, quen/dat lai mat khau, admin, 404): tu 10/12
# anh dinh chinh — tren MOBILE dung layout chung (header + tab bar +
# footer), chi tren DESKTOP moi mo trang rieng (khong layout chung).
# Thuc hien bang 1 layout chung + lop body `page-auth`: CSS an sidebar/
# header/footer tren desktop (md tro len), hien lai tren mobile.
# Khong dung layout doc lap rieng nua (layout-standalone.html giu lai
# phong khi can, khong dung trong build).
AUTH_PAGES = {'login', 'register', 'forgot-password', 'reset-password',
              'verify-email', '404'}

# Trang landing doc lap (Chu tich duyet mock A 14:57 13/12): /gioi-thieu
# dung layout-landing.html (header landing gon + footer + modal Gop y),
# KHONG sidebar/tabbar mobile/header app. Counts dong/SEO/OG giu nguyen.
STANDALONE_PAGES = {'gioi-thieu'}
# (Admin da ve layout chung tu 10/12 — giam doc giao: huy quyet dinh doc lap
# 12:00 rieng cho Admin; Admin dung layout chung nhu trang chinh, khong con
# lop body page-auth nua. Login/register/forgot/reset/404 van doc lap.)

# Lop nav (giong het layout.js cu — chi doi cho o build, khong doi giao dien).
NAV_IDLE = (' text-[#374151] dark:text-[#D1D5DB] hover:bg-[#F1F3F5] '
            'dark:hover:bg-[#1F1F1F] text-sm')
NAV_ACTIVE = (' bg-[#DCE4F0] dark:bg-[#33415E] text-brand dark:text-white '
              'font-semibold text-sm')
NAV_ACTIVE_PARENT = (' bg-brand-soft dark:bg-[#2A3448] text-brand '
                     'dark:text-[#B9C8E2] font-semibold text-sm')
BNAV_IDLE = ('flex flex-col items-center gap-0.5 py-1.5 rounded-xl '
             'text-gray-500 dark:text-gray-400')
BNAV_ACTIVE = ('flex flex-col items-center gap-0.5 py-1.5 rounded-xl '
               'bg-[#E3E9F2] dark:bg-[#2F4B7C] text-[#2F4B7C] '
               'dark:text-white font-semibold')

HEADER = ('<!-- DO NOT EDIT — file nay do tools/build-pages.py sinh ra tu '
          'frontend/src/ (layout + partials + content). Sua o src/, roi chay '
          'lai build. -->\n')


def make_jinja_env():
    """Jinja2 chi dung luc build (giai doan 1, 15/12/2026).

    StrictUndefined: bien thieu la loi build ngay, khong lot trang rong.
    autoescape tat co chu dich: moi gia tri truyen vao la HTML da soan
    san trong frontend/src/ (layout/partials/content do doi viet), khong
    phai du lieu nguoi dung; bat autoescape se escape toan bo HTML.
    keep_trailing_newline giu dau ra giong het tung byte nhu he ghep cu.
    """
    return Environment(
        loader=FileSystemLoader(SRC),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )


JINJA_ENV = make_jinja_env()

# Slot @@TEN@@ trong layout (giai doan 1 van o src) -> bien Jinja ten
# thuong. Giai doan 2 layout thanh base template block/include that.
_LAYOUT_SLOTS = (
    'TITLE', 'HEAD', 'BODY_CLASS', 'SIDEBAR', 'HEADER',
    'HEADER_LANDING', 'FOOTER', 'BOTTOMNAV', 'FEEDBACK_MODAL',
    'CONTENT', 'SCRIPTS',
)


def render_layout(layout, **context):
    source = layout
    for slot in _LAYOUT_SLOTS:
        source = source.replace('@@%s@@' % slot,
                                '{{ %s }}' % slot.lower())
    return JINJA_ENV.from_string(source).render(**context)


def read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def parse_content(text, slug):
    """Cat file content thanh cac section theo comment @@TEN@@."""
    parts = re.split(r'<!-- @@([A-Z]+)@@ -->', text)
    # parts: ['', 'TITLE', '...', 'HEAD', '...', ...]
    sections = {}
    for i in range(1, len(parts) - 1, 2):
        sections[parts[i]] = parts[i + 1].strip('\n')
    for need in ('TITLE', 'CONTENT', 'SCRIPTS'):
        if need not in sections:
            raise ValueError('%s: thieu section %s' % (slug, need))
    sections.setdefault('HEAD', '')
    sections.setdefault('MODALS', '')
    return sections


def apply_includes(text, params):
    """Thay <!-- @include:partials/x.html --> bang noi dung partial (da thay
    @@PARAM@@ theo cac dong <!-- @param TEN: gia tri --> trong file).
    Include rieng co the ghi de tham so: <!-- @include:partials/x.html |
    TEN: gia tri | TEN2: gia tri2 --> (tham so rieng chi ap cho include do,
    de dung cung partial nhieu lan trong 1 file voi gia tri khac nhau)."""
    def repl(m):
        name = m.group(1).strip()
        local = dict(params)
        if m.group(2):
            for part in m.group(2).split('|'):
                if ':' not in part:
                    continue
                key, val = part.split(':', 1)
                local[key.strip()] = val.strip()
        partial = read(os.path.join(PARTIALS, name))
        for key, val in local.items():
            partial = partial.replace('@@%s@@' % key, val)
        # Tham so chua dat thi de trong (tranh ro token ra trang build).
        partial = re.sub(r'@@[A-Z_]+@@', '', partial)
        return partial
    return re.sub(r'<!-- @include:partials/([^>|]+?)(?:\|(.*?))? -->', repl, text)


def collect_params(text):
    params = {}
    for m in re.finditer(r'<!-- @param ([A-Z_]+): (.*?) -->', text):
        params[m.group(1)] = m.group(2).strip()
    text = re.sub(r'<!-- @param [A-Z_]+: .*? -->\n?', '', text)
    return params, text


def mark_nav(html, page_id):
    """Doi lop idle -> active cho link nav cua trang dang build."""
    in_study = page_id in STUDY_GROUP

    def swap_anchor(match):
        tag = match.group(0)
        nav = match.group(1)
        if nav == 'study-parent':
            if not in_study:
                return tag
            return tag.replace(NAV_IDLE, NAV_ACTIVE_PARENT)
        if nav != page_id:
            return tag
        return tag.replace(NAV_IDLE, NAV_ACTIVE)

    # Sidebar: the mo <a|button ... data-nav="..." ...> (chi the mo).
    # Tab Hoc (study-parent) la <button> (khong href, chi dong/mo nhom),
    # cac muc con van la <a> — regex phai khop ca 2 the.
    html = re.sub(r'<(?:a|button)[^>]*data-nav="([^"]+)"[^>]*>', swap_anchor, html)

    # Bottom nav: ca khoi <a|button ...>...</a|button> (can doi ca aria + nhan).
    # Tab Hoc (study-parent) la <button>, cac tab khac la <a>.
    def swap_bnav(m):
        block = m.group(0)
        nav = m.group(2)
        active = (nav == 'study-parent' and in_study) or nav == page_id
        if not active:
            return block
        block = block.replace(BNAV_IDLE, BNAV_ACTIVE, 1)
        # Them aria-current="page" sau href="..." (chi <a> moi co href).
        block = re.sub(r'(<a href="[^"]+")', r'\1 aria-current="page"', block, count=1)
        # Nhan active bo font-medium.
        block = block.replace(
            '<span class="whitespace-nowrap text-[11px] font-medium">',
            '<span class="whitespace-nowrap text-[11px]">', 1)
        return block
    html = re.sub(r'<(a|button)[^>]*data-nav="([^"]+)"[^>]*>.*?</\1>',
                  swap_bnav, html, flags=re.S)
    return html


def build_one(slug, layout, partials):
    out_name, page_id = PAGES[slug]
    text = read(os.path.join(CONTENT, slug, 'index.html'))
    params, text = collect_params(text)
    sections = parse_content(text, slug)
    content = apply_includes(sections['CONTENT'], params)
    modals = apply_includes(sections['MODALS'], params)
    scripts = sections['SCRIPTS']
    head = sections['HEAD']
    is_auth = slug in AUTH_PAGES
    footer = partials['footer']
    if slug in STANDALONE_PAGES:
        # Landing khong tabbar: bo dem pb-24; khong trung link Gioi thieu
        # trong footer cua chinh trang gioi thieu.
        footer = footer.replace('pt-5 pb-24 md:pb-8', 'pt-5 pb-8')
        footer = re.sub(r'\s*<a id="footerGioiThieuLink"[^>]*>.*?</a>', '', footer)
    html = render_layout(
        layout,
        title=sections['TITLE'].strip(),
        head=head,
        body_class=' page-auth' if is_auth else '',
        sidebar=partials['sidebar'],
        header=partials['header'],
        header_landing=partials['header-landing'],
        footer=footer,
        bottomnav=partials['bottomnav'],
        feedback_modal=partials['feedback-modal'],
        content=content,
        scripts=(modals + '\n' + scripts).strip('\n')
        if (modals or scripts) else '',
    )
    html = mark_nav(html, page_id)
    leftover = re.findall(r'@@[A-Z_]+@@', html)
    if leftover:
        raise ValueError('%s: con slot chua thay: %s' % (slug, sorted(set(leftover))))
    html = apply_asset_hashes(html)
    return HEADER + html


def build_content_only(slug):
    """Fragment content-only cho 1 view: head rieng + main + modals +
    scripts trang (bo the tab-shell.js vi shell da nap san)."""
    text = read(os.path.join(CONTENT, slug, 'index.html'))
    params, text = collect_params(text)
    sections = parse_content(text, slug)
    content = apply_includes(sections['CONTENT'], params)
    modals = apply_includes(sections['MODALS'], params)
    scripts = re.sub(
        r'<script[^>]*src="assets/tab-shell\.js"[^>]*></script>\s*',
        '', sections['SCRIPTS'])
    title = html_lib.escape(sections['TITLE'].strip(), quote=True)
    fragment = JINJA_ENV.from_string(
        '<div data-content-only="{{ slug }}" data-title="{{ title }}">\n'
        '{{ head }}\n'
        '{{ content }}\n'
        '{% if modals %}{{ modals }}\n{% endif %}'
        '{{ scripts }}\n</div>\n'
    ).render(
        slug=slug, title=title,
        head=sections['HEAD'].strip('\n'),
        content=content.strip('\n'),
        modals=modals.strip('\n') if modals.strip() else '',
        scripts=scripts.strip('\n'),
    )
    leftover = re.findall(r'@@[A-Z_]+@@', fragment)
    if leftover:
        raise ValueError('%s content-only: con slot chua thay: %s'
                         % (slug, sorted(set(leftover))))
    return HEADER + apply_asset_hashes(fragment)


def main():
    layout = read(os.path.join(SRC, 'layout.html'))
    layout_landing = read(os.path.join(SRC, 'layout-landing.html'))
    partials = {}
    for name in ('sidebar', 'header', 'header-landing', 'bottomnav',
                 'footer', 'feedback-modal'):
        partials[name] = read(os.path.join(PARTIALS, name + '.html')).strip('\n')
    # Modal Gop y tach partial rieng: trang app gan sau sidebar (vi tri cu),
    # landing gan qua slot @@FEEDBACK_MODAL@@ trong layout-landing.
    partials['sidebar'] = partials['sidebar'] + '\n\n' + partials['feedback-modal']
    for slug in sorted(PAGES):
        out_name, _ = PAGES[slug]
        html = build_one(slug, layout_landing if slug in STANDALONE_PAGES
                         else layout, partials)
        with open(os.path.join(FE, out_name), 'w', encoding='utf-8') as fh:
            fh.write(html)
        tag = ('landing' if slug in STANDALONE_PAGES else
               'auth   ' if slug in AUTH_PAGES else 'chung  ')
        print('%-24s <- src/content/%s/index.html [%s] (%d byte)' % (out_name, slug, tag, len(html)))
    os.makedirs(CONTENT_ONLY_DIR, exist_ok=True)
    for slug in CONTENT_ONLY_SLUGS:
        fragment = build_content_only(slug)
        with open(os.path.join(CONTENT_ONLY_DIR, slug + '.html'),
                  'w', encoding='utf-8') as fh:
            fh.write(fragment)
        print('content-only/%-16s (%d byte)' % (slug + '.html', len(fragment)))
    print('xong, %d trang + %d content-only' % (len(PAGES), len(CONTENT_ONLY_SLUGS)))


if __name__ == '__main__':
    main()
