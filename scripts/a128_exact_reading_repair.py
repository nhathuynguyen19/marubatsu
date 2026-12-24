"""A128: exact face reading repair for canonical roots (post-A126).

President rule: flip/hold shows the exact reading of the face form;
verb forms are viewed separately and never mixed into the main
reading. Extension 24/12/2026: the main meaning likewise holds only
the Marugoto meaning(s) matching the standard written form/reading;
every removed non-standard meaning segment is listed in the audit
(removed_meaning_segments) and preserved in words.variant_meanings
(JSON array text, migration v45) for the forms detail view --
genuine homograph senses are never silently deleted. Uncertain
meanings are meaning_class=needs-review: skipped, never guessed,
President decision. A126 one-root structure is preserved -- this
script only rewrites fields on the surviving root row:

- words.reading            -> proposed exact reading (audit CSV)
- words.aliases            -> existing aliases + every merged-reading
                              segment, deduplicated, order preserved
                              (a segment identical to written_form is
                              not added: canonical is never its own
                              alias, and it stays searchable as the
                              written form itself)
- words.dictionary_reading -> fixed only where the audit marks
                              dictionary_fix=yes (8 rows)
- words.meaning            -> proposed standard meaning (only where
                              meaning_class=fixable-confident)
- words.variant_meanings   -> audit variant_meanings_json: every
                              removed segment with form/reading/kind
                              (wording-variant / inflection-gloss /
                              genuine-sense / other-form-gloss)
- words.edited_at          -> stamped on changed rows so the cache
                              delta (MAX(edited_at)) ships the change

Reading and meaning are applied per field: a row changes if either
class is fixable-confident, and only the confident field(s) change.
ok fields are untouched; needs-review fields are skipped and
reported, never guessed.

Reversibility: --restore (also requires --backup-verified) writes
back the pre-repair reading/meaning/aliases/dictionary_reading from
the audit CSV and clears variant_meanings, in one transaction with
the same drift guards. The audit CSV plus a verified pre-repair DB
backup are the reversible sources; take and verify the backup and
run the reversible v45 migration before any --apply.
Progress / FSRS / grade_history / word_occurrences / custom links /
character links are never read for writing and never touched: the
only model mutated is Word, and only the four fields above.

Safety:
- Dry-run by default: prints counts + sample from the audit CSV and
  does not connect to the DB. Pass --check-db for a read-only match
  check against the live words table.
- --apply requires the explicit --backup-verified flag (operator has
  taken and verified a backup first); without it the script exits.
- Rows are matched by written_form (unique across canonical roots).
  A row is updated only if its current reading still equals the
  audit's current_merged_reading (or already equals the exact
  reading, making re-runs idempotent). Any drift, missing row,
  duplicate written_form, or (written_form, reading) unique-key
  collision aborts the whole transaction -- nothing is half-applied.
- Single transaction; changed-row count is asserted before commit.

Audit source (no uuids / progress / user data):
  ~/workspace/checkpoints/a128-card-exact-reading-20261224/audit.csv

Run:
  .venv/bin/python scripts/a128_exact_reading_repair.py [--check-db]
  .venv/bin/python scripts/a128_exact_reading_repair.py \
      --apply --backup-verified
"""

import argparse
import asyncio
import csv
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

DEFAULT_AUDIT = (
    Path.home()
    / "workspace/checkpoints/a128-card-exact-reading-20261224/audit.csv"
)
EXPECTED_ROWS = 2961  # A126 in-scope roots (held-out 画 excluded)


