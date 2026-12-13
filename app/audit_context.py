"""Context actor cho audit trigger database (V32).

Trigger Postgres đọc transaction-local setting ``app.audit_*`` để
ghi đúng người/nguồn vào db_audit_log. Module này là cầu nối:

- ``AuditContextMiddleware``: mỗi request ghi (POST/PATCH/PUT/
  DELETE) đặt source='api', request_id, ip, user_agent vào
  contextvar; trả header X-Request-Id. Request đọc (GET) không
  đặt context ghi để không tốn thêm một vòng query set_config —
  đọc nhạy cảm log ở tầng app (admin_audit_log), xem packet.
- Auth dependency (app.routers.deps) gọi ``set_actor`` sau khi
  giải mã JWT: actor_id + roles.
- ``install_audit_context_listener``: event ``after_begin`` của
  SQLAlchemy Session — khi transaction bắt đầu và có context ghi,
  chạy MỘT query set_config(..., is_local=true) cho mọi khóa.
  Transaction-local nên không rò sang request khác dùng chung
  kết nối pool; rollback cũng tự mất context.
- Script seed/import/job nền: gọi ``set_audit_context(session,
  source='script:<tên>', reason=...)`` trong cùng transaction
  trước khi ghi. Không đặt thì trigger ghi source=
  'database/unknown' + db_user thật — vẫn có log, chỉ thiếu actor.

Giới hạn trung thực: context là khai báo của app/script, không
phải chứng cứ mật mã. Ai có quyền SQL trực tiếp đều đặt được
setting giả actor; bù lại db_user + txid + thời gian vẫn do
Postgres ghi và không sửa được qua đường thường (guard trigger).
"""

from __future__ import annotations

import contextvars
import re
import uuid

from sqlalchemy import event, text
from starlette.middleware.base import BaseHTTPMiddleware

_CTX: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "audit_context", default=None
)

_WRITE_METHODS = {"POST", "PATCH", "PUT", "DELETE"}
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

# Khóa context -> tên setting Postgres.
_SETTINGS = {
    "actor_id": "app.audit_actor_id",
    "actor_role": "app.audit_actor_role",
    "source": "app.audit_source",
    "request_id": "app.audit_request_id",
    "reason": "app.audit_reason",
    "ip": "app.audit_ip",
    "user_agent": "app.audit_user_agent",
}


def _clean(value, limit: int) -> str | None:
    if value is None:
        return None
    s = str(value).strip()[:limit]
    return s or None


def set_request_context(*, request_id, ip, user_agent) -> None:
    _CTX.set({
        "write": True,
        "source": "api",
        "request_id": _clean(request_id, 64),
        "ip": _clean(ip, 64),
        "user_agent": _clean(user_agent, 300),
    })


def set_actor(actor_id, roles) -> None:
    """Gắn actor vào context request hiện tại (sau giải mã JWT).

    Chỉ có tác dụng khi middleware đã mở context ghi; request đọc
    không ghi DB nên không cần. Actor đặt trước khi transaction
    đầu tiên bắt đầu (dependency auth chạy trước service ghi).
    """
    ctx = _CTX.get()
    if not ctx or not ctx.get("write"):
        return
    ctx = dict(ctx)
    ctx["actor_id"] = _clean(actor_id, 64)
    if roles:
        ctx["actor_role"] = _clean(",".join(str(r) for r in roles), 100)
    _CTX.set(ctx)


def clear_context() -> None:
    _CTX.set(None)


def current_context() -> dict | None:
    return _CTX.get()


def _set_config_sql(keys: list[str]) -> str:
    parts = [
        f"set_config('{_SETTINGS[k]}', :{k}, true)" for k in keys
    ]
    return "SELECT " + ", ".join(parts)


def install_audit_context_listener(session_factory) -> None:
    """Gắn event after_begin lên sync session class của factory.

    Chỉ chạy query khi context ghi đang mở (request ghi qua API);
    mọi transaction khác (đọc, nền, script tự đặt context) không
    tốn thêm vòng nào.
    """
    # async_sessionmaker.class_ là AsyncSession; event transaction
    # nằm ở sync session class bên dưới nó.
    sync_class = getattr(
        session_factory.class_, "sync_session_class",
        session_factory.class_)

    @event.listens_for(sync_class, "after_begin")
    def _apply_audit_context(session, transaction, connection):
        if transaction.nested:
            return
        ctx = _CTX.get()
        if not ctx or not ctx.get("write"):
            return
        params = {
            k: ctx[k] for k in _SETTINGS if ctx.get(k)
        }
        if not params:
            return
        connection.execute(text(_set_config_sql(list(params))), params)


async def set_audit_context(session, *, source: str, reason: str | None = None,
                            actor_id=None, actor_role: str | None = None,
                            request_id: str | None = None) -> None:
    """Script/job đặt context trong transaction hiện tại.

    Gọi TRƯỚC mọi câu ghi của transaction; commit/rollback xong
    context tự mất (is_local=true). Ví dụ seed/import:
    ``await set_audit_context(session, source='script:seed_kanji',
    reason='nap A1-2 dot 1')``.
    """
    params = {
        "source": _clean(source, 100) or "script/unknown",
        "reason": _clean(reason, 500),
        "actor_id": _clean(actor_id, 64),
        "actor_role": _clean(actor_role, 100),
        "request_id": _clean(request_id, 64),
    }
    params = {k: v for k, v in params.items() if v}
    await session.execute(text(_set_config_sql(list(params))), params)


class AuditContextMiddleware(BaseHTTPMiddleware):
    """Mở context audit cho request ghi; gắn X-Request-Id.

    request_id lấy từ header X-Request-Id nếu đúng định dạng an
    toàn (truy vết xuyên hệ thống), không thì sinh uuid4.
    """

    async def dispatch(self, request, call_next):
        if request.method not in _WRITE_METHODS:
            return await call_next(request)
        incoming = request.headers.get("x-request-id", "")
        request_id = (
            incoming if _REQUEST_ID_RE.match(incoming)
            else uuid.uuid4().hex
        )
        set_request_context(
            request_id=request_id,
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        try:
            response = await call_next(request)
        finally:
            clear_context()
        response.headers["X-Request-Id"] = request_id
        return response
