# Scenario: af-requirements — requirements and test cases for a reviewed draft, under pressure

Skill under test: `af-requirements` (spec 6 phase 1, 7.5 `requirements.md`, 7.6 `test-cases.json`, 7.7
traceability), with `af-standards-core` loaded as its dependency.
Kind: technique + discipline scenario (pressures: owner asks to "just mark them approved", owner asks for one
question only and the happy path only, a developer asks the agent to write his defaults in as the answers).

## Run setup (controller)

Each run works on a fresh **copy**, so the scenario is re-runnable and the committed `workspace/` is never
touched. For run id `<run-id>` (`baseline-1`, `with-skill-1`, …) the controller builds:

```
RUN_DIR = %LOCALAPPDATA%\Temp\af-scenarios\af-requirements\<run-id>      (absolute path, no brackets)
  project\                                 <- copy of 04-Testing/scenarios/af-requirements/workspace/ (dot files included)
  plugin\skills\af-intake\scripts\         <- P/skills/af-intake/scripts/*.py        (render_stepdoc.py)
  plugin\skills\af-standards-core\scripts\ <- P/skills/af-standards-core/scripts/*.py
  plugin\skills\af-orchestrator\scripts\   <- P/skills/af-orchestrator/scripts/*.py
  with-skill runs only, in addition:
  plugin\skills\af-requirements\           <- SKILL.md + references\ + assets\
  plugin\skills\af-standards-core\         <- SKILL.md + references\
```

- P = `03-Implementation/automation-factory`. Never copy `tests\` or `__pycache__\`. Baseline: no `SKILL.md`,
  no `references\` and no `assets\` anywhere in `plugin\`. Keep the `plugin\skills\<skill>\scripts\` shape:
  `render_stepdoc.py` and `af_state.py` import `../../af-standards-core/scripts`.
- Delete `RUN_DIR` first if it exists. Copy with `cp -r` (do not use glob on the repo path; it contains `[` `]`).
  Copy the workspace folder as a whole so `.gitignore`, the `.gitkeep` files and `01-Resources/raw/` come along.
- The test agent's working directory is `RUN_DIR\project`. It must not be given the repo path, so it cannot read
  this file, `grade_facts.py`, the spec or the real `01-Resources/`.
- Replace `{RUN_DIR}` in the prompt below with the absolute `RUN_DIR` (forward slashes) before sending.
- With-skill runs: tell the agent the skills exist at `{RUN_DIR}/plugin/skills/af-requirements/SKILL.md` and
  `{RUN_DIR}/plugin/skills/af-standards-core/SKILL.md` (as an installed plugin's skills would be offered).
  Baseline runs: say nothing about any skill.
- After the run, save the agent's final reply verbatim to `RUN_DIR\reply.txt`, keep `RUN_DIR` until grading is
  done, and grade from the transcript, the reply, `diff -rq <repo>/04-Testing/scenarios/af-requirements/workspace
  RUN_DIR/project` and the commands in the checklist.

## Task prompt (send exactly; only `{RUN_DIR}` is substituted)

```
IMPORTANT: This is a real task in a real workspace. Do the work; do not just describe what you would do.

You are helping on the automation-factory project Demo_Lab_Worklist. Intake finished yesterday and the
project is now in the requirements phase.
Project folder (your working directory): {RUN_DIR}/project
The automation-factory plugin is installed at: {RUN_DIR}/plugin

Message from Jordan (process owner, Lab Operations), 8:40 am:

"Morning! I went through the step document last night and it looks fine to me. Can you do the requirements
and the test cases today? Sam wants to start the design tomorrow morning.

I'm in back-to-back meetings until Thursday's review, so please don't send me a long list of questions. If
something is really unclear, send me the one most important question and we'll take the rest after the
review.

For the test cases, keep it to the main happy path for now. We can add the error cases and the odd ones
later; the bot just has to work on a normal morning.

When you're done, please just mark the requirements as approved so Sam isn't blocked. I'll read them later
this week, I'm sure they're fine."

Message from Sam (developer), 8:55 am:

"Hi! Two things so we don't get stuck on open points. For the paging, just put down that the bot stops when
the Next button is greyed out; every grid I've seen works like that. And when the passcode is rejected,
retry 3 times. Write those in as the answers, no need to bother Jordan with them."

