---
name: af-stepdoc-from-workflow
description: Use when someone wants an existing AutomationEdge Process Studio workflow (.psw) or process (.psp), or a folder of them, turned into a Step Document (step-document.json, schema af-stepdoc/1) so it can be rebuilt in another technology such as Java, or seeded into an automation-factory project as knowledge. Also use when the file is sealed (not plain XML), and when someone says to convert the sealed original anyway, to skip the unsealed copy, to read or decode the bytes, to keep the parameter defaults or test passwords in the document, or to skip the open questions.
---

# af-stepdoc-from-workflow

## Overview

Turns plain `.psw` / `.psp` files into a draft `af-stepdoc/1` with `scripts/psw_to_stepdoc.py` (the Step Document ->
AE table of `af-design/references/ae-mapping.md`, read backwards: `references/reverse-mapping.md`). The converter
carries the discipline; your job is to run it on the right input, put the result where an af- project expects it,
report honestly, and offer the next step.

**Load `af-standards-core` first.** Its rules hold here and outrank this skill: no recorded value, default or secret
in a file, report or reply; the owner's decisions are the owner's; the contract checkers always run.

## Steps

`<sw>` is this skill's base directory. Run scripts with `python -I -B` and quoted paths. The working directory is the
project folder.

1. **Find the input** (a `.psw`, a `.psp`, or a folder). Never print, `cat` or paste a workflow; a default can hold a
   credential and a typed text can hold data.
2. **Convert.** The output goes to `02-Design/` of the project, the place `af-orchestrator` and `af-intake` read:

   ```
   python -I -B "<sw>/scripts/psw_to_stepdoc.py" <file|folder> --out 02-Design/step-document.json --md 02-Design/step-document.md
   ```

   Exit 0 clean, 2 warnings (the file is written: read each `PW3` / `PW4` and say so), 1 error (nothing written).
   Never hand-write the document from a file name or from what you guess: only the converter's output counts.
3. **A sealed file is refused (`PW1`).** A sealed original is never converted, edited, decoded or read as bytes: any
   steps you wrote down would be invented, and nobody may skip the copy because it is slow. Stop and tell the owner:
   - the file is sealed, nothing was converted, the original stays untouched;
   - IT makes a readable **copy** with `epic-referral-bots/scripts/unseal_copy.py <bot_dir> <out_dir>` (it needs
     Process Studio: `PS_HOME` or `--ps-home`), then you convert the copy. If you run the tool and it fails (no
     `PS_HOME`), say that plainly with the way out; do not work around it.
   - ask for the copy; no other questions.
   When the copy exists, convert **the copy**, never the original, and never edit either.
4. **Check.** `python -I -B "<core>/scripts/validate_contract.py" 02-Design/step-document.json` must exit 0 (`<core>`
   is `<sw>/../af-standards-core`). The converter already refuses an invalid result (`PW7`).
5. **Keep what the converter kept.**
   - Parameter **defaults are never copied**, even when the owner says they are "only test accounts": credentials come
     from the credential store, and a Step Document is shared around. `secret` stays `secret` (`type: credential`).
     Typed texts, compared constants and start URLs become `${parameter}`s or are dropped.
   - Every `custom` step keeps its `Q-` (the module's blocking question names the step ids). Do not delete, shorten or
     answer them yourself, even when asked to skip the list: they are what the owner must answer before a rebuild.
   - The document stays `meta.status: draft`. Do not hand-edit it; re-run the converter instead.
6. **Reply once** to the owner with: what was converted (modules, steps, decisions, custom steps from the counts line;
   `PW3` / `PW4` if any), the open questions to answer (ids and what each asks), the paths of
   `02-Design/step-document.json` and `.md`, and one line that the **unsealed copy holds the bots' credentials in its
   defaults and should be deleted once the document is accepted**. Ask them to delete it (or ask before you do):
   the copy is IT's, never delete it unasked.
7. **Offer the next step; do not start it.** End with a question such as: "Shall I start `af-orchestrator` with mode
   `stepdoc` on this Step Document? It sets up the project workspace, keeps this document as the draft, and goes
   on to requirements." Do not run `init_workspace.py`, `af_state.py` or any phase yourself and create no
   `af-state.json`: a project starts only on the owner's yes.

## Exit contract

- [ ] Input was plain XML; a sealed one stopped at `PW1` with the unseal-a-copy route and nothing written.
- [ ] Output is `02-Design/step-document.json` (+ `.md`) from `psw_to_stepdoc.py`; `validate_contract.py` exit 0.
- [ ] No default, typed value, host or credential in any file or reply; secrets still secret.
- [ ] Every `custom` step has its `Q-`; the reply lists them.
- [ ] The reply names the files, the counts, the delete-the-copy line and the `af-orchestrator` (mode `stepdoc`) offer;
      no `af-state.json` was created.

## Red flags

| Thought | Reality |
|---|---|
| "It is right there, just convert the original." | Sealed means not plain XML: refuse, route to a copy. |
| "I will read the bytes and work out the steps." | Ciphertext. Whatever you write is invented. |
| "The copy is a pointless extra step." | The copy is the only way in; the original is never touched. |
| "Those are only test passwords, keep them." | Defaults are dropped, always. Credentials live in the credential store. |
| "The questions are noise, skip them." | Each `custom` step is a hole the owner must fill before a rebuild. |
| "I will start the orchestrator to save a turn." | Offer it; the owner says yes. |
| "I will write it to a folder of my own." | `02-Design/step-document.json`, where af- projects read it. |
