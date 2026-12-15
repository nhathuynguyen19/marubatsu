"""Khóa hợp đồng build layout/content hiện tại (tiền đề chuyển Jinja2).

Đợt chuyển hệ ghép HTML tự viết sang Jinja2 lúc build phải giữ nguyên
đầu ra tĩnh, URL và cache. Test này khóa đầu ra hiện tại của
tools/build-pages.py: PAGES khớp thư mục content, slot @@ của layout,
section bắt buộc của từng content, generated không còn slot/include
chưa giải và build lại từ src cho kết quả giống hệt generated đã commit
(21 trang + 12 content-only). Jinja2 sau này phải qua đúng cổng này.
"""
import importlib.util
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_build_pages():
    spec = importlib.util.spec_from_file_location(
        "build_pages", os.path.join(ROOT, "tools", "build-pages.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bp = _load_build_pages()

EXPECTED_LAYOUT_BLOCKS = {"title", "head", "body_class", "content",
                          "modals", "scripts"}
KNOWN_SECTIONS = {"TITLE", "HEAD", "CONTENT", "MODALS", "SCRIPTS"}




def test_pages_match_content_dirs():
    dirs = {
        name for name in os.listdir(bp.CONTENT)
        if os.path.isfile(os.path.join(bp.CONTENT, name, "index.html"))
    }
    assert set(bp.PAGES) == dirs
    outputs = [out for out, _page_id in bp.PAGES.values()]
    assert len(outputs) == len(set(outputs)), "file dich trung nhau"
    assert set(bp.CONTENT_ONLY_SLUGS) <= set(bp.PAGES)
    assert len(bp.CONTENT_ONLY_SLUGS) == len(set(bp.CONTENT_ONLY_SLUGS))


def test_layout_slots_and_content_sections():
    for name in ("layout.html", "layout-landing.html"):
        layout = bp.read(os.path.join(bp.SRC, name))
        assert set(re.findall(r"{% block (\w+) %}", layout)) == \
            EXPECTED_LAYOUT_BLOCKS, name
        assert "@@" not in layout, name
    for slug in bp.PAGES:
        text = bp.read(os.path.join(bp.CONTENT, slug, "index.html"))
        _params, text = bp.collect_params(text)
        sections = bp.parse_content(text, slug)
        assert set(sections) <= KNOWN_SECTIONS, slug
        for need in ("TITLE", "CONTENT", "SCRIPTS"):
            assert need in sections, (slug, need)


def test_generated_pages_equal_rebuild_from_src():
    for slug in sorted(bp.PAGES):
        out_name, _page_id = bp.PAGES[slug]
        generated = bp.read(os.path.join(bp.FE, out_name))
        assert generated.startswith(bp.HEADER), out_name
        assert not re.findall(r"@@[A-Z_]+@@", generated), out_name
        assert "@include:partials/" not in generated, out_name
        assert bp.build_one(slug) == generated, (
            "%s: generated lech src, chay lai hash-assets -> build-pages "
            "-> gen-sw" % out_name)


def test_content_only_fragments_equal_rebuild_from_src():
    for slug in bp.CONTENT_ONLY_SLUGS:
        generated = bp.read(os.path.join(bp.CONTENT_ONLY_DIR, slug + ".html"))
        assert generated.startswith(bp.HEADER), slug
        assert 'data-content-only="%s"' % slug in generated, slug
        assert not re.findall(r"@@[A-Z_]+@@", generated), slug
        assert not re.search(r'<script[^>]*src="assets/tab-shell', generated), slug
        assert bp.build_content_only(slug) == generated, slug
