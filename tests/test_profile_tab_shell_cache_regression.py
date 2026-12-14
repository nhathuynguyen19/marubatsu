"""Profile la view tab-shell (Chu tich bao 09:40 14/12/2026).

Truoc day Profile khong nam trong VIEWS tab-shell va khong co
content-only: bam vao Profile tai lai document, Tro ve/chuyen tab
tu Profile cung tai lai trang dich, mat DOM state/scroll.
Regression khoa dung trinh tu: Profile phai la view shell co
content-only + precache SW, quay lai dung DOM cache (shell cache/
scrollY san co), hien lai doi chieu danh tinh de khong lo du lieu
tai khoan cu, handler chi chay khi DOM Profile dang gan.
QA exact-sequence dem GET: kiem-thu-scripts/
qa-profile-tab-shell-cache-20261214.py (8/8 ba co sang/toi+Minimal,
1 document, content-only/profile.html 1 lan, auth/me 0 GET lai).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "frontend"


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_profile_is_tab_shell_view_with_content_only():
    shell = _read("frontend/assets/tab-shell.js")
    assert "'/admin', '/profile'" in shell
    assert "'/profile': 'profile'" in shell
    assert "'/profile': 'Hồ sơ · Marubatsu'" in shell
    assert "'/ho-so.html': '/profile'" in shell
    # DOM cache + scroll theo view la co che quay lai khong GET/load lai.
    assert "cache[attachedView] = frag" in shell
    assert "window.scrollTo(0, scrollY[path] || 0)" in shell

    build = _read("tools/build-pages.py")
    assert "'chatbot', 'admin', 'profile'," in build
    fragment = _read("frontend/content-only/profile.html")
    assert 'data-content-only="profile"' in fragment
    assert "side-nav-item" not in fragment
    assert 'src="assets/tab-shell' not in fragment
    assert 'id="profileBox"' in fragment

    gen_sw = _read("tools/gen-sw.py")
    assert "'content-only/profile.html'" in gen_sw
    sw = _read("frontend/sw.js")
    assert "content-only/profile.html" in sw


def test_profile_page_loads_shell_and_guards_identity():
    src = _read("frontend/src/content/profile/index.html")
    assert '<script src="assets/tab-shell.js" defer></script>' in src
    # Handler khong chay khi shell kich hoat view khac (DOM da tach).
    assert "if (!document.getElementById('profileBox')) return;" in src
    # Hien lai tu DOM cache: doi chieu danh tinh, doi tai khoan/dang
    # xuat thi tai lai day du, cung tai khoan cap nhat tai cho.
    assert "marubatsu:view-shown" in src
    assert "ev.detail.view !== '/profile'" in src
    assert "String(cached.id) !== String(me.id)" in src
    assert "window.location.assign('/profile')" in src
    # Khong de len ban nhap dang go khi dong bo ten tu cache.
    assert "nameInput.value === (me.name || '')" in src


def test_avatar_menu_closes_when_opening_profile_in_shell():
    home = _read("frontend/home.html")
    generated = re.search(r'src="assets/(auth\.[0-9a-f]+\.js)"', home)
    assert generated, "home.html phai tham chieu auth generated co hash"

    for rel in ("frontend/assets/auth.js", f"frontend/assets/{generated.group(1)}"):
        auth = _read(rel)
        assert "menu.querySelector('a[href=\"/profile\"]')" in auth, rel
        # Trinh tu tien hoa cung khoa dang xuat #674: dang dang xuat thi
        # chan vao Ho so; binh thuong bam Ho so dong menu ngay trong shell.
        assert (
            "profileLink.addEventListener('click', function (e) {\n"
            "        if (logoutBusy) { e.preventDefault(); return; }\n"
            "        closeMenu();\n"
            "      });"
        ) in auth, rel
        assert "btn.setAttribute('aria-expanded', 'false')" in auth, rel
