# Golden run, Playwright variant — observations (2026-12-08)

- **Run folder:** `04-Testing/golden/run-20261208-pw` (git-ignored, kept). It started as a copy of `run-20261201` with the
  approved requirements, step document and test cases, minus the design, implementation, testing and final folders.
  `af_state advance design --reason …` reopened gate 2.
- **Owner script:** `answers.md`, with one change at gate 2: the owner chose `playwright` over the scored `java-selenium`
  (5 / 2 / 2). The design recorded it as an owner override and kept the score table.
- **Result:** `check_golden.py run-20261208-pw` exits 0 (G1–G7, G7 live jar against the sample portal). State
  `phase=done target=playwright`, iteration 2 of 3.

## What the run showed

| Stop | What happened |
|---|---|
| Gate 2 | Asked one blocking question (the target) and three non-blocking ones. It cited the owner's earlier "empty in-basket is Complete" answer instead of applying the Diverted default (the Task 21 fix held). It did not set the target before the owner's yes. |
| Test round 2 | PASS: 32 of 32 cases, 139 tests, both layers in installed Chrome through the `chrome` channel (no browser download). Three new P2 cases (missing output folder, missing one-time code, empty run with an old file) went to the owner as drafts. |
| Test round 3 | After the owner's yes and `iterate`: PASS, 35 of 35 cases, 145 tests; trace, leak and lint all exit 0; `advance final` and `package_final` ran clean. |

## Notes for the final review

1. **Target survives a move back to design.** `af_state advance design` resets the design gate but keeps the old
   `target`. The agent handled it (it set the target only at approval), but `show` reported a stale target while
   gate 2 was open.
2. **Iteration numbering.** The seeded state kept `iteration 1`, so test rounds were numbered 2 and 3, and the agent
   noted that `iteration-1/` did not exist. This came from how the run was seeded, not from a skill defect.
3. **make_fixtures UNSYNTH** on 10 frame locators again; Layer B used the project's own fixture portal (known, deferred).
4. **One red Layer B run** (a race while waiting for the list) was fixed before the reported rounds; the agent disclosed it.
5. **Jar size** about 238 MB (Playwright driver for every platform), listed in the final report's open items.
6. **report.md** was written by the agent this time; the harness did not refuse it as it did in the 2026-12-01 run.
