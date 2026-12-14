# A day with Masthead

This is the long version of how a run goes, told as one day. It follows the
issue-by-issue flow. The work map (work graph) and running in the cloud are in
the [README](../README.md). The checks named here are listed in
[checks.md](checks.md).

## Why we built it

We'd had the rules written down for a long time. "Search memory before you
change anything" sat in the file Claude reads at the start of every session.
Then we took out the small script that was enforcing it, and within two days a
whole piece of work shipped with nothing saved. Nobody noticed until later. A
rule in prose is a suggestion. A rule in front of the action is a rule. That's
the idea under all of it: write the spec into the issue before the session
starts, let the session run on its own, and put the rules that matter where they
can't be forgotten.

![A rule in prose fades over a session; a check holds](images/gates.svg)

Here's what a day with it looks like.

## A day with Masthead

It's Monday. You have a milestone with nine issues in it, the kind of list that
used to mean a week of watching over someone's shoulder. You open Claude Code in
the repository and type one thing:

```
/kickoff milestone 4
```

![You type one command; the milestone has nine issues](images/day-1-start.svg)

### The foreman reads first

A foreman wakes up. It doesn't build anything yet. It reads. What earlier
sessions wrote down in memory first. Then the project's README, because that's
the brief: why this work exists, what shape it has, what rules it follows. Then
every issue, with every comment, because your rulings tend to arrive as
comments. It notes which decision record, architecture notes and mockups the
issues point at, but it doesn't read those end to end yet. Every worker reads
them in full, and when a worker asks a question, the foreman reads the section
the answer sits in and quotes it. A foreman that reads everything up front runs
out of room before the first worker starts.

![The foreman reads the brief and every issue first](images/day-2-read.svg)

### Every issue is checked

Then it sends a small agent to every issue, all nine at once. Each one reads its
issue and checks it against its sources, on a fixed list. Are the four parts
there, in order? Is every line you wrote still quoted under the scenario it
rules on? Does each scenario cite a source line that exists, one the agent opens
and quotes: a decision that was made, a rule in the README, something you
actually said? Can a test show it, "Given this, When that, Then this is true"?
Does it say what has to be true when it's done, or does it tell the worker how
to do its job? Does it fit one worker session? Is each ruling of yours on its
area quoted with where you said it? Where the project has an architecture doc,
three more: does the issue quote the ADR's alignment lines it builds toward,
does it have a scenario for each build the ADR names that its work reaches, or
that build named in Out of scope, and does a pattern it says to copy keep to
that shape?

An issue that passes is left alone: no edit, no comment. One that fails gets
only the failing part fixed, on GitHub, and a check in front of the edit refuses
a body that drops a line quoted as yours (three or more words in quotes, with
your name on the line or on a heading above it), or that adds a question for you
without saying where it looked first.

Each agent hands the foreman only its verdicts and the open questions.

When all nine are done, one more agent, on a stronger model, reads every issue
against the decision record, the architecture notes, the mockups and the old
body. It puts back anything an edit dropped and fixes the order, each fix
resting on a line it can quote. It tells you, without changing anything, when
two issues build the same thing, one contradicts the decision record, a decision
has nobody building it, or an issue is still too big for one session.

![Nine agents, one per issue, and one check of them all](images/day-3-check.svg)

### Open questions

The big ones get split into sub-issues by the agent that checked them. Every
open question gets looked up in the sources first, in order: the issue's own
comments, the README, the decision record, the architecture doc, the mockups,
the memory. Whatever a source settles is written into the issue with the line
quoted, so nobody has to ask twice. Whatever nothing settles comes to you, one
question at a time, with a recommendation. You answer in a sentence. It goes on
the issue in your words. An issue with a question still open stays out of the
run until you've answered it.

### The plan, and how many workers

Now the foreman tells you, in one sentence, what it is about to do, and asks how
many workers. You pick a number. Say three. It names the three issues that fill
those slots, each with what the customer gets, and brings you the questions
those issues still carry, one at a time, in plain words. You answer; each answer
goes onto the issue in your words. Then it tells you how far the queue of issues
with no open question runs behind them, and takes the next questions whenever
you want, so the run never waits on one. The order, the effort each worker runs
at and what can run side by side are its calls, and it does not hand you a table
to judge them by.

