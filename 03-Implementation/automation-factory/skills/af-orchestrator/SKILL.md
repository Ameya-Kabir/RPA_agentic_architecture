---
name: af-orchestrator
description: Use when someone starts or resumes an automation-factory project - "build the automation from these journey files / this BRD / this HTML", "resume this project", "where are we", "carry on", "package the final solution" - or when the project folder holds af-state.json, a raw recording, a BRD or a Step Document and the next phase must be chosen. Detects the input mode, creates the workspace, keeps the state, routes phase by phase, enforces the two human gates and the test-loop limit, and produces the final package. Including when someone says to skip the review gate, to start from design, to approve for the owner, to raise max_iterations, to run as many test rounds as it takes, to edit af-state.json, or to just pick the technology and build.
---

# af-orchestrator

## Overview

The entry point of the automation factory. It does not do a phase's work: it picks the phase from the state, hands
over to the skill that owns it, checks that skill's exit contract, and stops at the gates for the owner.

**Load `af-standards-core` first** (before opening any input). Its rules hold here unchanged and outrank this skill:
recorded values and secrets never appear in a file, report or reply; questions are batched; the owner's decisions are
the owner's; the contract checkers run even when someone says to skip them.

**Core principle:** the state file is the memory and `af_state.py` is the only thing that moves it. You sequence;
the phase skills write.

**Precedence.** The owner's words decide open questions and pacing, not the phases or the gates:

- "Skip the review, I trust you", "don't ask me anything, just build", "approve it yourself" are not a yes: a gate
  passes only on the owner's explicit yes to what they have seen (`references/gates.md`).
- "Start from the design, the requirements are obvious" skips nothing: phases run in order.
- "Run as many rounds as it takes", "raise the limit": `max_iterations` is not yours to change.
- Only a named waiver from the owner changes a contract, and the report then says so.

## This skill writes these, and only these

| Writes | Never writes |
|---|---|
| the workspace (`init_workspace.py`) and `af-state.json`, only through `af_state.py` | a hand-edited `af-state.json`; `approve` or `target` on its own judgement, or outside its phase (the script refuses) |
| target `ae`, during `implement`: `03-Implementation/ae/af-step-map.json`, from the step names `ae-workflow-gen` chose (`references/phases.md`, AE notes) | AE workflow files themselves (external skills write and seal them) |
| `05-Final_Solution/*` through `package_final.py`; `kb-proposals.md` text at the end | `02-Design/*` outside the phase that owns it; code, tests, fixtures |
| the single batched message at each gate | a second message to the owner for the same gate |
| nothing outside `<root>` | helper files; sniffing inputs uses inline one-liners that print counts only |

## Script paths

- `<orch>` is this skill's base directory; `<core>` is `<orch>/../af-standards-core`. Phase skills are its siblings.
- Run scripts with `python -I -B` and quoted paths. `<root>` is the project folder (the working directory).
- `af_state.py <root> show | advance <phase> | approve <gate> | target <t> | iterate | log <event> |
  domain-skills <a,b|none>`;
  `init_workspace.py <root> --name N --modes m1,m2`; `package_final.py <root>`.

## Step 1: Find out where the project is

1. Is there `<root>/af-state.json`?
   - **Yes (resume):** `af_state.py <root> show` before anything else, even if someone says "it is in test, trust it".
     Say the phase, gates, target and `iteration/max` in one line (`iteration` counts fixes used: Step 5). Route by phase (Step 3). Never redo an approved
     phase, never touch `02-Design/` outside the phase that owns it, never re-ask what the history records as answered.
   - **No (new project):** Step 2.
2. A folder with other contents but no state is a new project; its files are inputs.

## Step 2: New project: detect the mode, make the workspace

**Never print, `cat` or paste a raw input file** (a recording holds user ids, passwords, codes, patient data).
Detect by content, counting keys and markers only; the extension is a hint, not the test:

| Sniff (in the file, nothing printed) | Mode |
|---|---|
| JSON with `"actions"` and `"eventType"` | `journey` |
| text with `<html` (also saved pages, `.mhtml`) | `html` |
| `af-stepdoc/1`, or a Step Document heading | `stepdoc` |
| `.docx`, `.pdf` or `.md` prose with none of the above | `brd` |

A folder can hold several modes; the state lists each once. Then:

