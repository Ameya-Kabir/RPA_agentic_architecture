# Demo_Lab_Worklist — Step Document

> Generated from step-document.json — do not edit by hand.

**Purpose:** Capture the patient name and specimen ID of every Lab Portal worklist order awaiting pathologist sign-off into one CSV for the QC team (BRD §1, §2).

**Trigger:** schedule

## Parameters

| Name | Type | Required | Description |
|---|---|---|---|
| portal_url | string | yes | Lab Portal address (BRD §3); test tenant now, production address given before go-live |
| qc_service_credentials 🔒 secret | credential | yes | QC service account, user name and password, from the credential vault (BRD §2.2, §3) |
| authenticator_seed 🔒 secret | credential | yes | Authenticator seed from the credential vault; the one-time passcode is generated from it (BRD §2.2, §3) |
| passcode 🔒 secret | credential | yes | One-time passcode, generated at run time from authenticator_seed (BRD §2.2); never stored |
| worklist_row_text | string | no | Row selector value of the recorded worklist row locator |
| qc_output_folder | string | yes | QC shared folder where the CSV is written (BRD §3) |
| max_orders_per_run | integer | yes | Safety limit on orders captured per run (BRD §3); default 200 |

## Outputs

| Name | Type | Description |
|---|---|---|
| orders_csv | file | CSV of captured orders, one row per order: patient name, specimen ID (BRD §2.7, §4) |
| orders_written | integer | Number of orders written in this run (BRD §2.8, §4) |

## Flow

1. MOD_capture_worklist — Capture worklist

## MOD_capture_worklist — Capture worklist

Run the daily capture: sign in, open and filter the worklist, capture every order awaiting sign-off page by page, write the CSV and report the count.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_capture_worklist.S010 | call |  | call MOD_login |  |
| MOD_capture_worklist.S020 | call |  | call MOD_open_worklist |  |
| MOD_capture_worklist.S030 | call |  | call MOD_walk_worklist |  |
| MOD_capture_worklist.S040 | call |  | call MOD_write_orders_csv |  |

## MOD_login — Sign in

Sign in to the Lab Portal with the QC service account and the one-time passcode.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_login.S010 | navigate |  | ${portal_url} |  |
| MOD_login.S020 | wait | User Name (input) | if visible timeout 30s ASM-001: sign-in page loads after navigate; 30 s timeout assumed |  |
| MOD_login.S030 | set_value | User Name (input) | ${qc_service_credentials.username} |  |
| MOD_login.S040 | set_value | Password (input) | ${qc_service_credentials.password} |  |
| MOD_login.S050 | click | Sign In (button) |  |  |
| MOD_login.S060 | wait | Passcode (input) | if visible timeout 30s ASM-002: passcode page loads after Sign In; 30 s timeout assumed |  |
| MOD_login.S070 | set_value | Passcode (input) | ${passcode} |  |
| MOD_login.S080 | click | Verify (button) |  |  |
| MOD_login.S090 | wait | Worklist tab (button) | if visible timeout 30s ASM-003: portal home with the Worklist tab loads after Verify; 30 s timeout assumed |  |

## MOD_open_worklist — Open and filter the worklist

Open the Worklist tab and filter it to orders with status Awaiting sign-off.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_open_worklist.S010 | click | Worklist tab (button) |  |  |
| MOD_open_worklist.S020 | wait | Worklist row cell (in frame wlFrame) | if visible timeout 30s ASM-004: worklist grid (frame wlFrame) loads after the Worklist tab click; 30 s timeout assumed |  |
| MOD_open_worklist.S030 | custom |  | BRD §2.4: filter the worklist to status 'Awaiting sign-off' with the Status filter at the top of the grid; not recorded, UI unknown (Q-001) |  |
| MOD_open_worklist.S040 | wait | Worklist row cell (in frame wlFrame) | if visible timeout 30s ASM-005: filtered worklist grid reloads after the Status filter; 30 s timeout assumed |  |

## MOD_walk_worklist — Walk the worklist pages

