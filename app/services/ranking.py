"""Ranking retention-first — điểm server tự tính từ sự kiện chấm thật.

Luật (Chủ tịch chốt 13/12/2026, packet ranking-retention.md):
- Không trần điểm/ngày, không khái niệm đúng hạn/quá hạn.
- Từ Kho mới Thuộc +10; ôn lại Thuộc +6 khi cách lần chấm hợp lệ
  gần nhất của chính từ đó >= 20 giờ (server kiểm last_marked_at DB).
- 50-50 mới +4; 50-50 ôn lại đủ khoảng cách +3.
- Chưa thuộc/Quên +1 cố gắng, mỗi từ tối đa 1 lần/ngày.
- Mục tiêu ngày 20 từ +15; chuỗi 3/5/7 ngày trong tuần +10/+20/+30.
- Comeback sau nghỉ >= 7 ngày, buổi đầu >= 10 từ: +50 một lần.
- Chỉ từ Kho đang hiện; custom 0 điểm; sync không sinh điểm.
- ranking_events append-only, dedupe_key chống trùng offline/retry;
  ghi cùng transaction với learning_progress (service chấm commit).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RankingEvent, RankingLeagueMember, User, Word
from app.models.ranking import LEAGUES
from app.services.common import strip_format_chars
from app.services.ranking_cache import RANKING_CACHE

TZ = timezone(timedelta(hours=7))  # Asia/Saigon, không DST
REVIEW_GAP = timedelta(hours=20)
DAILY_GOAL_WORDS = 20
DAILY_GOAL_POINTS = 15
STREAK_POINTS = {3: 10, 5: 20, 7: 30}
COMEBACK_GAP_DAYS = 7
COMEBACK_MIN_WORDS = 10
COMEBACK_POINTS = 50
LEAGUE_GROUP_SIZE = 20
LEAGUE_MOVE = 5
GRADE_KINDS = ("grade_good", "grade_hard", "grade_again")


def clean_client_event_id(
    client_event_id: str | None,
) -> str | None:
    """Chuẩn hóa khóa dedupe chấm: loại ký tự Cf + cắt khoảng
    trắng hai đầu.

    " evt-1 " và "evt-1" là cùng một sự kiện retry; id toàn
    khoảng trắng coi như không gửi id (trước đây truthy nên mọi
    lần chấm dùng chung một khóa, lần chấm khác bị coi là retry).
    Ký tự định dạng vô hình/bidi (category Cf: U+200B, U+FEFF,
    U+202E...) cũng vậy: "evt\\u200b-1" nhìn giống hệt "evt-1"
    nhưng khác chuỗi nên retry né dedupe, áp FSRS/điểm lần hai;
    id toàn Cf truthy nên mọi lần chấm dùng chung một khóa.
    Khoảng trắng bên trong giữ nguyên.
    """
    return strip_format_chars(client_event_id or "").strip() or None


def local_date(now: datetime) -> date:
    return now.astimezone(TZ).date()


def week_key(day: date) -> str:
    monday = day - timedelta(days=day.weekday())
    return monday.isoformat()


def month_key(day: date) -> str:
    return day.strftime("%Y-%m")


def grade_points(
    *,
    grade: str,
    existing_mastery: str | None,
    ever_known: bool,
    last_marked_at: datetime | None,
    now: datetime,
    effort_already_today: bool = False,
) -> int:
    """Điểm kỳ cho một lần chấm từ Kho (hàm thuần, test trực tiếp)."""
    gap_ok = (
        last_marked_at is not None
        and now - last_marked_at >= REVIEW_GAP
    )
    if grade == "good":
        if not ever_known:
            return 10  # Thuộc lần đầu (kể cả sau 50-50/chưa thuộc)
        return 6 if gap_ok else 0  # ôn lại đủ khoảng cách
    if grade == "hard":
        if existing_mastery is None or existing_mastery == "unknown":
            return 4  # 50-50 mới
        return 3 if gap_ok else 0  # 50-50 ôn lại
    # again: +1 cố gắng, mỗi từ tối đa 1 lần/ngày
    return 0 if effort_already_today else 1


class RankingRecorder:
    """Ghi ranking_events trong cùng session/transaction với chấm điểm.

    Không tự commit: GradingService commit một lần cho cả tiến độ
    lẫn điểm; rollback thì cả hai cùng mất (server restart giữa
    chừng không để điểm mồ côi).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _exists(self, dedupe_key: str) -> bool:
        row = await self._session.scalar(
            sa.select(RankingEvent.id).where(
                RankingEvent.dedupe_key == dedupe_key
            )
        )
        return row is not None

    def _add(self, **kw) -> None:
        self._session.add(RankingEvent(**kw))

    async def has_grade_event(
        self, user_id: UUID, client_event_id: str
    ) -> bool:
        """Event chấm này đã ghi chưa (retry cùng client_event_id)."""
        cleaned = clean_client_event_id(client_event_id)
        if cleaned is None:
            return False
        return await self._exists(f"grade:{user_id}:{cleaned}")

    async def record_grade(
        self,
        *,
        user_id: UUID,
        word_id: UUID,
        grade: str,
        existing_mastery: str | None,
        ever_known: bool,
        last_marked_at: datetime | None,
        now: datetime,
        client_event_id: str | None = None,
    ) -> int:
        """Ghi sự kiện chấm + bonus ngày/chuỗi/comeback. Trả điểm kỳ.

        client_event_id (offline queue tự sinh UUID): gửi lại cùng id
        thì không ghi trùng, không cộng điểm hai lần.
        """
        day = local_date(now)
        wk, mk = week_key(day), month_key(day)
        client_event_id = clean_client_event_id(client_event_id)
        if client_event_id:
            dedupe = f"grade:{user_id}:{client_event_id}"
            if await self._exists(dedupe):
                return 0
        else:
            dedupe = f"grade:{uuid.uuid4()}"

        effort_today = False
        if grade == "again":
            effort_today = await self._exists(
                f"effort:{user_id}:{word_id}:{day.isoformat()}"
            )
        points = grade_points(
            grade=grade,
            existing_mastery=existing_mastery,
            ever_known=ever_known,
            last_marked_at=last_marked_at,
            now=now,
            effort_already_today=effort_today,
        )
        self._add(
            user_id=user_id,
            word_id=word_id,
            kind=f"grade_{grade}",
            points=points,
            dedupe_key=dedupe,
            local_date=day,
            week_key=wk,
            month_key=mk,
            occurred_at=now,
        )
        if grade == "again" and points:
            self._add(
                user_id=user_id,
                word_id=word_id,
                kind="effort",
                points=0,
                dedupe_key=f"effort:{user_id}:{word_id}:{day.isoformat()}",
                local_date=day,
                week_key=wk,
                month_key=mk,
                occurred_at=now,
            )
        await self._session.flush()
        bonus = await self._bonuses(user_id, day, wk, mk, now)
        return points + bonus

    async def record_rollback(
        self, *, user_id, word_id, points, graded_at,
        rollback_event_id,
    ) -> int:
        """Tru dung diem da cong o ky cua lan cham goc (append-only,
        dedupe theo rollback_event_id; khong tru hai lan)."""
        if not points:
            return 0
        dedupe = f"grade-rollback:{user_id}:{rollback_event_id}"
        if await self._exists(dedupe):
            return 0
        day = local_date(graded_at)
        self._add(
            user_id=user_id, word_id=word_id,
            kind="grade_rollback", points=-abs(int(points)),
            dedupe_key=dedupe, local_date=day,
            week_key=week_key(day), month_key=month_key(day),
            occurred_at=graded_at,
        )
        await self._session.flush()
        return -abs(int(points))

    async def _distinct_words_on(
        self, user_id: UUID, day: date
    ) -> int:
        return int(
            await self._session.scalar(
                sa.select(
                    sa.func.count(
                        sa.func.distinct(RankingEvent.word_id)
                    )
                ).where(
                    RankingEvent.user_id == user_id,
                    RankingEvent.local_date == day,
                    RankingEvent.kind.in_(GRADE_KINDS),
                )
            )
            or 0
        )

    async def _bonuses(
        self, user_id: UUID, day: date, wk: str, mk: str, now: datetime
    ) -> int:
        total = 0
        words_today = await self._distinct_words_on(user_id, day)

        async def bonus(kind: str, points: int, dedupe: str) -> None:
            nonlocal total
            if not await self._exists(dedupe):
                self._add(
                    user_id=user_id,
                    word_id=None,
                    kind=kind,
                    points=points,
                    dedupe_key=dedupe,
                    local_date=day,
                    week_key=wk,
                    month_key=mk,
                    occurred_at=now,
                )
                total += points

        if words_today >= DAILY_GOAL_WORDS:
            await bonus(
                "daily_goal",
                DAILY_GOAL_POINTS,
                f"goal:{user_id}:{day.isoformat()}",
            )
        # Chuỗi ngày học trong tuần hiện tại.
        monday = date.fromisoformat(wk)
        study_days = int(
            await self._session.scalar(
                sa.select(
                    sa.func.count(
                        sa.func.distinct(RankingEvent.local_date)
                    )
                ).where(
                    RankingEvent.user_id == user_id,
                    RankingEvent.week_key == wk,
                    RankingEvent.kind.in_(GRADE_KINDS),
                )
            )
            or 0
        )
        for threshold, pts in STREAK_POINTS.items():
            if study_days >= threshold:
                await bonus(
                    "streak",
                    pts,
                    f"streak:{user_id}:{wk}:{threshold}",
                )
        # Comeback: ngày học gần nhất trước hôm nay cách >= 7 ngày.
        if words_today >= COMEBACK_MIN_WORDS:
            prev_day = await self._session.scalar(
                sa.select(sa.func.max(RankingEvent.local_date)).where(
                    RankingEvent.user_id == user_id,
                    RankingEvent.local_date < day,
                    RankingEvent.kind.in_(GRADE_KINDS),
                )
            )
            if (
                prev_day is not None
                and (day - prev_day).days >= COMEBACK_GAP_DAYS
            ):
                await bonus(
                    "comeback",
                    COMEBACK_POINTS,
                    f"comeback:{user_id}:{day.isoformat()}",
                )
        await self._session.flush()
        return total


