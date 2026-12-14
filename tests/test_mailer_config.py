"""Unit test cấu hình link mail — việc (1) 3 việc mail 11/12.

Link xác minh/reset trong mail PHẢI lấy từ cấu hình
(APP_BASE_URL/FRONTEND_BASE_URL), không hardcode domain. Vụ 11/12:
link reset gửi đi là marubatsu.koyeb.app (domain cũ đã chết) — rà kỹ
thì KHÔNG có hardcode nào trong code (repo, cây VM, lịch sử git đều
không có chuỗi này); link sai đến từ biến môi trường trên Koyeb do
Deploy đặt. Code chỉ làm được 2 việc phòng ngừa (không đổi hành vi):
- .env.example ghi rõ domain Koyeb đúng phải đặt + cảnh báo domain cũ.
- _build_mailer() cảnh báo lúc khởi động khi SmtpMailer sắp gửi mail
  thật mà base URL vẫn là localhost mặc định (link sẽ lỗi).

QUAN TRỌNG (quy tắc test của repo): KHÔNG import app.routers.deps ở
mức module — deps import app.config, mà app.config phải được import
lần đầu SAU khi test_integration_postgres đặt DATABASE_URL tạm (xem
pg_uri fixture). Import deps ở mức module sẽ đóng băng DATABASE_URL
thật lúc thu thập test, làm hỏng toàn bộ test DB thật. Nên import
deps lười (lazy) bên trong từng test.
"""

from __future__ import annotations

import logging

from app.services.auth import DevMailer, SmtpMailer
from tests.world import run


def _deps():
    """Import lười app.routers.deps (kéo theo app.config) — chỉ gọi
    bên trong test, sau khi test_integration_postgres đã xong."""
    from app.routers import deps as deps_mod

    return deps_mod


def _set_smtp(monkeypatch, *, user, password, app_url, frontend_url):
    deps_mod = _deps()
    monkeypatch.setattr(deps_mod.settings, "smtp_user", user)
    monkeypatch.setattr(deps_mod.settings, "smtp_password", password)
    monkeypatch.setattr(deps_mod.settings, "app_base_url", app_url)
    monkeypatch.setattr(deps_mod.settings, "frontend_base_url", frontend_url)
    return deps_mod


def test_build_mailer_warns_when_smtp_with_localhost_urls(monkeypatch, caplog):
    """SMTP đã đặt (sắp gửi mail thật) mà base URL vẫn localhost thì
    _build_mailer() trả SmtpMailer và log cảnh báo rõ tên biến."""
    deps_mod = _set_smtp(
        monkeypatch,
        user="sender@gmail.com",
        password="app-password-16-ky-tu",
        app_url="http://localhost:8000",
        frontend_url="http://localhost:3000",
    )
    with caplog.at_level(logging.WARNING, logger="marubatsu.mailer"):
        mailer = deps_mod._build_mailer()
    assert isinstance(mailer, SmtpMailer)
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert warnings, "phải cảnh báo khi SMTP + localhost"
    text = " ".join(r.getMessage() for r in warnings)
    assert "APP_BASE_URL" in text
    assert "FRONTEND_BASE_URL" in text
    assert "localhost" in text


def test_build_mailer_no_warning_with_real_domain(monkeypatch, caplog):
    """SMTP đã đặt + base URL là domain thật thì không cảnh báo."""
    deps_mod = _set_smtp(
        monkeypatch,
        user="sender@gmail.com",
        password="app-password-16-ky-tu",
        app_url="https://coloured-layne-nhathuynguyen-3633355c.cloud.mistral.run",
        frontend_url="https://coloured-layne-nhathuynguyen-3633355c.cloud.mistral.run",
    )
    with caplog.at_level(logging.WARNING, logger="marubatsu.mailer"):
        mailer = deps_mod._build_mailer()
    assert isinstance(mailer, SmtpMailer)
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


def test_build_mailer_devmailer_warns_about_token_log(monkeypatch, caplog):
    """Chưa đặt SMTP thì cảnh báo DevMailer ghi link chứa token vào
    log; production phải đặt SMTP để tránh lộ token qua log."""
    deps_mod = _set_smtp(
        monkeypatch,
        user="",
        password="",
        app_url="http://localhost:8000",
        frontend_url="http://localhost:3000",
    )
    with caplog.at_level(logging.WARNING, logger="marubatsu.mailer"):
        mailer = deps_mod._build_mailer()
    assert isinstance(mailer, DevMailer)
    warnings = [
        r.getMessage() for r in caplog.records if r.levelname == "WARNING"
    ]
    assert len(warnings) == 1
    assert "SMTP_USER/SMTP_PASSWORD chua dat" in warnings[0]
    assert "tranh lo token qua log" in warnings[0]


def test_mail_links_come_from_config():
    """Link mail lấy từ cấu hình truyền vào mailer: xác minh dùng
    base_url (API), đặt lại mật khẩu dùng frontend_base_url."""
    mailer = DevMailer(
        base_url="https://api.example.test",
        frontend_base_url="https://web.example.test",
    )
    run(mailer.send_verification(email="a@x.co", token="tok-verify"))
    run(mailer.send_password_reset(email="a@x.co", token="tok-reset"))
    assert len(mailer.sent) == 2
    verify, reset = mailer.sent
    assert verify.kind == "verification"
    assert verify.url == "https://api.example.test/auth/verify-email?token=tok-verify"
    assert reset.kind == "password_reset"
    assert reset.url == "https://web.example.test/reset-password?token=tok-reset"
