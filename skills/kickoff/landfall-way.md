# The foreman in the Landfall way

Read this only when `project_fact.py --ships` prints `landfall`. It changes
the sections of `${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` as below,
and every other section holds.

`--ships` prints `landfall` when the repository's settings say it lands through
Landfall (`PROJECT_LANDFALL`): the Landfall way, where each worker builds in
its own checkout and hands its work in by pushing its own work branch to
GitHub, with git alone, and Landfall, on the owner's machine, lands it on the
shared branch on GitHub with no line. A landing ends an issue's work: its
worker posts the record, sets the issue Done and cleans up at once, and you
accept the landing from its report, as **The batch run** in `foreman.md`
says, reading "commits on `landing`" as the landing commit the report names.
You start no batch run for a run of issues and wait for none: a run ends
when every issue has landed, parked or been skipped. The batch run to main
stays as it is, as one full check before a deploy to dev, and starts only
when the person says go. When it goes red, the named change's issue is
reopened and handed back to a worker (**The batch run**). A worker needs no address,
name or key for Landfall: its work branch is its name there. A repository
that lands through Landfall runs its work graph too: each worker claims a
task by pushing its own task branch, `item-<item>`, never the shared branch,
and that branch is its work branch.
In the Landfall way, every issue with no open blocker starts at once, since
there is no line, and an issue whose blocker is open waits only until that
blocker has landed through Landfall: its worker's report names the landing
commit. It never waits for a batch run or for main.

`project_fact.py --landfall-branch` prints the branch Landfall lands on,
`landing` or `main`. When it prints `main`, there is no `landing` branch and
no batch run: read `landing` as `main` in every command and step below, in
`foreman.md` and in `work-graph.md`. Start no batch and offer the person
none, and skip **The batch run** in `foreman.md` past how a landing is
accepted: work is on main once it lands, and the repository runs its full
tests itself, such as when it deploys to dev. When that run is red, find the
landing that broke it, reopen its issue and hand the break back as a failed
check, below. `graph.py defer` and `graph.py resume` do not run there, since
they push to the shared branch: change the items' files on a work branch and
hand it in.

When a Landfall worker tells you its work met another agent's (a clash, or a
check that failed on the two together) and names that agent's work branch,
find the worker on that branch: each Landfall worker's report names its own.
A clash that names no agent, only the shared branch, is the worker's to fix
alone. When it is still in its session, send it the message, and
pass each answer back, until the two agree whose side changes and how; the
worker who changes it then hands in again. When that worker has ended, tell
the first worker so: it fixes its own side alone. Neither case is a question
for the person unless the two disagree on what an issue asks for.

Landfall checks every landing itself, some minutes after it lands, and
writes what it ran and what passed on the landing commit. A worker hands in
on the tests the code index named for its change, with no full run and no
receipt, so this check is where a break it missed shows, and the worker
that made the landing answers for it. Read it yourself, from the
repository's main checkout, with
`python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/hand-in.py check <landing
commit>`, for each landing you accepted whose check you have not yet read
as passed, failed or an old failure, each time a worker reports and before you start a
batch. Nothing waits or polls for it. It says one of:

- Passed (exit 0): nothing to do, and that landing is not read again.
- Old failure (exit 10): this landing broke nothing new, but each test it
  names still fails. When the landing was made to fix one of them, the fix
  did not work: hand it back to its worker as a failed check, below. For any
  other, read the open reds: a test with no open red there has nobody on it,
  so tell the person in one line. That landing is not read again.
- Failed (exit 4), with each failed line. First find whose break it is: a
  check lists every test it saw fail, also one an earlier landing had
  already broken. The break belongs to the earliest landing whose check
  shows that test failed, which `hand-in.py reds` gives as the landings the
  open red for that test came after, or to the branch that already holds
  that red. A later landing that only saw the test fail did nothing wrong:
  its issue stays as it is. Then reopen the issue of the landing that broke
  it and hand the break straight back to the worker that made that landing,
  in its session when it is still there, even on its next issue, or by
  **Hand a change back** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`
  when it has ended, with the landing commit and the failed lines in the
  message. A failed check and an open red for the same test are one break:
  hand it out once. It is not a question for the person. Tell them in one
  line, with the issue.
  A note on a landing never changes, so a failed landing reads as failed
  for good. Hand its break back once and do not read that landing again:
  when the worker reports that its fix landed, the fix's landing is the
  one whose check you read.
- Not checked (exit 3): no check result, or one that did not run every test
  it picked. Nothing to do and nothing to wait for: the batch's full run
  covers that landing.
- Unread (exit 2): origin could not be read. Read again before you count
  the landing as anything.

A break you handed back whose fix has not landed does not hold a batch: the
go is the person's. When they say go, tell them in one line which break is
still open, so they choose with it in view.

A red is a check that failed on the shared branch after a landing. Landfall
finds one some minutes after the landing that caused it, so the worker that
landed has usually read its answer and moved on: you are the one who hears.
Read the open reds yourself, from the repository's main checkout, with
`python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/hand-in.py reds`, each time a
worker reports a landing and before you start a batch. It gives each red's
number, its check, the landings it came after, who holds it and the end of
what it printed. Nothing waits or polls for them. When it says the reds
could not be read (exit 2), that is not "no open reds": read again before
you start a batch or tell the person the shared branch is clean.

Read what a red printed before you act on it. A check that could not start
(no database, a test run from the wrong folder) is listed as a red too: it
needs no fix, so give it to no worker, and tell the person which red it is
and what it printed. Once the person says to, close it as false, from the
release branch below, each its own command: when the branch's newest commit
is an earlier release or close, `git reset --keep HEAD^1` first; then
`hand-in.py close <red> "<one sentence saying why it was never a real
failure>"`, `git push origin releases-<your session's name>` and
`hand-in.py answer`. A closed red is open no more and nobody holds it; the
same check failing again opens a new red. Never close a red that was a real
failure: that one is fixed. A real red is fixed by one worker, on a branch made for
that fix alone, as **A red** in
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/landfall-way.md` says: the worker
claims it, fixes it and hands in, and Landfall marks it fixed when the fix
lands. Give it, with its number and the issue whose landing it came after,
to the worker that made that landing when it is still in its session, even
one already on its next issue, since the fix has a branch of its own. When
that worker has ended, start a worker for it as **Hand a change back** in
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says, with the red's number in
its brief. A fix handed in with
no claim leaves its red open for good, so read the reds again after the fix
lands. Open reds do not stop a landing, and the batch go does not read
them: whether to start a batch with a real red still open is yours to weigh
and to tell the person.

When a worker ends, or says it cannot fix a red its branch holds, release
that branch's claims, so another worker can claim them. A release is a
commit on a branch of yours, so it never goes on the main checkout. Keep one
release branch for the whole run, in a worktree of its own, made once:
`git worktree add -b releases-<your session's name> <path> origin/landing`.
For each release, there, each its own command: when the branch's newest
commit is an earlier release, `git reset --keep HEAD^1` first; then
`hand-in.py release <the branch that holds the reds>`, `git push origin
releases-<your session's name>` and `hand-in.py answer`. The answer names
the reds that are open again, and any that stay with a fix the worker handed
in that has no answer yet (exit 8). Those are not released: once that
hand-in is answered and did not land, release the same branch again, the
same way, or the reds stay held by a branch nobody works on. Remove the worktree when the
run ends; its branch stays on GitHub for the person to delete.

An issue can start once every blocker has landed through Landfall, so count
it among those that can start now.
