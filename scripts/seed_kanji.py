"""Seed dữ liệu kanji vào DB — 837 chữ kanji (on/kun + nghĩa từ kanjidic2).

Ngày: 2026-12-10. Anh duyệt gỡ lệnh "DATA KHOAN SEED" riêng cho phần
kanji (23:22 10/12): dùng kanjidic2 để seed on/kun + nghĩa cho 837 chữ;
Hán-Việt dùng nguồn đã có trong repo, không tự bịa.

Nguồn:
- kanjidic2 (XML công khai, tải từ http://www.edrdg.org/kanjidic/kanjidic2.xml.gz
  — ~1,5 MB nén, 13.108 chữ): on/kun. Kanji có
  nghĩa tiếng Anh vì kanjidic2 không có nghĩa tiếng Việt; nghĩa tiếng
  Việt trong 14 chữ mẫu ở tab Kanji không phải nguồn mở rộng được.
- Nghĩa TIẾNG VIỆT: scripts/data/kanji-meaning-vi.json — 837 chữ,
  nguồn chính CVDICT qua OpenCidian (CC BY-SA 4.0), lấp chỗ thiếu
  bằng tra chữ phồn thể tương ứng + Kanjikey (CC BY-SA 4.0) +
  Thiều Chửu (CC0, chỉ chữ 檎) + ghi tay chữ 醤. Anh chốt phương
  án B ngày 11/12/2026: cột `meaning` lưu nghĩa tiếng Việt.
  Nghĩa tiếng Anh đã lưu riêng ở scripts/data/kanji-meaning-en.json
  (không mất). Mazii KHÔNG dùng (ToS §17 cấm scrape).
- Hán-Việt: scripts/data/kanji-hanviet.json — 608 chữ (14 chữ mẫu +
  594 chữ Unihan kVietnamese, Chủ tịch chốt 11/12/2026). 229 chữ còn
  lại để han_viet = NULL, KHÔNG bịa.
- stroke_data (V18): lấy từ written_characters.stroke_data trong
  cùng DB. Nguồn gốc nét KANJI: KanjiVG, giấy phép CC BY-SA 3.0
  (© Ulrich Apel và cộng tác viên, https://github.com/KanjiVG/kanjivg,
  giấy phép https://creativecommons.org/licenses/by-sa/3.0/).
  Lấy các file SVG riêng từng chữ ngày 2026-12-04, chuyển thể thành
  {p: path SVG theo thứ tự nét, m: median} (định dạng marugoto-strokes
  v1 trong strokes.json). Phần dữ liệu nét kanji đã chuyển thể chịu
  điều kiện ghi công + chia sẻ tương tự CC BY-SA 3.0 (Chủ tịch quyết
  11/12/2026); ghi công ở footer/README do Thiết kế/Code UI phụ trách.
  Nét KANA là đội tự vẽ, quyền riêng của dự án, không nằm trong
  bảng kanji và không theo CC BY-SA — ghi tách ở seed_vocab_temp.py.

Bảng nạp: kanji (character unique). Danh sách 837 chữ lấy từ DB
(written_characters WHERE character_type='kanji') — DB là nguồn đúng
cho "837 chữ nào cần seed", không hard-code danh sách chữ trong script.

Quy tắc:
- on_reading: các on nối bằng " · " (khớp định dạng mẫu ở tab Kanji).
  Chữ nào kanjidic2 không có on (vd 込 — kun-only) thì để NULL.
- kun_reading: kanjidic2 dùng "-" đầu/cuối đánh dấu đọc ghép (vd "-び",
  "なま-") và "." đánh dấu ranh giới okurigana (vd "まな.ぶ") — làm sạch:
  bỏ "-" đầu/cuối, chỉ giữ phần trước ".". Nối bằng " · ". Chữ nào
  không có kun (91 chữ on-only, vd 議, 駅) thì để NULL.
- meaning: nghĩa TIẾNG VIỆT từ scripts/data/kanji-meaning-vi.json
  (đã kiểm chứng: dài nhất 84 ký tự, vừa cột String(100)).
  Chữ nào thiếu trong JSON tiếng Việt thì dùng tạm nghĩa tiếng Anh
  từ kanjidic2 (cảnh báo) — không để trống.
- han_viet: chỉ từ file JSON nguồn; không có thì NULL.
- Idempotent: chạy lại không nhân đôi — upsert theo `character`
  (đã có thì cập nhật on/kun/meaning/han_viet, chưa có thì insert).
- edited_at: đóng dấu `datetime.now(timezone.utc)` cả khi insert lẫn
  update — version nhóm kanji tính bằng MAX(edited_at) (V11), để NULL
  thì version rơi về epoch, client không nhận biết được kanji đổi.

Chạy:  cd ~/workspace/marubatsu-clone && .venv/bin/python scripts/seed_kanji.py [--kanjidic2 /tmp/kanjidic2.xml.gz]
DB lấy từ settings.database_url (.env / biến môi trường DATABASE_URL).
"""

