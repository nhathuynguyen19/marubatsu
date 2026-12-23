"""Test FastAPI phuc vu frontend tinh (gop chung service Koyeb).

QUAN TRONG (bai hoc su co 12:44): KHONG import app.main o cap module —
pytest nap moi file test luc thu thap (collection), truoc khi fixture
tich hop dat DATABASE_URL tam; import som lam `settings` dong bang URL
DB live. Vi vay import app.main TRONG ham helper (luc chay, sau tich
hop) — giong tests/test_routers.py. File nay cung dat ten de xep sau
tests/test_integration_postgres.py theo abc.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


def _app():
    from app.main import app

    return app


@pytest.fixture(scope="module")
def client():
    with TestClient(_app(), raise_server_exceptions=False) as c:
        yield c


def test_home_and_study_pages(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Marubatsu — Học tiếng Nhật mỗi ngày" in r.text
    r = client.get("/study")
    assert r.status_code == 200
    assert "Marubatsu · Học từ vựng" in r.text


def test_all_clean_routes_200(client):
    for path, title in [
        ("/grammar", "Ngữ pháp"),
        ("/foundations", "Kiến thức nền"),
        ("/lookup", "Tra cứu"),
        ("/add-words", "Ghi chép từ vựng"),
        ("/kana", "Bảng chữ cái"),
        ("/kanji", "Kanji"),
        ("/ranking", "Xếp hạng"),
        ("/login", "Đăng nhập"),
        ("/register", "Đăng ký"),
        ("/forgot-password", "Quên mật khẩu"),
        ("/reset-password", "Đặt lại mật khẩu"),
        ("/verify-email", "Xác minh email"),
        ("/profile", "Hồ sơ"),
        ("/admin", "Quản trị"),
    ]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert title in r.text, path


def test_old_routes_redirect_301(client):
    cases = [
        ("/ngu-phap", "/grammar"),
        ("/kien-thuc-nen", "/foundations"),
        ("/tra-cuu", "/lookup"),
        ("/bo-sung-tu-vung", "/add-words"),
        ("/bang-chu-cai", "/kana"),
        ("/index", "/study"),
        ("/home", "/"),
        ("/index.html", "/study"),
        ("/ngu-phap.html", "/grammar"),
    ]
    for path, target in cases:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"] == target, path


def test_version_and_manifest(client):
    r = client.get("/__version")
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-store"
    float(r.text.strip())  # repr(max_mtime) nhu serve.py — phai la so
    r = client.get("/__manifest")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert "version" in body and "files" in body
    assert "home.html" in body["files"]
    assert "index.html" in body["files"]


def test_static_assets_and_cache_headers(client):
    r = client.get("/assets/app.css")
    assert r.status_code == 200
    assert "max-age=86400" in r.headers["cache-control"]
    r = client.get("/sw.js")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"
    r = client.get("/study")
    assert "no-cache" in r.headers["cache-control"]


def test_hashed_assets_are_immutable():
    from app.frontend import cache_control

    # Ten co bam noi dung 12 hex: cache vinh vien.
    assert cache_control("assets/app.924f4b657894.css") == (
        "public, max-age=31536000, immutable"
    )
    assert "immutable" in cache_control(
        "assets/fonts/font.100.ebd0b58e4285.woff2"
    )
    # Ten thuong giu nguyen chinh sach cu.
    assert "max-age=86400" in cache_control("assets/app.css")
    assert "immutable" not in cache_control("assets/search.js")
    assert cache_control("sw.js") == "no-cache"
    assert "no-cache" in cache_control("index.html")


def test_unknown_path_serves_designed_404(client):
    r = client.get("/khong-co-trang-nay")
    assert r.status_code == 404
    assert "Không tìm thấy trang" in r.text


def test_api_still_works_and_unknown_api_is_json_404(client):
    r = client.get("/health")
    assert r.status_code == 200
    # /health co the kem them "catalog_cache": "unavailable" khi
    # preload cache that bai (buoc 1 ke hoach cache server) — chi
    # khang dinh status ok, khong ep toan bo body.
    assert r.json()["status"] == "ok"
    r = client.get("/openapi.json")
    assert r.status_code == 200
    r = client.get("/docs")
    assert r.status_code == 200
    # Duong dan API la ma: 404 JSON (khong phai trang 404.html).
    r = client.get("/study/khong-co")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")


def test_routes_match_serve_py():
    """ROUTES/OLD_ROUTES trong app/frontend.py phai khop serve.py
    (Code Controller giu serve.py) — lech la test nay rot.
    serve.py chi co o VM/laptop dev, khong co trong repo (PR #3 loai
    tru) nen tren CI/repo sach thi skip."""
    serve_path = ROOT / "serve.py"
    if not serve_path.exists():
        pytest.skip("serve.py khong co trong repo")
    spec = importlib.util.spec_from_file_location("serve_py", str(serve_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from app.frontend import OLD_ROUTES, ROUTES

    assert ROUTES == mod.ROUTES
    assert OLD_ROUTES == mod.OLD_ROUTES


def test_inject_matches_serve_py(client):
    """INJECT trong app/frontend.py phai khop serve.py — lech la rot.
    INJECT moi (10/12 ~14:55): fetch /__version 1 lan luc mo trang,
    luu vao window.__marubatsuVersion (baseline cho ensureFresh);
    KHONG poll lien tuc, KHONG tu tai lai trang.
    Ngoai le duy nhat: timer auto-sync 5 phut (anh chot 16:08) —
    setInterval(autoSyncTick, AUTO_SYNC_MS), day /sync/push, khong poll
    /__version.
    serve.py chi co o VM/laptop dev, khong co trong repo nen tren
    CI/repo sach thi skip (nhu test_routes_match_serve_py)."""
    serve_path = ROOT / "serve.py"
    if not serve_path.exists():
        pytest.skip("serve.py khong co trong repo")
    spec = importlib.util.spec_from_file_location("serve_py", str(serve_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from app.frontend import INJECT

    assert INJECT == mod.INJECT
    # Trang phuc vu phai co INJECT (khong co thi ensureFresh mat baseline).
    r = client.get("/study")
    assert r.status_code == 200
    assert "window.__marubatsuVersion" in r.text
    # Whitelist auto-sync (anh chot 16:08, thay quy tac cu "khong co
    # setInterval" cho RIENG tinh nang nay): timer 5 phut duy nhat duoc
    # phep la setInterval(autoSyncTick, AUTO_SYNC_MS) — day tien do qua
    # POST /sync/push, KHONG phai poll /__version. Moi setInterval( khac
    # deu rot (ke ca poller /__version cu).
    calls = re.findall(r"setInterval\s*\(", r.text)
    assert calls == ["setInterval("], calls
    assert r.text.count("setInterval(autoSyncTick, AUTO_SYNC_MS)") == 1
    assert "auto-sync 16:08" in r.text  # marker quyet dinh anh chot
    # Khong poll /__version: tham chieu duy nhat la INJECT fetch 1 lan
    # (fetch("/__version") — chuoi "__version" chi xuat hien 1 lan; ten
    # bien window.__marubatsuVersion khong chua chuoi con "__version").
    # Them bat ky tham chieu /__version nao (poller moi) cung rot.
    assert r.text.count("__version") == 1


def test_api_base_same_origin_in_built_files():
    """5 cho dinh nghia API_BASE phai dung same-origin (chi :8000 khi
    frontend chay rieng o :3000); khong con gan cung :8000 nua."""
    old = 'var API_BASE = "http://" + window.location.hostname + ":8000";'
    new = "window.location.port === '3000'"
    for rel in [
        "index.html",
        "tra-cuu.html",
        "ngu-phap.html",
        "assets/auth.js",
        "assets/offline-data.js",
    ]:
        text = (FRONTEND / rel).read_text(encoding="utf-8")
        assert old not in text, rel
        assert new in text, rel
        # ':8000' (co dau nhay — trong code) chi duoc xuat hien 1 lan —
        # trong nhanh port === '3000'; comment nhac :8000 khong tinh.
        assert text.count("':8000'") == 1, rel


def test_src_templates_and_sourcemaps_not_served(client):
    """Whitelist static (11/12): chi trang ROUTES + sw.js + assets/
    duoi tai san duoc phuc vu; src/, dotfile, .map, file la tra 404
    du file co tren dia."""
    for path in [
        "/src/layout-standalone.html",
        "/src/content/study/index.html",
        "/src/partials/btn-block.html",
        "/assets/auth.js.map",
        "/assets/auth.py",
        "/.env",
        "/Dockerfile",
    ]:
        r = client.get(path)
        assert r.status_code == 404, (path, r.status_code)
    for path in ["/sw.js", "/assets/auth.js", "/assets/app.css"]:
        r = client.get(path)
        assert r.status_code == 200, (path, r.status_code)
    # Manifest cung khong liet ke src/ hay .map.
    r = client.get("/__manifest")
    assert r.status_code == 200
    files = r.json()["files"]
    assert not any(name.startswith("src/") for name in files)
    assert not any(name.endswith(".map") for name in files)


def test_security_headers_present(client):
    """Moi response co header bao mat co ban (ra lo thong tin 11/12)."""
    for path in ["/study", "/health", "/khong-ton-tai"]:
        r = client.get(path)
        assert r.headers.get("x-content-type-options") == "nosniff", path
        assert r.headers.get("x-frame-options") == "SAMEORIGIN", path
        assert "frame-ancestors 'self'" in r.headers.get(
            "content-security-policy", ""
        ), path
        assert r.headers.get("referrer-policy") == "same-origin", path
        assert "camera=()" in r.headers.get("permissions-policy", ""), path


def test_content_only_10_views(client):
    """Content-only 10 view tab-shell: fragment khong layout, phuc vu
    duoc, vao manifest + precache SW (quyet dinh 12/12)."""
    slugs = [
        "home", "study", "grammar", "foundations", "kanji",
        "ranking", "lookup", "add-words", "kana", "admin",
    ]
    for slug in slugs:
        r = client.get(f"/content-only/{slug}.html")
        assert r.status_code == 200, slug
        assert f'data-content-only="{slug}"' in r.text, slug
        assert "data-title=" in r.text, slug
        assert "side-nav-item" not in r.text, slug
        assert 'src="assets/tab-shell' not in r.text, slug
    r = client.get("/__manifest")
    files = r.json()["files"]
    for slug in slugs:
        assert f"content-only/{slug}.html" in files, slug
    sw = (FRONTEND / "sw.js").read_text(encoding="utf-8")
    for slug in slugs:
        assert f"content-only/{slug}.html" in sw, slug
    # Duong dan la trong content-only van 404.
    r = client.get("/content-only/khong-co.html")
    assert r.status_code == 404
def test_script_defer_bootstrap_head(client):
    """Bootstrap head inline (theme + auth-gate), moi script ngoai defer.

    Ngoai le hep duy nhat: /lookup nap dong bo search.js + speak.js vi
    script inline ngay sau do lay alias window.MarubatsuSearch.kanaToRomaji
    luc parse (defer se chay sau inline va vo trang). Moi script ngoai
    khac tren moi route van phai defer.
    """
    import re

    sync_ok = re.compile(r'src="assets/(?:search|speak)(?:\.[0-9a-f]+)?\.js"')
    # A127: ui-state.js nho, nap dong bo o head de inline trang doc
    # trang thai da luu ngay luc khoi tao (defer chay sau inline).
    ui_state_ok = re.compile(r'src="assets/ui-state(?:\.[0-9a-f]+)?\.js"')
    for route in ("/", "/study", "/lookup", "/admin", "/login"):
        r = client.get(route)
        assert r.status_code == 200, route
        assert "marubatsu-theme" in r.text, route
        assert "auth-gate" in r.text, route
        for tag in re.findall(r'<script[^>]*src="[^"]*"[^>]*>', r.text):
            if route == "/lookup" and sync_ok.search(tag):
                continue
            if ui_state_ok.search(tag):
                continue
            assert "defer" in tag, (route, tag)


def test_shell_content_swap(client):
    """Shell dung chung: trang co section #content, tab-shell thay
    content-only thay vi iframe (12/12)."""
    for route in ("/", "/study", "/admin"):
        r = client.get(route)
        assert r.status_code == 200, route
        assert 'id="content"' in r.text, route
    shell = (FRONTEND / "assets" / "tab-shell.js").read_text(encoding="utf-8")
    assert "/content-only/" in shell
    assert "createElement('iframe')" not in shell
    assert "marubatsu:view-shown" in shell


def test_tab_switch_fast_no_cache_poison_appendchild_null():
    """QA331: roi Study nhanh sang Tra cuu/Xep hang khi fetch/script chua
    xong -> cache fragment ghi de view khac (Xep hang thieu, ket Tra cuu)
    + render async appendChild null. Guard goc: detach cache theo
    attachedView, shownView cap nhat ngay khi gan, executeScripts bo qua
    seq cu/parent null, bam lai view hien tai huy fetch dang cho, Ranking
    giu ref node luc init (thieu markup that thi throw, khong nuot)."""
    shell = (FRONTEND / "assets" / "tab-shell.js").read_text(encoding="utf-8")
    assert "cache[attachedView] = frag" in shell
    assert "cache[shownView]" not in shell
    assert "executeScripts(contentEl, seq)" in shell
    assert "seq !== goSeq || !old.parentNode" in shell
    assert "pendingView" in shell
    ranking = (FRONTEND / "src/content/ranking/index.html").read_text(
        encoding="utf-8")
    assert "var podiumEl = document.getElementById('podium')" in ranking
    assert "throw new Error('ranking: thieu" in ranking
    assert "document.getElementById('podium')" in ranking.split(
        "function render()")[0]


def test_study_null_guard_async_shell():
    from pathlib import Path

    src = Path("frontend/src/content/study/index.html").read_text(
        encoding="utf-8"
    )
    assert "dummy.dataset.missingId = id" in src
