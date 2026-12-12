#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kiem tra layout dung chung (assets/layout.js) tren VM test server.
Chay: PYTHONPATH=... python3 tools/test-layout.py
Server test phai dang chay o 127.0.0.1:3000 (serve.py tu frontend/).
"""
import json
import sys
import time

BASE = 'http://127.0.0.1:3000'
PAGES = [
    ('/study', 'vocab', 'Học — Từ vựng'),
    ('/grammar', 'grammar', 'Ngữ pháp'),
    ('/foundations', 'foundations', 'Kiến thức nền'),
    ('/lookup', 'lookup', 'Tra cứu'),
    ('/add-words', 'add-words', 'Ghi chép từ vựng'),
    ('/kana', 'kana', 'Bảng chữ cái'),
]
# Trang auth: tu 10/12 anh dinh chinh — DESKTOP mo trang rieng (an layout
# chung), MOBILE dung layout chung (header + tab bar + footer). Thuc hien
# bang lop body `page-auth` + CSS an sidebar/header/footer tren md+.
# (Admin da ve layout chung tu 10/12 — giam doc giao: huy quyet dinh doc lap
# 12:00 rieng cho Admin; Admin khong con trong danh sach nay nua, layout
# cua Admin kiem chung trong test-auth (sau khi promote admin) + kiem live.)
AUTH_PAGES = [
    ('/login', '#loginForm', 'Đăng nhập'),
    ('/register', '#registerForm', 'Đăng ký'),
    ('/forgot-password', '#forgotForm', 'Quên mật khẩu'),
    ('/reset-password', '#invalidBox', 'Đặt lại mật khẩu'),
    ('/khong-ton-tai-404', None, '404'),
]
ACTIVE_LEAF = 'bg-[#DCE4F0]'
ACTIVE_PARENT = 'bg-brand-soft'

results = []


def check(name, ok, detail=''):
    results.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:200]})
    print(('PASS' if ok else 'FAIL'), '-', name, ('| ' + str(detail)[:120] if detail else ''), flush=True)


def wait_for(fn, timeout=12, interval=0.2):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        try:
            last = fn()
            if last:
                return True, last
        except Exception as e:
            last = e
        time.sleep(interval)
    return False, last



def goto_stable(pg, url, timeout=25):
    """Mo trang roi doi no on dinh (khong dieu huong nua) — chiu duoc 1 lan
    SW tai lai trang sau khi cap nhat. Doi them: SW dang ky + lay manifest
    mat vai giay nen reload co the den muon; doi on dinh 2 giay."""
    import time as _time
    pg.goto(url, wait_until='load')
    t0 = _time.time()
    last_href = None
    stable_since = None
    while _time.time() - t0 < timeout:
        try:
            href = pg.evaluate("() => location.href")
        except Exception:
            href = None
            stable_since = None
            _time.sleep(0.3)
            continue
        if href == last_href:
            if stable_since is None:
                stable_since = _time.time()
            if _time.time() - stable_since >= 2.0:
                return True
        else:
            last_href = href
            stable_since = None
        _time.sleep(0.2)
    return False


def main():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=['--no-proxy-server'])
        errors = []
        # ---------- Desktop: 1 nut theme thay duoc + active + toggle duoc ----------
        ctx = b.new_context(viewport={'width': 1280, 'height': 800})
        for route, key, label in PAGES:
            pg = ctx.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            goto_stable(pg, BASE + route)
            pg.wait_for_timeout(1000)
            pg.evaluate("() => { window.__pageKey = '%s'; }" % key)
            check('%s: sidebar + header duoc ve tu layout.js' % label,
                  pg.evaluate("() => !!document.querySelector('#sidebar') && !!document.querySelector('header')"))
            check('%s: header khong con o tim kiem #topSearch' % label,
                  pg.evaluate("() => !document.getElementById('topSearch')"))
            check('%s: khong con nut themeToggleTop' % label,
                  pg.evaluate("() => !document.getElementById('themeToggleTop')"))
            vis = pg.evaluate("""() => {
                const vis = (el) => !!el && el.offsetParent !== null;
                return { sidebar: vis(document.getElementById('themeToggle')),
                         mobile: vis(document.getElementById('themeToggleMobile')) };
            }""")
            check('%s: desktop chi 1 nut theme thay duoc (sidebar)' % label,
                  vis.get('sidebar') is True and vis.get('mobile') is False, vis)
            # Nav active dung trang (tim theo nhan: link dau la logo, khong phai muc Hoc).
            # Tab Hoc (study-parent) la <button> tu 10/12 (khong href) nen
            # phai tim ca <a> lan <button> trong sidebar.
            act = pg.evaluate("""() => {
                const links = Array.from(document.querySelectorAll('#sidebar a, #sidebar button'));
                const byLabel = (t) => links.find(a => a.textContent.trim() === t);
                const leaf = { 'vocab': byLabel('Từ vựng'), 'grammar': byLabel('Ngữ pháp'),
                    'foundations': byLabel('Kiến thức nền'), 'lookup': byLabel('Tra cứu'),
                    'add-words': byLabel('Ghi chép từ vựng'), 'kana': byLabel('Bảng chữ cái') }[window.__pageKey];
                const parent = byLabel('Học');
                return { leafActive: leaf ? leaf.className.includes('bg-[#DCE4F0]') : null,
                         parentActive: parent ? parent.className.includes('bg-brand-soft') : null };
            }""")
            want_parent = key in ('vocab', 'grammar', 'foundations')
            check('%s: nav active dung trang' % label,
                  act.get('leafActive') is True and act.get('parentActive') == want_parent, act)
            # Bam nut theme o sidebar: doi duoc.
            before = pg.evaluate("() => document.documentElement.classList.contains('dark')")
            pg.click('#themeToggle')
            pg.wait_for_timeout(400)
            after = pg.evaluate("""() => ({
                dark: document.documentElement.classList.contains('dark'),
                saved: localStorage.getItem('marubatsu-theme') })""")
            check('%s: bam nut theme doi duoc' % label,
                  after['dark'] != before and after['saved'] == ('dark' if after['dark'] else 'light'), after)
            pg.click('#themeToggle')  # tra ve light cho trang sau
            pg.wait_for_timeout(300)
            check('%s: khong loi JS' % label, len(errs) == 0, errs[:2])
            # Footer theo dinh chinh cua anh (10/12): desktop CHI duoi
            # content, khong duoi sidebar (trai footer = phai sidebar,
            # phai bang chieu rong viewport, top footer >= day content).
            fpos = pg.evaluate("""() => {
                const f = document.querySelector('footer');
                const sb = document.querySelector('#sidebar');
                const m = document.querySelector('main');
                if (!f || !sb || !m) return null;
                const fr = f.getBoundingClientRect();
                const sr = sb.getBoundingClientRect();
                const mr = m.getBoundingClientRect();
                return { left: Math.round(fr.left), right: Math.round(fr.right),
                         vw: innerWidth, sidebarRight: Math.round(sr.right),
                         footerTopDoc: Math.round(fr.top + scrollY),
                         contentBottomDoc: Math.round(mr.bottom + scrollY) };
            }""")
            check('%s: footer desktop chi duoi content, khong duoi sidebar' % label,
                  fpos is not None and abs(fpos['left'] - fpos['sidebarRight']) <= 1
                  and fpos['right'] == fpos['vw']
                  and fpos['footerTopDoc'] >= fpos['contentBottomDoc'] - 1, fpos)
            # Nut Gop y / Bao loi (mau da duyet 12:22): desktop link o cuoi
            # sidebar TREN nut theme, nen #E8EDF5 chu #2F4B7C, nhan dung;
            # bam mo duoc modal.
            fb = pg.evaluate("""() => {
                const b = document.getElementById('feedbackBtn');
                const m = document.getElementById('feedbackModal');
                const t = document.getElementById('themeToggle');
                if (!b || !m || !t) return null;
                const br = b.getBoundingClientRect();
                const tr = t.getBoundingClientRect();
                const cs = getComputedStyle(b);
                return { btn: cs.display !== 'none',
                         label: b.textContent.trim(),
                         trenTheme: br.bottom <= tr.top + 1,
                         bg: cs.backgroundColor, color: cs.color,
                         modalAn: m.classList.contains('hidden') };
            }""")
            check('%s: link Gop y/Bao loi tren nut theme, mau duyet, modal an san' % label,
                  fb is not None and fb['btn'] is True
                  and fb['label'] == 'Góp ý / Báo lỗi' and fb['trenTheme'] is True
                  and fb['bg'] == 'rgb(232, 237, 245)' and fb['color'] == 'rgb(47, 75, 124)'
                  and fb['modalAn'] is True, fb)
            # Icon Kien thuc nen phai hien luon (10/12: bo md:hidden lg:hidden
            # tren svg + bo lg:pl-[42px] bu icon tren link).
            ficon = pg.evaluate("""() => {
                const svg = document.querySelector('#sidebar [data-nav="foundations"] svg');
                if (!svg) return null;
                const r = svg.getBoundingClientRect();
                return { display: getComputedStyle(svg).display, w: Math.round(r.width) };
            }""")
            check('%s: icon Kien thuc nen hien luon' % label,
                  ficon is not None and ficon['display'] != 'none' and ficon['w'] > 0, ficon)
            # Tab Quan tri chi hien khi admin: chua dang nhap thi an.
            admin_hidden = pg.evaluate("""() => {
                const el = document.getElementById('adminNavLink');
                if (!el) return null;
                return getComputedStyle(el).display === 'none';
            }""")
            check('%s: tab Quan tri an khi chua dang nhap' % label,
                  admin_hidden is True, admin_hidden)
            # Min-width thong nhat 320px (layout chung + trang auth).
            mw = pg.evaluate("() => ({ b: getComputedStyle(document.body).minWidth, h: getComputedStyle(document.documentElement).minWidth })")
            check('%s: min-width 320px (body + html)' % label,
                  mw.get('b') == '320px' and mw.get('h') == '320px', mw)
            # Tab Trang chu (icon home) tren cung sidebar desktop + logo ve Home.
            home = pg.evaluate("""() => {
                const nav = document.querySelector('aside#sidebar nav');
                const items = nav ? Array.from(nav.querySelectorAll('a[data-nav]')) : [];
                const first = items.length ? items[0] : null;
                const logo = document.querySelector('aside#sidebar > a[href="/"]');
                return {
                    coTabHome: !!document.querySelector('aside#sidebar a[data-nav="home"]'),
                    homeLaDau: first ? first.getAttribute('data-nav') === 'home' : false,
                    homeHref: (document.querySelector('aside#sidebar a[data-nav="home"]') || {}).getAttribute
                        ? document.querySelector('aside#sidebar a[data-nav="home"]').getAttribute('href') : null,
                    coIconHome: !!document.querySelector('aside#sidebar a[data-nav="home"] svg'),
                    logoVeHome: !!logo,
                };
            }""")
            check('%s: tab Trang chu (icon home) tren cung sidebar, logo ve Home' % label,
                  home.get('coTabHome') is True and home.get('homeLaDau') is True
                  and home.get('homeHref') == '/' and home.get('coIconHome') is True
                  and home.get('logoVeHome') is True, home)
            # Desktop (chuot): di chuot qua tab Hoc thi mo 3 muc con; roi chuot
            # khoi nhom thi tra ve trang thai da luu. Chi khi thiet bi co hover.
            if route == '/lookup':
                pg.evaluate("() => localStorage.setItem('marubatsu-study-collapsed', '1')")
                goto_stable(pg, BASE + '/lookup')
                pg.wait_for_timeout(2500)
                def sub_an():
                    return pg.evaluate("() => { const v = document.querySelector('#sidebar [data-nav=\"vocab\"]'); return v ? getComputedStyle(v).display === 'none' : null; }")
                truoc = sub_an()
                pg.hover('#sidebar [data-nav="study-parent"]')
                pg.wait_for_timeout(600)
                hover = sub_an()
                pg.hover('#sidebar [data-nav="lookup"]')
                pg.wait_for_timeout(600)
                roi = sub_an()
                check('%s: hover tab Hoc mo 3 muc con, roi chuot thi dong lai' % label,
                      truoc is True and hover is False and roi is True,
                      {'truoc': truoc, 'hover': hover, 'roi': roi})
                # Tra lai trang thai mo mac dinh de khong anh huong trang sau.
                pg.evaluate("() => localStorage.setItem('marubatsu-study-collapsed', '0')")
            pg.close()
        ctx.close()

        # ---------- Trang auth: DESKTOP an layout chung, MOBILE hien ----------
        # Desktop (1280): trang auth co layout chung trong DOM nhung an
        # (sidebar/header/footer display:none) + dung layout.js; noi dung
        # chinh van hien. Mobile (390): header/footer/tab bar hien.
        ctxs = b.new_context(viewport={'width': 1280, 'height': 800})
        for route, sel, label in AUTH_PAGES:
            pg = ctxs.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            goto_stable(pg, BASE + route)
            pg.wait_for_timeout(1000)
            vis = pg.evaluate("""() => {
                const disp = (el) => !el ? 'khong-co'
                    : (getComputedStyle(el).display === 'none' ? 'an' : 'hien');
                return {
                    sidebar: disp(document.querySelector('#sidebar')),
                    header: disp(document.querySelector('header')),
                    bottomnav: disp(document.querySelector('nav.fixed.bottom-0')),
                    footer: disp(document.querySelector('footer')),
                    layoutJs: !!window.MarubatsuLayout,
                    pageAuth: document.body.className.includes('page-auth'),
                };
            }""")
            check('%s: desktop an layout chung (sidebar/header/footer/tabbar an, co layout.js)' % label,
                  vis.get('sidebar') == 'an' and vis.get('header') == 'an'
                  and vis.get('bottomnav') == 'an' and vis.get('footer') == 'an'
                  and vis.get('layoutJs') is True and vis.get('pageAuth') is True, vis)
            if sel:
                check('%s: noi dung chinh hien (%s)' % (label, sel),
                      pg.evaluate("() => { const el = document.querySelector('%s'); return !!el && el.getBoundingClientRect().height > 0; }" % sel))
            check('%s: khong loi JS' % label, len(errs) == 0, errs[:2])
            # Min-width thong nhat 320px (layout chung + trang auth):
            # body/html giu 320px, khong vo khi thu nho cua so.
            mw = pg.evaluate("() => ({ b: getComputedStyle(document.body).minWidth, h: getComputedStyle(document.documentElement).minWidth })")
            check('%s: min-width 320px (body + html)' % label,
                  mw.get('b') == '320px' and mw.get('h') == '320px', mw)
            pg.close()
        ctxs.close()
        # Mobile (390): trang auth hien header/footer/tab bar (layout chung).
        ctxam = b.new_context(viewport={'width': 390, 'height': 844})
        for route, sel, label in AUTH_PAGES[:2]:
            pg = ctxam.new_page()
            goto_stable(pg, BASE + route)
            pg.wait_for_timeout(1000)
            vis = pg.evaluate("""() => {
                const disp = (el) => !el ? 'khong-co'
                    : (getComputedStyle(el).display === 'none' ? 'an' : 'hien');
                return {
                    header: disp(document.querySelector('header')),
                    bottomnav: disp(document.querySelector('nav.fixed.bottom-0')),
                    footer: disp(document.querySelector('footer')),
                };
            }""")
            check('%s: mobile hien layout chung (header/footer/tabbar hien)' % label,
                  vis.get('header') == 'hien' and vis.get('bottomnav') == 'hien'
                  and vis.get('footer') == 'hien', vis)
            pg.close()
        ctxam.close()

        # ---------- Mobile: 1 nut theme (header) + bottom nav ----------
        ctxm = b.new_context(viewport={'width': 390, 'height': 844})
        pgm = ctxm.new_page()
        errs = []
        pgm.on('pageerror', lambda e: errs.append(str(e)))
        goto_stable(pgm, BASE + '/lookup')
        pgm.wait_for_timeout(2500)
        vis = pgm.evaluate("""() => {
            const vis = (el) => !!el && getComputedStyle(el).display !== 'none'
                && el.getBoundingClientRect().width > 0;
            return { sidebar: vis(document.querySelector('#sidebar')),
                     themeMobile: vis(document.getElementById('themeToggleMobile')),
                     bottomNav: vis(document.querySelector('nav.fixed.bottom-0')) };
        }""")
        check('mobile: sidebar an, chi 1 nut theme (header), co bottom nav',
              vis.get('sidebar') is False and vis.get('themeMobile') is True
              and vis.get('bottomNav') is True, vis)
        # FAB Gop y / Bao loi (mobile, mau da duyet 12:22): tron 56px, mau
        # cham #2F4B7C, goc phai phia tren tab bar (cach day 78px), co nhan.
        fab = pgm.evaluate("""() => {
            const f = document.getElementById('feedbackFab');
            const l = document.getElementById('feedbackFabLabel');
            if (!f || !l) return null;
            const r = f.getBoundingClientRect();
            const cs = getComputedStyle(f);
            return { hien: cs.display !== 'none' && r.width > 0,
                     w: Math.round(r.width), h: Math.round(r.height),
                     bottom: Math.round(innerHeight - r.bottom),
                     right: Math.round(innerWidth - r.right),
                     bg: cs.backgroundColor,
                     nhan: l.textContent.trim(),
                     nhanHien: getComputedStyle(l).display !== 'none' };
        }""")
        check('mobile: FAB Gop y/Bao loi 56px cham #2F4B7C tren tab bar, co nhan',
              fab is not None and fab['hien'] is True
              and fab['w'] == 56 and fab['h'] == 56
              and fab['bottom'] == 78 and fab['right'] == 14
              and fab['bg'] == 'rgb(47, 75, 124)'
              and fab['nhan'] == 'Góp ý / Báo lỗi' and fab['nhanHien'] is True, fab)
        before = pgm.evaluate("() => document.documentElement.classList.contains('dark')")
        pgm.click('#themeToggleMobile')
        pgm.wait_for_timeout(400)
        after = pgm.evaluate("() => document.documentElement.classList.contains('dark')")
        check('mobile: bam nut theme o header doi duoc', after != before)
        # Logo o header mobile bam vao thi ve Trang chu (/).
        check('mobile: logo header link ve Trang chu (/)',
              pgm.evaluate("() => { const a = document.querySelector('header a[aria-label=\"Về trang chủ\"]'); return !!a && a.getAttribute('href') === '/'; }"))
        # Popup tab Hoc tren mobile (10/12): khong con chip 3 muc; bam tab Hoc
        # thi hien div 4 lua chon ben tren nut Hoc (them Kanji tu 10/12); bam 1 muc thi toi do.
        goto_stable(pgm, BASE + '/study')
        pgm.wait_for_timeout(3000)
        chip = pgm.evaluate("() => !!document.querySelector('main .rounded-full.py-2')")
        check('mobile: khong con chip 3 muc Hoc tren trang Hoc', chip is False, chip)
        pgm.click('#studyTabBtn')
        pgm.wait_for_timeout(500)
        pop = pgm.evaluate("""() => {
            const m = document.getElementById('studySubMenu');
            if (!m) return null;
            const r = m.getBoundingClientRect();
            const nav = document.querySelector('nav.fixed.bottom-0').getBoundingClientRect();
            return { an: m.classList.contains('hidden'),
                     trenTabBar: Math.round(r.bottom) <= Math.round(nav.top) + 1,
                     muc: Array.from(m.querySelectorAll('a')).map(a => a.textContent.trim()) };
        }""")
        check('mobile: bam tab Hoc hien popup 4 lua chon ben tren nut Hoc',
              pop is not None and pop.get('an') is False and pop.get('trenTabBar') is True
              and pop.get('muc') == ['Từ vựng', 'Ngữ pháp', 'Kiến thức nền', 'Kanji'], pop)
        pgm.click('#studySubMenu a[data-nav="grammar"]')
        pgm.wait_for_timeout(2500)
        check('mobile: bam Ngu phap trong popup thi toi /grammar',
              '/grammar' in pgm.url, pgm.url)
        # Chuot that (ke ca F12 gia lap man nho): di chuot qua nut Hoc o tab bar
        # thi mo popup, khong can bam. Kieu tuong tac theo thiet bi nhap.
        goto_stable(pgm, BASE + '/study')
        pgm.wait_for_timeout(3000)
        pgm.hover('#studyTabBtn')
        pgm.wait_for_timeout(600)
        pop_hover = pgm.evaluate("() => !document.getElementById('studySubMenu').classList.contains('hidden')")
        check('mobile: chuot di qua nut Hoc thi mo popup (khong can bam)',
              pop_hover is True, pop_hover)
        # Footer theo hinh duyet (10/12): mobile footer duoi content, chu
        # footer ket thuc tren tab bar (khong de nhan tab).
        pgm.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        pgm.wait_for_timeout(700)
        pgm.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        pgm.wait_for_timeout(500)
        fposm = pgm.evaluate("""() => {
            const f = document.querySelector('footer');
            const nav = document.querySelector('nav.fixed.bottom-0');
            if (!f || !nav) return null;
            const spans = Array.from(f.querySelectorAll('span'));
            const textBottom = Math.max(...spans.map(s => s.getBoundingClientRect().bottom));
            const nr = nav.getBoundingClientRect();
            return { textBottom: Math.round(textBottom), navTop: Math.round(nr.top),
                     gap: Math.round(nr.top - textBottom) };
        }""")
        check('mobile: chu footer ket thuc tren tab bar (khong de nhan tab)',
              fposm is not None and fposm['gap'] >= 0, fposm)
        # Thu gon sidebar tren desktop.
        pgd = ctxm.new_page()
        pgd.set_viewport_size({'width': 1280, 'height': 800})
        goto_stable(pgd, BASE + '/')
        pgd.wait_for_timeout(2500)
        pgd.click('#collapseBtn')
        pgd.wait_for_timeout(400)
        check('desktop: nut thu gon sidebar hoat dong',
              pgd.evaluate("() => document.body.classList.contains('sidebar-collapsed')"))
        w = pgd.evaluate("() => document.querySelector('#sidebar').getBoundingClientRect().width")
        check('desktop: sidebar thu lai 72px', abs(w - 72) < 2, w)
        pgd.click('#collapseBtn')
        pgd.wait_for_timeout(300)
        check('desktop: bam lai mo sidebar ra',
              pgd.evaluate("() => !document.body.classList.contains('sidebar-collapsed')"))
        # Tab Hoc bam duoc de dong/mo 3 muc con (10/12).
        pgd.evaluate("() => localStorage.removeItem('marubatsu-study-collapsed')")
        pgd.reload(wait_until='load')
        pgd.wait_for_timeout(2500)
        def _subvis():
            return pgd.evaluate("""() => {
              const vis = (sel) => { const el = document.querySelector(sel); if (!el) return null; return el.getBoundingClientRect().height > 0; };
              return { vocab: vis('#sidebar [data-nav="vocab"]'), grammar: vis('#sidebar [data-nav="grammar"]'), found: vis('#sidebar [data-nav="foundations"]') };
            }""")
        v0 = _subvis()
        pgd.click('#sidebar [data-nav="study-parent"]')
        pgd.wait_for_timeout(500)
        v1 = _subvis()
        pgd.click('#sidebar [data-nav="study-parent"]')
        pgd.wait_for_timeout(500)
        v2 = _subvis()
        check('desktop: bam tab Hoc dong/mo 3 muc con',
              v0.get('vocab') is True and v0.get('found') is True
              and v1.get('vocab') is False and v1.get('found') is False
              and v2.get('vocab') is True and v2.get('found') is True,
              {'mo': v0, 'dong': v1, 'mo_lai': v2})
        check('mobile: khong loi JS', len(errs) == 0, errs[:2])
        ctxm.close()

        # ---------- Dong bo theme qua 2 tab cung origin ----------
        ctx2 = b.new_context(viewport={'width': 1280, 'height': 800})
        a = ctx2.new_page()
        c = ctx2.new_page()
        goto_stable(a, BASE + '/lookup')
        goto_stable(c, BASE + '/kana')
        a.wait_for_timeout(2500)
        c.wait_for_timeout(2500)
        a.click('#themeToggle')
        ok, _ = wait_for(lambda: c.evaluate(
            "() => document.documentElement.classList.contains('dark')"), timeout=8)
        check('dong bo: doi theme o tab Tra cuu -> tab Bang chu cai doi theo', ok)
        c.click('#themeToggle')
        ok, _ = wait_for(lambda: not a.evaluate(
            "() => document.documentElement.classList.contains('dark')"), timeout=8)
        check('dong bo: doi nguoc lai tab Tra cuu cung doi theo', ok)
        ctx2.close()

        # ---------- Header khong con o tim kiem (anh dan 12:25); Tra cuu van tim bang o rieng ----------
        ctx3 = b.new_context(viewport={'width': 1280, 'height': 800})
        pg = ctx3.new_page()
        goto_stable(pg, BASE + '/lookup')
        pg.wait_for_timeout(3000)
        check('header: khong con o tim kiem #topSearch',
              pg.evaluate("() => !document.getElementById('topSearch')"))
        pg.fill('#pageSearch', 'xin chào')
        pg.wait_for_timeout(800)
        mirrored = pg.evaluate("""() => {
            const ps = document.getElementById('pageSearch');
            return ps ? ps.value : null; }""")
        check('tra-cuu: o tim rieng #pageSearch van nhan duoc chu', mirrored == 'xin chào', mirrored)
        ctx3.close()

        # ---------- Chuyen tab tu sidebar van tuc thi (tab-shell) ----------
        ctx4 = b.new_context(viewport={'width': 1280, 'height': 800})
        pg = ctx4.new_page()
        goto_stable(pg, BASE + '/')
        pg.wait_for_timeout(4000)  # doi preload iframe
        t0 = time.time()
        pg.click('#sidebar a[href="/lookup"]')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => location.pathname === '/lookup'"), timeout=8)
        dt = (time.time() - t0) * 1000
        check('chuyen tab: bam Tra cuu o sidebar doi URL khong tai lai trang', ok, '%.0fms' % dt)
        ctx4.close()
        b.close()

    failed = [r for r in results if not r['ok']]
    print('\n==== TONG KET: %d/%d PASS ====' % (len(results) - len(failed), len(results)))
    if failed:
        print('FAILED:', json.dumps(failed, ensure_ascii=False))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
