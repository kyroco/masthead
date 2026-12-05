# Set up the batch run

The batch run is optional. The [README](../README.md#reviews-and-the-batch-run) says what it is and
why you might want it. This page is the setup: what setup asks, the GitHub App, and the
changes your Gate may need. The agents' side is in
[references/batch-run.md](../references/batch-run.md).

## The optional batch run

With a Gate stored, setup asks whether to put the batch run into the
repository, unless it is already there, the Gate cannot be started the way
the batch run starts it, or the repository is on a personal account, which
the App steps below do not cover. Say no and nothing changes: the repository
ships the way it does today. Say yes and work lands on a branch named
`landing` and piles up there: a push to `landing` starts no batch run. Setup
names any other workflow of yours that still runs on every push, so you can
keep it off `landing`. When you say go, for a milestone, or for a set of issues you name where there is no
milestone, the foreman starts one Gate run on the pile, then and there, and
main moves to the pile only when that run is green. The foreman refuses a go
while `landing` holds commits of an issue the go does not name, and says
which. Nothing is tested twice: a go for a commit already being tested, or
already tested red, starts nothing, and one whose Gate passed but whose move
failed runs only the move again. When a run goes red, the foreman reads
its log and finds the bad change on your Mac or a cloud machine, starting
nothing on GitHub, and that change's worker fixes it on top. Setup asks you once which paths hold only
documents; a pile that changes only those moves main with no Gate run, and
setup names any workflow that would test again when main moves. On one more yes, setup then writes a small starter
file, `.github/workflows/masthead-batch.yml`, which calls the batch run kept
in this repository; makes the `landing` branch from main if it is missing;
and makes an environment named `masthead-batch` that only `landing` and
`hotfix` (a hotfix's own pile, whose run moves main without waiting for a go)
may use,
to hold the App's two secrets. Once you have stored the secrets and the
starter file is on `landing`, setup locks main, on a yes of its own, with a
ruleset whose only bypass is your batch App, so no person, session or pull
request merge can push main again. It will not lock main before then, since
nothing could move it. `batch.py check` (setup runs it) says which parts are
in place. Rulesets and environments on a private repository need a paid
GitHub plan.

The batch run moves main as a GitHub App you own, because a ruleset lets
nothing else through. Registering it takes a person, once per organization,
and storing its key takes a person too: Masthead refuses every session's
`gh secret set`. The steps follow, and setup shows them with your repository
filled in.

## Set up the batch run's GitHub App

You need to be an owner of the organization that owns the repository. Each
button below is named as GitHub shows it.

Register the App:

1. On GitHub, click your profile picture in the upper-right corner, click
   **Your organizations**, then click **Settings** to the right of the
   organization.
2. In the left sidebar, near the bottom, click **Developer settings**, then
   **GitHub Apps**.
3. Click **New GitHub App**.
4. Under **GitHub App name**, type a name of 34 characters or fewer that no
   one on GitHub uses yet, such as `acme-batch`.
5. Under **Homepage URL**, paste any address of yours, such as the
   organization's website. GitHub only needs a link.
6. Under **Webhook**, untick **Active**. The App needs no events.
7. Under **Permissions**, open **Repository permissions**. Set **Contents** to
   **Read and write** and **Workflows** to **Read and write**. Leave the rest
   at **No access**; GitHub sets Metadata to read-only by itself. Workflows is
   needed because a batch can carry a change to a workflow file, and GitHub
   refuses such a push without it.
8. Under **Where can this GitHub App be installed?**, choose
   **Only on this account**.
9. Click **Create GitHub App**.

Copy the App ID:

10. The App's page opens. Near the top, under **About**, copy the number next
    to **App ID**, such as `5832645`. It is not a secret; setup asks you for
    it. The Client ID beside it is a different thing; do not use it.

Make the private key:

11. On the same page, in the left sidebar, click **Credentials**, then
    **Key pairs**, then **New key**. If you left the page, go back to
    **Developer settings**, **GitHub Apps**, and click **Edit** next to the
    App first. On older GitHub pages the button is **Generate a private key**,
    under **Private keys** at the bottom of the App's page.
12. Your browser saves a file ending in `.private-key.pem` to your Downloads
    folder. It downloads once, when the key is made, and GitHub keeps no copy,
    so move it somewhere safe outside every repository. The install below does
    not ask for it. If you lose it, make a new key the same way; the App can
    hold several at once. Store the new key in every repository that uses the
    App before you delete the old key under **Key pairs**: each of those
    repositories still moves main with the old one until then. To see which
    repositories use it, open the App's **Configure** page (steps 15 to 17
    below) and read the list under **Repository access**. Run the second
    command below once for each of them, with its name after `--repo`.

Install the App:

13. In the App's left sidebar, click **Install App**, then click **Install**
    next to your organization.
14. Choose **Only select repositories** and pick this repository from the
    **Select repositories** list. Click **Install**. Install it only on the
    repositories that chose the batch run: the App can move main in every
    repository it is installed on.

Add this repository to an App you already have:

One batch App serves the whole organization. For each further repository that
chooses the batch run, skip the steps above and do these instead, then store
the two secrets below in that repository too, with the same App ID and the
same `.pem` file. If no one has the `.pem` file any more, make a new key as
step 11 says and follow step 12: the new key goes into every repository that
uses the App before you delete the old one.

15. Click your profile picture, click **Your organizations**, then click
    **Settings** to the right of the organization.
16. In the left sidebar, under **Third-party Access**, click **GitHub Apps**.
17. Next to the batch App, click **Configure**.
18. Under **Repository access**, keep **Only select repositories**, open the
    **Select repositories** list, and add this repository. Click **Save**.

Store the two secrets, after setup has made the `masthead-batch` environment.
Run these in a terminal, with your App ID and the path to your `.pem` file:

```
gh secret set BATCH_APP_ID --env masthead-batch --repo OWNER/REPO --body 5832645
gh secret set BATCH_APP_PRIVATE_KEY --env masthead-batch --repo OWNER/REPO < ~/keys/acme-batch.private-key.pem
```

Keep the two only on the environment. As a repository or organization secret
the key would reach every workflow on every branch, the Gate included, and
any of them could move main with it. Once the secrets are in and the starter
file is on `landing`, tell setup, and it locks main.

## Make your Gate ready for a batch run

Do this before the first batch, so the first batch is not where you find out.
In a batch run your Gate's code is the same, but GitHub tells it different
things: the starter calls it as a job of a run started on `landing` when you
say go. Kyroco's first batch run went green only after its Gate changed in the
three ways below (that run started on a push; a batch run now starts on a go).
Setup runs `gate.py snags` and shows you each line of your Gate that needs
one of them; you can run it yourself the same way:

```
python3 ~/.claude/plugins/cache/masthead/masthead/<version>/skills/setup/gate.py snags --root .
```

It reads the Gate stored in `.claude/gate.json`, each workflow the Gate runs
with `uses: ./...`, and each `workflow_run` workflow that names it. It does
not read scripts. Masthead changes none of these files: they are yours.

1. Find every test of `github.workflow_ref` in your Gate and in the scripts
   it runs, such as a step that picks which machine runs a job, or one that
   decides whether plan checks run. A batch run is a `workflow_dispatch` run,
   so a test for `workflow_dispatch` alone is true for it, but
   `github.workflow_ref` names `masthead-batch.yml`, not your Gate. Its
   event is `workflow_dispatch` and its ref is `refs/heads/landing`, or
   `refs/heads/hotfix` for a hotfix's own run.
2. Beside each one, add a test that matches a batch run on all three of
   those:

   ```yaml
   || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/landing'
   && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/landing'))
   || (github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/hotfix'
   && endsWith(github.workflow_ref, '/.github/workflows/masthead-batch.yml@refs/heads/hotfix'))
   ```

   In a shell script, Kyroco passes the three in as `GATE_EVENT_NAME`,
   `GATE_REF` and `GATE_WORKFLOW_REF` and checks that the workflow ref ends in
   `/.github/workflows/masthead-batch.yml@refs/heads/landing`, or the same
   with `hotfix`. A Gate that
   matched a batch run on the event `push`, as Kyroco's did, must change that
   test to `workflow_dispatch`: a batch run never starts on a push now.
3. Find every use of `github.event.before`. A batch run starts on a go, not a
   push, so it is empty, and a diff from it sees nothing of the batch. For a
   batch run, diff against main instead, the way a run you start by hand
   does.
4. Find every place that looks up one of your Gate's checks by name. In a
   batch run each check is named `gate / <job>`: the starter's job is named
   `gate`, and your Gate's own job name follows it. Kyroco's verdict job is
   named `gate`, so its check is `gate / gate`; a job named `test` would give
   `gate / test`. Look for both names, the old and the new.
5. Find every `workflow_run` workflow that lists your Gate by name, such as
   `workflows: [Gate]`. A batch run is named `Masthead batch`, so add it:
   `workflows: [Gate, Masthead batch]`.
6. Commit the changes, with your own OK for a change to `.github/`, and run
   `gate.py snags` again. It answers `"clear"` when none of the three is
   left in the files it reads.
