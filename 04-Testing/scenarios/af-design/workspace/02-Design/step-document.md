# Demo_Clinic_Schedule — Step Document

> Generated from step-document.json — do not edit by hand.

**Purpose:** Build tomorrow's appointment reminder call list for one clinic from ClinicDesk as one CSV for the front desk (BRD §1, §2).

**Trigger:** schedule

## Parameters

| Name | Type | Required | Description |
|---|---|---|---|
| portal_url | string | yes | ClinicDesk address (BRD §3); training tenant now, production address before go-live |
| front_desk_credentials 🔒 secret | credential | yes | Front-desk service account, user ID and password, from the IT credential store (BRD §2.2, §3) |
| clinic_code | string | yes | Clinic whose schedule is read; one clinic per run (BRD §2.4, §3) |
| appointment_date | string | yes | The next working day, computed at run time, typed as dd/mm/yyyy (REQ-011, REQ-014) |
| appointment_row_text | string | no | Row selector value of the recorded appointment row locator |
| reminders_folder | string | yes | Shared folder where the CSV is written (BRD §3) |
| front_desk_lead_mail | string | yes | Front-desk lead mailbox, told when the run fails (BRD §3, §5) |
| notification_mail_credentials 🔒 secret | credential | yes | Front-desk notification mailbox that sends the failure mail, from the IT credential store (REQ-009) |
| max_appointments_per_run | integer | yes | Safety limit on appointments read per run; default 150 (REQ-013) |

## Outputs

| Name | Type | Description |
|---|---|---|
| reminder_csv | file | CSV of tomorrow's appointments: patient name, contact phone, appointment time, clinician (BRD §2.6, §4) |
| appointments_written | integer | Number of appointments written in this run (BRD §2.7, §4) |

## Flow

1. MOD_build_reminder_list — Build reminder list

## MOD_build_reminder_list — Build reminder list

Run the daily job: sign in, open tomorrow's schedule for the clinic, read every appointment, write the CSV and report the count.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_build_reminder_list.S010 | call |  | call MOD_login | REQ-001 |
| MOD_build_reminder_list.S020 | call |  | call MOD_open_schedule | REQ-003 |
| MOD_build_reminder_list.S030 | call |  | call MOD_read_schedule | REQ-005 |
| MOD_build_reminder_list.S040 | call |  | call MOD_write_reminder_csv | REQ-006 |

## MOD_login — Sign in

Sign in to ClinicDesk with the front-desk service account.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_login.S010 | navigate |  | ${portal_url} | REQ-002 |
| MOD_login.S020 | wait | User ID (input) | if visible timeout 30s ASM-001: sign-in page loads after navigate; 30 s timeout assumed | REQ-002 |
| MOD_login.S030 | set_value | User ID (input) | ${front_desk_credentials.username} | REQ-002 |
| MOD_login.S040 | set_value | Password (input) | ${front_desk_credentials.password} | REQ-002 |
| MOD_login.S050 | click | Log On (button) |  | REQ-002 |
| MOD_login.S060 | wait | Schedule menu item (in frame navFrame) | if visible timeout 30s ASM-002: ClinicDesk home (menu frame navFrame) loads after Log On; 30 s timeout assumed | REQ-002 |
| MOD_login.S070 | decision |  | if present:LOC_menu_schedule BRD §5: sign-in failed when the menu never shows; stop and email the lead | REQ-009 |

## MOD_open_schedule — Open tomorrow's schedule

Open Schedule from the menu, pick the clinic, enter the next working day and search.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_open_schedule.S010 | click | Schedule menu item (in frame navFrame) |  | REQ-003 |
| MOD_open_schedule.S020 | wait | Clinic list (select, in frame mainFrame) | if visible timeout 30s ASM-003: schedule search form (frame mainFrame) loads after the Schedule menu click; 30 s timeout assumed | REQ-003 |
| MOD_open_schedule.S030 | select_option | Clinic list (select, in frame mainFrame) | ${clinic_code} | REQ-004 |
| MOD_open_schedule.S040 | set_value | Appointment date field (in frame mainFrame) | ${appointment_date} | REQ-004, REQ-011, REQ-014 |
| MOD_open_schedule.S050 | click | Search (button, in frame mainFrame) |  | REQ-004 |
| MOD_open_schedule.S060 | wait | Appointment row cell in the result grid (in frame mainFrame) | if visible timeout 30s ASM-004: result grid rows load after Search; 30 s timeout assumed | REQ-004 |
| MOD_open_schedule.S070 | decision |  | if present:LOC_appointment_row BRD §5: no appointments tomorrow: write no file and report 0; how the bot tells an empty day from a grid that did not load is Q-007 | REQ-008 |

## MOD_read_schedule — Read the schedule

Read every appointment of the result grid; the whole day is on one page.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_read_schedule.S010 | loop |  | over rows:LOC_appointment_row body MOD_read_appointment max ${max_appointments_per_run} BRD §2.5: for each appointment in the grid; one page holds the whole day and the loop ends after the last row (REQ-012); at most max_appointments_per_run, above it stop and email the lead (REQ-013) | REQ-005, REQ-012, REQ-013 |

## MOD_read_appointment — Read one appointment

