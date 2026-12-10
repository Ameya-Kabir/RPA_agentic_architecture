# Reverse mapping: AutomationEdge workflow -> Step Document

`psw_to_stepdoc.py` reads a plain `.psw` / `.psp` with `ps-workflow-standards` (`flowmodel.load`) and writes
`af-stepdoc/1`. This is the Step Document -> AE table of `af-design/references/ae-mapping.md` (spec 9.3) read
backwards. The converter owns the exact rules; this page is the owner-facing summary and the record of the XML
field names it reads.

The field names below were read from the web-gui steps in `epic-referral-bots/assets/samples/` (element names
only; no value, URL, XPath or name from the samples is recorded anywhere in this plugin).

## Type -> action

| AE step type (a `New_` prefix is treated like the classic type) | Step Document |
|---|---|
| `ClickStep` | `click` |
| `SetTextStep` | `set_value` (one step per entry of `setTextFields/field`) |
| `GetTextStep` | `get_value` (one step per entry of `getTextRow/field`) |
| `GetElementAttribute` | `get_value` (one step per `attributes/attribute`) |
| `DropDownSelectionStep` | `select_option` |
| `WaitUntil` | `wait` (`condition` from `expectedCondition`) |
| `PageScroll` | `scroll` |
| `BeginStep`, `UrlNavigationStep` | `navigate`, `value: ${portal_url}` (or the workflow parameter the URL field names) |
| `FilterRows` | `decision`, `branches` from `send_true_to` / `send_false_to` (or the true/false hops) |
| `ConditionsStep` | `decision` with `condition: <word>:LOC_x`; fused with the `FilterRows` that tests its `output` field |
| `SwitchCase` | `decision`, branches `case_1`... and `default` |
| `WorkflowExecutor` | `call` of the module made from the called `.psw` |
| `SwitchFrameStep` | no step: the frame chain becomes the `frames` of the locators that follow |
| `DynamicSQLRow`, `TableInput`, `ExecSQL`, `Update`, `InsertUpdate`, `TableOutput` | `db_query` (SQL not copied) |
| `AdvancedRestClient` | `api_call` |
| `Office365_SendEmail`, `Mail` | `mail_send` |
| `Office365_EmailMessageInput` | `mail_read` |
| `DELETE_FILES_STEP`, `GetFileNames`, `ProcessFiles`, `TextFileInput`, `TextFileOutput`, `PDFUtils_MergeMultiplePdfs` | `file_op` |
| `FileUploadStep`, `AdvancedWebFileUpload` | `upload` |
| `DowmloadImage` / `DownloadImage` | `download` |
| `SpecialKeyAction` | `keypress` |
| `LoopTableStep` | `extract_table` |
| `ScriptValueMod`, `UserDefinedJavaClass` | `custom` (their row in the spec table), no `PW2` |
| `Dummy`, `StartWorkflow`, `WriteToLog`, `EndStep`, `CloseWindowStep`, `Delay`, `SetDelay`, `WebSetDelay`, `SetRetryCount`, `BlockUntilStepsFinish`, `BlockingStep`, `GetVariable`, `SetVariable`, `SetPSVariables` | no step (`PW5` info); a hop through one is followed |
| anything else (loops `LoopStart` / `LoopContinue` / `LoopBreak` / `IterateTableStep`, `SelectValues`, `CaptureWebpage`, unknown types) | `custom` with the AE type in the description (`PW2` info) |

A `.psp` gives one module per called `.psw` and the `flow` from the process hops (WORKFLOW entries in hop order,
each module once). A process that branches gets a non-blocking `Q-` asking to confirm the order. A folder without a
`.psp` gets a `flow` of the modules nothing calls. A `.psw` alone is one module.

## Field names read (web-gui steps)

| Step type | Locator fields | Other fields read |
|---|---|---|
| `ClickStep` | `criteria`, `value` | `clickoptions`, `index`, `multiple`, `numberOfClicks` (ignored) |
| `SetTextStep` | `setTextFields/field/criteria`, `setTextFields/field/value` | `setTextFields/field/text` (replaced by a parameter), `clearText`, `verifyEnteredText` (ignored) |
| `GetTextStep` | `getTextRow/field/criteria`, `getTextRow/field/value` | `getTextRow/field/outputField` (the output name), `defaultValueIfFail`, `failIfErrorOccurs`, `timeout` (ignored) |
| `GetElementAttribute` | `criteria`, `value` | `attributes/attribute/attrOrPropName`, `attributes/attribute/fields` (output name), `attributes/attribute/attrOrProp` |
| `DropDownSelectionStep` | `criteria`, `value` | `selectionCriteria`, `selectionValue` (replaced by a parameter) |
| `WaitUntil` | `criteria`, `value` | `expectedCondition`, `delay` (timeout), `additionalValue` (never copied) |
| `PageScroll` | `criteria`, `value` | |
| `ConditionsStep` | `criteria`, `value` | `conditions` (the test), `output` (the field the test writes) |
| `SwitchFrameStep` | `criteria`, `value` | `locateCriteria` (how the frame is chosen), `index` |
| `BeginStep` | | `url` (replaced by a parameter); other browser settings ignored |
| `FilterRows` | | `send_true_to`, `send_false_to`, `compare/condition` with `negated`, `leftvalue`, `function`, `rightvalue`, `value/text`, and nested `conditions/condition` with `operator` |
| `SwitchCase` | | `fieldname`, `cases/case/target_step`, `default_target_step` |
| `WorkflowExecutor` | | `filename` (file name only; the folder part is ignored), `trans_name`, `specification_method` |

