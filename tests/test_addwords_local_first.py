"""Regression: /add-words lưu máy trước, đồng bộ sau (Chủ tịch 14/12).

Hàng chờ client gửi qua POST /custom-words nên luật trùng Đ16 giữ
nguyên. Các trình tự server phải đỡ được cho hàng chờ:
- gửi lại sau khi đã lưu mà mất phản hồi: blocked + dòng cũ, 1 dòng.
- trùng custom khác bài: duplicate_custom trước, keep/replace sau.
- trùng Kho: linked, gửi lại vẫn 1 dòng link, không bản sao.
- trùng chắc chắn cùng bài: blocked kể cả kèm lựa chọn.
FE: hàng chờ localStorage theo user, huy hiệu chưa đồng bộ, tự gửi
khi online/view-shown, không chặn beforeunload, không qua /sync/push.
"""

from pathlib import Path

from tests.world import USER1, run, seed_basic

ROOT = Path(__file__).resolve().parents[1]
SRC = (
    ROOT / "frontend/src/content/add-words/index.html"
).read_text(encoding="utf-8")


def _create(w, lesson, form="ねこ", reading="ねこ", meaning="mèo", **kw):
    return run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=lesson.id,
            written_form=form,
            reading=reading,
            meaning=meaning,
            **kw,
        )
    )


def test_resend_after_lost_response_no_copy():
    """Lỗi/mất phản hồi rồi gửi lại đúng mục hàng chờ: không bản sao,
    server trả blocked kèm dòng cũ để client nhận làm đã đồng bộ."""
    w = seed_basic()
    first = _create(w, w.lesson_a1_l1)
    assert first.kind == "created"
    second = _create(w, w.lesson_a1_l1)
    assert second.kind == "blocked"
    assert second.custom_word.id == first.custom_word.id
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_queue_duplicate_other_lesson_keep_then_replace():
    """Trùng custom khác bài: hộp chọn trước khi lưu; keep không đổi,
    replace lấy nghĩa mới, vẫn đúng 1 dòng (Đ16, không đổi luật)."""
    w = seed_basic()
    _create(w, w.lesson_a1_l1, meaning="nghĩa cũ")
    dup = _create(w, w.lesson_a2_4_l1, meaning="nghĩa mới")
    assert dup.kind == "duplicate_custom"
    assert dup.duplicate.old_custom_word.meaning == "nghĩa cũ"
    kept = _create(
        w, w.lesson_a2_4_l1, meaning="nghĩa mới",
        custom_duplicate_choice="keep",
    )
    assert kept.kind == "kept_custom"
    rows = run(w.custom_words.list_by_user(USER1))
    assert len(rows) == 1 and rows[0].meaning == "nghĩa cũ"
    replaced = _create(
        w, w.lesson_a2_4_l1, meaning="nghĩa mới",
        custom_duplicate_choice="replace", meaning_choice="new",
    )
    assert replaced.kind == "replaced_custom"
    rows = run(w.custom_words.list_by_user(USER1))
    assert len(rows) == 1 and rows[0].meaning == "nghĩa mới"
    assert rows[0].lesson_id == w.lesson_a1_l1.id


def test_queue_kho_duplicate_links_and_resend_no_copy():
    """Trùng Kho bài khác thành link riêng; gửi lại vẫn 1 dòng link."""
    w = seed_basic()
    first = _create(
        w, w.lesson_a2_4_l1, form="あかるい", reading="あかるい",
        meaning="nghĩa tự tạo",
    )
    assert first.kind == "linked"
    second = _create(
        w, w.lesson_a2_4_l1, form="あかるい", reading="あかるい",
        meaning="nghĩa tự tạo",
    )
    assert second.kind == "linked"
    assert second.custom_word.id == first.custom_word.id
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_frontend_queue_contract():
    # Hàng chờ theo user + huy hiệu chưa đồng bộ + tự gửi lại.
    assert "marubatsu-addwords-queue-" in SRC
    assert "Chưa đồng bộ" in SRC
    assert "window.addEventListener('online'" in SRC
    assert "flushQueue();" in SRC
    # Đồng bộ qua POST /custom-words giữ luật Đ16; hàng chờ không đi
    # đường /sync/push (đường đó chỉ cho từ khách lúc đăng nhập).
    assert "apiWithBusyRetry('/custom-words', { method: 'POST', body: body })" in SRC
    queue_block = SRC[SRC.index("Hang cho luu may truoc"):SRC.index("function renderCustomList")]
    assert "apiWithBusyRetry('/sync/push" not in queue_block
    # Đã lưu trên máy: không chặn thoát trang nữa.
    assert "addEventListener('beforeunload'" not in SRC
    # Gửi lại idempotent: blocked cùng cặp + cùng bài thì nhận dòng server.
    assert "Gui lai idempotent" in SRC
    # Lỗi tạm thời giữ hàng chờ; lỗi nghiệp vụ giữ trạng thái lỗi gửi lại.
    assert "se tu gui khi co mang" in SRC or "sẽ tự gửi khi có mạng" in SRC
    assert "_queueState = 'error'" in SRC
