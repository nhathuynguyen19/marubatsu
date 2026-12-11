"""Kiem tra co che so sanh SHA (/__manifest) cua Marubatsu.
May chu thu: VM http://127.0.0.1:3000 (secure context -> duong Service Worker).
Duong khong-SW (nhu dien thoai qua LAN): chay voi BASE_PLAIN = URL Tailscale cua
laptop (http://100.71.127.107:3000) sau khi serve.py tren laptop da co /__manifest.
Chay voi server co /__manifest + route sach tieng Anh (/lookup, /kana...).
"""
import json, re, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright

FE = '/home/hatch/workspace/marubatsu/frontend'
BASE_SECURE = 'http://127.0.0.1:3000'
BASE_PLAIN = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].startswith('http') else 'http://100.71.127.107:3000'
SW_ONLY = 'sw-only' in sys.argv
CACHE = re.search(r"var CACHE = '([^']+)'", open(FE + '/sw.js', encoding='utf-8').read()).group(1)
LOOKUP = '/lookup'
results = []

def check(name, ok, detail=''):
    results.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:200]})
    print(('PASS' if ok else 'FAIL'), '-', name, ('| ' + str(detail)[:160] if detail else ''))

def manifest():
    with urllib.request.urlopen(BASE_SECURE + '/__manifest', timeout=8) as r:
        return json.load(r)

def set_marker(on):
    """Them/bo dau hieu v2 vao tra-cuu.html + index.html + app.css (de thay doi SHA)."""
    for html in ('tra-cuu.html', 'index.html'):
        p = f'{FE}/{html}'
        s = open(p, encoding='utf-8').read()
        if on:
            s = s.replace('<body', '<body data-manifest-test="v2"', 1)
        else:
            s = s.replace('<body data-manifest-test="v2"', '<body', 1)
        open(p, 'w', encoding='utf-8').write(s)
    p = f'{FE}/assets/app.css'
    s = open(p, encoding='utf-8').read()
    if on:
        s += '\n/* manifest-test-v2 */\n'
    else:
        s = s.replace('\n/* manifest-test-v2 */\n', '')
    open(p, 'w', encoding='utf-8').write(s)

def wait_for(fn, timeout=30, desc=''):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        try:
            last = fn()
            if last:
                return True, last
        except Exception as e:
            last = str(e)[:120]
        time.sleep(0.5)
    return False, last

