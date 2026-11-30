# Demo_Seedbank_Arrivals — Step Document

> Generated from step-document.json — do not edit by hand.

**Purpose:** Confirm today's seed parcel arrivals of one depot in the Tidewell depot console and report the count and each parcel's germination grade (BRD §1, §2).

**Trigger:** schedule

## Parameters

| Name | Type | Required | Description |
|---|---|---|---|
| depot_console_url | string | yes | Depot console sign-in address (BRD §1, §4) |
| depot_credentials 🔒 secret | credential | yes | Depot operator service account (username, password) from the IT credential store (BRD §2.1, §4) |
| depot_code | string | yes | Depot whose arrivals are confirmed; one depot per run; the visible text of the Depot list entry (BRD §2.3, §4) |
| max_parcels_per_run | integer | yes | Safety limit on parcels confirmed per run; default 40 (BRD §2.6) |

## Outputs

| Name | Type | Description |
|---|---|---|
| parcels_confirmed | integer | Number of parcels confirmed in this run (BRD §2.7) |
| germination_grade | list | Germination grade of each confirmed parcel, in list order (BRD §2.5, §2.7) |

## Flow

1. MOD_depot_sign_in — Depot sign-in
2. MOD_arrivals_search — Arrivals search

## MOD_depot_sign_in — Depot sign-in

Sign in to the depot console with the operator service account

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_depot_sign_in.S010 | navigate |  | ${depot_console_url} | REQ-001 |
| MOD_depot_sign_in.S020 | set_value | Operator ID (input) | ${depot_credentials.username} | REQ-001, REQ-010 |
| MOD_depot_sign_in.S030 | set_value | Passkey (password input) | ${depot_credentials.password} | REQ-001, REQ-010 |
| MOD_depot_sign_in.S040 | click | Sign in (button) |  | REQ-001, REQ-011 |
| MOD_depot_sign_in.S050 | decision |  | if present:LOC_sign_in_rejected The console refused the account: Failure, no parcel is touched | REQ-002 |
| MOD_depot_sign_in.S060 | wait | Arrivals (button, in frame twNav) | if visible timeout 30s | REQ-001, REQ-009 |

## MOD_arrivals_search — Arrivals search

Open Arrivals, choose the depot, search, and confirm each listed parcel

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_arrivals_search.S010 | click | Arrivals (button, in frame twNav) |  | REQ-003, REQ-011 |
| MOD_arrivals_search.S020 | select_option | Depot (select, in frame twWork) | ${depot_code} | REQ-003 |
| MOD_arrivals_search.S030 | click | Find parcels (button, in frame twWork) |  | REQ-003, REQ-011 |
| MOD_arrivals_search.S040 | wait | Loading banner shown while the console searches (in frame twWork) | if absent timeout 30s | REQ-003, REQ-009 |
| MOD_arrivals_search.S050 | decision |  | if present:LOC_no_parcels_note No arrivals for the depot: nothing to do; the run ends Diverted with 0 parcels confirmed | REQ-004 |
| MOD_arrivals_search.S060 | loop |  | over rows:LOC_parcel_rows body MOD_parcel_check max ${max_parcels_per_run} More rows than max_parcels_per_run: Diverted before any parcel is opened | REQ-005, REQ-008 |

## MOD_parcel_check — Parcel check

For one row of the arrivals list: open the parcel, read its grade, mark it received, go back

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_parcel_check.S010 | get_value | Parcel reference cell of each row (in frame twWork) | → ${parcel_ref} reference cell of the current row | REQ-005 |
| MOD_parcel_check.S020 | click | Link that opens one parcel, found by its reference (in frame twWork) |  | REQ-005, REQ-011 |
| MOD_parcel_check.S030 | wait | Germination grade (text, in frames twWork > twDetail) | if visible timeout 30s | REQ-005, REQ-009 |
| MOD_parcel_check.S040 | get_value | Germination grade (text, in frames twWork > twDetail) | → ${germination_grade} | REQ-006 |
| MOD_parcel_check.S050 | click | Mark received (button, in frames twWork > twDetail) |  | REQ-007, REQ-011 |
| MOD_parcel_check.S060 | wait | Parcel state badge (text, in frames twWork > twDetail) | if text:Received timeout 30s | REQ-007, REQ-009 |
| MOD_parcel_check.S070 | click | Back to arrivals (button, in frames twWork > twDetail) |  | REQ-005, REQ-011 |
| MOD_parcel_check.S080 | wait | Arrivals list rows (in frame twWork) | if visible timeout 30s | REQ-005, REQ-009 |

## Locators

| Locator | Frames | Strategies |
|---|---|---|
| LOC_arrivals_tab | name=twNav | id=navArrivals, xpath=//button[@id='navArrivals'] |
| LOC_back_to_arrivals | name=twWork, name=twDetail | id=backToArrivals, xpath=//button[@id='backToArrivals'] |
| LOC_depot_passkey |  | id=tw-pass, name=passkey, xpath=//input[@name='passkey' and @type='password'] |
| LOC_depot_picker | name=twWork | id=depotSelect, name=depot |
| LOC_depot_user |  | id=tw-user, name=operatorId, xpath=//form[@name='depotSignIn']//input[@name='operatorId'] |
| LOC_find_parcels | name=twWork | id=findParcels, xpath=//button[@id='findParcels'] |
| LOC_germination_grade | name=twWork, name=twDetail | id=germGrade, xpath=//span[@id='germGrade'] |
| LOC_loading_banner | name=twWork | id=loadingBanner, css=div.loading-banner |
| LOC_mark_received | name=twWork, name=twDetail | id=markReceived, xpath=//button[@id='markReceived'] |
| LOC_no_parcels_note | name=twWork | id=noParcelsNote, css=p.no-parcels |
| LOC_parcel_link | name=twWork | xpath=//table[@id='arrivalsGrid']//a[@data-parcel='${parcel_ref}'], css=a[data-parcel='${parcel_ref}'] |
| LOC_parcel_ref_cell | name=twWork | css=table#arrivalsGrid tbody td.parcel-ref, xpath=//table[@id='arrivalsGrid']//td[@class='parcel-ref'] |
| LOC_parcel_rows | name=twWork | css=table#arrivalsGrid tbody tr, xpath=//table[@id='arrivalsGrid']/tbody/tr |
| LOC_parcel_state_badge | name=twWork, name=twDetail | id=parcelState |
| LOC_sign_in_button |  | id=tw-signin, xpath=//button[@id='tw-signin'] |
| LOC_sign_in_rejected |  | id=tw-signin-error, css=div.signin-error |

## Open questions

None.
