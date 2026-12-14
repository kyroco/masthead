# Dispatch brief

Two hooks read every `Agent` call. `hooks/agent-brief-gates.sh`, in the
plugin's hooks folder, runs the one brief check, the model option and the
dispatch record, and joins their refusals into one message.
`hooks/skill-review-gate.py` runs on its own.

## The shape

```
Model-choice: opus, this decides supervision behaviour and no diff can check it

Fix review findings 1, 2 and 3 in the connection pool.

Finding 2 needs a genuinely dead process rather than a stub returning an error
tuple, because a stub does not take the supervisor with it.

Run the korium agent_search tool before you start, capture decisions and
reversals with agent_capture as they happen, and capture one handoff before you
return.
```

The `Model-choice:` first line is required when the dispatch would run on Opus
and the model option is on; see `model-choice-gate.sh` below. Nothing checks
that a brief carries what Korium found: pass it on because the agent needs
it, never for a gate.

## A verifier's brief

A brief to `verifier` passes the check the first time when it carries these,
in this order. One verifier per scenario; it gets the scenario and nothing
of your account of the change. It answers two questions: is each Then true
in the states its Given names, and does the scenario's one test really prove
it and pass (it would fail if the behavior were missing); and, for a bug
fix, was the test written first and did it fail before the fix (the commit
that adds the failing test comes before the commit that fixes the bug). It
is not a general review of the code.

```
read_only: true
This is a verification; you change no code.

Issue: <the key, such as XYZ-34, or the number>.
Scenario: <the scenario, word for word: Given, When, Then>.
Rests on: <the decision-record lines the scenario names, quoted>.
Who uses this: <the README's opening paragraph, quoted>.
Mockup: <the mockup page the scenario names>, or "none".
Verify <the diff command, with the head commit>. Write your findings to
<state>/review/findings-verifier-<scenario>-<name>.json, where <state> is the
folder `project_fact.py --state-path` prints. Write the real path in the
brief, never the placeholder.

Code outside the diff this depends on: <modules, files and functions it calls
into or is called by>, or "self-contained".

How it is proven, and its limit: <the test that proves each Then, what it
drives for real, and what is out of reach>.
Bug fix: <the commit that adds the failing test, then the commit that fixes
the bug>, or "not a bug fix".

Claims:
- <each Then line of the scenario>
Not proven: <list>.

Use code_locate with repo "<repo value>" and branch "<branch>" before
reading code.
```

The verifier reads the issue itself and holds the change to the issue's
words, not the brief's: a claim left out, narrowed or reworded is a finding,
and each `Not proven:` item that bears on a Then is a no unless the test
proves it. So copy the Then lines exactly, and list every gap you know of.

The claims are the scenario's Then lines, and only those. The verifier
tries to make each one false in the states the Given names. Add no claim of your own: nothing you think
works beyond the scenario, no list of the cases you handled. A claim the
scenario does not make sends the verifier looking past the scenario, and
that is not its job. What it notices outside the scenario it does not
follow up: it writes the judge one line, with the file and line, and moves
on.

The `Bug fix:` line lets the verifier answer its second question: it reads
the two commits and checks that the test came first.

The form is exact, on purpose: the check reads a line that is exactly
`Claims:` at column zero, with no marker before it and nothing after the
colon, and the next non-blank line must be a `- ` bullet of at least four
words. Only the first `Claims:` line is read. Any other spelling (`**Claims:**`,
`1. Claims:`, `What the author claims:`, claims on the same line) is refused
with the form to use, so no variant is ever half-read.

A verifier's brief names no Korium memory search: verifiers hold only
`code_locate`, so no author's note reaches them.

The name in the file stops a later round overwriting an earlier one.

**A re-verify brief** opens with one more line, before everything else, and
carries only the claims the fix broke:

```
Re-verify: round 1, claims 2 and 3
```

That line is exact too: it begins `Re-verify: round N` at column zero, N
the number of this round, with no marker before it; any other spelling is
refused. A round is every verifier, and the architecture reviewer
re-checking the architecture findings a fix addressed, sent between two runs
of the adjudicator, however many there are.
The check counts the rounds already in the dispatch log for this change, as
step 5 of **Opening a PR** in `references/session-cliffs.md` says, and
refuses a third round, whatever the brief says; the number in the brief is
not counted. The security reviewer sent in the same round does
not spend one; an agent that died or was declined did, since its row was
written before it ran. A verifier re-checking the fix of one extra opens
with `Re-verify: extra <name>, ...` instead, the extra's name one word,
and carries the extra's expected behavior as its claim; that round is the
extra's own, as the same step 5 says.

**The security reviewer's brief** has the same shape, with the repository's
security conventions as its claims (its CLAUDE.md and `docs/conventions/`
where it has them) and the findings file
`<state>/review/findings-security-reviewer-<name>.json`.

**The architecture reviewer's brief.** One per change, sent in the same
message as the first verification's verifiers, and on a re-verify round only
when a fix addressed an architecture finding. It gets the issue and the
design it is held to, and nothing of your account of the change: no claims,
no did-not-prove list, no summary.

