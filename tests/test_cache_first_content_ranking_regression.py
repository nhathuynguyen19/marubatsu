"""Regression cache-first content-only + Ranking snapshot (Chủ tịch chốt 13/12).

Exact-sequence yêu cầu:
- Load/reload Home: prefetch content-only ranking/lookup trả từ precache
  SW, 0 GET mạng nền (không stale-while-revalidate cho content-only/*.html).
- Vào Ranking đã có snapshot: hiện dữ liệu cũ, 0 GET /ranking/data.
- Bấm Tải lại: đúng 1 GET period=all (cooldown chống spam giữ nguyên).
- Chưa có snapshot: GET lần đầu như cũ.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN_SW = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
SW = (ROOT / "frontend/sw.js").read_text(encoding="utf-8")
RANKING = (ROOT / "frontend/src/content/ranking/index.html").read_text(
    encoding="utf-8")


def _content_only_block(src: str) -> str:
    start = src.index("url.pathname.indexOf('/content-only/') === 0")
    end = src.index("// API: tra cache truoc", start)
    return src[start:end]


def test_content_only_cache_first_no_background_fetch():
    for src in (GEN_SW, SW):
        block = _content_only_block(src)
        # Có cache: trả ngay, không fetch nền.
        assert "if (hit) return hit;" in block
        # Chỉ fetch khi cache chưa có, rồi lưu vào cache.
        assert "return fetch(req)" in block
        assert "c.put(req, copy)" in block
        # Khối content-only đứng trước handler SWR tài sản cùng origin,
        # nên prefetch/go() không rơi xuống stale-while-revalidate.
        assert src.index("'/content-only/'") < src.index(
            "// Tai san cung origin: tra cache truoc, cap nhat nen.")
    # Precached sẵn cả hai file prefetch (lookup + ranking).
    assert "'content-only/lookup.html'" in GEN_SW
    assert "'content-only/ranking.html'" in GEN_SW


def test_ranking_snapshot_no_get_until_reload():
    tail = RANKING.rsplit("var snap0 = readSnapshot();", 1)[1]
    snap_branch, else_branch = tail.split("} else {", 1)
    # Có snapshot: hiện cũ + cooldown theo thời điểm snapshot, không GET.
    assert "CACHE = snap0.data;" in snap_branch
    assert "LAST_LOAD_AT = snap0.at || 0;" in snap_branch
    assert "applyPeriod(PERIOD);" in snap_branch
    assert "loadAll()" not in snap_branch
    assert "fetch(" not in snap_branch
    # Chưa có snapshot: skeleton + GET lần đầu đúng một đường period=all.
    assert "renderSkeleton();" in else_branch
    assert "loadAll();" in else_branch
    assert RANKING.count("/ranking/data?limit=100&period=all") == 1
    # Tải lại là đường GET duy nhất sau đó, cooldown chống spam giữ nguyên.
    assert "reloadEl.addEventListener('click', function () { loadAll(); })" \
        in RANKING
    assert "RELOAD_COOLDOWN_MS = 10000" in RANKING
