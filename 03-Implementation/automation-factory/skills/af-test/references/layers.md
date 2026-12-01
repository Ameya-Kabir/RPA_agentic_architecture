# What each test layer proves

Copy the rows of the layers that ran, verbatim, into the "Does not prove" section of every `report.md`.
Add the closing line below it.

| Technology | Layer | What runs | Proves | Does not prove |
|---|---|---|---|---|
| Java / Playwright | A: flow logic | JUnit, flows with fake pages whose behaviour comes from each TC's `page_states` | every decision outcome, error and retry path, result convention, output mapping | anything about real pages |
| Java / Playwright | B: fixture pages | JUnit, real page implementations in headless Chrome against `fixtures/*.html` | every locator resolves (incl. frame path), set/get round-trip, waits fire, table extraction | that the real portal matches the fixtures |
| AE | back end | `simulate_flow.py` with cases written from the TCs | wiring, variables, scripts, routing | UI behaviour (stubs) |

Closing line, always: "Nothing here ran against the real system. The owner runs it there (UAT first):
`<command from design.md or the project's run instructions>`."

Reading the environment: `environment.browser: false` means Layer B did not run; say so in the report, and the
verdict cannot be PASS (its P1/P2 cases are `skip`). `environment.maven: false` means neither layer ran.
A skipped Layer B case is never a pass. `UNSYNTH` fixture warnings are listed in the report with the locator.
