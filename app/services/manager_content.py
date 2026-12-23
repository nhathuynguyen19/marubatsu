"""Nội dung Manager: snapshot/diff/cảnh báo quan hệ + áp dụng nháp.

Áp dụng luôn qua service ghi hiện tại (Word/Catalog) trong
savepoint của caller (``manager_defer_commit``) để mục nháp +
nội dung + audit nguyên tử. Kanji chưa có service ghi nên bổ sung
ở đây kèm validation stroke_data + nguồn/license KanjiVG.
Ma trận quan hệ: occurrence/tag/ví dụ/liên kết, progress/custom
override tổng hợp (không lộ từng người học), counts/cache qua
catalog version sau commit, audit db trigger cùng transaction.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
import uuid
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CustomWord,
    FoundationGrammarPoint,
    GrammarFoundation,
    GrammarPoint,
    GrammarPointRelation,
    GrammarPointTag,
    GrammarTag,
    Kanji,
    LearningProgress,
    Lesson,
    LessonKanji,
    Word,
    WordCharacter,
    WordKanji,
    WordOccurrence,
    WrittenCharacter,
)
from app.services.errors import NotFoundError, ValidationError
from app.services.common import has_format_chars

VOCAB_FIELDS = ("lesson_id", "written_form", "reading", "meaning",
                "dictionary_form", "dictionary_reading",
                "part_of_speech", "aliases", "occurrence_lesson_ids")
GRAMMAR_FIELDS = (
    "lesson_id", "course_id", "title", "pattern", "usage",
    "examples", "url", "canonical_point_id", "meaning_vi",
    "formula", "notes", "sort_order", "search_keywords",
    "source_title", "source_url", "tags", "examples_list",
    "relation_ids", "foundation_ids",
)
FOUNDATION_FIELDS = (
    "topic", "content", "example", "group_name", "slug",
    "summary", "tags", "level", "sort_order", "search_keywords",
    "grammar_point_ids",
)
KANJI_FIELDS = (
    "character", "on_reading", "kun_reading", "meaning",
    "han_viet", "han_viet_meaning", "stroke_data",
    "stroke_source", "stroke_license",
)
FIELDS = {
    "vocabulary": VOCAB_FIELDS,
    "grammar": GRAMMAR_FIELDS,
    "foundation": FOUNDATION_FIELDS,
    "kanji": KANJI_FIELDS,
}
# Thao tác nhạy cảm: xóa mềm/khôi phục/đổi khóa-quan hệ.
KEY_FIELDS = {
    "vocabulary": {"written_form", "reading", "occurrence_lesson_ids",
                   "lesson_id"},
    "grammar": {"canonical_point_id", "relation_ids",
                "foundation_ids", "lesson_id"},
    "foundation": {"slug", "group_name", "grammar_point_ids"},
    "kanji": {"character", "stroke_data"},
}


def _jsonable(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def snapshot_hash(snapshot: dict | None) -> str | None:
    if snapshot is None:
        return None
    raw = json.dumps(snapshot, sort_keys=True, ensure_ascii=False,
                     default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def diff_snapshot(base: dict | None, payload: dict,
                  operation: str) -> dict:
    diff = {}
    if operation == "create":
        return {k: {"before": None, "after": _jsonable(v)}
                for k, v in payload.items()}
    if operation in ("soft_delete", "restore"):
        return {"is_deleted": {
            "before": (base or {}).get("is_deleted"),
            "after": operation == "soft_delete",
        }}
    for key, value in payload.items():
        before = (base or {}).get(key)
        if _jsonable(before) != _jsonable(value):
            diff[key] = {"before": _jsonable(before),
                         "after": _jsonable(value)}
    return diff


def is_sensitive(content_type: str, operation: str,
                 payload: dict) -> bool:
    if operation in ("soft_delete", "restore"):
        return True
    return bool(KEY_FIELDS.get(content_type, set()) & set(payload))


def clean_payload(content_type: str, operation: str,
                  payload: dict) -> dict:
    if content_type not in FIELDS:
        raise ValidationError("Loại nội dung không hợp lệ.")
    if operation not in ("create", "update", "soft_delete", "restore"):
        raise ValidationError("Thao tác nháp không hợp lệ.")
    if not isinstance(payload, dict):
        raise ValidationError("Payload mục nháp phải là object.")
    unknown = set(payload) - set(FIELDS[content_type])
    if unknown:
        raise ValidationError(
            f"Trường không hợp lệ: {sorted(unknown)}"
        )
    if len(json.dumps(payload, ensure_ascii=False, default=str)) > 200_000:
        raise ValidationError("Payload mục nháp quá lớn.")
    return dict(payload)


class ManagerContentService:
    """Dựng từ session + word/catalog service cùng session."""

    def __init__(self, session: AsyncSession, *, words, catalog):
        self.session = session
        self.words = words
        self.catalog = catalog

    # -- snapshot ------------------------------------------------------
    async def snapshot(self, content_type: str,
                       target_id: str | None) -> dict | None:
        if not target_id:
            return None
        if content_type == "vocabulary":
            return await self._word_snapshot(target_id)
        if content_type == "grammar":
            return await self._grammar_snapshot(target_id)
        if content_type == "foundation":
            return await self._foundation_snapshot(target_id)
        if content_type == "kanji":
            return await self._kanji_snapshot(target_id)
        raise ValidationError("Loại nội dung không hợp lệ.")

    async def _word_snapshot(self, target_id: str) -> dict:
        try:
            word_id = UUID(target_id)
        except ValueError as exc:
            raise ValidationError("Id từ không hợp lệ.") from exc
        word = await self.session.get(Word, word_id)
        if word is None:
            raise NotFoundError("Không có từ này.")
        occurrences = list((await self.session.scalars(
            select(WordOccurrence.lesson_id).where(
                WordOccurrence.word_id == word_id
            )
        )).all())
        progress = await self.session.scalar(
            select(func.count()).select_from(LearningProgress).where(
                LearningProgress.word_id == word_id
            )
        )
        overrides = await self.session.scalar(
            select(func.count()).select_from(CustomWord).where(
                CustomWord.word_id == word_id,
                CustomWord.is_deleted.is_(False),
            )
        )
        return {
            "id": str(word.id), "lesson_id": str(word.lesson_id),
            "written_form": word.written_form,
            "reading": word.reading, "meaning": word.meaning,
            "dictionary_form": word.dictionary_form,
            "dictionary_reading": word.dictionary_reading,
            "part_of_speech": word.part_of_speech,
            "aliases": word.aliases,
            "is_deleted": word.is_deleted,
            "occurrence_lesson_ids": sorted(str(x) for x in occurrences),
            "progress_learners": int(progress or 0),
            "custom_overrides": int(overrides or 0),
        }

    async def _grammar_snapshot(self, target_id: str) -> dict:
        point = await self.session.get(GrammarPoint, target_id)
        if point is None:
            raise NotFoundError("Không có điểm ngữ pháp này.")
        tags = list((await self.session.scalars(
            select(GrammarTag.slug)
            .join(GrammarPointTag,
                  GrammarPointTag.grammar_tag_id == GrammarTag.id)
            .where(GrammarPointTag.grammar_point_id == target_id)
        )).all())
        relations = list((await self.session.scalars(
            select(GrammarPointRelation.related_point_id).where(
                GrammarPointRelation.grammar_point_id == target_id
            )
        )).all())
        foundations = list((await self.session.scalars(
            select(FoundationGrammarPoint.foundation_id).where(
                FoundationGrammarPoint.grammar_point_id == target_id
            )
        )).all())
        return {
            "id": point.id, "lesson_id": str(point.lesson_id),
            "course_id": str(point.course_id), "title": point.title,
            "pattern": point.pattern, "usage": point.usage,
            "examples": _jsonable(point.examples), "url": point.url,
            "canonical_point_id": point.canonical_point_id,
            "meaning_vi": point.meaning_vi, "formula": point.formula,
            "notes": point.notes, "sort_order": point.sort_order,
            "search_keywords": point.search_keywords,
            "is_deleted": point.is_deleted,
            "tags": sorted(tags), "relation_ids": sorted(relations),
            "foundation_ids": sorted(str(x) for x in foundations),
        }

    async def _foundation_snapshot(self, target_id: str) -> dict:
        try:
            fid = UUID(target_id)
        except ValueError as exc:
            raise ValidationError("Id kiến thức nền không hợp lệ.") from exc
        row = await self.session.get(GrammarFoundation, fid)
        if row is None:
            raise NotFoundError("Không có kiến thức nền này.")
        points = list((await self.session.scalars(
            select(FoundationGrammarPoint.grammar_point_id).where(
                FoundationGrammarPoint.foundation_id == fid
            )
        )).all())
        return {
            "id": str(row.id), "topic": row.topic,
            "content": row.content, "example": row.example,
            "group_name": row.group_name, "slug": row.slug,
            "summary": row.summary, "tags": list(row.tags or []),
            "level": row.level, "sort_order": row.sort_order,
            "search_keywords": row.search_keywords,
            "is_deleted": row.is_deleted,
            "grammar_point_ids": sorted(points),
        }

    async def _kanji_snapshot(self, target_id: str) -> dict:
        try:
            kid = UUID(target_id)
        except ValueError as exc:
            raise ValidationError("Id Kanji không hợp lệ.") from exc
        row = await self.session.get(Kanji, kid)
        if row is None:
            raise NotFoundError("Không có Kanji này.")
        word_links = await self.session.scalar(
            select(func.count()).select_from(WordKanji).where(
                WordKanji.kanji_id == kid
            )
        )
        lesson_links = await self.session.scalar(
            select(func.count()).select_from(LessonKanji).where(
                LessonKanji.kanji_id == kid
            )
        )
        return {
            "id": str(row.id), "character": row.character,
            "on_reading": row.on_reading,
            "kun_reading": row.kun_reading, "meaning": row.meaning,
            "han_viet": row.han_viet,
            "han_viet_meaning": row.han_viet_meaning,
            "stroke_data": _jsonable(row.stroke_data),
            "is_deleted": row.is_deleted,
            "word_links": int(word_links or 0),
            "lesson_links": int(lesson_links or 0),
        }

    def warnings(self, content_type: str, operation: str,
                 base: dict | None, payload: dict) -> list[str]:
        out = []
        base = base or {}
        if operation == "soft_delete":
            out.append("Xóa mềm: counts/cache/hàng đợi đổi sau duyệt; "
                       "tiến độ giữ nguyên, khôi phục được.")
        if content_type == "vocabulary" and base:
            if base.get("progress_learners"):
                out.append(
                    f"{base['progress_learners']} người học có tiến độ "
                    "tổng hợp liên quan (không lộ từng người)."
                )
            if base.get("custom_overrides"):
                out.append(
                    f"{base['custom_overrides']} từ tự tạo đang nối/"
                    "ghi đè từ này."
                )
            if {"written_form", "reading"} & set(payload):
                out.append("Đổi mặt chữ/cách đọc là đổi khóa định danh: "
                           "kiểm trùng và custom override khi duyệt.")
        if content_type == "kanji" and base:
            out.append(
                f"Liên kết hiện tại: {base.get('word_links', 0)} từ, "
                f"{base.get('lesson_links', 0)} bài."
            )
            if "character" in payload:
                out.append("Đổi mặt chữ Kanji có thể đứt liên kết "
                           "từ/bài/luyện viết.")
        if content_type == "foundation" and (
            {"group_name", "tags"} & set(payload)
        ):
            out.append("Đổi nhóm/tag có thể tách nhóm hoặc tạo nhóm "
                       "rỗng/trùng.")
        if content_type == "grammar" and (
            {"canonical_point_id", "relation_ids"} & set(payload)
        ):
            out.append("Đổi canonical/liên kết: chặn tự trỏ/vòng và "
                       "trỏ bản ghi đã xóa khi duyệt.")
        return out

    # -- áp dụng ---------------------------------------------------------
    async def apply(self, content_type: str, operation: str,
                    target_id: str | None, payload: dict) -> str:
        """Trả id bản ghi đã áp dụng. Caller bọc savepoint+commit.

        Race unique (cùng lớp #943-#956): caller giữ
        ``manager_defer_commit`` nên retry ở service con ném lại
        thay vì rollback toàn cục, còn tạo từ Kho/Kanji ở đây
        kiểm trùng trước rồi insert+flush. Hai Admin duyệt hai
        nháp cùng mặt chữ/slug/tag song song thì người thua ném
        IntegrityError thô -> 500. Bọc savepoint TRONG quanh lần
        áp dụng: thua race chỉ rollback phần nội dung, thử lại
        đúng một lần để kiểm trùng lần hai thấy dòng người thắng
        và trả ValidationError như đường thường; mục nháp/audit
        của caller vẫn nguyên tử trong savepoint ngoài. Lần hai
        vẫn IntegrityError thì ném tiếp, không lặp vô hạn.
        """
        payload = clean_payload(content_type, operation, payload)
        for attempt in range(2):
            try:
                async with self.session.begin_nested():
                    return await self._apply_once(
                        content_type, operation, target_id, payload
                    )
            except IntegrityError:
                if attempt == 1:
                    raise

    async def _apply_once(self, content_type: str, operation: str,
                          target_id: str | None, payload: dict) -> str:
        if content_type == "vocabulary":
            return await self._apply_word(operation, target_id, payload)
        if content_type == "grammar":
            return await self._apply_grammar(operation, target_id, payload)
        if content_type == "foundation":
            return await self._apply_foundation(
                operation, target_id, payload
            )
        return await self._apply_kanji(operation, target_id, payload)

    async def _apply_word(self, operation, target_id, payload) -> str:
        if operation == "create":
            return str(await self._create_word(payload))
        word_id = UUID(target_id)
        if operation == "soft_delete":
            row = await self.words.soft_delete_word(
                word_id=word_id, is_admin=True
            )
            return str(row.id)
        if operation == "restore":
            row = await self.words.restore_word(
                word_id=word_id, is_admin=True
            )
            return str(row.id)
        current = await self._word_snapshot(target_id)
        row = await self.words.update_kho_word(
            word_id=word_id,
            written_form=payload.get(
                "written_form", current["written_form"]
            ),
            reading=payload.get("reading", current["reading"]),
            meaning=payload.get("meaning", current["meaning"]),
            dictionary_form=payload.get(
                "dictionary_form", current.get("dictionary_form")),
            dictionary_reading=payload.get(
                "dictionary_reading", current.get("dictionary_reading")),
            part_of_speech=payload.get(
                "part_of_speech", current.get("part_of_speech")),
            aliases=payload.get("aliases", current.get("aliases")),
            is_admin=True,
        )
        await self._sync_word_characters(row)
        if "occurrence_lesson_ids" in payload or "lesson_id" in payload:
            await self._replace_occurrences(row, payload)
        return str(row.id)

    async def _create_word(self, payload) -> UUID:
        written = unicodedata.normalize(
            "NFC", str(payload.get("written_form") or "").strip()
        )
        reading = unicodedata.normalize(
            "NFC", str(payload.get("reading") or "").strip()
        )
        meaning = unicodedata.normalize(
            "NFC", str(payload.get("meaning") or "").strip()
        ) or None
        from app.services.words import _validate_meaning, _validate_word_pair
        _validate_word_pair(written, reading)
        _validate_meaning(meaning)
        from app.services.word_links import PARTS_OF_SPEECH
        pos = payload.get("part_of_speech") or None
        if pos is not None and pos not in PARTS_OF_SPEECH:
            raise ValidationError("Loại từ không hợp lệ.")
        lesson_ids = payload.get("occurrence_lesson_ids") or [
            payload.get("lesson_id")
        ]
        lesson_ids = [UUID(str(x)) for x in lesson_ids if x]
        if not lesson_ids:
            raise ValidationError("Từ mới cần bài học gốc.")
        for lesson_id in lesson_ids:
            if await self.session.get(Lesson, lesson_id) is None:
                raise NotFoundError("Không có bài học này.")
        duplicate = await self.session.scalar(
            select(Word).where(Word.written_form == written)
        )
        if duplicate is not None:
            raise ValidationError(
                "Mặt chữ này đã có từ Kho"
                + (" đang xóa mềm — khôi phục bản cũ."
                   if duplicate.is_deleted else "."),
                reason="word_duplicate_kho",
            )
        now = datetime.now(timezone.utc)
        word = Word(
            id=uuid.uuid4(), lesson_id=lesson_ids[0],
            written_form=written, reading=reading, meaning=meaning,
            dictionary_form=(payload.get("dictionary_form") or None),
            dictionary_reading=(
                payload.get("dictionary_reading") or None),
            part_of_speech=pos,
            aliases=(payload.get("aliases") or None),
            is_deleted=False, is_activated=True, is_public=True,
            edited_at=now,
        )
        self.session.add(word)
        await self.session.flush()
        for lesson_id in dict.fromkeys(lesson_ids):
            self.session.add(WordOccurrence(
                word_id=word.id, lesson_id=lesson_id
            ))
        await self._sync_word_characters(word)
        await self.session.flush()
        # Từ tự tạo trùng cặp thành link (Đ18) như sửa Kho.
        convert = getattr(self.words, "_convert_matching", None)
        if convert is not None:
            await convert(word)
        return word.id

    async def _replace_occurrences(self, word: Word, payload) -> None:
        lesson_ids = payload.get("occurrence_lesson_ids")
        if lesson_ids is None:
            lesson_ids = [payload["lesson_id"]]
        lesson_ids = [UUID(str(x)) for x in lesson_ids if x]
        if not lesson_ids:
            raise ValidationError("Từ phải còn ít nhất một bài xuất hiện.")
        for lesson_id in lesson_ids:
            if await self.session.get(Lesson, lesson_id) is None:
                raise NotFoundError("Không có bài học này.")
        await self.session.execute(
            delete(WordOccurrence).where(
                WordOccurrence.word_id == word.id
            )
        )
        for lesson_id in dict.fromkeys(lesson_ids):
            self.session.add(WordOccurrence(
                word_id=word.id, lesson_id=lesson_id
            ))
        word.lesson_id = lesson_ids[0]
        word.edited_at = datetime.now(timezone.utc)
        await self.session.flush()

    async def _sync_word_characters(self, word: Word) -> None:
        from app.services.word_links import sync_word_links
        await sync_word_links(self.session, word)

    async def _apply_grammar(self, operation, target_id, payload) -> str:
        fields = dict(payload)
        for key in ("lesson_id", "course_id"):
            if fields.get(key):
                fields[key] = UUID(str(fields[key]))
        if fields.get("foundation_ids") is not None:
            fields["foundation_ids"] = [
                UUID(str(x)) for x in fields["foundation_ids"]
            ]
        if operation == "create":
            fields.setdefault("examples", [])
            row = await self.catalog.create_grammar_point(**fields)
            return row.id
        if operation == "soft_delete":
            row = await self.catalog.delete_grammar_point(target_id)
            return row.id
        if operation == "restore":
            row = await self.catalog.update_grammar_point(
                target_id, is_deleted=False
            )
            return row.id
        row = await self.catalog.update_grammar_point(
            target_id, **fields
        )
        # Catalog update bỏ qua None; diff xóa trắng trường tùy chọn
        # phải áp thật trong cùng transaction.
        for key in ("url", "canonical_point_id", "meaning_vi",
                    "formula", "notes", "search_keywords"):
            if key in payload and payload[key] is None:
                setattr(row, key, None)
        await self.session.flush()
        return row.id

    async def _apply_foundation(self, operation, target_id,
                                payload) -> str:
        fields = dict(payload)
        grammar_ids = fields.pop("grammar_point_ids", None)
        if operation == "create":
            row = await self.catalog.create_foundation(
                is_admin=True, **fields
            )
        elif operation == "soft_delete":
            row = await self.catalog.delete_foundation(
                foundation_id=UUID(target_id), is_admin=True
            )
            return str(row.id)
        elif operation == "restore":
            row = await self.catalog.update_foundation(
                foundation_id=UUID(target_id), is_admin=True,
                is_deleted=False,
            )
            return str(row.id)
        else:
            row = await self.catalog.update_foundation(
                foundation_id=UUID(target_id), is_admin=True, **fields
            )
        if grammar_ids is not None:
            for point_id in grammar_ids:
                if await self.session.get(
                    GrammarPoint, str(point_id)
                ) is None:
                    raise NotFoundError(
                        "Không có điểm ngữ pháp liên kết."
                    )
            await self.session.execute(
                delete(FoundationGrammarPoint).where(
                    FoundationGrammarPoint.foundation_id == row.id
                )
            )
            for point_id in dict.fromkeys(str(x) for x in grammar_ids):
                self.session.add(FoundationGrammarPoint(
                    foundation_id=row.id, grammar_point_id=point_id
                ))
            await self.session.flush()
        return str(row.id)

    # -- Kanji service ---------------------------------------------------
    @staticmethod
    def _validate_kanji(payload: dict, *, creating: bool) -> dict:
        out = dict(payload)
        for key in ("character", "on_reading", "kun_reading",
                    "meaning", "han_viet", "han_viet_meaning"):
            if out.get(key) is not None:
                value = unicodedata.normalize(
                    "NFC", str(out[key]).strip()
                ) or None
                if value and has_format_chars(value):
                    raise ValidationError(
                        "Văn bản Kanji không được chứa ký tự định "
                        "dạng vô hình.",
                        reason="kanji_format_chars",
                    )
                out[key] = value
        if creating and not out.get("character"):
            raise ValidationError("Kanji cần mặt chữ.")
        if out.get("character") and len(out["character"]) != 1:
            raise ValidationError("Mặt chữ Kanji phải đúng một ký tự.")
        if "stroke_data" in out and out["stroke_data"] is not None:
            data = out["stroke_data"]
            paths = data.get("p") if isinstance(data, dict) else None
            if (
                not isinstance(paths, list) or not paths
                or not all(isinstance(p, str) and p.strip()
                           for p in paths)
            ):
                raise ValidationError(
                    "stroke_data phải có danh sách nét p không rỗng.",
                    reason="kanji_stroke_data_invalid",
                )
            # Dữ liệu nét phái sinh KanjiVG: nguồn + CC BY-SA 3.0
            # bắt buộc, chưa xác minh thì chặn duyệt.
            source = str(out.get("stroke_source") or "")
            license_name = str(out.get("stroke_license") or "")
            if "kanjivg" not in source.lower() or (
                "CC BY-SA 3.0" not in license_name
            ):
                raise ValidationError(
                    "Dữ liệu nét cần nguồn KanjiVG và giấy phép "
                    "CC BY-SA 3.0.",
                    reason="kanji_stroke_license_missing",
                )
        return out

    async def _apply_kanji(self, operation, target_id, payload) -> str:
        fields = self._validate_kanji(
            payload, creating=operation == "create"
        )
        fields.pop("stroke_source", None)
        fields.pop("stroke_license", None)
        if operation == "create":
            duplicate = await self.session.scalar(
                select(Kanji).where(
                    Kanji.character == fields["character"]
                )
            )
            if duplicate is not None:
                raise ValidationError(
                    "Mặt chữ Kanji đã tồn tại"
                    + (" đang xóa mềm — khôi phục bản cũ."
                       if duplicate.is_deleted else "."),
                    reason="kanji_duplicate",
                )
            row = Kanji(
                id=uuid.uuid4(), is_deleted=False, is_public=True,
                edited_at=datetime.now(timezone.utc),
                stroke_data=fields.pop("stroke_data", {}) or {},
                **fields,
            )
            self.session.add(row)
            await self.session.flush()
            await self._link_kanji_words(row)
            return str(row.id)
        row = await self.session.get(Kanji, UUID(target_id))
        if row is None:
            raise NotFoundError("Không có Kanji này.")
        if operation == "soft_delete":
            row.is_deleted = True
        elif operation == "restore":
            duplicate = await self.session.scalar(
                select(Kanji).where(
                    Kanji.character == row.character,
                    Kanji.id != row.id,
                    Kanji.is_deleted.is_(False),
                )
            )
            if duplicate is not None:
                raise ValidationError(
                    "Đã có Kanji cùng mặt chữ đang hiện.",
                    reason="kanji_duplicate",
                )
            row.is_deleted = False
        else:
            if fields.get("character") and (
                fields["character"] != row.character
            ):
                duplicate = await self.session.scalar(
                    select(Kanji).where(
                        Kanji.character == fields["character"],
                        Kanji.id != row.id,
                    )
                )
                if duplicate is not None:
                    raise ValidationError(
                        "Mặt chữ Kanji đã tồn tại.",
                        reason="kanji_duplicate",
                    )
            for key, value in fields.items():
                setattr(row, key, value)
        row.edited_at = datetime.now(timezone.utc)
        await self.session.flush()
        if operation == "update" and "character" in fields:
            await self._link_kanji_words(row)
        return str(row.id)

    async def _link_kanji_words(self, row: Kanji) -> None:
        words = (await self.session.scalars(
            select(Word).where(
                Word.written_form.contains(row.character),
                Word.is_deleted.is_(False),
            )
        )).all()
        existing = set((await self.session.scalars(
            select(WordKanji.word_id).where(
                WordKanji.kanji_id == row.id
            )
        )).all())
        for word in words:
            if word.id not in existing:
                self.session.add(WordKanji(
                    word_id=word.id, kanji_id=row.id
                ))
        await self.session.flush()
