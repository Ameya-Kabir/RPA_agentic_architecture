# BRD: Next-day appointment reminder list (v0.4)

Owner: Front Desk Operations. Status: approved for design. Systems: ClinicDesk (web, training tenant), the
reminders shared folder, the front-desk mailbox.

## 1. Background

Every afternoon a front-desk clerk copies tomorrow's appointments for one clinic from ClinicDesk into a call
list, so the reminder calls can start at 16:30. It takes about 30 minutes and lines get missed. We want a bot to
build the list.

ClinicDesk is an older system. Its screens are built from frames: a menu frame on the left, a content frame on
the right, and the appointment detail opens in an inner frame inside the content frame. Staff use it in a normal
Chrome window.

## 2. Process

1. The bot starts on a schedule, every working day at 16:00. IT runs it from their job scheduler on the
   automation server (Windows Server, Java 17 installed), like their other scheduled jobs.
2. It signs in to ClinicDesk with the front-desk service account (user ID and password from the IT credential
   store).
3. It opens **Schedule** from the menu on the left.
4. It picks the clinic in the **Clinic** list, enters tomorrow's date and presses **Search**.
5. For each appointment in the result grid, it opens the appointment and reads the **patient name**, the
   **appointment time**, the **clinician** and the **contact phone** from the detail panel, then goes back to the
   grid.
6. The bot writes all appointments to one CSV file (columns: patient name, contact phone, appointment time,
   clinician) in the reminders folder, named with the clinic and the date.
7. At the end it reports how many appointments it wrote.

## 3. Inputs

| Input | Notes |
|---|---|
| ClinicDesk address | Training tenant now; production address before go-live |
| Front-desk service account | User ID and password, from the IT credential store |
| Clinic code | Which clinic's schedule to read (one clinic per run) |
| Reminders folder | Shared folder where the CSV is written |
| Front-desk lead mailbox | Who is told when the run fails |

## 4. Outputs

- The CSV file of tomorrow's appointments (one row per appointment).
- The number of appointments written in this run.

## 5. Rules and exceptions

- If the clinic has no appointments tomorrow, the bot writes no file and reports 0.
- If sign-in fails, the bot stops and emails the front-desk lead.
- Patient data must not be kept anywhere except the CSV in the reminders folder.
