"""Backfill âm Hán-Việt thiếu + nghĩa Hán-Việt riêng cho bảng kanji.

Chủ tịch duyệt 13/12/2026. Nguồn:
- scripts/data/kanji-hanviet-bo-sung.json: 229 âm thiếu, Thiều Chửu
  (CC0) trực tiếp/qua phồn thể, 6 quốc tự âm quy ước ghi rõ nguồn.
- scripts/data/kanji-han-viet-meaning.json: nghĩa Hán-Việt riêng
  trích Thiều Chửu (CC0).

Chỉ cập nhật ô đang NULL/rỗng (han_viet) và han_viet_meaning theo
nguồn; không ghi đè giá trị đã có khác nguồn (báo conflict), không
xóa dữ liệu. Idempotent. Mặc định dry-run; --apply mới ghi DB.
Đóng dấu edited_at khi có thay đổi để version nhóm kanji nhích.

Chạy: .venv/bin/python scripts/backfill_kanji_han_viet.py [--apply]
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.audit_context import set_audit_context  # noqa: E402
from app.models import Kanji

BO_SUNG_PATH = REPO / "scripts" / "data" / "kanji-hanviet-bo-sung.json"
MEANING_PATH = REPO / "scripts" / "data" / "kanji-han-viet-meaning.json"


def load_sources() -> tuple[dict[str, str], dict[str, str]]:
    bo_sung = {
        k: v["han_viet"]
        for k, v in json.loads(BO_SUNG_PATH.read_text(encoding="utf-8")).items()
        if not k.startswith("_")
    }
    meaning = {
        k: v["han_viet_meaning"]
        for k, v in json.loads(MEANING_PATH.read_text(encoding="utf-8")).items()
        if not k.startswith("_")
    }
    return bo_sung, meaning


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="ghi DB thật (mặc định dry-run)")
    args = parser.parse_args()
    bo_sung, meaning = load_sources()
    print(f"Nguồn bổ sung âm: {len(bo_sung)} chữ; nghĩa Hán-Việt: {len(meaning)} chữ")
    print("Chế độ:", "APPLY" if args.apply else "DRY-RUN")

    engine = create_async_engine(
        settings.database_url, connect_args=settings.database_connect_args
    )
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    stats = Counter()
    async with session_factory() as s:
        # Audit V32: ghi source script vào db_audit_log.
        await set_audit_context(s, source='script:backfill_kanji_han_viet')
        rows = (await s.execute(select(Kanji))).scalars().all()
        for row in rows:
            changed = False
            hv = bo_sung.get(row.character)
            if hv:
                if not row.han_viet:
                    row.han_viet = hv
                    stats["han_viet_added"] += 1
                    changed = True
                elif row.han_viet != hv:
                    stats["han_viet_conflict"] += 1
                    print(f"  CONFLICT {row.character}: DB={row.han_viet} nguồn={hv}")
                else:
                    stats["han_viet_skipped"] += 1
            hvm = meaning.get(row.character)
            if hvm:
                if not row.han_viet_meaning:
                    row.han_viet_meaning = hvm
                    stats["meaning_added"] += 1
                    changed = True
                elif row.han_viet_meaning != hvm:
                    stats["meaning_conflict"] += 1
                else:
                    stats["meaning_skipped"] += 1
            if changed:
                row.edited_at = datetime.now(timezone.utc)
        if args.apply:
            await s.commit()
        else:
            await s.rollback()
    await engine.dispose()
    print("Xong:", dict(stats))


if __name__ == "__main__":
    asyncio.run(main())