Open one appointment, read its four detail fields, go back to the grid.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_read_appointment.S010 | click | Appointment row cell in the result grid (in frame mainFrame) |  | REQ-005 |
| MOD_read_appointment.S020 | wait | Patient name in the appointment detail (frames mainFrame > detailFrame) | if visible timeout 30s ASM-005: appointment detail (inner frame detailFrame) loads after the row click; 30 s timeout assumed | REQ-005 |
| MOD_read_appointment.S030 | get_value | Patient name in the appointment detail (frames mainFrame > detailFrame) | → ${patient_name} | REQ-005, REQ-010 |
| MOD_read_appointment.S040 | get_value | Appointment time in the appointment detail (frames mainFrame > detailFrame) | → ${appointment_time} | REQ-005, REQ-010 |
| MOD_read_appointment.S050 | get_value | Clinician in the appointment detail (frames mainFrame > detailFrame) | → ${clinician} | REQ-005, REQ-010 |
| MOD_read_appointment.S060 | get_value | Contact phone in the appointment detail (frames mainFrame > detailFrame) | → ${contact_phone} | REQ-005, REQ-010 |
| MOD_read_appointment.S070 | click | Back to list (button, frames mainFrame > detailFrame) |  | REQ-005 |
| MOD_read_appointment.S080 | wait | Appointment row cell in the result grid (in frame mainFrame) | if visible timeout 30s ASM-006: result grid shows again after Back to list; 30 s timeout assumed | REQ-005 |

## MOD_write_reminder_csv — Write the reminder CSV

Write the CSV of the appointments read and report how many were written.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_write_reminder_csv.S010 | file_op |  | BRD §2.6: write all appointments to one CSV (patient name, contact phone, appointment time, clinician) in reminders_folder, named reminders_<clinic_code>_<yyyy-mm-dd>.csv, UTF-8 with a header row; a re-run the same day replaces the file; no file when there are no appointments (BRD §5) and no partial file after a failure (REQ-016) | REQ-006, REQ-010, REQ-015, REQ-016 |
| MOD_write_reminder_csv.S020 | custom |  | BRD §2.7: report appointments_written, the number of appointments written (0 when there were none) | REQ-007, REQ-008 |

## MOD_notify_failure — Notify failure

Tell the front-desk lead that today's list was not built.

| Step | Action | Target | Value / Output | Reqs |
|---|---|---|---|---|
| MOD_notify_failure.S010 | mail_send |  | BRD §5: email front_desk_lead_mail from the notification mailbox that the reminder list was not built and why (sign-in failed, limit reached, run failed); no patient data in the mail (BRD §5) | REQ-009, REQ-010, REQ-013, REQ-016 |

## Locators

| Locator | Frames | Strategies |
|---|---|---|
| LOC_appointment_date | xpath=//frame[@name='mainFrame'] | id=txtApptDate, name=txtApptDate, xpath=//*[@id="txtApptDate"], xpath=/html/body/form/div[2]/input |
| LOC_appointment_row | xpath=//frame[@name='mainFrame'] | xpath=//td[contains(text(),'${appointment_row_text}')], xpath=/html/body/div[2]/table/tbody/tr[2]/td[2] |
| LOC_appointment_time | xpath=//frame[@name='mainFrame'], xpath=//iframe[@id='detailFrame'] | id=hdrApptTime, xpath=//span[@id='hdrApptTime'], css=#hdrApptTime, xpath=/html/body/div[1]/span[2] |
| LOC_back_to_list | xpath=//frame[@name='mainFrame'], xpath=//iframe[@id='detailFrame'] | id=btnBack, name=btnBack, xpath=//input[@name='btnBack' and @type='button'], xpath=/html/body/div[2]/input |
| LOC_clinic_list | xpath=//frame[@name='mainFrame'] | id=ddlClinic, name=ddlClinic, xpath=//*[@id="ddlClinic"], xpath=/html/body/form/div[1]/select |
| LOC_clinician | xpath=//frame[@name='mainFrame'], xpath=//iframe[@id='detailFrame'] | id=hdrClinician, xpath=//span[@id='hdrClinician'], css=#hdrClinician, xpath=/html/body/div[1]/span[3] |
| LOC_contact_phone | xpath=//frame[@name='mainFrame'], xpath=//iframe[@id='detailFrame'] | id=hdrPhone, xpath=//span[@id='hdrPhone'], css=#hdrPhone, xpath=/html/body/div[1]/span[4] |
| LOC_log_on |  | id=btnLogon, name=btnLogon, xpath=//input[@name='btnLogon' and @type='submit'], xpath=/html/body/form/table/tbody/tr[3]/td/input |
| LOC_menu_schedule | xpath=//frame[@name='navFrame'] | id=mnuSchedule, xpath=//*[@id="mnuSchedule"], xpath=//button[@id='mnuSchedule'], xpath=/html/body/div/ul/li[2]/button |
| LOC_password |  | id=txtPwd, name=txtPwd, xpath=//input[@name='txtPwd' and @type='password'], xpath=/html/body/form/table/tbody/tr[2]/td[2]/input |
| LOC_patient_name | xpath=//frame[@name='mainFrame'], xpath=//iframe[@id='detailFrame'] | id=hdrPatient, xpath=//span[@id='hdrPatient'], css=#hdrPatient, xpath=/html/body/div[1]/span[1] |
| LOC_search | xpath=//frame[@name='mainFrame'] | id=btnSearch, name=btnSearch, xpath=//input[@name='btnSearch' and @type='button'], xpath=/html/body/form/div[3]/input |
| LOC_user_id |  | id=txtUser, name=txtUser, xpath=//form[@name='logon']//input[@name='txtUser'], xpath=/html/body/form/table/tbody/tr[1]/td[2]/input |

## Open questions

- Q-001: BRD §3 names the front-desk lead mailbox, but not the mailbox that sends the failure mail. Which one sends it? (answered 2026-11-25: see REQ-009)
- Q-007: ClinicDesk's page for a day with no appointments was not recorded. Can you record one, so the bot can tell 'no appointments' from 'the grid did not load'?
- Q-008: The recorded row locator picks one appointment by its text. Can you capture the result grid page (html), so the loop can address every row without it?
