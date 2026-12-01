# <Portal name> UI reference

What the automations click and read. No recorded value, identifier or personal data; locators are the stable ones
(id, name, test hook), never an absolute path or a generated id.

## Page and frame map

| Area | How it is reached | Frame path | Notes |
|---|---|---|---|
| <Login page> | <URL pattern with no identifiers> | none | <wait to use> |
| <Main frame> | <after login> | `<frame 1>` > `<frame 2>` | <what is inside> |

## Locators

| Locator (`LOC_<snake>`) | Strategy list (by: value) | Frame path | Seen on | Remarks |
|---|---|---|---|---|
| `LOC_<name>` | id: `<id>`; css: `<selector>` | <path or none> | <page> | <waits, stale after refresh, ...> |

## Waits and timing

| Situation | What to wait for | Typical timeout |
|---|---|---|
| <page load, grid refresh, download> | <condition> | <seconds> |

## Pop-ups, alerts and interruptions

| What appears | When | How to handle |
|---|---|---|
| <dialog or banner> | <condition> | <action> |

## Quirks

- <Behaviour that surprised someone once: what, where, the workaround.>