async def ensure_league_member(
    session: AsyncSession, user_id: UUID, now: datetime
) -> RankingLeagueMember:
    """Đảm bảo user có league tuần hiện tại; rollover từ tuần trước.

    Top 5 lên, bottom 5 xuống trong nhóm ~20 cùng league; nghỉ trọn
    tuần xuống tối đa 1 bậc, sàn Bạc nếu từng đạt Bạc trở lên.
    """
    wk = week_key(local_date(now))
    member = await session.get(RankingLeagueMember, (user_id, wk))
    if member is not None:
        return member
    prev_wk = week_key(local_date(now) - timedelta(days=7))
    prev = await session.get(RankingLeagueMember, (user_id, prev_wk))
    if prev is None:
        # Người mới hoặc nghỉ dài: tìm league gần nhất từng có.
        last = await session.scalar(
            sa.select(RankingLeagueMember)
            .where(RankingLeagueMember.user_id == user_id)
            .order_by(RankingLeagueMember.week_key.desc())
            .limit(1)
        )
        if last is None:
            league = 0
        else:
            league = max(last.league - 1, 1 if last.league >= 1 else 0)
    else:
        league = await _rollover_league(session, prev, prev_wk)
    group_no = await _next_group(session, wk, league)
    member = RankingLeagueMember(
        user_id=user_id, week_key=wk, league=league, group_no=group_no
    )
    session.add(member)
    try:
        await session.flush()
    except IntegrityError:
        # Race đầu tuần: request song song đã insert member cùng
        # PK (user_id, week_key) trước. Rollback rồi đọc lại dòng
        # người thắng (giữ nguyên league/group_no của họ) thay vì
        # 500; không thấy dòng nào thì ném tiếp lỗi gốc.
        await session.rollback()
        winner = await session.get(RankingLeagueMember, (user_id, wk))
        if winner is None:
            raise
        return winner
    return member