import argparse
import gzip
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.audit_context import set_audit_context  # noqa: E402
from app.models import Kanji, WrittenCharacter

KANJIDIC2_URL = "http://www.edrdg.org/kanjidic/kanjidic2.xml.gz"
HANVIET_PATH = REPO / "scripts" / "data" / "kanji-hanviet.json"
HANVIET_BO_SUNG_PATH = REPO / "scripts" / "data" / "kanji-hanviet-bo-sung.json"
HAN_VIET_MEANING_PATH = REPO / "scripts" / "data" / "kanji-han-viet-meaning.json"
MEANING_VI_PATH = REPO / "scripts" / "data" / "kanji-meaning-vi.json"
DEFAULT_KANJIDIC2 = Path("/tmp/kanjidic2.xml.gz")

MAX_LEN = 100  # độ dài cột on/kun/meaning/han_viet (String(100))


def clean_kun(reading: str) -> str:
    """Làm sạch 1 kun từ kanjidic2: bỏ '-' đầu/cuối, giữ phần trước '.'."""
    r = reading.strip().strip("-")
    if "." in r:
        r = r.split(".")[0]
    return r.strip().strip("-")


def join_limited(parts: list[str], sep: str, limit: int = MAX_LEN) -> str:
    """Nối các phần bằng sep, cắt ở ranh giới sep để vừa limit."""
    out = ""
    for p in parts:
        cand = p if not out else out + sep + p
        if len(cand) <= limit:
            out = cand
        else:
            break
    return out


