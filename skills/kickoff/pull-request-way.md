# The foreman in the pull request way

Read this only when `project_fact.py --ships` prints `pull-request`: each
worker opens one PR, and you queue it. It changes the sections of
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` as below, and every other
section holds.

## How work lands

Each worker opens one pull request for its issue, and main changes only when
that PR merges. An issue can start once every blocker has merged, and an
issue whose blocker is still open waits until that blocker merges. Nothing
here is about Landfall, its check of a landing or a red.

## While they work

Hear from your workers, and wait on a queued PR or a CI run, as **Hear from a
worker** in `hosts.md` says. A worker's first message is a question, a split
or its PR. A PR with an item sent to you and not yet ruled on is not queued.

## When a worker lands

This takes the place of that section of `foreman.md`: a worker's PR is not on
main until you queue it and it merges.

Queue the PR when all of these hold:

- CI is green;
- every review item the worker's rule says to fix is fixed in it, and each
  one sent to you is ruled on;
- the PR body's unproven list holds nothing a customer would see;
- the worker, told you are ready to queue, has answered "cleaned up" (its
  test stack and code index are gone; its worktree and branch stay).

Otherwise park it with the reason. Auto merge is off, so queue with the
`enqueuePullRequest` GraphQL mutation, using the PR's node id. That goes
through `gh api graphql` even where the GitHub connector is loaded: the
connector has no call that queues a PR.

Once it merges:

1. Close its issue if the `Fixes` line did not, then each parent up the
   chain that has no open sub-issue left, and set the merged issue and each
   parent to Done with `set-status.sh`. GitHub deletes the merged branch.
2. List what it blocked:

       gh api repos/{owner}/{repo}/issues/<n>/dependencies/blocking --jq '.[] | "#\(.number) \(.state) \(.title)"'

3. Give that worker its next ready issue, those first, as **Give a free
   worker its next issue** in `hosts.md` says.

With no `gh` (`command -v gh` finds nothing), park an issue through the
connector's label call. Queueing a PR and listing what a merge unblocks have
no connector call, so at either one stop and tell the person which step
waits, with "(brew install gh, then gh auth login)" after it. Never skip one
of these steps or report it done.

## A break, and work whose worker is gone

Reds are Landfall's, so that part does not apply. A worker whose session
ended before its PR merged gets a new worker on the issue, whose prompt names
the earlier worker's branch and its PR.

## On Linear

- **Queue.** Queuing the PR is unchanged: it goes to GitHub's merge queue
  with the `enqueuePullRequest` mutation, as above.
- **Once it merges.** Set the merged issue to `Done` with `UpdateIssue` if
  the `Fixes` line did not, then each parent up the chain with no open
  sub-issue left, and list what it blocked from its `relations`.
