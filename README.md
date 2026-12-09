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
    users.py         # users, custom_words, word_overrides,
                     # learning_progress, user_study_state
    content.py       # courses, lessons, words, word_occurrences,
                     # grammar_points, written_characters, kanji,
                     # grammar_foundations
    links.py         # lesson_kanji, word_kanji, word_characters,
                     # foundation_grammar_points
alembic/             # migration (env.py nối vào app.models)
```

## Ghi chú

- `.env` thật không commit — chỉ có `.env.example` (placeholder).
- Chưa có migration nào: chạy `alembic revision --autogenerate`
  sau khi DB chạy để sinh migration đầu tiên từ 17 bảng.
