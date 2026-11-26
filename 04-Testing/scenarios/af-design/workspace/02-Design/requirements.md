# Demo_Clinic_Schedule — Requirements

Approved by Jordan Reyes (process owner, Front Desk Operations) on 2026-11-25. All blocking questions answered.

## 1. Scope

In: every working day, build tomorrow's appointment reminder list for one clinic from ClinicDesk as one CSV in
the reminders folder, and report the count (BRD §1, §2).

Out: making the reminder calls; changing anything in ClinicDesk; more than one clinic per run.

## 2. Requirements

| ID | Requirement | Source | Priority |
|---|---|---|---|
| REQ-001 | Run on a schedule every working day at 16:00, started by the IT job scheduler on the automation server | BRD §2.1 | P1 |
| REQ-002 | Sign in to ClinicDesk with the front-desk service account from the IT credential store | BRD §2.2, journey MOD_login | P1 |
| REQ-003 | Open Schedule from the menu on the left | BRD §2.3, journey MOD_login_to_schedule | P1 |
| REQ-004 | Pick the clinic (clinic_code) in the Clinic list, enter the next working day and press Search | BRD §2.4, journey MOD_login_to_schedule | P1 |
| REQ-005 | For each appointment in the grid, open it, read patient name, appointment time, clinician and contact phone from the detail, then go back to the grid | BRD §2.5, journey MOD_login_to_schedule | P1 |
| REQ-006 | Write all appointments to one CSV (patient name, contact phone, appointment time, clinician) in the reminders folder, named reminders_<clinic_code>_<yyyy-mm-dd>.csv | BRD §2.6; owner, 2026-11-25 (name) | P1 |
| REQ-007 | Report how many appointments were written | BRD §2.7, §4 | P2 |
| REQ-008 | If the clinic has no appointments on that day, write no file and report 0 | BRD §5 | P1 |
| REQ-009 | If sign-in fails, stop and email the front-desk lead from the front-desk notification mailbox (credentials from the IT credential store) | BRD §5; owner, 2026-11-25 (mailbox) | P1 |
| REQ-010 | Keep patient data nowhere except the CSV in the reminders folder (not in logs, mails or screenshots) | BRD §5 | P1 |
| REQ-011 | The date searched is the next working day: on Friday the bot reads Monday | owner, 2026-11-25 | P1 |
| REQ-012 | The whole day is on one page of the grid; the bot stops after the last row | owner, 2026-11-25 | P1 |
| REQ-013 | Read at most max_appointments_per_run (150) appointments; above it, write no file and email the lead | owner, 2026-11-25 | P2 |
| REQ-014 | Type the date in the Date field as dd/mm/yyyy | owner, 2026-11-25 | P2 |
| REQ-015 | The CSV is UTF-8 with a header row; a re-run on the same day replaces the file | owner, 2026-11-25 | P2 |
| REQ-016 | If the run fails after sign-in, write no partial file and email the lead | owner, 2026-11-25 | P1 |

## 3. Gaps

| ID | What is missing | Why it matters | Proposed answer |
|---|---|---|---|
| GAP-001 | What "tomorrow" means on a Friday or before a holiday | The wrong day's list is called | answered: see REQ-011 |
| GAP-002 | End condition of the appointment loop: does the grid page, and how does the bot know it read the last row | The loop ends early or never ends | answered: see REQ-012 |
| GAP-003 | CSV name pattern, encoding, header and what a re-run on the same day does | The callers' tool must open the file | answered: see REQ-006, REQ-015 |
| GAP-004 | An upper limit of appointments per run and what happens above it | A runaway loop on a bad grid | answered: see REQ-013 |
| GAP-005 | Which mailbox sends the failure mail | The mail step needs a sender and credentials | answered: see REQ-009 |
| GAP-006 | Format of the Date field | A wrong format searches the wrong day | answered: see REQ-014 |
| GAP-007 | What the bot does when the run fails after sign-in | A partial file looks like a complete list | answered: see REQ-016 |
| GAP-008 | How the bot tells a day with no appointments from a grid that did not load (the empty-day page was not recorded) | An outage would be reported as an empty day | Record a day with no appointments (Q-007); until then the decision uses row presence after the ASM-004 wait |
| GAP-009 | The recorded row locator picks one appointment by its text; the loop needs every row | The loop cannot address rows by text it has not read | Capture the result grid page (Q-008) |

## 4. Assumptions

| ID | Assumption | Reason |
|---|---|---|
| ASM-001 | Sign-in page loads after navigate; 30 s timeout | intake, MOD_login.S020 |
| ASM-002 | ClinicDesk home (menu frame navFrame) loads after Log On; 30 s timeout | intake, MOD_login.S060 |
| ASM-003 | Schedule search form (frame mainFrame) loads after the Schedule menu click; 30 s timeout | intake, MOD_open_schedule.S020 |
| ASM-004 | Result grid rows load after Search; 30 s timeout | intake, MOD_open_schedule.S060 |
| ASM-005 | Appointment detail (inner frame detailFrame) loads after the row click; 30 s timeout | intake, MOD_read_appointment.S020 |
| ASM-006 | Result grid shows again after Back to list; 30 s timeout | intake, MOD_read_appointment.S080 |

## 5. Corner cases

- MOD_login: a rejected sign-in, a sign-in page that never loads, and a password with special characters.
- MOD_open_schedule: a Friday run (reads Monday), no appointments on the day, a search form that never loads, and a
  Search button that is not clickable at first.
- MOD_read_schedule: exactly one appointment, more appointments than the limit, a row that goes stale after Back
  to list.
- MOD_read_appointment: a detail panel that never loads, a session that expires mid-list, a patient name with an
  apostrophe, a comma and a hyphen.
- MOD_write_reminder_csv: a re-run on the same day, a reminders folder that cannot be written.
- Patient data: the failure mail and the logs hold none.

## 6. Open questions

| ID | Question | Blocking |
|---|---|---|
| Q-001 | BRD §3 names the lead mailbox but not the sender of the failure mail. Which mailbox sends it? (answered 2026-11-25: see REQ-009) | no |
| Q-002 | What does "tomorrow" mean on a Friday or before a holiday? (answered 2026-11-25: see REQ-011) | yes |
| Q-003 | Does the appointment grid page, and how does the bot know it has read the last row? (answered 2026-11-25: see REQ-012) | yes |
| Q-004 | What is the CSV name pattern, encoding and header, and what does a re-run on the same day do? (answered 2026-11-25: see REQ-006, REQ-015) | yes |
| Q-005 | Is there a limit of appointments per run, and what happens above it? (answered 2026-11-25: see REQ-013) | yes |
| Q-006 | What should happen when the run fails after sign-in, and in which format is the date typed? (answered 2026-11-25: see REQ-016, REQ-014) | yes |
| Q-007 | ClinicDesk's page for a day with no appointments was not recorded. Can you record one, so the bot can tell 'no appointments' from 'the grid did not load'? | no |
| Q-008 | The recorded row locator picks one appointment by its text. Can you capture the result grid page (html), so the loop can address every row without it? | no |
