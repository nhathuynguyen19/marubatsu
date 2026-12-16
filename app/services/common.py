"""Kiểu dùng chung + lớp nền cho service — Marubatsu.

Quy ước (theo tầng repository):
- Repository KHÔNG commit — service mới commit, sau khi mọi thay đổi
  trong một thao tác đã xong; lỗi giữa chừng thì rollback.
- Service chỉ phụ thuộc Protocol của repository, KHÔNG phụ thuộc bản
  cài đặt Postgres — unit test tiêm fake repository vào.
- Service KHÔNG tính FSRS (§1.1): trình duyệt tính difficulty /
  stability rồi gửi lên; service chỉ áp máy trạng thái (§3.2) +
  kiểm tra luật (§3.4) rồi lưu.
"""

from __future__ import annotations

import functools
import math
import unicodedata
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

# 3 mức chấm của trang → FSRS (§2.4): Again / Hard / Good.
# Easy (G=4) không dùng — trang không có nút "quá dễ".
Grade = Literal["again", "hard", "good"]

# Trạng thái mastery_level (§3.2, Đ2): forgotten là giá trị riêng.
MasteryLevel = Literal["known", "half", "unknown", "forgotten"]

GRADES: tuple[Grade, Grade, Grade] = ("again", "hard", "good")


# Loại phản hồi (bảng feedbacks, V4) + trạng thái xử lý của admin.
FeedbackType = Literal["bug", "suggestion", "question", "other"]
FeedbackStatus = Literal["new", "in_progress", "resolved", "closed"]

FEEDBACK_TYPES: tuple[FeedbackType, ...] = (
    "bug",
    "suggestion",
    "question",
    "other",
)
FEEDBACK_STATUSES: tuple[FeedbackStatus, ...] = (
    "new",
    "in_progress",
    "resolved",
    "closed",
)


def has_format_chars(value: str) -> bool:
    """Ky tu dinh dang Unicode (category Cf: zero-width U+200B,
    BOM U+FEFF, bidi override/isolate U+202E/U+2066...) — vo hinh
    hoac dao chieu hien thi, khong thuoc mat chu/cach doc tu vung.
    Lot vao cap tu thi tu nhin giong het nhung khac chuoi, ne kiem
    trung va tach dong/tien do."""
    return any(unicodedata.category(ch) == "Cf" for ch in value)


def strip_format_chars(value: str) -> str:
    """Loai ky tu Cf khoi khoa truy van (dan tu web/PDF) de khop
    ban sach da luu, va khoi khoa dedupe/scope_key de cung mot
    su kien/scope khong tach thanh hai khoa nhin giong het nhau;
    duong ghi noi dung tu thi chan han thay vi tu sua."""
    return "".join(
        ch for ch in value if unicodedata.category(ch) != "Cf"
    )


def fsrs_interval_days(stability) -> int:
    """Interval FSRS-5 mục tiêu nhớ 90%: round(stability) kẹp [1, 36500],
    khớp fsrsInterval phía client (fsrs-grade.js)."""
    try:
        s = float(stability)
    except (TypeError, ValueError):
        return 1
    if not s > 0:
        return 1
    return min(36500, max(1, math.floor(s + 0.5)))


def fsrs_due_at(last_marked_at, stability):
    """Một nguồn sự thật due: last_marked_at + interval FSRS ngày.

    Interval nguyên ngày đã duyệt nên R thật tại due có thể trên
    hoặc dưới 90% khi round(stability) lệch stability; biểu đồ/
    nhãn phải hiện R thật này, không ép due thành mốc R=90%.
    """
    if last_marked_at is None:
        return None
    return last_marked_at + timedelta(days=fsrs_interval_days(stability))


def fsrs_retrievability(stability, elapsed_days) -> float:
    """R FSRS-5: (1 + (19/81) * t / S)^-0.5, t/S tính bằng ngày."""
    try:
        s = float(stability)
        t = float(elapsed_days)
    except (TypeError, ValueError):
        return 0.0
    if not s > 0:
        return 0.0
    if not t > 0:
        return 1.0
    return (1 + (19 / 81) * t / s) ** -0.5


# Lặp cùng mức chấm khi trạng thái đã ở mức đích của nút đó:
# known+Thuộc, forgotten/unknown+Quên/Chưa thuộc, half+50-50.
_REPEAT_MASTERY_BY_GRADE = {
    "good": ("known",),
    "again": ("forgotten", "unknown"),
    "hard": ("half",),
}


