"""Regression cay lookup-escape: Escape tra focus/khoa cuon + trang thai Chua cham."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FILES=[ROOT/"frontend/src/content/lookup/index.html",ROOT/"frontend/tra-cuu.html",ROOT/"frontend/content-only/lookup.html"]
def texts(): return [(f,f.read_text(encoding="utf-8")) for f in FILES]
def test_none_status_distinct_and_filter_unknown_includes_it():
 for f,s in texts():
  assert ".status-none" in s, f
  assert "none: 'Chưa chấm'" in s, f
  assert "none: 'status-none'" in s, f
  assert "w.status === 'forgotten' || w.status === 'none'" in s, f
  assert "var st = pr ? pr.status : 'none';" in s, f
  assert "serverStatus: srv ? srv.status : 'none'," in s, f
def test_escape_modal_focus_scroll_lock():
 for f,s in texts():
  assert "var wordModalOpener = null;" in s, f
  assert "function openWordModal(row, opener)" in s, f
  assert "openWordModal(row, btn)" in s, f
  assert "document.body.style.overflow = 'hidden';" in s, f
  assert "document.body.style.overflow = '';" in s, f
  assert "wordModalOpener.focus()" in s, f
  assert "closeWordModal();" in s.split("e.key !== 'Escape'")[1].split("document.addEventListener('click'")[0], f
  assert "openPair[0].focus()" in s, f
