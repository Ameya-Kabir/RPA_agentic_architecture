# Corner-case catalog

Apply this catalog **module by module**: for each module, go down the list, and every situation that can happen
in that module becomes a §5 corner case and a test case. Each portal module (`role: portal`) ends with at least
one `negative` case and one `corner` case. A case counts for a module through its `reqs`: one of them must be on
a step of that module.

"Happy path only" does not remove a row from this walk. The cases are drafts; the owner decides at the gate.

| # | Situation | Applies to a module that… | Kind | `page_states` pattern (locators from the step doc) | Typical gap it exposes |
|---|---|---|---|---|---|
| 1 | **Empty**: no item at all | loops over rows, reads a list, filters | corner | `"LOC_<row>": "rows:0"` | What is written or reported for zero items |
| 2 | **One** item | loops | corner | `"rows:1"` | (usually none; it catches off-by-one) |
| 3 | **Many**: more than one page | loops with paging | corner | `"rows:<page size>"` on the first page, then the next | **End condition of the paging** (G1) |
| 4 | **Max**: the per-run limit reached exactly, and one more | has a `loop` with `max` | corner | `"rows:<page size>"`, input `max_…` | What happens at the limit (G7) |
| 5 | **Timeout**: a page or frame does not load | has a `wait` | negative | `"LOC_<waited>": "error:timeout"` | Retries (G3), notification (G9) |
| 6 | **Session expiry** mid-run | is a portal module after sign-in | corner | `"LOC_<next>": "error:session_expired"` | Re-sign-in or stop (G3) |
| 7 | **2FA / passcode** rejected or expired | signs in with a one-time code | negative | `"LOC_<after verify>": "error:timeout"` or `"LOC_<passcode>": "present"` | Retries, account lockout (G3, G6) |
| 8 | **Popup** or unexpected dialog | clicks through pages | negative | `"LOC_<target>": "error:not_clickable"` | Which dialogs to dismiss (G12) |
| 9 | **Duplicate**: the same item seen twice (the list changes while paging) | loops with paging | corner | `"rows:<n>"` on two pages | De-duplication key (G10) |
| 10 | **Special characters**: comma, quote, apostrophe, accents, very long text | reads values (`get_value`) or writes files | corner | `"LOC_<field>": "value:<invented, e.g. Doe-Ávila, Kim>"` | Quoting and encoding (G4) |
| 11 | **Date / locale**: run date in the file name, time zone, day boundary | names files by date, or runs on a schedule | corner | input `run_date` (invented) | Date format, time zone (G4, G5) |
| 12 | **Partial failure**: one item fails among many | loops | negative | `"LOC_<field>": "absent"` for one item | Continue or stop (G8) |
| 13 | **Re-run**: started again the same day, or after a crash | writes output | corner | input: an existing output file | Overwrite, append or skip (G10) |

## How to use it

1. List the modules with their `role` and their steps' actions (`loop`, `wait`, `get_value`, `custom`,
   `file_op`).
2. For each module, walk rows 1–13. For each one that applies:
   - name it in §5 under the module;
   - write a case (`kind` as in the table, `reqs` = a REQ on that module's steps, `status: draft`);
   - if the expected result depends on an unanswered fact, add the gap and question, and write the case
     anyway with "expected: as answered in Q-nnn".
3. Check the floor: each portal module has ≥ 1 `negative` and ≥ 1 `corner`. If a module has none that apply,
   rows 5 (timeout on its first wait) and 1 or 10 almost always do.
4. Values in `page_states` and `inputs` are invented. Never a recorded value, never a "realistic" guess at one.

## Domain notes

If `kb.domain_skills` names a domain skill, its known exceptions (portal outages, an in-basket that refreshes
while you page, a document still processing) are extra rows for the modules they concern. They become cases and
gaps, never settled answers.
