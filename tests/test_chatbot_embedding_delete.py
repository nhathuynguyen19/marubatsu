"""Regression xoa mo hinh/chi muc embedding chatbot (Chu tich bao
09:06 14/12/2026: nguoi dung chua xoa duoc mo hinh).

Trinh tu loi cu: bam "Xoa chi muc embedding" chi xoa khoa vec:<muc>
trong IndexedDB, nhung ensureIndex() thay co chi muc BM25 ma thieu
vec thi tu dung lai + ghi lai ngay lan mo/hoi sau -> xoa khong ben,
nguoi dung thay mo hinh van con. Dong thoi UI khong co trang thai
tung muc, thong bao nam sau panel cai dat, nut Dung lai dung muc da
luu chu khong phai muc dang chon, va deleteDb() bi onblocked (ket
noi IndexedDB khong dong) van bao thanh cong.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")

SCRIPT = r"""
const c = require(process.argv[1]);
const out = {};
out.keys = c.EMBED_TIERS.map(t => [c.vecKey(t.id), c.vecDeletedKey(t.id)]);
const vec = c.buildVectorIndex(
  [{id:'word:w1', type:'word', title:'映画', text:'映画 phim', body:'phim'}], 'light');
out.statusPresent = c.embedTierStatus(vec, null);
out.statusDeleted = c.embedTierStatus(null, 123456);
out.statusAbsent = c.embedTierStatus(null, null);
// Xoa ben: da xoa thi khong tu dung lai; chua xoa + thieu vec thi dung.
out.autoAfterDelete = c.shouldAutoBuildVec(null, 123456);
out.autoFirstTime = c.shouldAutoBuildVec(null, null);
out.autoPresent = c.shouldAutoBuildVec(vec, null);
// Tim kiem khi da xoa vec: van tra ket qua BM25, khong vo.
const index = c.buildIndex(
  [{id:'word:w1', type:'word', title:'映画', text:'映画 phim', body:'phim', exact:['映画']}]);
out.searchNoVec = c.searchHybrid(index, null, '映画 phim', 3).map(h => h.doc.id);
console.log(JSON.stringify(out));
"""


def run():
    proc = subprocess.run(
        ["node", "-e", SCRIPT, str(ROOT / "frontend/assets/chatbot.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_delete_is_persistent_and_status_per_tier():
    r = run()
    assert r["keys"] == [
        ["vec:light", "vecDeleted:light"],
        ["vec:balanced", "vecDeleted:balanced"],
        ["vec:accurate", "vecDeleted:accurate"],
    ]
    assert r["statusPresent"]["state"] == "present"
    assert r["statusPresent"]["count"] == 1
    assert r["statusDeleted"]["state"] == "deleted"
    assert r["statusAbsent"]["state"] == "absent"
    assert r["autoAfterDelete"] is False  # loi cu: tu dung lai ngay
    assert r["autoFirstTime"] is True
    assert r["autoPresent"] is False
    assert r["searchNoVec"] == ["word:w1"]


def test_ui_delete_flow_contract():
    # Trang thai tung muc hien ngay trong cai dat + thong bao tai cho.
    assert "embedStatusLine" in JS
    assert "refreshEmbedStatus" in JS
    # Xoa muc dang chon: ghi co da-xoa truoc, xoa vec, cap nhat UI.
    assert "kvPut(vecDeletedKey(tier)" in JS
    assert "kvDelete(vecKey(tier))" in JS
    # Xoa ca ba muc + phan biet ro mo hinh/chi muc trong UI.
    assert "Xóa cả ba mức" in JS
    assert "Không có file mô hình tải về" in JS
    # Dung lai: xoa co da-xoa, dung dung muc dang chon.
    assert "kvDelete(vecDeletedKey(tier))" in JS
    # ensureIndex/buildAndStore ton trong co da-xoa (khong tu dung lai).
    assert "shouldAutoBuildVec" in JS
    assert "vecDeleted:" in JS
    # Tat chatbot xoa that: clear store thay vi deleteDatabase bi chan.
    assert "kvClear" in JS
    assert "onblocked" not in JS.split("function deleteDb")[1].split("}")[0] \
        if "function deleteDb" in JS else True
