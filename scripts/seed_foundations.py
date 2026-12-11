"""Seed Kiến thức nền: group_name mặc định theo topic, idempotent."""

import asyncio

from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import GrammarFoundation


async def main() -> None:
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(select(GrammarFoundation))
        ).scalars().all()
        changed = 0
        for row in rows:
            if not row.group_name:
                row.group_name = row.topic
                changed += 1
        await session.commit()
        print(f"foundations={len(rows)} group_filled={changed}")


if __name__ == "__main__":
    asyncio.run(main())
