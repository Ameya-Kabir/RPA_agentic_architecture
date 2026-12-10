# Case heuristics (unthought-case search)

For each heuristic: test whether the step document has the construct, and whether an approved TC already has the
same `page_states` outcome. If not, append a case (template; fill `<...>` from the step document). Priority is a
default; raise it when the requirements make the path business-critical. Expected results follow `design.md`
("nothing to do" = Diverted unless it says otherwise); when the document is silent say "owner to confirm" and keep it
a draft. Locator ids and values come from the project, never from this file.

Skeleton (`af-testcases/1`; ids and locators from the project): `{"id": "TC-nnn", "title": "...", "reqs": ["REQ-nnn"],
"kind": "edge", "priority": "P2", "origin": "test-iteration-N", "inputs": {...copy of a happy case...},
"page_states": {"LOC_x": "rows:0"}, "expected": "status, exit code, count", "status": "draft"}`.
Priorities below are defaults to lower: P1 only when the failure gives wrong business output (`test-loop.md` section 5).

| # | Heuristic | Applies when the step doc has ... | Template (`page_states` -> expected) | Kind / priority |
|---|---|---|---|---|
| 1 | Empty list, no note | a `loop` over `rows:LOC_x` (or `extract_table`) | `LOC_x: rows:0`, any "no items" note locator `absent` -> loop body never runs; outcome per design.md or owner (draft). Distinct from the note path | edge / P2 |
| 2 | "No items" note | a `decision present:LOC_note` ending the run | `LOC_note: present`, `LOC_x: rows:0` -> run ends, count 0 (Diverted by default) | corner / P2 |
| 3 | Single row | a `loop` over rows | `LOC_x: rows:1` -> one pass, count 1 | edge / P3 |
| 4 | Limit reached / exceeded | a `loop` with `max` | `LOC_x: rows:<max>` (boundary passes) and `rows:<max>+1` (ends as the step says, before touching any) | corner / P1 |
| 5 | Pagination | a list with a next-page control or a loop that reads a page | `LOC_next: present` then `absent` -> every page read once | edge / P2 |
| 6 | Timeout | a `wait` or `assert` | `LOC_w: error:timeout` -> Failure naming module and step | negative / P2 |
| 7 | Stale element | a `click` or `set_value` | `LOC_c: error:stale` -> retried, completes | corner / P2 |
| 8 | Not clickable | a `click` | `LOC_c: error:not_clickable` -> retried, completes | corner / P3 |
| 9 | Session expiry | any step after sign-in | `LOC_step: error:session_expired` -> Failure, no data in message | negative / P1 |
| 10 | 2FA / code prompt | a decision or locator for a code or second factor | `LOC_prompt: present` -> Diverted (needs a person) | corner / P1 |
| 11 | Unexpected popup / alert | a modal, alert or banner locator | `LOC_popup: present` -> handled or Failure as designed | corner / P2 |
| 12 | Duplicate records | rows keyed by an id or a parameterized locator | `LOC_x: rows:2` with the same key (value states) -> one confirmed or ambiguity reported | corner / P2 |
| 13 | Special characters | a `set_value` / `select_option` from a parameter | input with quote, `&`, accents -> value round-trips | edge / P3 |
| 14 | Date / locale formats | a date or number parameter or extracted field | alternative format in `inputs` -> parsed or Failure | edge / P3 |
| 15 | Partial download | a `download` | `LOC_dl: error:timeout` -> Failure, no partial file kept | negative / P2 |
| 16 | Re-run after crash | steps with side effects (submit, confirm, send) | second run on a state where the effect already happened -> no double effect | corner / P1 |
| 17 | Concurrent runs | a shared resource (file, lock, record) | record locked / file present -> Diverted or Failure as designed | corner / P2 |

Rules: a heuristic that does not apply is not a case; two heuristics giving the same `page_states` are one case;
the case's `reqs` are the requirements of the construct; the `expected` text names status and exit code, never a
value; `page_states` use only `present | absent | rows:n | value:<v> | error:<type>` (spec 7.4).
