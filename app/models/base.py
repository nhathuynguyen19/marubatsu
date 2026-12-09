"""Base declarative cho mọi model — SQLAlchemy 2.0 style.

Mọi model trong app/models đều kế thừa Base này để Alembic
(env.py) gom được metadata của đủ 17 bảng Database v2.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
