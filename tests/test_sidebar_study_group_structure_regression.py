"""Regression: cau truc sidebar tab Hoc div (1) / div (2).

Chu tich chot 12/12/2026: #sidebar > nav > button Hoc va cac sub-tab
(/study, /grammar, /foundations, /kanji, /kana) phai nam trong
cung div (1); div (1) chua button Hoc va div (2) chua cac the a;
div (2) an/hien theo expanded false/true cua div (1); khi
expanded=false ma hover div (1) thi expanded=true.

Truoc sua: button + 5 link con la anh em truc tiep trong nav, trang
thai dong/mo nam o body.study-collapsed an tung link bang CSS.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIDEBAR = (ROOT / "frontend" / "src" / "partials" / "sidebar.html").read_text(
    encoding="utf-8"
)
LAYOUT = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")
HREFS = ["/study", "/grammar", "/foundations", "/kanji", "/kana"]


class Tree(HTMLParser):
    VOID = {"img", "br", "hr", "input", "meta", "link"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = {"tag": "root", "attrs": {}, "children": []}
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "children": []}
        self.stack[-1]["children"].append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1]["children"].append(
            {"tag": tag, "attrs": dict(attrs), "children": []}
        )

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                return


def find(node, pred):
    if pred(node):
        return node
    for child in node["children"]:
        hit = find(child, pred)
        if hit is not None:
            return hit
    return None


def parse(html):
    tree = Tree()
    tree.feed(html)
    return tree.root


def test_div1_contains_button_and_div2_with_five_subtabs_ranking_outside():
    root = parse(SIDEBAR)
    nav = find(root, lambda n: n["tag"] == "nav")
    assert nav is not None
    # div (1) la con truc tiep cua nav, ngay sau link Trang chu.
    group = find(
        root, lambda n: n["attrs"].get("id") == "studyNavGroup"
    )
    assert group is not None and group["tag"] == "div"
    assert group in nav["children"]
    assert group["attrs"].get("data-expanded") in ("true", "false")
    # Con truc tiep cua div (1): button Hoc roi div (2), dung thu tu.
    assert [c["tag"] for c in group["children"]] == ["button", "div"]
    button, sub = group["children"]
    assert button["attrs"].get("data-nav") == "study-parent"
    assert button["attrs"].get("aria-controls") == "studyNavSub"
    assert sub["attrs"].get("id") == "studyNavSub"
    # Div (2) chua dung 5 the a sub-tab; Xep hang cap chinh ngoai div.
    assert [c["tag"] for c in sub["children"]] == ["a"] * 5
    assert 'href="/ranking"' in SIDEBAR
    assert [c["attrs"].get("href") for c in sub["children"]] == HREFS
    # Khong con sub-tab nao nam ngoai div (2) trong sidebar.
    for href in HREFS:
        hits = []

        def walk(node, inside=False):
            inside = inside or node is sub
            if node["tag"] == "a" and node["attrs"].get("href") == href:
                hits.append(inside)
            for child in node["children"]:
                walk(child, inside)

        walk(root)
        assert hits == [True], href


def test_div2_visibility_follows_div1_expanded():
    # CSS: expanded=false thi an div (2), khong an tung link nua.
    assert (
        '\'#sidebar #studyNavGroup[data-expanded="false"] #studyNavSub '
        "{ display: none !important; }' +" in LAYOUT
    )
    # body.study-collapsed chi con tuong thich nguoc, nguon chinh la data-expanded.
    assert "document.body.classList.toggle('study-collapsed', !expanded)" in LAYOUT
    # Chevron xoay theo expanded cua div (1).
    assert (
        '#sidebar #studyNavGroup[data-expanded="false"] .study-chevron'
        in LAYOUT
    )


def test_hover_focus_click_drive_expanded_state():
    # Mot nguon trang thai: data-expanded cua div (1), dong bo
    # aria-expanded cua button.
    assert "studyGroupEl.setAttribute('data-expanded'" in LAYOUT
    assert "studyParent.setAttribute('aria-expanded'" in LAYOUT
    # Hover div (1) -> expanded=true; roi chuot -> trang thai co dinh.
    assert "studyGroupEl.addEventListener('mouseenter'" in LAYOUT
    assert "studyGroupEl.addEventListener('mouseleave'" in LAYOUT
    assert re.search(
        r"mouseenter', function \(\) \{\s*setStudyExpanded\(true\);",
        LAYOUT,
    )
    # Focus trong div (1) mo tam thoi, focus ra ngoai tra ve co dinh.
    assert "studyGroupEl.addEventListener('focusin'" in LAYOUT
    assert "studyGroupEl.addEventListener('focusout'" in LAYOUT
    # Bam button doi trang thai co dinh + luu localStorage.
    assert "studyParent.addEventListener('click'" in LAYOUT
    assert "baseCollapsed = !baseCollapsed" in LAYOUT
    assert "marubatsu-study-collapsed" in LAYOUT
