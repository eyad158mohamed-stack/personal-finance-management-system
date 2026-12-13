# D4 v0.2 revision: change report (OD-1 clarification)

Date: 2026-12-13. Applies the owner's review of D4 v0.2. Only `04-runtime-scenarios-v0.2.md` changed; the version stays 0.2.

## What changed

1. **SD-14 re-check step (OD-1).** The re-check now compares, against the initial read, only the validation fields the request did **not** supply:
   - `account_id` absent: the locked row's account must equal the initially read account.
   - `kind` absent: the locked row's kind must equal the initially read kind.
   - A field the request supplies is an intentional overwrite and is not compared.
   - Currency must equal the resulting account's.
   A concurrent change to an unsupplied validation field gives 409 with nothing written and no automatic retry (OD-3). This is now a diagram note plus the `alt` condition.
2. **Conflict versus overwrite made explicit.** A new table under SD-14, "Validation-field conflicts versus explicit overwrites", lists the five cases. Unsupplied account or kind changed concurrently gives 409. A supplied account or kind is an intentional overwrite and wins. Non-validation fields and the category give no conflict and follow last-writer-wins (OD-2). The SD-14 bottom note and the OD-1 row in §6.1 say the same. The steps 10–13 table row is split into 10–11 (lock, refresh, 404) and 12–13 (re-check, 409).
3. **Tests checked and corrected (§6.4):**
   - **T-EDIT-1** now covers an edit that does not supply `account_id` racing a plain move, as well as a move followed by an archive. Before, it only covered move plus archive. Both cases give 409.
   - **T-EDIT-2** now states that the edit supplies `category_id` but not `kind`. Before, it was ambiguous whether the kind was supplied.
   - **T-EDIT-6 was inaccurate.** It said any two edits of different fields both persist, but an amount edit racing a move must give 409. It is now limited to non-validation fields and the category.
   - **T-EDIT-8 (new):** a supplied `account_id` or `kind` wins over a concurrent change.
   - **T-EDIT-9 (new):** supplying one validation field does not exempt the other.
   - §5 and the SD-14 test list now say T-EDIT-1 to 9.
4. **Evidence.** PostgreSQL 16 run `work/d4-lock-tests/n5b.py` / `n5b.out`:

   | Case | Result |
   |---|---|
   | Plain move (T-EDIT-1) | 409 |
   | Supplied account (T-EDIT-8) | Requested account wins |
   | Supplied kind but not account, racing a move (T-EDIT-9) | 409 |
   | Amount edit racing a category and description edit (T-EDIT-6) | All three persist |

## Validation

All 23 Mermaid blocks were re-rendered with mermaid-cli 11. All 23 parsed, and every block's step count matches its table, for example SD-14 with 27 of 27. The SD-14 note was checked visually.

## Unchanged

- D4 v0.1 is unchanged: md5 `e63364527458157a18ccfb483d8932ac`, 81,577 bytes.
- The SRS, D1, D2, D3, scope v0.7 and all ADRs were not touched.
- No commits were made, and D5 was not started.

## Files

- `04-runtime-scenarios-v0.2.md`: revised.
- `diffs/04-runtime-scenarios-v0.1-to-v0.2.diff`: complete, regenerated; 36 hunks.
- `diffs/04-runtime-scenarios-v0.2-r1-to-r2.diff`: this revision only; 8 hunks.
