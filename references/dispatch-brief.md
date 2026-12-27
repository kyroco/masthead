# Dispatch brief

Two hooks read every `Agent` call. `hooks/agent-brief-gates.sh`, in the
plugin's hooks folder, runs the one brief check, the model option and the
dispatch record, and joins their refusals into one message. When none
refuses and the model option filled in a model, it passes that on, the only
Masthead hook that changes an `Agent` call. `hooks/skill-review-gate.py` runs
on its own.

## The shape

```
Fix review findings 1, 2 and 3 in the connection pool.

Finding 2 needs a genuinely dead process rather than a stub returning an error
tuple, because a stub does not take the supervisor with it.

Run the korium agent_search tool before you start, capture decisions and
reversals with agent_capture as they happen, and capture one handoff before you
return.
```

Name a model on the call when the agent should run on something other than
Opus; see `model-choice-gate.sh` below. Nothing checks that a brief carries what Korium found: pass it on because the agent needs
it, never for a gate.

## The reviewer's brief

Two `masthead-reviewer`s get the same brief, in one message, so they review side by
side and blind. It gives the issue and what the change is held to, and
nothing of your account of the change: no claims, no did-not-prove list, no
summary. The `Tests:` line gives names only, never how you looked.

```
read_only: true
This is a review; you change no code.

Issue: <the key, such as XYZ-34, or the number>.
Review <the diff command, with the head commit>, on branch <branch>.
ADR: <the ADR's path in this checkout>, or "none".
Architecture doc: <the path after found from project_fact.py --architecture-doc-status>, or "none recorded" only for unset.
Principles: <the file that holds the project's principles, such as CLAUDE.md>.
Mockup: <the mockup pages the ADR or the issue names>, or "none".
Who uses this: <the README's opening paragraph, quoted>.
Measured: <each query the database designer measured, with its answer>, or "none".
Tests: <each line of the issue's What must still be true, with the file and name of its test>, or "none".
Test labels: <what project_fact.py --test-labels prints>.
Findings file for your re-check: <state>/review/findings-masthead-reviewer-<name>.json, where <state> is
the folder `project_fact.py --state-path` prints and <name> is the issue's key in lowercase with the
short head commit this review reads, such as xyz-34-3f9a2c1. Write the real path, never the placeholder.

Use code_locate with repo "<repo value>" and branch "<branch>" before
reading code.
```

If the architecture doc lookup reports `missing` or `invalid`, give the reason
and recorded path and ask for the correct path before dispatch. If the lookup
fails, report the error and stop.

The reviewer reads the issue itself and holds the change to the issue's
words, not the brief's. Give the two the same `<name>`: only the one that
re-checks writes the file. Its brief names no Korium memory search, since
it holds only `code_locate`. Its shell is read-only
(`hooks/shell-read-only.py`).

Use SendMessage with the reviewer's agent id for step 5b of `worker.md`.
Resume the first reviewer to merge and the second only to verify any
`one pending` findings. Resume the first for the single re-check in step 5d,
always, even with nothing to answer: that re-check writes the findings file
the push gate asks for.
A resumed reviewer is not a new dispatch, so no brief check reads it.

**The security reviewer's brief** has the same lines, with two more: under
an exact `Claims:` line, the repository's security conventions (its
CLAUDE.md and `docs/conventions/` where it has them), one `- ` bullet each,
and the findings file `<state>/review/findings-security-reviewer-<name>.json`
in place of the reviewer's. The check reads a line that is exactly `Claims:`
at column zero, with no marker before it and nothing after the colon, and
the next non-blank line must be a `- ` bullet of at least four words. Only
the first `Claims:` line is read. Any other spelling (`**Claims:**`,
`1. Claims:`, claims on the same line) is refused with the form to use.

**A review helper starts no database and copies no code tree.** The
reviewer and the security reviewer are each told never to start a database,
a cache or a container, never to run a script that brings one up or a test
that needs one, never to copy, clone, archive or check out the repository
into a scratch folder, and never to compile. A helper reads the code where
it is and may run a test that needs no database in your tree. A claim only a
database test could prove comes back as not sure, and your one pre-push run,
or CI, settles it. Nothing enforces this, except that every review helper's
shell (`hooks/shell-read-only.py`) refuses a command that copies, deletes,
changes git, reaches the network or starts something; a test it runs can,
so the rest is in each helper's instructions.

## The database designer's briefs

The first line names its job, and `designer-gate.py` reads it: only a brief
that opens `Design:` or `Evaluate:` lets the designer run a database
program (psql, pg_restore, createdb or dropdb, by its path or inside docker
exec); in a review it only reads.
Its examples are in `references/query-examples.md`.

```
Design: <what the decisions add or change>
Decision record: <path>
Snapshot: <the large database snapshot, restored as a copy, and how to reach it>
Schema: <path>; code that reads and writes the tables: <paths>
```

```
Review: <issue key>
Diff: <base>..<head>
SQL sent: <each changed query's SQL as the code sends it, and every query that reads a table or index the change alters, touched or not>
Measurements: <each one's EXPLAIN (ANALYZE, BUFFERS) output from the evaluation, on a fresh restore of the design's snapshot migrated to the branch>
Drift:
- <each difference from the issue's Database design, and why; a query the design lacks names the evaluation that measured it>
```

