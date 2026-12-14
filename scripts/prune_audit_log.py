"""Prune audit theo nhóm thời hạn lưu (90/365/730 ngày).

Mặc định DRY-RUN: chỉ đếm số dòng nhật ký quá hạn từng nhóm,
không xóa gì. Xóa thật cần cả hai: ``--apply`` và biến môi
trường ``MARUBATSU_AUDIT_PRUNE_CONFIRM=PRUNE-AUDIT`` — chốt chặn
xóa nhầm production khi lịch/phạm vi prune chưa được xác nhận.

Chỉ xóa dòng db_audit_log/admin_audit_log quá hạn, không đụng
dữ liệu nghiệp vụ. Legal hold khi điều tra/sự cố:
``--exclude-table <bảng>`` (lặp lại được) hoặc không chạy.
Trước khi apply trên production: sao lưu Supabase tươi + phạm vi
được Thư ký/Chủ tịch xác nhận (packet audit-retention-prune).
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.audit_retention import prune_audit  # noqa: E402
from app.db import AsyncSessionLocal  # noqa: E402

CONFIRM_ENV = "MARUBATSU_AUDIT_PRUNE_CONFIRM"
CONFIRM_VALUE = "PRUNE-AUDIT"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true",
        help="xóa thật (mặc định dry-run chỉ đếm)")
    parser.add_argument(
        "--exclude-table", action="append", default=[],
        metavar="TABLE",
        help="legal hold: giữ nguyên audit của bảng này (lặp được)")
    parser.add_argument(
        "--batch-size", type=int, default=10_000,
        help="số dòng xóa mỗi lô (1..100000)")
    return parser.parse_args(argv)


async def main(argv=None) -> int:
    args = parse_args(argv)
    if args.apply and os.environ.get(CONFIRM_ENV) != CONFIRM_VALUE:
        print(
            f"Từ chối --apply: cần {CONFIRM_ENV}={CONFIRM_VALUE} "
            "sau khi phạm vi/lịch prune được xác nhận.",
            file=sys.stderr)
        return 2
    async with AsyncSessionLocal() as session:
        result = await prune_audit(
            session,
            dry_run=not args.apply,
            exclude_tables=tuple(args.exclude_table),
            batch_size=args.batch_size,
        )
        if args.apply:
            await session.commit()
        else:
            await session.rollback()
    print(json.dumps(
        {"dry_run": not args.apply, "groups": result},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
