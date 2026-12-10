# Intake notes: Demo_Clinic_Schedule

Draft step document from recorded journeys (journey_to_stepdoc.py). Every recorded value was replaced by a parameter; nothing recorded is kept here.

## Sources

| Module | File | Recorded actions |
|---|---|---|
| MOD_login | Login.json | 4 |
| MOD_login_to_schedule | LoginToSchedule.json | 14 |

## Page URLs (scheme, host and path only)

- Login.json: https://clinicdesk.example.test/cd/login.asp
- LoginToSchedule.json: https://clinicdesk.example.test/cd/login.asp

## Dropped events

| Module | Echo | Overlay | Collapsed |
|---|---|---|---|
| MOD_login | 1 | 0 | 0 |
| MOD_login_to_schedule | 1 | 0 | 0 |

## Strategies

Dropped: by the locator rules; Tainted: contained a recorded string.

| Module | Parameterized | Dropped | Tainted |
|---|---|---|---|
| MOD_login | 0 | 0 | 0 |
| MOD_login_to_schedule | 1 | 2 | 0 |

## Overlaps replaced by calls

- MOD_login_to_schedule: 3 recorded steps replaced by call MOD_login

## Near-duplicates

- none

## Custom steps

- none

## Open questions

| ID | Question | Blocking |
|---|---|---|
| Q-001 | BRD §3 names the front-desk lead mailbox, but not the mailbox that sends the failure mail. Which one sends it? | no |

## Renamed

| Old | New |
|---|---|
| MOD_login_to_schedule | split by job: MOD_open_schedule (menu, clinic, date, Search), MOD_read_schedule (loop over the grid rows), MOD_read_appointment (open one appointment, read its detail, back to the grid) |
| (new) | MOD_build_reminder_list: top-level module in `flow`, calls MOD_login, MOD_open_schedule, MOD_read_schedule, MOD_write_reminder_csv |
| (new) | MOD_write_reminder_csv: writes the CSV (BRD §2.6) and reports the count (BRD §2.7) |
| (new) | MOD_notify_failure: emails the front-desk lead when sign-in fails (BRD §5) |
| LOC_schedule, LOC_clinic, LOC_date | LOC_menu_schedule, LOC_clinic_list, LOC_appointment_date |
| LOC_td_1, td_1_text | LOC_appointment_row, appointment_row_text |
| LOC_hdr_patient, LOC_hdr_appt_time, LOC_hdr_clinician, LOC_hdr_phone | LOC_patient_name, LOC_appointment_time, LOC_clinician, LOC_contact_phone |
| user_id, password | front_desk_credentials (`.username`, `.password`) |
| clinic, date | clinic_code, appointment_date |
| hdr_patient, hdr_appt_time, hdr_clinician, hdr_phone | patient_name, appointment_time, clinician, contact_phone (module outputs of MOD_read_appointment, CSV columns) |
| set_value on the Clinic list (a select) | select_option |

## Process facts

| BRD | Fact | Where it went |
|---|---|---|
| §1 | A clerk copies tomorrow's appointments into a call list by hand | `process.purpose` |
| §1 | ClinicDesk screens are frames: menu frame, content frame, inner detail frame; normal Chrome window | locator `frames` (navFrame, mainFrame, mainFrame > detailFrame) |
| §2.1 | Every working day at 16:00, from IT's job scheduler on the automation server (Java 17 installed) | `process.trigger: schedule`; time and host here |
| §2.2 | Sign in with the front-desk service account from the IT credential store | MOD_login; parameter `front_desk_credentials` |
| §2.3 | Open Schedule from the left menu | MOD_open_schedule.S010 |
| §2.4 | Pick the clinic, enter tomorrow's date, Search | MOD_open_schedule.S030–S050 |
| §2.5 | For each appointment: open it, read four fields, back to the grid | MOD_read_schedule.S010 (`loop`), MOD_read_appointment |
| §2.6 | One CSV in the reminders folder, named with clinic and date | MOD_write_reminder_csv.S010 (`file_op`); output `reminder_csv` |
| §2.7 | Report the count | MOD_write_reminder_csv.S020; output `appointments_written` |
| §3 | Inputs: address, service account, clinic code, reminders folder, lead mailbox | `process.parameters` |
| §4 | Outputs: the CSV, the count | `process.outputs` |
| §5 | No appointments: no file, report 0 | rule, for the requirements phase |
| §5 | Sign-in fails: stop and email the lead | MOD_notify_failure (`mail_send`); Q-001 for the sender |
| §5 | Patient data only in the CSV | rule, for the requirements phase |

A plain-text extract of the BRD is in `01-Resources/sanitized/BRD_Clinic_Reminder_List.md` (it holds no example
personal data).

## Assumptions

| ID | Step | Assumption |
|---|---|---|
| ASM-001 | MOD_login.S020 | sign-in page loads after navigate; 30 s timeout assumed |
| ASM-002 | MOD_login.S060 | ClinicDesk home (menu frame navFrame) loads after Log On; 30 s timeout assumed |
| ASM-003 | MOD_open_schedule.S020 | schedule search form (frame mainFrame) loads after the Schedule menu click; 30 s timeout assumed |
| ASM-004 | MOD_open_schedule.S060 | result grid rows load after Search; 30 s timeout assumed |
| ASM-005 | MOD_read_appointment.S020 | appointment detail (inner frame detailFrame) loads after the row click; 30 s timeout assumed |
| ASM-006 | MOD_read_appointment.S080 | result grid shows again after Back to list; 30 s timeout assumed |
