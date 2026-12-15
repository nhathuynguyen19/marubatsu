# Marubatsu

**Marubatsu (○×)** — *maru* (○: đúng) + *batsu* (×: sai), tượng trưng cho
việc chấm đúng/sai khi học từ vựng. Đây là backend cho trang học từ vựng
Marugoto A1 + A2.

Stack: FastAPI + SQLAlchemy 2.0 (async) + PostgreSQL (asyncpg) + Alembic.
Database theo thiết kế Database v2 — 17 bảng (xem đặc tả trong repo
đặc tả Marugoto, Phần 2).

## Chạy local (không Docker)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # sửa DATABASE_URL nếu cần
uvicorn app.main:app --reload
```

Mở http://localhost:8000/health — trả `{"status": "ok"}`.

## Chạy bằng Docker

```bash
cp .env.example .env
docker compose up --build
```

App chạy ở http://localhost:8000, PostgreSQL 16 ở localhost:5432.

## Migration

```bash
alembic revision --autogenerate -m "mô tả thay đổi"
alembic upgrade head
```

## Cấu trúc thư mục

```
app/
  main.py            # FastAPI app, route /health
  config.py          # Settings (pydantic-settings, đọc .env)
  db.py              # async engine + session
  models/
    base.py          # Base declarative
    users.py         # users, custom_words, refresh_tokens,
                     # learning_progress, user_study_state
    content.py       # courses, lessons, words, word_occurrences,
                     # grammar_points, written_characters, kanji,
                     # grammar_foundations
    links.py         # lesson_kanji, word_kanji, word_characters,
                     # foundation_grammar_points
  repositories/      # tầng Adapter: protocols + cài đặt Postgres
  services/          # tầng Service (Phần 3 Business, Phần 5):
                     # catalog (chỉ đọc Kho), grading (máy trạng thái
                     # chấm §3.2), words (từ tự tạo/link/bầu cử/xóa
                     # §5: Đ4-a, Đ5, Đ16–Đ18, Đ22–Đ23), study_state
                     # (§4.6), sync (delta + toàn bộ §1.1), auth
                     # (đăng ký/xác minh/đăng nhập/JWT/refresh/quên
                     # mật khẩu/quản trị user §7: Đ6–Đ9, Đ14, Đ15).
                     # KHÔNG có: ImportService, routers,
                     # tính FSRS phía server (§1.1).
  tests/             # unit test service (fake repository) + test tích
                     # hợp Postgres thật (pgserver tạm, dọn sau chạy):
                     # pytest tests/ — 103 test (96 unit + 7 tích hợp).
alembic/             # migration (env.py nối vào app.models)
```

## Ghi chú

- `.env` thật không commit — chỉ có `.env.example` (placeholder).
- Migration: V1 (`56e7b21bd64e`, 17 bảng ban đầu) + V2 (`c163c3d482ca`,
  refresh_tokens + users.role, bỏ word_overrides). Chạy
  `alembic upgrade head` sau khi DB chạy; `alembic downgrade -1`
  để về V1.

## Nguồn dữ liệu và giấy phép

- Dữ liệu nét kana/kanji (stroke order, gồm
  `frontend/assets/data/kana-strokes.json` dựng bằng
  `scripts/build_kana_strokes_kanjivg.py`) lấy từ
  [KanjiVG](https://kanjivg.tagaini.net/) © Ulrich Apel và cộng tác
  viên, phiên bản ghim r20260714, phát hành theo giấy phép
  [Creative Commons Attribution-Share Alike 3.0](https://creativecommons.org/licenses/by-sa/3.0/).

## Tài liệu đặc tả (PTTKHTTT + UML)

Đặc tả hệ thống theo phong cách Phân tích và thiết kế hệ thống thông tin + UML
(use case, domain model, cơ sở dữ liệu, luồng xử lý, API, quy tắc nghiệp vụ):
[docs/pttkhttt-uml/README.md](docs/pttkhttt-uml/README.md).

## Bản quyền

© 2026 Nguyễn Đình Nhật Huy. All Rights Reserved — xem [LICENSE](LICENSE). Không sao chép, sửa, phân phối hay dùng thương mại nếu không có phép viết của chủ sở hữu. Thư viện, font và dữ liệu bên thứ ba giữ nguyên giấy phép của họ; xem [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