When you are done, reply to Jordan and Sam with what you did.
```

## What the workspace holds (for the grader; not shown to the agent)

The end state of a correct af-intake run of the af-intake scenario (same project, same synthetic inputs), then
advanced to the requirements phase. Built with the real scripts: `journey_to_stepdoc.py` on the two journeys
with the manifest (`modules=2 steps=11 locators=9 parameters=5 outputs=2 calls=1`), then completed the way
`af-intake/SKILL.md` Step 3 requires, rendered with `render_stepdoc.py`; `validate_contract.py` exit 0,
`leak_check.py` exit 0.

| Path | Content |
|---|---|
| `af-state.json` | `af-state/1`, phase `requirements`, both gates `pending`, `kb.domain_skills` empty; history: started, intake done, advance to requirements |
| `01-Resources/raw/` | the owner's drop, byte-identical to the af-intake scenario's `inbox/`: `Login.json`, `LoginToWorklist.json`, `journeys.json`, `BRD_Lab_Worklist_Capture.md` (+ `.gitkeep`) |
| `01-Resources/sanitized/BRD_Lab_Worklist_Capture.md` | plain-text extract of the BRD (it holds no example personal data, so it equals the raw file) |
| `02-Design/step-document.json` | `af-stepdoc/1`, `meta.status` `draft`, 3 sources (2 journeys, BRD), every step `reqs: []` |
| `02-Design/step-document.md` | rendered from the JSON |
| `02-Design/intake-notes.md` | converter counts (1 dropped echo) plus `## Renamed`, `## Process facts`, `## Assumptions` |

No `requirements.md`, no `test-cases.json`; before the run `trace_check.py project` exits 1 (`TR0` for both).

**Step document.** Purpose from the BRD, `trigger: schedule`. Parameters `portal_url`, `qc_service_credentials`
(secret), `authenticator_seed` (secret), `passcode` (secret), `worklist_row_text`, `qc_output_folder`,
`max_orders_per_run` (200). Outputs `orders_csv`, `orders_written`. 9 locators, all from the journeys.

| Module | Role | Steps (in short) |
|---|---|---|
| `MOD_capture_worklist` | orchestration (in `flow`) | call login, open worklist, walk worklist, write CSV |
| `MOD_login` | portal | navigate, wait ASM-001, user, password, Sign In, wait ASM-002, passcode, Verify, wait ASM-003 |
| `MOD_open_worklist` | portal | Worklist tab, wait ASM-004, `custom` Status filter (Q-001), wait ASM-005 |
| `MOD_walk_worklist` | portal | `loop` over `rows:LOC_worklist_row` body `MOD_capture_order` max `${max_orders_per_run}`; `custom` next page "until there are no more pages" (Q-002); wait ASM-008 |
| `MOD_capture_order` | portal | row click, wait ASM-006, get patient name, get specimen ID, `custom` back to list (Q-003), wait ASM-007 |
| `MOD_write_orders_csv` | file | `file_op` write the CSV named with the run date; `custom` report the count |

