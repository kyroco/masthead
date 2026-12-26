# The foreman in the Landfall way

Read this only when `project_fact.py --ships` prints `landfall`. It adds to
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md`, and every section there
holds.

## How work lands here

Each worker builds on its own work branch and hands the work in by pushing
that branch. Landfall, on the owner's machine, lands it on the shared
branch. `project_fact.py --landfall-branch` prints which branch that is:
`main` or `landing`.

- **There is no line.** Every issue with no open blocker starts at once. An
  issue whose blocker is open starts when that blocker's worker reports its
  landing.
- **Landfall checks every landing itself**, some minutes after it lands. The
  worker waits for that check, fixes what its landing broke, and only then
  sets its issue Done and reports to you. So a landing report means landed
  and checked. You read no check yourself.
- **Where the shared branch is `landing`**, main moves only by a batch run.
  That run is the person's to start and to read
  (`${CLAUDE_PLUGIN_ROOT}/references/batch-run.md`). You never start one,
  wait on one or offer one.
- **A worker needs nothing set up for Landfall.** Its work branch is its
  name there, and each worker's report names its branch.

## Two workers whose work meets

A worker tells you its work met another agent's (a clash, or a check that
failed on the two together) and names that agent's work branch.

1. Find the worker on that branch.
2. When it is still in its session, pass the message on, and pass each
   answer back, until the two agree whose side changes and how. The worker
   who changes its side hands in again.
3. When that worker has ended, tell the first worker so. It fixes its own
   side alone.

This is a question for the person only when the two disagree on what an
issue asks for. A clash that names no agent, only the shared branch, is the
worker's to fix alone.

## A red

A red is a check that failed on the shared branch after a landing. Workers
tell you each open red they see when they hand in. You can list them at any
time, from the main checkout, with
`python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/hand-in.py reds`. It gives
each red's number, its check, the landings it came after, who holds it and
the end of what it printed.

Read what a red printed, then do one of these:

- **A branch holds it and its worker is still working.** Nothing to do.
- **Nobody holds it, and the worker whose landing it came after is still in
  its session.** Tell that worker, with the red's number. It is theirs to
  fix, even when they are already on their next issue.
- **The worker who would fix it has ended, or says it cannot fix it.** Start
  a new worker as **Hand a change back** in
  `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says. Its prompt names the
  red's number, the issue whose landing it came after, and any branch that
  still holds the red, so the new worker releases that claim first (**A
  red** in `${CLAUDE_PLUGIN_ROOT}/skills/work-on/landfall-way.md`).
- **The check could not start** (no database, a test run from the wrong
  folder). That is not a failure in the code, so no worker fixes it. Tell
  the person which red it is and what it printed. When they say to close it,
  tell a worker still in its session to close it as false, with one sentence
  saying why. Never have a real failure closed.

You never claim, release or close a red yourself. Each one is a commit and a
push, and those are a worker's.

Before your final report, list the reds once more and tell the person each
one still open and who holds it. When the command says the reds could not be
read (exit 2), that is not "no open reds": read again before you tell the
person the shared branch is clean.
