# The batch run

How a repository's commits on `landing`, or a hotfix's on `hotfix`, reach main (INFRA-270, INFRA-286). In a
repository that opted in, workers land verified commits on `landing` with no
pull request. A repository opted in when `project_fact.py --ships` prints
`batch`: its stored Gate and this starter file are both committed on
`origin/landing` (INFRA-276). Every other repository ships the pull request
way and has no batch run. Commits pile up on `landing`, and a push starts
nothing. When the person says go, one run of the repository's own Gate tests
the whole pile, together, and main moves to the pile's last commit only when
the run is green. A hotfix has a pile of its own, `hotfix`, whose run starts
as soon as it lands (see The hotfix pile).
Robert, November 18, 2026, agreeing to "One Gate run tests each batch. Green
moves main forward.": "I agree with 1 and 2".

## The parts

| Part | Where it lives | What it does |
|---|---|---|
| The go | `skills/work-on/batch-go.py`, run by the foreman when the person says go, or with `--hotfix` as soon as a hotfix lands | Checks the pile on `landing` (or `hotfix`) belongs to the issues the go names, brings main in with one merge when main holds work the pile does not, then starts the starter file on that branch, once, unless a run already tested or is testing that commit (INFRA-287) |
| The starter file | the repository's `.github/workflows/`, written by setup (INFRA-272) from `skills/setup/batch-starter.yml` | Starts only on a go (`workflow_dispatch`), never on a push, keeps one batch running at a time on each pile, and runs the three jobs below |
| `plan` | `kyroco/masthead/.github/workflows/batch-plan.yml` | Stops a run on any branch but `landing` and `hotfix`, a run no go started, or one whose pile moved after the go; reads `.claude/gate.json` at the batch's commit and stops when no Gate is stored or the starter runs another one |
| `gate` | the repository's own Gate, the workflow `.claude/gate.json` names | Tests the batch's last commit, started with `workflow_call`; skipped when the plan finds the batch changes only documents, or nothing (INFRA-287) |
| `move` | `kyroco/masthead/.github/workflows/batch-move.yml` | When the Gate passed, or was skipped for documents and the move finds that true again, moves main forward to exactly that commit, as the batch App, when it is still on the run's own pile |

GitHub runs only workflow files that live in the repository, so the
repository holds the small starter file and Masthead holds the rest. The
starter calls Masthead's two workflows at `@main`.

## The go

