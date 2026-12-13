"""Regression: Study 390 pageerror cv.getContext is not a function.

Trinh tu loi: mo /study mobile, redrawAll/drawCell chay khi o viet chua
dung (hoac shell doi content) -> $("wcell-i") tra dummy <div> (helper $
tra dummy khi thieu id) -> dummy.getContext khong ton tai -> pageerror.
Minimal an vung viet nen khong loi. Sua: drawCell chi ve khi phan tu
that su la canvas; redrawAll guard parentElement.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src/content/study/index.html"
GEN = ROOT / "frontend/content-only/study.html"


def test_drawcell_guards_dummy_element():
    for f in (SRC, GEN):
        s = f.read_text(encoding="utf-8")
        assert 'typeof cv.getContext !== "function"' in s, f
        assert "if (cv && cv.parentElement)" in s, f
        # Khong con duong goi getContext khong guard ngay sau lay wcell
        assert not re.search(
            r'var cv = \$\("wcell-" \+ i\);\s*\n\s*if \(!cv \|\| !G\) return;\s*\n\s*var c = cv\.getContext',
            s,
        ), f


def test_exact_sequence_dummy_then_canvas():
    """Mo phong dung trinh tu: thieu o (dummy div) -> khong loi;
    co canvas that -> ve duoc."""
    js = r"""
    function $(id){ var n = els[id]; if (n) return n;
      var d = {tagName:'DIV', dataset:{}}; return d; }
    var els = {};
    var G = {cells:[{paths:[],med:[]}], prog:[0], ci:0, free:[[]]};
    var writeMode = 'guide';
    function drawCell(i){
      var cv = $("wcell-" + i);
      if (!G || !cv || typeof cv.getContext !== "function") return 'skip';
      var c = cv.getContext("2d"); if (!c) return 'skip';
      return 'drew';
    }
    // 1) O chua dung: dummy div, truoc sua nem TypeError
    console.log(drawCell(0));
    // 2) Canvas that sau renderGrid
    els['wcell-0'] = {tagName:'CANVAS', getContext:function(){return {};}};
    console.log(drawCell(0));
    // 3) getContext tra null (canvas bi chan) -> skip, khong loi
    els['wcell-0'] = {tagName:'CANVAS', getContext:function(){return null;}};
    console.log(drawCell(0));
    """
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["skip", "drew", "skip"]
