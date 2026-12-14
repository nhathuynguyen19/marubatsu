"""Seed/backfill Ngữ pháp V28 cho toàn bộ điểm hiện có (113 điểm).

Idempotent, không ghi đè sửa tay Admin (trừ --force cho
search_keywords/sort_order):
- backfill grammar_examples từ examples JSONB nếu điểm chưa có ví dụ
  tách bảng (migration đã backfill; seed là đường đối chiếu/bổ sung);
- sort_order theo thứ tự hiện tại trong bài nếu đang 0;
- search_keywords suy từ title/pattern/usage/meaning_vi/formula nếu
  trống;
- source từ url hiện có nếu chưa có source_id (title = host của url,
  ghi rõ là nguồn gốc dữ liệu cào, không bịa);
- meaning_vi/formula/notes: KHÔNG bịa — chỉ báo số điểm còn thiếu để
  Giáo dục rà/bổ sung qua Admin. Điểm nào usage đã là nghĩa tiếng Việt
  thì Admin/Giáo dục chuyển sang meaning_vi khi duyệt nội dung.

Chạy production chỉ sau sao lưu tươi + phạm vi deploy được duyệt.
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.db import AsyncSessionLocal  # noqa: E402
from app.audit_context import set_audit_context  # noqa: E402
from scripts.grammar_examples_seed_data import (  # noqa: E402
    examples_for,
)
from app.models import (  # noqa: E402
    GrammarExample,
    GrammarPoint,
    GrammarSource,
)


def _example_rows(point) -> list[dict]:
    rows = []
    data = point.examples if isinstance(point.examples, list) else []
    for i, ex in enumerate(data):
        if isinstance(ex, str):
            row = {"sentence_jp": ex.strip()}
        elif isinstance(ex, dict):
            row = {
                "sentence_jp": str(
                    ex.get("sentence_jp") or ex.get("japanese")
                    or ex.get("sentence") or ""
                ).strip(),
                "reading": ex.get("reading"),
                "meaning_vi": ex.get("meaning_vi") or ex.get("meaning"),
            }
        else:
            continue
        if row["sentence_jp"]:
            row["sort_order"] = i
            rows.append(row)
    return rows


async def seed(session, *, force: bool = False) -> dict:
    points = (
        await session.execute(
            select(GrammarPoint).order_by(
                GrammarPoint.lesson_id, GrammarPoint.id
            )
        )
    ).scalars().all()
    existing_examples = {
        pid for (pid,) in (
            await session.execute(
                select(GrammarExample.grammar_point_id).distinct()
            )
        ).all()
    }
    sources = {
        s.title: s for s in (
            await session.execute(select(GrammarSource))
        ).scalars().all()
    }
    now = datetime.now(timezone.utc)
    examples_added = keywords_filled = sources_linked = 0
    sort_filled = 0
    per_lesson: dict = {}
    for point in points:
        idx = per_lesson.get(point.lesson_id, 0)
        per_lesson[point.lesson_id] = idx + 1
        if force or not point.sort_order:
            if point.sort_order != idx:
                point.sort_order = idx
                sort_filled += 1
        if point.id not in existing_examples:
            rows = _example_rows(point)
            if not rows:
                seed_examples = examples_for(point.title, point.pattern)
                if seed_examples:
                    point.examples = seed_examples
                    rows = _example_rows(point)
            for row in rows:
                session.add(GrammarExample(
                    id=uuid4(), grammar_point_id=point.id,
                    edited_at=now, **row,
                ))
                examples_added += 1
        keywords = " ".join(str(x) for x in (
            point.title, point.pattern, point.usage,
            point.meaning_vi or "", point.formula or "",
        ) if x).strip()
        if force or not point.search_keywords:
            if point.search_keywords != keywords:
                point.search_keywords = keywords
                keywords_filled += 1
        if point.url and not point.source_id:
            host = urlparse(point.url).netloc or point.url
            title = f"Nguồn gốc dữ liệu ({host})"
            source = sources.get(title)
            if source is None:
                source = GrammarSource(
                    id=uuid4(), title=title, url=point.url,
                    accessed_at=now,
                    note="Suy từ url sẵn có của điểm ngữ pháp.",
                )
                session.add(source)
                await session.flush()
                sources[title] = source
            point.source_id = source.id
            sources_linked += 1
        point.edited_at = now
    await session.commit()
    return {
        "points": len(points),
        "examples_added": examples_added,
        "keywords_filled": keywords_filled,
        "sources_linked": sources_linked,
        "sort_filled": sort_filled,
        "missing_meaning_vi": sum(
            1 for p in points if not p.meaning_vi
        ),
        "missing_formula": sum(1 for p in points if not p.formula),
        "missing_notes": sum(1 for p in points if not p.notes),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    async with AsyncSessionLocal() as session:
        # Audit V32: ghi source script vào db_audit_log.
        await set_audit_context(session, source='script:seed_grammar')
        print(await seed(session, force=args.force))


if __name__ == "__main__":
    asyncio.run(main())
