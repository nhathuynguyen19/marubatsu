"""Render chatbot 14/12/2026: thinking/tool/citation/markdown/kana.

Chu tich kiem v12 that: thinking hien tieng Anh noi bo lan tool;
nguon hien ma tho [grammar:g-...]/[word:...]; dap an moi xem phim
thieu dong kana du prompt yeu cau kana+romaji+nghia.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend/assets/chatbot.js"


def node(expr):
    out = subprocess.run(
        ["node", "-e", f"const c=require({json.dumps(str(JS))});"
         f"console.log(JSON.stringify({expr}))"],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


HITS = """[
 {doc:{id:'grammar:g-invite',type:'grammar',title:'〜ませんか',
   cite:'Ngữ pháp: 〜ませんか',href:'/grammar?id=g-invite'}},
 {doc:{id:'word:w-eiga',type:'word',title:'映画',reading:'えいが',
   cite:'Từ: 映画',href:'/lookup?word=w-eiga'}},
 {doc:{id:'word:w-iku',type:'word',title:'行く',reading:'いく',
   cite:'Từ: 行く',href:'/lookup?word=w-iku'}}
]"""


def test_source_id_markers_become_numbered_cites():
    r = node(f"""({{
      invite: c.sanitizeAnswer(
        'いっしょに映画を見に行きませんか。 [grammar:g-invite] [word:w-eiga]',
        {HITS}),
      bad: c.sanitizeAnswer('行かない。 [grammar:g-khong-co]', {HITS}),
      bare: c.sanitizeAnswer('映画 [word:w-eiga] la phim.', {HITS})
    }})""")
    assert "[grammar:" not in r["invite"] and "[word:" not in r["invite"]
    assert "[1]" in r["invite"] and "[2]" in r["invite"]
    # Ma sai: giu dap an, bo marker tho, canh bao tieng Viet.
    assert "行かない" in r["bad"] and "[grammar:" not in r["bad"]
    assert "không tồn tại" in r["bad"]
    assert "[2]" in r["bare"]


def test_think_tags_stripped_from_answer():
    r = node(f"""({{
      a: c.sanitizeAnswer(
        '<think>The user wants an invitation. I should search.</think>' +
        'いっしょに映画を見に行きませんか。', {HITS}),
      b: c.sanitizeAnswer(
        'Reasoning: internal English here\\n\\nこんにちは。', [])
    }})""")
    assert "user wants" not in r["a"] and "行きませんか" in r["a"]
    assert "internal English" not in r["b"] and "こんにちは" in r["b"]


def test_kana_romaji_line_supplemented_when_missing():
    r = node(f"""({{
      invite: c.sanitizeAnswer(
        'いっしょに映画を見に行きませんか。\\n' +
        'Nghĩa: Bạn có muốn đi xem phim cùng mình không? [1]', {HITS}),
      already: c.sanitizeAnswer(
        'いっしょに映画を見に行きませんか。\\n' +
        'いっしょに えいがを みに いきませんか。\\n' +
        'Issho ni eiga o mi ni ikimasen ka.\\nNghĩa: đi xem phim nhé? [1]',
        {HITS}),
      greeting: c.sanitizeAnswer('こんにちは！ Chào bạn!', []),
      nai: c.sanitizeAnswer('行く → 行かない。 [3]', {HITS})
    }})""")
    assert "えいが" in r["invite"] and "いきませんか" in r["invite"]
    assert "eiga" in r["invite"].lower()
    # Da co kana+romaji thi khong nhan doi dong kana.
    assert r["already"].count("えいがを") == 1
    assert r["greeting"] == "こんにちは！ Chào bạn!"
    assert "いかない" in r["nai"]


def test_thinking_panel_no_raw_reasoning_vietnamese_labels():
    src = JS.read_text(encoding="utf-8")
    ask = src[src.index("function askWithTools"):]
    # Khong chen reasoning tho (tieng Anh noi bo) vao giao dien.
    assert "parseThinking(json)" not in ask
    assert "think.slice" not in ask
    # Panel mac dinh dong, nhan tieng Viet, khong lo ten tool tho.
    assert "details.removeAttribute('open')" in ask
    assert "Đã suy nghĩ" in ask
    label = node("c.toolLabel('rag_search')")
    assert "rag_search" not in label


def test_markdown_render_safe_no_innerhtml():
    src = JS.read_text(encoding="utf-8")
    render = src[src.index("function renderAnswerWithCites"):]
    render = render[:render.index("function appendCites")]
    assert "innerHTML" not in render
    # Bold/list/heading/code duoc render thanh node that.
    for token in ("mb-md-list", "strong", "mb-md-code"):
        assert token in src
