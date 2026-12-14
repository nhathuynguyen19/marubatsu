from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return (ROOT / path).read_text(encoding="utf-8")

def test_logout_dropdown_immediate_feedback_and_error_restore():
    auth = read("frontend/assets/auth.js")
    for needle in [
        "Đang đăng xuất…",
        "logoutSpinner",
        "aria-busy",
        "aria-live=\"polite\"",
        "setAttribute('role', error ? 'alert' : 'status')",
        "Không đăng xuất được. Vui lòng thử lại.",
        "logoutBusy",
        "throwOnError",
    ]:
        assert needle in auth
    # Exact sequence: state is set before the logout request starts.
    handler = auth[auth.index("logoutBtn.addEventListener"):]
    assert handler.index("setLogoutBusy(true, false)") < handler.index("logout('/login'")
    assert "logoutBtn.disabled = true" in auth
    assert "syncBtn.disabled = true" in auth
    assert "feedbackMenuBtn.disabled = true" in auth

def test_logout_default_logic_unchanged_for_other_callers():
    auth = read("frontend/assets/auth.js")
    assert "if (!(opts && opts.throwOnError)) return undefined;" in auth
    assert "clearTokens();" in auth
    assert "caches.delete(k)" in auth
