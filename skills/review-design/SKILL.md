---
name: review-design
description: Review a decision record, its architecture doc and its mockups against each other, the code and Korium before any issue is written from them. It assumes the design is wrong, finds every state the artifacts are silent on and every place they disagree, asks the user one question at a time, and edits the artifacts, mockups included, until they all say the same thing. When the user says yes, it turns the mockups into screens. Then it finds the issues that quote the lines it changed and fixes only those. /review-design ADR-0170. Run it from the repo that holds the code and the mockups.
disable-model-invocation: true
---

# Review the design before issues are written

Issues are copied from the decision record and the mockups. A hole in those
is a hole in every issue, and a worker finds it halfway through a build. This
skill finds it first. It files no issue and writes no plan, and it writes
code only when the user says yes to the screens.

## What you read

All of it, not a search over it: the decision record, every line; the
architecture doc; every mockup page the record or the doc names, and the
mockup's model where there is one; the rubric or test support file the repo
keeps for the record; the code each decision touches, found with
`code_locate` first; and Korium, `agent_search` with `limit` 5, for the
record's subject, for each decision, and for the user's earlier answers.
Read the older records a decision changes, too. Run
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --architecture-doc-status`.
For `found`, read the file. For `unset`, report that no doc is recorded and
skip **The architecture alignment** below. For `missing`, report the missing
file at the recorded path as the first finding. For `invalid`, report the
rejected path. In either case ask for a repository-relative path to the doc
before reviewing alignment. If the command fails, report the error and stop.

## What you are looking for

Assume the design is wrong and prove it right, one decision at a time. For
each decision, look for:

- a state it is silent on: the empty case, the person who is missing or has
  left, a retry, two people at once, and what already exists in the code;
- two artifacts that disagree: the record says one thing, the mockup shows
  another, the doc a third, the code a fourth;
- a thing one artifact has and the others do not: a refusal on a mockup with
  no decision behind it, a decision with no screen, a setting in the code no
  decision names, a rule in the rubric the record no longer says;
- an older record it changes without saying so.

A finding names the two lines that disagree, or the state and the decision
that is silent on it. "Could be clearer" and "I would have done it another
way" are not findings.

## The architecture alignment

The ADR gate proves only that the record's Architecture Alignment section is
there, with a verdict on each entry, and a why only on a divergence. It
cannot tell a real why from an empty one, and it lets a bare "conforms"
through. You can, because you read the doc and the code too. Judge each
line as a reader would; do not match words.

First, the doc against the code, because the ADR is held to it. A doc older
than the code it describes is a finding on each stale line: a module or door
it names that the code no longer has, or an app or part the code has that the
doc does not name. Report each stale line before you review the ADR against
the doc, and settle it like any other finding, so the doc is right before
anything is measured against it.

Then each alignment line:

- A module, door or part it names is in the code: find it with `code_locate`
  and read it. One you cannot find is a finding that quotes the line.
- Each build on its `Builds:` line is one the doc names, under "What each
  build ships" or wherever it lists its builds. A build the doc does not name
  is a finding.
- A line that says "TBD" or "N/A" with no reason, says only "conforms"
  with no word of how, gives a why that only repeats the part's name, or restates the doc without
  saying how this decision applies it, is hollow. That is a finding, and the person settles
  it: never fill in how the decision applies the doc yourself.
- A part of the doc the decision's work touches, judged from the decisions
  and the code they change, that the alignment does not mention is a finding
  that names the part.

## The table model

When the decisions add or change tables or the queries that read them, send
the `database-designer`, its brief opening `Design:` as
`references/dispatch-brief.md` shows, with the decision record, today's
schema, the code that reads and writes those tables, and the project's large
database snapshot. It builds the tables on a restored copy, writes the SQL
for each read that matters, and measures each. Put the design it returns
(tables, SQL, measurements and the snapshot) in the decision record, and its
findings in your report. The user approves it with the record, and each
issue written from it carries it word for word under `Database design`, so
the worker builds that SQL and the designer's review compares against those
numbers.

## Questions

Settle each finding from the sources first: the user's words in the record
and its comments, Korium, the mockup's model. A hollow alignment line is the
exception: it always goes to the user. What nothing settles goes to
the user, one at a time, in the order a builder would meet it: what the
customer sees today, your one recommendation and why, and the question.
Wait for the answer. Write it down in the user's words. Then the next one.
Never write a decision the user did not make.

## Making the artifacts agree

After each answer, and for each finding a source settled, change every
artifact that should say it so they all say the same thing: the decision
record, with a dated line in the user's words under the decision it changes;
the architecture doc; the mockup page and its model; the rubric or test
support file. The mockups change too. Commit each in the repository and ship
it the way the repository ships a change.

## Report, and capture

One table: each decision, what disagreed or was missing, what the user
answered, what changed where, with the stale doc lines first and each
alignment line as its own row. Capture the run in Korium with `agent_capture`
and give its id.

## Then the screens

When the artifacts agree, ask the user whether to turn the mockups into
screens now, and wait. No worker starts on it until they say yes. On a yes,
it is one change in the repo, with its local tests green, shipped the way
`project_fact.py --ships` names: one PR, or in the Landfall way a hand-in,
as steps 6 and 7 of `${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` say.

The walk-through: where it quotes a mockup's words the review changed,
change the same words in the walk, in the same commit, and nothing else. If
it is locked, open the lock for that one edit and close it after. The PR
body, or in the Landfall way the commit message, says which lines changed
and why.

The screens: every page a mockup draws becomes a template in the app. A page
that exists keeps its real data and events, and only its words and layout
change. A page that does not exist yet is written from the mockup with the
app's own components, and made-up data where the real data is not built.
The words and the layout are the mockup's exactly. The mockup's model stays
behind; its rules already live in the rubric. Before a page is converted,
name each state it does not draw (empty, error, refused) and ask the user
about each one, one at a time.

The PR body, or in the Landfall way the commit message, lists each page and
the template file it became, and whether it was edited or new, so a worker
that builds the screen later finds its template there. When the PR is open,
or the change has landed, give the user the same list. Then stop until they say to go on to the
issues.

## Then the issues

First find where the issues live: `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --tracker`.
On `linear`, find and fix them through the `linear-issues` skill and never look
in GitHub issues; where that skill is not installed, say Masthead cannot work
Linear issues yet, and stop. On `github`, the steps below hold as written.

Issues written before the review quote lines you changed. Find those and fix
only them, and leave every other issue alone. Start from your own report:
every decision, criterion and mockup line the review changed. Read the body
of each open issue the record's milestones hold. An issue is stale when one
of its scenarios rests on a line you changed, or quotes words that no longer
match it. Nothing else makes it stale: not wording you would prefer, not a
scenario you would have written differently.

Bring the user the stale issues as a table: the issue, the scenario line, and
the changed line it rests on. Change nothing until they say go. Then fix them
one at a time: rewrite only the stale scenario so it says what the artifact
now says, in the shape it had, keep every line the user wrote, write the new
body to a file inside the checkout and send it with
`gh issue edit <n> --body-file <path>` (where the GitHub connector is loaded, read the issue with its `issue_read` (method `get`) and send the whole new body with `issue_write` (method `update`) instead; the check reads that call too). A scenario that cannot be fixed
without a decision the user has not made is one question to them, and you
wait. When they are all done, say which issues changed and which you left
alone.

## On Linear

When the issues live in Linear, the steps above hold with these changes,
each call made through the Linear connector as the `linear-issues` skill
says:

- The issues to read are those of the Linear projects whose description
  names the decision record: find the projects with `ListProjects`, then
  their open issues with `ListIssues` with each of those projects as its
  `view`, and read each with `RetrieveEntities`, asking for its description.
- Bring the user the same table, with each issue's key.
- On their go, fix each stale issue with `UpdateIssue` and a `patch`,
  after reading it with `RetrieveEntities`, rewriting only the stale
  scenario and keeping every line the user wrote. The check in front of the
  edit reads that call too.

On a repository whose issues live on GitHub, none of this section applies.
