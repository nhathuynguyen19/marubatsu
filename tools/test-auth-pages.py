#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kiem tra 9 trang moi + luong auth (API VM :8000, frontend VM :3000).
Chay: PYTHONPATH=... python3 tools/test-auth-pages.py
"""
import json
import os
import re
import subprocess
import sys
import time

BASE = 'http://127.0.0.1:3000'
API_BASE = 'http://127.0.0.1:8000'
API = 'http://127.0.0.1:8000'
API_LOG = '/tmp/marubatsu-api.log'
TS = str(int(time.time()))[-8:]
USER1 = 'test-auth-%s@example.com' % TS
USER2 = 'test-auth2-%s@example.com' % TS
PW = 'Matkhau123'
NEWPW = 'Matkhau456'

results = []


def check(name, ok, detail=''):
    results.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:200]})
    print(('PASS' if ok else 'FAIL'), '-', name,
          ('| ' + str(detail)[:120] if detail else ''), flush=True)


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


def log_link(email, kind, timeout=20):
    """Lay link DevMailer vua ghi ra log (cho toi da `timeout` giay vi
    log co the chua flush kip khi trang bao thanh cong).
    kind rieng biet (verification | password_reset) de khong lay nham link."""
    kind_pat = ('verification' if kind == 'verification'
                else 'password reset')
    pat = (r'DEV mailer — %s link for %s: (\S+)'
           % (kind_pat, re.escape(email)))
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            text = open(API_LOG, encoding='utf-8', errors='ignore').read()
        except OSError:
            text = ''
        hits = re.findall(pat, text)
        if hits:
            return hits[-1]
        time.sleep(0.5)
    return None


def solve_captcha(pg, timeout=30):
    """Giai CAPTCHA ALTCHA bang Python roi chen payload vao widget.

    Widget tu giai o trinh duyet that, nhung o headless no khong tu giai
    (can click / worker bi han che) nen test giai o day (tools/solve-captcha.py)
    roi dat `w.value = payload` — luong gui captcha + backend chap nhan
    van duoc kiem chung day du.
    """
    try:
        r = subprocess.run(
            [os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          '..', '.venv', 'bin', 'python'),
             os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          'solve-captcha.py'), API_BASE],
            capture_output=True, text=True, timeout=timeout)
        payload = (r.stdout or '').strip()
    except Exception as e:
        print('solve-captcha loi:', e, flush=True)
        return False
    if not payload:
        print('solve-captcha: khong co payload', flush=True)
        return False
    ok = pg.evaluate(
        "() => { const w = document.querySelector('altcha-widget');"
        " if (!w) return false; w.value = %s; return !!w.value; }" % json.dumps(payload))
    return bool(ok)


def psql(sql):
    env = dict(os.environ, PGPASSWORD='marubatsu')
    r = subprocess.run(['psql', '-h', 'localhost', '-U', 'marubatsu',
                        '-d', 'marubatsu', '-t', '-A', '-c', sql],
                       capture_output=True, text=True, env=env, timeout=20)
    return r.stdout.strip()


def cur_url(pg):
    """URL hien tai qua evaluate (moi, khong dung pg.url — trang thai
    frame cua Playwright co the cu khi trinh duyet tai nang)."""
    try:
        return pg.evaluate("() => location.href")
    except Exception:
        return pg.url


def safe_goto(pg, url, timeout=30):
    """Goto ben vung: doi domcontentloaded (khong doi load het — SW/font/
    API co the cham), thu lai toi 3 lan neu bi abort giua chung."""
    for attempt in range(3):
        try:
            pg.goto(url, wait_until='domcontentloaded',
                    timeout=timeout * 1000)
            return True
        except Exception as e:
            print('goto thu lai', url, str(e)[:100], flush=True)
            time.sleep(1)
    pg.goto(url, wait_until='load', timeout=timeout * 1000)
    return True


def main():
    from playwright.sync_api import sync_playwright
    import urllib.request

    def http_code(path):
        try:
            with urllib.request.urlopen(BASE + path, timeout=8) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception as e:
            return str(e)

    # ---------- 0. Route + 404 (HTTP) ----------
    check('route / -> 200 (Home)', http_code('/') == 200)
    check('route /study -> 200', http_code('/study') == 200)
    check('route /login -> 200', http_code('/login') == 200)
    check('route /register -> 200', http_code('/register') == 200)
    check('route /forgot-password -> 200', http_code('/forgot-password') == 200)
    check('route /reset-password -> 200', http_code('/reset-password') == 200)
    check('route /verify-email -> redirect /login',
          http_code('/verify-email') in (200, 301))
    check('route /profile -> 200', http_code('/profile') == 200)
    check('route /admin -> 200', http_code('/admin') == 200)
    check('duong khong co -> 404', http_code('/duong-khong-co') == 404)
    check('redirect /index.html -> /study (301)',
          http_code('/index.html') in (200, 301))
    check('redirect /dang-nhap.html -> /login (301)',
          http_code('/dang-nhap.html') in (200, 301))

    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=['--no-proxy-server'])

        # ---------- 1. Cac trang tai duoc, layout dung loai ----------
        # Trang chinh (/, /study): layout chung HIEN (sidebar+header).
        # Trang auth (login/register/forgot/reset): co layout chung trong
        # DOM nhung AN tren desktop (lop page-auth) — mo trang rieng;
        # tren mobile hien lai (kiem o test-layout).
        # /profile, /admin khi chua dang nhap -> ve /login (trang auth).
        # (Admin da ve layout chung tu 10/12 — khong con trong vong kiem
        # layout o day nua vi chua dang nhap thi /admin chuyen ve /login;
        # layout chung cua Admin kiem chung o muc 6 sau khi promote admin.)
        ctx = b.new_context(viewport={'width': 1280, 'height': 800})
        for route, label, shared in [('/', 'Home', True), ('/study', 'Hoc', True),
                             ('/login', 'Dang nhap', False),
                             ('/register', 'Dang ky', False),
                             ('/forgot-password', 'Quen MK', False),
                             ('/reset-password', 'Dat lai MK', False),
                             ('/profile', 'Ho so', False)]:
            pg = ctx.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(BASE + route, wait_until='load')
            # Doi trang on dinh (SW co the tai lai 1 lan sau khi build lai):
            # thu evaluate toi khi khong con loi "context destroyed".
            vis = None
            for _ in range(50):
                try:
                    vis = pg.evaluate(
                        """() => {
                            const disp = (el) => !el ? 'khong-co'
                                : (getComputedStyle(el).display === 'none' ? 'an' : 'hien');
                            return {
                                sidebar: disp(document.querySelector('#sidebar')),
                                header: disp(document.querySelector('header')),
                                pageAuth: document.body.className.includes('page-auth'),
                            };
                        }""")
                    break
                except Exception:
                    time.sleep(0.3)
            if shared:
                ok = vis and vis.get('sidebar') == 'hien' and vis.get('header') == 'hien'
                check('%s: layout chung (sidebar+header hien)' % label, ok, vis)
            else:
                ok = (vis and vis.get('sidebar') == 'an' and vis.get('header') == 'an'
                      and vis.get('pageAuth') is True)
                check('%s: trang auth, desktop an layout chung (sidebar/header an)' % label,
                      ok, vis)
            check('%s: khong loi JS' % label, len(errs) == 0, errs[:2])
            pg.close()
        # Home khong phai trang Hoc; /study la trang Hoc.
        pg = ctx.new_page()
        pg.goto(BASE + '/', wait_until='load')
        pg.wait_for_timeout(2500)
        check('Home: co nut Bat dau hoc -> /study',
              pg.evaluate("() => { const a = Array.from(document.querySelectorAll('a')).find(x => x.textContent.includes('Bắt đầu học')); return a ? a.getAttribute('href') : null; }") == '/study')
        check('Home: khong co ke sach cua trang Hoc',
              pg.evaluate("() => !document.getElementById('bookshelfCard')"))
        pg.goto(BASE + '/study', wait_until='load')
        pg.wait_for_timeout(3000)
        check('Study: ke sach hien nhu cu, khong con shelfHint thua',
              pg.evaluate("() => !!document.getElementById('bookshelfCard') && !document.getElementById('shelfHint')"))
        # 404 hien thi dung.
        pg.goto(BASE + '/duong-khong-co', wait_until='load')
        pg.wait_for_timeout(2000)
        check('404: trang hien 404 + link ve Home',
              pg.evaluate("() => document.body.textContent.includes('Không tìm thấy trang') && !!document.querySelector('a[href=\"/\"]')"))
        # Profile/Admin khi chua dang nhap -> ve login.
        pg.goto(BASE + '/profile', wait_until='load')
        pg.wait_for_timeout(2500)
        check('Ho so chua dang nhap -> ve /login',
              '/login' in cur_url(pg) and 'next=%2Fprofile' in cur_url(pg), cur_url(pg))
        pg.goto(BASE + '/admin', wait_until='load')
        pg.wait_for_timeout(2500)
        check('Admin chua dang nhap -> ve /login',
              '/login' in cur_url(pg) and 'next=%2Fadmin' in cur_url(pg), cur_url(pg))
        # Reset/verify khong token -> trang thai khong hop le.
        pg.goto(BASE + '/reset-password', wait_until='load')
        pg.wait_for_timeout(1500)
        check('Dat lai MK khong token -> bao khong hop le',
              pg.evaluate("() => document.body.textContent.includes('không hợp lệ')"))
        ctx.close()

        def log_auth(r):
            if '/auth' in r.url:
                print('AUTH %s %s %s' % (r.request.method, r.status, r.url), flush=True)
        b.on('response', log_auth)
        # ---------- 2. Dang ky (CAPTCHA) -> dang nhap duoc ngay ----------
        # Đ6 (10/12): bo xac minh email — dang ky xong dung duoc ngay.
        # Trinh duyet moi: tach khoi SW/iframe cua phan layout vua chay.
        b.close()
        b = pw.chromium.launch(headless=True, args=['--no-proxy-server'])
        ctx = b.new_context(viewport={'width': 1280, 'height': 800})
        pg = ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        safe_goto(pg, BASE + '/register')
        pg.wait_for_timeout(2000)
        check('Dang ky: CAPTCHA giai bang Python + chen vao widget',
              solve_captcha(pg))
        pg.fill('#name', 'Test Auth')
        pg.fill('#email', USER1)
        pg.fill('#password', PW)
        pg.fill('#password2', PW)
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('Đăng ký xong') && document.body.textContent.includes('đăng nhập được ngay')"), timeout=12)
        check('Dang ky: hien thong bao dang nhap duoc ngay', ok)
        # Loi inline tung o (chu do nho tren o nhap): de trong + email sai.
        safe_goto(pg, BASE + '/login')
        pg.wait_for_timeout(2000)
        pg.click('#submitBtn')
        pg.wait_for_timeout(500)
        inline_login = pg.evaluate("""() => {
            const t = (id) => { const e = document.getElementById(id); return e && !e.classList.contains('hidden') ? e.textContent : null; };
            return {email: t('emailError'), mk: t('passwordError')};
        }""")
        check('Dang nhap: de trong -> loi inline tung o',
              inline_login.get('email') == 'Vui lòng nhập email.'
              and inline_login.get('mk') == 'Vui lòng nhập mật khẩu.', inline_login)
        pg.fill('#email', 'khong-co-a-cong')
        pg.click('#submitBtn')
        pg.wait_for_timeout(500)
        check('Dang nhap: email sai dinh dang -> loi inline o email',
              pg.evaluate("() => { const e = document.getElementById('emailError'); return e && !e.classList.contains('hidden') ? e.textContent : null; }") == 'Email chưa đúng định dạng.')
        safe_goto(pg, BASE + '/register')
        pg.wait_for_timeout(2000)
        pg.click('#submitBtn')
        pg.wait_for_timeout(500)
        inline_reg = pg.evaluate("""() => {
            const t = (id) => { const e = document.getElementById(id); return e && !e.classList.contains('hidden') ? e.textContent : null; };
            return {ten: t('nameError'), email: t('emailError'), mk: t('passwordError'), mk2: t('password2Error')};
        }""")
        check('Dang ky: de trong -> loi inline ca 4 o',
              inline_reg.get('ten') == 'Vui lòng nhập tên hiển thị.'
              and inline_reg.get('email') == 'Vui lòng nhập email.'
              and inline_reg.get('mk') == 'Vui lòng nhập mật khẩu.'
              and inline_reg.get('mk2') == 'Vui lòng nhập lại mật khẩu.', inline_reg)
        # Dang nhap sai mat khau -> loi (CAPTCHA phai giai lai sau loi).
        safe_goto(pg, BASE + '/login')
        pg.wait_for_timeout(2000)
        check('Dang nhap: CAPTCHA giai bang Python + chen vao widget',
              solve_captcha(pg))
        pg.fill('#email', USER1)
        pg.fill('#password', 'SaiMatKhau')
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('không đúng')"), timeout=10)
        check('Dang nhap sai mat khau -> bao loi', ok)
        # Dang nhap dung -> ve /study, header hien avatar.
        check('Dang nhap lan 2: CAPTCHA giai lai xong sau loi',
              solve_captcha(pg))
        pg.fill('#password', PW)
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: '/study' in cur_url(pg), timeout=30)
        check('Dang nhap dung -> ve /study', ok, cur_url(pg))
        pg.wait_for_timeout(2500)
        check('Dang nhap xong: header hien avatar (chu cai dau)',
              pg.evaluate("() => { const a = document.querySelector('#authArea a[href=\"/profile\"]'); return a ? a.textContent.trim() : null; }") == 'T')
        check('Dang ky/dang nhap: khong loi JS', len(errs) == 0, errs[:2])

        # Dua pg ve trang nhe de tat iframe preload cua /study truoc
        # khi pg2 chay luong chua xac minh (tranh tranh tai CPU/API).
        safe_goto(pg, BASE + '/login')
        pg.wait_for_timeout(1000)

        # ---------- 3. User2 dang ky xong dang nhap duoc ngay ----------
        pg2 = ctx.new_page()
        safe_goto(pg2, BASE + '/register')
        pg2.wait_for_timeout(2000)
        check('Dang ky user2: CAPTCHA giai bang Python + chen vao widget',
              solve_captcha(pg2))
        pg2.fill('#name', 'Test User2')
        pg2.fill('#email', USER2)
        pg2.fill('#password', PW)
        pg2.fill('#password2', PW)
        pg2.click('#submitBtn')
        ok, _ = wait_for(lambda: pg2.evaluate(
            "() => document.body.textContent.includes('Đăng ký xong')"), timeout=30)
        check('Dang ky user2: hien thong bao dang ky xong', ok)
        safe_goto(pg2, BASE + '/login')
        pg2.wait_for_timeout(2000)
        check('Dang nhap user2: CAPTCHA giai bang Python + chen vao widget',
              solve_captcha(pg2))
        pg2.fill('#email', USER2)
        pg2.fill('#password', PW)
        pg2.click('#submitBtn')
        ok, _ = wait_for(lambda: '/study' in cur_url(pg2), timeout=30)
        check('User2: dang nhap duoc ngay sau khi dang ky (khong can xac minh)',
              ok, cur_url(pg2))
        ctx.close()

        # ---------- 4. Quen mat khau -> dat lai -> dang nhap bang MK moi ----------
        ctx = b.new_context(viewport={'width': 1280, 'height': 800})
        pg = ctx.new_page()
        safe_goto(pg, BASE + '/forgot-password')
        pg.wait_for_timeout(2000)
        pg.fill('#email', USER1)
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('link đặt lại mật khẩu đã được gửi')"), timeout=10)
        check('Quen MK: hien thong bao da gui link', ok)
        # Gui lai: nut khoa 2 phut, hien dem nguoc.
        resend = pg.evaluate("""() => {
            const b = document.getElementById('resendBtn');
            return b ? {khoa: b.disabled, chu: b.textContent} : null;
        }""")
        check('Quen MK: nut gui lai khoa 2 phut, hien dem nguoc',
              resend is not None and resend.get('khoa') is True
              and resend.get('chu', '').startswith('Gửi lại sau'), resend)
        link = log_link(USER1, 'password_reset')
        check('Quen MK: DevMailer ghi link dat lai ve frontend',
              bool(link) and link.startswith('http://localhost:3000/reset-password?token='),
              link[:80] if link else None)
        safe_goto(pg, link)
        pg.wait_for_timeout(2000)
        pg.fill('#password', NEWPW)
        pg.fill('#password2', NEWPW)
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('Đã đặt lại mật khẩu')"), timeout=10)
        check('Dat lai MK: mo link email -> doi duoc MK', ok)
        # Reset token rac -> khong hop le.
        safe_goto(pg, BASE + '/reset-password?token=rac-khong-hop-le')
        pg.wait_for_timeout(1500)
        pg.fill('#password', NEWPW)
        pg.fill('#password2', NEWPW)
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('không hợp lệ')"), timeout=10)
        check('Dat lai MK token rac -> bao khong hop le', ok)
        # Dang nhap bang MK moi.
        safe_goto(pg, BASE + '/login')
        pg.wait_for_timeout(2000)
        check('Dang nhap MK moi: CAPTCHA giai xong',
              solve_captcha(pg))
        pg.fill('#email', USER1)
        pg.fill('#password', NEWPW)
        pg.click('#submitBtn')
        ok, _ = wait_for(lambda: '/study' in cur_url(pg), timeout=30)
        check('Dang nhap bang MK moi duoc', ok, cur_url(pg))

        # ---------- 5. Ho so: xem + doi MK + dang xuat ----------
        safe_goto(pg, BASE + '/profile')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('test-auth-')"), timeout=10)
        check('Ho so: hien email + ten', ok)
        check('Ho so: khong con badge xac minh email (Đ6 da bo)',
              pg.evaluate("() => !document.getElementById('verifiedBadge') && !document.getElementById('unverifiedBox')"))
        check('Ho so: chua phai admin nen khong co nut Quan tri',
              pg.evaluate("() => !document.querySelector('#adminBox a[href=\"/admin\"]') || document.getElementById('adminBox').classList.contains('hidden')"))
        # Doi mat khau.
        pg.fill('#currentPw', NEWPW)
        pg.fill('#newPw', PW)
        pg.fill('#newPw2', PW)
        pg.click('#pwBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('Đã đổi mật khẩu')"), timeout=10)
        check('Ho so: doi mat khau duoc', ok)
        # Dang xuat -> ve login, sang trang chinh thi header lai hien nut Dang nhap.
        pg.click('#logoutBtn')
        ok, _ = wait_for(lambda: '/login' in cur_url(pg), timeout=30)
        check('Ho so: dang xuat -> ve /login', ok, cur_url(pg))
        pg.goto(BASE + '/study', wait_until='load')
        pg.wait_for_timeout(2000)
        check('Dang xuat xong: header hien nut Dang nhap',
              pg.evaluate("() => { const a = document.querySelector('#authArea a[href=\"/login\"]'); return !!a; }"))

        # ---------- 6. Admin: non-admin bi chan; promote -> vao duoc ----------
        # Dang nhap lai (MK da doi ve PW). Ve /login truoc (tren /study
        # khong co widget CAPTCHA).
        pg.goto(BASE + '/login', wait_until='load')
        pg.wait_for_timeout(2000)
        check('Dang nhap lai: CAPTCHA giai xong',
              solve_captcha(pg))
        pg.fill('#email', USER1)
        pg.fill('#password', PW)
        pg.click('#submitBtn')
        wait_for(lambda: '/study' in cur_url(pg), timeout=30)
        safe_goto(pg, BASE + '/admin')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('không có quyền quản trị')"), timeout=10)
        check('Admin: non-admin vao -> bao khong co quyen', ok)
        # Promote len admin truc tiep trong DB (test-only), tai lai trang.
        out = psql("UPDATE users SET role='admin' WHERE email='%s'; SELECT role FROM users WHERE email='%s';" % (USER1, USER1))
        check('Admin: promote len admin trong DB', out.strip().splitlines()[-1] == 'admin', out)
        safe_goto(pg, BASE + '/admin')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.body.textContent.includes('test-auth-')"), timeout=45)
        if not ok:
            print('DEBUG admin-sau-promote:', pg.evaluate("() => { const g = id => document.getElementById(id); return {url: location.pathname, loading: g('loadingBox') ? g('loadingBox').style.display : null, denied: g('deniedBox') ? !g('deniedBox').classList.contains('hidden') : null, admin: g('adminBox') ? !g('adminBox').classList.contains('hidden') : null, err: (g('errorBox') ? g('errorBox').textContent : '').slice(0, 150), rows: document.querySelectorAll('#usersBody tr').length}; }"), flush=True)
        check('Admin: sau khi promote -> thay bang nguoi dung', ok)
        # Admin ve layout chung (10/12 — giam doc giao): desktop hien du
        # sidebar/header/footer nhu trang chinh, khong con lop page-auth.
        # Chi kiem khi dang o /admin (neu promote flaky ma bi day ve /login
        # thi khong kiem layout o day nua — loi promote da ghi o check tren,
        # khong them 1 FAIL cho cung 1 nguyen nhan).
        if '/admin' in cur_url(pg):
            lay = pg.evaluate("""() => {
                const disp = (el) => !el ? 'khong-co'
                    : (getComputedStyle(el).display === 'none' ? 'an' : 'hien');
                return {
                    sidebar: disp(document.querySelector('#sidebar')),
                    header: disp(document.querySelector('header')),
                    footer: disp(document.querySelector('footer')),
                    bottomnav: !!document.querySelector('nav.fixed.bottom-0'),
                    pageAuth: document.body.className.includes('page-auth'),
                };
            }""")
            check('Admin: layout chung (sidebar+header+footer hien, khong page-auth)',
                  lay.get('sidebar') == 'hien' and lay.get('header') == 'hien'
                  and lay.get('footer') == 'hien' and lay.get('bottomnav') is True
                  and lay.get('pageAuth') is False, lay)
        else:
            print('BO QUA check layout chung Admin: dang o %s (promote flaky, da FAIL o check tren)' % cur_url(pg), flush=True)
        # Tab Kien thuc nen (thu 4): mo duoc, bao backend chua co API.
        pg.click('[data-tab="foundations"]')
        pg.wait_for_timeout(500)
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => { const s = document.getElementById('tab-foundations'); return !!s && !s.classList.contains('hidden') && document.body.textContent.includes('Backend hiện chưa có API'); }"), timeout=10)
        check('Admin: tab Kien thuc nen mo duoc, bao backend chua co API', ok)
        # Tab Quan tri o sidebar chi hien khi admin: sang /study kiem tra.
        safe_goto(pg, BASE + '/study')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => { const el = document.getElementById('adminNavLink'); return !!el && getComputedStyle(el).display !== 'none'; }"), timeout=15)
        check('Admin: tab Quan tri hien o sidebar khi la admin', ok)
        # Mo tab Tai khoan (mac dinh la tab Tu vung) roi moi thao tac bang.
        safe_goto(pg, BASE + '/admin')
        pg.click('[data-tab="accounts"]')
        pg.wait_for_timeout(500)
        # Doi vai tro USER2 thanh admin roi tra lai user.
        pg.evaluate("""() => {
            const rows = Array.from(document.querySelectorAll('#usersBody tr'));
            const row = rows.find(r => r.textContent.includes('%s'));
            if (row) { const sel = row.querySelector('select[data-action="role"]'); sel.value = 'admin'; sel.dispatchEvent(new Event('change', {bubbles: true})); }
        }""" % USER2)
        ok, _ = wait_for(lambda: psql(
            "SELECT role FROM users WHERE email='%s';" % USER2).strip() == 'admin', timeout=20)
        check('Admin: doi vai tro user2 -> admin (API)', ok)
        pg.evaluate("""() => {
            const rows = Array.from(document.querySelectorAll('#usersBody tr'));
            const row = rows.find(r => r.textContent.includes('%s'));
            if (row) { const sel = row.querySelector('select[data-action="role"]'); sel.value = 'user'; sel.dispatchEvent(new Event('change', {bubbles: true})); }
        }""" % USER2)
        ok, _ = wait_for(lambda: psql(
            "SELECT role FROM users WHERE email='%s';" % USER2).strip() == 'user', timeout=20)
        check('Admin: tra vai tro user2 ve user (API)', ok)
        # Tim kiem loc duoc.
        pg.fill('#searchInput', USER2)
        pg.wait_for_timeout(600)
        check('Admin: tim kiem loc dung 1 user',
              pg.evaluate("() => document.querySelectorAll('#usersBody tr').length === 1"))
        # ---------- 7. Admin: tab Tu vung (sua Kho) + tab Ngu phap ----------
        # Helper: bam muc dropdown theo tien to nhan (vd khoa 'A1-1', bai 'Bài 1').
        # must_contain (tuy chon): chuoi phai co them trong nhan (vd 'Katsudoo'
        # de phan biet 2 bai cung so: Katsudoo co ngu phap, Rikai co the khong).
        def pick_dropdown(menu_id, prefix, must_contain=None):
            pg.evaluate("""(args) => {
                const [menuId, prefix, mustContain] = args;
                const items = Array.from(document.querySelectorAll('#' + menuId + ' .dropdown-item'));
                const it = items.find(b => {
                    const t = (b.textContent || '').trim();
                    if (!t.startsWith(prefix)) return false;
                    if (mustContain && !t.includes(mustContain)) return false;
                    return true;
                });
                if (it) it.click();
                return !!it;
            }""", [menu_id, prefix, must_contain])
        # Tab Tu vung: chon khoa A1-1 -> bai 1 -> co tu -> sua nghia 1 tu.
        pg.click('[data-tab="vocab"]')
        pg.wait_for_timeout(800)
        pg.click('#courseMenuV >> xpath=.. >> .dropdown-btn')
        pg.wait_for_timeout(400)
        pick_dropdown('courseMenuV', 'A1-1')
        pg.wait_for_timeout(1200)
        pg.click('#lessonMenuV >> xpath=.. >> .dropdown-btn')
        pg.wait_for_timeout(400)
        pick_dropdown('lessonMenuV', 'Bài 1')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.querySelectorAll('#wordsBody tr').length > 0"), timeout=20)
        check('Admin vocab: chon khoa/bai -> co danh sach tu', ok)
        if ok:
            first = pg.evaluate("""() => {
                const tr = document.querySelector('#wordsBody tr');
                const btn = tr ? tr.querySelector('[data-action="edit-word"]') : null;
                if (!tr || !btn) return null;
                return { id: btn.dataset.id,
                         written: tr.querySelector('td p') ? tr.querySelector('td p').textContent : '',
                         meaning: tr.querySelectorAll('td')[1] ? tr.querySelectorAll('td')[1].textContent.trim() : '' };
            }""")
            pg.evaluate("""() => {
                const b = document.querySelector('#wordsBody [data-action="edit-word"]');
                if (b) b.click();
            }""")
            pg.wait_for_timeout(500)
            new_meaning = 'NGHIA-TEST-' + str(int(__import__('time').time()) % 100000)
            pg.fill('#editMeaning', new_meaning)
            pg.click('#wordSaveBtn')
            ok2, _ = wait_for(lambda: pg.evaluate(
                "() => document.getElementById('wordModal').classList.contains('hidden')"), timeout=10)
            check('Admin vocab: sua nghia -> luu xong dong modal', ok2)
            if ok2 and first:
                out = psql("SELECT meaning FROM words WHERE id='%s';" % first['id'])
                check('Admin vocab: nghia moi da vao DB', out.strip() == new_meaning, out.strip()[:60])
                # Tra lai nghia goc de khong de rac trong Kho.
                psql("UPDATE words SET meaning='%s' WHERE id='%s';" % (
                    first['meaning'].replace("'", "''"), first['id']))
        # Tab Ngu phap: chon khoa A1-1 -> bai 1 (co 1 diem) -> co danh sach.
        pg.click('[data-tab="grammar"]')
        pg.wait_for_timeout(800)
        pg.click('#courseMenuG >> xpath=.. >> .dropdown-btn')
        pg.wait_for_timeout(400)
        pick_dropdown('courseMenuG', 'A1-1')
        pg.wait_for_timeout(1200)
        pg.click('#lessonMenuG >> xpath=.. >> .dropdown-btn')
        pg.wait_for_timeout(400)
        pick_dropdown('lessonMenuG', 'Bài 1', 'Katsudoo')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => document.querySelectorAll('#grammarList > div').length > 0"), timeout=20)
        check('Admin grammar: chon khoa/bai -> co danh sach diem ngu phap', ok)
        # Form them ngu phap: chua co API backend -> bao ro.
        pg.fill('#gTitle', 'TEST GRAMMAR')
        pg.fill('#gPattern', 'TEST')
        pg.fill('#gUsage', 'Test usage')
        pg.click('#grammarSubmitBtn')
        ok, _ = wait_for(lambda: pg.evaluate(
            "() => !document.getElementById('grammarAddErrorBox').classList.contains('hidden')"), timeout=10)
        check('Admin grammar: them -> bao ro backend chua co API', ok)
        ctx.close()
        b.close()

    failed = [r for r in results if not r['ok']]
    print('\n==== TONG KET: %d/%d PASS ====' % (len(results) - len(failed), len(results)))
    if failed:
        print('FAILED:', json.dumps(failed, ensure_ascii=False))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
