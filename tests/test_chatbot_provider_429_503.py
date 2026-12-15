"""Regression loi provider chatbot 429/503 (Chu tich 11:18 14/12/2026):
askWithTools loi 503/429 roi askLegacy goi lai gay nhieu request,
thong bao bao kiem tra key/model chua dung ban chat. Yeu cau: phan
loai 429 (Retry-After/backoff) va 503 (provider ban), khong fallback
legacy/retry storm, gioi han retry ro, thong bao dung nguyen nhan +
cho/nut thu lai, giu cau hoi/context; AudioContext khong tao truoc
user gesture.
"""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(
    encoding="utf-8")


def run_node(script):
    proc = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_classify_429_retry_after_and_backoff():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const now = Date.parse('2026-12-14T04:18:00Z');
console.log(JSON.stringify({
  sec: c.parseRetryAfterMs('7', now),
  date: c.parseRetryAfterMs('Mon, 14 Dec 2026 04:18:30 GMT', now),
  bad: c.parseRetryAfterMs('khong-ro', now),
  none: c.parseRetryAfterMs(null, now),
  r429: c.providerErrorInfo(429, 7000, 0),
  r429b: c.providerErrorInfo(429, null, 0),
  r429b2: c.providerErrorInfo(429, null, 2),
}));
""")
    assert out["sec"] == 7000
    assert out["date"] == 30000
    assert out["bad"] is None and out["none"] is None
    assert out["r429"]["kind"] == "rate-limit"
    assert out["r429"]["transient"] is True
    assert out["r429"]["waitMs"] == 7000  # ton trong Retry-After
    assert out["r429b"]["waitMs"] >= 5000  # backoff khi khong co header
    assert out["r429b2"]["waitMs"] > out["r429b"]["waitMs"]  # tang dan
    assert out["r429b2"]["waitMs"] <= 120000  # co tran ro rang


def test_classify_503_busy_not_key_error():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  r503: c.providerErrorInfo(503, null, 0),
  r503ra: c.providerErrorInfo(503, 3000, 0),
  r401: c.providerErrorInfo(401, null, 0),
  msg429: c.providerErrorMessage(c.providerErrorInfo(429, 7000, 0)),
  msg503: c.providerErrorMessage(c.providerErrorInfo(503, null, 0)),
  fb503: c.fallbackReason(null, 503),
  test503: c.interpretTestResponse(503, {}, 'm1'),
  test429: c.interpretTestResponse(429, {}, 'm1'),
}));
""")
    assert out["r503"]["kind"] == "provider-busy"
    assert out["r503"]["transient"] is True
    assert out["r503"]["waitMs"] >= 3000
    assert out["r503ra"]["waitMs"] == 3000
    assert out["r401"]["kind"] == "auth"
    assert out["r401"]["transient"] is False
    # Thong bao dung ban chat, khong bao kiem tra key/model.
    assert "429" in out["msg429"] and "7 giây" in out["msg429"]
    assert "503" in out["msg503"]
    for msg in (out["msg429"], out["msg503"]):
        assert "không phải lỗi key" in msg
        assert "Thử lại" in msg
    assert "bận" in out["fb503"] or "quá tải" in out["fb503"]
    assert out["test503"]["ok"] is False
    assert out["test503"].get("transient") is True
    assert out["test429"].get("transient") is True


def test_no_legacy_fallback_or_retry_storm_on_429_503():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  fb429: c.shouldFallbackToLegacy({status: 429, provider: true}),
  fb503: c.shouldFallbackToLegacy({status: 503, provider: true}),
  fb401: c.shouldFallbackToLegacy({status: 401, provider: true}),
  fb400: c.shouldFallbackToLegacy({status: 400, provider: true}),
  fb422: c.shouldFallbackToLegacy({status: 422, provider: true}),
  fbNet: c.shouldFallbackToLegacy(new TypeError('Failed to fetch')),
}));
""")
    # Chi model khong ho tro tool (400/404/422) moi ve legacy RAG;
    # 429/503/auth/mang tuyet doi khong goi lai legacy.
    assert out == {"fb429": False, "fb503": False, "fb401": False,
                   "fb400": True, "fb422": True, "fbNet": False}
    # Duong ask(): catch khong con goi askLegacy vo dieu kien.
    assert "shouldFallbackToLegacy(err)" in SRC
    # providerFetch doc Retry-After + danh dau loi provider.
    assert "retry-after" in SRC.lower()
    assert "retryAfterMs" in SRC
    # Co cooldown chan goi tiep + nut thu lai co dem nguoc.
    assert "providerCooldownUntil" in SRC
    assert "mb-retry" in SRC
    # Loi transient khong danh dau keyTest failed (key van dung).
    assert "info.transient" in SRC or "transient" in SRC


def test_audiocontext_not_created_before_user_gesture():
    # preload khi khoi tao luoi net viet khong duoc tao AudioContext ngay.
    assert "function preloadAudioData() { ensurePaper(); }" not in STUDY
    assert "userActivation" in STUDY
    assert "pointerdown" in STUDY.split("function preloadAudioData")[1][:700]


def test_tool_partial_success_then_503_keeps_panel_and_results():
    """Bo sung quan sat 11:32 14/12: dang dung tool thi 503, thanh
    tool bien mat khoi hieu. Ban sua phai giu thanh tool + ket qua
    da tra, nhan ro loi nha cung cap, va bo danh dau seen de Thu lai
    tra lai dung ket qua cu (khong bi loai vi da 'seen')."""
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  summary: c.toolErrorSummary(1, 3, 503),
  summary2: c.toolErrorSummary(2, 12, 429),
  note: c.keptToolResultsNote(1, 4, 503),
  note0: c.keptToolResultsNote(0, 0, 503),
}));
""")
    # 22:29 15/12: summary Suy nghi khong ghi cong cu (tool drop rieng).
    assert "công cụ" not in out["summary"]
    assert "503" in out["summary"]
    assert "công cụ" not in out["summary2"]
    assert "429" in out["summary2"]
    assert "4 kết quả" in out["note"]
    assert "vẫn giữ" in out["note"]
    assert out["note0"] == ""
    # showAskError giu panel: doi nhan summary, gan note + chip ket
    # qua da tra, bo seen cua hitDocs de Thu lai khong mat ket qua.
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "toolErrorSummary" in body
    assert "keptToolResultsNote" in body
    assert "appendCites" in body
    assert "delete sess.seen" in body or "delete session.seen" in body
    # Khong xoa details/thinking tren duong loi provider.
    assert "details.remove()" not in body
