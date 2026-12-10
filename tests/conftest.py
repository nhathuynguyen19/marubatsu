"""Fixture dùng chung — reset bộ đếm rate limit trước mỗi test.

slowapi giữ bộ đếm theo IP trong bộ nhớ tiến trình, mọi TestClient đều
chung IP "testclient" nên test này mà không reset sẽ làm test khác
dính 429 oan. Reset ở đây để mỗi test bắt đầu với bộ đếm sạch.
"""

from __future__ import annotations

import pytest

from app.rate_limit import limiter


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    limiter.reset()
    yield
    limiter.reset()
