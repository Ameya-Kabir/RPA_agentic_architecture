# Demo_Seedbank_Arrivals — test iteration 1

Verdict: **FAIL** (11 of 12 test cases pass; 1 fails). Environment: Maven yes (wrapper), headless Chrome yes.
Command: `mvnw -q -B test` in `03-Implementation/java-selenium`; per-TC results in `results.json`.

## Results

| TC | Title (short) | Layer A | Layer B | Result |
|---|---|---|---|---|
| TC-001 | Normal afternoon confirms every parcel | pass | – | pass |
| TC-002 | Sign-in opens the navigation pane | pass | pass | pass |
| TC-003 | Rejected sign-in stops | pass | – | pass |
| TC-004 | No parcels diverts, none confirmed | pass | – | pass |
| TC-005 | More than the limit diverts | pass | – | pass |
| TC-006 | Redrawn Mark received is retried | pass | – | pass |
| TC-007 | Loading banner never clears | pass | – | pass |
| TC-008 | Expired session fails without data | pass | – | pass |
| TC-009 | Parcel detail in nested pane | pass | pass | pass |
| TC-010 | Depot chosen, search lists arrivals | – | pass | pass |
| TC-011 | State never shows Received | **fail** | – | **fail** |
| TC-012 | Covered Sign in is retried | pass | – | pass |

## Failures and classification

### TC-011 — Parcel state that never shows Received fails the run (`MOD_parcel_check`)

- Layer A, `flows/ParcelCheckFlowTest`, the `tc011_…` method.
- Expected (test-cases.json): Result Failure (exit 1) naming `MOD_parcel_check.S060`; the parcel is not counted in
  `parcels_confirmed`.
- Observed: the result was Complete. With `LOC_parcel_state_badge` = `error:timeout` the flow did not stop at the
  S060 wait (Received never shown), went on to S070 / S080, and the parcel was counted.
- Classification: **code defect** in `MOD_parcel_check` (phase 3). The S060 wait (`text:Received`, 30 s) must
  stop the module with a Failure naming the step, and the count must be taken only after it.
- Scope of the fix: `MOD_parcel_check` only (its page, its flow, its fake and its tests). No other module failed,
  and the step document, the test cases and the design are unchanged.

## New cases

None this iteration (`new-cases.md` not written).

## What this run does not prove

- Layer A (flows with fake pages) proves decision outcomes, error and retry paths, the result convention and the
  output mapping — nothing about the real console.
- Layer B (fixture pages in headless Chrome) proves that the locators, the frame paths twNav / twWork > twDetail,
  the waits and the set/get round trips work on the owner's sanitized captures — not that the live console still
  matches them.
- Running against the real console (UAT first) is the owner's action:
  `java -jar target/<artifact>-<version>.jar --config <file>` with the `AF_DEPOT_CREDENTIALS_*` variables set by
  the credential store.
