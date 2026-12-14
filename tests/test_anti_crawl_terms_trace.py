"""Regression chống crawl 13/12/2026: điều khoản + truy vết, không DRM.

- Trang /terms-of-use có nội dung cấm crawl/tải hàng loạt/tái xuất bản,
  link từ footer + đăng ký, route + SEO khai đủ.
- AbuseTracker: học thường không cảnh báo; tải full lặp lại, điểm
  hàng loạt cao, liệt kê chi tiết -> cảnh báo đúng 1 lần/đợt.
- Riêng tư: cảnh báo không chứa IP thô, chỉ hash + dải mạng đã che.
- Middleware không chặn/đệm response, sink chạy nền.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.abuse_trace import (
    AbuseTraceMiddleware,
    AbuseTracker,
    bulk_weight,
    ip_fingerprint,
    mask_ip,
)
from app.frontend import ROUTES
from app.seo import PUBLIC_PAGES

ROOT = Path(__file__).resolve().parent.parent


def test_terms_page_route_seo_footer_register():
    assert ROUTES["/terms-of-use"] == "dieu-khoan-su-dung.html"
    assert "/terms-of-use" in PUBLIC_PAGES
    src = (
        ROOT / "frontend/src/content/terms-of-use/index.html"
    ).read_text(encoding="utf-8")
    for phrase in (
        "Crawl / scraping",
        "Tải hàng loạt",
        "Tái xuất bản",
        "học tập cá nhân",
        "robots.txt",
        "90 ngày",
    ):
        assert phrase in src, phrase
    built = ROOT / "frontend/dieu-khoan-su-dung.html"
    assert built.exists()
    assert "Điều khoản sử dụng" in built.read_text(encoding="utf-8")
    footer = (ROOT / "frontend/src/partials/footer.html").read_text(
        encoding="utf-8"
    )
    assert 'href="/terms-of-use"' in footer
    register = (
        ROOT / "frontend/src/content/register/index.html"
    ).read_text(encoding="utf-8")
    assert 'href="/terms-of-use"' in register


def test_normal_study_no_alert():
    tracker = AbuseTracker()
    now = 1000.0
    # Mở lạnh tải full 1 lần + delta vài lần + mở vài bài: bình thường.
    assert tracker.observe("fp", "/catalog/full", now) is None
    for i in range(5):
        assert tracker.observe("fp", "/catalog/delta", now + i * 60) is None
    for i in range(10):
        path = f"/catalog/lessons/lesson-{i}/words"
        assert tracker.observe("fp", path, now + i * 30) is None
    # Đường không hàng loạt không theo dõi.
    assert bulk_weight("/study/grade-word") == 0
    assert tracker.observe("fp", "/health", now) is None


def test_repeated_full_download_alerts_once_per_episode():
    tracker = AbuseTracker()
    alert = None
    for i in range(6):
        alert = tracker.observe("fp", "/catalog/full", 1000.0 + i * 10)
    assert alert is not None
    assert "repeated_full_download" in alert["reasons"]
    assert alert["full_count"] == 6
    # Tiếp tục tải trong cùng đợt: không cảnh báo lại (chống spam).
    assert tracker.observe("fp", "/catalog/full", 1100.0) is None
    # Nguội hẳn > cửa sổ: đợt mới được cảnh báo lại.
    alert2 = None
    for i in range(6):
        alert2 = tracker.observe("fp", "/sync/full", 5000.0 + i * 10)
    assert alert2 is not None


def test_enumeration_alert():
    tracker = AbuseTracker()
    alert = None
    for i in range(40):
        alert = tracker.observe(
            "fp", f"/catalog/words/word-{i}", 1000.0 + i
        )
    assert alert is not None
    assert "enumeration" in alert["reasons"]
    assert alert["distinct_detail_paths"] == 40
    # path_counts gộp theo mẫu, không lưu danh sách id.
    assert alert["path_counts"] == {"/catalog/words/{id}": 40}


def test_privacy_no_raw_ip():
    assert mask_ip("203.0.113.77") == "203.0.113.0/24"
    assert mask_ip("2001:db8:abcd:1234::1") == "2001:0db8:abcd::/48"
    assert mask_ip("khong-phai-ip") == "unknown"
    fp = ip_fingerprint("203.0.113.77", "secret-a")
    assert "203.0.113.77" not in fp and len(fp) == 32
    # Khác secret -> khác vân tay; cùng IP+secret ổn định để truy vết.
    assert fp == ip_fingerprint("203.0.113.77", "secret-a")
    assert fp != ip_fingerprint("203.0.113.77", "secret-b")


def test_middleware_passes_through_and_alerts_in_background():
    alerts: list[dict] = []

    async def sink(alert):
        alerts.append(alert)

    async def app(scope, receive, send):
        await send(
            {"type": "http.response.start", "status": 200, "headers": []}
        )
        await send({"type": "http.response.body", "body": b"ok"})

    mw = AbuseTraceMiddleware(app, secret="s", sink=sink)

    async def run():
        for _ in range(6):
            sent = []

            async def receive():
                return {"type": "http.request"}

            async def send(message):
                sent.append(message)

            scope = {
                "type": "http",
                "method": "GET",
                "path": "/catalog/full",
                "client": ("203.0.113.77", 1234),
                "headers": [(b"user-agent", b"TestBot/1.0")],
            }
            await mw(scope, receive, send)
            # Response nguyên vẹn, không bị chặn/đệm.
            assert sent[0]["status"] == 200
            assert sent[1]["body"] == b"ok"
        await asyncio.sleep(0.05)  # sink nền

    asyncio.run(run())
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["ip_masked"] == "203.0.113.0/24"
    assert "203.0.113.77" not in str(alert)
    assert alert["user_agent"] == "TestBot/1.0"


def test_migration_v34_single_head():
    versions = ROOT / "alembic/versions"
    v34 = (versions / "b34c5d6e7f8a_v34_abuse_alerts.py").read_text()
    assert 'revision = "b34c5d6e7f8a"' in v34
    assert 'down_revision = "a33b4c5d6e7f"' in v34
    assert "abuse_alerts" in v34
    # V34 là điểm rẽ hai nhánh V35 (audit prune + ranking_public),
    # sau đó đã gộp lại ở V37; V34 không bị trùng revision.
    revisions = []
    downs = []
    for f in versions.glob("*.py"):
        text = f.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            if line.startswith("revision ="):
                revisions.append(line.split('"')[1])
            if line.startswith("down_revision ="):
                downs.append(line)
    assert revisions.count("b34c5d6e7f8a") == 1
    assert sum('"b34c5d6e7f8a"' in d for d in downs) == 2
