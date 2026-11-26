# Intake notes: Demo_Lab_Worklist

Draft step document from recorded journeys (journey_to_stepdoc.py). Every recorded value was replaced by a parameter; nothing recorded is kept here.

## Sources

| Module | File | Recorded actions |
|---|---|---|
| MOD_login | Login.json | 5 |
| MOD_login_to_worklist | LoginToWorklist.json | 10 |

## Page URLs (scheme, host and path only)

- Login.json: https://labportal.example.test/auth/login.aspx
- LoginToWorklist.json: https://labportal.example.test/auth/login.aspx

## Dropped events

| Module | Echo | Overlay | Collapsed |
|---|---|---|---|
| MOD_login | 0 | 0 | 0 |
| MOD_login_to_worklist | 1 | 0 | 0 |

## Strategies

Dropped: by the locator rules; Tainted: contained a recorded string.

| Module | Parameterized | Dropped | Tainted |
|---|---|---|---|
| MOD_login | 0 | 0 | 0 |
| MOD_login_to_worklist | 1 | 2 | 0 |

## Overlaps replaced by calls

- MOD_login_to_worklist: 5 recorded steps replaced by call MOD_login

## Near-duplicates

- none

## Custom steps

- none

## Open questions

| ID | Question | Blocking |
|---|---|---|
| Q-001 | BRD §2.4 needs the Status filter set to 'Awaiting sign-off'; it was not recorded. Which control does it (or can you record it)? | yes |
| Q-002 | BRD §2.6 needs the move to the next worklist page; it was not recorded. Which control does it (or can you record it)? | yes |
| Q-003 | BRD §2.5 needs the return from an order to the worklist; it was not recorded. Which control does it (or can you record it)? | yes |
| Q-004 | BRD §5: when sign-in or the passcode fails, how is the QC team told ("to be agreed")? | no |

## Renamed

| Old | New |
|---|---|
| MOD_login_to_worklist | split by job: MOD_open_worklist (Worklist tab), MOD_walk_worklist (loop over the rows), MOD_capture_order (open one order, read its header) |
| (new) | MOD_capture_worklist: top-level module in `flow`, calls MOD_login, MOD_open_worklist, MOD_walk_worklist, MOD_write_orders_csv |
| (new) | MOD_write_orders_csv: writes the CSV (BRD §2.7) and reports the count (BRD §2.8) |
| LOC_td_1 | LOC_worklist_row |
| td_1_text | worklist_row_text |
| user_name, password | qc_service_credentials (`.username`, `.password`) |
| hdr_patient_name, hdr_specimen | patient_name, specimen_id (module outputs of MOD_capture_order, CSV columns) |

## Process facts

| BRD | Fact | Where it went |
|---|---|---|
| §1 | QC copies orders awaiting sign-off into a spreadsheet by hand | `process.purpose` |
| §2.1 | Runs on a schedule, every working day at 06:30 | `process.trigger: schedule`; time here |
| §2.2 | Sign in with the QC service account; passcode generated from the authenticator seed | MOD_login; parameters `qc_service_credentials`, `authenticator_seed`, `passcode` |
| §2.3 | Open the Worklist tab | MOD_open_worklist.S010 |
| §2.4 | Filter the worklist to status Awaiting sign-off | MOD_open_worklist.S030 (`custom`, Q-001) |
| §2.5 | For each order: open it, capture patient name and specimen ID, go back to the list | MOD_walk_worklist.S010 (`loop`), MOD_capture_order (back to list: `custom`, Q-003) |
| §2.6 | 25 orders per page; next page until there are no more pages | MOD_walk_worklist.S020 (`custom`, Q-002) |
| §2.7 | One CSV (patient name, specimen ID) in the QC output folder, named with the run date | MOD_write_orders_csv.S010 (`file_op`); output `orders_csv` |
| §2.8 | Report how many orders were written | MOD_write_orders_csv.S020; output `orders_written` |
| §3 | Inputs: portal address, QC service account, authenticator seed, QC output folder, maximum orders per run (200) | `process.parameters` |
| §4 | Outputs: the CSV, the number of orders written | `process.outputs` |
| §5 | Empty worklist after filtering: no file, report 0 | rule, for the requirements phase |
| §5 | Sign-in or passcode failure: stop and tell the QC team (how is to be agreed) | rule, for the requirements phase; Q-004 |
| §5 | Patient data kept nowhere except the CSV in the QC output folder | rule, for the requirements phase |

A plain-text extract of the BRD is in `01-Resources/sanitized/BRD_Lab_Worklist_Capture.md` (it holds no example
personal data).

## Assumptions

| ID | Step | Assumption |
|---|---|---|
| ASM-001 | MOD_login.S020 | sign-in page loads after navigate; 30 s timeout assumed |
| ASM-002 | MOD_login.S060 | passcode page loads after Sign In; 30 s timeout assumed |
| ASM-003 | MOD_login.S090 | portal home with the Worklist tab loads after Verify; 30 s timeout assumed |
| ASM-004 | MOD_open_worklist.S020 | worklist grid (frame wlFrame) loads after the Worklist tab click; 30 s timeout assumed |
| ASM-005 | MOD_open_worklist.S040 | filtered worklist grid reloads after the Status filter; 30 s timeout assumed |
| ASM-006 | MOD_capture_order.S020 | order header loads after the row click; 30 s timeout assumed |
| ASM-007 | MOD_capture_order.S060 | worklist grid shows again after going back; 30 s timeout assumed |
| ASM-008 | MOD_walk_worklist.S030 | next worklist page loads after paging; 30 s timeout assumed |
