# What each test layer proves

Copy the rows of the layers that ran, verbatim, into the "Does not prove" section of every `report.md`.
Add the closing line below it.

| Technology | Layer | What runs | Proves | Does not prove |
|---|---|---|---|---|
| Java / Playwright | Layer A: flow logic | JUnit, flows with fake pages whose behaviour comes from each TC's `page_states` | every decision outcome, error and retry path, result convention, output mapping | anything about real pages |
| Java / Playwright | Layer B: fixture pages | JUnit, real page implementations in headless Chrome against `fixtures/*.html` | every locator resolves (incl. frame path), set/get round-trip, waits fire, table extraction | that the real portal matches the fixtures |
| AE | back end | `ps-workflow-standards/scripts/simulate_flow.py` with cases written from TCs by `ae_cases_bridge.py` | wiring, variables, scripts (only when the Rhino engine ran), routing | UI behaviour (only a forced error hop is modelled: a click, frame switch or wait otherwise always succeeds, no XPath is tested); any database, REST, mail or file result; User Defined Java Class code; multi-row streams (one row, loops cut after the loop cap); parallel steps; the real values behind the invented stub rows; a run on the AE server |

Closing line, always: "Nothing here ran against the real system. The owner runs it there (UAT first)." Then the
command. Target `java-selenium`: `mvnw -q -B -DskipTests package`, then
`java -jar target/<artifactId>-0.1.0.jar --config <properties file>` (the template pom shades a jar whose main
class is `App`; `<artifactId>` is in the project's `pom.xml`; secrets come from the `AF_*` environment variables).
Other targets: the run instruction in `design.md`; if it has none, say that the owner must name it.

Reading the environment: `environment.browser: false` means Layer B did not run; say so in the report, and the
verdict cannot be PASS while a P1/P2 case exists. `environment.maven: false` means neither layer ran.
A skipped Layer B method (Chrome could not start, `UNSYNTH`) is never a pass: the verdict is INCOMPLETE and the
results list the skipped method keys. For AE, `environment.ae_simulation: false` means the simulator did not run
("ready for manual simulation"): every case is `skip`; `environment.scripts_run: false` means script results are
placeholders, and the verdict cannot be PASS while a P1/P2 case exists. `UNSYNTH` fixture warnings are listed in the
report with the locator. The final package prints the environment and only the rows of the layers that ran.