Capture every order on the current worklist page, then move to the next page until there are no more pages.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_walk_worklist.S010 | loop |  | over rows:LOC_worklist_row body MOD_capture_order max ${max_orders_per_run} BRD §2.5: for each order in the list (25 per page, BRD §2.6); at most max_orders_per_run per run (BRD §3) |  |
| MOD_walk_worklist.S020 | custom |  | BRD §2.6: at the end of a page, move to the next page and repeat S010 until there are no more pages; not recorded, UI unknown (Q-002) |  |
| MOD_walk_worklist.S030 | wait | Worklist row cell (in frame wlFrame) | if visible timeout 30s ASM-008: next worklist page loads after paging; 30 s timeout assumed |  |

## MOD_capture_order — Capture one order

Open one worklist order, read the patient name and specimen ID from its header, and go back to the list.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_capture_order.S010 | click | Worklist row cell (in frame wlFrame) |  |  |
| MOD_capture_order.S020 | wait | Patient name in the order header (in frame wlFrame) | if visible timeout 30s ASM-006: order header loads after the row click; 30 s timeout assumed |  |
| MOD_capture_order.S030 | get_value | Patient name in the order header (in frame wlFrame) | → ${patient_name} |  |
| MOD_capture_order.S040 | get_value | Specimen ID in the order header (in frame wlFrame) | → ${specimen_id} |  |
| MOD_capture_order.S050 | custom |  | BRD §2.5: go back to the worklist after the order; not recorded, UI unknown (Q-003) |  |
| MOD_capture_order.S060 | wait | Worklist row cell (in frame wlFrame) | if visible timeout 30s ASM-007: worklist grid shows again after going back; 30 s timeout assumed |  |

## MOD_write_orders_csv — Write the orders CSV

Write all captured orders to one CSV in the QC output folder and report how many were written.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_write_orders_csv.S010 | file_op |  | BRD §2.7: write all captured orders to one CSV (columns: patient name, specimen ID) in qc_output_folder, named with the run date |  |
| MOD_write_orders_csv.S020 | custom |  | BRD §2.8: report orders_written, the number of orders written in this run |  |

## Locators

| Locator | Frames | Strategies |
|---|---|---|
| LOC_hdr_patient_name | xpath=//iframe[@id='wlFrame'] | id=hdrPatientName, xpath=//span[@id='hdrPatientName'], css=#hdrPatientName, xpath=/html/body/div[2]/div[1]/span[1] |
| LOC_hdr_specimen | xpath=//iframe[@id='wlFrame'] | id=hdrSpecimen, xpath=//span[@id='hdrSpecimen'], css=#hdrSpecimen, xpath=/html/body/div[2]/div[1]/span[2] |
| LOC_passcode |  | id=otpCode, name=otpCode, xpath=//*[@id="otpCode"], xpath=/html/body/div[2]/form/div[1]/input |
| LOC_password |  | id=Password, name=Password, xpath=//input[@name='Password' and @type='password'], xpath=/html/body/div[2]/form/div[2]/input |
| LOC_sign_in |  | id=btnSignIn, xpath=//*[@id="btnSignIn"], xpath=//button[@id='btnSignIn'], xpath=/html/body/div[2]/form/button |
| LOC_user_name |  | id=UserName, name=UserName, xpath=//form[@id='signInForm']//input[@name='UserName'], xpath=/html/body/div[2]/form/div[1]/input |
| LOC_verify |  | id=btnVerify, xpath=//*[@id="btnVerify"], xpath=//button[@id='btnVerify'], xpath=/html/body/div[2]/form/button |
| LOC_worklist |  | id=tabWorklist, xpath=//*[@id="tabWorklist"], xpath=//button[@id='tabWorklist'], xpath=/html/body/nav/button[2] |
| LOC_worklist_row | xpath=//iframe[@id='wlFrame'] | xpath=//td[contains(text(),'${worklist_row_text}')], xpath=/html/body/div[1]/table/tbody/tr[2]/td[2] |

## Open questions

- Q-001 (blocking): BRD §2.4 needs the Status filter set to 'Awaiting sign-off'; it was not recorded. Which control does it (or can you record it)?
- Q-002 (blocking): BRD §2.6 needs the move to the next worklist page; it was not recorded. Which control does it (or can you record it)?
- Q-003 (blocking): BRD §2.5 needs the return from an order to the worklist; it was not recorded. Which control does it (or can you record it)?
- Q-004: BRD §5: when sign-in or the passcode fails, how is the QC team told ("to be agreed")?
