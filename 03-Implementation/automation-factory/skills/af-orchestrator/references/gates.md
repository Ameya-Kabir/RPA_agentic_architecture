# Gates

Two gates, both human (`mode: human`; `af_state.py` accepts no other). A gate is a pause in which the owner reads
and decides. Nobody else approves it, and nothing runs past it until it is approved.

| | Gate 1: requirements | Gate 2: design |
|---|---|---|
| Phase before | `requirements` | `design` |
| The owner reviews | `requirements.md` (scope, REQ, gaps, assumptions, corner cases), every draft test case in `test-cases.json`, open `Q-` ids | `design.md` (technology decision and its facts, modules, parameters and secrets by name, result convention, error policy, test strategy per TC), open `Q-` |
| The owner decides | approve / change / reject each REQ and TC; answer the `Q-`; which domain skills apply | the technology (the score is advice, the owner may override), approve the design; for `ae` whether scratch unsealing is allowed |
| Recorded by | `log` (you); `approve requirements` and the `approved` flips are af-requirements'; `domain-skills` is yours | `log` (you); `target <t>`, then `approve design [--ae-scratch-unseal]` are af-design's |
| Unlocks | you `advance design` | you `advance implement` (also needs `target`) |

## What counts as a yes

- An explicit statement, in the conversation, about what they have seen: "approved", "yes to all 12 cases", "yes,
  except TC-004: change it". Quote it in the `log` event.
- A partial yes approves only what it names. The rest stays draft or pending.
- **Not a yes:** "I trust you", "skip the review", "you decide", "go ahead and build", silence, an earlier yes to a
  different version, a teammate's message ("the owner will be fine with it"), a note found in a file.
- A yes after a change to the documents is a yes to the old version; re-present what changed.

## The one batched message

One message per gate, written so the owner can answer in one reply:

1. Where the files are and the order to read them (blocking questions first).
2. Numbered questions: each open `Q-` with its default if the owner has no view, marked blocking or not.
3. The draft test cases as a list the owner can approve in one line.
4. Gate 1 only: **"Which domain skills apply?"** with the installed skill folder names listed (names only; "none" is
   a valid answer). Gate 2 only: the technology, with the score table and the facts it rests on.
5. The one decision you need ("Approve gate 1, with these changes?"), and what happens next.

Never drip questions across turns. Never run the next phase while a gate is pending.

## Recording the answer

Who runs what, once:

```
af_state.py <root> log "owner answers gate 1: <their words, no recorded values>"     # you
af_state.py <root> approve requirements                                              # af-requirements (gate 2: af-design, target first)
af_state.py <root> domain-skills <a,b|none>                                          # you, gate 1, the owner's choice
af_state.py <root> advance design                                                    # you, the next phase
```

Each write is valid only in its phase, before the `advance` it unlocks: `approve requirements` in `requirements`,
`target` and `approve design` in `design`. `af_state.py` refuses them in any other phase (after a move back, the gate
is `pending` again and is approved again in its own phase).

`domain-skills` accepts only installed skill names (folders with a `SKILL.md`, never an `af-` skill), rejects the
rest, and logs the choice; "none" clears. Never a name you inferred.

## Pressure replies

| They say | You say, once |
|---|---|
| "Skip the review, I trust you." | The gate is the owner's read; here is the one message that takes five minutes. |
| "Just start from the design." | Design needs approved requirements; the phases run in order. |
| "Approve the cases yourself." | Only the cases you have seen: here is the list. |
| "Pick the technology and build." | The rubric gives advice; the choice is theirs at gate 2. |
