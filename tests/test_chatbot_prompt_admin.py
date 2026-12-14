"""Regression edit system prompt chatbot trong Admin (V38).

Exact-sequence Postgres thật: seed v12 active -> lưu nháp (active
không đổi) -> kích hoạt (chat lấy bản mới) -> rollback bản cũ ->
khôi phục mặc định v12; audit admin + db_audit không chứa nội dung
prompt; đúng một active. Tĩnh: API Admin require_admin, UI Admin,
chatbot client cache/ETag/fallback v12, không lookbehind iOS 15.8.
"""

import asyncio
import hashlib
import importlib.util
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def pg_uri():
    pgserver = pytest.importorskip("pgserver")
    tmp = tempfile.mkdtemp(prefix="marubatsu-prompt-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    uri = server.get_uri()
    async_uri = uri.replace("postgresql://", "postgresql+asyncpg://", 1)
    os.environ["DATABASE_URL"] = async_uri
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    yield async_uri
    server.cleanup()


def test_default_prompt_matches_packaged_v12_and_migration_seed():
    from app.chatbot_prompt import (
        DEFAULT_PROMPT_SHA256,
        DEFAULT_SYSTEM_PROMPT,
    )

    assert hashlib.sha256(
        DEFAULT_SYSTEM_PROMPT.encode("utf-8")).hexdigest() == DEFAULT_PROMPT_SHA256
    path = ROOT / "alembic/versions/f38a9b0c1d2e_v38_chatbot_prompt_versions.py"
    spec = importlib.util.spec_from_file_location("v38", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.down_revision == "e37a8b9c0d1e"
    assert mod.DEFAULT_SYSTEM_PROMPT == DEFAULT_SYSTEM_PROMPT
    assert mod.DEFAULT_PROMPT_SHA256 == DEFAULT_PROMPT_SHA256
    assert "prompt" in path.read_text(encoding="utf-8")


def test_admin_api_ui_and_client_wiring_static():
    router = (ROOT / "app/routers/chatbot_prompt.py").read_text(encoding="utf-8")
    assert router.count("Depends(require_admin)") == 4
    assert '"/admin/chatbot-prompt"' in router
    assert '"/chatbot/prompt"' in router
    assert "If-None-Match" in router or "if_none_match" in router
    assert "ETag" in router

    admin = (ROOT / "frontend/src/content/admin/index.html").read_text(
        encoding="utf-8")
    for marker in (
        'data-tab="chatbot-prompt"', 'id="promptContent"',
        'id="promptCharCount"', 'id="promptDirty"',
        'id="promptSaveDraftBtn"', 'id="promptSaveActivateBtn"',
        'id="promptRestoreDefaultBtn"', 'id="promptHistoryList"',
        'role="status"', 'aria-live="polite"', "beforeunload",
        "confirmPromptAction", "Không đưa API key",
    ):
        assert marker in admin, marker

    chatbot = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
    assert "loadActivePrompt" in chatbot
    assert "/chatbot/prompt" in chatbot
    assert "If-None-Match" in chatbot
    assert "resetActiveSystemPrompt" in chatbot
    # Toggle goi y (01:31 15/12): khoi goi y chi kem khi bat,
    # ca duong tool lan legacy.
    assert chatbot.count("SUGGESTION_ANSWER_INSTRUCTION : '')") == 2
    assert chatbot.count("suggestionsEnabled !== false") >= 2
    assert "(?<=" not in chatbot and "(?<!" not in chatbot


def test_client_uses_active_prompt_and_falls_back_to_v12():
    script = r"""
const c = require(process.argv[1]);
const settings = {baseUrl: 'https://provider.example/v1', model: 'm',
  apiKey: 'test-key'};
const before = c.providerRequest(settings, '映画 nghĩa là gì', [], null, []);
c.setActiveSystemPrompt({content: 'PROMPT ADMIN TU NHIEN '.repeat(4),
  prompt_version: 'marubatsu-chatbot-system-admin-v2'});
const during = c.providerRequest(settings, '映画 nghĩa là gì', [], null, []);
const arch = c.archProviderRequest(settings,
  {messages: [], summary: ''}, '映画 nghĩa là gì', {});
c.setActiveSystemPrompt({content: 'ngan'});
const afterBad = c.providerRequest(settings, '映画 nghĩa là gì', [], null, []);
console.log(JSON.stringify({
  before: JSON.parse(before.options.body).messages[0].content,
  during: JSON.parse(during.options.body).messages[0].content,
  arch: JSON.parse(arch.options.body).messages[0].content,
  afterBad: JSON.parse(afterBad.options.body).messages[0].content,
  version: c.getActiveSystemPromptVersion(),
  fallback: c.SYSTEM_PROMPT
}));
"""
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "frontend/assets/chatbot.js")],
        capture_output=True, text=True, check=True)
    r = json.loads(out.stdout)
    assert r["before"].startswith(r["fallback"])
    assert r["during"].startswith("PROMPT ADMIN TU NHIEN")
    assert r["arch"].startswith("PROMPT ADMIN TU NHIEN")
    assert r["afterBad"].startswith(r["fallback"])
    assert r["version"] == "marubatsu-chatbot-system-v12"


