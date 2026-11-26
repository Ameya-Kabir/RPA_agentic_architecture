# <Project> — Requirements

<!-- Fixed sections (spec 7.5): keep every heading exactly. Rows are parsed with ^\| (REQ|GAP|ASM|Q)-\d{3} \|
     ids are unique per prefix, never reused, never renumbered. Delete these comments when you fill it in. -->

## 1. Scope

<!-- In: what the bot does (BRD purpose, in one or two lines). Out: what it does not do. -->

In:

Out:

## 2. Requirements

<!-- One testable behaviour per row. Source = BRD section / journey module / "owner, <date>". Priority P1, P2 or P3. -->

| ID | Requirement | Source | Priority |
|---|---|---|---|

## 3. Gaps

<!-- Facts the generator would have to guess (standard gap list, references/requirements-method.md section 3).
     Always: the end condition of every loop and paging. A teammate's proposal goes in "Proposed answer",
     attributed, with a blocking Q- in section 6. -->

| ID | What is missing | Why it matters | Proposed answer |
|---|---|---|---|

## 4. Assumptions

<!-- Intake's ASM- ids first, same id and meaning (Reason: "intake, <step id>"); new ids continue above the
     highest. Only what the evidence implies (page-load timeouts, waits) - never a business or UI rule, never
     output format or encoding (a gap). A fact sits in exactly one of sections 3 and 4. -->

| ID | Assumption | Reason |
|---|---|---|

## 5. Corner cases

<!-- Prose, grouped by module (references/corner-case-catalog.md). Each one becomes a test case. -->

## 6. Open questions

<!-- Intake's Q- ids first, unchanged; new ids continue above the highest. Blocking: yes / no.
     Keep exactly these three columns. -->

| ID | Question | Blocking |
|---|---|---|