def parse_kanjidic2(path: Path) -> dict[str, dict]:
    """Parse kanjidic2 → {ký tự: {on, kun, meanings}} (chỉ các trường cần)."""
    tree = ET.parse(gzip.open(path, "rb"))
    result: dict[str, dict] = {}
    for ch in tree.getroot().findall("character"):
        literal = ch.findtext("literal")
        if not literal:
            continue
        on, kun, meanings = [], [], []
        rm = ch.find("reading_meaning")
        if rm is not None:
            for group in rm.findall("rmgroup"):
                for r in group.findall("reading"):
                    if r.get("r_type") == "ja_on" and r.text:
                        on.append(r.text.strip())
                    elif r.get("r_type") == "ja_kun" and r.text:
                        kun.append(r.text.strip())
                for m in group.findall("meaning"):
                    # Không có m_lang = tiếng Anh (mặc định của kanjidic2).
                    if m.get("m_lang") is None and m.text:
                        meanings.append(m.text.strip())
        result[literal] = {"on": on, "kun": kun, "meanings": meanings}
    return result


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kanjidic2",
        type=Path,
        default=DEFAULT_KANJIDIC2,
        help=f"đường dẫn tới kanjidic2.xml.gz (tải từ {KANJIDIC2_URL})",
    )
    args = parser.parse_args()

    if not args.kanjidic2.exists():
        print(f"KHÔNG TÌM THẤY kanjidic2: {args.kanjidic2}")
        print(f"Tải từ: {KANJIDIC2_URL}")
        print("  curl -L -o /tmp/kanjidic2.xml.gz " + KANJIDIC2_URL)
        sys.exit(1)
    hanviet_raw = json.loads(HANVIET_PATH.read_text(encoding="utf-8"))
    hanviet = {k: v for k, v in hanviet_raw.items() if not k.startswith("_")}
    # Bổ sung 229 âm thiếu (Chủ tịch duyệt 13/12/2026, Thiều Chửu CC0
    # + quốc tự âm quy ước ghi rõ nguồn từng chữ).
    bo_sung_raw = json.loads(HANVIET_BO_SUNG_PATH.read_text(encoding="utf-8"))
    for k, v in bo_sung_raw.items():
        if not k.startswith("_"):
            hanviet.setdefault(k, v["han_viet"])
    hv_meaning_raw = json.loads(
        HAN_VIET_MEANING_PATH.read_text(encoding="utf-8")
    )
    hv_meaning = {
        k: v["han_viet_meaning"]
        for k, v in hv_meaning_raw.items()
        if not k.startswith("_")
    }
    print(f"Hán-Việt từ nguồn {HANVIET_PATH.name}: {len(hanviet)} chữ")
    print(f"Nghĩa Hán-Việt riêng: {len(hv_meaning)} chữ")
    meaning_vi_raw = json.loads(MEANING_VI_PATH.read_text(encoding="utf-8"))
    meaning_vi = {k: v for k, v in meaning_vi_raw.items() if not k.startswith("_")}
    print(f"Nghĩa tiếng Việt từ nguồn {MEANING_VI_PATH.name}: {len(meaning_vi)} chữ")

    kmap = parse_kanjidic2(args.kanjidic2)
    print(f"kanjidic2: {len(kmap)} chữ")
    print("Nguồn nét kanji: KanjiVG CC BY-SA 3.0 (© Ulrich Apel và "
          "cộng tác viên, github.com/KanjiVG/kanjivg, lấy 2026-12-04, "
          "chuyển thể thành stroke_data {p, m}); nét kana tự vẽ, "
          "quyền riêng của dự án, ghi tách.")

    engine = create_async_engine(
        settings.database_url, connect_args={"statement_cache_size": 0}
    )
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    stats = Counter()

    async with session_factory() as s:
        # Audit V32: ghi source script vào db_audit_log.
        await set_audit_context(s, source='script:seed_kanji')
        target_rows = (
            await s.execute(
                select(
                    WrittenCharacter.character,
                    WrittenCharacter.stroke_data,
                ).where(WrittenCharacter.character_type == "kanji")
            )
        ).all()
        targets = [row.character for row in target_rows]
        stroke_by_char = {row.character: row.stroke_data for row in target_rows}
        print(f"Mục tiêu từ written_characters (kanji): {len(targets)} chữ")
        existing = {
            row.character: row
            for row in (await s.execute(select(Kanji))).scalars().all()
        }

        for char in sorted(set(targets)):
            data = kmap.get(char)
            if data is None:
                stats["thieu_kanjidic2"] += 1
                print(f"  CẢNH BÁO: {char} không có trong kanjidic2 — bỏ qua")
                continue
            on = join_limited(data["on"], " · ") or None
            kun_parts = []
            for r in data["kun"]:
                c = clean_kun(r)
                if c and c not in kun_parts:
                    kun_parts.append(c)
            kun = join_limited(kun_parts, " · ") or None
            # Nghĩa tiếng Việt là nguồn chính (phương án B, anh chốt 11/12).
            # Thiếu trong JSON tiếng Việt thì dùng tạm nghĩa tiếng Anh
            # từ kanjidic2 (cảnh báo) — không để trống.
            vi = meaning_vi.get(char)
            if vi:
                if len(vi) > MAX_LEN:
                    vi = join_limited(vi.split("; "), "; ")
                    stats["nghia_vi_cat"] += 1
                    print(f"  CẢNH BÁO: {char} nghĩa Việt dài > {MAX_LEN} — đã cắt")
                meaning = vi
            else:
                meaning = join_limited(data["meanings"], "; ") or None
                stats["thieu_nghia_vi"] += 1
                print(f"  CẢNH BÁO: {char} thiếu nghĩa tiếng Việt — dùng tạm nghĩa Anh")
            hv = hanviet.get(char)
            hvm = hv_meaning.get(char)
            # V18: dữ liệu nét từ written_characters (nguồn đúng).
            stroke_data = stroke_by_char.get(char)
            if stroke_data:
                stats["co_net"] += 1
            else:
                stats["thieu_net"] += 1
                print(f"  CẢNH BÁO: {char} thiếu stroke_data — bỏ qua")
                continue

            if on is None:
                stats["khong_on"] += 1
            if kun is None:
                stats["khong_kun"] += 1
            if meaning is None:
                stats["khong_nghia"] += 1
            if hv:
                stats["co_han_viet"] += 1
            else:
                stats["thieu_han_viet"] += 1

            row = existing.get(char)
            if row is None:
                s.add(
                    Kanji(
                        character=char,
                        stroke_data=stroke_data,
                        on_reading=on,
                        kun_reading=kun,
                        meaning=meaning,
                        han_viet=hv,
                        han_viet_meaning=hvm,
                        edited_at=datetime.now(timezone.utc),
                    )
                )
                stats["inserted"] += 1
            else:
                row.stroke_data = stroke_data
                row.on_reading = on
                row.kun_reading = kun
                row.meaning = meaning
                row.han_viet = hv
                row.han_viet_meaning = hvm
                row.edited_at = datetime.now(timezone.utc)
                stats["updated"] += 1
        await s.commit()

    print(f"Xong: inserted={stats['inserted']} updated={stats['updated']} "
          f"thieu_kanjidic2={stats['thieu_kanjidic2']} "
          f"khong_on={stats['khong_on']} khong_kun={stats['khong_kun']} "
          f"khong_nghia={stats['khong_nghia']} "
          f"thieu_nghia_vi={stats['thieu_nghia_vi']} "
          f"nghia_vi_cat={stats['nghia_vi_cat']} "
          f"co_han_viet={stats['co_han_viet']} thieu_han_viet={stats['thieu_han_viet']} "
          f"co_net={stats['co_net']} thieu_net={stats['thieu_net']}")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
