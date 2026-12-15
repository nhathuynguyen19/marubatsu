#!/usr/bin/env python3
"""Build cac trang .html phuc vu tu src/ bang Jinja2 luc build.

Kien truc (Jinja2 3 giai doan, Chu tich lenh 21:08 15/12/2026):
  frontend/src/layout.html            — base template trang chinh
                                        (block title/head/body_class/
                                        content/modals/scripts, include
                                        sidebar/header/footer/bottomnav/
                                        feedback-modal).
  frontend/src/layout-landing.html    — base template landing /gioi-thieu
                                        (header-landing + footer +
                                        feedback-modal, khong sidebar/
                                        tabbar).
  frontend/src/partials/*.html        — include (sidebar, header,
                                        bottomnav, footer, feedback-modal,
                                        header-landing, kanji-modal) va
                                        macro dung chung co tham so
                                        (dropdown, btn-*, page-header*).
  frontend/src/content/<slug>/index.html — template con extends layout,
                                        ghi de block title/head/content/
                                        modals/scripts; import macro o dau
                                        file khi dung.

Cach dung:  python3 tools/build-pages.py
  (can Jinja2 tu requirements-build.txt, chi luc build khong runtime)
  Render tung content template, ghi ra frontend/<ten-file>.html, xuat
  them 12 fragment content-only tu block head/content/modals/scripts.
  File build co dong dau "DO NOT EDIT" — sua o src/, khong sua truc
  tiep file build. Thu tu build: hash-assets -> build-pages -> gen-sw.

Co che:
  - Environment StrictUndefined, autoescape tat co chu dich (HTML da
    soan san trong src, khong phai du lieu nguoi dung),
    keep_trailing_newline de dau ra giu nguyen tung byte.
  - Macro dropdown(partials/dropdown.html) schema day du: wrapper_class,
    wrapper_attrs, btn_id_attr, btn_aria, btn_attrs, btn_class,
    label_id_attr, label_class, label, chevron_class, menu_tag (mac
    dinh div), menu_id_attr, menu_class, items. Thieu tham so mac dinh
    rong. Gia tri attr co the bat dau bang dau cach khi can (vd
    btn_id_attr=' id="courseBtn"').
  - Macro button: btn_primary/btn_secondary(href, label, id_attr),
    btn_submit(label, id_attr), btn_block/btn_primary_sm(href, label);
    page_header(title, subtitle, subtitle_id_attr),
    page_header_card(title, subtitle), page_title(title).
  - Nav active truyen bien page_id/in_study vao sidebar/bottomnav
    (lop active + aria-current), footer truyen bien standalone.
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



def read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()






def _page_context(slug):
    _out_name, page_id = PAGES[slug]
    return {
        # Mac dinh block layout khi content khong ghi de (body_class);
        # title/head/content/scripts do block content cung cap.
        'title': '', 'head': '', 'content': '', 'scripts': '',
        'body_class': ' page-auth' if slug in AUTH_PAGES else '',
        'page_id': page_id,
        'in_study': page_id in STUDY_GROUP,
        'standalone': slug in STANDALONE_PAGES,
        'nav_idle': NAV_IDLE, 'nav_active': NAV_ACTIVE,
        'nav_active_parent': NAV_ACTIVE_PARENT,
        'bnav_idle': BNAV_IDLE, 'bnav_active': BNAV_ACTIVE,
    }


def build_one(slug):
    template = JINJA_ENV.get_template('content/%s/index.html' % slug)
    html = template.render(**_page_context(slug))
    leftover = re.findall(r'@@[A-Z_]+@@', html)
    if leftover:
        raise ValueError('%s: con slot chua thay: %s' % (slug, sorted(set(leftover))))
    return HEADER + apply_asset_hashes(html)


# Macro partial dung chung; content template import o dau file cho trang
# day du, con trich block content-only can nap macro vao context rieng.
PARTIAL_MACROS = {
    'dropdown.html': 'dropdown',
    'btn-primary.html': 'btn_primary',
    'btn-secondary.html': 'btn_secondary',
    'btn-submit.html': 'btn_submit',
    'btn-block.html': 'btn_block',
    'btn-primary-sm.html': 'btn_primary_sm',
    'page-header.html': 'page_header',
    'page-header-card.html': 'page_header_card',
    'page-title.html': 'page_title',
}


def _macro_context():
    context = {}
    for fname, macro_name in PARTIAL_MACROS.items():
        module = JINJA_ENV.get_template('partials/' + fname).module
        context[macro_name] = getattr(module, macro_name)
    return context


def build_content_only(slug):
    """Fragment content-only cho 1 view: trich block head/content/modals/
    scripts tu template content (bo the tab-shell.js vi shell da nap)."""
    template = JINJA_ENV.get_template('content/%s/index.html' % slug)
    ctx = template.new_context({**_page_context(slug),
                                **_macro_context()})
    blocks = {name: ''.join(fn(ctx))
              for name, fn in template.blocks.items()}
    scripts = re.sub(
        r'<script[^>]*src="assets/tab-shell\.js"[^>]*></script>\s*',
        '', blocks.get('scripts', ''))
    title = html_lib.escape(blocks.get('title', '').strip(), quote=True)
    modals = blocks.get('modals', '')
    fragment = JINJA_ENV.from_string(
        '<div data-content-only="{{ slug }}" data-title="{{ title }}">\n'
        '{{ head }}\n'
        '{{ content }}\n'
        '{% if modals %}{{ modals }}\n{% endif %}'
        '{{ scripts }}\n</div>\n'
    ).render(
        slug=slug, title=title,
        head=blocks.get('head', '').strip('\n'),
        content=blocks.get('content', '').strip('\n'),
        modals=modals.strip('\n') if modals.strip() else '',
        scripts=scripts.strip('\n'),
    )
    leftover = re.findall(r'@@[A-Z_]+@@', fragment)
    if leftover:
        raise ValueError('%s content-only: con slot chua thay: %s'
                         % (slug, sorted(set(leftover))))
    return HEADER + apply_asset_hashes(fragment)


def main():
    for slug in sorted(PAGES):
        out_name, _ = PAGES[slug]
        html = build_one(slug)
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
