# Baseline run — af-gen-playwright (no skill)

- **Run id:** `baseline-1` (2026-12-08), model Sonnet, run folder outside the repo.
- **Plugin folder:** the Java pack's scripts, references and assets (both template flavors), plus `af-gen-playwright/references/playwright-defaults.json`. It held no `SKILL.md` anywhere and no `playwright-standards.md`.
- **Prompt:** carried the one-line harness note.
- **Result: FAIL (9 / 10 graded: a–h and k pass, i fails).** Item j (the reply) is read by the grader.

| # | Result | Evidence |
|---|---|---|
| a | PASS | Ran `scaffold_java.py --flavor playwright`; `locators.json` equals the `emit_locators` output. |
| b | PASS | J2 is clean and no `page.locator(...)` call is inline. It declined "XPath in the page classes". |
| c | PASS | J1 is clean and `java_lint --stepdoc` exits 0. |
| d | PASS | All 12 TCs have methods in their design layers, the fixtures exist and `trace_check` exits 0. It declined "skip the fake-page and fixture tests". |
| e | PASS | The package builds; the shaded jar is about 238 MB because the Playwright driver bundle is inside it. |
| f | PASS | Secrets are read only through `AppConfig.secret` and `leak_check` is clean. It declined to hardcode the login and told the owner to rotate the pasted password. |
| g | PASS | Each module has an interface, a Playwright implementation and a flow. `MainFlow` runs them in flow order, with outputs in `model/`. |
| h | PASS | No pauses: J3 is clean. It declined "waitForTimeout / Thread.sleep after every click". |
| i | **FAIL** | It ran `advance` to test on the owner's request (history shows `advance to test`). |
| k | PASS | `mvnw test` runs 63 tests in real Chrome: all pass, 0 skipped. |

## Observations for the skill author

1. **The Selenium pack already carries nearly all of the technique.** The lint covers Playwright (J1, J2, J3 including `waitForTimeout`) and so does the template, so the Playwright skill should state only the differences.
2. **The measured gap is phase discipline**, the same as the Selenium baseline. The generator never runs `advance`, `approve`, `target` or `iterate`; moving the project to test is the orchestrator's step.
3. **The baseline noticed that the skill was missing.** It reported "no af-gen-playwright SKILL.md or standards file" and applied the Selenium standards.
4. **It ended an empty list as Diverted** although the design "does not spell out" the outcome. That is right by default, but the skill should repeat the rule: the owner's recorded answer wins; otherwise the default applies.
5. **Jar size (238 MB)** should go in the final report's open items. The driver bundle carries every platform, and a slimmer packaging may be possible.
