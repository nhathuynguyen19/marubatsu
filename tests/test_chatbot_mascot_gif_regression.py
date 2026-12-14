"""Linh vat chatbot idle/working B (Chu tich chon 21:28 14/12/2026).

Idle v5 mac dinh; gui/thinking/tool/stream -> working B ba cham nghi;
hoan tat/Dung/loi ket thuc -> idle. Anh trang tri (alt rong,
aria-hidden), trang thai doc qua aria-live rieng, reduced-motion dung
PNG tinh dung trang thai, preload ca hai de khong nhap nhay.
"""
import os

ROOT = os.path.join(os.path.dirname(__file__), '..')
JS = open(os.path.join(ROOT, 'frontend/assets/chatbot.js'),
          encoding='utf-8').read()
BOTTOM = open(os.path.join(ROOT, 'frontend/src/partials/bottomnav.html'),
              encoding='utf-8').read()
GEN_SW = open(os.path.join(ROOT, 'tools/gen-sw.py'), encoding='utf-8').read()
IMG = os.path.join(ROOT, 'frontend/assets/img')
ASSETS = {
    'idle_gif': 'chatbot-mascot-idle.gif',
    'idle_png': 'chatbot-mascot-idle-front.png',
    'working_gif': 'chatbot-mascot-working.gif',
    'working_png': 'chatbot-mascot-working-front.png',
}


def test_mascot_assets_light_and_animated():
    for name in ASSETS.values():
        assert os.path.exists(os.path.join(IMG, name)), name
    for key in ('idle_gif', 'working_gif'):
        data = open(os.path.join(IMG, ASSETS[key]), 'rb').read()
        assert data[:6] in (b'GIF87a', b'GIF89a')
        assert len(data) < 180_000, (key, len(data))
        assert data.count(b'\x21\xf9') > 50, key
    for key in ('idle_png', 'working_png'):
        data = open(os.path.join(IMG, ASSETS[key]), 'rb').read()
        assert data[:8] == b'\x89PNG\r\n\x1a\n'
        assert len(data) < 20_000, (key, len(data))
    # Ban mot trang thai v4 / working A khong con duoc tham chieu.
    for src in (JS, BOTTOM, GEN_SW):
        assert "'assets/img/chatbot-mascot.gif'" not in src
        assert 'chatbot-mascot-working-a' not in src


def test_mascot_state_lifecycle_preload_and_reduced_motion():
    for name in ASSETS.values():
        assert name in JS, name
    # Mac dinh idle o tab mobile tinh va node JS tao.
    assert 'data-mascot-state="idle"' in BOTTOM
    assert ASSETS['idle_gif'] in BOTTOM
    assert ASSETS['idle_png'] in BOTTOM
    assert '(prefers-reduced-motion: reduce)' in BOTTOM
    # Preload ca GIF/PNG hai trang thai, chi mot lan.
    assert 'function preloadMascotAssets()' in JS
    assert 'new Image()' in JS
    assert 'preloadMascotAssets();' in JS
    # Mot nguon processing duy nhat: setProcessing -> syncOrbState ->
    # syncMascotState; ask bat true, moi ket thuc ask/stop/error ve false.
    assert 'function syncMascotState()' in JS
    assert "state.processing && !(state.askRun && state.askRun.stopped)" in JS
    assert 'syncMascotState();' in JS
    assert 'setProcessing(true);' in JS
    assert JS.count('setProcessing(false);') >= 3
    assert 'function stopAsk()' in JS
    # Doi ca source reduced-motion lan img GIF tren moi linh vat.
    assert "querySelectorAll('.mb-mascot')" in JS
    assert "pic.setAttribute('data-mascot-state', mascotState)" in JS
    assert "source.setAttribute('srcset', assets.png)" in JS
    assert 'img.src = assets.gif' in JS


def test_mascot_decorative_with_separate_aria_live_status():
    assert 'alt=""' in BOTTOM
    assert "img.alt = ''" in JS
    assert 'aria-hidden="true"' in BOTTOM
    assert "img.setAttribute('aria-hidden', 'true')" in JS
    assert "aria-label', 'Hỏi Marubatsu'" in JS
    assert 'aria-label="Chatbot"' in BOTTOM
    # Trang thai doc mot lan moi chuyen, khong doc ten anh/GIF.
    assert "status.setAttribute('role', 'status')" in JS
    assert "status.setAttribute('aria-live', 'polite')" in JS
    assert "'Đang trả lời…'" in JS
    assert "'Đã trả lời xong.'" in JS
    assert "'Đã dừng trả lời.'" in JS


def test_mascot_precached_deferred_not_critical():
    # Dev tach SHELL_CRITICAL/DEFERRED: linh vat o deferred.
    # Main truoc cache HTML an toan chi co mot danh sach shell:
    # van phai precache du bon asset, khong doi cau truc SW main.
    if 'shell_deferred = [' in GEN_SW:
        critical = GEN_SW.split('shell_deferred = [', 1)[0]
        deferred = GEN_SW.split('shell_deferred = [', 1)[1]
        for name in ASSETS.values():
            assert f"'assets/img/{name}'" in deferred, name
            assert f"'assets/img/{name}'" not in critical, name
    else:
        for name in ASSETS.values():
            assert f"'assets/img/{name}'" in GEN_SW, name
