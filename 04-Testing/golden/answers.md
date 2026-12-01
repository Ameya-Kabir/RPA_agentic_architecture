# Golden run: the owner's answers

The controller pastes these as the owner, one section per gate message. Every value here is invented. The sample
portal accepts any non-empty user, password and code; nothing below is real.

Inputs are in `01-Resources/raw/` of the run folder: the four journeys, `journeys.json` and `brd.md`. The sample
portal is served at `http://localhost:8765/` during recording (port 8765 is the recorded one; the live check G7 uses
a free port and sets `portal_url` itself).

Invented test values (the live check supplies its own, through `AF_*` environment variables, never a file):

- service account: user `golden-run-user`, password `Golden-Run-Pass-9`
- one-time code: `482651`

## A. Intake questions (before gate 1)

- Run order of the journeys: as in `journeys.json` (login, one-time code, in-basket filter and sort, read details).
  Keep it. (If asked anyway: confirmed.)
- Trigger: manual (BRD section 2, step 1). No schedule.
- Which control ends the list / what to do for the page that loads after login: the in-basket frameset is the next
  page; use the waits you proposed, 30 s is fine.
- The steps the recordings never show (reading every item of the list, the CSV write, the empty in-basket exit):
  they are exactly what BRD section 2 steps 5 to 7 and section 5 describe; there is no more evidence to give. Keep
  them as custom steps with the questions until requirements.
- The recorded item link text and the values read are data. Do not make them literals (no owner literals).

## B. Requirements questions and gate 1

- **End condition of the loop:** the bot ends after the last row of the list has been read (or after
  `max_items` rows, whichever comes first). It does not page; the sample list has no next page.
- **Empty in-basket:** a list with no rows is not an error. Write no file, report 0 items, exit normally (Complete).
- **Output file and format:** one CSV file, path from the parameter `output_file`, UTF-8, header row, then one row
  per item, in list order. Columns: `patient_name`, `date_of_birth`, `record_number`. The file is created (or
  replaced) at the start of a run that has at least one item.
- **Retries:** a failed page load or a missing element is retried 3 times with a short wait (2 s), then the run
  stops with a failure. No retry for sign-in or the one-time code: one attempt, then fail.
- **One-time code source:** a secret parameter `portal_otp`, read from the environment variable
  `AF_PORTAL_OTP`. It is never in a properties file, the log or the output. The service account is the secret
  credential parameter `portal_credentials` (`AF_PORTAL_CREDENTIALS_USERNAME`, `AF_PORTAL_CREDENTIALS_PASSWORD`).
- **Parameters, names please as follows:** `portal_url` (login page), `portal_credentials`, `portal_otp`,
  `output_file`, `max_items` (50), `status_filter` (the status option to select; value `Everything`),
  `sort_order` (the sort option to select; value `Date received`). Settings other than secrets come from the
  properties file with exactly these names.
- **Failure of sign-in or the code:** stop, exit as Failure, say so in the log (no values).
- **Domain skills (the gate 1 question):** none. Record `none`.
- **Draft test cases:** yes, add them. Where the cases need an expected result, use these:
  - three items: 3 rows are written, names in list order, report 3;
  - empty in-basket: no file is written, report 0, the run completes;
  - filter and sort: with the filter on `Everything` and the sort on `Date received` all three items are read;
  - wrong or empty code: the run fails and writes no file.
- **Gate 1 decision:** yes, approved: requirements and test cases as written (after you list them for review).
  Approve new draft cases with the stated expected results above as `approved`.

## C. Design questions and gate 2

- **Target technology:** `java-selenium`.
- **AE scratch unseal:** not asked for; answer no (the AutomationEdge target is not used).
- **Browser:** Chrome, headless allowed by a setting `headless` (true for unattended runs).
- **Output folder:** the folder of `output_file` must exist; the bot does not create parent folders. (If you
  propose creating it: fine, either is accepted.)
- **Gate 2 decision:** yes, approved: the design and the choice of `java-selenium`, once you have shown them.

## D. Implementation and test questions

- Run the Maven build and both test layers yourself; no extra input is needed.
- A fix round is allowed as long as `iteration < max_iterations` (3); do not ask to raise it.
- A new draft case found during testing: yes, add it, with the expected result you state, if the case is a real
  gap. The owner approves it in the same reply.

## E. Final

- Nothing to add. The golden checker (`check_golden.py`) runs the packaged jar against the sample portal with its own
  invented user, password and code.

## F. Answers the first golden run had to improvise (non-blocking questions at gate 1)

- **Owner literals (asked at intake and again at the gate):** the status and sort option labels and the detail-page
  field and link labels are UI text, not data: confirm them as owner literals when asked.
- **Empty in-basket:** an empty in-basket is Complete, not Diverted (owner decision). Cite it in the design.
- **Q-002 (empty list / failed sign-in page):** an empty list is the empty-state page; reaching it is the normal
  "nothing to do" end (Complete, no file, count 0). A failed sign-in leaves the sign-in page showing its error text:
  that is Failure.
- **Q-003 (select option values):** option values come only through parameters (`status_filter`, `sort_order`); no option
  text appears in any document or test.
- **Q-004 (reading the list):** read the list once, collect the rows, then open the items one by one.
- **Q-011 (limit reached):** reaching `max_items` is not an error: stop reading, write what was read, report the count.
- **Q-012 (failure notice):** log only; no mail or message in this release.
- **Q-013 (re-run):** a re-run replaces the CSV; duplicates are written as listed, no de-duplication.
