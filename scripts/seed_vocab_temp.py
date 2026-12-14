"""Seed TẠM dữ liệu từ vựng Kho vào DB — chỉ để thử tính năng viết.

Ngày: 2026-12-10. Nguồn: ~/workspace/marugoto-pages-deploy/data/vocab.json
(Kho từ vựng Marugoto, 3.473 lần xuất hiện) + data/strokes.json (985 ký tự,
định dạng marugoto-strokes v1).

Nguồn dữ liệu nét + giấy phép (Chủ tịch quyết 11/12/2026, ghi tách):
- Nét KANJI (837 chữ): KanjiVG, giấy phép CC BY-SA 3.0
  (© Ulrich Apel và cộng tác viên, https://github.com/KanjiVG/kanjivg,
  giấy phép https://creativecommons.org/licenses/by-sa/3.0/).
  Lấy các file SVG riêng từng chữ ngày 2026-12-04, chuyển thể thành
  stroke_data {p: path SVG theo thứ tự nét, m: median} trong
  strokes.json. Phần dữ liệu nét kanji đã chuyển thể chịu điều kiện
  ghi công + chia sẻ tương tự CC BY-SA 3.0; ghi công ở footer/README
  do Thiết kế/Code UI phụ trách.
- Nét KANA (hiragana/katakana): đội tự dựng từ template dữ liệu
  nhúng + vẽ tay (spec-stroke-data.md §3.1) — quyền riêng của dự án,
  KHÔNG theo CC BY-SA, ghi tách khỏi phần kanji ở trên.

Bảng nạp: courses, lessons, words, word_occurrences, written_characters,
word_characters (bảng nối cần cho chế độ viết — links.py §3.4).

Quy tắc (theo mô hình từ liên kết + luật dedup đã chốt):
- Mỗi cặp (written_form, reading) chỉ có 1 từ chính: giữ bản xuất hiện
  ĐẦU TIÊN (thứ tự file = khóa A1-1→A2-4, số bài tăng dần, Katsudoo trước
  Rikai). 21 cặp trùng trong Kho (31 bản sau) gộp về từ chính đầu tiên;
  bài của bản sau vẫn có 1 word_occurrences trỏ tới từ chính đó.
- Entry {"ref": id} là link: thành word_occurrences trỏ tới từ chính.
  Ref trỏ tới id của bản trùng đã gộp cũng được giải quyết về từ chính
  đã giữ (đã kiểm: cả 1.047 ref đều giải quyết được).
- Mỗi lần xuất hiện trong vocab.json = đúng 1 dòng word_occurrences
  (2.426 từ chính + 1.047 ref = 3.473 dòng).
- written_characters: 982 ký tự, phân loại kanji/hiragana/katakana theo
  dải Unicode (đếm được 837/70/75, khớp docstring của model).
- word_characters: tách từng ký tự của mặt chữ; vị trí nào không có dữ
  liệu nét (chữ số, Latin, dấu câu...) thì bỏ qua, không chặn.

Idempotent: chạy lại lần 2 không nhân đôi — kiểm tra theo khóa tự nhiên
trước khi insert (courses.code, lessons(course_id, name),
words(written_form, reading), occurrences(lesson_id, word_id),
characters(character), word_characters PK). UUID của lessons/courses/
characters/occurrences là uuid5 xác định từ khóa tự nhiên; words dùng
đúng id UUID trong vocab.json để ref giữ nguyên.

Chạy:  cd ~/workspace/marubatsu && .venv/bin/python scripts/seed_vocab_temp.py
DB lấy từ settings.database_url (.env / biến môi trường DATABASE_URL).
"""

import asyncio
import json
import re
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.audit_context import set_audit_context  # noqa: E402
from app.services.origin_lesson import earliest_lesson_id
from app.models import (
    Course,
    Lesson,
    Word,
    WordCharacter,
    WordOccurrence,
    WrittenCharacter,
)

VOCAB_PATH = Path.home() / "workspace" / "marugoto-pages-deploy" / "data" / "vocab.json"
STROKES_PATH = Path.home() / "workspace" / "marugoto-pages-deploy" / "data" / "strokes.json"

