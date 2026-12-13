"""Seed nét kanji còn thiếu từ KanjiVG — nối dữ liệu viết.

Nguồn duy nhất: KanjiVG (https://kanjivg.tagaini.net) © Ulrich
Apel, giấy phép Creative Commons Attribution-Share Alike 3.0
(https://creativecommons.org/licenses/by-sa/3.0/). Ghi công đã có
ở footer trang web + README. KHÔNG chép dữ liệu nét từ nguồn
không rõ giấy phép.

Việc script làm (idempotent):
1. Tìm kanji xuất hiện trong từ Kho (words.written_form) mà
   written_characters chưa có dòng hoặc stroke_data thiếu nét
   (p/m rỗng).
2. Tải SVG KanjiVG theo mã Unicode của chữ, lấy các path nét theo
   đúng thứ tự vẽ, sinh stroke_data {"p": [path...], "m": [điểm
   giữa mẫu...]} cùng định dạng dữ liệu hiện có (hệ 109x109 của
   KanjiVG, m nhân tỉ lệ 1000/109).
3. Upsert written_characters (character_type='kanji', đóng dấu
   edited_at) và nối word_characters cho mọi từ chứa chữ đó theo
   đúng vị trí, để trang Học viết được ngay.
4. Chữ KanjiVG không có thì báo cáo, để nguyên — không bịa nét,
   không lấy nguồn khác.

Chạy:  python scripts/seed_kanji_strokes_kanjivg.py [--dry-run]
DB lấy từ settings.database_url (.env / DATABASE_URL).
"""

from __future__ import annotations

import argparse
import asyncio
import math
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

# Ghim phiên bản nguồn để seed tái lập được: KanjiVG release
# r20260714 (phát hành 2026-07-14), kiểm 2026-12-11. Master tại
# thời điểm kiểm: 9b39713b8901dbd8ac7fc69d27935168e3e44553
# (2026-11-28). Đổi phiên bản phải ghi lại vào checkpoint.
KANJIVG_VERSION = "r20260714"
KANJIVG_URL = (
    "https://raw.githubusercontent.com/KanjiVG/kanjivg/"
    + KANJIVG_VERSION
    + "/kanji/{codepoint:05x}.svg"
)
SAMPLES_PER_STROKE = 12
SCALE = 1000.0 / 109.0

_TOKEN_RE = re.compile(
    r"[MmLlCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?"
)


def _cubic(p0, p1, p2, p3, t):
    mt = 1 - t
    return (
        mt**3 * p0[0]
        + 3 * mt**2 * t * p1[0]
        + 3 * mt * t**2 * p2[0]
        + t**3 * p3[0],
        mt**3 * p0[1]
        + 3 * mt**2 * t * p1[1]
        + 3 * mt * t**2 * p2[1]
        + t**3 * p3[1],
    )


def sample_path(d: str, samples: int = SAMPLES_PER_STROKE) -> list[int]:
    """Lấy điểm mẫu dọc path SVG (M/L/C/c/S/s/Q/q) cho median m."""
    tokens = _TOKEN_RE.findall(d)
    points: list[tuple[float, float]] = []
    i = 0
    cmd = ""
    cur = (0.0, 0.0)
    start = cur
    prev_ctrl = None

    def nums(n):
        nonlocal i
        vals = [float(tokens[i + k]) for k in range(n)]
        i += n
        return vals

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                cur = start
                points.append(cur)
                continue
        rel = cmd.islower()
        upper = cmd.upper()
        if upper == "M":
            x, y = nums(2)
            cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
            start = cur
            points.append(cur)
            cmd = "l" if rel else "L"
            prev_ctrl = None
        elif upper == "L":
            x, y = nums(2)
            nxt = (cur[0] + x, cur[1] + y) if rel else (x, y)
            for step in range(1, 9):
                t = step / 8
                points.append(
                    (
                        cur[0] + (nxt[0] - cur[0]) * t,
                        cur[1] + (nxt[1] - cur[1]) * t,
                    )
                )
            cur = nxt
            prev_ctrl = None
        elif upper in ("C", "S"):
            if upper == "C":
                x1, y1, x2, y2, x, y = nums(6)
                p1 = (cur[0] + x1, cur[1] + y1) if rel else (x1, y1)
            else:
                x2, y2, x, y = nums(4)
                p1 = (
                    (2 * cur[0] - prev_ctrl[0], 2 * cur[1] - prev_ctrl[1])
                    if prev_ctrl
                    else cur
                )
            p2 = (cur[0] + x2, cur[1] + y2) if rel else (x2, y2)
            p3 = (cur[0] + x, cur[1] + y) if rel else (x, y)
            for step in range(1, 17):
                points.append(_cubic(cur, p1, p2, p3, step / 16))
            prev_ctrl = p2
            cur = p3
        elif upper in ("Q", "T"):
            if upper == "Q":
                x1, y1, x, y = nums(4)
                ctrl = (cur[0] + x1, cur[1] + y1) if rel else (x1, y1)
            else:
                x, y = nums(2)
                ctrl = (
                    (2 * cur[0] - prev_ctrl[0], 2 * cur[1] - prev_ctrl[1])
                    if prev_ctrl
                    else cur
                )
            nxt = (cur[0] + x, cur[1] + y) if rel else (x, y)
            for step in range(1, 17):
                t = step / 16
                mt = 1 - t
                points.append(
                    (
                        mt**2 * cur[0]
                        + 2 * mt * t * ctrl[0]
                        + t**2 * nxt[0],
                        mt**2 * cur[1]
                        + 2 * mt * t * ctrl[1]
                        + t**2 * nxt[1],
                    )
                )
            prev_ctrl = ctrl
            cur = nxt
        else:
            break
    if not points:
        return []
    # Chọn đều samples điểm theo độ dài cung.
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(
            lengths[-1] + math.hypot(b[0] - a[0], b[1] - a[1])
        )
    total = lengths[-1] or 1.0
    chosen = []
    for k in range(samples):
        target = total * k / max(samples - 1, 1)
        idx = min(
            range(len(lengths)), key=lambda j: abs(lengths[j] - target)
        )
        chosen.append(points[idx])
    flat: list[int] = []
    for x, y in chosen:
        flat.extend([round(x * SCALE), round(y * SCALE)])
    return flat