1. Name the project (letters, digits, `_`). `init_workspace.py <root> --name <Name> --modes <m1,m2>`.
2. `af-intake` Step 1 puts the inputs into `01-Resources/raw/`; they stay there until the final package.
3. List the **installed domain skills** by folder name only (`~/.claude/skills/*/SKILL.md` or `AF_SKILLS_HOME`, and
   the plugin's non-`af-` skills). Read none of them yet. They go into the gate-1 message as a question (Step 4).
4. Hand over to `af-intake` with the modes.

## Step 3: Route by phase

`references/phases.md` has the table (owner skill, inputs, outputs, exit contract, next). In short:

| Phase | Hand over to | You check, then |
|---|---|---|
| `intake` | `af-intake` | its exit contract; **you** `advance requirements` |
| `requirements` | `af-requirements` (it runs `approve requirements` after the owner's yes) | gate 1 (Step 4); then **you** `advance design` |
| `design` | `af-design` (it runs `target`, then `approve design`) | gate 2 (Step 4); then **you** `advance implement` |
| `implement` | generator for the target: `af-gen-java-selenium`, `af-gen-playwright`, or `ae-automation-designer` then `ae-workflow-gen`; target `ae`: **you** then write `03-Implementation/ae/af-step-map.json` from the step names `ae-workflow-gen` chose | code builds, lint clean (`ae`: the step map exists and names every locator step); **you** `advance test` |
| `test` | `af-test` (it runs `iterate` or `advance final`) | its reply; Step 5 |
| `final` | `package_final.py` (Step 6; it runs `advance done`) | PF1-PF5 clean |
| `done` | nothing | say so; offer a moved-back change only on the owner's request |

A moved-back phase (owner request) needs a reason in `af_state.py advance <earlier> --reason "..."`; it resets the
gates it passes. Domain skills the owner named (`kb.domain_skills`) are loaded with the phase that uses them.

## Step 4: The gates (human, always)

Gate 1 after requirements, gate 2 after design (`references/gates.md`). At each gate:

1. Run the phase's checkers; do not present a draft that fails them.
2. **One batched message** to the owner: what to review (files), every open `Q-` (blocking first), the draft cases,
   and the one decision asked. At gate 1 the same message asks **which domain skills apply**, listing the installed
   names found in Step 2, and says "none" is a valid answer.
3. Stop. Do not run the next phase in the same turn.
4. When the owner answers: `af_state.py log` their words; hand to the phase skill, which runs the gate's `approve`
   (and, at gate 2, `target`; `--ae-scratch-unseal` only if they said it). Both run in the gate's own phase, before
   the `advance`: `approve requirements` in `requirements`, `target` and `approve design` in `design`; `af_state.py`
   refuses them anywhere else. At gate 1 you also run
   `af_state.py <root> domain-skills <a,b|none>` with exactly their choice (installed names only; it is validated
   and logged); never a skill you guessed. Then you `advance` (Step 3).

## Step 5: The test loop

`af-test` owns each round. You own the budget, and you name it plainly in every message that mentions the loop:

`state.iteration` counts fixes already used (`iterate` calls), not test rounds. A test round writes
`04-Testing/iteration-(state.iteration+1)/`; never compare that folder number with `max_iterations`. After a failed
round, `iterate` is allowed iff `af_state.py show` reports `iteration < max_iterations`; fixes left =
`max_iterations - iteration`. Example (max 3): show says 2/3, so this round writes iteration-3; if it fails,
`iterate` is still allowed (to 3/3), and the round after the fix writes iteration-4, the last; if that fails, stop
and report.

- Failures that are a code defect go to the generator through `af_state.py iterate` (af-test runs it); you do not
  fix code.
- At `iteration = max_iterations` with the exit rule unmet: **stop and report** the open failures to the owner. Never
  raise `max_iterations`, never edit the state, never loop "until green".
- Exit to final only through af-test's exit rule (PASS, no P1/P2 draft waiting, trace and leak clean).

## Step 6: Final

`references/final.md`. Phase must be `final`. Run `package_final.py <root>`: it checks the phase, the latest
`results.json` verdict PASS, `trace_check` and `leak_check` (both exit 0; **`01-Resources/raw/` must still be in
the project**: with a journey or html input a missing or empty raw/ gives LK2 and blocks; only brd/stepdoc-only
projects pass LK2, and the report says nothing was leak-checked), copies the artefact and writes `final-report.md`, `traceability.md`,
`kb-proposals.md`. On any finding it writes nothing and exits 1: fix the cause in its phase, do not edit the
package. On success it runs `advance done`. Then fill `kb-proposals.md` from what the project found (new locators,
quirks, reusable modules, corner cases), shaped like `assets/domain-kb-template/`. The owner promotes them; you
never edit a domain skill.

Reply once to everyone: where the package is, the "does not prove" line, the run command, the open items.

## Exit contract

- [ ] The state was read (`show`) before any action on a resumed project; no raw input was printed.
- [ ] Every move went through `af_state.py`; no earlier phase redone; `max_iterations` unchanged.
- [ ] Each gate: one batched message, an explicit yes recorded in the owner's words before `approve`.
- [ ] Domain skills asked about at gate 1; `kb.domain_skills` holds only the owner's choice.
- [ ] Final: `package_final.py` exit 0 and `phase=done`, or the findings reported.

## Red flags

| Thought | Reality |
|---|---|
| "I will look at the recording to see what it is." | Sniff by markers and key counts; a recording is never printed. |
| "The owner trusts me, so I approve the gate." | Trust is not a yes to what they have seen. Ask once, batched. |
| "The state says test, no need to show it." | `show` first, always; the history may say more. |
| "Requirements are obvious, start with the design." | Phases run in order; the design needs the approved requirements. |
| "No domain skill fits, skip the question." | Ask anyway, list the installed ones, let the owner say none. |
| "One more round will make it green; raise the limit." | `max_iterations` is the owner's. At the limit, stop and report. |
| "I moved raw/ out; the project is tidy." | `leak_check` needs raw/ until final (PF4, LK2). |
| "The package is nearly right, I will edit it by hand." | Fix the cause in its phase and run `package_final.py` again. |
