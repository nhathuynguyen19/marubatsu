"""Unit test AuthService — fake repository (Phần 3 §7).

Bao phủ Đ7 (hạn token), Đ8 (refresh riêng theo máy), Đ9 (BCrypt +
SHA-256), Đ14 (mật khẩu 8 ký tự, khóa 15 phút sau 5 lần sai), Đ15
(admin: role, khóa/mở, không tự khóa/tự hạ cấp, còn ít nhất 1
admin). Đ6 (xác minh email) đảo lại 2026-12-10 — đăng ký gửi mail
xác minh (JWT 24 giờ); đăng nhập CHẶN khi chưa xác minh (anh chốt
2026-12-10 16:53: xác minh CHỈ CHẶN ĐĂNG NHẬP).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models import User
from app.services.errors import (
    AccountLockedError,
    AuthenticationError,
    EmailTakenError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from tests.world import TEST_SECRET_KEY, USER1, World, run, seed_basic, utc

PASSWORD = "MatKhau123!"


def register_user(w: World, email: str, *, name: str = "Người dùng", verify: bool = True, consent: bool = True) -> User:
    """Đăng ký xong — trả về user. Mặc định xác minh luôn qua link
    trong mail (cổng đăng nhập chặn user chưa xác minh) để test khác
    dùng được ngay; test cổng xác minh thì truyền verify=False."""
    result = run(
        w.auth.register(email=email, password=PASSWORD, name=name, consent=consent)
    )
    assert result.user_id is not None
    user = run(w.users.get_by_id(result.user_id))
    assert user is not None
    if verify:
        token = w.mailer.sent[-1].token
        assert token is not None
        verified = run(w.auth.verify_email(token=token))
        assert verified.email_verified_at is not None
        return verified
    return user


def seed_admin(w: World, email: str) -> User:
    """Admin có sẵn (đăng ký rồi gán role admin trực tiếp)."""
    user = register_user(w, email)
    user.role = "admin"
    return user


def login_ok(w: World, email: str, *, device: str | None = None):
    return run(
        w.auth.login(email=email, password=PASSWORD, device_label=device)
    )


# -- Đăng ký -----------------------------------------------------------------


def test_register_sends_verification_and_login_blocked_until_verified():
    """Đ6 đảo lại + cổng đăng nhập: đăng ký gửi mail xác minh, user
    chưa xác minh thì đăng nhập bị chặn; bấm link xong mới đăng nhập
    được."""
    w = World()
    result = run(
        w.auth.register(
            email="  Huy@Example.com ", password=PASSWORD, name="Huy",
            consent=True,
        )
    )
    assert result.user_id is not None
    assert result.email == "huy@example.com"  # chuẩn hóa lowercase
    user = run(w.users.get_by_id(result.user_id))
    assert user is not None
    assert user.role == "user"
    assert user.is_activated is True
    assert user.password_hash != PASSWORD
    assert len(user.password_hash) == 60  # BCrypt — Đ9
    # Đăng ký gửi mail xác minh (Đ6 đảo lại) — user chưa xác minh.
    assert len(w.mailer.sent) == 1
    mail = w.mailer.sent[0]
    assert mail.kind == "verification" and mail.email == "huy@example.com"
    assert mail.token is not None
    assert user.email_verified_at is None
    # Chưa xác minh thì đăng nhập bị chặn, không cấp token, không
    # tính là đăng nhập sai.
    with pytest.raises(AuthenticationError, match="chưa xác minh"):
        run(w.auth.login(email="huy@example.com", password=PASSWORD))
    assert run(w.refresh_tokens.count()) == 0
    assert w.attempts.failures("huy@example.com") == 0
    # Bấm link trong mail xong thì đăng nhập được.
    verified = run(w.auth.verify_email(token=mail.token))
    assert verified.email_verified_at is not None
    ok = run(w.auth.login(email="huy@example.com", password=PASSWORD))
    assert ok.user_id == result.user_id and ok.access_token


def test_register_verification_token_is_jwt():
    """Token xác minh là JWT purpose=email_verify, sub=user_id."""
    from app.services.auth import _decode_jwt

    w = World()
    result = run(
        w.auth.register(email="jwt@x.co", password=PASSWORD, name="J", consent=True)
    )
    token = w.mailer.sent[0].token
    assert token is not None
    claims = _decode_jwt(token, TEST_SECRET_KEY)
    assert claims["purpose"] == "email_verify"
    assert claims["sub"] == str(result.user_id)


def test_verify_email_sets_verified_at():
    w = World()
    user = register_user(w, "xac@x.co", verify=False)
    token = w.mailer.sent[0].token
    assert token is not None
    verified = run(w.auth.verify_email(token=token))
    assert verified.id == user.id
    assert verified.email_verified_at is not None
    # Bấm lại link đã xác minh: không lỗi, giữ nguyên mốc cũ.
    again = run(w.auth.verify_email(token=token))
    assert again.email_verified_at == verified.email_verified_at


def test_verify_email_rejects_wrong_purpose_and_bad_token():
    from app.services.auth import create_access_token

    w = World()
    user = register_user(w, "sai@x.co", verify=False)
    # Token đúng chữ ký nhưng sai purpose (access JWT) → từ chối.
    access = create_access_token(
        user_id=user.id,
        role="user",
        secret_key=TEST_SECRET_KEY,
        expires_at=utc(2027, 1, 1),
    )
    with pytest.raises(AuthenticationError):
        run(w.auth.verify_email(token=access))
    # Token rác → từ chối.
    with pytest.raises(AuthenticationError):
        run(w.auth.verify_email(token="rac"))


def test_verify_email_rejects_expired_token():
    from app.services.auth import create_email_verification_token

    w = World()
    user = register_user(w, "het@x.co", verify=False)
    expired = create_email_verification_token(
        user_id=user.id,
        secret_key=TEST_SECRET_KEY,
        expires_at=utc(2026, 1, 1),
        issued_at=utc(2025, 12, 31),
    )
    with pytest.raises(AuthenticationError):
        run(w.auth.verify_email(token=expired))


def test_resend_verification_sends_new_link():
    w = World()
    user = register_user(w, "gui@x.co", verify=False)
    assert len(w.mailer.sent) == 1
    run(w.auth.resend_verification(email="gui@x.co"))
    assert len(w.mailer.sent) == 2
    assert w.mailer.sent[1].kind == "verification"
    assert w.mailer.sent[1].token != w.mailer.sent[0].token
    # Link mới xác minh được.
    verified = run(w.auth.verify_email(token=w.mailer.sent[1].token))
    assert verified.id == user.id
    assert verified.email_verified_at is not None


def test_resend_verification_silent_for_unknown_or_verified():
    w = World()
    # Email chưa có tài khoản: im lặng, không gửi gì.
    run(w.auth.resend_verification(email="khong-co@x.co"))
    assert w.mailer.sent == []
    # Đã xác minh: im lặng, không gửi lại.
    user = register_user(w, "roi@x.co", verify=False)
    run(w.auth.verify_email(token=w.mailer.sent[0].token))
    assert run(w.users.get_by_id(user.id)).email_verified_at is not None
    before = len(w.mailer.sent)
    run(w.auth.resend_verification(email="roi@x.co"))
    assert len(w.mailer.sent) == before


# -- SmtpMailer (mock smtplib — không gửi thật) ------------------------------


def _smtp_mailer():
    from app.services.auth import SmtpMailer

    return SmtpMailer(
        host="smtp.gmail.com",
        port=587,
        user="sender@gmail.com",
        password="app-password-16-ky-tu",
        base_url="http://api.test",
        frontend_base_url="http://web.test",
    )


def test_smtp_mailer_sends_verification(caplog):
    """SmtpMailer: STARTTLS + login + gửi đúng To/Subject, body có
    link xác minh; token KHÔNG lọt vào log."""
    import logging
    from unittest.mock import MagicMock, patch

    import smtplib

    token = "jwt-token-gia"
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    with caplog.at_level(logging.INFO, logger="marubatsu.auth.smtp_mailer"):
        with patch.object(smtplib, "SMTP", return_value=smtp):
            run(_smtp_mailer().send_verification(email="a@x.co", token=token))
    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("sender@gmail.com", "app-password-16-ky-tu")
    assert smtp.send_message.call_count == 1
    msg = smtp.send_message.call_args[0][0]
    assert msg["To"] == "a@x.co"
    assert msg["From"] == "sender@gmail.com"
    assert "Xác minh email" in msg["Subject"]
    assert f"http://api.test/auth/verify-email?token={token}" in msg.get_content()
    assert token not in caplog.text  # Đ14: không log token


def test_smtp_mailer_sends_password_reset():
    from unittest.mock import MagicMock, patch

    import smtplib

    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    with patch.object(smtplib, "SMTP", return_value=smtp):
        run(
            _smtp_mailer().send_password_reset(
                email="b@x.co", token="jwt-token-gia"
            )
        )
    msg = smtp.send_message.call_args[0][0]
    assert msg["To"] == "b@x.co"
    assert "Đặt lại mật khẩu" in msg["Subject"]
    assert (
        "http://web.test/reset-password?token=jwt-token-gia"
        in msg.get_content()
    )


def test_smtp_mailer_failure_is_background_logged(caplog):
    """Lỗi SMTP không chặn request: gửi nền, chỉ log loại lỗi,
    không log token/link xác minh."""
    import logging
    from unittest.mock import MagicMock, patch

    import smtplib

    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad")
    captured = []

    async def scenario():
        with (
            patch.object(smtplib, "SMTP", return_value=smtp),
            patch(
                "app.services.auth.asyncio.create_task",
                side_effect=lambda coro: captured.append(coro),
            ),
        ):
            await _smtp_mailer().send_verification(
                email="c@x.co", token="jwt-token-gia"
            )
            assert len(captured) == 1
            await captured[0]

    with caplog.at_level(
        logging.WARNING, logger="marubatsu.auth.smtp_mailer"
    ):
        run(scenario())

    messages = [record.getMessage() for record in caplog.records]
    assert any("SMTP background failed" in message for message in messages)
    assert all("jwt-token-gia" not in message for message in messages)


def test_register_short_password_rejected():
    w = World()
    with pytest.raises(ValidationError):
        run(w.auth.register(email="a@b.co", password="Ab1!", name="A", consent=True))


def test_register_bad_email_rejected():
    w = World()
    with pytest.raises(ValidationError):
        run(
            w.auth.register(
                email="khong-co-a-cong", password=PASSWORD, name="A",
                consent=True,
            )
        )


def test_register_empty_name_allowed_as_none():
    # V14 (Chủ tịch chốt 11/12): tên hiển thị không bắt buộc,
    # name rỗng lưu NULL, username suy từ email nếu không truyền.
    w = World()
    res = run(
        w.auth.register(email="a@b.co", password=PASSWORD, name="   ", consent=True)
    )
    user = run(w.users.get_by_id(res.user_id))
    assert user.name is None
    assert user.username == "a_user"


def test_register_existing_email_rejected():
    """Anh chốt 2026-12-10: email đã tồn tại thì trả lỗi rõ 422
    "Email đã được sử dụng." (mã email_taken) để frontend hiện —
    đổi so với §7.2 cũ (giấu bằng email nhắc + 201 giả thành
    công). Email nhắc vẫn gửi cho chủ email (review Bảo mật)."""
    w = World()
    first = register_user(w, "trung@x.co")
    with pytest.raises(EmailTakenError, match="Email đã được sử dụng."):
        run(
            w.auth.register(
                email="trung@x.co", password="MatKhau123!", name="Khác",
                consent=True,
            )
        )
    assert run(w.users.count()) == 1
    # Vừa gửi email nhắc cho chủ email VỪA trả 422 (quyết của anh
    # 2026-12-10 + review Bảo mật) — không còn 201 giả nữa.
    assert len(w.mailer.sent) == 2
    assert w.mailer.sent[0].kind == "verification"
    assert w.mailer.sent[-1].kind == "account_exists"
    assert w.mailer.sent[-1].email == "trung@x.co"
    assert first.id is not None
    # Email đã tồn tại thì không tạo thêm bằng chứng đồng ý — chỉ
    # lần đăng ký thật đầu tiên mới có 1 dòng.
    assert len(run(w.consents.list_by_user(first.id))) == 1


# -- Bằng chứng đồng ý khi đăng ký (audit pháp lý — lỗi đỏ) ------------


def test_register_without_consent_rejected():
    """Thiếu/không đồng ý thì từ chối — không tạo user, không tạo
    bằng chứng, không gửi mail xác minh."""
    w = World()
    with pytest.raises(ValidationError, match="đồng ý"):
        run(
            w.auth.register(
                email="khong@x.co", password=PASSWORD, name="Không",
                consent=False,
            )
        )
    assert run(w.users.count()) == 0
    assert run(w.consents.count()) == 0
    assert len(w.mailer.sent) == 0


def test_register_with_consent_stores_evidence():
    """Đồng ý thì lưu đủ 4 yếu tố: ai (user_id), thời điểm
    (consented_at), mục đích (purpose), phiên bản chính sách."""
    from app.services.auth import (
        CONSENT_PURPOSE_REGISTER,
        CURRENT_POLICY_VERSION,
    )

    w = World()
    result = run(
        w.auth.register(
            email="dong-y@x.co", password=PASSWORD, name="Đồng Ý",
            consent=True, policy_version="2.0",
            now=utc(2026, 12, 10),
        )
    )
    assert result.user_id is not None
    rows = run(w.consents.list_by_user(result.user_id))
    assert len(rows) == 1
    row = rows[0]
    assert row.user_id == result.user_id
    assert row.purpose == CONSENT_PURPOSE_REGISTER
    assert row.policy_version == "2.0"
    assert row.consented_at == utc(2026, 12, 10)


def test_register_consent_defaults_policy_version():
    """Không gửi policy_version thì lưu bản hiện tại của server."""
    from app.services.auth import CURRENT_POLICY_VERSION

    w = World()
    result = run(
        w.auth.register(
            email="mac-dinh@x.co", password=PASSWORD, name="Mặc Định",
            consent=True,
        )
    )
    rows = run(w.consents.list_by_user(result.user_id))
    assert len(rows) == 1
    assert rows[0].policy_version == CURRENT_POLICY_VERSION


def test_register_consent_checked_before_existing_email():
    """Thiếu đồng ý thì từ chối NGAY CẢ KHI email đã tồn tại — kiểm
    tra cờ trước khi tra email để không tiết lộ email nào đã có tài
    khoản qua mã lỗi (§7.2)."""
    w = World()
    register_user(w, "co-san@x.co")
    assert len(w.mailer.sent) == 1
    with pytest.raises(ValidationError, match="đồng ý"):
        run(
            w.auth.register(
                email="co-san@x.co", password=PASSWORD, name="Khác",
                consent=False,
            )
        )
    # Không gửi thêm mail nào (không lộ email đã tồn tại).
    assert len(w.mailer.sent) == 1


def test_register_existing_email_rejected_even_if_soft_deleted_or_inactive():
    """Email của user đã xóa mềm / chưa kích hoạt vẫn bị chặn —
    get_by_email dùng include_deleted=True, include_inactive=True."""
    w = World()
    user = register_user(w, "cu@x.co", verify=False)
    user.is_deleted = True
    with pytest.raises(EmailTakenError, match="Email đã được sử dụng."):
        run(
            w.auth.register(
                email="cu@x.co", password=PASSWORD, name="Mới", consent=True
            )
        )
    user.is_deleted = False
    user.is_activated = False
    with pytest.raises(EmailTakenError, match="Email đã được sử dụng."):
        run(
            w.auth.register(
                email="cu@x.co", password=PASSWORD, name="Mới", consent=True
            )
        )
    # count() mặc định không đếm user đã xóa/không kích hoạt nên
    # phải đếm kèm cả 2 cờ mới thấy đủ 1 user (không tạo thêm user).
    assert (
        run(
            w.users.count(include_deleted=True, include_inactive=True)
        )
        == 1
    )


def test_short_secret_key_rejected():
    # A115: khoi tao khong chan (token gia phai 401, khong phai 500);
    # secret ngan bi chan luc cap token.
    from datetime import timedelta

    from app.services.auth import DefaultAuthService, create_access_token

    w = World()
    svc = DefaultAuthService(
        w.session,
        users=w.users,
        custom_words=w.custom_words,
        progress=w.progress,
        study_states=w.study_states,
        refresh_tokens=w.refresh_tokens,
        consents=w.consents,
        mailer=w.mailer,
        secret_key="ngan-qua",
    )
    assert svc is not None
    with pytest.raises(ValueError):
        create_access_token(
            user_id=USER1,
            role="user",
            secret_key="ngan-qua",
            expires_at=utc(2027, 1, 1) + timedelta(minutes=60),
        )


# -- Đăng nhập -------------------------------------------------------------------


def test_login_blocked_until_verified_then_works():
    """Cổng đăng nhập (Đ6 đảo lại + anh chốt 16:53): chưa xác minh thì
    đăng nhập bị chặn (401, không cấp token); xác minh xong thì đăng
    nhập được ngay."""
    w = World()
    run(w.auth.register(email="chua@x.co", password=PASSWORD, name="Chưa", consent=True))
    with pytest.raises(AuthenticationError, match="chưa xác minh"):
        run(w.auth.login(email="chua@x.co", password=PASSWORD))
    assert run(w.refresh_tokens.count()) == 0  # chưa cấp token nào
    token = w.mailer.sent[0].token
    assert token is not None
    run(w.auth.verify_email(token=token))
    ok = run(w.auth.login(email="chua@x.co", password=PASSWORD))
    assert ok.user_id is not None and ok.access_token
    assert run(w.refresh_tokens.count()) == 1  # đã cấp token


def test_login_wrong_password_and_unknown_email():
    w = World()
    register_user(w, "sai@x.co")
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="sai@x.co", password="sai-mat-khau"))
    assert w.attempts.failures("sai@x.co") == 1
    # Email chưa tồn tại: báo lỗi chung như sai mật khẩu (§7.3).
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="khong-co@x.co", password=PASSWORD))
    assert w.attempts.failures("khong-co@x.co") == 1


def test_login_lockout_after_5_failures():
    """Đ14: 5 lần sai liên tiếp → khóa 15 phút, hết khóa thì lại được."""
    w = World()
    register_user(w, "khoa@x.co")
    t0 = utc(2026, 12, 9)
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(
                    email="khoa@x.co", password="sai", now=t0
                )
            )
    # Lần 6 — mật khẩu ĐÚNG vẫn bị chặn vì đang khóa.
    with pytest.raises(AccountLockedError):
        run(w.auth.login(email="khoa@x.co", password=PASSWORD, now=t0))
    # Sau 16 phút: khóa hết, đăng nhập lại được.
    ok = run(
        w.auth.login(
            email="khoa@x.co",
            password=PASSWORD,
            now=t0 + timedelta(minutes=16),
        )
    )
    assert ok.user_id is not None and ok.access_token


def test_login_success_resets_failure_count():
    w = World()
    register_user(w, "reset@x.co")
    t0 = utc(2026, 12, 9)
    for _ in range(4):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(email="reset@x.co", password="sai", now=t0)
            )
    assert w.attempts.failures("reset@x.co") == 4
    run(w.auth.login(email="reset@x.co", password=PASSWORD, now=t0))
    assert w.attempts.failures("reset@x.co") == 0
    # Sai lại 4 lần nữa vẫn chưa khóa (đếm từ 0).
    for _ in range(4):
        with pytest.raises(AuthenticationError):
            run(
                w.auth.login(
                    email="reset@x.co",
                    password="sai",
                    now=t0 + timedelta(minutes=1),
                )
            )
    with pytest.raises(AuthenticationError):
        run(
            w.auth.login(
                email="reset@x.co",
                password="sai",
                now=t0 + timedelta(minutes=1),
            )
        )
    with pytest.raises(AccountLockedError):
        run(
            w.auth.login(
                email="reset@x.co",
                password=PASSWORD,
                now=t0 + timedelta(minutes=1),
            )
        )


def test_login_last_login_written_in_background():
    # Chủ tịch quyết 11/12: giữ ghi last_login_at nhưng ở nền sau
    # phản hồi — login không tự ghi, record_last_login ghi sau.
    w = World()
    user = register_user(w, "lan@x.co")
    assert user.last_login_at is None
    result = login_ok(w, "lan@x.co")
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.last_login_at is None
    assert result.login_at is not None
    run(
        w.auth.record_last_login(
            user_id=user.id, at=result.login_at
        )
    )
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.last_login_at == result.login_at


# -- Refresh / đăng xuất ---------------------------------------------------------


def test_refresh_old_token_grace_then_dies():
    """Grace 5 phút giữ 3 thế hệ: nhiều context cùng mã cũ đều
    xoay được trong grace; hết grace mã cũ bị từ chối, token
    hiện tại vẫn sống."""
    w = World()
    register_user(w, "grace@x.co")
    t0 = datetime.now(timezone.utc)
    first = run(w.auth.login(email="grace@x.co", password=PASSWORD, now=t0))
    second = run(w.auth.refresh(refresh_token=first.refresh_token, now=t0))
    assert second.refresh_token != first.refresh_token
    assert second.access_token != first.access_token
    assert second.roles == ["user"]

    third = run(
        w.auth.refresh(
            refresh_token=first.refresh_token,
            now=t0 + timedelta(seconds=30),
        )
    )
    assert third.refresh_token not in {
        first.refresh_token,
        second.refresh_token,
    }

    # Context khác vẫn dùng được mã đầu trong grace 5 phút.
    fourth = run(
        w.auth.refresh(
            refresh_token=first.refresh_token,
            now=t0 + timedelta(seconds=45),
        )
    )
    assert fourth.refresh_token not in {
        first.refresh_token,
        second.refresh_token,
        third.refresh_token,
    }

    fifth = run(
        w.auth.refresh(
            refresh_token=second.refresh_token,
            now=t0 + timedelta(seconds=45),
        )
    )
    assert fifth.refresh_token != fourth.refresh_token

    with pytest.raises(AuthenticationError):
        run(
            w.auth.refresh(
                refresh_token=first.refresh_token,
                now=t0 + timedelta(seconds=301),
            )
        )

    sixth = run(
        w.auth.refresh(
            refresh_token=fifth.refresh_token,
            now=t0 + timedelta(seconds=301),
        )
    )
    assert sixth.refresh_token != fifth.refresh_token

def test_refresh_expired_and_unknown():
    w = World()
    register_user(w, "hethan@x.co")
    login = login_ok(w, "hethan@x.co")
    future = datetime.now(timezone.utc) + timedelta(days=8)
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token, now=future))
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token="a" * 64))


def test_refresh_reads_fresh_role():
    """Manager V41: đổi role thu hồi refresh cũ ngay; đăng nhập
    lại nhận role mới."""
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "len@x.co")
    login = login_ok(w, "len@x.co")
    claims = w.auth.decode_access_token(token=login.access_token)
    assert claims.roles == ["user"]
    run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=user.id, role="admin"
        )
    )
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))
    refreshed = login_ok(w, "len@x.co")
    assert refreshed.roles == ["admin"]
    claims = w.auth.decode_access_token(token=refreshed.access_token)
    assert claims.roles == ["admin"]


def test_logout_revokes_only_one_device():
    w = World()
    register_user(w, "may@x.co")
    laptop = login_ok(w, "may@x.co", device="Laptop")
    phone = login_ok(w, "may@x.co", device="Điện thoại")
    run(w.auth.logout(refresh_token=laptop.refresh_token))
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=laptop.refresh_token))
    # Máy còn lại vẫn refresh được.
    ok = run(w.auth.refresh(refresh_token=phone.refresh_token))
    assert ok.access_token


def test_logout_everywhere():
    w = World()
    user = register_user(w, "moi@x.co")
    first = login_ok(w, "moi@x.co", device="Laptop")
    second = login_ok(w, "moi@x.co", device="Điện thoại")
    count = run(w.auth.logout_everywhere(user_id=user.id))
    assert count == 2
    for token in (first.refresh_token, second.refresh_token):
        with pytest.raises(AuthenticationError):
            run(w.auth.refresh(refresh_token=token))


# -- Quên / đặt lại / đổi mật khẩu ------------------------------------------------


def test_request_reset_unknown_email_is_silent():
    w = World()
    run(w.auth.request_password_reset(email="khong-co@x.co"))
    assert w.mailer.sent == []


def test_request_reset_cooldown_two_minutes():
    """Gửi lại link quên mật khẩu: mỗi email 1 lần / 2 phút (anh yêu
    cầu 10/12) — gửi sớm hơn thì chặn, kể cả email chưa có tài khoản
    (không lộ email tồn tại, §7.7); hết 2 phút thì gửi lại được."""
    w = World()
    register_user(w, "cho@x.co")
    t0 = utc(2026, 12, 9)
    run(w.auth.request_password_reset(email="cho@x.co", now=t0))
    assert len(w.mailer.sent) == 2  # 1 mail xác minh + 1 mail reset
    with pytest.raises(ValidationError, match="2 phút"):
        run(w.auth.request_password_reset(email="cho@x.co", now=t0))
    # Email chưa có tài khoản cũng bị chặn giống nhau.
    run(w.auth.request_password_reset(email="la@x.co", now=t0))
    with pytest.raises(ValidationError, match="2 phút"):
        run(w.auth.request_password_reset(email="la@x.co", now=t0))
    # Hết 2 phút: gửi lại được.
    run(
        w.auth.request_password_reset(
            email="cho@x.co", now=t0 + timedelta(minutes=2)
        )
    )
    assert len(w.mailer.sent) == 3


def test_reset_password_flow():
    w = World()
    user = register_user(w, "quen@x.co")
    login_ok(w, "quen@x.co")
    run(w.auth.request_password_reset(email="quen@x.co"))
    mail = w.mailer.sent[-1]
    assert mail.kind == "password_reset"
    token = mail.token
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.reset_password_token_hash is not None
    assert fresh.reset_password_token_expired_at is not None
    # Dùng link 1 lần: đặt mật khẩu mới xong thì link cũ hết tác dụng.
    run(w.auth.reset_password(token=token, new_password="MatKhauMoi123!"))
    with pytest.raises(AuthenticationError):
        run(
            w.auth.reset_password(token=token, new_password="MatKhauMoi123!")
        )
    # Đăng nhập bằng mật khẩu mới được, mật khẩu cũ không được.
    new_login = run(
        w.auth.login(email="quen@x.co", password="MatKhauMoi123!")
    )
    assert new_login.access_token
    with pytest.raises(AuthenticationError):
        run(w.auth.login(email="quen@x.co", password=PASSWORD))
    # Hash reset đã xóa.
    fresh = run(w.users.get_by_id(user.id))
    assert fresh.reset_password_token_hash is None


def test_reset_password_expired():
    w = World()
    register_user(w, "het1h@x.co")
    run(w.auth.request_password_reset(email="het1h@x.co"))
    token = w.mailer.sent[-1].token
    future = datetime.now(timezone.utc) + timedelta(hours=2)
    with pytest.raises(AuthenticationError):
        run(
            w.auth.reset_password(token=token, new_password="MatKhauMoi123!", now=future)
        )


def test_reset_password_revokes_all_refresh_tokens():
    w = World()
    register_user(w, "thuhoi@x.co")
    login = login_ok(w, "thuhoi@x.co")
    run(w.auth.request_password_reset(email="thuhoi@x.co"))
    token = w.mailer.sent[-1].token
    run(w.auth.reset_password(token=token, new_password="MatKhauMoi123!"))
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))


def test_change_password():
    w = World()
    user = register_user(w, "doi@x.co")
    login = login_ok(w, "doi@x.co")
    with pytest.raises(AuthenticationError):
        run(
            w.auth.change_password(
                user_id=user.id,
                current_password="sai",
                new_password="MatKhauMoi123!",
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.auth.change_password(
                user_id=user.id,
                current_password=PASSWORD,
                new_password="ngan",
            )
        )
    run(
        w.auth.change_password(
            user_id=user.id,
            current_password=PASSWORD,
            new_password="MatKhauMoi123!",
        )
    )
    # Refresh token cũ bị thu hồi (§7.5).
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))
    new_login = run(
        w.auth.login(email="doi@x.co", password="MatKhauMoi123!")
    )
    assert new_login.access_token


# -- Tự xóa tài khoản (audit pháp lý, mục 2) ---------------------------------------


def test_delete_own_account_success():
    """Xóa thành công: user có custom words (1 đang dùng + 1 đã xóa
    mềm) + tiến độ (trỏ từ Kho lẫn từ tự tạo) + study states +
    refresh tokens (2 phiên) + bằng chứng consent + feedback → sau
    khi xóa: mọi dòng riêng của user mất, feedback còn nhưng
    user_id NULL (ẩn danh)."""
    w = seed_basic()
    user = register_user(w, "xoa@x.co")
    cw1 = w.custom_word(user.id, w.lesson_a1_l1, "てすと", "てすと", "test")
    cw2 = w.custom_word(user.id, w.lesson_a1_l1, "けす", "けす", "xóa")
    cw2.is_deleted = True
    run(w.custom_words.update(cw2))
    w.progress_row(user.id, word=w.w_akarui)
    w.progress_row(user.id, custom_word=cw1)
    w.put_study_state(
        user.id,
        f"lesson:{w.lesson_a1_l1.id}",
        current_word_id=w.w_akarui.id,
    )
    login_ok(w, "xoa@x.co", device="Laptop")
    login_ok(w, "xoa@x.co", device="Điện thoại")
    w.feedback(user.id, type="bug", content="lỗi")
    assert len(run(w.consents.list_by_user(user.id))) == 1
    assert len(run(w.refresh_tokens.list_by_user(user.id))) == 2

    run(w.auth.delete_own_account(user_id=user.id, password=PASSWORD))

    assert (
        run(
            w.users.get_by_id(
                user.id, include_deleted=True, include_inactive=True
            )
        )
        is None
    )
    assert run(w.custom_words.list_by_user(user.id, include_deleted=True)) == []
    assert run(w.progress.list_by_user(user.id)) == []
    assert run(w.study_states.list_by_user(user.id)) == []
    assert run(w.refresh_tokens.list_by_user(user.id)) == []
    assert run(w.consents.list_by_user(user.id)) == []
    feedbacks = run(w.feedbacks.list())
    assert len(feedbacks) == 1
    assert feedbacks[0].user_id is None


def test_delete_own_account_wrong_password():
    """Mật khẩu sai → AuthenticationError + không dòng nào bị xóa."""
    w = seed_basic()
    user = register_user(w, "sai@x.co")
    w.custom_word(user.id, w.lesson_a1_l1, "てすと", "てすと", "test")
    w.progress_row(user.id, word=w.w_akarui)
    w.put_study_state(user.id, f"lesson:{w.lesson_a1_l1.id}")
    login_ok(w, "sai@x.co", device="Laptop")

    with pytest.raises(AuthenticationError):
        run(
            w.auth.delete_own_account(
                user_id=user.id, password="sai-mat-khau"
            )
        )

    assert run(w.users.get_by_id(user.id)) is not None
    assert len(run(w.custom_words.list_by_user(user.id))) == 1
    assert len(run(w.progress.list_by_user(user.id))) == 1
    assert len(run(w.study_states.list_by_user(user.id))) == 1
    assert len(run(w.refresh_tokens.list_by_user(user.id))) == 1
    assert len(run(w.consents.list_by_user(user.id))) == 1


def test_delete_own_account_last_admin_forbidden():
    """User là admin cuối cùng → ForbiddenError + không dòng nào
    bị xóa (mật khẩu đúng vẫn bị chặn — kiểm tra mật khẩu trước
    kiểm tra admin cuối)."""
    w = World()
    admin = seed_admin(w, "admin@x.co")

    with pytest.raises(ForbiddenError):
        run(
            w.auth.delete_own_account(
                user_id=admin.id, password=PASSWORD
            )
        )

    assert run(w.users.get_by_id(admin.id)) is not None
    assert len(run(w.consents.list_by_user(admin.id))) == 1


def test_delete_own_account_locked_account_401():
    """Tài khoản bị khóa (is_activated=false) → AuthenticationError
    (401, không phải 423 — quyết (b) 11/12 ~01:52) + không dòng nào
    bị xóa."""
    w = World()
    user = register_user(w, "khoa@x.co")
    user.is_activated = False
    run(w.users.update(user))

    with pytest.raises(AuthenticationError):
        run(
            w.auth.delete_own_account(user_id=user.id, password=PASSWORD)
        )

    assert (
        run(
            w.users.get_by_id(
                user.id, include_deleted=True, include_inactive=True
            )
        )
        is not None
    )
    assert len(run(w.consents.list_by_user(user.id))) == 1


def test_delete_own_account_already_deleted_422():
    """User đã bị xóa mềm rồi gọi lại → ValidationError (422,
    'Tài khoản này đã bị xóa.')."""
    w = World()
    user = register_user(w, "xoa-roi@x.co")
    user.is_deleted = True
    run(w.users.update(user))

    with pytest.raises(ValidationError):
        run(
            w.auth.delete_own_account(user_id=user.id, password=PASSWORD)
        )


# -- Quản trị user (Đ15) ------------------------------------------------------------


def test_admin_list_users_requires_admin():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "thuong@x.co")
    with pytest.raises(ForbiddenError):
        run(w.auth.list_users(admin_id=user.id))
    rows = run(w.auth.list_users(admin_id=admin.id))
    assert {u.email for u in rows} == {"admin@x.co", "thuong@x.co"}


def test_admin_promote_and_demote():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "len2@x.co")
    promoted = run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=user.id, role="admin"
        )
    )
    assert promoted.role == "admin"
    demoted = run(
        w.auth.set_user_role(
            admin_id=admin.id, user_id=user.id, role="user"
        )
    )
    assert demoted.role == "user"
    with pytest.raises(ValidationError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id, user_id=user.id, role="superuser"
            )
        )
    with pytest.raises(NotFoundError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id,
                user_id=uuid.uuid4(),
                role="admin",
            )
        )


def test_admin_cannot_demote_or_lock_self():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    with pytest.raises(ForbiddenError):
        run(
            w.auth.set_user_role(
                admin_id=admin.id, user_id=admin.id, role="user"
            )
        )
    with pytest.raises(ForbiddenError):
        run(
            w.auth.set_user_activated(
                admin_id=admin.id, user_id=admin.id, is_activated=False
            )
        )


def test_admin_lock_revokes_tokens_and_blocks_login():
    w = World()
    admin = seed_admin(w, "admin@x.co")
    user = register_user(w, "khoa@x.co")
    login = login_ok(w, "khoa@x.co")
    locked = run(
        w.auth.set_user_activated(
            admin_id=admin.id, user_id=user.id, is_activated=False
        )
    )
    assert locked.is_activated is False
    # Refresh token bị thu hồi ngay.
    with pytest.raises(AuthenticationError):
        run(w.auth.refresh(refresh_token=login.refresh_token))
    # Không đăng nhập được nữa.
    with pytest.raises(AccountLockedError):
        run(w.auth.login(email="khoa@x.co", password=PASSWORD))
    # Mở lại thì đăng nhập được.
    run(
        w.auth.set_user_activated(
            admin_id=admin.id, user_id=user.id, is_activated=True
        )
    )
    ok = run(w.auth.login(email="khoa@x.co", password=PASSWORD))
    assert ok.access_token


def test_admin_demote_second_admin_keeps_one_admin():
    """Hạ cấp admin khi còn admin khác thì được (luôn còn ít nhất 1)."""
    w = World()
    admin_a = seed_admin(w, "a@x.co")
    admin_b = seed_admin(w, "b@x.co")
    demoted = run(
        w.auth.set_user_role(
            admin_id=admin_a.id, user_id=admin_b.id, role="user"
        )
    )
    assert demoted.role == "user"
    admins = [
        u for u in run(w.auth.list_users(admin_id=admin_a.id))
        if u.role == "admin"
    ]
    assert [u.email for u in admins] == ["a@x.co"]


# -- Access JWT -------------------------------------------------------------------


def test_decode_access_token_claims():
    w = World()
    user = register_user(w, "jwt@x.co")
    login = login_ok(w, "jwt@x.co")
    claims = w.auth.decode_access_token(token=login.access_token)
    assert claims.user_id == user.id
    assert claims.roles == ["user"]
    assert (
        claims.expires_at - claims.issued_at
    ) == timedelta(minutes=60)  # Đ7 đổi 11/12: 60 phút
    # Token bị sửa thì từ chối.
    with pytest.raises(AuthenticationError):
        w.auth.decode_access_token(token=login.access_token + "x")
    # Token hết hạn thì từ chối.
    from app.services.auth import create_access_token

    expired = create_access_token(
        user_id=user.id,
        role="user",
        secret_key=TEST_SECRET_KEY,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    with pytest.raises(AuthenticationError):
        w.auth.decode_access_token(token=expired)


def test_access_token_expiry_follows_settings():
    """Đ7 đổi 11/12: hạn access token đọc từ settings — service dựng
    với access_token_expire_minutes khác mặc định thì JWT exp theo
    đúng giá trị đó (chứng minh env ACCESS_TOKEN_EXPIRE_MINUTES
    có tác dụng thật, không phải hằng cứng)."""
    from app.services.auth import DefaultAuthService

    w = World()
    user = register_user(w, "han120@x.co")
    auth120 = DefaultAuthService(
        w.session,
        users=w.users,
        custom_words=w.custom_words,
        progress=w.progress,
        study_states=w.study_states,
        refresh_tokens=w.refresh_tokens,
        consents=w.consents,
        mailer=w.mailer,
        secret_key=TEST_SECRET_KEY,
        access_token_expire_minutes=120,
    )
    login = run(auth120.login(email="han120@x.co", password=PASSWORD))
    claims = auth120.decode_access_token(token=login.access_token)
    assert claims.user_id == user.id
    assert (
        claims.expires_at - claims.issued_at
    ) == timedelta(minutes=120)


def test_access_token_expiry_must_be_positive():
    """access_token_expire_minutes <= 0 thì từ chối ngay lúc dựng
    service (tránh cấp token hết hạn ngay lập tức)."""
    from app.services.auth import DefaultAuthService

    w = World()
    with pytest.raises(ValueError):
        DefaultAuthService(
            w.session,
            users=w.users,
            custom_words=w.custom_words,
            progress=w.progress,
            study_states=w.study_states,
            refresh_tokens=w.refresh_tokens,
            consents=w.consents,
            mailer=w.mailer,
            secret_key=TEST_SECRET_KEY,
            access_token_expire_minutes=0,
        )