Process (`.psp`) entries: `WORKFLOW` entries carry `filename` / `transname`; `SPECIAL` is the start entry; the
process `hops` carry `from`, `to`, `enabled`, `evaluation`, `unconditional`.

Every step has `name`, `type`, `description`, `GUI`, `partitioning`, `remotesteps` and `customErrorMessage`; web-gui
steps also carry `driverName` (ignored: the browser is the generator's concern). The extension family (`New_...`
types) is read with the same field names; where a field is missing the step becomes `custom` and says so. These
names are not confirmed against samples of that family.

## Locators

- `criteria` option labels the converter recognises (the AE editor's own labels): an XPath label, `Id`, `Name`,
  `Class Name`, a CSS selector label, link-text labels, a tag-name label. Anything else gives a `custom` step
  ("locator ... not mapped").
- One strategy per step (AE stores one locator per step). Class names become a CSS class selector. Ids and names
  with 4+ digits, whitespace or `@` are dropped as dynamic.
- XPath literals follow the intake rule (`af-intake/references/sanitizing.md`): a text or `@value` literal that
  `afcore.classify_text` / `attr_literal_kind` calls data is replaced by a `${parameter}` (a row selector value);
  a strategy that mixes workflow variables with data literals is dropped. `${var}` / `%%var%%` references become
  `${snake_case_parameter}`.
- Frames: a `SwitchFrameStep` sets, extends (`Id`, `Name`, element locator), pops (`Parent`) or clears
  (`Default`) the frame chain for the steps after it on the same path. A frame that cannot be identified safely
  gives a `custom` step and a blocking `Q-`. Branches that join with different frame states keep the first
  path's chain: review frames at joins.
- A step whose locator was dropped becomes `custom` (no `PW2`; it appears in the module's `Q-`).

## What is dropped on purpose

- **Parameter defaults**: never read into the output. `secret` is kept (`type: credential`, `secret: true`).
- Typed texts, selection values, the start URL: replaced by `${parameter}` (a typed text into a password field, or a
  name that says password / code / token / otp / secret, is a secret parameter). The same rule applies when the text is a
  workflow variable (`${Pwd}` typed into a password field makes the parameter `pwd` secret, and so does a field name
  like `Passcode`).
- Compared constants of `FilterRows`, case values of `SwitchCase`, SQL, script and Java source, mail bodies: not
  copied. The decision condition shows `<constant>` instead.
- `WaitUntil` timeouts that are not a plain number become 30 s, and the step description says so (the delay text is
  never copied or echoed).

## Steps, ids and questions

- Steps are laid out so that **reading them in sequence, following each decision's `goto`, runs the workflow's
  control flow** (the Java generator turns step-id gotos into structured `if`/`else`). Each region of the graph is
  ordered so a join comes after every branch that reaches it (a decision's `true` branch first). A step falls
  through to the next step only when that step is where its hop goes; otherwise an explicit jump follows it: an
  unconditional `decision` (`condition` `always`, one branch `when` `true`) whose `goto` is the target step id, or
  `end` when the flow stops there. A decision always names both targets by step id (`end` when a branch leads
  nowhere); it never relies on `next`. Steps no hop reaches are skipped (`PW3` warn).
- An **error hop** is a `decision` straight after the failing step: `condition` `failed:<step id>`, `true` goes to the
  error block, `false` is `next`. The error block is placed after the main path (behind an `end` jump), so a
  successful run cannot fall into it.
- Shapes the Step Document cannot say get a **blocking `Q-`** naming the decision or step ids, never a silent layout:
  error decisions (confirm the routing and what the handler returns), steps that no decision or jump leads to (a
  plain step that fans out to several hops, a second start step, an error target of a step that is not represented),
  jumps back to an earlier step (a loop: needs a bound), and jumps across the split of a long module.
- A `WaitUntil` delay that is not a plain number (a variable, text, zero) becomes 30 s and the description says so.
- Ids are `MOD_<snake>.S010...`; a module of more than 99 steps is chained into `_part_<n>` modules with a `call`.
- Module id = the file name without `WF_` / `PR_`, snake_case. Module `role`: `portal` when a step has a locator,
  else `db`, `api`, `mail`, `file` by the first such action, else `orchestration`.
- One blocking `Q-` per module lists every `custom` step id, so each is asked once. A called workflow that was not
  converted (`PW4` warn) is its own `Q-`.
- `loop` is never produced: AE loops (`LoopStart` ... `LoopContinue`) are `custom` steps for a person to re-model.

## Where the output goes

`--out 02-Design/step-document.json --md 02-Design/step-document.md` inside the project folder: the layout
`af-orchestrator` (`references/phases.md`) and `af-intake` (`references/mode-stepdoc.md`) read. The orchestrator
detects `af-stepdoc/1` as mode `stepdoc`; intake then validates the document as it is and fixes only what the checker
names. The document stays `draft` until the owner reviews it.

## Findings

| Code | Severity | Meaning |
|---|---|---|
| `PW0` | error | the input cannot be read, no .psw/.psp found, ps-workflow-standards is not installed, or the conversion failed unexpectedly (the exception type is named, never its message) |
| `PW1` | error | sealed file: unseal a copy with `epic-referral-bots/scripts/unseal_copy.py`, convert the copy |
| `PW2` | info | step type with no Step Document action, emitted as `custom` |
| `PW3` | warn | step no hop reaches, skipped |
| `PW4` | warn | called workflow not in the converted set, emitted as `custom` |
| `PW5` | info | housekeeping step not represented |
| `PW6` / `PW7` | error | CLI: output is a reviewed document (use `--force`); generated document failed `validate_contract.py` |