def is_repeat_grade_before_due(
    *, mastery_level, last_marked_at, stability, grade, at
) -> bool:
    """Spam lặp cùng mức chấm khi chưa tới hạn ôn FSRS.

    BUG 13:21 15/12/2026 ('mikka'): Thuộc lặp cùng buổi nhân
    stability same-day và dời last_marked_at, kéo dài lịch giả.
    BUG 22:09 15/12/2026: Quên rồi chưa đến hạn bấm Quên nữa cũng
    cộng dồn difficulty/stability sai; tương tự Chưa thuộc/50-50
    spam. Lặp cùng mức trước hạn không phải ôn/học lại thật:
    không đổi reps/difficulty/stability/last_marked_at, không
    ranking; lịch sử vẫn ghi before == after. Đổi mức thật
    (known->Quên lần đầu, forgotten->Thuộc, unknown->50-50/Thuộc,
    half->Thuộc/Chưa thuộc) không bị chặn. Thiếu
    last_marked_at/stability thì không chứng minh được chưa đến
    hạn -> coi như đến hạn (giữ hành vi cũ)."""
    if mastery_level not in _REPEAT_MASTERY_BY_GRADE.get(grade, ()):
        return False
    if last_marked_at is None or at is None or stability is None:
        return False
    due = fsrs_due_at(last_marked_at, stability)
    return at < due


def is_grade_before_due(*, last_marked_at, stability, at) -> bool:
    """Luat moi 16/12/2026: co tien do va chua toi han FSRS thi
    MOI muc cham bi chan (ke ca doi muc/sua nham lan dau; duong
    sua nham la rollback lan moi nhat). Thieu last/stability:
    khong chung minh duoc han -> coi nhu den han (dong legacy
    khong bi khoa hoc; stability thieu van tinh interval 1 ngay
    qua fsrs_due_at neu co last_marked_at)."""
    if last_marked_at is None or at is None:
        return False
    return at < fsrs_due_at(last_marked_at, stability)


def is_known_repeat_before_due(
    *, mastery_level, last_marked_at, stability, grade, at
) -> bool:
    """Tên cũ của guard Thuộc lặp; giữ cho đường gọi/test cũ."""
    return grade == "good" and is_repeat_grade_before_due(
        mastery_level=mastery_level,
        last_marked_at=last_marked_at,
        stability=stability,
        grade=grade,
        at=at,
    )


# Cửa sổ phiên đổi mức: lapse + học lại/sửa nhầm lần đầu trong
# cửa sổ vẫn áp; lật qua lật lại tiếp trong cửa sổ là spam.
GRADE_FLIP_WINDOW = timedelta(minutes=15)


def grade_target_mastery(grade, ever_known):
    """Mức đích của nút chấm theo máy trạng thái §3.2."""
    if grade == "good":
        return "known"
    if grade == "hard":
        return "half"
    if grade == "again":
        return "forgotten" if ever_known else "unknown"
    return None


def is_alternating_grade_before_due(
    *, mastery_level, ever_known, last_marked_at, stability,
    grade, at, recent_transitions,
) -> bool:
    """Spam đổi mức luân phiên trước hạn (22:33-22:34 15/12/2026).

    Thuộc<->Quên (iie) và Chưa thuộc<->50-50 luân phiên: mỗi lần
    đều là transition thật nên guard lặp cùng mức không chặn,
    D/S/reps/last/ranking cộng dồn sai. Khóa khi đồng thời:
    chưa tới hạn FSRS, lần chấm quay lại mức của lần đổi mức thật
    gần nhất, và trong cửa sổ phiên 15 phút đã có >= 2 lần đổi
    mức thật của cùng user+từ (từ grade_history, dòng khóa
    before == after không tính). Lapse đầu, học lại/sửa nhầm lần
    đầu và tiến bộ một chiều vẫn áp; hết cửa sổ hoặc đến hạn
    mở lại. recent_transitions: iterable (graded_at,
    mastery_before, mastery_after), thứ tự bất kỳ."""
    target = grade_target_mastery(grade, ever_known)
    if target is None or target == mastery_level:
        return False
    if last_marked_at is None or at is None or stability is None:
        return False
    if at >= fsrs_due_at(last_marked_at, stability):
        return False
    window_start = at - GRADE_FLIP_WINDOW
    transitions = [
        (graded_at, before, after)
        for graded_at, before, after in (recent_transitions or [])
        if graded_at is not None
        and before is not None
        and after is not None
        and before != after
        and window_start < graded_at <= at
    ]
    if len(transitions) < 2:
        return False
    transitions.sort(key=lambda row: row[0])
    prev, last = transitions[-2], transitions[-1]
    # Chỉ khóa khi hai lần đổi gần nhất là lật qua lật lại cùng một
    # cặp mức (known<->forgotten, unknown<->half...). Chuỗi học
    # thật unknown->known->forgotten->known (học lại) không phải
    # cặp lật thuần nên vẫn áp; lật tiếp sau đó mới khóa.
    pure_flip_flop = prev[1] == last[2] and prev[2] == last[1]
    return pure_flip_flop and last[1] == target


# FSRS-5 19 tham số mặc định — khớp FSRS_W phía client
# (frontend/assets/fsrs-grade.js). Server tự tính giá trị kỳ vọng
# để kẹp D/S client: spam luân phiên offline gộp thành một sự
# kiện sync mang D/S của nhiều lần lật (ca arigatou 22:57
# 15/12/2026: grade=again, mastery=known, D8.83/S0.20 lọt vì
# server chưa có dòng + history trống). Backend là chốt FSRS.
FSRS_W = (
    0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604,
    0.0046, 1.54575, 0.1192, 1.01925, 1.9395, 0.11, 0.29605,
    2.2698, 0.2315, 2.9898, 0.51655, 0.6621,
)
_FSRS_GRADE_NUM = {"again": 1, "hard": 2, "good": 3}


