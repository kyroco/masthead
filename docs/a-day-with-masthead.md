# A day with Masthead

This is the long version of how a run goes, told as one day. It follows the
issue-by-issue flow, and both ways a repository ships its work: the pull request
way, where each issue becomes one pull request, and the Landfall way, where
Landfall lands each issue's work on a `landing` branch. The two ways share every
step until a worker's work is reviewed. The work map (work graph) and running in
the cloud are in the [README](../README.md). The checks named here are listed in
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

### Every issue was reviewed with you first

The foreman checks no issue and edits none. That happened before the run: the
issue drafter wrote each issue from the template, and you walked each one with
`/masthead:review-issue milestone 4`. It opened each issue in three plain
lines, what it is about and your why, walked the steps today, then asked about
each gap one question at a time. Only your words went in, read back to you
first, and an issue moved to Todo only on your yes.

So the foreman starts only issues in Todo. One you have not reviewed yet is left
out and named to you: "DEF-14 is not reviewed yet, so it is left out. Run
/review-issue DEF-14 first." Pieces a worker splits from an issue you said yes
to are part of that yes.

![Before the run: you and an agent review each issue](images/day-3-check.svg)

### The plan, and how many workers

First the foreman learns which way the repository ships, from one fact the
workers read too: `project_fact.py --ships` says `landfall` when the
repository's settings turn Landfall on, and `pull-request` for anything else.
Now it tells you, in one sentence, what it is about to do and which way the
work ships, and asks how many workers. It tells you three counts and never
mixes them: how many issues are ready, how many of those can start now, and how
many wait on another issue. In the pull request way an issue waits until the
pull request of the one it depends on merges. In the Landfall way it waits only
until that one has landed on `landing`, never for main.
You pick a number. Say three. It names the three issues that fill those slots,
in order, each with what the customer gets. Your "no" means it is not built. The order, the effort each worker runs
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
template and keeps its words and layout. Then it stops at a point that depends
on the way the repository ships:

| | Pull request way | Landfall way |
|---|---|---|
| Its branch starts from | `main` | the newest `landing`, which already holds every issue that has landed |
| Before it lets go | the repository's push check passes on the final commit | it runs the tests it chose, and writes which ones and why |
| How the work leaves | one pull request | it hands its own branch in to Landfall with git |
| It is done when | every scenario has a passing test, the screens work, and the pull request is open | every scenario has a passing test, the screens work, Landfall has landed it, its record is on the issue, the issue is Done, and it has cleaned up |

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
paragraph on who uses the product, the designer's measurements, the name of
the test for each line of the issue's **What must still be true**, and whether
the project labels its tests. Nothing else: not its notes, not an earlier
review.

Each reviewer goes scenario by scenario first: is each Then true in every
state production can reach, starting from a real entry point such as a route,
a job or a webhook, and does a test really prove it? Then it reads the design,
the queries and the tests. It scores each finding from 1 to 10 for what it
costs a customer, and says "not sure" when it could not tell. Then one of the
two merges both lists: a finding on the same line for the same fault is one
item, found by both. When only one reviewer raised a finding, the other
checks the code and cites the line that settles it or says what is missing.

A security reviewer joins when the change touches sign-in, secrets or input from
outside, with the repository's security rules as its claims.

None of them can edit files with Claude's editing tools. Their shells run any
command that only reads, however it is written, and the repository's tests;
`hooks/shell-read-only.py` refuses one that deletes or writes a file outside
/tmp and their scratch folder, changes git, reaches beyond this machine, reads
a credential, or starts or stops something. The fence covers the commands the
agent types, not code it runs: a test, a test runner, semgrep, or a probe script
it wrote itself in its scratch folder can still do anything.

The worker fixes findings both reviewers found or the other reviewer
confirmed, test first again. It drops disproved findings at any score.
Only unresolved findings go by score. Under 8, the worker drops the finding.
At 8 or more, it fixes it or rejects it with the file and line that prove
the code is right. Where your project
labels its tests, a reviewer also checks each reason the worker gives for a
test having no label. A wrong one gets its label, and when the worker
disagrees it comes to you, whatever its score. The first reviewer then
checks the fixes and each rejection, once. It keeps a rejected item only with
the path from a real entry point to the wrong result, each step at a file and
line. What it still keeps goes to the foreman, which asks you with both paths
and posts your answer on the issue as the ruling. Each kept item then needs a
fix commit or that ruling before the work leaves the worker.

In the pull request way, the push check runs the tests on the final commit and
leaves a receipt that names it, and nothing can be pushed until the receipt
matches. A pull request is refused while a kept item has neither a fix commit
nor a ruling. Then one pull request goes up, with `Fixes #41`, the list of what
wasn't proved and each review item's answer, and the issue moves to In Review.

In the Landfall way, the worker runs the tests it chose and hands its work in
with three commands: `hand-in.py commit` puts one empty commit titled
`landfall: hand in` on top of its work, a plain `git push` sends its own work
branch, and `hand-in.py answer` reads Landfall's answer. No pull request is
opened, and no program but git is needed. The answer is one of four:

- **Landed:** the work is on `landing`. The worker posts the change's record on
  the issue: the landing commit, the tests it ran and why those, what wasn't
  proved, and each review item it fixed, rejected or sent to the foreman with
  its score. Then it sets the issue Done and cleans up at once.
- **Taken:** its work and another agent's changed the same lines, and a merge
  agent on the Landfall machine combines them. The worker reads the answer
  again later, until it says landed.
- **Clash:** nothing landed. The worker steps back off its hand-in commit,
  brings its branch up to the newest `landing`, settles the clash keeping both
  sides' intent, and hands in again. When the fix would change the other
  agent's work, the two agree it through the foreman first.
- **Refused:** the answer says in one sentence what to do, and the worker does
  it.

The push gate refuses a `git push` to `landing` that an agent types, before any
test runs. Only the foreman's own steps write to `landing` outside Landfall: a
go that brings main in, and moving work map tasks to a later milestone or
back.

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

When a pull request is ready, or a worker's work has landed, every review item
its worker's rule says to fix is already fixed in it, and nothing else reaches
you unless a worker disputes an item the reviewer kept, a worker and a
reviewer disagree on a test having no label, or the decision record and a
mockup disagree; that comes one item at a time, and you answer it.

No issue is ever filed from a review.

In the pull request way, the foreman queues the pull request to be merged once
its checks pass, every item is fixed or ruled on, the list of what wasn't proved
holds nothing a customer would see, and the worker has answered "cleaned up".
Once it merges, the foreman closes the issue, and any big issue whose pieces are
now all done. Main moves at each merge.

In the Landfall way, there is nothing to queue. The foreman accepts the landing
from the worker's report: the landing commit is on `landing`, every item is
fixed or ruled on, and the record on the issue lists nothing unproved that a
customer would see. The worker has already set the issue Done and cleaned up,
so its slot is free at once. If the foreman sends the work back, it reopens the
issue first, so it never reads Done while it waits. Main does not move.

Either way, the foreman then starts the next issue, one that waited on this one
first, in that worker in the desktop app or in a fresh session in the terminal.

By the end of the day every issue is merged (or landed), parked or skipped, and
you get one line per issue saying which. In the Landfall way the run ends at its
landings: it starts no batch run and waits for none.

### In a Claude Code Project

In a Claude Code Project, you ask the project chat to work on a milestone, and
the run gets a thread of its own for its foreman and one thread per issue for
its workers. You can open any of them and talk to it. A thread is never given a
second issue. In the pull request way, a worker's thread stays open until its
pull request merges. In the Landfall way, the foreman tells the thread once its
landing is accepted, and the thread closes itself; if a batch run later finds
its change broken, the foreman sends the fix to that same thread, which opens
it again. The few steps that differ between the terminal, the desktop app and a
Project are in `references/hosts.md`.

### The batch run, in the Landfall way

Landed work piles up on `landing`, and a push there starts nothing. Main moves
forward only from `landing`, and only when you say go, which you do before a
deploy to dev, for a milestone or for the issues you name. Then one run of the
repository's Gate tests the whole pile. The go starts nothing while `landing`
holds work of an issue it does not name, and never tests the same code twice.

Green, main moves to the pile through a GitHub App you own. The issues it
carried are already Done, since each was set Done at its landing. Red, nothing
is rerun on GitHub and the foreman runs no test. One helper reads the failed
run, runs the failing test once on the pile and once with the suspect issue's
commits taken out, and names the change that broke it. The foreman reopens that
issue, posts what the helper found on it, and hands it back to a worker, who
fixes it on top of `landing`. Nothing is taken off `landing`, and main waits
for a later go that runs green.

![A run: issues reviewed, a foreman plan, workers in parallel, merges](images/workflow.svg)

### The checks underneath

The whole time, a set of small checks runs underneath. Nobody, not a worker, not
a reviewer, not Claude in a hurry, reads a secret, force-pushes, pushes code its
tests have not passed on (a Landfall hand-in carries the tests its worker chose
instead), types a push to `landing` in a repository that ships through
Landfall, or
opens a pull request while a finding the reviewer kept has no fix or ruling. You
don't see those checks unless one says no, and when it does, it says why and
what to do instead.

![The review: two blind reviewers, one merged list, one re-check](images/review.svg)

### After it lands

`/masthead:post-mortem DEF-41` reads what landed for an issue from its code
alone and tells you what it does for a customer. You ask the questions; each bug
you name is filed under one Bug fixes issue, in your words. When a worker is
done, `/cleanup` takes down only what its session made: its containers,
networks and data, what it started, its code index, its worktree and its local
branch, and only once its commits are safe. Tell the foreman to clean up and
it also ends the workers of its run that are done, which frees the disk space
each one held.

### One issue on its own

`/work-on #123` does the same for a single issue with you as the foreman.
The worker tells you in a few lines what it will build and waits for your
go. In a repository whose issues live in Linear, name the issue by its key:
`/work-on DEF-12`.