async def _next_group(
    session: AsyncSession, wk: str, league: int
) -> int:
    counts = (
        await session.execute(
            sa.select(
                RankingLeagueMember.group_no,
                sa.func.count().label("n"),
            )
            .where(
                RankingLeagueMember.week_key == wk,
                RankingLeagueMember.league == league,
            )
            .group_by(RankingLeagueMember.group_no)
            .order_by(RankingLeagueMember.group_no)
        )
    ).all()
    for group_no, n in counts:
        if n < LEAGUE_GROUP_SIZE:
            return group_no
    return (counts[-1][0] + 1) if counts else 0


async def _rollover_league(
    session: AsyncSession, prev: RankingLeagueMember, prev_wk: str
) -> int:
    prev_user = await session.get(User, prev.user_id)
    if prev_user is not None and prev_user.ranking_public is False:
        # Đang ẩn: giữ nguyên league, không lên/xuống hạng công khai.
        return prev.league
    rows = (
        await session.execute(
            sa.select(
                RankingLeagueMember.user_id,
                sa.func.coalesce(
                    sa.func.sum(RankingEvent.points), 0
                ).label("points"),
            )
            .outerjoin(
                RankingEvent,
                sa.and_(
                    RankingEvent.user_id
                    == RankingLeagueMember.user_id,
                    RankingEvent.week_key == prev_wk,
                ),
            )
            .join(User, User.id == RankingLeagueMember.user_id)
            .where(
                RankingLeagueMember.week_key == prev_wk,
                RankingLeagueMember.league == prev.league,
                RankingLeagueMember.group_no == prev.group_no,
                # Người đang ẩn không chiếm suất lên/xuống của
                # người khác trong nhóm league công khai.
                User.ranking_public.is_not(False),
            )
            .group_by(RankingLeagueMember.user_id)
            .order_by(sa.desc("points"))
        )
    ).all()
    ids = [r[0] for r in rows]
    if prev.user_id not in ids or len(ids) <= LEAGUE_MOVE:
        return prev.league
    rank = ids.index(prev.user_id) + 1
    if rank <= LEAGUE_MOVE:
        return min(prev.league + 1, len(LEAGUES) - 1)
    if rank > len(ids) - LEAGUE_MOVE:
        floor = 1 if prev.league >= 1 else 0
        return max(prev.league - 1, floor)
    return prev.league


