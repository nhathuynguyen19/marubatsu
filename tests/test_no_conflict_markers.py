"""Regression pageerror Kanji "Unexpected token '<<'" (13/12/2026).

Release cache Kanji #509/#510 cherry-pick lên main để sót dấu xung đột
merge (<<<<<<< HEAD / ======= / >>>>>>>) trong script trang Kanji:
trình duyệt parse lỗi ngay, cả trang chết dù API/cache đúng. Gốc sâu
hơn: modal Kanji dùng chung chỉ có trên main, dev vẫn modal inline nên
mỗi lần cherry-pick trang Kanji đều xung đột đúng vùng openModal.

Bản sửa đưa modal dùng chung về dev (partial + assets/kanji-modal.js
giống hệt main), giữ cache-first (retry loadKanji(true)). Test này khóa:
1. Không file frontend nào còn dấu xung đột merge.
2. Script inline trang Kanji (source + generated) parse được bằng node.
3. Trang Kanji dùng modal dùng chung + retry cache-first, không quay
   lại modal inline/loadKanjiFromApi ở nút Thử lại.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
MARKER = re.compile(r"^(<{7}|>{7}|\|{7}) ", re.M)


def _text_files():
    for path in FRONTEND.rglob("*"):
        if path.is_file() and path.suffix in {".html", ".js", ".css", ".json"}:
            yield path


def test_no_merge_conflict_markers_in_frontend():
    offenders = [
        str(path.relative_to(ROOT))
        for path in _text_files()
        if MARKER.search(path.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert offenders == []


def test_kanji_inline_script_parses_and_uses_shared_modal():
    for rel in (
        "frontend/src/content/kanji/index.html",
        "frontend/kanji.html",
        "frontend/content-only/kanji.html",
    ):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert "MarubatsuKanjiModal.open" in html, rel
        assert "loadKanji(true)" in html, rel
        assert "kanji-modal" in html, rel
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        assert scripts, rel
        for script in scripts:
            proc = subprocess.run(
                ["node", "-e",
                 "new Function(require('fs').readFileSync(0, 'utf8'))"],
                input=script.encode(),
                capture_output=True,
            )
            assert proc.returncode == 0, (rel, proc.stderr.decode()[:500])
