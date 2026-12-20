# Sync / progress / grading contract (stage 0)

Baseline: dev 7860e6f. Source of truth: Postgres LearningProgress,
UserStudyState, CustomWord, GradeHistory. Client cache is a replica.

- POST /sync/push default newer-wins; mode=merge only for login sync.
- Merge: mastery/difficulty/stability from newest last_marked_at;
  last_marked_at = MAX; reps = MAX except newest forgotten uses
  newest reps; ever_known = OR; equal timestamps: server wins.
- Future last_marked_at is clamped to server time + 5 minutes.
- Grading writes progress + grade_history; duplicate client_event_id
  must not double-count. Sync push and grading must converge to the
  same progress row for the same word/user.
- Exact sequences are encoded in tests/contracts/.