def _public_user_filter():
    """Ẩn tài khoản QA/kiểm thử khỏi bảng công khai (cache dùng chung)."""
    return sa.and_(
        # Ẩn xếp hạng (14/12): chỉ False mới ẩn; NULL chưa chốt
        # mặc định giữ hành vi công khai hiện hành.
        User.ranking_public.is_not(False),
        ~User.username.like("qa_%"),
        ~User.username.like("kiemthu%"),
        ~User.username.like("testuser%"),
        ~User.email.like("%@marubatsu.local"),
    )


async def _period_rows(session, *, period, day, me_id=None):
    """Dòng xếp hạng tuần/tháng đã sắp + đồng hạng 1,2,2,4.

    me_id=None: bảng công khai (vào cache). me_id có giá trị: chỉ
    dòng của chính user đó (kể cả tài khoản QA bị ẩn khỏi bảng),
    không vào cache công khai.
    """
    if period == "month":
        cond = RankingEvent.month_key == month_key(day)
    else:
        cond = RankingEvent.week_key == week_key(day)
    points = sa.func.coalesce(sa.func.sum(RankingEvent.points), 0)
    study_days = sa.func.count(
        sa.func.distinct(RankingEvent.local_date)
    )
    reached_at = sa.func.max(RankingEvent.occurred_at)
    stmt = (
        sa.select(
            User.id,
            User.username,
            User.name,
            User.avatar_url,
            User.ranking_public,
            points.label("points"),
            study_days.label("study_days"),
            reached_at.label("reached_at"),
        )
        .outerjoin(
            RankingEvent,
            sa.and_(RankingEvent.user_id == User.id, cond),
        )
        .where(
            User.is_deleted.is_(False),
            User.is_activated.is_not(False),
            User.id == me_id if me_id is not None
            else _public_user_filter(),
        )
        .group_by(
            User.id, User.username, User.name, User.avatar_url,
            User.ranking_public,
        )
        .order_by(
            points.desc(),
            study_days.desc(),
            reached_at.asc().nulls_last(),
            User.username.asc(),
        )
    )
    rows = (await session.execute(stmt)).all()
    result, prev_key, rank = [], None, 0
    for idx, row in enumerate(rows):
        key = (int(row.points or 0), int(row.study_days or 0))
        if key != prev_key:
            rank = idx + 1  # đồng hạng 1,2,2,4
            prev_key = key
        result.append({
            "rank": rank,
            "user_id": row.id,
            "username": row.username,
            "name": row.name,
            "avatar_url": row.avatar_url,
            "ranking_public": row.ranking_public,
            "points": key[0],
            "study_days": key[1],
            "is_me": False,
        })
    return result