![The foreman's plan; you pick how many run at once](images/day-4-plan.svg)

### The workers build

Three fresh sessions start, each with its own copy of the repository and a
branch tied to its issue. Each worker reads its issue, the README and the
decision record cover to cover, looks up what earlier sessions learned, and
builds. It writes no plan and waits for no go: the design was reviewed before
the issues were written, and two reviewers check each scenario and the design
once the code exists. Where a mockup
page has become a template in the app, the worker starts that screen from the
template and keeps its words and layout. A worker is done when every scenario
has a test that passes, the screens the issue touches work, the push check
passes and the pull request is open. In a repository that chose the optional
batch run, it instead lands its commits on the `landing` branch and posts the
change's record on the issue, and no pull request is opened. Then it stops.

![Three workers, each with its own session and its own copy of the repository](images/day-5-workers.svg)

### Test first

Then they build. Each worker writes the code and its tests itself. A bug is
fixed test first: a failing test in its own commit, then the fix. A worker
writes its own SQL by `references/query-examples.md`, and the database
designer measures each new or changed query on a large copy of the data.

### Blind review

When a worker thinks it's done, it doesn't grade its own work. It sends two
reviewers at once, each alone, with the issue, the diff, the decision record,
the architecture doc, the principles, the mockup pages, the README's opening
paragraph on who uses the product, and the designer's measurements. Nothing
else: not its notes, not an earlier review.

Each reviewer goes scenario by scenario first: is each Then true in every
state production can reach, starting from a real entry point such as a route,
a job or a webhook, and does a test really prove it? Then it reads the design,
the queries and the tests. It scores each finding from 1 to 10 for what it
costs a customer, and says "not sure" when it could not tell. Then one of the
two merges both lists: a finding on the same line for the same fault is one
item, found by both.

A security reviewer joins when the change touches sign-in, secrets or input from
outside, with the repository's security rules as its claims.

None of them can edit files with Claude's editing tools. Their shells run any
command that only reads, however it is written, and the repository's tests;
`hooks/shell-read-only.py` refuses one that deletes or writes a file outside
/tmp and their scratch folder, changes git, reaches beyond this machine, reads
a credential, or starts or stops something. The fence covers the commands the
agent types, not code it runs: a test, a test runner, semgrep, or a probe script
it wrote itself in its scratch folder can still do anything.

The worker answers the merged list. It fixes every item both reviewers found,
test first again. A single item scored 8 or more it fixes, or rejects with the
line of code that shows it wrong; one under 8 it drops. The same reviewer then
checks the fixes and each rejection, once. It keeps a rejected item only with
the path from a real entry point to the wrong result, each step at a file and
line. What it still keeps goes to the foreman, which follows both paths in the
code and decides, or asks you, and posts the ruling on the issue. A landing is
refused until each kept item has a fix commit or that ruling. The tests run on
the final commit and leave a receipt that names it, and nothing can be pushed
until the receipt matches.

Then one pull request goes up, with `Fixes #41` and the list of what wasn't
proved, and the issue moves to In Review.

With the batch run, the worker instead rebases onto the `landing` branch, runs
the push check on that commit, and pushes it there, with no pull request. A
comment on the issue holds the change's record: what wasn't proved, and each
review item it fixed, rejected or sent to the foreman with its score, and the
issue moves to In Review.

### While you have coffee

Meanwhile you're having coffee. A worker's question lands at the foreman, which
re-reads the issue's comments and Korium for an answer you already gave and
relays it with the line quoted. Anything you have not answered reaches you one
question at a time, in customer words, and your answer goes back verbatim and
onto the issue so the next session finds it. The foreman decides how the work
runs; what the product does, says or charges, and who may do what, are yours. A
worker that stops on a failure gets one message; a second failure parks the
issue with a comment saying what happened, and the run goes on without it.

![You have coffee; questions reach you only when nothing settles them](images/day-6-coffee.svg)

### Merged, or landed

When a pull request is ready, or with the batch run a worker's commits land,
every review item its worker's rule says to fix is already fixed in it, and
nothing else reaches you unless the foreman cannot settle a disputed item or
the decision record and a mockup disagree; that comes one item at a time, and
you answer it.

No issue is ever filed from a review.

When its checks pass, its review is clean, every line is answered and the worker
has cleaned up after itself, the foreman queues it to be merged. It closes the
issue, and any big issue whose pieces are now all done, then starts the next
issue, one that waited on this one first, in that worker in the desktop app or
in a fresh session in the terminal.

By the end of the day every issue is merged, parked or skipped, and you get one
line per issue saying which, with how many merged.

### In a Claude Code Project

In a Claude Code Project, you ask the project chat to work on a milestone, and
the run gets a thread of its own for its foreman and one thread per issue for
its workers. You can open any of them and talk to it. A worker's thread stays
open until its work reaches main, so a change a batch finds broken goes back to
the thread that made it. The few steps that differ between the terminal, the
desktop app and a Project are in `references/hosts.md`.

### With the batch run

With the batch run, the foreman instead accepts the landing and starts the next
issue in that worker. Main moves forward only from `landing`, or from `hotfix`
for an urgent fix that does not wait for the milestone: once a batch of landed
commits is in, one run of the repo's Gate tests it, and when a green batch moves
main, the foreman closes each issue it carried, and any big issue whose pieces
are now all done, and starts the issues that waited on them. Every session reads
which way the repository ships from one fact, `project_fact.py --ships`, which
says `batch` only once setup's two batch files are committed on `landing`.

![A run: issues checked, a foreman plan, workers in parallel, merges](images/workflow.svg)

### The checks underneath

The whole time, a set of small checks runs underneath. Nobody, not a worker, not
a reviewer, not Claude in a hurry, reads a secret, force-pushes, pushes untested
code, or lands a change while a finding the reviewer kept has no fix or ruling. You don't see those
checks unless one says no, and when it does, it says why and what to do instead.

![The review: two blind reviewers, one merged list, one re-check](images/review.svg)

### One issue on its own

`/work-on #123` does the same for a single issue with you as the foreman.
The worker tells you in a few lines what it will build and waits for your
go. In a repository whose issues live in Linear, name the issue by its key:
`/work-on DEF-12`.
