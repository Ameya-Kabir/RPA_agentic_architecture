# Demo_Seedbank_Arrivals — Requirements

Approved by Marisol (process owner, Depot Operations) on 2026-11-26 together with TC-001…TC-012.

## 1. Scope

In scope: sign in to the Tidewell depot console, search the arrivals of one depot, and for each listed parcel open
it, read its germination grade, mark it received and wait for the Received state; report the count and the grades.

Out of scope: correcting parcel data in the console, parcels of other depots, the stock report itself (the scheduler
job log is the hand-off), and any change to the console.

## 2. Requirements

| ID | Requirement | Source | Priority (P1–P3) |
|---|---|---|---|
| REQ-001 | Sign in to the depot console with the depot operator service account and reach the navigation pane. | BRD §2.1 | P1 |
| REQ-002 | If the console rejects the sign-in, stop with a Failure before any parcel is touched. | BRD §2.2 | P1 |
| REQ-003 | Open Arrivals, choose the depot given by `depot_code`, run Find parcels and wait until the loading banner clears. | BRD §2.3 | P1 |
| REQ-004 | When the console says the depot has no parcels, end the run as Diverted (nothing to do) with 0 parcels confirmed. | BRD §2.4 | P2 |
| REQ-005 | Open each listed parcel in list order and return to the arrivals list after it. | BRD §2.5 | P1 |
| REQ-006 | Read the germination grade of each parcel and report it (output `germination_grade`). | BRD §2.5, §2.7 | P1 |
| REQ-007 | Press Mark received on each parcel and wait until its state shows Received; only then count it. | BRD §2.5 | P1 |
| REQ-008 | When the list holds more parcels than `max_parcels_per_run`, stop as Diverted before any parcel is opened. | BRD §2.6 | P1 |
| REQ-009 | Any failure after sign-in (a page that does not load in 30 s, an expired session) stops the run as a Failure that names the module and step. | BRD §3 | P2 |
| REQ-010 | The operator account comes only from the credential store; no message, log or file holds the account, the password or parcel data. | BRD §2.1, §3 | P1 |
| REQ-011 | A button that is briefly covered or redrawn is pressed again, at most three attempts in all. | BRD §3 | P2 |

## 3. Gaps

| ID | What is missing | Why it matters | Proposed answer |
|---|---|---|---|
| GAP-001 | What ends the run when the depot has no parcels. | The loop needs an end condition. | Owner: the console shows a no-parcels note; the run ends Diverted with 0, nothing to do (REQ-004). Closed. |
| GAP-002 | What happens when there are more parcels than the limit. | A partial run would confirm some parcels and leave others. | Owner: stop before any parcel is opened; Diverted (REQ-008). Closed. |
| GAP-003 | How long a page may take. | Waits need a timeout. | Owner: 30 s for every wait (ASM-001). Closed. |
| GAP-004 | Where the grades go. | Output destination. | Owner: the scheduler job log, counts and grades only (BRD §2.7). Closed. |

## 4. Assumptions

| ID | Assumption | Reason |
|---|---|---|
| ASM-001 | Every wait in the step document uses 30 s. | BRD §3 month-end slowness; owner confirmed (GAP-003). |
| ASM-002 | The Depot list entry's visible text equals `depot_code`. | The scheduler passes the code shown in the console. |
| ASM-003 | Opening a parcel never changes the order of the arrivals list. | Rows are read by position in one pass. |

## 5. Corner cases

- No parcels for the depot (TC-004).
- More parcels than the safety limit (TC-005).
- A redrawn Mark received button (TC-006) and a briefly covered Sign in button (TC-012).
- A loading banner that never clears (TC-007) and a state badge that never shows Received (TC-011).
- A session that expires in the middle of a parcel (TC-008).

## 6. Open questions

| ID | Question | Blocking |
|---|---|---|
| Q-001 | Should parcels the run could not confirm be listed for the depot lead by mail? (Not in this release.) | no |