try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)

        # ---------- 1. Duong Service Worker (secure context) ----------
        ctx = b.new_context(viewport={'width': 1280, 'height': 800})
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(BASE_SECURE + '/study', wait_until='load')
        pg.wait_for_timeout(2500)
        try:
            ok = pg.wait_for_function("() => navigator.serviceWorker.ready.then(() => true)", timeout=15000)
            check('SW: da dang ky + kich hoat', True)
        except Exception as e:
            check('SW: da dang ky + kich hoat', False, str(e)[:120])
        ok, n = wait_for(lambda: pg.evaluate(
            "async () => { const c = await caches.open('" + CACHE + "'); return (await c.keys()).length; }"),
            timeout=60)
        check('SW: precache du file + manifest da luu', ok and n >= 148, n)
        check('SW: manifest da luu trong cache', pg.evaluate(
            "async () => { const c = await caches.open('" + CACHE + "'); return !!(await c.match('__manifest')); }"))
        v1 = manifest()['version']
        check('SW: lay duoc manifest V1 tu server', bool(v1), v1[:12])

        set_marker(True)
        v2 = manifest()['version']
        check('doi file lam manifest doi version', v2 != v1, v2[:12])
        pg.reload(wait_until='load')
        pg.wait_for_timeout(3000)
        # Chuyen tab Tra cuu (iframe) — phai thay ban v2.
        pg.click("aside#sidebar a[href='/lookup']")
        ok, _ = wait_for(lambda: pg.frame_locator(
            'iframe[src="/lookup"]').locator('body').get_attribute('data-manifest-test') == 'v2', timeout=15)
        check('SW: tai lai trang thay ban moi (Tra cuu = v2)', ok)
        m = manifest()
        h = pg.evaluate("""async () => {
            const c = await caches.open('marubatsu-v3');
            const r = await c.match('assets/app.css');
            const buf = await r.arrayBuffer();
            const d = await crypto.subtle.digest('SHA-256', buf);
            return [...new Uint8Array(d)].map(x => x.toString(16).padStart(2, '0')).join('');
        }""")
        check('SW: app.css trong cache khop SHA server', h == m['files']['assets/app.css'], h[:12])

        # Offline: ban moi van con. Luu y: sau khi bam tab Tra cuu, URL dang la /lookup
        # (khong co #writeGrid) nen phai quay ve tab Hoc truoc khi tai lai offline.
        # Khi iframe dang hien, sidebar cua trang goc bi an nen dung Back cua trinh duyet
        # (shell xu ly popstate: quay ve tai lieu goc, khong tai lai).
        pg.go_back()
        pg.wait_for_function("() => location.pathname === '/study' && !!document.querySelector('#writeGrid, #wgrid')", timeout=15000)
        ctx.set_offline(True)
        pg.reload(wait_until='load')
        pg.wait_for_timeout(2500)
        check('SW OFFLINE: trang van tai duoc (ban moi)', pg.evaluate(
            "() => document.querySelector('#writeGrid, #wgrid') !== null"))
        pg.click("aside#sidebar a[href='/lookup']")
        ok, _ = wait_for(lambda: pg.frame_locator(
            'iframe[src="/lookup"]').locator('body').get_attribute('data-manifest-test') == 'v2', timeout=15)
        check('SW OFFLINE: Tra cuu van la ban moi v2', ok)
        ctx.set_offline(False)
        check('SW: khong co loi trang nghiem trong', len(errors) == 0, errors[:2])
        ctx.close()

        # Khoi phuc file goc -> manifest ve V1.
        set_marker(False)
        check('khoi phuc file: manifest ve V1', manifest()['version'] == v1)

        if SW_ONLY:
            print('chi chay duong SW (bo qua duong LAN)', flush=True)
            _f = [r for r in results if not r['ok']]
            print('\n==== TONG KET (SW): %d/%d PASS ====' % (len(results) - len(_f), len(results)))
            if _f:
                print('FAILED:', json.dumps(_f, ensure_ascii=False))
            raise SystemExit(1 if _f else 0)

        # ---------- 2. Duong trang tu kiem tra (khong secure, nhu dien thoai qua LAN) ----------
        # Ghi chu: khong co origin khong-secure nao toi duoc tu VM (198.19.0.2 bi reset,
        # Tailscale HTTP khong toi, /etc/hosts chi doc) nen phan nay chay tren cung server
        # 127.0.0.1 nhung: (a) chan sw.js de khong co SW nao (mo phong dien thoai),
        # (b) chay code kiem tra that trong trang voi dieu kien bao ve duoc bo qua
        # (chi dong dieu kien nay, con lai la code san pham nguyen ven).
        # Dieu kien bao ve duoc kiem tra rieng: tren secure origin no phai bo qua.
        _src = open(FE + '/assets/sw-register.js', encoding='utf-8').read()
        _start = _src.index('/* Kiem tra phien ban khi KHONG co Service Worker')
        _iife = _src[_start:]
        _iife = _iife.replace(
            "if (('serviceWorker' in navigator) && window.isSecureContext) return;",
            "if (false) return; /* TEST: bo qua dieu kien bao ve SW */", 1)
        assert 'TEST: bo qua dieu kien' in _iife

        def run_check(p):
            p.evaluate(_iife)

        ctx2 = b.new_context(viewport={'width': 390, 'height': 844})
        ctx2.route('**/sw.js', lambda route: route.abort())
        pg2 = ctx2.new_page()
        errors2 = []
        pg2.on('pageerror', lambda e: errors2.append(str(e)))
        pg2.goto(BASE_SECURE + '/lookup', wait_until='load')
        pg2.wait_for_timeout(3000)
        check('LAN: khong co SW (da chan sw.js, mo phong dien thoai)', pg2.evaluate(
            "() => !navigator.serviceWorker.controller"))
        check('LAN: code that bo qua khi co SW (secure origin)', pg2.evaluate(
            "() => localStorage.getItem('marubatsu-manifest') === null"))
        run_check(pg2)
        pg2.wait_for_timeout(1500)
        check('LAN: lan dau chi luu manifest, khong tu tai lai', pg2.evaluate(
            "() => performance.now() > 1200"))
        check('LAN: manifest da luu o localStorage', pg2.evaluate(
            "() => { try { return JSON.parse(localStorage.getItem('marubatsu-manifest')).version.length > 0; } catch (e) { return false; } }"))

        set_marker(True)
        check('LAN: doi file lam manifest doi version', manifest()['version'] != v1)
        pg2.reload(wait_until='load')
        pg2.wait_for_timeout(2000)
        run_check(pg2)
        ok, _ = wait_for(lambda: pg2.evaluate(
            "() => { try { return JSON.parse(localStorage.getItem('marubatsu-manifest')).version; } catch (e) { return ''; } }") == manifest()['version'], timeout=15)
        check('LAN: localStorage cap nhat len manifest moi', ok)
        ok, _ = wait_for(lambda: pg2.evaluate(
            "() => document.body.dataset.manifestTest === 'v2'"), timeout=15)
        check('LAN: trang tai lai hien ban moi (v2)', ok)
        check('LAN: app.css trong HTTP cache la ban moi', pg2.evaluate(
            "async () => (await (await fetch('assets/app.css')).text()).includes('manifest-test-v2')"))
        pg2.wait_for_timeout(5000)
        check('LAN: khong vong lap tai lai', pg2.evaluate("() => performance.now() > 4500"))
        check('LAN: khong co loi trang nghiem trong', len(errors2) == 0, errors2[:2])
        ctx2.close()
        b.close()

        set_marker(False)
        check('khoi phuc lan 2: manifest ve V1', manifest()['version'] == v1)
finally:
    # Luon tra file ve trang thai goc du test co loi giua chung.
    set_marker(False)

failed = [r for r in results if not r['ok']]
print('\n==== TONG KET: %d/%d PASS ====' % (len(results) - len(failed), len(results)))
if failed:
    print('FAILED:', json.dumps(failed, ensure_ascii=False))
    sys.exit(1)
