"""Tuong phan chu nho phai dat WCAG AA 4.5:1 o sang va toi.

Ra tuong phan 16/12/2026 (21 trang x sang/toi, DOM that, du lieu gia):
- Romaji/nhan hang Bang chu cai + chu thich text-gray-400 tren trang
  chi 2.54:1 (129 cho trong kana).
- Ghi cong KanjiVG footer text-gray-400/dark:text-gray-500: sang 2.54:1,
  toi 3.81:1; chu thich Kanji cung cap mau: sang 2.41:1, toi 3.96:1.
- Nut Gop y footer dark:text-[#9DB8E8] chua compile trong app.css
  (config Tailwind con tro cay cu) nen toi van cham dam #2F4B7C tren
  nen #141414 chi 2.12:1; so 404 text-brand khong co ban toi: 2.21:1.
Cap mau dung: sang gray-500 tren trang 4.83:1, toi gray-400 tren nen
toi >6:1; mau toi da compile #B9C8E2.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(p):
    return (ROOT / p).read_text(encoding="utf-8")


KANA = _read("frontend/src/content/kana/index.html")
KANA_GEN = _read("frontend/bang-chu-cai.html")
FOOTER = _read("frontend/src/partials/footer.html")
HOME_GEN = _read("frontend/home.html")
KANJI = _read("frontend/src/content/kanji/index.html")
KANJI_GEN = _read("frontend/kanji.html")
NOTFOUND = _read("frontend/src/content/404/index.html")
NOTFOUND_GEN = _read("frontend/404.html")
RANKING = _read("frontend/src/content/ranking/index.html")
RANKING_GEN = _read("frontend/xep-hang.html")
APP_CSS = _read("frontend/assets/app.css")


def test_kana_small_text_not_gray_400_on_light():
    for text in (KANA, KANA_GEN):
        # khong con text-gray-400 dung mot minh (khong co dark: di kem
        # thi sang la gray-500, toi moi la gray-400)
        bare = re.findall(r'class="[^"]*(?<!dark:)text-gray-400[^"]*"', text)
        assert not bare, bare[:3]
        assert "text-gray-500 dark:text-gray-400" in text


def test_footer_attribution_contrast_pair():
    for text in (FOOTER, HOME_GEN):
        m = re.search(r'<span class="w-full text-center text-xs ([^"]*)">'
                      r'Dữ liệu nét', text)
        assert m, "attribution span"
        assert "text-gray-500 dark:text-gray-400" in m.group(1), m.group(1)


def test_kanji_footnote_contrast_pair():
    for text in (KANJI, KANJI_GEN):
        m = re.search(r'id="kanjiFootnote" class="([^"]*)"', text)
        assert m, "kanjiFootnote"
        assert "text-gray-500 dark:text-gray-400" in m.group(1), m.group(1)


def test_dark_brand_text_uses_compiled_color():
    # mau toi phai co that trong app.css da compile, khong chi nam o src
    assert "B9C8E2" in APP_CSS
    for text in (FOOTER, HOME_GEN):
        m = re.search(r'id="feedbackFooterBtn"[^>]*class="([^"]*)"', text)
        assert m, "feedbackFooterBtn"
        assert "dark:text-[#B9C8E2]" in m.group(1), m.group(1)
    for text in (NOTFOUND, NOTFOUND_GEN):
        m = re.search(r'<p class="font-fraunces[^"]*">404</p>', text)
        assert m, "404 number"
        assert "dark:text-[#B9C8E2]" in m.group(0), m.group(0)


def test_ranking_subname_contrast_pair():
    for text in (RANKING, RANKING_GEN):
        assert "block text-xs font-normal text-gray-500 dark:text-gray-400" in text
        assert "block text-xs font-normal text-gray-400" not in text