NS = uuid.uuid5(uuid.NAMESPACE_URL, "marubatsu-seed-temp")
LESSON_RE = re.compile(r"L(\d+) (Katsudoo|Rikai)")

COURSE_ORDER = ["A1-1", "A1-2", "A2-1", "A2-2", "A2-3", "A2-4"]


def char_type(ch: str) -> str:
    o = ord(ch)
    if 0x3040 <= o <= 0x309F:
        return "hiragana"
    if 0x30A0 <= o <= 0x30FF:
        return "katakana"
    return "kanji"


async def main() -> None:
    vocab = json.loads(VOCAB_PATH.read_text(encoding="utf-8"))
    strokes = json.loads(STROKES_PATH.read_text(encoding="utf-8"))

    engine = create_async_engine(
        settings.database_url, connect_args=settings.database_connect_args
    )
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    stats = Counter()

    async with session_factory() as s:
        # Audit V32: ghi source script vào db_audit_log.
        await set_audit_context(s, source='script:seed_vocab_temp')
        # ---- Pass 1: gộp trùng theo cặp (written_form, reading), giữ bản đầu ----
        kept: dict[tuple[str, str], dict] = {}
        id_to_kept: dict[str, uuid.UUID] = {}
        appearances: list[tuple[str, str, str, str]] = []  # (course, lesson, kind, word_id)
        for course in sorted(vocab["courses"], key=lambda c: COURSE_ORDER.index(c["code"])):
            # Bài gốc = occurrence sớm nhất: duyệt bài theo số bài,
            # Katsudoo trước Rikai, không tin thứ tự file.
            for lesson in sorted(
                course["lessons"],
                key=lambda l: (
                    int(LESSON_RE.fullmatch(l["name"]).group(1)),
                    0 if LESSON_RE.fullmatch(l["name"]).group(2) == "Katsudoo" else 1,
                ),
            ):
                for w in lesson["words"]:
                    if "ref" in w:
                        appearances.append((course["code"], lesson["name"], "ref", w["ref"]))
                        continue
                    key = (w["word"], w["reading"])
                    if key not in kept:
                        kept[key] = w
                        id_to_kept[w["id"]] = uuid.UUID(w["id"])
                        appearances.append((course["code"], lesson["name"], "canon", w["id"]))
                    else:
                        # Bản trùng sau: gộp về từ chính đã giữ.
                        id_to_kept[w["id"]] = uuid.UUID(kept[key]["id"])
                        appearances.append((course["code"], lesson["name"], "dup", w["id"]))
                        stats["dup_collapsed"] += 1
        stats["canonical_words"] = len(kept)

        unresolved = [a for a in appearances if a[3] not in id_to_kept]
        if unresolved:
            print(f"WARN: {len(unresolved)} lần xuất hiện trỏ tới id không có trong Kho, bỏ qua:")
            for a in unresolved[:10]:
                print("  ", a)
        appearances = [a for a in appearances if a[3] in id_to_kept]
        stats["unresolved_refs_skipped"] = len(unresolved)

        # ---- Courses ----
        # Cache-delta V5: đóng dấu edited_at = now() khi insert để
        # version nhóm courses/lessons/occurrences có ý nghĩa sau khi
        # seed lại (dùng một mốc duy nhất cho cả lần seed).
        now = datetime.now(timezone.utc)
        existing_courses = {
            row.code: row for row in (await s.execute(select(Course))).scalars().all()
        }
        course_ids: dict[str, uuid.UUID] = {}
        for course in vocab["courses"]:
            if course["code"] in existing_courses:
                course_ids[course["code"]] = existing_courses[course["code"]].id
                stats["courses_skipped"] += 1
                continue
            cid = uuid.uuid5(NS, f"course:{course['code']}")
            s.add(Course(id=cid, code=course["code"],
                         course_id=course.get("courseId") or None,
                         name=course["name"], edited_at=now))
            course_ids[course["code"]] = cid
            stats["courses_inserted"] += 1

        # ---- Lessons ----
        existing_lessons = {
            (row.course_id, row.name): row
            for row in (await s.execute(select(Lesson))).scalars().all()
        }
        lesson_ids: dict[tuple[str, str], uuid.UUID] = {}
        for course in vocab["courses"]:
            for lesson in course["lessons"]:
                key = (course["code"], lesson["name"])
                cid = course_ids[course["code"]]
                if (cid, lesson["name"]) in existing_lessons:
                    lesson_ids[key] = existing_lessons[(cid, lesson["name"])].id
                    stats["lessons_skipped"] += 1
                    continue
                m = LESSON_RE.fullmatch(lesson["name"])
                lid = uuid.uuid5(NS, f"lesson:{course['code']}:{lesson['name']}")
                s.add(Lesson(id=lid, course_id=cid, name=lesson["name"],
                             lesson_number=int(m.group(1)), book_type=m.group(2),
                             url=None, edited_at=now))
                lesson_ids[key] = lid
                stats["lessons_inserted"] += 1

        # ---- Words (từ chính, id giữ nguyên trong vocab.json) ----
        # Business xóa mềm (13/12): trùng chỉ theo written_form, gồm
        # cả bản xóa mềm. Seed tự động KHÔNG khôi phục/tạo lại bản đã
        # xóa mềm và không chèn occurrence trỏ vào nó — chỉ báo
        # conflict. Trùng bản đang hiện (kể cả khác reading) thì liên
        # kết occurrence vào bản hiện đó, không tạo bản thứ hai.
        existing_by_form: dict[str, Word] = {}
        existing_by_pair: dict[tuple[str, str], Word] = {}
        for row in (await s.execute(select(Word))).scalars().all():
            prev = existing_by_form.get(row.written_form)
            if prev is None or (prev.is_deleted and not row.is_deleted):
                existing_by_form[row.written_form] = row
            # Đa reading: khớp đúng cặp (form, reading) trước, để
            # occurrence không liên kết nhầm bản reading khác.
            prev_pair = existing_by_pair.get((row.written_form, row.reading))
            if prev_pair is None or (prev_pair.is_deleted and not row.is_deleted):
                existing_by_pair[(row.written_form, row.reading)] = row
        # lesson đầu tiên của mỗi từ chính (để gán words.lesson_id)
        first_lesson: dict[uuid.UUID, uuid.UUID] = {}
        for course_code, lesson_name, _kind, wid in sorted(
            appearances,
            key=lambda a: (
                COURSE_ORDER.index(a[0]),
                int(LESSON_RE.fullmatch(a[1]).group(1)),
                0 if LESSON_RE.fullmatch(a[1]).group(2) == "Katsudoo" else 1,
            ),
        ):
            kept_id = id_to_kept[wid]
            lid = lesson_ids[(course_code, lesson_name)]
            first_lesson.setdefault(kept_id, lid)
        # id seed -> id đích trong DB (None = conflict xóa mềm, bỏ qua)
        target_id: dict[uuid.UUID, uuid.UUID | None] = {}
        conflicts_deleted_form: list[str] = []
        for key, w in kept.items():
            seed_id = uuid.UUID(w["id"])
            existing = existing_by_pair.get((w["word"], w["reading"])) or existing_by_form.get(w["word"])
            if existing is not None and existing.is_deleted:
                target_id[seed_id] = None
                conflicts_deleted_form.append(w["word"])
                stats["words_conflict_deleted_form"] += 1
                continue
            if existing is not None:
                target_id[seed_id] = existing.id
                stats["words_skipped"] += 1
                continue
            meaning = w.get("meaning") or None
            s.add(Word(id=seed_id, lesson_id=first_lesson[seed_id],
                       written_form=w["word"], reading=w["reading"], meaning=meaning))
            target_id[seed_id] = seed_id
            stats["words_inserted"] += 1
        if conflicts_deleted_form:
            print("CONFLICT written_form đã xóa mềm (không khôi phục/tạo lại):",
                  ", ".join(sorted(conflicts_deleted_form)))

        # ---- WordOccurrences: 1 dòng / lần xuất hiện ----
        existing_occs = {
            (row.lesson_id, row.word_id)
            for row in (await s.execute(select(WordOccurrence))).scalars().all()
        }
        for course_code, lesson_name, _kind, wid in appearances:
            lid = lesson_ids[(course_code, lesson_name)]
            kept_id = target_id.get(id_to_kept[wid])
            if kept_id is None:
                stats["occurrences_conflict_deleted_form"] += 1
                continue
            if (lid, kept_id) in existing_occs:
                stats["occurrences_skipped"] += 1
                continue
            oid = uuid.uuid5(NS, f"occ:{lid}:{kept_id}")
            s.add(WordOccurrence(id=oid, lesson_id=lid, word_id=kept_id,
                                 edited_at=now))
            existing_occs.add((lid, kept_id))
            stats["occurrences_inserted"] += 1

        # ---- WrittenCharacters ----
        existing_chars = {
            row.character: row for row in (await s.execute(select(WrittenCharacter))).scalars().all()
        }
        char_ids: dict[str, uuid.UUID] = {}
        for ch, data in strokes["chars"].items():
            if ch in existing_chars:
                char_ids[ch] = existing_chars[ch].id
                stats["characters_skipped"] += 1
                continue
            cid = uuid.uuid5(NS, f"char:{ch}")
            # V12 cache server (khuyến nghị (ii)): đóng dấu edited_at
            # = now() khi insert ký tự mới để version nhóm
            # written_characters có ý nghĩa sau khi seed (dùng chung
            # mốc duy nhất của lần seed, như V5 đã làm cho các nhóm
            # kia). Ký tự đã có thì giữ nguyên (không cập nhật lại).
            s.add(WrittenCharacter(id=cid, character=ch,
                                   character_type=char_type(ch),
                                   stroke_data=data, edited_at=now))
            char_ids[ch] = cid
            stats["characters_inserted"] += 1

        # ---- WordCharacters: tách ký tự của mặt chữ (cần cho chế độ viết) ----
        existing_links = {
            (row.word_id, row.character_id, row.position_in_word)
            for row in (await s.execute(select(WordCharacter))).scalars().all()
        }
        for key, w in kept.items():
            wid = target_id.get(uuid.UUID(w["id"]))
            if wid is None:
                continue
            for pos, ch in enumerate(w["word"]):
                cid = char_ids.get(ch)
                if cid is None:
                    stats["char_positions_no_stroke"] += 1
                    continue
                if (wid, cid, pos) in existing_links:
                    stats["word_characters_skipped"] += 1
                    continue
                s.add(WordCharacter(word_id=wid, character_id=cid, position_in_word=pos))
                existing_links.add((wid, cid, pos))
                stats["word_characters_inserted"] += 1

        # ---- Bài gốc theo occurrence sớm nhất (13/12) ----
        # Từ đã có sẵn được liên kết occurrence ở bài sớm hơn thì
        # tính lại words.lesson_id trong cùng transaction; chỉ đổi
        # lesson_id + edited_at, progress/custom/state giữ nguyên.
        # Conflict xóa mềm (target None) không đụng, không khôi phục.
        await s.flush()
        target_ids = {tid for tid in target_id.values() if tid is not None}
        if target_ids:
            lesson_rows = {
                row.id: row
                for row in (await s.execute(select(Lesson))).scalars().all()
            }
            course_rows = {
                row.id: row
                for row in (await s.execute(select(Course))).scalars().all()
            }
            occ_rows: dict[uuid.UUID, list] = {}
            for row in (await s.execute(select(WordOccurrence))).scalars().all():
                if row.word_id in target_ids:
                    occ_rows.setdefault(row.word_id, []).append(row)
            for row in (await s.execute(select(Word))).scalars().all():
                if row.id not in target_ids or row.is_deleted:
                    continue
                rows = []
                for occ in occ_rows.get(row.id, []):
                    lesson = lesson_rows.get(occ.lesson_id)
                    if lesson is None:
                        continue
                    course = course_rows.get(lesson.course_id)
                    if course is None:
                        continue
                    rows.append(
                        (course.code, lesson.lesson_number,
                         lesson.book_type, lesson.id)
                    )
                earliest = earliest_lesson_id(rows)
                if earliest is not None and earliest != row.lesson_id:
                    row.lesson_id = earliest
                    row.edited_at = now
                    stats["words_origin_recomputed"] += 1

        await s.commit()

    await engine.dispose()

    print("== seed TẠM xong ==")
    for k in sorted(stats):
        print(f"  {k}: {stats[k]}")


if __name__ == "__main__":
    asyncio.run(main())
