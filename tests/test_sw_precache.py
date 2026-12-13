"""Regression giam precache SW (12/12): install chi SHELL_CRITICAL de
activated/controller som, font/data/route phu warm nen sau activate,
pill thong bao chuan bi offline trong sw-register.js.

Truoc day addAll ~170 muc (134 font + data) mat ~20s installing; tat
mang trong cua so do reload gap trang dino (QA live #351).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEN_SW = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
SW = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
SW_REGISTER = (ROOT / "frontend/assets/sw-register.js").read_text(encoding="utf-8")


def _list(name):
    m = re.search(r"var %s = \[(.*?)\];" % name, SW, re.S)
    assert m, name
    return re.findall(r"'([^']+)'", m.group(1))


def test_critical_nho_khong_font_data():
    critical = _list("SHELL_CRITICAL")
    assert 0 < len(critical) <= 35
    for core in ("/", "/study", "/lookup",
                 "content-only/home.html", "content-only/study.html",
                 "content-only/lookup.html",
                 "assets/img/icon-marubatsu-64.png"):
        assert core in critical, core
    assert not any(".woff2" in u or "assets/data/" in u for u in critical)
    for route in ("/grammar", "/admin", "/profile", "/login"):
        assert route not in critical, route


def test_deferred_chua_font_data_route_phu():
    deferred = _list("SHELL_DEFERRED")
    critical = _list("SHELL_CRITICAL")
    assert not set(critical) & set(deferred)
    assert sum(u.endswith(".woff2") for u in deferred) >= 100
    assert "assets/data/offline-a1-1.json" in deferred
    assert "assets/data/kana-strokes.json" in deferred
    for route in ("/grammar", "/foundations", "/add-words", "/kana",
                  "/login", "/register", "/profile", "/admin",
                  "content-only/grammar.html", "content-only/admin.html"):
        assert route in deferred, route


def test_install_chi_critical_allsettled_warm_sau_claim():
    # CACHE tu dong theo ban build: chi placeholder, khong bump tay.
    assert "CACHE = 'marubatsu-__BUILD__'" in GEN_SW
    assert "var CACHE = 'marubatsu-__BUILD__';" in SW
    assert "c.addAll(SHELL)" not in SW
    install = SW[SW.index("addEventListener('install'"):SW.index("function warmDeferred")]
    assert "SHELL_CRITICAL.map" in install
    assert "Promise.allSettled" in install
    assert "SHELL_DEFERRED.slice" not in install
    assert "SHELL_DEFERRED.map" not in install
    activate = SW[SW.index("addEventListener('activate'"):SW.index("function isApi")]
    # claim truoc warm de controller som, warm khong chan offline co ban.
    assert activate.index("clients.claim") < activate.index("warmDeferred()")
    warm = SW[SW.index("function warmDeferred"):SW.index("addEventListener('activate'")]
    assert "SHELL_DEFERRED" in warm
    assert "i < 5" in warm  # concurrency 5
    assert "c.match(u)" in warm  # bo qua muc da co
    assert "SHELL_CRITICAL.concat(SHELL_DEFERRED)" in warm
    # Warm tiep khi mo lai / co mang lai, khong ket toi ban SW sau.
    assert "marubatsu-warm-offline" in SW
    assert "marubatsu-warm-offline" in SW_REGISTER
    assert "addEventListener('online', askWarm)" in SW_REGISTER


def test_pill_chuan_bi_offline():
    assert "Đang chuẩn bị dùng offline…" in SW_REGISTER
    assert "Đã sẵn sàng dùng offline" in SW_REGISTER
    assert "Chưa chuẩn bị xong offline — giữ kết nối rồi mở lại trang" in SW_REGISTER
    assert "aria-live" in SW_REGISTER
    assert "offlineReadyPill" in SW_REGISTER
    # Chi lan dau chua controller; update da co controller khong hien pill.
    assert "if (hadController || pillDone || pillTimer) return;" in SW_REGISTER
    assert "}, 800);" in SW_REGISTER
    assert "prefers-reduced-motion" in SW_REGISTER
    assert "safe-area-inset-bottom" in SW_REGISTER
