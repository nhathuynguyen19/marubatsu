"""Regression: nut Thu lai la vien thuoc nho, mot hang.

Chu tich phan hoi 20:42 15/12/2026: bo goc chua dung pill 50% cho
mot hang, chu Thu lai con rot, noi dung/chu qua to. Anh QA cho thay
nut trong toast loi tai du lieu Hoc bi flex co thanh hinh tron hai
hang; nut retry chatbot cung can nho/gon hon. Chuan moi: cao 28px,
chu 11px, padding 3px 11px, radius 999px (dau nut ban nguyet =
50% chieu cao), white-space:nowrap + flex none, vung cham mo rong
vo hinh ::after de van de bam. Khong doi hanh vi retry.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(
    encoding="utf-8")
SYNC = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")


def _rule(selector, source=SRC):
    match = re.search(re.escape(selector) + r"\{([^}]*)\}", source)
    assert match, f"missing CSS rule {selector}"
    return match.group(1)


def _decl(rule, prop):
    match = re.search(re.escape(prop) + r"\s*:\s*([^;]+)", rule)
    return match.group(1).strip() if match else None


def test_chatbot_retry_small_pill_one_row():
    assert "'mb-btn sm mb-retry'" in SRC
    retry = _rule("#mbChatPanel .mb-retry")
    assert _decl(retry, "min-height") == "28px"
    assert _decl(retry, "height") == "28px"
    assert _decl(retry, "padding") == "3px 11px"
    assert _decl(retry, "font-size") == "11px"
    assert _decl(retry, "font-weight") == "500"
    assert _decl(retry, "line-height") == "1.2"
    assert _decl(retry, "border-radius") == "999px"
    assert _decl(retry, "white-space") == "nowrap"
    assert _decl(retry, "flex") == "none"
    assert _decl(retry, "width") == "max-content"
    assert _decl(retry, "max-width") == "100%"


def test_chatbot_retry_touch_area_expanded_invisibly():
    after = _rule("#mbChatPanel .mb-retry::after")
    assert 'content:""' in after.replace(" ", "")
    inset = _decl(after, "inset")
    assert inset is not None
    top = inset.split()[0]
    assert top.startswith("-") and float(top[1:-2]) >= 8
    assert _decl(_rule("#mbChatPanel .mb-retry"), "position") == "relative"


def test_study_load_toast_retry_not_squeezed_into_circle():
    body = STUDY.split("function buildLoadNotice()")[1].split(
        "function showLoadNotice")[0]
    # Toast gon hon: chu/padding nho, text duoc co, nut khong bi co.
    assert 'box.style.fontSize = "12.5px"' in body
    assert 'box.style.lineHeight = "1.35"' in body
    assert 'box.style.padding = "5px 46px 5px 12px"' in body  # chua X 44px, pill 1 hang gon
    assert 'box.style.gap = "8px"' in body
    assert 'box.style.width = "max-content"' in body
    assert 'text.style.flex = "1 1 auto"' in body
    assert 'text.style.minWidth = "0"' in body
    # Nut vien thuoc mot hang, dau ban nguyet, chu nho.
    assert 'btn.style.height = "28px"' in body
    assert 'btn.style.minHeight = "28px"' in body
    assert 'btn.style.padding = "3px 11px"' in body
    assert 'btn.style.fontSize = "11px"' in body
    assert 'btn.style.fontWeight = "600"' in body
    assert 'btn.style.lineHeight = "1.2"' in body
    assert 'btn.style.borderRadius = "999px"' in body
    assert 'btn.style.whiteSpace = "nowrap"' in body
    assert 'btn.style.flex = "0 0 auto"' in body
    assert 'btn.style.width = "max-content"' in body
    assert "#loadRetryBtn::after" in body
    assert "inset:-8px -4px" in body


def test_sync_toast_retry_small_pill_one_row():
    toast = _rule("#syncToast", SYNC)
    assert _decl(toast, "font-size") == "12.5px"
    # Padding/radius/flex/gap den tu .mb-notify-pill (vien thuoc gon
    # 1 hang 36px, chua X 44px o phai) trong notify-dismiss.js.
    notify = (ROOT / "frontend/assets/notify-dismiss.js").read_text(encoding="utf-8")
    pill = _rule(".mb-notify-pill", notify)
    assert _decl(pill, "padding") == "5px 46px 5px 14px"
    assert _decl(pill, "border-radius") == "999px"
    assert _decl(pill, "display") == "flex"
    assert _decl(pill, "align-items") == "center"
    assert _decl(pill, "gap") == "8px"
    retry = _rule("#syncToast button:not(.mb-notify-x)", SYNC)
    assert _decl(retry, "height") == "28px"
    assert _decl(retry, "min-height") == "28px"
    assert _decl(retry, "padding") == "3px 11px"
    assert _decl(retry, "font-size") == "11px"
    assert _decl(retry, "font-weight") == "600"
    assert _decl(retry, "line-height") == "1.2"
    assert _decl(retry, "border-radius") == "999px"
    assert _decl(retry, "white-space") == "nowrap"
    assert _decl(retry, "flex") == "none"
    assert _decl(retry, "width") == "max-content"
    after = _rule("#syncToast button:not(.mb-notify-x)::after", SYNC)
    assert _decl(after, "inset") == "-8px -4px"


def test_retry_behavior_markers_unchanged():
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "toolHits: hits" in body
    assert "Đang thử lại…" in body
    assert "if (accepted) bubble.remove();" in body
    assert "loadCourses();" in STUDY
    assert "runConfirmedMerge(opts.retryUid);" in SYNC
