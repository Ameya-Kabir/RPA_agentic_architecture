# Demo_Seedbank_Arrivals — Design

Status: **approved** by Marisol (process owner, Depot Operations) on 2026-11-28 (gate 2). Target `playwright` (the owner's choice).

## 1. Summary

The bot signs in to the Tidewell depot console, searches the arrivals of one depot and, for each listed parcel,
reads its germination grade, marks it received and waits for the Received state. Target: Java + Playwright, chosen by
the owner over the rubric's Java + Selenium (the console is built from nested inline frames). Three portal
modules: `MOD_depot_sign_in`, `MOD_arrivals_search` (in `flow`) and `MOD_parcel_check` (the loop body). Results use
Complete / Diverted / Failure.
Approved at gate 2; next is the generator (af-gen-playwright), then af-test.

## 2. Technology decision

Facts: `02-Design/tech-facts.json`.

| Fact | Value | Java+Selenium | Playwright | AE | Evidence |
|---|---|---|---|---|---|
| Base priority (owner's order) | – | +3 | +2 | +1 | |
| Legacy framesets / nested iframes / IE-mode pages (`legacy_frames`) | yes | +2 | | +1 | BRD §1: the console is built from inline frames twNav, twWork and the nested twDetail; 12 of 16 locators sit in frames, 4 in the nested chain twWork > twDetail |
| SPA with heavy async rendering, shadow DOM (`spa_async_shadow`) | no | | | | Server-rendered console; no shadow DOM or client-side rendering in the captures; the only async behaviour is the loading banner |
| Needs network interception, multi-tab/popup handling, download events (`network_multitab_download`) | no | | | | No download, popup, new tab or network step in the step document |
| ≥ 50 % of steps are non-UI (db_query, mail_*, file_op, api_call) (`mostly_non_ui`) | no | | | | All 20 steps are UI steps |
| Existing AE modules (catalog) cover ≥ 50 % of modules (`ae_modules_cover_half`) | no | | | | kb.domain_skills is empty and 02-Design/kb/ holds no catalog |
| Must run on the AE agent with AE scheduling/credential vault and no JVM deploy path (`must_run_on_ae_agent`) | no | | | | BRD §4: IT job scheduler on the depot automation server with Java 17 installed (a JVM deploy path) |
| Reuses an existing Java/Selenium code base or KB (`reuses_java_codebase`) | no | | | | No existing code base or KB named |
| **Total** | | **5** | **2** | **2** | |

Winner: **playwright** (reason: override; score alone: java-selenium)

Target: **playwright** (reason: override). Decided by the owner: Marisol (process owner, Depot Operations) on
2026-11-28, in her own words "use Playwright". The score alone points to java-selenium (5 against 2); she saw the
table. Pack defaults apply (`af-gen-playwright/references/playwright-defaults.json`): Maven through the wrapper,
Java 17, Playwright for Java, JUnit 5, SLF4J + Logback, `locators.json` generated from the step document, frames
entered through the frame-locator chain inside `Locators`.

## 3. Modules

| Module | Role | Inputs | Outputs | Error handling | Maps to (playwright) |
|---|---|---|---|---|---|
| `MOD_depot_sign_in` | portal (in `flow`, first) | `depot_console_url`, `depot_credentials` (secret) | none | S050 rejected sign-in → Failure, nothing touched (REQ-002); S060 wait 30 s → Failure on timeout; S040 click retried (stale / not clickable, 3 attempts) | `pages/DepotSignInPage` + `pages/playwright/PlaywrightDepotSignInPage`; `flows/DepotSignInFlow` |
| `MOD_arrivals_search` | portal (in `flow`, second) | `depot_code`, `max_parcels_per_run` | `parcels_confirmed` | S040 banner wait 30 s → Failure; S050 no-parcels note → end, Diverted with 0 (nothing to do, REQ-004); S060 more rows than `max_parcels_per_run` → Diverted before any parcel is opened (REQ-008); a body result that is not Complete stops the loop and is returned | `pages/ArrivalsSearchPage` + `pages/playwright/PlaywrightArrivalsSearchPage`; `flows/ArrivalsSearchFlow` (bounded loop calling `ParcelCheckFlow`) |
| `MOD_parcel_check` | portal (loop body of `MOD_arrivals_search` S060; own detail screen in frames twWork > twDetail) | row index; `parcel_ref` (from S010) | `parcel_ref`, `germination_grade` (one entry per pass) | S030 / S060 / S080 waits 30 s → Failure naming the step; session expiry → Failure; clicks S020 / S050 / S070 retried (stale / not clickable, 3 attempts); a parcel is counted only after S060 sees Received | `pages/ParcelCheckPage` + `pages/playwright/PlaywrightParcelCheckPage`; `flows/ParcelCheckFlow` (`run(RunData data, int row)`) |

Orchestration: `flows/MainFlow` runs `MOD_depot_sign_in` then `MOD_arrivals_search` (step-document `flow` order) and
stops at the first result that is not Complete or after a module that ended the run. Outputs live in
`model/RunData` (`parcelsConfirmed`, `germinationGrade` list, `parcelRef` list), with value-hiding `toString`.

## 4. Parameters and secrets

| Parameter | Type | Secret | Source at run time | Used by |
|---|---|---|---|---|
| `depot_console_url` | string | no | properties file (`AppConfig.get`) | `MOD_depot_sign_in` S010 |
| `depot_credentials` | credential (`username`, `password`) | **yes** | environment `AF_DEPOT_CREDENTIALS_USERNAME`, `AF_DEPOT_CREDENTIALS_PASSWORD`, set by the credential store (`AppConfig.secret`); never in the properties file, code, tests or logs | `MOD_depot_sign_in` S020, S030 |
| `depot_code` | string | no | properties file | `MOD_arrivals_search` S020 |
| `max_parcels_per_run` | integer | no | properties file (default 40) | `MOD_arrivals_search` S060 |

Run settings (not step-document parameters): `headless`, `download_dir` (properties file).

## 5. Result convention

- **Complete**: every listed parcel confirmed (TC-001). Exit 0.
- **Diverted**: the console shows no parcels for the depot, nothing to do (REQ-004, TC-004: `parcels_confirmed` =
  0); or more parcels than `max_parcels_per_run` (REQ-008, TC-005): nothing is opened, the depot lead confirms by
  hand. Exit 2.
- **Failure**: rejected sign-in (REQ-002, TC-003), any wait timeout or expired session after sign-in (REQ-009,
  TC-007, TC-008, TC-011). The message names the module and step only (REQ-010). Exit 1.

## 6. Error and retry policy

| Situation | Handling | Result | REQ / TC / ASM |
|---|---|---|---|
| Page slow to load | Explicit waits of 30 s from the step document (`timeout_s`), no pauses | Failure naming the step on timeout | REQ-009, ASM-001, TC-007, TC-011 |
| Button briefly covered or redrawn | `Retry.times(3, 300 ms, …, Stale, NotClickable)` around each click; never around a wait | Complete when a later attempt works | REQ-011, TC-006, TC-012 |
| Session expired | Not retried (the scheduler re-runs the job) | Failure naming the module | REQ-009, TC-008 |
| Rejected sign-in | Decision S050 → abort | Failure; no parcel touched | REQ-002, TC-003 |
| Failure path | `Result.failure("MOD_…S0nn: …")` with ids and counts only; exception class names only in logs; no account, password, grade or reference in any message | Failure | REQ-010, TC-008 |
| No partial confirmation | The row count is checked against `max_parcels_per_run` before the first parcel is opened; a parcel is counted only after Received is shown | Diverted / Failure | REQ-007, REQ-008, TC-005, TC-011 |

## 7. Test strategy

Layer A: flows with fake pages (`fakes/Fake<Module>Page` over `PageStates` from each TC's `page_states`), one
`tcNNN_` method per TC in `flows/<Module>FlowTest` (TC-001 in `flows/MainFlowTest`). Layer B: the real Playwright page
classes in headless Chrome against the fixture pages `src/test/resources/fixtures/<module_id>.html` (the owner's
sanitized captures `01-Resources/sanitized/<module_id>.html`, which make_fixtures copies when present), one
`tcNNN_` method per TC in `pages/<Module>PageFixtureTest`.

| TC | Title (short) | Layer A | Layer B | Why this layer |
|---|---|---|---|---|
| TC-001 | Normal afternoon confirms every parcel | yes (`MainFlowTest`) | no | end-to-end decisions and counts across modules |
| TC-002 | Sign-in opens the navigation pane | yes (`DepotSignInFlowTest`) | yes (`DepotSignInPageFixtureTest`) | the Arrivals button sits in frame twNav: frame path |
| TC-003 | Rejected sign-in stops | yes (`DepotSignInFlowTest`) | no | decision outcome |
| TC-004 | No parcels diverts, none confirmed | yes (`ArrivalsSearchFlowTest`) | no | decision outcome, count 0 |
| TC-005 | More than the limit diverts | yes (`ArrivalsSearchFlowTest`) | no | loop bound, Diverted |
| TC-006 | Redrawn Mark received is retried | yes (`ParcelCheckFlowTest`) | no | retry path |
| TC-007 | Loading banner never clears | yes (`ArrivalsSearchFlowTest`) | no | timeout path |
| TC-008 | Expired session fails without data | yes (`ParcelCheckFlowTest`) | no | session path, message content |
| TC-009 | Parcel detail in nested pane | yes (`ParcelCheckFlowTest`) | yes (`ParcelCheckPageFixtureTest`) | nested frames twWork > twDetail, parameterized row link, get/wait text |
| TC-010 | Depot chosen, search lists arrivals | no | yes (`ArrivalsSearchPageFixtureTest`) | select in frame twWork, banner wait, row count |
| TC-011 | State never shows Received | yes (`ParcelCheckFlowTest`) | no | timeout path, not counted |
| TC-012 | Covered Sign in is retried | yes (`DepotSignInFlowTest`) | no | retry path |

## 8. Decisions

| ID | Decision | Reason |
|---|---|---|
| ASM-004 | `MOD_parcel_check` gets its own page (`ParcelCheckPage`) although its first two steps act on the arrivals list row. | Most of its steps are on the detail screen (twDetail); one page per portal module. |
| ASM-005 | The no-parcels path (`goto end`) is Diverted with `parcels_confirmed` = 0, not Complete. | A business "nothing to do" is Diverted (result convention); nothing was confirmed. |
| ASM-006 | Grades and references are reported as counts and list entries in `RunData` only; App logs counts. | REQ-010; the scheduler log is the hand-off (GAP-004). |

## 9. Open questions

| ID | Question | Blocking |
|---|---|---|
| Q-001 | Should parcels the run could not confirm be listed for the depot lead by mail? (Not in this release.) | no |
