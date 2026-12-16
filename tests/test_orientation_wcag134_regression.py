"""WCAG 1.3.4 Orientation.

Khong khoa huong man hinh: manifest khong co khoa "orientation",
khong goi screen.orientation.lock. Bo cuc ngang chieu cao thap
(844x390): sidebar sticky h-screen, nav flex-1 overflow-y-auto
nhung thieu min-h-0 nen flex item khong co duoc duoi chieu cao
noi dung -> muc Xep hang/Tra cuu/Ghi chep tran khoi viewport,
cuon trang cung khong toi (sticky), nav khong tu cuon duoc.
Nav phai co min-h-0 de co va cuon noi bo o moi chieu cao.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIDEBAR = (ROOT / "frontend/src/partials/sidebar.html").read_text(encoding="utf-8")
INPUT_CSS = (ROOT / "tools/input.css").read_text(encoding="utf-8")
APP_CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")
MANIFEST = json.loads((ROOT / "frontend/manifest.webmanifest").read_text(encoding="utf-8"))


def test_manifest_does_not_lock_orientation():
    assert "orientation" not in MANIFEST


def test_no_orientation_lock_api_in_assets():
    for js in (ROOT / "frontend/assets").glob("*.js"):
        assert "orientation.lock" not in js.read_text(encoding="utf-8", errors="ignore"), js.name


def test_sidebar_nav_can_shrink_and_scroll_at_low_height():
    m = re.search(r'<nav aria-label="Điều hướng chính" class="([^"]+)"', SIDEBAR)
    assert m, "sidebar nav not found"
    classes = m.group(1).split()
    assert "flex-1" in classes
    assert "overflow-y-auto" in classes
    # min-height:0 trong CSS (input + app) de nav co/cuon noi bo;
    # thieu no muc cuoi bi cat o ngang 844x390.
    for css in (INPUT_CSS, APP_CSS):
        assert "ORIENTATION-START" in css
        assert re.search(r"#sidebar > nav \{\s*min-height: 0;", css)


def test_generated_pages_carry_shrinkable_sidebar_nav():
    home = (ROOT / "frontend/home.html").read_text(encoding="utf-8")
    m = re.search(r'<nav aria-label="Điều hướng chính" class="([^"]+)"', home)
    assert m and "overflow-y-auto" in m.group(1).split()
