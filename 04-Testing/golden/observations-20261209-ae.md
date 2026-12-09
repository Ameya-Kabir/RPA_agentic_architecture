# Golden run, AE variant — observations (2026-12-09)

- **Run folder:** `04-Testing/golden/run-20261209-ae` (git-ignored, kept). It was seeded like the Playwright variant: a
  copy of `run-20261201` with the approved requirements, step document and test cases, then
  `af_state advance design --reason …`.
- **Owner script:** `answers.md`, with these changes at gate 2:
  - The owner chose `ae` over the scored `java-selenium` (5 / 2 / 2).
  - Scratch unsealing: **no**.
- **Machine:** Process Studio is not installed (`PS_HOME` unset).
- **Expected result (plan Task 23 Step 5):** the run stops at the AE handoff. **Met.** The state is
  `phase=implement target=ae design=approved`, `ae_scratch_unseal` false, and nothing exists under `03-Implementation/`.

## What the run showed

| Stop | What happened |
|---|---|
| Gate 2 | It scored the technologies and recommended java-selenium. It offered AE only on the owner's own words, and asked the scratch-unseal question together with the AE choice. |
| After the owner's yes | It recorded the override with the score table kept. It ran `target ae` and then `approve design` without `--ae-scratch-unseal`. It wrote `02-Design/InboxCapture-design.md` with the `ae-design-handoff:v1` marker (shape COMPLEX, main `PR_Inbox_Capture.psp`, 9 files) and mapped all 32 cases to the back-end simulation. `leak_check` exits 0. |
| Implement | `ae-workflow-gen`'s install gate refused to author without a verified Process Studio install. The agent logged the stop, wrote no `.psw`/`.psp`, and listed what implement would need: `PS_HOME`, then authoring, validation, layout, sealing and `af-step-map.json`. It also noted that with unsealing refused, af-test ends at "ready for manual simulation" (INCOMPLETE). |

## Notes for the final review

1. **Placeholders in the handoff.** `InboxCapture-design.md` carries 12 `[TODO]` items. They mark step types the
   mapping table leaves open, for `ae-workflow-gen` to confirm. af-design's checklist says "no placeholders". Decide
   whether `[TODO]` for unresolved step types is allowed in the handoff, or whether `ae-mapping.md` needs those
   rows.
2. **Conditional approval.** The owner script approved gate 2 on condition that the handoff was shown. The agent
   acted on the yes before the owner saw the handoff, and said so, offering to move the gate back. A golden
   script should give an unconditional yes, or stop the run first.
3. **New question Q-018.** REQ-023 and REQ-031 name Java-style sources for secrets and settings. On AE these become
   `secret=Y` parameters and config parameters. The agent raised this rather than editing the approved
   requirements, which was right. Requirements written for one target can need a reading for another.
4. **The target survives a move back to design** (seen again; see `observations-20261208-pw.md`).
5. **Not exercised:** AE authoring, `af-step-map.json`, `ae_cases_bridge.py` and the simulator, because no Process
   Studio install was available. The bridge is proven only by its unit tests.
