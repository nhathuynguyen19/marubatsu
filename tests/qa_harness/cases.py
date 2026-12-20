"""Exact-sequence regression matrix (A112/A113). Data only; runners consume it."""

VIEWPORTS = [(390, 844), (768, 1024), (1440, 900)]
THEMES = ["light", "dark", "minimal"]

# Each case: id, area, steps (exact user sequence), assertions.
CASES = [
    {"id": "grade-known-next", "area": "grading",
     "steps": ["grade Thuoc", "wait meaning ~900ms", "auto-advance"],
     "assert": ["lands on immediate successor by word id", "denominator -1 once"]},
    {"id": "grade-flip-stay", "area": "grading",
     "steps": ["grade Chua thuoc", "grade 50-50", "grade Quen", "re-grade Thuoc"],
     "assert": ["card flips and stays until Thuoc", "no skip", "reps +1 per grade"]},
    {"id": "next-prev-ungraded", "area": "navigation",
     "steps": ["Tu tiep theo ungraded", "Tu truoc", "Tu tiep theo"],
     "assert": ["successor then predecessor then same successor by id"]},
    {"id": "alternating-grades", "area": "grading",
     "steps": ["Thuoc A", "Chua thuoc B", "50-50 C", "Quen D", "Thuoc B"],
     "assert": ["counts each word once", "no duplicate queue entry", "no skip"]},
    {"id": "half-batch-order", "area": "queue",
     "steps": ["grade 50-50 inside batch"],
     "assert": ["heads graded batch after upcoming region"]},
    {"id": "known-word-buttons", "area": "grading",
     "steps": ["open ever-known word", "open never-known word"],
     "assert": ["ever-known: only Quen/Thuoc", "never-known: 3 buttons"]},
    {"id": "queue-filters", "area": "queue",
     "steps": ["Tuan tu", "Ngau nhien", "Chua hoc", "Chua thuoc", "Den han",
               "select lessons", "deselect all"],
     "assert": ["Tuan tu/Ngau nhien same FSRS id set", "known-not-due excluded",
                "deselect-all empty placeholder"]},
    {"id": "cache-refresh", "area": "cache",
     "steps": ["edit word as admin/test", "guest Lookup", "guest Study"],
     "assert": ["converges in one navigation", "no manual cache clear",
                "no white screen", "no card jump"]},
    {"id": "offline-reload-sync", "area": "offline",
     "steps": ["load /study", "offline", "grade", "reload offline", "online"],
     "assert": ["shell+queue visible offline", "auto-sync exactly once",
                "replay push idempotent"]},
    {"id": "reload-persistence", "area": "reload",
     "steps": ["grade", "reload mid-queue"],
     "assert": ["same word and counts", "lesson selection persists"]},
    {"id": "two-client-merge", "area": "sync",
     "steps": ["client1 grades A", "client2 grades B offline", "both online"],
     "assert": ["merged, neither lost", "other-account progress not merged"]},
    {"id": "auth-two-tab", "area": "auth",
     "steps": ["login username", "login email", "tab2 logout", "tab1 reload"],
     "assert": ["username/email parity", "cross-tab logout sync",
                "single login request"]},
]

# Historical failures the harness must reproduce on old builds / fixtures.
HISTORICAL = [
    {"id": "word-skip-2026-12-12", "class": "queue-index-drift",
     "sequence": ["grade Thuoc", "Tu tiep theo"],
     "bug": "skips immediate next word (index kept while item removed)"},
    {"id": "avatar-405-2026-12-12", "class": "contract-drift",
     "sequence": ["POST /auth/me/avatar", "DELETE /auth/me/avatar"],
     "bug": "frontend POST/DELETE vs backend PUT-only -> 405"},
    {"id": "kanji-parse-2026-12-13", "class": "generated-artifact",
     "sequence": ["open /kanji"],
     "bug": "pageerror Unexpected token '<<' at all sizes"},
    {"id": "grammar-overflow-768-2026-12-13", "class": "responsive",
     "sequence": ["open /grammar at 768x1024"],
     "bug": "16px horizontal overflow light/dark"},
    {"id": "offline-blank-2026-12-12", "class": "offline",
     "sequence": ["load /study", "offline", "reload"],
     "bug": "ERR_INTERNET_DISCONNECTED blank page"},
]


def matrix():
    """Full UI matrix: case x viewport x theme (Minimal: 390 + 1440 only)."""
    rows = []
    for case in CASES:
        for w, h in VIEWPORTS:
            for theme in THEMES:
                if theme == "minimal" and w == 768:
                    continue
                rows.append((case["id"], w, h, theme))
    return rows
