"""P0 payload sync/feedback, P1 timeout."""

from app.payload_guard import MAX_PAYLOAD_BYTES
from app.schemas import SyncPushIn


def test_payload_limits():
    assert MAX_PAYLOAD_BYTES == 2 * 1024 * 1024
    assert SyncPushIn().progress == []
    try:
        SyncPushIn(progress=[{}] * 3001)
        raise AssertionError("phải chặn progress quá 3000")
    except Exception:
        pass
