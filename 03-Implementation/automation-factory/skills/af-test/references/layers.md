# What each test layer proves

Copy the rows of the layers that ran, verbatim, into the "Does not prove" section of every `report.md`.
Add the closing line below it.

| Technology | Layer | What runs | Proves | Does not prove |
|---|---|---|---|---|
| Java / Playwright | Layer A: flow logic | JUnit, flows with fake pages whose behaviour comes from each TC's `page_states` | every decision outcome, error and retry path, result convention, output mapping | anything about real pages |
| Java / Playwright | Layer B: fixture pages | JUnit, real page implementations in headless Chrome against `fixtures/*.html` | every locator resolves (incl. frame path), set/get round-trip, waits fire, table extraction | that the real portal matches the fixtures |
| AE | back end | `ps-workflow-standards/scripts/simulate_flow.py` with cases written from TCs by `ae_cases_bridge.py` | wiring, variables, scripts, routing | UI behaviour (stubs) |

Closing line, always: "Nothing here ran against the real system. The owner runs it there (UAT first)." Then the
command. Target `java-selenium`: `mvnw -q -B -DskipTests package`, then
`java -jar target/<artifactId>-0.1.0.jar --config <properties file>` (the template pom shades a jar whose main
class is `App`; `<artifactId>` is in the project's `pom.xml`; secrets come from the `AF_*` environment variables).
Other targets: the run instruction in `design.md`; if it has none, say that the owner must name it.

Reading the environment: `environment.browser: false` means Layer B did not run; say so in the report, and the
verdict cannot be PASS (its P1/P2 cases are `skip`). `environment.maven: false` means neither layer ran.
A skipped Layer B case is never a pass. `UNSYNTH` fixture warnings are listed in the report with the locator.
