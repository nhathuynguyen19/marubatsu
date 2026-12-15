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
