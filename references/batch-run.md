# The batch run

How a repository's commits on `landing` reach main (INFRA-270, INFRA-373). In a
repository that opted in, workers land verified commits with no pull request.
A repository opted in when `project_fact.py --ships` prints `batch`: its
stored Gate and this starter file are both committed on `origin/landing`
(INFRA-276). Every other repository ships the pull request way and has no
batch run. `landing` holds only whole things: a milestone builds on a pile of
its own and lands in one move, and an issue that stands alone lands alone
(see Piles). One run of the repository's own Gate tests everything on
`landing` past main, together, and main moves to its last commit only when
the run is green. A batch starts when the person says go, or, where the
repository turned that on, by itself each time something lands.
Robert, November 18, 2026, agreeing to "One Gate run tests each batch. Green
moves main forward.": "I agree with 1 and 2".

## The parts

| Part | Where it lives | What it does |
|---|---|---|
| The piles | `skills/work-on/pile.py`, run by the foreman and the workers | Opens a pile, `pile/<name>/<n>`, for a milestone or a set of issues, adds a worker's commits to it, and lands it on `landing` in one move only when it is whole |
| The go | `skills/work-on/batch-go.py`, run by the foreman when the person says go | Checks everything on `landing` past main belongs to the issues the go names, then starts the starter file on `landing`, once, unless a run already tested or is testing that commit (INFRA-287) |
| The starter file | the repository's `.github/workflows/`, written by setup (INFRA-272) from `skills/setup/batch-starter.yml` | Starts on a go (`workflow_dispatch`), and on a push to `landing` or a pile where the repository's variable `MASTHEAD_BATCH_ON_LANDING` is `true`; keeps one batch running at a time on each branch, and runs the three jobs below |
| `plan` | `kyroco/masthead/.github/workflows/batch-plan.yml` | Stops a run on any branch but `landing` and the piles, a run neither a push nor a go started, or a go whose branch moved after it; reads `.claude/gate.json` at the batch's commit and stops when no Gate is stored or the starter runs another one |
| `gate` | the repository's own Gate, the workflow `.claude/gate.json` names | Tests the batch's last commit, started with `workflow_call`; skipped when the plan finds the batch changes only documents, or nothing (INFRA-287) |
| `move` | `kyroco/masthead/.github/workflows/batch-move.yml` | On `landing` only. When the Gate passed, or was skipped for documents and the move finds that true again, moves main forward to exactly that commit, as the batch App; then its second job brings every open pile up to the new main |

GitHub runs only workflow files that live in the repository, so the
repository holds the small starter file and Masthead holds the rest. The
starter calls Masthead's two workflows at `@main`.

## What starts a batch

