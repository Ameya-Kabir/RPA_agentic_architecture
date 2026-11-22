# Demo_Clinic_Intake — Requirements

## 1. Scope
In: sign in to the clinic portal, read every referral row in the in-basket, capture the patient name of each row.
Out: replying to referrals, downloading attachments.

## 2. Requirements
| ID | Requirement | Source | Priority |
|---|---|---|---|
| REQ-001 | Sign in to the portal with the portal credentials | journey:Inbox | P1 |
| REQ-002 | Read every row of the in-basket and capture the patient name of each row | journey:Inbox | P1 |
| REQ-003 | When the in-basket is empty, end the run as Complete without reading any row | owner call 2026-11-20 | P2 |

## 3. Gaps
| ID | What is missing | Why it matters | Proposed answer |
|---|---|---|---|
| GAP-001 | The journey never shows an empty in-basket | The bot must know when to stop | Treat the empty-state banner (LOC_inbox_empty) as the signal |

## 4. Assumptions
| ID | Assumption | Reason |
|---|---|---|
| ASM-001 | One portal user per run | Simplest model; matches the recording |
| ASM-002 | The portal shows an empty-state banner when there are no rows | Common portal behaviour; to be confirmed (Q-001) |

## 5. Corner cases
- Empty in-basket (REQ-003): the run ends as Complete. No test case covers this yet.
- Session expiry while reading rows (REQ-002): covered later by af-test heuristics.

## 6. Open questions
| ID | Question | Blocking |
|---|---|---|
| Q-001 | Does the portal show an empty-state banner, or just an empty table? | false |
