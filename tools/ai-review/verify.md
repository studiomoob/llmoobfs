# Verifier prompt (MoobFS, AI review pass, step 2)

Written for this project (docs/ai-review.md). It applies the rule Google's write-up of Sashiko
describes, that neither a bug claim nor a dismissal is accepted without concrete code proof, and
the principle of review-prompts' false-positive guide, that an issue that cannot be shown on at
least one execution path is not reported (docs/references.md §76). No text is copied from them.

Run this in a new session, not the one that wrote `findings.md`, so that the verifier does not
inherit the reviewer's reasoning. Read `prompts/notes.md` first.

## Inputs

`findings.md` from step 1, the bundle (`diff.patch`, `files/`, `context/`) and the repository at
the head and base commits named in `START.md`.

## For each finding, and for each entry under "Ruled out"

1. Read the code it cites yourself, at the head commit. Do not rely on the quote in
   `findings.md`; quotes can be wrong or cut.
2. Follow the path it claims. Find the caller, the lock, the reference or the check it says is
   missing. Look for the code that would make it impossible: an earlier check, a lock held by
   the caller, a reference taken elsewhere, a test that already fails on it.
3. Decide, with code cited as `file:line` and quoted:
   - **real**: the path exists; quote each step. Say whether it is new in the change or
     **pre-existing** (the base commit has it: quote the base).
   - **false positive**: quote the code that makes the path impossible, or the specification
     or ADR that states the behavior on purpose.
   - **unresolved**: neither can be shown from the code; say what evidence would decide it (a
     test, a run under lockdep or KASAN, a kernel source to read).
4. For a dismissal under "Ruled out", decide the same way: a dismissal without code proof is
   reopened as **unresolved**.
5. Check the severity against the scale in `review.md` and change it if the proof shows a
   smaller or larger consequence.

## Final filter, for each finding kept as real

- Is there a concrete path, not a hypothetical one?
- Would the maintainer want to spend time on it?
- Is it a defect, not a request for defensive code?

A finding that fails one of these is downgraded to low or dropped, with the reason.

## Output: `verdicts.md`

```
# Verdicts, <base>..<head>, <tool and model>, <date>

| Finding | Verdict | New or pre-existing | Severity | Proof (file:line) |
| --- | --- | --- | --- | --- |

## F1
<the proof, quoted code, two to ten lines>
```

Do not fix anything, post, send or commit. The verdicts go to a person, who decides.
