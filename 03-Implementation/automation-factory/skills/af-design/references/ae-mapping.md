# Step Document → AutomationEdge mapping

Used by af-design when the target is `ae` (spec section 9.3), to fill the "what it maps to in the target" column of
`design.md` and the traceability table of `<project>-design.md`. `af-stepdoc-from-workflow` reads the same table
in reverse. af-design only plans. `ae-automation-designer` and `ae-workflow-gen` author and validate the files,
and `ps-workflow-standards` checks them.

## Actions (spec 9.3)

| Step doc action | AE step type (prefix) |
|---|---|
| click | ClickStep (`WC_`) |
| set_value | SetTextStep (`WSV_`) |
| get_value | GetTextStep (`WGV_`) |
| wait | WaitUntil (`WU_`) |
| decision | FilterRows (`FR_`) / ConditionsStep (`WEC_`) |
| call | WorkflowExecutor (`WE_`) |
| loop | LoopTableStep (`WT_`) / LoopStart (`LS_`) |
| db_query | DynamicSQLRow (`DSR_`) / TableInput (`TI_`) |
| api_call | AdvancedRestClient (`ARC_`) |
| mail_send / mail_read | Office365_SendEmail (`SM_`) / Office365_EmailMessageInput (`EM_`) |
| custom | ScriptValueMod (`MJS_`) or UserDefinedJavaClass (`UDJC_`) |
| locator frames | SwitchFrameStep (`WSF_`) before the step |

- **Frames.** One `WSF_` step per frame change, outermost frame first, before the first step that uses a locator
  inside that frame. Switch back to the top document before using a locator with `frames: []`.
- **Two choices in one row.** For `decision`, use `WEC_` for a test on the page (element present, text shown)
  and `FR_` for a test on data already read. For `loop`, use `WT_` over the rows of a table that was read and
  `LS_` for a counted or condition loop. For `custom`, use `MJS_` for a small script and `UDJC_` for Java.
  Name the choice in the design, never "either".

## Actions with no row in the spec table

These actions have no row in the spec table: `navigate`, `select_option`, `keypress`, `scroll`, `assert`,
`extract_table`, `download`, `upload` and `file_op`. Do not invent a step type or a prefix for them.

- Some step types in the `ps-workflow-standards` prefix list are likely matches, but they are candidates only:
  - `select_option` → DropDownSelectionStep (`DDS_`)
  - `scroll` → PageScroll (`WPS_`)
  - opening the portal (`navigate`) → Begin (browser) (`SB_`), and closing it → End (browser) (`EB_`)
- Write each one in the handoff as `[TODO] step type: confirm with ae-workflow-gen (candidate: <type>)`.
- Write an action with no candidate as `[TODO] step type: ae-workflow-gen to choose`.

## Modules and files

| Step doc | AE handoff (`<project>-design.md`) |
|---|---|
| The `flow` module (orchestration) | The main `PR_<Purpose>.psp`. Its parameters are the published input form |
| A module with one job (`role: portal`, `file`, …) | A child `WF_<Purpose>.psw`, in a folder named for its function |
| A module that two or more modules `call` | `Utilities/WF_<Purpose>.psw` |
| `process.parameters` with `secret: true` | `secret=Y` parameters or Credential sub-fields; never a value |
| A module's `on_error` | That file's try/catch, or the shared failure path (failure funnel) |

The shape follows `ae-automation-designer`: SIMPLE is one self-contained `.psw`. MEDIUM or COMPLEX is a main
`.psp` with child `.psw` files. The handoff marker must name both:
`<!-- ae-design-handoff:v1 | shape: <SIMPLE|MEDIUM|COMPLEX> | main: <Main_File.psp> -->`.

## Result convention

Use the same words in every target: **Complete** (the run did its job), **Diverted** (a graceful end with nothing
to do, such as no data or an item skipped by a rule), **Failure** (a hard error, funnelled to the failure end).
Every terminal branch of every AE file ends in one of the three.