async def period_ranking(
    session: AsyncSession,
    *,
    period: str,
    me_id: UUID | None,
    limit: int = 100,
    now: datetime | None = None,
) -> dict:
    """Bảng tuần/tháng từ ranking_events; trọn đời giữ words/times cũ.

    Entries công khai lấy từ cache sự kiện (TTL 20s, invalidate
    ngay khi chấm điểm commit) nên chuyển tab qua lại không query
    DB lặp. me/me_extra riêng user luôn tính tươi, không vào cache
    công khai.
    """
    now = now or datetime.now(timezone.utc)
    day = local_date(now)
    period = "month" if period == "month" else "week"
    period_key = month_key(day) if period == "month" else week_key(day)
    rows = await RANKING_CACHE.get_or_load(
        f"{period}:{period_key}",
        lambda: _period_rows(session, period=period, day=day),
    )
    entries = []
    me = None
    for idx, row in enumerate(rows):
        entry = dict(row)
        entry["is_me"] = me_id is not None and row["user_id"] == me_id
        if entry["is_me"]:
            me = entry
        if idx < limit:
            entries.append(entry)
    if me_id is not None and me is None:
        # Tài khoản QA/kiểm thử (ẩn khỏi bảng) hoặc ngoài dữ liệu
        # công khai: tính dòng của chính mình tươi, hạng so với
        # bảng công khai (đồng hạng theo points/study_days).
        own = await _period_rows(
            session, period=period, day=day, me_id=me_id
        )
        if own:
            me = dict(own[0])
            me["is_me"] = True
            greater = sum(
                1 for r in rows
                if (r["points"], r["study_days"])
                > (me["points"], me["study_days"])
            )
            me["rank"] = greater + 1
    result = {
        "period": period,
        "entries": entries,
        "me": me,
        "me_hidden": bool(me and me.get("ranking_public") is False),
    }
    if me_id is not None:
        member = await ensure_league_member(session, me_id, now)
        # Audit đợt 5: đọc xếp hạng không commit DB mỗi request;
        # chỉ commit khi ensure vừa tạo league member mới.
        if getattr(session, "new", None) or getattr(
            session, "dirty", None
        ):
            await session.commit()
        words_today = int(
            await session.scalar(
                sa.select(
                    sa.func.count(
                        sa.func.distinct(RankingEvent.word_id)
                    )
                ).where(
                    RankingEvent.user_id == me_id,
                    RankingEvent.local_date == day,
                    RankingEvent.kind.in_(GRADE_KINDS),
                )
            )
            or 0
        )
        my_points = me["points"] if me else 0
        # Toàn bảng công khai, không chỉ entries đã cắt limit.
        above = [
            r["points"] for r in rows if r["points"] > my_points
        ]
        result["me_extra"] = {
            "league": member.league,
            "league_name": LEAGUES[member.league],
            "goal_done": words_today,
            "goal_target": DAILY_GOAL_WORDS,
            "goal_points": DAILY_GOAL_POINTS,
            "points_to_next_rank": (
                min(above) - my_points + 1 if above else 0
            ),
            "ranking_public": (
                me.get("ranking_public") if me else None
            ),
        }
    return result