def _fsrs_d0(g: int) -> float:
    return min(10.0, max(1.0, FSRS_W[4] - math.exp(FSRS_W[5] * (g - 1)) + 1))


def fsrs_expected(prev_difficulty, prev_stability, elapsed_days, grade):
    """(difficulty, stability) FSRS-5 cho đúng MỘT lần chấm từ
    trạng thái server; prev None = lần chấm đầu (D0/S0). Khớp
    fsrsNext phía client."""
    g = _FSRS_GRADE_NUM.get(grade)
    if g is None:
        return None
    w = FSRS_W
    if prev_difficulty is None or prev_stability is None:
        return _fsrs_d0(g), max(w[g - 1], 0.1)
    d = float(prev_difficulty)
    s = float(prev_stability)
    t = float(elapsed_days) if elapsed_days is not None else 1.0
    d_prime = d + (-w[6] * (g - 3)) * (10 - d) / 9
    d_next = min(10.0, max(1.0, w[7] * _fsrs_d0(4) + (1 - w[7]) * d_prime))
    if t < 1:
        s_next = s * math.exp(w[17] * (g - 3 + w[18]))
        if g >= 2:
            s_next = max(s_next, s)
    else:
        r = (1 + (19 / 81) * t / s) ** -0.5 if s > 0 else 0.0
        if grade == "again":
            s_f = (
                w[11] * d ** (-w[12])
                * ((s + 1) ** w[13] - 1)
                * math.exp(w[14] * (1 - r))
            )
            s_next = min(s_f, s)
        else:
            h = w[15] if grade == "hard" else 1.0
            s_next = s * (
                1 + math.exp(w[8]) * (11 - d) * s ** (-w[9])
                * (math.exp(w[10] * (1 - r)) - 1) * h
            )
    return d_next, max(s_next, 0.1)


def clamp_client_fsrs(
    prev_difficulty, prev_stability, elapsed_days, grade,
    client_difficulty, client_stability,
):
    """Giữ D/S client khi gần giá trị FSRS server tính (làm tròn/
    bản client cũ); lệch xa là dấu vết nhiều lần lật offline
    hoặc D/S tùy ý -> thay cặp giá trị server cho một lần chấm."""
    expected = fsrs_expected(
        prev_difficulty, prev_stability, elapsed_days, grade
    )
    if expected is None:
        return client_difficulty, client_stability
    try:
        cd = float(client_difficulty)
        cs = float(client_stability)
    except (TypeError, ValueError):
        return expected
    ed, es = expected
    if abs(cd - ed) <= 1.25 and es > 0 and 0.25 <= cs / es <= 4.0:
        return cd, cs
    return expected


def grade_transition(existing_mastery, existing_reps, ever_known, grade):
    """Máy trạng thái §3.2 dùng chung grading/sync: trả
    (mastery, reps, ever_known) cho một lần chấm từ trạng thái
    server (existing_mastery None = chưa học)."""
    if existing_mastery is None:
        mastery = {"again": "unknown", "hard": "half",
                   "good": "known"}[grade]
        return mastery, (0 if grade == "again" else 1), grade == "good"
    if ever_known:
        if grade == "again":
            return "forgotten", 0, True
        return "known", (existing_reps or 0) + 1, True
    mastery = {"again": "unknown", "hard": "half",
               "good": "known"}[grade]
    reps = 0 if grade == "again" else (existing_reps or 0) + 1
    return mastery, reps, grade == "good"


class ServiceBase:
    """Lớp nền: giữ session để commit/rollback sau mỗi thao tác ghi.

    Service chỉ đọc (Sync) không cần session nên không kế thừa lớp
    này. Catalog giữ session vì admin ghi kiến thức nền (Đ15).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _commit(self) -> None:
        await self._session.commit()

    async def _rollback(self) -> None:
        await self._session.rollback()


def atomic(fn):
    """Decorator cho thao tác ghi: xong thì commit, lỗi thì rollback.

    Chỉ dùng cho method của lớp kế thừa ServiceBase.
    """

    @functools.wraps(fn)
    async def wrapper(self: ServiceBase, *args, **kwargs):
        # Manager duyệt từng mục: service đích chạy trong savepoint
        # của caller, chỉ flush; caller commit cả mục+audit nguyên tử.
        defer = bool(
            getattr(self._session, "info", {}).get(
                "manager_defer_commit"
            )
        )
        try:
            result = await fn(self, *args, **kwargs)
            if defer:
                await self._session.flush()
            else:
                await self._commit()
            return result
        except Exception:
            if not defer:
                await self._rollback()
            raise

    return wrapper