def load_audit(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == EXPECTED_ROWS, f"audit rows {len(rows)} != {EXPECTED_ROWS}"
    written = [r["written"] for r in rows]
    assert len(set(written)) == len(written), "duplicate written in audit"
    for r in rows:
        assert r["class"] in ("ok", "fixable-confident", "needs-review"), r
        exact = r["proposed_exact_reading"]
        assert exact and "/" not in exact and "／" not in exact, r
        assert len(exact) <= 50, r  # words.reading String(50)
        if r["dictionary_fix"] == "yes":
            assert r["class"] == "fixable-confident", r
            assert r["proposed_dictionary_reading"] == exact, r
        assert r["meaning_class"] in (
            "ok", "fixable-confident", "needs-review"), r
        assert r["proposed_standard_meaning"], r
        assert len(r["proposed_standard_meaning"]) <= 200, r  # String(200)
        variants = json.loads(r["variant_meanings_json"])
        assert isinstance(variants, list), r
        for v in variants:
            assert set(v) == {"form", "reading", "meaning", "kind"}, r
            assert v["kind"] in ("wording-variant", "inflection-gloss",
                                 "genuine-sense", "other-form-gloss"), r
        assert int(r["removed_meaning_count"]) == len(variants), r
        if r["meaning_class"] == "fixable-confident":
            assert r["current_merged_meaning"] != \
                r["proposed_standard_meaning"], r
            assert variants, r  # removed segments must be preserved
    return rows


def merged_segments(merged: str) -> list[str]:
    return [s.strip() for s in merged.replace("／", "/").split("/") if s.strip()]


def merged_aliases(existing: str | None, audit_row: dict) -> str:
    """Existing aliases + all merged segments, deduped, order kept."""
    out: list[str] = []
    for seg in merged_segments(existing or "") + merged_segments(
        audit_row["current_merged_reading"]
    ):
        if seg == audit_row["written"]:
            continue  # canonical is never its own alias (A126 rule)
        if seg not in out:
            out.append(seg)
    return "/".join(out)


def print_plan(rows: list[dict], sample: int) -> None:
    counts = Counter(r["class"] for r in rows)
    print(f"Audit rows: {len(rows)}  {dict(counts)}")
    fixable = [r for r in rows if r["class"] == "fixable-confident"]
    print("Fixable by POS:", dict(Counter(r["part_of_speech"] for r in fixable)))
    dict_fixes = [r for r in rows if r["dictionary_fix"] == "yes"]
    print(f"Dictionary-reading fixes (confident): {len(dict_fixes)}")
    for r in dict_fixes:
        print(
            f"  {r['review_id']} {r['written']}: "
            f"{r['dictionary_reading']} -> {r['proposed_dictionary_reading']}"
        )
    review = [r for r in rows if r["class"] == "needs-review"]
    print(f"Needs-review (skipped, never guessed): {len(review)}")
    for r in review:
        print(
            f"  {r['review_id']} {r['written']}: "
            f"{r['current_merged_reading']} -> ? {r['proposed_exact_reading']}"
        )
    mcounts = Counter(r["meaning_class"] for r in rows)
    print(f"Meaning classes: {dict(mcounts)}")
    print("Meaning mismatch headline (fixable + needs-review):",
          mcounts["fixable-confident"] + mcounts["needs-review"])
    mfix = [r for r in rows if r["meaning_class"] == "fixable-confident"]
    print("Meaning fixable by POS:",
          dict(Counter(r["part_of_speech"] for r in mfix)))
    print("Removed meaning segments (fixable, all preserved):",
          sum(int(r["removed_meaning_count"]) for r in mfix))
    kinds = Counter(v["kind"] for r in mfix
                    for v in json.loads(r["variant_meanings_json"]))
    print("Removed segments by kind:", dict(kinds))
    union = [r for r in rows if r["class"] == "fixable-confident"
             or r["meaning_class"] == "fixable-confident"]
    print(f"Rows changing under --apply (reading and/or meaning): {len(union)}")
    mreview = [r for r in rows if r["meaning_class"] == "needs-review"]
    print(f"Meaning needs-review (skipped, President decision): {len(mreview)}")
    for r in mreview:
        print(f"  {r['review_id']} {r['written']}: "
              f"{r['current_merged_meaning']} -> ? "
              f"{r['proposed_standard_meaning']}")
    print(f"Sample of {min(sample, len(mfix))} meaning-fixable rows:")
    for r in mfix[:sample]:
        print(f"  {r['review_id']} {r['written']} [{r['part_of_speech']}]: "
              f"{r['current_merged_meaning']} -> "
              f"{r['proposed_standard_meaning']} "
              f"(removed {r['removed_meaning_count']}: "
              f"{r['removed_meaning_segments']})")
    print(f"Sample of {min(sample, len(fixable))} fixable rows:")
    for r in fixable[:sample]:
        print(
            f"  {r['review_id']} {r['written']} [{r['part_of_speech']}]: "
            f"{r['current_merged_reading']} -> {r['proposed_exact_reading']}"
        )


async def check_and_maybe_apply(rows: list[dict], apply: bool,
                                restore: bool = False) -> None:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import (
        AsyncSession,
        async_sessionmaker,
        create_async_engine,
    )

    from app.audit_context import set_audit_context
    from app.config import settings
    from app.models import Word

    assert "variant_meanings" in Word.__table__.columns, (
        "words.variant_meanings missing: run reversible migration "
        "v45 (a128b2c3d4e5) before check/apply/restore; aborting")
    targets = [r for r in rows if r["class"] == "fixable-confident"
               or r["meaning_class"] == "fixable-confident"]
    engine = create_async_engine(
        settings.database_url, connect_args=settings.database_connect_args
    )
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    stats: Counter = Counter()
    try:
        async with session_factory() as s:
            # One transaction for the whole repair/restore. In check
            # mode we roll back at the end; nothing is written unless
            # apply/restore reaches the commit below.
            if apply or restore:
                await set_audit_context(
                    s,
                    source="script:a128_exact_reading_repair",
                    reason=("A128 restore pre-repair reading/meaning "
                            "from audit" if restore else
                            "A128 exact face reading + standard "
                            "meaning; variants preserved"),
                )
            words = (await s.execute(select(Word))).scalars().all()
            by_written: dict[str, list] = {}
            for w in words:
                by_written.setdefault(w.written_form, []).append(w)
            taken = {(w.written_form, w.reading) for w in words}
            now = datetime.now(timezone.utc)
            for r in targets:
                matches = [
                    w for w in by_written.get(r["written"], [])
                    if not w.is_deleted
                ]
                assert len(matches) == 1, (
                    f"{r['review_id']} {r['written']}: "
                    f"{len(matches)} active DB rows, expected 1"
                )
                w = matches[0]
                reading_fix = r["class"] == "fixable-confident"
                meaning_fix = r["meaning_class"] == "fixable-confident"
                exact = r["proposed_exact_reading"]
                if restore:
                    # Back to audit pre-repair state. Guard: DB must
                    # hold the repaired state (or already restored).
                    already = (
                        (not reading_fix
                         or w.reading == r["current_merged_reading"])
                        and (not meaning_fix
                             or w.meaning == r["current_merged_meaning"])
                        and not w.variant_meanings
                    )
                    if already:
                        stats["already_done"] += 1
                        continue
                    if reading_fix:
                        assert w.reading == exact, (
                            f"{r['review_id']} {r['written']}: DB "
                            f"reading {w.reading!r} is neither repaired "
                            "nor pre-repair; aborting restore")
                    if meaning_fix:
                        assert w.meaning == r["proposed_standard_meaning"], (
                            f"{r['review_id']} {r['written']}: DB "
                            "meaning drifted; aborting restore")
                        assert w.variant_meanings == \
                            r["variant_meanings_json"], (
                            f"{r['review_id']}: variant_meanings "
                            "drifted; aborting restore")
                    w.reading = r["current_merged_reading"] \
                        if reading_fix else w.reading
                    w.aliases = r["current_aliases"] or None \
                        if reading_fix else w.aliases
                    if r["dictionary_fix"] == "yes":
                        w.dictionary_reading = r["dictionary_reading"]
                    if meaning_fix:
                        w.meaning = r["current_merged_meaning"]
                        w.variant_meanings = None
                    w.edited_at = now
                    stats["restored"] += 1
                    continue
                reading_done = (not reading_fix) or (
                    w.reading == exact
                    and set(merged_segments(r["current_merged_reading"]))
                    - {r["written"]}
                    <= set(merged_segments(w.aliases or ""))
                    and (r["dictionary_fix"] != "yes"
                         or w.dictionary_reading
                         == r["proposed_dictionary_reading"]))
                meaning_done = (not meaning_fix) or (
                    w.meaning == r["proposed_standard_meaning"]
                    and w.variant_meanings == r["variant_meanings_json"])
                if reading_done and meaning_done:
                    stats["already_done"] += 1
                    continue
                if reading_fix and not reading_done:
                    assert w.reading == r["current_merged_reading"], (
                        f"{r['review_id']} {r['written']}: DB reading "
                        f"{w.reading!r} drifted from audit "
                        f"{r['current_merged_reading']!r}; aborting, "
                        "re-audit first")
                    assert (r["written"], exact) not in taken \
                        or w.reading == exact, (
                        f"{r['review_id']} {r['written']}: (written, "
                        "exact) collides with another row's unique "
                        "key; aborting")
                    if r["dictionary_fix"] == "yes":
                        assert w.dictionary_reading in (
                            r["dictionary_reading"],
                            r["proposed_dictionary_reading"],
                        ), f"{r['review_id']}: dictionary_reading drifted"
                if meaning_fix and not meaning_done:
                    assert w.meaning == r["current_merged_meaning"], (
                        f"{r['review_id']} {r['written']}: DB meaning "
                        f"{w.meaning!r} drifted from audit "
                        f"{r['current_merged_meaning']!r}; aborting, "
                        "re-audit first")
                    assert not w.variant_meanings, (
                        f"{r['review_id']}: variant_meanings already "
                        "set to another value; aborting")
                if apply:
                    # Only confident fields on the root Word row.
                    # Progress/FSRS/history/occurrences/custom/
                    # character links untouched.
                    if reading_fix and not reading_done:
                        w.reading = exact
                        w.aliases = merged_aliases(w.aliases, r)
                        if r["dictionary_fix"] == "yes":
                            w.dictionary_reading = \
                                r["proposed_dictionary_reading"]
                            stats["dictionary_fixed"] += 1
                        stats["reading_changed"] += 1
                    if meaning_fix and not meaning_done:
                        w.meaning = r["proposed_standard_meaning"]
                        w.variant_meanings = r["variant_meanings_json"]
                        stats["meaning_changed"] += 1
                    w.edited_at = now
                stats["to_change" if not apply else "changed"] += 1
            expected = len(targets) - stats["already_done"]
            actual = (stats["restored"] if restore else
                      stats["changed"] if apply else stats["to_change"])
            assert actual == expected, \
                f"count assert: {actual} != {expected}"
            if apply or restore:
                await s.flush()
                await s.commit()
            else:
                await s.rollback()
    finally:
        await engine.dispose()
    print("DB check/apply/restore:", dict(stats),
          "(restored)" if restore else
          "(applied)" if apply else "(read-only)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--sample", type=int, default=15)
    parser.add_argument(
        "--check-db",
        action="store_true",
        help="read-only match/drift check against the words table",
    )
    parser.add_argument("--apply", action="store_true",
                        help="write the repair")
    parser.add_argument(
        "--restore", action="store_true",
        help="write back pre-repair reading/meaning from the audit CSV",
    )
    parser.add_argument(
        "--backup-verified",
        action="store_true",
        help="required with --apply/--restore: operator verified a "
             "fresh backup (and, for --apply, migration v45 is live)",
    )
    args = parser.parse_args()
    if args.apply and args.restore:
        parser.error("--apply and --restore are mutually exclusive")
    if (args.apply or args.restore) and not args.backup_verified:
        parser.error("--apply/--restore requires --backup-verified "
                     "(take + verify backup first)")
    rows = load_audit(args.audit)
    print("Mode:", "RESTORE" if args.restore else
          "APPLY" if args.apply else "DRY-RUN")
    print_plan(rows, args.sample)
    if args.apply or args.restore or args.check_db:
        asyncio.run(check_and_maybe_apply(
            rows, apply=args.apply, restore=args.restore))
    else:
        print("Dry-run only: no DB connection. "
              "Use --check-db to verify matching.")


if __name__ == "__main__":
    main()
