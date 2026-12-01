# <Portal name> automation family: overview

<One paragraph: what the family automates for which kind of client, and the shared engine.>

## Lifecycle

<A short diagram or numbered list: which automation starts first, what each one hands to the next, how they are
chained (queue, REST call, file, schedule).>

## Shared building blocks

| Block | Used by | What it does |
|---|---|---|
| <shared module or service> | <automations> | <one line> |

## Contracts between automations

| From | To | What is passed | Where (parameter, file, table) |
|---|---|---|---|
| <Automation 1> | <Automation 2> | <data> | <where> |

## Login and session variants

| Variant | Used by | Notes |
|---|---|---|
| <variant, e.g. password only / one-time code> | <clients or automations> | <what differs> |

## Credential parameters by automation

| Automation | Parameter (name only, never a value) | Used for |
|---|---|---|
| <Automation 1> | `<parameter>_credentials` | <portal / database / mailbox> |

## Decision table: which automation for which request

| The request is about | Start with |
|---|---|
| <situation> | <automation or reference file> |

## Open questions

- <Anything this overview does not yet settle.>