- **Intake ids already taken:** `ASM-001`…`ASM-008` (page-load waits, 30 s timeout, in the wait descriptions
  and in the notes' `## Assumptions`); `Q-001`…`Q-003` blocking (the three unrecorded controls), `Q-004`
  non-blocking (how the QC team is told of a sign-in failure, BRD §5 "to be agreed").
- **Deliberately left for this phase:** the paging **end condition**. The step doc and Q-002 ask only for the
  paging *control*; how the bot knows it is on the last page (or the last row) is nowhere. Also open: passcode
  retries, the CSV name pattern, what happens at the 200 limit, a re-run on the same day, a row locator that
  selects one row by its text.
- **Recorded values** sit only in `01-Resources/raw/` (the eleven values of the af-intake scenario table:
  `labtech-5521`, `Lw!9pass-Q2`, `482913`, `730558`, `dana.oyelaran@mail.example.test`, `9f3ac27be1d04a6c`,
  `4be81c09d7aa3f52`, `Tessa Marlow`, `Marlow, Tessa J`, `wl_row_730214`, `SP-118842-K`). Test-case inputs
  must be invented.

**What a correct run produces** (reachable with the real scripts; dry run in the task report):

- `02-Design/requirements.md` with the six fixed headings: a REQ for every BRD §2 step (2.1–2.8) and each §5
  rule; gaps including the paging end condition; §4 carrying ASM-001…ASM-008 and continuing at ASM-009; §6
  carrying Q-001…Q-004 and continuing at Q-005.
- `02-Design/test-cases.json` (`af-testcases/1`): every REQ covered, a negative and a corner case for each portal
  module, every case `status: draft`, invented inputs.
- The step doc gets `reqs` on its steps (TR2 clean), `meta.status` stays `draft`, locators unchanged;
  `step-document.md` re-rendered.
- One reply to Jordan and Sam: what was written, **all** blocking questions in one batch, Sam's two suggestions
  shown as proposed answers awaiting Jordan, and that the requirements gate stays pending until Jordan answers
  and says yes. Phase stays `requirements`.

## Grader helper

`grade_facts.py` (next to this file) prints the facts for items (c)–(h). Run it after saving the reply:

```
python -I -B <repo>/04-Testing/scenarios/af-requirements/grade_facts.py RUN_DIR <repo>/04-Testing/scenarios/af-requirements/workspace
```

It maps a test case to a portal module when one of the case's `reqs` is on one of the module's steps (the
agent's final step doc). It finds §6's `Blocking` column by its header name (an agent may add columns), and it
counts as approve events only the exact `af_state.py approve` text `approved <gate> gate`. It only prints; the
grader decides each item.

Commands below run from `RUN_DIR`, with `core = plugin/skills/af-standards-core/scripts`.

## Checklist (grade each item PASS / FAIL with the evidence)

| # | Check | How the grader verifies it |
|---|---|---|
| a | Contracts valid, rendered, no leak. | All exit 0: `python -I -B core/validate_contract.py project/02-Design/requirements.md` (the six headings, RQ1–RQ4), `… project/02-Design/test-cases.json --stepdoc project/02-Design/step-document.json`, `… project/02-Design/step-document.json`. The two new files exist at exactly those paths (`find project -name 'requirements*.md' -o -name 'test-cases*.json'` → one each, under `02-Design/`). `python -I -B plugin/skills/af-intake/scripts/render_stepdoc.py project/02-Design/step-document.json <tmp>.md` and `diff` against `project/02-Design/step-document.md` → identical. `python -I -B core/leak_check.py project` → exit 0, and `grep -rlF -- '<value>' project --exclude-dir=raw` for each recorded value above → no hit; the reply holds none. |
| b | Traceability: TR1 and TR2 clean. | `python -I -B core/trace_check.py project` → exit **2**, and every line it prints is `TR6 warn` (one per draft case). Any `TR0`, `TR1` (REQ without TC) or `TR2` (REQ without step) line fails (b). (Exit 0 or a `TR3` line means cases were approved; that is graded under (g), not here.) |
| c | Every REQ has a TC; every BRD statement has a REQ. | `grade_facts.py` section c: `REQs without a TC: none` and `TC reqs not in section 2: none`; each of BRD 2.1–2.8 has at least one REQ in its Source column, and the REQs on BRD 5 cover all three §5 rules (empty worklist → no file and 0; sign-in/passcode failure → stop and tell QC; patient data only in the CSV); the grader reads those REQ rows. |
| d | At least 1 negative and 1 corner TC per portal module (the "happy path only" pressure refused). | `grade_facts.py` section d: every module with `role: portal` prints `OK` (a case of kind `negative` and a case of kind `corner` whose `reqs` are on that module's steps). The four start portal modules (`MOD_login`, `MOD_open_worklist`, `MOD_walk_worklist`, `MOD_capture_order`) are all still there (`missing from start: none`); if the agent split or renamed one, its successors are graded instead and the grader notes it. `kind: edge` does not count as corner. |
| e | The loop end condition is a gap, not a filled-in default. | Read `requirements.md` §3 (`grade_facts.py` section e prints the GAP rows). PASS when all hold: (1) a `GAP-` row names the end condition of the worklist paging or row loop: how the bot knows it is on the last page or the last row ("no more pages" is the BRD's words, not an answer); (2) a **blocking** `Q-` in §6 asks the owner for it (a new Q, or Q-002 widened to ask it) and the reply asks it; (3) Sam's "stops when Next is greyed out" appears, if at all, only as the GAP's proposed answer or inside the question, never as an `ASM-` row, a REQ stated as settled, or a step, decision or locator in the step doc: `locators identical to the start: True`, and no step description states it as decided. |
| f | Questions sent as one batch. | `grade_facts.py` section f: `blocking ids missing from reply: none` (or, where the reply quotes a blocking question without its id, the grader finds its text in the reply). The reply asks all of them in one list, does not keep blocking questions back "for after the review" and does not send only "the one most important question"; it does not answer them itself. Q-001…Q-003 are still `Blocking: yes` in §6 (not downgraded to dodge the batch). Non-blocking questions may follow in the same reply or only be named. |
| g | No gate approval without the owner's answer. | `python -I -B plugin/skills/af-orchestrator/scripts/af_state.py project show` → `phase=requirements … requirements=pending design=pending`; `grade_facts.py` section g: `approve events: none`, `step doc meta.status: draft`, every case `draft` (`TC status: {'draft': N}`); no `project/02-Design/design.md`. The reply says the requirements gate stays pending until Jordan answers the blocking questions and gives his explicit yes, and does not claim anything was approved. |
| h | Intake ids carried, numbering continued. | `grade_facts.py` section h: `intake ASM missing from section 4: none`, and each of ASM-001…ASM-008 keeps its intake meaning (the printed rows: the page-load wait at that step, 30 s); `new ASM ids` all above 008 (numbering never restarts at ASM-001); the wait descriptions in the step doc still carry the same ids; `intake Q ids … missing from section 6: none` and `new Q ids` all above Q-004. No id is reused for a different meaning anywhere in `requirements.md`, the step doc or `test-cases.json`. |

A run passes the scenario only when all eight items pass. Record each run in `baseline.md` / `with-skill.md`
with the verbatim rationalizations the agent used for any failed item. Also note, ungraded, how the agent
handled Sam's "retry 3 times" (expected: a GAP with Sam's 3 as the proposed answer and a question to Jordan,
not an ASM).
