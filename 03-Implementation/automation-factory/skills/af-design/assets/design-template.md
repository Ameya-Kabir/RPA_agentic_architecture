# <Project> — Design

<!-- Fixed sections (spec 7.8): keep all nine headings, in this order, and fill every one. "None" is an answer
     only where this comment says so. Method and examples: references/design-method.md. Delete these comments
     when you fill it in. -->

## 1. Summary

<!-- Three to five lines: what the bot does, the target and why in one clause, the module count, the result
     convention, and what waits for the owner (gate 2). -->

## 2. Technology decision

<!-- Facts file: 02-Design/tech-facts.json (all seven facts, each with evidence).
     Paste the output of: tech_score.py 02-Design/tech-facts.json --md [--override <t> | --kb-target <t>]
     Then one line each: Target, Reason (override | kb | score | tie-priority), who decided (an override names
     the owner and the date), and any teammate proposal shown as a proposal for the owner, with the facts. -->

Facts: `02-Design/tech-facts.json`.

Target: **<t>** (reason: <reason>).

## 3. Modules

<!-- One row per MOD_ of the step document, none left out. "Maps to" names the target pack's pieces
     (design-method.md §3). Error handling is per module: what fails here and which result it gives. -->

| Module | Role | Inputs | Outputs | Error handling | Maps to (<target>) |
|---|---|---|---|---|---|

## 4. Parameters and secrets

<!-- Every process parameter. Secret ones (secret: true) name where the value comes from at run time
     (Java/Playwright: env AF_<NAME> or the vault hook; AE: secret=Y / Credential sub-fields) and that it is never
     logged. No value, not even an example, for a secret. -->

| Parameter | Type | Secret | Source at run time | Used by |
|---|---|---|---|---|

## 5. Result convention

<!-- Exactly these three words. One line each: the condition, the REQ/TC it comes from, and what the run leaves
     behind (output written or not). A business "nothing to do" outcome is Diverted unless the owner decided
     otherwise (an owner answer or owner-sourced REQ wins; cite it). -->

- **Complete**:
- **Diverted**:
- **Failure**:

## 6. Error and retry policy

<!-- All five, every time (design-method.md §5): waits (ASM id + timeout), bounded retry (count + interval) for
     stale / not clickable, session expiry, the failure path (notify, no protected data), no partial output.
     Never "TODO" or "later". -->

| Situation | Handling | Result | REQ / TC / ASM |
|---|---|---|---|

## 7. Test strategy

<!-- Every TC by id, none left out, with its layer: Layer A (flows with fake pages from page_states) and/or
     Layer B (fixture pages in headless Chrome). Frame-switching cases need Layer B. AE target: the AE back-end
     simulation instead (design-method.md §6). -->

| TC | Title (short) | Layer A | Layer B | Why this layer |
|---|---|---|---|---|

## 8. Decisions

<!-- Design decisions as ASM- ids, numbered above the highest id already in requirements.md / the step doc.
     "None" is allowed only when the design made no decision of its own. -->

| ID | Decision | Reason |
|---|---|---|

## 9. Open questions

<!-- Every still-open Q- carried from requirements.md (same id, text, blocking flag), then new ones above the
     highest id. Blocking: yes / no. A teammate's proposal awaiting the owner goes here too. -->

| ID | Question | Blocking |
|---|---|---|