Robert, November 19, 2026: "Isn't the whole point of this change is to keep
throwing things on the landing until I say: go to main?" A batch is a
milestone ("batch means milestone"), or, where there is no milestone, the
issues the person names ("and when no milestone exists, then it is a set of
issues I say: go on to make a push"), and the run starts when the person says
so ("I can say go when I want.").

Since INFRA-373 `landing` holds only whole things, so a landing is itself
the whole batch, and a repository may let each landing start its own run. The
switch is the repository's Actions variable `MASTHEAD_BATCH_ON_LANDING`: the
starter's plan job runs on a push only when it is `true`. A session never sets
it; a person does, in the repository's settings. While it is unset a push
starts a run GitHub ends at once, with every job skipped, and the go below is
the only way a batch starts.

With the switch on:

- A push to `landing` starts a batch on what landed. Green moves main.
- A push to a pile starts a batch on the pile. It runs the same Gate, so a
  worker hears of a red pile before the pile lands, and it never moves main:
  the starter's move job runs on `landing` alone, and the move refuses any
  other branch.

## The go

When the person says go, the foreman reads the milestone's issues from the
tracker, or takes the ones the person named, and runs, from a checkout:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py --milestone "<name>" <issue> ...
    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py <issue> ...

It reads main and `landing` from GitHub and finds each commit's issue in its
message, as `bad-commit.py` does: a `Fixes` or `refs` line first, then the
subject, and the last key on that line. Every commit on `landing` past main
must belong to a named issue, since the run tests `landing`'s last commit and
a green run moves main to all of it. A commit of any other issue, or of none,
stops the go: it names each such commit with its issue, and nothing starts.
A merge that only joins work the pile already holds belongs to no issue and is
passed over (MAST-60): a worker made it by merging the landing branch into
its own before pushing, and every commit it joins is checked by itself. The
go tells such a merge by building it again from its two parents
(`git merge-tree`) and comparing the files. A merge that differs, because
someone settled a conflict or edited it by hand, holds a change of its own:
it must name its issue like any other commit, or the go names it and stops.
Workers rebase and never merge, so a pile should hold no merge at all.
Otherwise it starts the starter on `landing` with three inputs: `pile` (what
the go was for), `issues` (the named issues found on the pile) and `sha`
(`landing`'s last commit). `--check` checks and starts nothing.

The go stops when main holds work `landing` does not. Main moves from
`landing` alone, so that means something else moved it, and the person hears
of it before anything lands.

A go's run has event `workflow_dispatch`, ref `refs/heads/landing`, and as
its `github.sha` the last commit of `landing` when the go reached GitHub.
`plan` stops it when that commit is not the `sha` the go checked: `landing`
moved in between, and the person says go again so the new commits are
checked too. A run a push started names no `sha`; it tests the commit the
push left the branch on. `plan` stops a run any other event started. The plan
job fails rather than being skipped on purpose: GitHub documents that a
failed need skips the jobs after it, but not how a caller reads a called
workflow whose every job was skipped.

## One run per batch

The starter's `concurrency` group lets one batch run at a time on each
branch. A batch that arrives while one runs waits; a newer one replaces the
one waiting (GitHub's concurrency rule, `cancel-in-progress: false`), so the
run that follows tests everything landed meanwhile, together. The group is
named for the branch (`masthead-batch-${{ github.ref_name }}`, and a push that starts nothing because the variable is off takes a group of its own, so it never replaces a waiting go), so a pile's
run never waits behind the run on `landing`.

## Piles

Whatever lands ships once it is proven, so nothing unfinished may sit on
`landing` (INFRA-373). Unfinished work waits on a pile:

1. The foreman opens a pile for a milestone, or for one issue that stands
   alone, a fix included:
   `pile.py open <name> --issue <key> ...`. The pile is the branch
   `pile/<name>/1`, started from `landing`, and its first commit is its
   record, `.claude/piles/<name>.json`: the issues it is for.
2. A worker starts its branch from the pile (`pile.py current <name>` prints
   it), claims its item onto it (`graph.py claim --pile <branch>`), and adds
   its verified commits: `pile.py add <name>` checks its branch holds the
   pile and prints the plain push, `git push origin HEAD:pile/<name>/<n>`,
   which the worker runs itself so the push check reads it like any other
   push. Nothing of them is on `landing`.
3. When the last issue is done the foreman lands the pile:
   `pile.py land <name>`. It lands the whole pile on `landing` with one plain
   push, or nothing. It refuses while an issue of the record has no commit on
   the pile, a commit belongs to an issue the record does not name, a graph
   item of one of its issues is neither done nor dropped, or `landing` holds
   work the pile does not.
4. A project that is not continuously deployed is opened with `--not-cd`. Its
   pile is tested like any other and lands only with `pile.py land <name>
   --go`, which the foreman runs on the person's word.

There is no hotfix lane. An urgent fix is an issue that stands alone: its
pile holds one issue, so it is whole as soon as that issue is done, and it
lands alone.

### When main moves

A pile that does not hold the new main catches up by itself (Korium 88d76698
and 1d25f459). After the move, the second job of `batch-move.yml` runs
`pile.py catch-up` as the batch App. For each open pile it builds a fresh
branch, `pile/<name>/<n+1>`, from the new main and carries the pile's commits
across, oldest first. A commit that no longer fits is left behind with every
later commit of the same item, and that item goes back to ready in the work
graph on the fresh branch, with a log entry that says why; a worker claims it
and builds it again against the same fixed check. A commit names its item
with a trailer, `Item: <name>`; one with no trailer belongs to its issue.

The old branch is never touched and nothing is force-pushed: it stays as the
record of what was left behind. `pile.py current`, `add`, `land` and
`graph.py claim` all read the newest branch, and a claim onto an old one is
refused. A catch-up that fails warns on the run's page and fails nothing:
main has already moved, and `pile.py catch-up` can be run again by hand.

The App's push of a fresh pile branch is a push like any other, so with the
switch on it starts that pile's batch, and a pile that no longer passes on
the new main is red before it lands.

## Never the same code twice (INFRA-287)

Robert, November 19, 2026: "then fix it so that if there is nothing new,
DON'T FUCKING TEST AGAIN!" and "Why do we run ANYTHING for a document commit?
Why?"

Before `batch-go.py` starts a run, it reads the batch runs GitHub holds for
landing's last commit:

| What GitHub holds for that commit | What the go does |
|---|---|
| A run still running or waiting | Starts nothing: a second run would test the same commit again |
| A run whose Gate passed and whose move failed | Runs that run's failed jobs again, only the move, so main moves with no Gate run. Only when every job that failed or was cancelled is a move job, so a failed Gate job is never run again on its own and then moved |
| A run whose Gate went red | Starts nothing: nothing new has landed. The search for the bad change (`bad-commit.py <run>`) is the next step |
| Nothing, or runs that proved nothing (the plan stopped, or the run was cancelled) | Starts a run |
| GitHub does not answer about its runs | Starts nothing and says to go again: a new run could test a commit that already passed |

A Gate job GitHub skips by its own `if:` in a batch run (one keyed on a pull
request or on main) does not stop a Gate from counting as passed, as long as
one of its jobs ran and passed.

Inside a run, the plan's second step compares the batch's files with main's.
When nothing differs, or only paths main's own `.claude/gate.json` names as
documents (`references/gate-fact.md`), its output `test` is `false`: the
starter skips the Gate job and the move still runs, told `proof: documents`.
The move checks the same thing again, against main as it reads it, before it
moves main, and refuses when the batch changes anything else. The list is read
from main, never from the pile, so a pile cannot widen its own exemption, and
a change under `.github/` or to `.claude/gate.json` always runs the Gate.
Anything the plan cannot read (main, the list) runs the Gate, as before.

A starter written before INFRA-287 has no skip: its Gate runs on every go.
`batch-go.py` says so when the pile is only documents, and setup writes the
starter again (`batch.py write`).

The move pushes main, and a workflow of the repository that runs on a push to
main runs again there, on the commit the batch run just proved. Setup names
each such workflow (`gate.py snags`, kind `main-push`); keeping one that only
tests off main is the repository's change to `.github/`.

## Green, red, and no Gate

- Green: `move` checks the commit is still on `landing` and main is behind it,
  then pushes it to main with a plain push, never forced. Main ends on the
  batch's last commit, the one the Gate tested.
- Red, cancelled, or skipped for any reason but documents: `move` does not
  run, and if it is ever made to run it refuses anything but a Gate that
  passed, or one skipped with `proof: documents` that it finds true again.
  Main stays where it was.
  The foreman then runs the search for the change that turned the batch red,
  which names it and says whose it is, and takes nothing off landing; its
  worker fixes it on top (`references/bad-commit.md`).
- No Gate stored: `plan` stops with "No Gate is stored in .claude/gate.json,
  so the batch run does not start and main does not move." The Gate and the
  move never start. Robert, November 19, 2026: "yes that's the right
  recommendation, keep the old way, new way is an option".

The batch run never works the Gate out. It reads the stored answer
(`references/gate-fact.md`) and checks the starter runs that one; a stored
Gate that cannot be started with `workflow_call` stops the run too, since the
starter runs the Gate as a job of its own.

## The count for the person (MAST-59)

After main has moved, the move adds one line to the run's summary page when
the repository has a work graph: how many chapters passed in this batch (every
outcome check of the chapter done, and not so on main before), and how many
times an agent waited on the person (the graph's `asked` log entries the batch
carries). It is written to the summary page only, never to the log, and a
fault in it fails nothing. Robert, November 30, 2026: "as long as it's a
report for me, and not something the agents use to adjust or fake, fine". So
no agent reads it or works it out. It counts logged questions only; a stop, an
alarm and a go after a failure are not counted yet.

## Green is decided inside the run

A go's run is a `workflow_dispatch` run, whose check does not count toward a
ruleset's required status check, so no required check says a batch is green. The `move` job runs
only after the `gate` job passed in the same run, and that is the decision.

## What the repository needs

Setup's part (INFRA-272), each after the person's yes, through
`skills/setup/batch.py`: the starter file as `python3 skills/setup/gate.py
starter` prints it, written to `.github/workflows/masthead-batch.yml`; the
`landing` branch, made from main through GitHub's API when missing; an
environment named `masthead-batch` that only `landing` may use, holding the
App's id and key as the secrets `BATCH_APP_ID` and `BATCH_APP_PRIVATE_KEY`,
which a person stores; and, last, the lock on main, a ruleset refusing every
update, force push and delete of main whose only bypass is the batch App.
`batch.py lock` refuses until the landing branch on GitHub holds the starter
file setup writes and the environment holds both secrets, since a main locked
before the batch run can move it would never move again. `batch.py check`
answers `"offer"` false, and setup asks nothing, when the batch run is already
in place, the stored Gate cannot be started with `workflow_call`, or the
repository is on a personal account, which the App steps do not cover.
`batch.py check` says which parts are in place, changes nothing, and names any
other rule on main that would refuse the App. The README's "Set up the batch
run's GitHub App" holds the click-by-click App steps; `batch.py steps` prints
them for setup.

The key stays out of every workflow but the move. GitHub hands an
environment's secrets only to a job that names the environment, and only
`move` in `batch-move.yml` names `masthead-batch`. The Gate, called with
`secrets: inherit`, gets the repository's and organization's secrets, never the
environment's, and a workflow on any other branch that names the environment
is refused by its branch rule. A key stored anywhere else would undo this, so
`batch.py check` fails while the key is also a repository secret or an
organization secret the repository can read.

`gate.py starter` fills in the stored Gate and grants the starter's Gate job
the strongest token permission each of the Gate's jobs asks for: a called
workflow may ask for no more than its caller job grants, or GitHub refuses
the whole run before any job starts.

`plan` reads the starter's own `uses: ./...` lines, the workflow GitHub runs
as the Gate, and stops unless they name the stored Gate and nothing else.

## What the Gate sees in a batch run

The Gate runs the same code in a batch run as anywhere else, but what GitHub
tells it differs. Kyroco's first batch run (run 44591628232, November 19,
2026, 1:48 to 2:07 PM Eastern) went green only after its Gate changed in
three ways (INFRA-283). Any Gate that routes by event meets the same three.

| What the Gate reads | In a batch run | What breaks | Kyroco's fix |
|---|---|---|---|
| `github.event_name`, `github.ref`, `github.workflow_ref` | `push` or `workflow_dispatch`, on `landing` or a pile, and the ref of `masthead-batch.yml` at the run's own ref, because the starter calls the Gate as a job | A test on `github.workflow_ref` naming the Gate is false; a batch arm that names one event or one branch misses the other batch runs | Match the starter, at whatever ref the run is on: `github.workflow_ref` ends in `masthead-batch.yml@` and `github.ref` |
| `github.event.before` | Empty after a go, and after a push only where that one push began | A diff from there does not see the batch | Diff a batch run against main, as a run started by hand does |
| The check's and the run's names | Each check is `gate / <job>`, the starter's job `gate` then the Gate's own job name (Kyroco's verdict job is `gate`, so its check is `gate / gate`); the run is `Masthead batch`, not `Gate` | A script looking for the check by the job's name alone, or a `workflow_run` helper listening to "Gate", sees nothing | Match both names: `workflows: [Gate, Masthead batch]`, and both `gate` and `gate / gate` |

Kyroco's first batch run started on a push to `landing`, and later ones on a
go (INFRA-285); since INFRA-373 a batch run starts on either, on `landing` or
on a pile. So the batch arm of its plan-check test, part of the `if:` in its
`gate.yml` (the whole test adds two more conditions), names no event and no
branch. It asks whether the starter, at the run's own ref, started the run:

```yaml
if: >-
  github.event_name == 'pull_request'
  || (github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/main')
  || endsWith(github.workflow_ref, format('/.github/workflows/masthead-batch.yml@{0}', github.ref))
```

A Gate that must tell a pile's batch from the one on `landing` adds
`github.ref == 'refs/heads/landing'` beside that arm, or
`startsWith(github.ref, 'refs/heads/pile/')`.

`python3 skills/setup/gate.py snags` points at each line that keys on one of
the three, in the stored Gate, every workflow it calls with `uses: ./...`,
and every `workflow_run` helper that names it, and says what a batch run
would miss there. A line that only declares a trigger is never pointed at, and
a line with its own fix within four lines counts as fixed: a batch arm naming
`masthead-batch.yml` beside a `github.workflow_ref` test or `github.event.before`,
a test for `== 'Masthead batch'` beside a test of the run's name, or
`gate / <job>` beside a lookup of that job's check. A test for a `push` beside
`refs/heads/landing` or `masthead-batch` is a batch arm that misses a batch a
go started, and is pointed at as `push`. A batch arm naming
`masthead-batch.yml@refs/heads/` and a branch misses a batch on any other
branch, and is pointed at as `pile`. And every other workflow of the
repository that starts on a push to `landing` (a push trigger with no branch
filter, or one that takes `landing`) is named as `landing-push`: it runs on
each landing and uses minutes outside the batch run, until it is kept off
`landing`.

GitHub starts a workflow by hand only when its file is on the default branch,
so the starter must be on main before the first go, as well as on `landing`.
When GitHub refuses the go, `batch-go.py` says so. A `workflows:` list that
names Masthead batch fixes the list, not a name test below it. It reads workflow files only: a script the Gate
runs (Kyroco's runner picker was one) needs the same search by hand. Setup
runs it before the starter lands, so the first batch is not where these show.
Masthead changes no repository's Gate; fixing a snag is the repository's
change to `.github/`.