```
read_only: true
This is an architecture review; you change no code.

Issue: <the key, such as XYZ-34, or the number>.
Review <the diff command, with the head commit>. Write your findings to
<state>/review/findings-architecture-reviewer-<name>.json (the real path).
ADR: <the ADR's path in this checkout>, or "none"; never a link, which the reviewer cannot open.
ADR alignment:
- <each line of the ADR on how it applies the architecture doc and which
  builds it must work in, quoted>
Architecture doc: <the path project_fact.py --architecture-doc prints>
Principles: <the file that holds the project's principles, such as CLAUDE.md>.
Mockup: <the mockup pages the ADR or the issue names>, or "none".
Who uses this: <the README's opening paragraph, quoted>.

Use code_locate with repo "<repo value>" and branch "<branch>" before
reading code.
```

Three lines are exact, and the brief check refuses the brief without them:

- `ADR: <path>` at column zero, or `ADR: none`; a link is refused, since the
  reviewer reads files and cannot open one.

- `ADR alignment:` at column zero, and the next non-blank line a `- ` bullet
  of at least four words. When the issue builds no ADR, the line reads
  `ADR alignment: none, <why>`, with the reason in at least three words.
- `Architecture doc: <path>` at column zero, naming the doc
  `project_fact.py --architecture-doc` prints, as the path from the
  repository's top or in full. When it prints nothing, the line is
  `Architecture doc: none recorded`, and the reviewer works from the
  principles alone. A doc the project does not record is refused, and so is
  `none` when it records one.

**Its re-check brief**, on a re-verify round, is the same brief with one
line before everything else, in the same exact form as the verifier's:

```
Re-verify: round 1, findings arch-2 and arch-5
```

Its `Review` line gives the fix commits' diff, and under a
`Findings to re-check:` line it gives each of those findings as the
adjudicator's verdict placed it, one bullet each. It keeps the `ADR:`,
`ADR alignment:` and `Architecture doc:` lines.

Like the verifier's, its brief names no Korium memory search. Its shell is
read-only (`hooks/shell-read-only.py`), and it runs no test, so never ask it to.

**A review helper starts no database and copies no code tree.** The
verifier, the security reviewer and the adjudicator are each told never to
start a database, a cache or a container, never to run a script that brings
one up or a test that needs one, never to copy, clone, archive or check out
the repository into a scratch folder, and never to compile. A helper reads
the code where it is and may run a test that needs no database in your tree.
So never ask a helper to run a database test or to prove a claim by breaking
the code in a copy. A claim only a database test could prove comes back
as "not proven here, needs the database run", and your one pre-push run, or
CI, settles it. A claim only a broken copy could prove comes back as "not
proven here"; no run settles that one, so it goes on your did-not-prove
list. Nothing enforces this, except that every review helper's shell
(`hooks/shell-read-only.py`) refuses a command that copies, deletes, changes
git, reaches the network or starts something; a test it runs can, so the rest
is in each helper's instructions.

## A builder's brief

An issue lead sends each piece of code and its test to `masthead:builder`,
with no model, effort or isolation, so the builder's own Haiku settings hold.
Say what to build and why, and what you already know about the code, then
the four lines `hooks/helper-gate.py` asks for, each on a line of its own:

```
Write the code and the test for DEF-12 S2: a member who leaves a team loses
its private notes. The notes query is Notes.for_member/2 in lib/notes.ex;
copy the setup of the S1 test in the same file.
Files: /repo/lib/notes.ex, /repo/test/notes_test.exs
Done: the test "DEF-12 S2 a member who left sees no private notes" passes with mix test test/notes_test.exs
Rules: test/notes_test.exs follows references/test-examples.md and the test rules in worker.md; lib/notes.ex keeps the repository's mix format and credo rules
Leave alone: the migrations and every other test; if the piece needs another file, stop and say which
```

Name the files by full path, so they resolve in your checkout whatever folder
the builder's run starts in. Send pieces that share no file, where neither needs
the other's result, in one message, so they run at the same time; a piece that
needs another's result waits for it.

## The database designer's briefs

The first line names its job (after any `Model-choice:` line, which comes first), and `designer-gate.py` reads it: only a brief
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
Measurements: <each one's EXPLAIN (ANALYZE, BUFFERS) output, from a fresh restore of the design's snapshot migrated to the branch>
Drift:
- <each difference from the issue's Database design, and why; a query the design lacks names the evaluation that wrote it>
```

It reads the design from the issue's `Database design` itself. A difference
the `Drift:` list does not give a reason for is sent back.

```
Evaluate: <files or folder>
SQL log: <path of a test run's SQL log over that code>
Snapshot: <the large database snapshot, restored as a copy, and how to reach it>
Write: <from a worker: each query to write or change, what it must return, and who calls it>
```

A designer resumed with another message keeps the job of the brief it was first sent, so send a new designer for a new job. A worker never writes a query: it sends `Evaluate:` with a `Write:` line for every query its change needs that the code and the issue's `Database design` lack, and for every query that must change (a slow query, a review finding, an instruction to rewrite one), then puts the designer's SQL in word for word. A person or a foreman sends it to sweep existing code: a whole repository is
evaluated one folder per brief, so each fits in one run.

## The adjudicator's brief

It gets the round and what it needs to judge it, and nothing of yours: no
claims, no did-not-prove list, no summary of the change, no opinion of any
finding.

```
read_only: true
This is a judging job; you change no code.

