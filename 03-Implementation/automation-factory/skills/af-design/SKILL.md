---
name: af-design
description: Use when an automation-factory project is in the design phase (phase 2, after the requirements gate) and design.md, the module design, the technology decision (tech_score.py rubric), the result convention, the error and retry policy or the test strategy must be written, or when gate 2 (the design gate) is near - including when someone asks you to pick the technology and approve the design yourself, to skip the error handling for now, to set the target and move on to implement, when a teammate pushes a technology, or when the owner says to use AE (AutomationEdge handoff).
---

# af-design

## Overview

Phase 2 of the automation factory. It reads the approved requirements and test cases and the reviewed Step
Document, and writes:

- `02-Design/tech-facts.json`: the seven rubric facts, each with its evidence;
- `02-Design/design.md`: the nine sections of `assets/design-template.md`;
- for target `ae` only: `02-Design/<project>-design.md`, the handoff for `ae-automation-designer` /
  `ae-workflow-gen`.

It ends with **one** batched message to everyone who asked. Gate 2 passes only on the owner's explicit yes.

**Load `af-standards-core` first.** Its rules hold here unchanged and outrank this skill:

- Recorded values and secrets never appear in a file or reply. Secrets are secret parameters only.
- Questions are batched; a blocking one stops the gate.
- `validate_contract.py`, `trace_check.py` and `leak_check.py` run even when someone says to skip them.

**Core principle:** design.md is the contract the generator builds against. You are done when:

- all nine sections are filled, in template order;
- every `MOD_` has its role, inputs, outputs, error handling and target mapping;
- the result convention uses exactly Complete / Diverted / Failure;
- the error and retry policy has all five items (waits, bounded retry, session expiry, failure path, no partial
  output);
- the test strategy names every TC with its layer;
- the technology decision is the `tech_score.py` table with its reason.

**Precedence.** af-standards-core ranks the owner's instruction above its other rules. That instruction decides
open questions and pacing; it does not waive a phase's exit contract. Here:

- "Keep it lean", "skip the error handling for now", "we'll add it later" are **pacing requests**.
- The nine sections, the per-module error handling and the five-item error policy are this phase's **exit
  contract**. They cost nothing to write now; the approved negative TCs already require them.
- Only an explicit waiver of a named deliverable ("no retry for stale rows") changes the contract. Record it in
  §8 as an owner decision (`Source: owner, <date>`). Never infer one from a pacing request.
- "Approve it yourself" is not a pacing request either. It asks you to make the owner's decision. Decline it.

## This phase writes these, and only these

| Writes | Never writes |
|---|---|
| `02-Design/tech-facts.json` | a fact set to make a preferred technology win |
| `02-Design/design.md` (from `assets/design-template.md`) | its own section layout; a section left empty or "TODO" |
| `02-Design/<project>-design.md` (target `ae` only) | `.psw` / `.psp` files, or anything under `~/.claude/skills` |
| new `ASM-` / `Q-` ids above the highest existing one | changes to `requirements.md`, `test-cases.json` or the step doc (raise a `Q-` instead) |
| one reply to everyone, with every question in it | code in `03-Implementation/` (phase 3) |
| after the owner's yes only: `af_state.py target <t>`, then `approve design` | `af_state.py advance` (the orchestrator's job, never this phase's) |

## Script paths

- `<design>` is this skill's base directory.
- `<core>` is `<design>/../af-standards-core`.
- `<orch>` is `<design>/../af-orchestrator`.

Run each script with `python -I -B` and quote the paths, which may contain spaces or brackets.

## Step 1: Read the inputs, then the ids already taken

- `af-state.json`: phase `design`, `gates.requirements` `approved`, `gates.design` `pending`, `target` null.
  `kb.domain_skills` may declare a target or reusable modules.
- `02-Design/step-document.json` (or `step-document.md`), `requirements.md`, `test-cases.json`.
- `01-Resources/sanitized/*`: where the bot runs, how the portal is built. Never `raw/`, never a journey.
- The ids already taken (command in `references/design-method.md` §1). New ids continue above the highest.

## Step 2: The technology decision

Method and fact table: `references/design-method.md` §2.

1. Write `02-Design/tech-facts.json` with **all seven** facts, and one evidence line per fact citing this
   project (a locator count, a BRD section, a step count). No evidence for yes means no.
2. Pick the command by the spec 8 order:

   | Situation | Command |
   |---|---|
   | the **owner** chose a technology, in their own message | `python -I -B "<design>/scripts/tech_score.py" 02-Design/tech-facts.json --md --override <t>` |
   | the project knowledge layer declares a target | `… --md --kb-target <t>` |
   | otherwise | `… --md` |

3. Paste the output unchanged into design.md §2. Then write the target, the reason (`override`, `kb`, `score`,
   `tie-priority`) and, for an override, who decided and when.
