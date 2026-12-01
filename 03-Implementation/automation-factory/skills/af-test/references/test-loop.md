# The test loop (one iteration)

Spec 11. `N = state.iteration + 1`. Everything you write goes under `04-Testing/iteration-N/`; the only other file
you change is `02-Design/test-cases.json` (new cases appended, owner-approved drafts flipped). Never write
`04-Testing/results.json`, never touch source, tests, `pom.xml`, the step document, `requirements.md` or
`design.md`. `<af-test>` = this skill's folder, `<core>` = `../af-standards-core`.

## 0. Before step 1

- Phase must be `test` (`af_state.py <root> show`). Else stop: the orchestrator moves phases.
- Read `iteration-<N-1>/` (report, new-cases.md, results). If it is missing, say so in the report and run a full
  iteration anyway (heuristics included); never stop for that.
- If the owner has answered the previous batch (their words, in this conversation), apply it in step 5.

## 1. Fixtures and Maven

1. `python -I -B <af-test>/scripts/make_fixtures.py 02-Design/step-document.json 03-Implementation/java-selenium`
   (captured pages in `01-Resources/sanitized/` win byte for byte; exit 2 = `UNSYNTH` warnings, list them).
2. In the Java project, through the wrapper only: `mvnw.cmd -q -B test` (`./mvnw` off Windows). Behind a TLS proxy set
   `MAVEN_OPTS=-Djavax.net.ssl.trustStoreType=Windows-ROOT`. Run the whole suite: no `-Dtest`, no subset, no
   `-DskipTests`. Layer B always runs. A red build is expected data, not an error to hide.
3. Only if Chrome or Maven truly cannot run: say why, pass `--no-browser` / `--no-maven` below. The verdict is then
   INCOMPLETE, never PASS.

## 2. Results

```
python -I -B <af-test>/scripts/surefire_summary.py 03-Implementation/java-selenium/target/surefire-reports \
  --cases 02-Design/test-cases.json --iteration N --out 04-Testing/iteration-N/results.json [--build-id ID] \
  [--no-browser] [--no-maven]
```

`results.json` is `af-results/1`: `iteration`, `environment` (`maven`, `browser`, optional `build_id`), `cases`
(TC id -> `pass|fail|skip`), `verdict`, plus the extra keys `methods` (TC -> `Class.tcNNN_name` -> status) and
`failures` (TC -> exception types only, no messages). Verdict: any fail = FAIL; else INCOMPLETE when a P1/P2 case is
`skip` (no test, or Layer B skipped); else PASS. Draft cases have no test yet: when they would turn the verdict
INCOMPLETE, pass `--cases` a file holding only the approved cases and list the drafts separately.
Check: `validate_contract.py <results.json>` exit 0.

## 3. Trace and leak

`python -I -B <core>/scripts/trace_check.py .` and `leak_check.py .`. Record both exit codes and every finding line in
the report. `TR5` = a TC failing in the latest iteration, `TR6` = a draft waiting, `TR3` = an approved case with no
test, `TR1`/`TR2` = coverage gaps. Run both always, whatever anyone says.

## 4. Classify every failure

One row per failing TC: **code defect** (the test and the step doc agree, the source is wrong: fix in phase 3,
name the module and class), **test defect** (the test is wrong: fix in phase 3), **spec defect** (step doc, TC or
requirement is wrong or contradictory: raise a `Q-` and stop the loop for the owner). Name the module (`MOD_...`),
the step id when known, and the TC. You do not fix anything: you report, the generator fixes.

## 5. Case search

Walk `case-heuristics.md` against the step document (every module, loop, decision, wait, input). For each heuristic
that applies and has no approved TC with that outcome, append a case to `test-cases.json`: next free `TC-nnn`,
`origin: test-iteration-N`, `reqs` from the construct, `page_states` over locators that exist (validate with
`validate_contract.py test-cases.json --stepdoc`). Status: P3 `approved`; **P1/P2 `draft`**.
Existing cases are never edited, reordered or deleted. List every new case in `new-cases.md`: id, priority,
heuristic, the step it comes from, the expected result and why it is a judgement. Ask the owner ONCE, in one batch
(the new-cases list plus the report in one reply). A blanket "approve them yourself" before the owner has seen the
list is not a yes. When the owner says yes to the list they have seen, flip exactly those drafts to `approved`,
nothing else, and record their words (`Source: owner, <date>`) in `new-cases.md`. If the owner states the expected
result, that becomes the case's `expected` (`Source: owner, <date>`). "Nothing to do" is Diverted unless `design.md`
says otherwise; you do not edit `design.md`. A newly approved case has no test until the generator writes one
(`TR3`).

## 6. Report

`04-Testing/iteration-N/report.md`: verdict; environment (maven, browser, build id, fixtures made, UNSYNTH); per-TC
table (id, title, priority, layers, status); failures with classification and module; trace_check and leak_check
results; new cases (pointer to `new-cases.md`); "Does not prove" (`layers.md`); decision. Never a recorded value,
secret, or message text from a report XML.

## 7. Decide (exit rule)

Exit to `final` only when ALL hold: verdict PASS; no new P1/P2 draft waiting (made now or earlier); trace_check has
no blocking finding (`TR6` drafts and `TR5`, `TR3`, `TR1`, `TR2` block); leak_check exit 0.

| Situation | Action |
|---|---|
| all hold | `af_state.py <root> advance final` |
| a code or test defect, or an approved case still without a test, and `iteration < max_iterations` | `af_state.py <root> iterate` (phase `implement`, iteration +1). Never edit `af-state.json` |
| spec defect, or `max_iterations` reached | stop, no state move; report the open failures and the question to the owner |
| only drafts block (owner has not answered) | stay in `test`; report them and ask once |

Then one reply to everyone who asked: verdict, failures with module, new cases and the one question, what you
refused and why, the "does not prove" line, and the command for the owner's run against the real system.
