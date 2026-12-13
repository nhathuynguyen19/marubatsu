"""Seed Kiến thức nền 15 nhóm A1–A2 (V27), idempotent theo slug.

Mặc định chỉ thêm mục thiếu theo slug, không ghi đè sửa tay của
Admin; `--force` mới cập nhật mục đã có theo dữ liệu seed. Đồng thời
backfill group_name=topic cho dòng cũ chưa có nhóm (tương thích V26).
Chạy production chỉ sau sao lưu tươi + phạm vi deploy được duyệt.
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.db import AsyncSessionLocal  # noqa: E402
from app.audit_context import set_audit_context  # noqa: E402
from app.models import GrammarFoundation  # noqa: E402
from scripts.foundations_seed_data import FOUNDATION_SEED  # noqa: E402


async def seed(session, *, force: bool = False) -> dict:
    rows = (
        await session.execute(select(GrammarFoundation))
    ).scalars().all()
    by_slug = {r.slug: r for r in rows if getattr(r, "slug", None)}
    added = updated = skipped = group_filled = 0
    now = datetime.now(timezone.utc)
    for item in FOUNDATION_SEED:
        row = by_slug.get(item["slug"])
        if row is None:
            session.add(
                GrammarFoundation(
                    id=uuid4(),
                    is_deleted=False,
                    is_public=True,
                    edited_at=now,
                    **item,
                )
            )
            added += 1
        elif force:
            for key, value in item.items():
                setattr(row, key, value)
            row.edited_at = now
            updated += 1
        else:
            skipped += 1
    for row in rows:
        if not row.group_name:
            row.group_name = row.topic
            group_filled += 1
    await session.commit()
    return {
        "added": added,
        "updated": updated,
        "skipped": skipped,
        "group_filled": group_filled,
        "total_seed": len(FOUNDATION_SEED),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    async with AsyncSessionLocal() as session:
        # Audit V32: ghi source script vào db_audit_log.
        await set_audit_context(session, source='script:seed_foundations')
        result = await seed(session, force=args.force)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
