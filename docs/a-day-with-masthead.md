# A day with Masthead

This is the long version of how a run goes, told as one day. It follows the
issue-by-issue flow, and both ways a repository ships its work: the pull request
way, where each issue becomes one pull request, and the Landfall way, where
[Landfall](https://github.com/kyroco/landfall) lands each issue's work on
`main`. The two ways share every step until a worker's work is reviewed. The
work map (work graph) and running in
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

### The plan, and your go

First the foreman learns which way the repository ships, from one fact the
workers read too: `project_fact.py --ships` says `landfall` when the
repository's settings turn Landfall on, and `pull-request` for anything else.

Now it tells you the plan as a short list, and which way the work ships. The
issues that start now, each with what the customer gets from it. The issues
that wait, each with the issue it waits on. And the issues left out, each with
why. In the pull request way an issue waits until the pull request of the one
it depends on merges. In the Landfall way it waits until that one has landed.

You say go. Every issue that can start gets a worker. The foreman does not ask
how many to run, and if you name a limit it keeps to it for the whole run. Your
"no" to an issue means it is not built. The order and the effort each worker
runs at are its calls, and it does not hand you a table to judge them by.

![The foreman's plan as a short list; workers start on your go](images/day-4-plan.svg)

### The workers build

Three fresh sessions start, each with its own copy of the repository and a
branch tied to its issue. Each worker reads its issue, the README and the
decision record cover to cover, looks up what earlier sessions learned, and
builds. It writes no plan and waits for no go: the design was reviewed before
the issues were written, and two reviewers check each scenario and the design
once the code exists. Where a mockup
page has become a template in the app, the worker starts that screen from the
template and keeps its words and layout. Then it stops at a point that depends
on the way the repository ships. In both ways its branch starts from the
newest `main`.

| | Pull request way | Landfall way |
|---|---|---|
| Before it lets go | the repository's push check passes on the final commit | it runs the tests the code index names for its change, and writes which ones |
| How the work leaves | one pull request | it hands its own branch in to Landfall with git |
| It is done when | every scenario has a passing test, the screens work, the push check passes, and the pull request is open | every scenario has a passing test, the screens work, Landfall has landed it, Landfall's check of that landing shows no break of its own, its record is on the issue, the issue is Done, and it has cleaned up |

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

In the Landfall way, the worker runs the tests the code index names for its
change and hands its work in with three commands: `hand-in.py commit` puts one empty commit titled
`landfall: hand in` on top of its work, a plain `git push` sends its own work
branch, and `hand-in.py answer` reads Landfall's answer. The push gate refuses
the hand-in while a kept item has neither a fix commit nor a ruling. No pull
request is opened, and no program but git is needed. The answer is one of four:

- **Landed:** the work is on `main`. The worker posts the change's record on
  the issue: the landing commit, the tests it ran and why those, what wasn't
  proved, and each review item it fixed, rejected or sent to the foreman with
  its score.
- **Taken:** its work and another agent's changed the same lines, and a merge
  agent on the Landfall machine combines them. The worker reads the answer
  again later, until it says landed.
- **Clash:** nothing landed. The worker steps back off its hand-in commit,
  brings its branch up to the newest `main`, settles the clash keeping both
  sides' intent, and hands in again. When the fix would change the other
  agent's work, the two agree it through the foreman first.
- **Refused:** the answer says in one sentence what to do, and the worker does
  it.

In a repository that ships through Landfall, the push gate refuses a
`git push` to `main` that an agent types, before any test runs. Only Landfall
moves `main` there.

### In the Landfall way, the worker reads its own check

Landfall checks every landing itself, some minutes after it lands, and writes
a note on the landing. The worker reads the first line of that note with
`hand-in.py check` and the landing commit, and waits only while it says the
check has not finished. A test its landing broke is its own to fix, at once,
before anything else. Only when the check shows no break of its own does the
worker set the issue Done, clean up and report to the foreman. Nobody else
reads the check for it.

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

When a pull request is ready, or a worker's work has landed, every review item its worker's rule says to
fix is already fixed in it, and nothing else reaches you unless a worker
disputes an item the reviewer kept, a worker and a reviewer disagree on a test
having no label, or the decision record and a mockup disagree; that comes one
item at a time, and you answer it.

No issue is ever filed from a review.

In the pull request way, the foreman queues the pull request to be merged once
its checks pass, every item is fixed or ruled on, the list of what wasn't proved
holds nothing a customer would see, and the worker has answered "cleaned up".
Once it merges, the foreman closes the issue, and any big issue whose pieces are
now all done. Main moves at each merge.

In the Landfall way, there is nothing to queue. A worker's report of its
landing means the whole job is finished: the work is on `main`, Landfall's
check shows no break of its own, the record is on the issue, the issue is
Done, and the worker has cleaned up. The foreman accepts nothing and checks
none of it again. It closes any big issue whose pieces are now all done,
since only it sees every piece of the run. If the report lists something
unproved that a customer would see, it tells you in one line.

Either way, the foreman then lists what the issue blocked and starts each of
those that can now start, in that worker in the desktop app or in a fresh
session in the terminal.

By the end of the day every issue is merged (or landed), parked or left out,
and you get one line per issue saying which.

### In a Claude Code Project

In a Claude Code Project, you ask the project chat to work on a milestone, and
the run gets a thread of its own for its foreman and one thread per issue for
its workers. You can open any of them and talk to it. A thread is never given a
second issue. In the pull request way, a worker's thread stays open until its
pull request merges. In the Landfall way, the thread closes itself once the
worker has reported its landing. If a later check finds its change broke a
test, the foreman sends the fix to that same thread, which opens it again.
The few steps that differ between the terminal, the desktop app and a
Project are in `references/hosts.md`.

![A run: issues reviewed, a foreman plan, workers in parallel, each piece shipped as a pull request or landed by Landfall](images/workflow.svg)

### The checks underneath

The whole time, a set of small checks runs underneath. Nobody, not a worker, not
a reviewer, not Claude in a hurry, reads a secret, force-pushes, pushes code its
tests have not passed on (a Landfall hand-in carries the tests its worker chose
instead), types a push to `main` in a repository that ships through
Landfall, or opens a pull request or hands in while a finding the reviewer
kept has no fix or ruling. You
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
