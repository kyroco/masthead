# Set up the batch run

The batch run is optional. The [README](../README.md#reviews-and-the-batch-run)
says what it is and why you might want it. This page covers setup: what setup
asks, the GitHub App, and the changes your Gate may need. The agents' side is in
[references/batch-run.md](../references/batch-run.md).

## When setup offers it

Setup asks whether you want the batch run once a Gate is stored. It does not ask
when:

- the batch run is already in place,
- your Gate cannot be started the way the batch run starts it, or
- the repository is on a personal account. The App steps are for an
  organization's repository.

Say no and nothing changes: the repository ships the way it does today.

The batch run moves main for a repository that lands through Landfall
(`PROJECT_LANDFALL` on): Landfall lands each worker's work on `landing`, and the
batch run tests the pile. A repository with the batch run and no Landfall still
ships the pull request way: no worker pushes to `landing` itself.

## What changes when you say yes

| Before | With the batch run |
|---|---|
| Work merges to main one pull request at a time | Work lands on a branch named `landing` and piles up there |
| CI runs on every push | A push to `landing` starts nothing |
| Main moves on each merge | Main moves once, when one Gate run on the whole pile is green |

How a batch goes:

1. You say go, for a milestone, or for a set of issues you name when there is no
   milestone.
2. The foreman refuses the go if `landing` holds commits of an issue the go does
   not name, and says which.
3. The foreman starts one Gate run on the pile.
4. Green: main moves to the pile.
5. Red: the foreman has one Haiku agent read the run's log and find the bad
   change on your Mac or a cloud machine. It starts nothing on GitHub. That
   change's worker fixes it on top.

Nothing is tested twice:

- A go for a commit already being tested, or already tested red, starts nothing.
- A go whose Gate passed but whose move failed runs only the move again.
- A pile that changes only documents moves main with no Gate run. Setup asks you
  once which paths hold only documents.

Setup also names any workflow of yours that still runs on every push, so you can
keep it off `landing`, and any workflow that would test again when main moves.

## What setup makes

Each part waits for your yes.

| Part | What it is |
|---|---|
| Starter file | `.github/workflows/masthead-batch.yml`, a small file that calls the batch run kept in the Masthead repository |
| `landing` branch | Made from main if it is missing |
| `masthead-batch` environment | Holds the App's two secrets. Only `landing` and `hotfix` may use it. `hotfix` is an urgent fix's own pile, which moves main without waiting for a go. |
| Lock on main | A ruleset whose only bypass is your batch App, so no person, session or pull request merge can push main again. It has a yes of its own. |

Setup locks main only after you have stored the secrets and the starter file is
on `landing`, since nothing could move main before then. `batch.py check` (setup
runs it) says which parts are in place.

Rulesets and environments on a private repository need a paid GitHub plan.

## The GitHub App

The batch run moves main as a GitHub App you own, because the ruleset lets
nothing else through.

- Registering the App takes a person, once per organization.
- Storing its key takes a person too. Masthead refuses every session's
  `gh secret set`.

Setup prints the click-by-click steps with your repository filled in. To see them
any time, run this in your repository:

```
python3 ~/.claude/plugins/cache/masthead/masthead/<version>/skills/setup/batch.py steps
```

In short:

| Step | What you do |
|---|---|
| 1. Register the App | In your organization's **Developer settings**, make a new GitHub App with **Contents** and **Workflows** set to **Read and write**, its webhook off, installable only on your account |
| 2. Copy the App ID | The number next to **App ID** on the App's page. Not the Client ID. |
| 3. Make a private key | A `.pem` file downloads once. GitHub keeps no copy, so keep it somewhere safe, outside every repository. |
| 4. Install the App | On **Only select repositories**, picking only the repositories that chose the batch run |
| 5. Store two secrets | `BATCH_APP_ID` and `BATCH_APP_PRIVATE_KEY`, on the `masthead-batch` environment only, with `gh secret set` in your own terminal |
| 6. Tell setup | Once the secrets are in and the starter file is on `landing`, setup locks main |

One App serves the whole organization. For each further repository, add it to the
App's **Repository access** list and store the same two secrets there.

Keep the secrets on the environment only. As a repository or organization secret,
the key would reach every workflow on every branch, the Gate included, and any of
them could move main with it.

## Make your Gate ready for a batch run

Do this before the first batch, so the first batch is not where you find out. Your
Gate's code stays the same, but GitHub tells it different things in a batch run:

| | A batch run |
|---|---|
| Event | `workflow_dispatch` |
| Ref | `refs/heads/landing`, or `refs/heads/hotfix` for a hotfix |
| `github.workflow_ref` | Names `masthead-batch.yml`, not your Gate |
| `github.event.before` | Empty |
| Check names | `gate / <job>`, such as `gate / test` |
| Run name | `Masthead batch` |

Setup runs `gate.py snags` and shows you each line of your Gate that needs a
change. You can run it yourself:

```
python3 ~/.claude/plugins/cache/masthead/masthead/<version>/skills/setup/gate.py snags --root .
```

It reads the Gate stored in `.claude/gate.json`, each workflow the Gate runs with
`uses: ./...`, and each `workflow_run` workflow that names it. It does not read
scripts. Masthead changes none of these files: they are yours.

1. **Find every test of `github.workflow_ref`** in your Gate and the scripts it
   runs, such as a step that picks which machine runs a job. A test for
   `workflow_dispatch` alone is true for a batch run, but the workflow ref is not
   your Gate's.
2. **Beside each one, add a test** that matches a batch run on all three things:

   ```yaml
   || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/landing'
   && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/landing'))
   || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/hotfix'
   && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/hotfix'))
   ```

   In a shell script, Kyroco passes the three in as `GATE_EVENT_NAME`, `GATE_REF`
   and `GATE_WORKFLOW_REF`. A Gate that matched a batch run on the event `push`
   must change that to `workflow_dispatch`: a batch run never starts on a push.
3. **Find every use of `github.event.before`.** It is empty in a batch run, so a
   diff from it sees nothing. Diff against main instead, the way a run you start
   by hand does.
4. **Find every place that looks up a check by name.** The starter's job is named
   `gate`, so a job named `test` becomes `gate / test`. Look for both the old and
   the new name.
5. **Find every `workflow_run` workflow that lists your Gate by name**, such as
   `workflows: [Gate]`, and add the batch run: `workflows: [Gate, Masthead batch]`.
6. **Commit the changes**, with your own OK for a change to `.github/`, and run
   `gate.py snags` again. It answers `"clear"` when nothing is left in the files it
   reads.

Kyroco's first batch run went green only after its Gate changed in these ways.
