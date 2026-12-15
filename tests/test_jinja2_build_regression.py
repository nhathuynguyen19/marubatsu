"""Regression Jinja2 luc build (3 giai doan, packet 15/12/2026).

Giai doan 1: nen Jinja2 chi dung luc build — Environment
StrictUndefined, autoescape tat co chu dich (HTML da soan san trong
src/, khong phai du lieu nguoi dung), dependency build rieng
requirements-build.txt va CI cai ca hai. Dau ra generated phai giu
nguyen tung byte (cong test_layout_content_build_contract).
"""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_build_pages():
    spec = importlib.util.spec_from_file_location(
        "build_pages", os.path.join(ROOT, "tools", "build-pages.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bp = _load_build_pages()


def test_jinja2_build_dependency_pinned_and_ci_installs_it():
    req = open(os.path.join(ROOT, "requirements-build.txt"),
               encoding="utf-8").read()
    assert "Jinja2==" in req
    ci = open(os.path.join(ROOT, ".github", "workflows", "ci.yml"),
              encoding="utf-8").read()
    assert "requirements-build.txt" in ci
    # Jinja2 chi luc build, khong dua vao runtime production.
    runtime = open(os.path.join(ROOT, "requirements.txt"),
                   encoding="utf-8").read().lower()
    assert "jinja2" not in runtime


def test_jinja_env_strict_undefined_no_autoescape():
    from jinja2 import StrictUndefined, UndefinedError
    env = bp.make_jinja_env()
    assert env.undefined is StrictUndefined
    assert env.autoescape is False
    assert env.keep_trailing_newline is True
    try:
        env.from_string("{{ khong_co_bien_nay }}").render()
    except UndefinedError:
        pass
    else:
        raise AssertionError("StrictUndefined phai bao loi bien thieu")
    # HTML da soan san khong bi escape.
    assert env.from_string("{{ x }}").render(x="<b>a</b>") == "<b>a</b>"


def test_stage2_layout_blocks_includes_no_slots():
    for name in ("layout.html", "layout-landing.html"):
        text = open(os.path.join(bp.SRC, name), encoding="utf-8").read()
        assert "@@" not in text, name
        for block in ("title", "head", "content", "scripts"):
            assert "{%% block %s %%}" % block in text, (name, block)
    layout = open(os.path.join(bp.SRC, "layout.html"), encoding="utf-8").read()
    for partial in ("sidebar", "header", "footer", "bottomnav",
                    "feedback-modal"):
        assert '{%% include "partials/%s.html" %%}' % partial in layout
    landing = open(os.path.join(bp.SRC, "layout-landing.html"),
                   encoding="utf-8").read()
    assert '{% include "partials/header-landing.html" %}' in landing
    for name in ("sidebar", "bottomnav", "footer"):
        text = open(os.path.join(bp.PARTIALS, name + ".html"),
                    encoding="utf-8").read()
        assert "@@" not in text, name
    sidebar = open(os.path.join(bp.PARTIALS, "sidebar.html"),
                   encoding="utf-8").read()
    assert "page_id" in sidebar and "in_study" in sidebar


def test_stage2_dropdown_macro_full_schema():
    env = bp.make_jinja_env()
    macro = env.get_template("partials/dropdown.html").module.dropdown
    out = str(macro(
        wrapper_class="relative flex-1", wrapper_attrs="data-dropdown",
        btn_id_attr=' id="courseBtn"',
        btn_aria=' aria-haspopup="listbox" aria-expanded="false"',
        btn_attrs=" disabled",
        btn_class="h-12 px-3 rounded-xl bg-white text-sm flex gap-2",
        label_id_attr=' id="courseLabel"', label_class="truncate",
        label="Khóa", chevron_class="w-4 h-4 text-gray-400",
        menu_tag="div", menu_id_attr=' id="courseMenu" role="listbox"',
        menu_class="hidden absolute mt-2 w-48 rounded-xl shadow-lg z-40",
        items='<button type="button" class="px-4 py-2.5">A1-1</button>',
    ))
    assert '<div class="relative flex-1" data-dropdown>' in out
    assert '<button  id="courseBtn" type="button"' in out
    assert 'aria-haspopup="listbox"' in out and " disabled class=" in out
    assert '<span  id="courseLabel" class="truncate">Khóa</span>' in out
    assert '<div  id="courseMenu" role="listbox"' in out
    assert "px-4 py-2.5" in out and out.endswith("</div>\n")
    # Tham so thieu -> mac dinh rong, khong lot token.
    assert "@@" not in str(macro(label="X"))


def test_stage2_button_macros_shared_params():
    env = bp.make_jinja_env()
    primary = env.get_template("partials/btn-primary.html").module.btn_primary
    out = str(primary(href="/login", label="Đăng nhập",
                      id_attr='id="cta"'))
    assert '<a id="cta" href="/login"' in out and ">Đăng nhập</a>" in out
    submit = env.get_template("partials/btn-submit.html").module.btn_submit
    out = str(submit(label="Gửi", id_attr='id="submitBtn"'))
    assert '<button id="submitBtn" type="submit"' in out
    header = env.get_template(
        "partials/page-header.html").module.page_header
    out = str(header(title="Tra cứu", subtitle="Đang tải…",
                     subtitle_id_attr='id="lookupSubtitle"'))
    assert "<h1" in out and 'id="lookupSubtitle"' in out


def test_stage3_content_extends_blocks_macros_no_old_syntax():
    for slug in bp.PAGES:
        text = open(os.path.join(bp.CONTENT, slug, "index.html"),
                    encoding="utf-8").read()
        layout = ("layout-landing.html" if slug in bp.STANDALONE_PAGES
                  else "layout.html")
        assert text.startswith('{%% extends "%s" %%}' % layout), slug
        for block in ("title", "head", "content", "modals", "scripts"):
            assert "{%% block %s %%}" % block in text, (slug, block)
        assert "@@" not in text and "@include" not in text, slug
        assert "@param" not in text, slug
    study = open(os.path.join(bp.CONTENT, "study", "index.html"),
                 encoding="utf-8").read()
    assert 'from "partials/dropdown.html" import dropdown' in study
    assert "{{ dropdown(" in study
    assert '{% include "partials/kanji-modal.html" %}' in study
