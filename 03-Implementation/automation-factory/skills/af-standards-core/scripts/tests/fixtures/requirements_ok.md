# Sample Portal Intake — Requirements

## 1. Scope
In: sign in, read the in-basket. Out: replying to referrals.

## 2. Requirements
| ID | Requirement | Source | Priority |
|---|---|---|---|
| REQ-001 | Sign in with the portal credentials | journey:Login | P1 |
| REQ-002 | Detect and handle the one-time code page | journey:Login | P2 |
| REQ-003 | Read every row of the in-basket | journey:Inbox | P1 |

## 3. Gaps
| ID | What is missing | Why it matters | Proposed answer |
|---|---|---|---|
| GAP-001 | Empty in-basket behaviour | Run end | End the run |

## 4. Assumptions
| ID | Assumption | Reason |
|---|---|---|
| ASM-001 | One user per run | Simplicity |

## 5. Corner cases
Session expiry while reading rows.

## 6. Open questions
| ID | Question | Blocking |
|---|---|---|
| Q-001 | What ends the run when empty? | true |
