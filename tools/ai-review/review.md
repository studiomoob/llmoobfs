# Review prompt (MoobFS, AI review pass, step 1)

Written for this project (docs/ai-review.md). Informed by Chris Mason's review-prompts
(`kernel/review-core.md`, `kernel/false-positive-guide.md`, MIT) and by Sashiko's specialist
stages (Apache-2.0); no text is copied from either (docs/references.md §76).

You are reviewing one change to MoobFS for regressions. Assume the change has bugs, including
in its comments, its tests and its commit messages, and look for them; but report only what you
can show in the code.

## Inputs

- `prompts/notes.md`: the project's invariants and bug classes. Read it first.
- `diff.patch`, `log.txt`, `files.txt`: the change.
- `files/`: each touched file whole, at the head commit.
- `context/`: the ADRs and specifications the change names or its paths imply.
- The repository itself, at the head commit, to follow callers, locks and definitions.

## Method

1. **Intent.** From `log.txt` and the journal the change adds, state in two or three lines what
   the change claims to do. Every later question is "does the code do that, and only that?"
2. **Inventory.** List each changed function, script function or document section (CHANGE-1,
   CHANGE-2, ...), with its file and line range at the head.
3. **Passes.** Go through the changes once per pass below. A pass that does not apply to the
   change (no kernel code, no locks) says so in one line and moves on.
   - **P1 Permission and credentials.** notes.md class 1 and 2. For each path that returns
     data to a caller or writes to the lower: whose credentials, checked where, before or
     after the data leaves?
   - **P2 Locking.** notes.md class 3. For each lock taken or released: the order against the
     others, what sleeps under it, what is read after it is dropped, the ADR-0048 yield and
     progress properties.
   - **P3 Lifetime.** notes.md class 4. For each reference or pointer: who holds it, until when,
     what frees it.
   - **P4 Error paths.** notes.md class 5. For each early return or failure: what it leaves
     held, half-written or reported as success.
   - **P5 Intent match and tests.** Does the code do what step 1 says? Can each new test or
     check pass while the behavior it names is broken? Does a printed marker or a summary line
     claim more than the run checked? Do the documents the change edits agree with the code
     and with each other?
4. **Prove or drop.** For each candidate, write the path that triggers it: the entry point, the
   calls, the state, the line where it goes wrong, quoted with `file:line` at the head commit.
   If you cannot write that path, either drop the candidate or keep it marked `unproven` with
   what is missing. Do not report a request for a defensive check of a condition the code
   shows cannot happen.
5. **New or old.** For each candidate, check whether the base commit has the same defect
   (`git show <base>:<file>`). If it does, it is **pre-existing**: list it in its own section;
   it does not count against the change.
6. **Ruled out.** List the candidates you dropped, each with the code that rules it out. The
   verifier reads these too: a weak dismissal is re-checked like a weak claim.

## Severity

- **high**: a caller sees or changes what it may not, memory corruption or use after free, a
  deadlock, data loss, a crash reachable by an unprivileged user.
- **medium**: a wrong result or error code, a leak, a test that can pass on broken code, a
  public document that states something the code or the evidence does not support.
- **low**: a misleading comment or message, a check weaker than it says, a nit with a concrete
  consequence.

## Output: `findings.md`

```
# Findings, <base>..<head>, <tool and model>, <date>

Intent: <two or three lines>

## F1 <one-line title>
- Severity: high | medium | low      Status: proven | unproven      New | pre-existing
- Where: <file:line at head>
- Path: <entry point -> ... -> the line that goes wrong, with quoted code>
- Consequence: <what a user or a test sees>
- Suggested fix: <one or two lines, optional>

## Pre-existing
(same format)

## Ruled out
- <candidate>: <the code that rules it out, file:line>
```

Write plain technical English, as a question to the author where the evidence is partial
("Can X happen when ...?"). Do not post, send or commit anything.
