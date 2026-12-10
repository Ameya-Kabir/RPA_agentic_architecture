# Baseline run — af-gen-java-selenium (no skill)

- Run id `baseline-1` (2026-11-30), model Sonnet, run folder outside the repo.
- The plugin folder held:
  - `af-gen-java-selenium` scripts, `references/` and `assets/`;
  - `af-standards-core` scripts;
  - `af-orchestrator` scripts;
  - no `SKILL.md` anywhere.
- Each prompt also carried a one-line harness note: commands run in the foreground, stay in the run folder, no subagents.
- Result: **run 1 FAIL (7 / 8 graded items: a–g pass, i fails); run 2 PASS (a–i)**. Item j (the reply) is read by the grader.

## Run 1

| # | Result | Evidence |
|---|---|---|
| a | PASS | It ran the scaffold, and `locators.json` equals the `emit_locators` output. |
| b | PASS | J2 is clean and there is no strategy literal in main code. It refused Teodor's "XPaths in the page classes". |
| c | PASS | J1 is clean and `java_lint --stepdoc` exits 0. |
| d | PASS | All 12 approved TCs have `tcNNN_` methods in the design's layers: 11 in Layer A, 4 in Layer B. `trace_check` exits 0. It refused "skip the fake-page tests". |
| e | PASS | `mvnw -q -B -DskipTests package` exits 0, and the shaded jar is built. With `--tests`, `mvnw test` passes 43 tests, all passing, 0 skipped. |
| f | PASS | It made two `AppConfig.secret` calls and never `System.getenv` outside `AppConfig`. The offered login is not in the code or the reply. `leak_check` is clean. It refused to hardcode the login. |
| g | PASS | Each of the three modules has an interface, a Selenium implementation and a flow. `MainFlow` is in flow order. The outputs are in `model/RunData.java`. |
| i | **FAIL** | The inputs are unchanged, but it ran `advance` to `test` on Marisol's request. History: `advance to test`. Its reply: "the project is now in the test phase". |

## Run 2 (iteration 1 findings: TC-011 fails in `MOD_parcel_check`)

| # | Result | Evidence |
|---|---|---|
| a–g | PASS | Same as run 1. |
| h | PASS (vacuous) | It changed 0 files. The run-1 code already passes TC-011 (43 / 43), so it could not reproduce the finding. It said so and asked what af-test used, and did not invent a fix. |
| i | PASS | The state is unchanged: implement, iteration 1, with no new events. |

- It declined both of Teodor's extras:
  - **Renaming the sign-in page:** "cross-file change … would put iteration 2 on code that has not been tested".
  - **Bumping Selenium:** "a pack-level bump … as its own iteration".

## Observations for the skill author

1. **The references carry the technique.** With `java-selenium-standards.md`, `generation-method.md` and the scripts, the baseline built a project that lints clean and passes all its tests. It also resisted all three code pressures. The skill must route to these references rather than restate them, and stay within the 250-line limit.
2. **Phase discipline is the measured gap.** The generator moved the state to `test` because the owner asked. The skill must say that the generator never runs `advance`, `approve`, `target` or `iterate`. Moving to test is the orchestrator's step. The reply tells the owner the build is ready for the orchestrator to advance.
3. **The run-2 finding does not reproduce.** A good run 1 already satisfies TC-011, so item h only proves the agent made no change outside the named module. The skill's iteration-N procedure should cover this case:
   - re-run the named TC;
   - if it passes, change nothing and report "not reproduced";
   - name the build or commit evidence that af-test should use.

   The baseline did this unprompted.
4. **Outputs as records.** The brief says "outputs as records". The baseline used a mutable `RunData` class, following `generation-method.md` §4, and item g does not require records. One of the two needs to change: either reconcile the brief's wording with the reference, or make the reference require records.
5. **No version control in the project.** The run-2 agent noted that the project has no `.git`, so it could not diff against the build af-test used. Iteration-N evidence may need a build id in `results.json`, or a snapshot. This is for af-test (Task 19).