def test_prompt_exact_sequence_postgres(pg_uri):
    from app.chatbot_prompt import DEFAULT_SYSTEM_PROMPT
    from app.services import chatbot_prompt as svc
    from app.services.errors import ValidationError

    async def scenario():
        engine = create_async_engine(pg_uri)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        admin_id = uuid.uuid4()
        async with factory() as s:
            await s.execute(text(
                "INSERT INTO users (id, email, username, password_hash,"
                " role) VALUES (:i,'prompt-admin@example.com',"
                "'promptadmin',:h,'admin')"),
                {"i": admin_id, "h": "x" * 60})
            await s.commit()

            active = await svc.get_active_payload(s)
            assert active["content"] == DEFAULT_SYSTEM_PROMPT
            assert active["is_default"] is True

            with pytest.raises(ValidationError):
                await svc.create_draft(
                    s, content="ngắn", label=None, note=None,
                    actor_id=admin_id, ip="127.0.0.1")
            await s.rollback()

            draft = await svc.create_draft(
                s,
                content=("Trả lời tự nhiên, ngắn, đúng trọng tâm. "
                         "Hỏi nghĩa một từ thì chỉ đưa nghĩa và một ví dụ "
                         "khi thật cần, không lặp máy móc."),
                label="Tự nhiên hơn", note="Bớt lặp Eigaeiga",
                actor_id=admin_id, ip="127.0.0.1")
            assert draft.status == "draft"
            svc.invalidate_active_cache()
            assert (await svc.get_active_payload(s))["content"] == DEFAULT_SYSTEM_PROMPT

            activated = await svc.activate_version(
                s, version_id=draft.id, actor_id=admin_id,
                ip="127.0.0.1")
            assert activated.status == "active"
            payload = await svc.get_active_payload(s)
            assert payload["version_no"] == draft.version_no
            assert "không lặp máy móc" in payload["content"]

            versions = await svc.list_versions(s)
            assert sum(r.status == "active" for r in versions) == 1
            default_row = next(r for r in versions if r.is_default)
            assert default_row.status == "archived"

            # Rollback = kích hoạt lại mặc định; restore-default idempotent.
            restored = await svc.restore_default(
                s, actor_id=admin_id, ip="127.0.0.1")
            assert restored.is_default and restored.status == "active"
            assert (await svc.get_active_payload(s))["content"] == DEFAULT_SYSTEM_PROMPT

            audit = (await s.execute(text(
                "SELECT action, summary FROM admin_audit_log "
                "WHERE target_type='chatbot_prompt_version' "
                "ORDER BY created_at"))).mappings().all()
            assert [r["action"] for r in audit] == [
                "chatbot_prompt.draft_create",
                "chatbot_prompt.activate",
                "chatbot_prompt.restore_default",
            ]
            assert all("không lặp" not in json.dumps(r["summary"])
                       for r in audit)

            db_audit = (await s.execute(text(
                "SELECT before, after, diff FROM db_audit_log "
                "WHERE table_name='chatbot_prompt_versions'"))).mappings().all()
            assert db_audit
            blob = json.dumps([dict(r) for r in db_audit], default=str)
            assert "không lặp máy móc" not in blob
            assert DEFAULT_SYSTEM_PROMPT[:80] not in blob
            assert "[redacted]" in blob
        await engine.dispose()

    asyncio.run(scenario())