It reads the design from the issue's `Database design` itself. A difference
the `Drift:` list does not give a reason for is sent back.

```
Evaluate: <files or folder>
SQL log: <path of a test run's SQL log over that code>
Snapshot: <the large database snapshot, restored as a copy, and how to reach it>
Measure: <from a worker: each query its change adds or changes, or that reads a table it alters, what it returns, and who calls it>
```

A designer resumed with another message keeps the job of the brief it was first sent, so send a new designer for a new job. A worker writes its own queries by `references/query-examples.md` and sends `Evaluate:` with a `Measure:` line for each one, then puts in the better version the designer writes for any query that needs one. A person or a foreman sends it to sweep existing code: a whole repository is
evaluated one folder per brief, so each fits in one run.

## A review of existing code

`/masthead:setup` step 10 (`skills/setup/architecture-review.md`) sends
three architecture reviewers a batch, one per lens family, then one
adjudicator for the run. Nothing of yours goes in either brief: no summary
of the code and no opinion of it.

Each reviewer's brief:

```
read_only: true
This is an architecture review of existing code; you change no code.

Sweep: the files listed in <the list path next prints>, at commit <the ledger's head>.
Lenses: <the family's lenses: Direction, One way in and out; or Call shape, Seams; or What each build carries, Leftovers, Tests and checks>.
Write your findings to
<state>/review/findings-architecture-reviewer-sweep-<batch id>-<family>.json (the real path).
ADR: none
ADR alignment: none, this reviews existing code against the doc
Architecture doc: <the path after found from project_fact.py --architecture-doc-status>
Principles: <the file that holds the project's principles>, or "none".
Mockup: none.
Who uses this: <the README's opening paragraph, quoted>.

Use code_locate with repo "<repo value>" before reading code.
```

The brief check refuses it without three exact lines: `ADR: none` (or a
path, never a link), `ADR alignment: none, <why>` with the reason in at
least three words, and `Architecture doc:` naming the doc. Only `unset`
allows `none recorded`. A missing file or invalid path stops the review.
The family is
`boundaries`, `calls-seams` or `builds-upkeep`, so the three files of a
batch never overwrite each other.

The judge's brief:

```
read_only: true
This is a judging job for a review of existing code; you change no code.

The code is <the repository> at <the ledger's head>.
The reviewed parts are:
<each part of the batches those findings files came from, one per line>
The findings files are:
<each file `findings --ledger <L>` prints, one per line>
Architecture doc: <the recorded path>
Principles: <the principles file>, or "none".
Who uses this: <the README's opening paragraph, quoted>.
Not reviewed: <what the script's left prints, or "nothing">.
```

**Index before you dispatch.** A reviewer has a read-only shell and cannot
re-index, so a stale index sends it to `rg`. Run `korium-cli index` in the
checkout after the last commit and before the dispatch, and give the branch in
the brief. Nothing checks this.

## What each check wants

**`dispatch-record-gate.sh` is a record, not a check.** It appends each dispatch
to the checkout's `<state>/dispatches.tsv` (the folder `project_fact.py --state-path`
prints), with the model the agent runs on (the call's `model` field, as the
model option filled it in, else the agent file's `model:` line), its outcome: `dispatched`, or `refused`
when a check refused it, and the checkout's branch.

**`model-choice-gate.sh`. An agent that names no model runs on Opus at
medium.** An install option, off by default. When on, an `Agent` call that
names no model, for an agent whose file names none (general-purpose, Plan,
your own agents with no `model:` line), is started on `model: "opus"` and,
unless the call or the file names an effort, `effort: "medium"`, instead of
this session's model and effort. Nothing is refused for it. An agent whose
file names a model (the reader on Haiku, the other Masthead agents on Opus) runs on that, and so do forks, claude-code-guide,
statusline-setup, web-fetch and other plugins' agents. A model named on the
call holds as it is. The hook fills the model in with an allow decision that
carries the whole call, given only when no other agent-start check refuses;
any hook's refusal still wins. The built-in Explore agent starts only with
`model: "haiku"` and `effort: "high"` on the call, and is refused otherwise,
since it runs on this session's model when the call names none. That
Explore rule holds with the model option off too, and so does the low-effort
rule: nothing in Masthead runs at low effort, so an agent sent with
`effort: "low"` is refused, and a session at low effort has its edits and
dispatches refused until the person raises it with `/effort`. An agent's
file is looked for in the project's `.claude/agents`, then
`~/.claude/agents`, then the plugin's, the order Claude Code uses.

**`gate-verify-brief` checks briefs to `security-reviewer` and
`architecture-reviewer` only.** The architecture reviewer's brief, sent only
by `/masthead:setup`, needs its `ADR:`, `ADR alignment:` and
`Architecture doc:` lines, as above, and no claims list. The security
reviewer's carries a claims list in the one exact form above.
`MASTHEAD_BRIEF_GATE=off` in the operator's environment turns it off.

**`skill-review-gate.py`** refuses a dispatch of an agent whose
`.claude/agents` file changed and that this session has not read. Read it first.
It does not see the plugin's own agents.

These checks test that words are present, not true; a passing brief is not a
verified one.
