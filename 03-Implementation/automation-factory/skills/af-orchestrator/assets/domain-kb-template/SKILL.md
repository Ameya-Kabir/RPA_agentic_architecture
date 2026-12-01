---
name: <domain-kb-name>
description: <One paragraph, third person. Domain knowledge, sample automations and reusable modules for the <Portal name> automation family (<list the automations by name>). Use when the user works on, debugs, documents or onboards a client for any of them, or mentions <the portal's own words>, <its login or navigation terms>, <where its drivers, plugins or libraries go>.>
---

<!--
Template written by af-orchestrator (kb-proposals.md feeds it). Replace every <...>. Delete this comment.
Rules for the owner who promotes proposals into a real domain skill:
- No recorded value, user id, patient/customer data, URL with an identifier, or secret anywhere in the skill.
- Name things by their role (<Portal name>, <client A>); a client's own values are asked for per client, never copied.
- Keep this file short and routing-oriented; the detail lives in references/.
-->

# <Portal name> automations

<Two or three sentences: what the family is, what it runs on (browser engine, database, files, queues), and what a
reader gains from the reading time. Say which skills teach how to author and which one (this) teaches what these
particular automations do.>

## Division of labour with the other skills

| Task | Authority |
|---|---|
| Understand an automation, find where a rule lives, plan a client onboarding, answer "why did it do X" | **this skill** |
| Standards for every build (naming, parameters, module size, checkers) | `<standards skill>` (**load it first**) |
| Design a new or multi-file automation, impact analysis | `<design skill>` |
| Create or edit the workflow files | `<authoring skill>` |

When a request changes a file, load the standards and authoring skills too and follow their rules. Do not
duplicate or override them here.

## Start here (route by request)

1. **Which automation, what is the lifecycle?** -> `references/overview.md`.
2. **One automation in depth** -> `references/<automation>.md` (same sections for each: core logic, conditions,
   client-specific variations, prerequisites and credentials, known quirks).

   | Automation | Doc |
   |---|---|
   | <Automation 1> | `references/<automation-1>.md` |
   | <Automation 2> | `references/<automation-2>.md` |
3. **Building or changing from modules** -> "Modules" below and `references/module_catalog.md`.
4. **Portal selectors, frames, what is clicked** -> `references/ui-reference.md`.
5. **How to change, onboard, test, debug, review** -> `references/playbook.md`.
6. **See real files** -> `assets/samples/<automation>/` (sanitized, read-only learning copies).

## Modules

`assets/modules/` holds the master copies of the reusable modules, sanitized.

| Folder | Layer | Contents |
|---|---|---|
| `assets/modules/<layer-1>/` | <shared services> | <module kinds> |
| `assets/modules/<layer-2>/` | <portal workers> | <module kinds> |

How to use them:

1. Read `references/module_catalog.md`, pick the modules, copy them into the new project, set parameters.
2. Names follow the standards skill. Credentials end `_credentials`.
3. **Client-specific values are never copied.** <List the kinds: names, locations, recipients, folders.> Ask per client.
4. <Any rule specific to this family: a dispatcher, a worker per document type, a drift check.>
5. <What the library does not hold, and where to take it from.>
