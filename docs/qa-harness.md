# QA exact-sequence harness (stage 0, A113)

- Matrix data: `tests/qa_harness/cases.py` — 12 exact-sequence cases
  (grading/navigation/alternating/queue/cache/offline/reload/two-client/auth)
  x 390x844/768x1024/1440x900 x light/dark/Minimal (Minimal 390+1440).
- Guardrail tests: `tests/test_qa_exact_sequence_harness.py` pin matrix
  completeness and historical fixtures (word-skip, avatar 405 contract,
  kanji `<<` parse, 768 overflow, offline blank).
- Live runner (VM): Playwright Chromium via forward proxy 127.0.0.1:18080,
  guest + qa-admin2 test account, fake data only; assert pageerror none,
  overflow 0, exact word id/denominator; separate original screenshot per
  size/theme for the exact state.
- Commands: `python -m pytest -q tests/test_qa_exact_sequence_harness.py`;
  live matrix run recorded with build version + image paths in QA report.
- Gates: PR smoke subset; pre-deploy full matrix; post-deploy live exact
  sequence. Rollback: revert test/docs PR, zero production impact.