Judge the findings of this verification round. The change is <base>..<head>.
The first verification's range is <base>..<first-verification head>.
The reviewed files are:
<git diff --name-only <base>..<first-verification head>, one per line>
The findings files are:
<one path per line, every file the round wrote>
Who uses this: <the README's opening paragraph, quoted>.
Scenarios:
<each scenario of the round, word for word, each followed by its Rests on:
line as the verifier's brief gives it>
ADR: <the path the architecture reviewer's brief gave>, or "none".
Architecture doc: <the path project_fact.py --architecture-doc prints>, or
"none recorded".
Principles: <the file that holds the project's principles>.
Mockup: <the mockup pages the ADR or the issue names>, or "none".
```

The reviewed files are the first verification's on every round, re-verify
rounds included, so a fix that reached a new file cannot widen what counts as
this PR.

No `Korium:` line and no Korium ids: the adjudicator
judges from the code and the findings alone and holds no memory search.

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
Architecture doc: <the path project_fact.py --architecture-doc prints>
Principles: <the file that holds the project's principles>, or "none".
Mockup: none.
Who uses this: <the README's opening paragraph, quoted>.

Use code_locate with repo "<repo value>" before reading code.
```

It passes the same brief check as a pull request's: `ADR: none`, the
alignment line with its reason, and the recorded doc. The family is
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

**Index before you dispatch.** A verifier has a read-only shell and cannot
re-index, so a stale index sends it to `rg`. Run `korium-cli index` in the
checkout after the last commit and before the dispatch, and give the branch in
the brief. Nothing checks this.

## What each check wants

**`dispatch-record-gate.sh` is a record, not a check.** It appends each dispatch
to the checkout's `<state>/dispatches.tsv` (the folder `project_fact.py --state-path`
prints), with the model from the call's `model` field
or the agent file's `model:` line, and its outcome: `dispatched`, `refused`
when a check refused it, or `re-verify round N` for a brief whose line starts
`Re-verify:`, and the checkout's branch. An optional first non-empty line,
`Model-choice: <tier>, <why>`, is recorded as the reason. The rows for an
issue whose outcome is not refused are its agent-run count: the agents it
sent, a dispatch declined at a permission prompt among them, since the row
is written before the prompt.

**`model-choice-gate.sh`. Haiku is the default for helper work.** An install
option, off by default. When on, a dispatch
that would run on Opus is refused unless its first non-empty line is
`Model-choice: opus, <why>`. It runs on Opus when the call sets `model: "opus"`,
or sets no model and the agent has no file naming one (general-purpose, Plan),
so it inherits this session's. Set `model: "haiku"` (or sonnet) on the call and
no line is needed. Opus is for work that decides something no later step
checks: writing code, judging a design. Not covered when the call names no
model: agents whose file names a model (security-reviewer, architecture-reviewer,
diagnoser and adjudicator name opus; the verifier and the reader name haiku, so a reader that
must judge takes `model: "opus"` and the line), forks,
claude-code-guide, statusline-setup and plugin agents. A model named on the
call is checked whatever the agent. The built-in Explore agent is the one
exception to the line: it starts only with `model: "haiku"` and
`effort: "high"` on the call, and is refused otherwise, since it runs on this
session's model when the call names none. That Explore rule holds with the
model option off too, and so does the low-effort rule: nothing in Masthead
runs at low effort, so an agent sent with `effort: "low"` is refused, and a
session at low effort has its edits and dispatches refused until the person
raises it with `/effort`. An agent's file is looked for in the project's
`.claude/agents`, then `~/.claude/agents`, then the plugin's, the order Claude
Code uses.

**`gate-verify-brief` checks briefs to `verifier`, `security-reviewer` and
`architecture-reviewer` only.** The architecture reviewer's brief needs its
`ADR alignment:` and `Architecture doc:` lines, as above, and no claims list.
For the other two, the brief carries a claims list in the one exact form above: a line
that is exactly `Claims:` at column zero, then a `- ` bullet of at least four
words; a variant is refused with the form. And a verifier's or an architecture
reviewer's brief with a line that begins `Re-verify: round N` is refused
when the change has had its rounds, as step 5 of **Opening a PR** says,
unless it joins the round opened since the adjudicator was last sent (the
adjudicator's dispatch ends a round, even while it is still running); a
re-verify line
in any other spelling is refused outright.
`MASTHEAD_BRIEF_GATE=off` in the operator's environment turns it off.

**`skill-review-gate.py`** refuses a dispatch of an agent whose
`.claude/agents` file changed and that this session has not read. Read it first.
It does not see the plugin's own agents.

These checks test that words are present, not true; a passing brief is not a
verified one.
