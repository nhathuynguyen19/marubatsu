"""Regression icon logo cat sat (Chu tich duyet 14/12/2026).

Ban goc 1600px co noi dung chi chiem ~71% khung nen icon hien thi nho.
Bo asset dung that (64/128/apple-touch 180/favicon.ico) phai la ban cat
sat: noi dung alpha chiem ~96% khung, giu trong suot, dung kich thuoc
khai bao. PWA standalone 15/12/2026 them manifest + icon 192/512/maskable
(khoa o tests/test_pwa_standalone_regression.py).
"""
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

PNG_ASSETS = {
    "assets/img/icon-marubatsu-64.png": 64,
    "assets/img/icon-marubatsu-128.png": 128,
    "assets/img/apple-touch-icon.png": 180,
}


def _png_rgba(data):
    """Giai ma PNG RGBA 8-bit non-interlaced (dinh dang asset icon)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = b""
    width = height = bit_depth = color_type = interlace = None
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height, bit_depth, color_type, _c, _f, interlace = struct.unpack(
                ">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat += chunk
        elif kind == b"IEND":
            break
        pos += 12 + length
    assert (bit_depth, color_type, interlace) == (8, 6, 0), (
        bit_depth, color_type, interlace)
    raw = zlib.decompress(idat)
    stride = width * 4
    rows = []
    prev = bytearray(stride)
    offset = 0
    for _y in range(height):
        filt = raw[offset]
        offset += 1
        row = bytearray(raw[offset:offset + stride])
        offset += stride
        if filt == 1:
            for i in range(4, stride):
                row[i] = (row[i] + row[i - 4]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = row[i - 4] if i >= 4 else 0
                row[i] = (row[i] + ((left + prev[i]) // 2)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                a = row[i - 4] if i >= 4 else 0
                b = prev[i]
                c = prev[i - 4] if i >= 4 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pred) & 0xFF
        else:
            assert filt == 0, filt
        rows.append(bytes(row))
        prev = row
    return width, height, rows


def _alpha_bbox_ratio(data):
    width, height, rows = _png_rgba(data)
    min_x, min_y, max_x, max_y = width, height, -1, -1
    for y, row in enumerate(rows):
        for x in range(width):
            # >8 bo qua vien alpha rat mo do khu rang cua khi thu nho.
            if row[x * 4 + 3] > 8:
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)
    assert max_x >= 0, "icon trong suot hoan toan"
    # Goc khung phai trong suot (khong nen dac).
    assert rows[0][3] == 0 and rows[-1][-1] == 0
    return width, height, (max_x - min_x + 1) / width, (max_y - min_y + 1) / height


def test_icon_png_assets_tight_crop_and_declared_size():
    for rel, size in PNG_ASSETS.items():
        data = (FRONTEND / rel).read_bytes()
        width, height, ratio_x, ratio_y = _alpha_bbox_ratio(data)
        assert (width, height) == (size, size), rel
        assert 0.93 <= ratio_x <= 0.99, (rel, ratio_x)
        assert 0.93 <= ratio_y <= 0.99, (rel, ratio_y)


def test_favicon_ico_entries_tight_crop():
    data = (FRONTEND / "favicon.ico").read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1)
    sizes = []
    for i in range(count):
        entry = data[6 + i * 16:6 + (i + 1) * 16]
        w = entry[0] or 256
        h = entry[1] or 256
        byte_count, offset = struct.unpack("<II", entry[8:16])
        sizes.append(w)
        assert w == h
        width, height, ratio_x, ratio_y = _alpha_bbox_ratio(
            data[offset:offset + byte_count])
        assert (width, height) == (w, h)
        assert 0.90 <= ratio_x <= 1.0, (w, ratio_x)
        assert 0.90 <= ratio_y <= 1.0, (w, ratio_y)
    assert sorted(sizes) == [16, 32, 48, 64]


def test_icon_references_and_precache_stay_wired():
    layout = (FRONTEND / "src/layout.html").read_text(encoding="utf-8")
    standalone = (FRONTEND / "src/layout-standalone.html").read_text(encoding="utf-8")
    for text in (layout, standalone):
        assert 'rel="icon" type="image/png" sizes="64x64" href="assets/img/icon-marubatsu-64.png"' in text
        assert 'rel="apple-touch-icon" sizes="180x180" href="assets/img/apple-touch-icon.png"' in text
        assert '<link rel="manifest" href="manifest.webmanifest">' in text
    for rel in ("src/partials/header.html", "src/partials/sidebar.html",
                "src/partials/footer.html"):
        assert "assets/img/icon-marubatsu-64.png" in (
            FRONTEND / rel).read_text(encoding="utf-8"), rel
    # Home tien hoa (hero nhiem vu + khach A) khong con icon 128 trong hero;
    # icon 128 van precache qua gen-sw ben duoi.
    home = (FRONTEND / "src/content/home/index.html").read_text(encoding="utf-8")
    assert "homeGuestStage" in home
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    for rel in (*PNG_ASSETS, "favicon.ico"):
        assert rel in gen_sw, rel
