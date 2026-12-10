# <Portal name> development playbook

## Change an existing automation

1. Find where the rule lives (`references/overview.md`, then the automation's reference).
2. Run the standards checker with the sample project as reference.
3. Make the change in the smallest module; list the sibling automations that carry a copy of it.
4. Re-run the checks and the simulated tests; record what was not proven.

## Onboard a new client

| Step | Ask or do | Where the answer goes |
|---|---|---|
| 1 | <the client's own values: names, folders, recipients> | <parameter file> |
| 2 | <login variant> | <parameter> |
| 3 | <environment: drivers, plugins, libraries> | <install note> |

## Test

- <Which cases every change needs, which layer proves them, what only the owner can test on the real system.>

## Debug

| Symptom | Likely cause | Check |
|---|---|---|
| <symptom> | <cause> | <where to look> |

## Review checklist

- [ ] No client value copied from a sample.
- [ ] Credentials only through parameters ending `_credentials`.
- [ ] <Domain-specific check.>

## Known pitfalls

- <Pitfall, how it shows, how to avoid it.>
