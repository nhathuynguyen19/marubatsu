"""Khoi phuc citation/Markdown lich su chatbot 14/12/2026.

Chu tich bao 11:27: thoat modal chatbot vao lai dan chung thanh
[1][2] tho, con lo **bold** Markdown tho. Nguyen nhan: phien chi
luu content, renderHistory in text thuan khong qua renderer/chip.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend/assets/chatbot.js"
SRC = JS.read_text(encoding="utf-8")


def node(expr):
    out = subprocess.run(
        ["node", "-e", f"const c=require({json.dumps(str(JS))});"
         f"console.log(JSON.stringify({expr}))"],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


CITES = """[
 {n:1,label:'Ngữ pháp: 〜ませんか',desc:'mời',href:'/grammar?id=g-invite'},
 {n:2,label:'Từ: 映画',desc:'えいが · phim',href:'/lookup?word=w-eiga'},
 {n:3,label:'Từ: 行く',desc:'いく',href:'/lookup?word=w-iku'},
 {n:4,label:'Xấu',desc:'',href:'javascript:alert(1)'},
 {n:5,label:'Ngoài',desc:'',href:'https://example.com/x'}
]"""


def test_stored_cites_only_cited_internal():
    r = node(f"c.storedCites({CITES}, '**映画**を見に行きませんか [1] [2] [4] [5]')")
    assert [x["n"] for x in r] == [1, 2]
    assert r[0]["href"] == "/grammar?id=g-invite"
    assert r[1]["label"] == "Từ: 映画"


def test_restore_cites_validates_stored_session():
    r = node("""c.restoreCites({role:'assistant',content:'x [1] [2]',
      cites:[{n:1,label:'Ngữ pháp: 〜ませんか',desc:'mời',href:'/grammar?id=g-invite'},
             {n:2,label:'Xấu',desc:'',href:'javascript:alert(1)'},
             {n:'3',label:'Sai kiểu',desc:'',href:'/lookup'},
             null]})""")
    assert [x["n"] for x in r] == [1]
    # Phien cu khong co cites: rong, khong vo render.
    assert node("c.restoreCites({role:'assistant',content:'**bold** [1]'})") == []


def test_history_render_and_record_wiring():
    # renderHistory phai qua renderer Markdown + chip, khong text thuan.
    hist = SRC.split("function renderHistory()")[1].split("function switchSession")[0]
    assert "renderAnswerWithCites" in hist
    assert "restoreCites" in hist
    assert "appendCites" in hist
    # recordTurn luu cites; ca 3 duong ghi assistant (tool/legacy/stop)
    # deu truyen cites da hien.
    assert "opts.cites" in SRC
    assert SRC.count("cites: storedCites(cites, answer)") == 3