def stroke_data_from_svg(svg_text: str) -> dict:
    """SVG KanjiVG -> {"p": [path...], "m": [median...]} thứ tự vẽ."""
    root = ET.fromstring(svg_text)
    paths = []
    for el in root.iter():
        if el.tag.endswith("path") and el.get("d"):
            # Bỏ path số thứ tự nét (id chứa StrokeNumbers) nếu có.
            if "StrokeNumbers" in (el.get("id") or ""):
                continue
            paths.append(el.get("d"))
    return {"p": paths, "m": [sample_path(d) for d in paths]}


def fetch_kanjivg(character: str) -> dict | None:
    url = KANJIVG_URL.format(codepoint=ord(character))
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            svg = resp.read().decode("utf-8")
    except Exception:
        return None
    data = stroke_data_from_svg(svg)
    return data if data["p"] else None


def _has_strokes(stroke_data) -> bool:
    return bool(
        isinstance(stroke_data, dict)
        and stroke_data.get("p")
        and stroke_data.get("m")
    )


async def main(dry_run: bool) -> int:
    from sqlalchemy import select

    from app.db import AsyncSessionLocal
    from app.audit_context import set_audit_context  # noqa: E402
    from app.models import Word, WordCharacter, WrittenCharacter

    async with AsyncSessionLocal() as session:
        # Audit V32: ghi source script vào db_audit_log.
        await set_audit_context(session, source='script:seed_kanji_strokes_kanjivg')
        words = (
            await session.execute(
                select(Word).where(Word.is_deleted.is_(False))
            )
        ).scalars().all()
        chars = {
            row.character: row
            for row in (
                await session.execute(select(WrittenCharacter))
            ).scalars().all()
        }
        used: dict[str, list[tuple]] = {}
        for word in words:
            for pos, ch in enumerate(word.written_form or ""):
                if "\u4e00" <= ch <= "\u9fff":
                    used.setdefault(ch, []).append((word.id, pos))
        missing = [
            ch
            for ch in sorted(used)
            if ch not in chars or not _has_strokes(chars[ch].stroke_data)
        ]
        print(f"kanji dùng trong từ: {len(used)}, thiếu nét: "
              f"{len(missing)} {''.join(missing)}")
        if dry_run or not missing:
            return 0
        now = datetime.now(timezone.utc)
        filled, not_found = [], []
        for ch in missing:
            data = fetch_kanjivg(ch)
            if data is None:
                not_found.append(ch)
                continue
            row = chars.get(ch)
            if row is None:
                row = WrittenCharacter(
                    character=ch,
                    character_type="kanji",
                    stroke_data=data,
                    edited_at=now,
                )
                session.add(row)
                await session.flush()
                chars[ch] = row
            else:
                row.stroke_data = data
                row.edited_at = now
            # Nối viết: word_characters theo đúng vị trí trong từ.
            existing = {
                (link.word_id, link.position_in_word)
                for link in (
                    await session.execute(
                        select(WordCharacter).where(
                            WordCharacter.character_id == row.id
                        )
                    )
                ).scalars().all()
            }
            for word_id, pos in used[ch]:
                if (word_id, pos) not in existing:
                    session.add(
                        WordCharacter(
                            word_id=word_id,
                            character_id=row.id,
                            position_in_word=pos,
                        )
                    )
            filled.append(ch)
        await session.commit()
        print(f"đã seed nét KanjiVG: {len(filled)} {''.join(filled)}")
        if not_found:
            print(
                "KanjiVG không có, để nguyên không bịa: "
                + "".join(not_found)
            )
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.dry_run)))
