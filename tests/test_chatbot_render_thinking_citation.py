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
    # 22:29 15/12 Chu tich doi dua stream thinking that vao drop
    # Suy nghi (mac dinh dong, mo moi thay); khong chen vao dap an.
    assert "appendReasoningText(run" in src
    assert "mb-reasoning-text" in src
    # Panel mac dinh dong, nhan tieng Viet, khong lo ten tool tho.
    assert "drop.removeAttribute('open')" in src  # side drop thinking/tool mac dinh dong
    assert "Đã suy nghĩ" in src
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


UUID = "123e4567-e89b-12d3-a456-426614174000"
FOUND_HITS = """[
 {doc:{id:'foundation:%s',type:'foundation',title:'Danh từ',
   cite:'Kiến thức nền: Danh từ',
   href:'/foundations?q=Danh%%20t%%E1%%BB%%AB&id=%s'}}
]""" % (UUID, UUID)


def test_markdown_link_and_bare_source_code_become_chip_marker():
    """Anh Chu tich 10:48: [Danh tu](/foundations?q=...&id=UUID)
    kem foundation:UUID hien nguyen van thay vi chip gon."""
    r = node(f"""({{
      a: c.sanitizeAnswer(
        'は nêu chủ đề, が nêu chủ ngữ. Dẫn chứng: ' +
        '[Danh từ](/foundations?q=Danh%20t%E1%BB%AB&id={UUID}) ' +
        'foundation:{UUID}', {FOUND_HITS}),
      bare: c.sanitizeAnswer('Xem foundation:{UUID} nhé.', {FOUND_HITS}),
      bad: c.sanitizeAnswer(
        'は nêu chủ đề. [Danh từ](/foundations?q=x&id=khong-co) ' +
        'foundation:khong-co', {FOUND_HITS}),
      ext: c.sanitizeAnswer(
        'Xem [trang ngoài](https://example.com/x) và [Học](/study).',
        {FOUND_HITS}),
      ids: c.extractSourceIds(
        '[Danh từ](/foundations?q=x&id={UUID}) foundation:{UUID} ' +
        '[grammar:g1] word:w1 /lookup?word=w2')
    }})""")
    for key in ("a", "bare", "bad"):
        assert "foundation:" not in r[key], r[key]
        assert UUID not in r[key], r[key]
        assert "/foundations?" not in r[key], r[key]
    assert "Danh từ" in r["a"] and "[1]" in r["a"]
    assert r["a"].count("[1]") == 1  # link + ma tran khong nhan doi chip
    assert "[1]" in r["bare"]
    # Ma sai: giu dap an + nhan, bo ma tho, canh bao tieng Viet.
    assert "Danh từ" in r["bad"] and "không tồn tại" in r["bad"]
    # Link ngoai chi con nhan; link noi bo giu de renderer lam chip.
    assert "example.com" not in r["ext"] and "trang ngoài" in r["ext"]
    assert "[Học](/study)" in r["ext"]
    assert r["ids"] == [f"foundation:{UUID}", "grammar:g1",
                         "word:w1", "word:w2"]


def test_markdown_table_and_link_chip_render():
    src = JS.read_text(encoding="utf-8")
    render = src[src.index("function appendInline"):]
    render = render[:render.index("function appendCites")]
    assert "innerHTML" not in render
    # Bang Markdown thanh bang that cuon ngang, khong hien |---| tho.
    for token in ("mb-md-table-wrap", "mb-md-table", "'table'",
                  "'thead'", "'tbody'", "mb-md-link"):
        assert token in src, token
    # Renderer tu phong thu dap an cu da luu: ma nguon tran/UUID
    # khong duoc hien lai khi mo phien cu.
    assert "foundation|personal|lesson|course" in render


def test_cited_source_kept_and_table_not_split_by_kana():
    r = node(f"""({{
      cites: c.citations({FOUND_HITS}, 'phân biệt は và が',
        'Danh từ [1]'),
      table: c.sanitizeAnswer(
        '| Trợ từ | Ví dụ |\\n|---|---|\\n' +
        '| は | わたしは学生です |\\n| が | だれが来ましたか |',
        {FOUND_HITS}),
      sugg: c.sanitizeSuggestions(
        ['[Danh từ](/foundations?q=x&id={UUID}) foundation:{UUID}',
         'Phân biệt は và が giúp mình.'], [])
    }})""")
    assert len(r["cites"]) == 1 and r["cites"][0]["n"] == 1
    assert r["cites"][0]["href"].startswith("/foundations?")
    # Kana/romaji khong chen vao giua bang lam vo hang Markdown.
    assert r["table"].count("\n") == 3
    assert "Hawatashi" not in r["table"]
    assert r["sugg"] == ["Phân biệt は và が giúp mình."]
