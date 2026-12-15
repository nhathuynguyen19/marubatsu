"""Van ban feedback chua chuan hoa NFC.

create_feedback chi strip content/page/context, update_feedback
chi strip admin_reply, list_all chi strip khoa loc page/context:
gui tieng Viet/tieng Nhat dang NFD (macOS/iOS hay sinh) thi luu
nguyen van NFD, loc Admin bang dang NFC khong khop dong, cung mot
noi dung luu hai dang tuy may. Chuan hoa NFC sau strip o ca duong
ghi va khoa loc; trong -> None/chan trong giu nguyen, khoang
trang ben trong giu nguyen, fullwidth/zero-width khong gop.
"""

from __future__ import annotations

import unicodedata

from tests.world import run, seed_basic


def _nfd(text: str) -> str:
    return unicodedata.normalize("NFD", text)


def _make_user(w, email):
    res = run(
        w.auth.register(
            email=email, password="Test1234!", name="Test",
            consent=True,
        )
    )
    assert res.user_id is not None
    user = run(w.users.get_by_email(email))
    assert user is not None
    return user


def test_create_feedback_nfd_stored_nfc_and_filter_matches():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = run(
        w.feedback_svc.create_feedback(
            user.id,
            type="bug",
            content=_nfd("  lỗi ở trang học  "),
            page=_nfd("/học"),
            context_type=_nfd("từ"),
            context_id=_nfd("がくせい"),
        )
    )
    assert row.content == "lỗi ở trang học"
    assert row.page == "/học"
    assert row.context_type == "từ"
    assert row.context_id == "がくせい"
    # Loc Admin bang dang NFC va dang NFD deu khop dong da luu.
    for page in ("/học", _nfd("/học")):
        rows = run(w.feedback_svc.list_all(page=page))
        assert [r.id for r in rows] == [row.id]
    rows = run(
        w.feedback_svc.list_all(
            context_type=_nfd("từ"), context_id="がくせい"
        )
    )
    assert [r.id for r in rows] == [row.id]


def test_admin_reply_nfd_stored_nfc():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = w.feedback(user.id, type="bug", content="lỗi")
    updated = run(
        w.feedback_svc.update_feedback(
            row.id,
            admin_reply=_nfd("  đã sửa\n\n  cảm ơn bạn  "),
            is_admin=True,
        )
    )
    assert updated.admin_reply == "đã sửa\n\n  cảm ơn bạn"


def test_feedback_nfc_keeps_fullwidth_and_zero_width():
    w = seed_basic()
    user = _make_user(w, "user@example.com")
    row = run(
        w.feedback_svc.create_feedback(
            user.id,
            type="other",
            content="ｌỗｉ\u200bở đây",
            page="   ",
        )
    )
    # Khong NFKC: fullwidth va zero-width giu nguyen.
    assert row.content == "ｌỗｉ\u200bở đây"
    assert row.page is None