Robert, November 19, 2026: "Isn't the whole point of this change is to keep
throwing things on the landing until I say: go to main?" A batch is a
milestone ("batch means milestone"), or, where there is no milestone, the
issues the person names ("and when no milestone exists, then it is a set of
issues I say: go on to make a push"), and the run starts when the person says
so ("I can say go when I want."). The starter has no push and no schedule
trigger, so the pile costs no GitHub minutes until the go.

When the person says go, the foreman reads the milestone's issues from the
tracker, or takes the ones the person named, and runs, from a checkout:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py --milestone "<name>" <issue> ...
    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py <issue> ...

It reads main and `landing` from GitHub and finds each commit's issue in its
message, as `red-run.py` does: a `Fixes` or `refs` line first, then the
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

The run's event is `workflow_dispatch`, its ref `refs/heads/landing`, and its
`github.sha` the last commit of `landing` when the go reached GitHub. `plan`
stops the run when its event is anything but `workflow_dispatch` (an older
starter, written before INFRA-285, still starts on every push, and each such
run costs one short plan job that fails, so the Gate and the move are
skipped, until setup writes the starter again; `batch-go.py` refuses a go
until then. The plan job fails rather than being skipped on purpose:
GitHub documents that a failed need skips the jobs after it, but not how a
caller reads a called workflow whose every job was skipped), and when that commit is not the `sha` the go checked: `landing`
moved in between, and the person says go again so the new commits are
checked too.

## One run per batch

The starter's `concurrency` group lets one batch run at a time on each pile.
A go while a batch runs waits; a newer go replaces the one waiting (GitHub's
concurrency rule, `cancel-in-progress: false`). The group is named for the
branch (`masthead-batch-${{ github.ref_name }}`), so a hotfix never waits
behind a milestone's run, and a milestone's go never replaces a hotfix's
waiting run.

## The hotfix pile

An urgent fix does not wait for the milestone's go. Robert, November 19,
2026: "fine, figure out a way to make its own pile. On a hot fix, we land and
push that fix to main." A hotfix has its own pile, the branch `hotfix` (INFRA-286):

1. The person says the issue is a hotfix, and the foreman tells its worker to
   land on `hotfix`. The worker rebases onto what
   `batch-go.py --hotfix --base` prints (`origin/main`, or `origin/hotfix`
   while another hotfix waits there) and lands with
   `git push origin HEAD:hotfix`. Nothing lands on `landing`, and a push to
   `hotfix` starts nothing.
2. As soon as the landing is accepted, the foreman starts the hotfix's own
   run, with no wait for a go:
   `batch-go.py --hotfix <issue> ...`. It checks the `hotfix` pile as a go
   checks `landing`, and starts the starter on `hotfix`. A green run moves
   main to the hotfix's last commit, so main gains the hotfix and nothing of
   the milestone pile. A red one leaves main alone; the hotfix's worker fixes
   it on top on `hotfix`, and the foreman starts the hotfix's run again.
3. `landing` is not touched. Main now holds the hotfix and `landing` does
   not, so the next go on `landing` first makes one merge of main into it,
   with no checkout, and pushes it plainly, never forced. The run tests that
   merge, the milestone pile with the hotfix, and a green run moves main to
   both. The pile check passes over a merge whose other parents are all on
   main: it carries no issue of its own. When the push of the merge loses the
   race with a worker landing at the same moment, the go reads the new pile,
   checks it again and makes the merge on it, up to three tries.

The go stops, and pushes nothing, when git cannot put main and the pile
together on its own: they change the same lines of a file, or one deletes or
renames a file the other changes (it gives git's own line for each conflict; a worker merges
`origin/main` into the pile by hand and lands the merge). It stops too when
the merge leaves a file under `.github/`
or `scripts/ci/` unlike both sides, which INFRA-274's push check refuses
without the person's OK. A change to the CI checks on one side only is
already OKed there and passes.

A hotfix's run has event `workflow_dispatch`, ref `refs/heads/hotfix`, and a
`github.workflow_ref` ending `/.github/workflows/masthead-batch.yml@refs/heads/hotfix`.
A Gate arm that matches a batch run on `refs/heads/landing` alone does not
match it, and treats it as a run started by hand on a branch; `gate.py snags`
points at such an arm (see What the Gate sees in a batch run).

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
| A run whose Gate went red | Starts nothing: nothing new has landed. Reading the red run (`red-run.py <run>`) is the next step |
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
  The foreman then reads the red run (`red-run.py <run>`, which starts
  nothing on GitHub), finds the change that turned the batch red as
  `foreman.md` says, and takes nothing off landing; its worker fixes it on
  top.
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

A `workflow_dispatch` run's check does not count toward a ruleset's required
status check, so no required check says a batch is green. The `move` job runs
only after the `gate` job passed in the same run, and that is the decision.

## What the repository needs

Setup's part (INFRA-272), each after the person's yes, through
`skills/setup/batch.py`: the starter file as `python3 skills/setup/gate.py
starter` prints it, written to `.github/workflows/masthead-batch.yml`; the
`landing` branch, made from main through GitHub's API when missing; an
environment named `masthead-batch` that only `landing` and `hotfix` may use, holding the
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
other rule on main that would refuse the App. "Set up the batch run's GitHub
App" in `docs/batch-run-setup.md` holds the click-by-click App steps;
`batch.py steps` prints them for setup.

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
| `github.event_name`, `github.workflow_ref` | `workflow_dispatch`, and the ref of `masthead-batch.yml@refs/heads/landing`, because the starter calls the Gate as a job | A test keyed on `workflow_dispatch` alone is true, but one on `github.workflow_ref` naming the Gate is false; a batch arm keyed on `push` is never true | Match a batch run on all three: event `workflow_dispatch`, `github.ref` `refs/heads/landing`, and `github.workflow_ref` ending in `masthead-batch.yml@refs/heads/landing`; and the same three with `hotfix` for a hotfix's own run (INFRA-286) |
| `github.event.before` | Empty: a go is not a push | A diff from there sees nothing of the batch | Diff a batch run against main, as a run started by hand does |
| The check's and the run's names | Each check is `gate / <job>`, the starter's job `gate` then the Gate's own job name (Kyroco's verdict job is `gate`, so its check is `gate / gate`); the run is `Masthead batch`, not `Gate` | A script looking for the check by the job's name alone, or a `workflow_run` helper listening to "Gate", sees nothing | Match both names: `workflows: [Gate, Masthead batch]`, and both `gate` and `gate / gate` |

Kyroco's first batch run started on a push, before INFRA-285. The batch arms
of its plan-check test, part of the `if:` in its `gate.yml` (the whole test
adds two more conditions), match a batch run started by a go once the last
arm tests `workflow_dispatch`, not `push`, and a hotfix's run once an arm for
`hotfix` stands beside it (INFRA-286):

```yaml
if: >-
  github.event_name == 'pull_request'
  || (github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/main')
  || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/landing'
  && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/landing'))
  || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/hotfix'
  && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/hotfix'))
```

`python3 skills/setup/gate.py snags` points at each line that keys on one of
the three, in the stored Gate, every workflow it calls with `uses: ./...`,
and every `workflow_run` helper that names it, and says what a batch run
would miss there. A line that only declares a trigger is never pointed at, and
a line with its own fix within four lines counts as fixed: a batch arm naming
`masthead-batch.yml` beside a `github.workflow_ref` test or `github.event.before`,
a test for `== 'Masthead batch'` beside a test of the run's name, or
`gate / <job>` beside a lookup of that job's check. A test for a `push` beside
`refs/heads/landing` or `masthead-batch` is a batch arm from before INFRA-285
and is pointed at: it is never true now. A batch arm naming
`masthead-batch.yml@refs/heads/landing` with no `hotfix` within four lines is
from before INFRA-286 and is pointed at as `hotfix`: it misses a hotfix's run. And every other workflow of the
repository that starts on a push to `landing` (a push trigger with no branch
filter, or one that takes `landing`) is named as `landing-push`: it runs on
each landed change and uses minutes outside the batch run, until it is kept
off `landing`.

GitHub starts a workflow by hand only when its file is on the default branch,
so the starter must be on main before the first go, as well as on `landing`.
When GitHub refuses the go, `batch-go.py` says so. A `workflows:` list that
names Masthead batch fixes the list, not a name test below it. It reads workflow files only: a script the Gate
runs (Kyroco's runner picker was one) needs the same search by hand. Setup
runs it before the starter lands, so the first batch is not where these show.
Masthead changes no repository's Gate; fixing a snag is the repository's
change to `.github/`.
