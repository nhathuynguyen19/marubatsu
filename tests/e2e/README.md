# Stage-0 QA harness (A113)

Owner: UI Testing Department Head - Kaoruko. Tests/QA only; no production
behaviour changes.

Run (browser specs need a dev/live server + Playwright):

    MARUBATSU_E2E_BASE_URL=http://127.0.0.1:8904 python -m pytest tests/e2e -q

Without the env var, browser specs skip with a stated reason and the
fixture/matrix integrity test still runs. Matrix: 390x844 / 768x1024 /
1440x900 x light/dark/Minimal. Fake data only (fixtures labelled FAKE);
never real accounts or the President's progress. QA images: separate
originals, exact object/state/criterion, secrets masked, fake labelled,
kept 3 months.

Slices: 1 navigation+grading; 2 cache/version/offline/SW + stale returning
(test_cache_offline_sequences.py); follow-ons two-tab/two-client,
logout/login switch, modal stacking,
chatbot stream/scroll. Known failures fail or become separate bug tasks;
quarantine only with owner/reason/expiry and a decision report.
