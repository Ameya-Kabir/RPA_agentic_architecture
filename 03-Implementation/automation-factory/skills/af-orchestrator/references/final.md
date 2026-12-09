# Final package

`python -I -B <orch>/scripts/package_final.py <root>`. Run it when `af_state.py show` says phase `final` (af-test's
exit rule moved it there).

## What it checks (all must be clean, else nothing is written and the exit is 1)

| Code | Finding | Fix it in |
|---|---|---|
| `PF1` | state is not `final`, or `af-state.json` cannot be read | the loop: finish `af-test`, do not edit the state |
| `PF2` | latest `04-Testing/iteration-<highest N>/results.json` is missing or its verdict is not `PASS` (an older PASS does not count) | `af-test` / the generator |
| `PF3` | `trace_check` reports anything (errors and `TR6` drafts alike); only codes are shown | the phase that owns the cause: requirements (drafts, TR1/2), generator (TR3/4), test (TR5) |
| `PF4` | `leak_check` reports anything. `LK2` (no recorded values to check against) blocks when the input modes include `journey` or `html` (`raw/` was removed or is empty: restore it from the owner's inputs); it is accepted when the modes are only `brd` and/or `stepdoc` (the report then says "Leak check: nothing checked (no journey or page)"). Any other code: remove the leaked value from the file named |
| `PF5` | no artefact | java-selenium / playwright: shaded jar `03-Implementation/<target>/target/<artifactId>-<version>.jar` (or `*-all.jar`; `original-*` never counts): run `mvnw -q -B -DskipTests package`. `ae`: `03-Implementation/ae/` missing or empty |

Findings print as `<CODE> <severity> <path>: <message>`, codes and counts only, never file content or values.

## What it writes (inside `05-Final_Solution/` only)

- The artefact: the shaded jar, or the folder `ae/` copied whole.
- `final-report.md`, from `assets/final-report-template.md`: summary, technology decision (target, pointer to
  `design.md`), modules, the test-case table with results, **Environment** (the results' `environment` keys: maven,
  browser, build id, and for AE ae_simulation and scripts_run), **Does not prove** (the rows of
  `af-test/references/layers.md` of the layers that ran, verbatim, plus the closing line; a layer the environment says
  did not run gets no row), how to run, open items, package contents.
- `traceability.md`: REQ, TC, step ids, test method (`Class.tcNNN_name`), result.
- `kb-proposals.md`: empty sections New locators, Quirks, Reusable modules, Corner cases.

## Run commands in the report

- Standalone (java-selenium, playwright): `java -jar <jar> --config <properties file>`; secrets from the `AF_*`
  environment variables; exit codes 0 Complete, 2 Diverted, 1 Failure.
- From AE: a documented placeholder (a Shell/Process step running the same command). It is not generated or tested;
  say so.
- Target `ae`: import `ae/` into Process Studio and run the main process; the back-end simulation ran in `af-test`.
- Nothing here ran against the real system. The owner runs it there (UAT first).

## After the script

1. On success it already ran `af_state.py advance done` (the CLI only; `package()` never moves the state).
2. Fill `kb-proposals.md` from the project: new locators (strategy lists, frame paths, no values), quirks, reusable
   modules (name, parameters, role), corner cases the loop found. Same shape as `assets/domain-kb-template/`
   (`SKILL.md`, `references/overview.md`, `ui-reference.md`, `playbook.md`, `module_catalog.md`). No recorded value.
3. Reply once to everyone who asked: package location, verdict, "does not prove", the run command, open items.
4. The owner decides what goes into a domain skill. Never edit one yourself.
