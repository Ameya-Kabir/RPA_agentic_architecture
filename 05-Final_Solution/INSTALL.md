# Installing automation-factory 0.1.0

The plugin is a set of skills. Nothing needs to be built to install it, and no admin rights are needed.

## Prerequisites

| Need | Detail |
|---|---|
| Claude Code | with plugin support (`claude plugin --help` works) |
| JDK 17 or newer | any newer JDK works (this has been used with JDK 26). `java -version` must work in the shell Claude Code uses. |
| Google Chrome | the installed Chrome is used for the browser tests. No browser is downloaded. |
| Internet | the first Maven build downloads Maven and the project dependencies. |
| `PS_HOME` (optional) | the Process Studio folder. Only for the AutomationEdge target. Without it, AE stops at the design handoff. |

**No admin rights and no Maven install.** Each generated project carries the Maven Wrapper (`mvnw` / `mvnw.cmd`),
which fetches Maven into the user's own profile on the first run. Do not install Maven, and do not use an installer,
`setx` or a global `mvn`.

## Install route 1: local marketplace (normal use)

Replace `<repo>` with the folder that holds `03-Implementation` (quote it if the path has spaces or brackets).

```
claude plugin marketplace add "<repo>/03-Implementation"
claude plugin install automation-factory@af-local
```

Start a new Claude Code session. All nine skills are available: `af-orchestrator`, `af-standards-core`,
`af-intake`, `af-stepdoc-from-workflow`, `af-requirements`, `af-design`, `af-gen-java-selenium`,
`af-gen-playwright`, `af-test`.

To remove it: `claude plugin uninstall automation-factory@af-local`, then
`claude plugin marketplace remove af-local`.

## Install route 2: development (no install)

Load the plugin folder for one session only:

```
claude --plugin-dir "<repo>/03-Implementation/automation-factory"
```

Edits to the skills show up in the next session. Do not use this together with route 1 for the same plugin.

## Use

In a project folder, say: "Use af-orchestrator: build the automation from these journey files" (or a BRD, a Step
Document, HTML). Reply to the two gates (requirements, design) when asked.

## Behind a TLS-inspecting proxy

If Maven cannot download because a company proxy re-signs HTTPS, make Java trust the Windows certificate store. In
the shell that runs the build:

```
set MAVEN_OPTS=-Djavax.net.ssl.trustStoreType=Windows-ROOT
```

(PowerShell: `$env:MAVEN_OPTS = "-Djavax.net.ssl.trustStoreType=Windows-ROOT"`.) Only the plugin's own test suite adds
this option itself (on Windows, unless a trust store type is already set). Maven runs that an agent starts through
`mvnw.cmd` do not: the skills (`af-gen-java-selenium`, `af-test`) tell the agent to set `MAVEN_OPTS`
before running Maven, and setting it in your shell as above makes that unnecessary. Never disable certificate checks.

## Notes per target

- **java-selenium:** needs the JDK, Chrome (Layer B tests run in headless Chrome; without Chrome they are reported
  as not run, never as passed) and internet for the first build.
- **playwright:** uses the installed Chrome through the `chrome` channel, so no browser download is needed by
  default. `AF_BROWSER_CHANNEL` selects another channel such as `msedge`. The shaded jar is about 238 MB.
- **ae:** set `PS_HOME` to the Process Studio folder to run the simulator and to unseal workflow copies.

## Run the plugin's own tests

From the repository root:

```
set AF_REQUIRE_MAVEN=1
python -I -B 04-Testing/run_all_tests.py
```

Python 3 standard library only. `AF_REQUIRE_MAVEN=1` turns a skipped Maven or Chrome test into a failure. Without
it, those tests skip with their reason on a machine that has no JDK or Chrome.

## What a test pass means

A pass proves the generated bot against fixtures and the simulator. It does not prove the real portal, the real
credentials or the real data. Run the bot against the real system yourself, UAT first.