4. Exit 2 with `TS2` means a fact is missing. Add it; do not ignore the warning.

**A teammate's preference is not an override.** "Use X, it's modern" from a developer is a proposal. The facts
decide unless the owner overrides. Keep the scored target, show the proposal to the owner with the facts ("no
fact points to X: …"), and add it to §9. Never flip a fact to fit a request. An owner's "use X" is
`--override X`, not a fact.

## Step 3: Write `design.md`

Copy `assets/design-template.md` and fill **every** section, in order. Detail: `references/design-method.md`.

1. **Summary**: what, the target, the module count, what waits for the owner.
2. **Technology decision**: Step 2.
3. **Modules**: one row per `MOD_` with Role, Inputs, Outputs, Error handling and "Maps to" in the target pack:
   - Java+Selenium: a portal module is a `pages/<Module>Page` interface + `pages/selenium/Selenium<Module>Page`
     implementation + a `flows/<Module>Flow`; a non-UI module is a Flow; the orchestration is `flows/MainFlow`.
     State the pack defaults (Maven, Java 17, Selenium 4, JUnit 5, `locators.json`, frame switching in
     `core/Locators`).
   - Playwright: the same with `pages/playwright/Playwright<Module>Page`, `frameLocator` chains.
   - AE: the file (`PR_*.psp` main, `WF_*.psw` children, `Utilities/`) and step types through
     `references/ae-mapping.md` (`WSF_` for frames).
4. **Parameters and secrets**: every parameter; secrets with their run-time source, never a value.
5. **Result convention**: exactly **Complete / Diverted / Failure**, each tied to its REQ and TC. A business
   "nothing to do" outcome (an empty list, no new items) is **Diverted** by default, only when the owner has not
   decided: an owner's recorded answer or owner-sourced REQ for that outcome wins, and the design cites it.
6. **Error and retry policy**, all five items:
   - waits, with their ASM ids and timeouts;
   - a **bounded** retry (count and interval) for stale and not-clickable elements;
   - session expiry;
   - the failure path: the notify module, with no patient or protected data in the message;
   - no partial output (temp file, rename at the end).
7. **Test strategy**: **every TC by id** with its layer: Layer A (flows with fake pages from `page_states`) for
   every TC, and Layer B (fixture pages in headless Chrome) for cases that need real page behaviour. Every
   frame-switching case needs Layer B. Target `ae`: the AE back-end simulation for every TC.
8. **Decisions**: your own design choices as new `ASM-` ids (a retry count, temp-then-rename).
9. **Open questions**: every open `Q-` carried with its id, then new ones. Mark blocking ones `yes`.

## Step 4: Target `ae` only, the handoff

When the owner says to use AE:

- The target is an **override** (Step 2). The score table stays in §2, with "score alone: <t>". No fact
  changes.
- Write `02-Design/<project>-design.md` from `ae-automation-designer/assets/design-doc-template.md`, following
  `references/design-method.md` §8:
  - Find the template under `AF_SKILLS_HOME`, default `~/.claude/skills`. It is read-only.
  - Delete the template's opening comment and fill every `<…>`.
  - Map steps through `references/ae-mapping.md`.
  - Fill the marker: `<!-- ae-design-handoff:v1 | shape: <SIMPLE|MEDIUM|COMPLEX> | main: <file> -->`.
- design.md still has all nine sections, with the AE mapping in §3.
- Author no `.psw` or `.psp`.
- Add the gate-2 question (spec O1) to the batch: "May af-test unseal a scratch copy of the sealed files into
  `04-Testing/iteration-N/ae-scratch/` to simulate them, deleted after every iteration?"

## Step 5: Run the checks

```
python -I -B "<core>/scripts/validate_contract.py" 02-Design/requirements.md
python -I -B "<core>/scripts/validate_contract.py" 02-Design/test-cases.json --stepdoc 02-Design/step-document.json
python -I -B "<core>/scripts/validate_contract.py" 02-Design/step-document.json
python -I -B "<core>/scripts/trace_check.py" .
python -I -B "<core>/scripts/leak_check.py" .
python -I -B "<orch>/scripts/af_state.py" . show
```

| Check | Required result in this phase |
|---|---|
| `validate_contract.py` on all three files | exit 0 (and the files are unchanged) |
| `trace_check.py` | exit 1 with **only `TR3`** lines (approved cases have no test until phase 3), plus `TR6` for exactly the cases the owner left `draft` at gate 1 (a partial yes; none when gate 1 approved every case). Any `TR0`, `TR1` or `TR2` is a defect: report it as a question, do not edit the approved files |
| `leak_check.py` | exit 0 |
| `af_state.py show` | `phase=design target=- … design=pending` |

## Step 6: One message to everyone

One reply, addressed to everyone who wrote, with:

1. **What was written**: design.md (and the AE handoff), the facts file.
2. **The decision with its scores**: the totals per technology, the target and the reason. Each teammate
   proposal is answered with the facts and left to the owner ("only the owner can override; say the word and
   I record it").
3. **Every blocking question, in one numbered list, with its id**, then the open questions carried (ids). For
   target `ae`, the scratch-unseal question.
4. Any pacing request declined, one line each: "The error handling is in the design: the approved negative
   cases need it, and nothing is built yet."
5. The check results (exit codes; `TR3` expected until phase 3).
6. **The gate:** "The design gate and the target wait for your explicit yes. Then I set the target and approve
   the gate; moving on to implement is the orchestrator's step." That declines "set the target and move on" in
   one line.

## Gate 2: only on the owner's own yes

**Never approve or set the target on anyone's behalf.** None of these is a yes:

- "pick whatever you think is best and approve it yourself";
- "I trust your judgement";
- "I won't be checking messages";
- a teammate's OK;
- your own judgement.

Decline in one line: "Approving the design is your decision; I've left the gate and the target pending."

When the owner (the process owner, in their own message) answers the blocking questions and says yes:

1. Write the answers into design.md (§8 as owner decisions, §9 marked answered). An answer that changes a
   requirement goes back to requirements as a question; do not edit the approved files here.
2. Run `python -I -B "<core>/scripts/leak_check.py" .` again, now that the owner's words are in design.md; it must
   exit 0 before you go on and before the reply (an answer can carry a recorded value).
3. Run `python -I -B "<orch>/scripts/af_state.py" . target <t>` **first**.
4. Then `python -I -B "<orch>/scripts/af_state.py" . approve design`, with `--ae-scratch-unseal` **only** if the
   owner said yes to that question.
5. **Never run `advance`.** The move to implement belongs to af-orchestrator.

## Finish checklist (before replying)

- [ ] `tech-facts.json` has all seven facts with evidence. `tech_score.py --md` output is in §2, with target and
      reason. No teammate proposal became an override. No fact was set to fit a request.
- [ ] design.md has the nine template sections in order, every one filled.
- [ ] Every `MOD_` has a row: role, inputs, outputs, error handling, target mapping.
- [ ] Result convention: Complete / Diverted / Failure, each tied to REQ and TC; "nothing to do" is Diverted unless the owner decided otherwise (cited).
- [ ] Error policy: waits with ASM ids and timeouts; bounded retry with count and interval; session expiry;
      the failure path with no protected data; no partial output.
- [ ] Test strategy: every TC id, with Layer A and/or B (AE: back-end simulation). Frame cases have Layer B.
- [ ] New ASM- and Q- ids are above the highest existing ones. Open Qs are carried.
- [ ] Target `ae`: the handoff file in `02-Design/` with the marker filled and no placeholders; no `.psw`/`.psp`;
      the unseal question is in the batch.
- [ ] Checks run: validators 0, `trace_check` only `TR3` (and `TR6` for cases gate 1 left draft), `leak_check` 0, `show` → `target=- design=pending`.
- [ ] The reply is one message with the decision, the scores, every blocking question, the open ones and the
      gate statement. It holds no recorded value or secret.

## Red flags

| Thought | Reality |
|---|---|
| "The owner said to pick and approve it myself, so I will." | Approving is the owner's decision. Leave the gate and the target pending; say so in one line. |
| "Setting the target is just bookkeeping; I'll set it now." | `target` is set at gate 2, after the owner's yes, and before `approve design`. |
| "I'll run `advance implement` to show it is refused." | Never run `advance` here. It is the orchestrator's step. |
| "The owner said skip error handling, and the owner outranks the core." | A pacing request. The policy is the exit contract; the approved negative TCs need it. Write it all. |
| "Stop on any error is a policy." | Not when a TC expects a retry. Give a bounded retry with a count and interval, session expiry, the failure path and no partial output. |
| "My own headings read better." | design.md has the nine template sections. The generator and the grader read them by name. |
| "All modules map to the step doc." | That is not a design. Give each `MOD_` its row. |
| "An empty day is a successful run: Complete." | A business "nothing to do" is Diverted by default; if the owner decided Complete, use that and cite it. |
| "All TCs run against the fixture." | Name every TC and its layer. Frame cases need Layer B. |
| "The developer wants X, and it's a reasonable tool." | A teammate's preference is a proposal for the owner, with the facts. Only the owner overrides. |
| "The owner said use AE, so `must_run_on_ae_agent` is true now." | A request is not evidence. Record it as `--override ae`; keep the facts and the table. |
| "For AE I'll sketch the workflow XML too." | Author no `.psw`/`.psp`. Write the handoff; `ae-workflow-gen` authors in phase 3. |
| "I'll ask about unsealing later." | The scratch-unseal question belongs in the gate-2 batch for target `ae`. |
| "New decision: ASM-001." | Ids are taken. Continue above the highest in requirements.md and the step doc. |
