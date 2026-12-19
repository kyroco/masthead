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

When a Landfall worker tells you its work met another agent's (a clash, or a
check that failed on the two together) and names that agent's work branch,
find the worker on that branch: each Landfall worker's report names its own.
A clash that names no agent, only the shared branch, is the worker's to fix
alone. When it is still in its session, send it the message, and
pass each answer back, until the two agree whose side changes and how; the
worker who changes it then hands in again. When that worker has ended, tell
the first worker so: it fixes its own side alone. Neither case is a question
for the person unless the two disagree on what an issue asks for.

An issue can start once every blocker has landed through Landfall, so count
it among those that can start now.
