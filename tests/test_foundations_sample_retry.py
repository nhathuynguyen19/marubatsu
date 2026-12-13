"""Regression 13/12: Kiến thức nền dính dữ liệu mẫu sau catalog 500.

Trình tự lỗi: mở trang lúc /catalog/foundations 500 -> fallback mẫu,
API hồi phục nhưng tab-shell giữ DOM, script không chạy lại nên mẫu
dính cả phiên; banner lại ghi sai "API chưa có đủ 15 nhóm thật" trong
khi DB có đủ 15 (sync/version count=15), lỗi là 500 ở dependency
catalog (đã sửa #507). Sửa: lỗi/rỗng không đánh dấu đã tải, quay lại
trang (view-shown) hoặc bấm Thử tải lại thì GET lại; đã có dữ liệu
thật thì không GET lại khi chuyển tab.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/foundations/index.html",
    ROOT / "frontend/kien-thuc-nen.html",
    ROOT / "frontend/content-only/foundations.html",
]


def test_sample_fallback_retries_and_banner_is_accurate():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        # Banner không còn khẳng định sai nguyên nhân.
        assert "chưa có đủ 15 nhóm thật" not in text, path
        assert "Chưa tải được dữ liệu thật" in text, path
        assert 'id="foundationsRetry"' in text, path
        # Load có guard: đã có dữ liệu thật/đang tải thì không GET lại.
        assert "function loadFoundations()" in text, path
        assert "if (foundationsLoaded || foundationsLoading) return;" in text, path
        assert "foundationsLoaded = !!(res.items && res.items.length);" in text, path
        # Retry đúng hai đường người dùng: quay lại trang + bấm nút.
        assert "marubatsu:view-shown" in text, path
        assert "ev.detail.view === '/foundations'" in text, path
        assert "getElementById('foundationsRetry')" in text, path
        # Lỗi chỉ fallback mẫu khi chưa có dữ liệu thật.
        assert "if (!usingApi) useSample();" in text, path
