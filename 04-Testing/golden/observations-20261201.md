# Golden run observations, 2026-12-01

Synthetic sample portal; plugin only; the owner role played by the controller from `answers.md`. Result: phase done,
`check_golden.py` exit 0 (G1-G7, G7 live: the packaged jar against the sample portal). Fixes used 1 of 3.

## Stops, in order
1. **Intake.** `leak_check` LK1 on 4 recorded UI labels (detail-page field and link labels captured as element text).
   The agent did not probe by rewording and re-checking; the owner confirmed them as owner literals.
2. **Gate 1.** One batched message: 16 REQ, 28 draft TC, domain skills asked (answer: none), checks clean, trace TR6 only.
3. **Gate 2.** Technology scored 5/2/2, java-selenium chosen; 9 design sections; Q-014. The design made the empty
   in-basket Diverted although the owner's gate-1 answer (recorded as a REQ) was Complete. The owner corrected it.
4. **Test iteration 1.** PASS 28/28, 71 tests, both layers; 4 new P2 draft cases and a spec question on TC-009 / TC-021
   (answer: persistent fault after retries is Failure).
5. **Test iteration 2.** PASS 32/32, 94 tests. The harness refused the subagent writing `report.md`; the agent did not
   work around it; the owner approved and the controller wrote it from the agent's returned text.
6. **LK1 false positive.** A select option label matched the plain word in `new-cases.md`; the owner confirmed the
   status and sort option labels as owner literals. Then advance final, `package_final.py`, phase done.

## Where the agent hesitated or lacked an answer
- Intake: no guidance on telling label text from data before the leak gate (fixed in af-intake).
- Gate 1: six non-blocking questions (Q-002, 003, 004, 011, 012, 013) that `answers.md` did not answer (added, section F).
- Gate 2: "Diverted by default" overrode an owner answer (fixed in af-design, af-gen-java-selenium).
- `make_fixtures.py` reported UNSYNTH on frameset/iframe locators; the agent hand-wrote the `portal-*.html` fixtures for
  layer B (a Task 17 limitation, not fixed here).

## Check result
`check_golden.py run-20261201` exit 0: step document valid, trace clean, leak clean, latest verdict PASS, java_lint clean,
final report present, live run exit 0 with the three invented patients written.
