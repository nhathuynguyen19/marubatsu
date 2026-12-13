"""Regression: /login,/register da dang nhap -> redirect trang chu/next.

Exact sequence: khach hien form; da dang nhap replace truoc khi go
auth-gate (khong nhay form); het phien (refresh 401) hien form;
next/return hop le giu, open-redirect/loop ve '/'.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AUTH_JS = ROOT / "frontend/assets/auth.js"

HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const cfg = JSON.parse(process.env.CFG);
const store = (init) => { const m = new Map(Object.entries(init || {})); return {
  getItem: k => m.has(k) ? m.get(k) : null,
  setItem: (k, v) => m.set(k, String(v)),
  removeItem: k => m.delete(k) }; };
const local = {}, session = {};
if (cfg.refresh) local["marubatsu-refresh-token"] = cfg.refresh;
if (cfg.access) session["marubatsu-access-token"] = JSON.stringify(
  { token: "tok", expiresAt: Date.now() + 600000 });
const gate = new Set(["auth-gate"]);
let replaced = null, gateAtReplace = null;
const sandbox = { console, URL, URLSearchParams, Promise, Date, JSON, Math,
  setTimeout, clearTimeout, setInterval, clearInterval, navigator: {},
  localStorage: store(local), sessionStorage: store(session),
  fetch: (url) => {
    const ok = (body) => Promise.resolve({ ok: true, status: 200,
      json: () => Promise.resolve(body) });
    const err = (s) => Promise.resolve({ ok: false, status: s,
      json: () => Promise.resolve({}) });
    if (String(url).includes("/auth/refresh"))
      return cfg.refreshOk ? ok({ access_token: "tok2",
        access_expires_at: new Date(Date.now() + 600000).toISOString(),
        refresh_token: "r2", user_id: 1 }) : err(401);
    if (String(url).includes("/auth/me"))
      return cfg.meOk ? ok({ id: 1, username: "u" }) : err(401);
    return err(404);
  } };
sandbox.window = sandbox; sandbox.self = sandbox; sandbox.top = sandbox;
sandbox.location = { pathname: cfg.path, search: cfg.search || "",
  origin: "https://example.test", port: "", protocol: "https:",
  host: "example.test", href: "",
  replace: (u) => { replaced = u; gateAtReplace = gate.has("auth-gate"); } };
sandbox.document = { readyState: "complete",
  documentElement: { classList: { add: c => gate.add(c),
    remove: c => gate.delete(c), contains: c => gate.has(c) } },
  getElementById: () => null, querySelectorAll: () => [],
  querySelector: () => null, addEventListener: () => {},
  createElement: () => ({ style: {}, setAttribute: () => {},
    appendChild: () => {} }),
  head: { appendChild: () => {} }, body: { appendChild: () => {} } };
sandbox.addEventListener = () => {};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), sandbox);
setTimeout(() => { console.log(JSON.stringify(
  { replaced, gateAtReplace, gateLeft: gate.has("auth-gate") }));
  process.exit(0); }, 80);
"""


def run(cfg):
    if not shutil.which("node"):
        pytest.skip("node khong co")
    env = {"CFG": json.dumps(cfg), "PATH": "/usr/bin:/bin:/usr/local/bin"}
    out = subprocess.run(["node", "-e", HARNESS, str(AUTH_JS)],
                         capture_output=True, text=True, env=env, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


AUTH = {"refresh": "r1", "access": True, "meOk": True}


def test_guest_login_shows_form():
    r = run({"path": "/login"})
    assert r["replaced"] is None and r["gateLeft"] is False


def test_guest_register_shows_form():
    r = run({"path": "/register"})
    assert r["replaced"] is None and r["gateLeft"] is False


def test_logged_in_login_redirects_home_without_flash():
    r = run({"path": "/login", **AUTH})
    assert r["replaced"] == "/" and r["gateAtReplace"] is True


def test_logged_in_register_keeps_valid_next():
    r = run({"path": "/register", "search": "?next=%2Fstudy%3Fx%3D1", **AUTH})
    assert r["replaced"] == "/study?x=1"


def test_logged_in_keeps_return():
    r = run({"path": "/login", "search": "?return=%2Fprofile", **AUTH})
    assert r["replaced"] == "/profile"


@pytest.mark.parametrize("search", [
    "?next=%2F%2Fevil.example", "?next=https%3A%2F%2Fevil.example",
    "?next=%2F%5Cevil.example", "?next=%2Flogin", "?next=%2Fregister%2F",
])
def test_open_redirect_and_loop_fall_back_home(search):
    r = run({"path": "/login", "search": search, **AUTH})
    assert r["replaced"] == "/"


def test_expired_session_shows_form():
    r = run({"path": "/login", "refresh": "dead", "refreshOk": False,
             "meOk": False})
    assert r["replaced"] is None and r["gateLeft"] is False


def test_refreshable_session_redirects():
    r = run({"path": "/register", "refresh": "r1", "refreshOk": True,
             "meOk": True})
    assert r["replaced"] == "/"
