"""Regression CACHE tu dong theo ban build (Chu tich chot 14/12/2026).

Loi cu: so CACHE bump tay o hai cho (tools/gen-sw.py + frontend/sw.js)
moi release; hai release song song trung so (vd #494/#495), sot mot
cho la trinh duyet ket shell cu, dev/main lech so (v37 vs v95).

Hop dong moi: file tren dia chi chua placeholder marubatsu-__BUILD__;
server thay luc phuc vu /sw.js bang ten duy nhat theo noi dung ban
build (build_cache_name). Test dung trinh tu that: release 1 ->
release 2 -> rollback ve release 1, hai release song song tu cung
goc, deploy lai cung noi dung, ma build qua env.
"""
import os
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.frontend import (
    SW_CACHE_PLACEHOLDER,
    build_cache_name,
    create_frontend_router,
    render_sw_js,
)

ROOT = Path(__file__).resolve().parent.parent
CACHE_NAME_RE = re.compile(r"^marubatsu-[0-9a-f]{16}$")
SERVED_CACHE_RE = re.compile(r"var CACHE = '(marubatsu-[^']+)';")


def _make_frontend(root: Path, shell: str) -> Path:
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "sw.js").write_text(
        "var CACHE = '%s';\nvar SHELL_CRITICAL = ['/'];\n" % SW_CACHE_PLACEHOLDER,
        encoding="utf-8",
    )
    (root / "home.html").write_text(
        "<html><body>%s</body></html>" % shell, encoding="utf-8"
    )
    (root / "assets" / "app.css").write_text(
        "/* %s */" % shell, encoding="utf-8"
    )
    return root


def _touch_newer(path: Path) -> None:
    st = path.stat()
    os.utime(path, (st.st_atime + 5, st.st_mtime + 5))


def _served_cache(root: Path) -> str:
    app = FastAPI()
    app.include_router(create_frontend_router(root))
    with TestClient(app) as client:
        r = client.get("/sw.js")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"
    m = SERVED_CACHE_RE.search(r.text)
    assert m, r.text[:200]
    return m.group(1)


@pytest.fixture(autouse=True)
def _no_build_id_env(monkeypatch):
    for name in ("MARUBATSU_BUILD_ID", "GIT_SHA", "KOYEB_DEPLOYMENT_ID"):
        monkeypatch.delenv(name, raising=False)


def test_khong_con_so_cache_bump_tay():
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    sw = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
    for text in (gen_sw, sw):
        assert SW_CACHE_PLACEHOLDER in text
        # Khong con dang marubatsu-v<so> ghi tay o nguon sinh/file sinh.
        assert not re.search(r"marubatsu-v\d+", text)


def test_hai_release_lien_tiep_va_rollback(tmp_path):
    """Dung trinh tu deploy: ban 1 len, ban 2 len thay, rollback ban 1."""
    root = _make_frontend(tmp_path / "fe", "release-1")
    cache_1 = _served_cache(root)
    assert CACHE_NAME_RE.match(cache_1)
    assert cache_1 != SW_CACHE_PLACEHOLDER

    # Release 2: doi noi dung shell tren cung cay (nhu deploy ban moi).
    (root / "assets" / "app.css").write_text("/* release-2 */", encoding="utf-8")
    _touch_newer(root / "assets" / "app.css")
    cache_2 = _served_cache(root)
    assert CACHE_NAME_RE.match(cache_2)
    assert cache_2 != cache_1, "release moi phai co CACHE moi"

    # Rollback: tra noi dung ve ban 1 -> dung CACHE cua ban 1, khac ban 2
    # nen trinh duyet cai lai SW va precache shell ban rollback.
    (root / "assets" / "app.css").write_text("/* release-1 */", encoding="utf-8")
    _touch_newer(root / "assets" / "app.css")
    assert _served_cache(root) == cache_1


def test_hai_release_song_song_khong_trung_cache(tmp_path):
    """Hai nhanh tu cung goc, doi khac nhau: CACHE khac nhau, khong can
    phoi hop so; deploy lai cung noi dung thi cung CACHE (idempotent)."""
    base = _make_frontend(tmp_path / "base", "base")
    rel_a = _make_frontend(tmp_path / "a", "release-a")
    rel_b = _make_frontend(tmp_path / "b", "release-b")
    rel_a_again = _make_frontend(tmp_path / "a2", "release-a")

    caches = {build_cache_name(p) for p in (base, rel_a, rel_b)}
    assert len(caches) == 3
    assert build_cache_name(rel_a) == build_cache_name(rel_a_again)


def test_ma_build_env_doi_cache_du_noi_dung_giu_nguyen(tmp_path, monkeypatch):
    root = _make_frontend(tmp_path / "fe", "same")
    plain = build_cache_name(root)
    monkeypatch.setenv("MARUBATSU_BUILD_ID", "deploy-20261214-001")
    with_build = build_cache_name(root)
    assert with_build != plain
    assert CACHE_NAME_RE.match(with_build)
    # Ma build chi tron vao bam, khong lo nguyen van ra ten cache/sw.js.
    assert "deploy-20261214-001" not in render_sw_js(root).decode("utf-8")


def test_so_version_ghi_tay_con_sot_van_duoc_thay(tmp_path):
    """Ban cu/cherry-pick con marubatsu-v95 trong sw.js: server van thay
    bang CACHE tu dong, khong phuc vu so ghi tay ra ngoai."""
    root = _make_frontend(tmp_path / "fe", "legacy")
    (root / "sw.js").write_text(
        "var CACHE = 'marubatsu-v95';\n", encoding="utf-8"
    )
    served = _served_cache(root)
    assert CACHE_NAME_RE.match(served)
    assert served != "marubatsu-v95"
