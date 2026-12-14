# The foreman in the pull request way

Read this only when `project_fact.py --ships` prints `pull-request`: each
worker opens one PR, and you queue it. It changes the sections of
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` as below, and every other
section holds, reading "landing" as the worker's PR.

## Agree the run, and start a worker

An issue can start once every blocker has merged, and an issue whose blocker
is still open waits until that blocker merges. The number of workers is
sessions alive, the ones waiting for the merge queue included: a worker
counts from its start until its session is stopped after its merge.

## While they work

Hear from your workers, and wait on a queued PR or a CI run, as **Hear from a
worker, and wait on a run** in `hosts.md` says. A worker's first message is a
question, a split or its PR, and a free worker gets its next issue after a
merge. A PR with an item sent to you and not yet ruled on is not queued.

## Merge, and clean up

Queue the PR when all of these hold: CI is green; every review item the
worker's rule says to fix is fixed in it, and each one sent to you is ruled
on; the PR body's
unproven list holds nothing a customer would see; and the worker, told you are
ready to queue, has answered "cleaned up" (its test stack and code index are
gone; its worktree and branch stay). Otherwise park it with the reason. Auto
merge is off, so queue with the `enqueuePullRequest` GraphQL mutation, using
the PR's node id. That goes through `gh api graphql` even where the GitHub
connector is loaded: the connector has no call that queues a PR. Every other
GitHub call here goes through the connector when it is loaded, as **Which
tool makes the call** in the github-issues skill says.

With no `gh` (`command -v gh` finds nothing), park an issue through the
connector's label call. Queueing a PR and listing what a merge unblocks have
no connector call, so at either one stop and tell the person which step waits,
with "(brew install gh, then gh auth login)" after it: "`gh` is needed to queue
PR #<pr>" before the merge, or "`gh` is needed to list the issues that issue
#<n> unblocks" after it. Never skip one of these steps or report it done.

Once it merges: close its issue if the `Fixes` line did not, then each parent
up the chain that has no open sub-issue left, and set the merged issue and
each parent to Done with `set-status.sh` (GitHub deletes the merged branch).
List what it blocked:

    gh api repos/{owner}/{repo}/issues/<n>/dependencies/blocking --jq '.[] | "#\(.number) \(.state) \(.title)"'

Then give that worker its next ready issue, those first, as **Give a free
worker its next issue** in `hosts.md` says, and tell its worker as **A
worker's issue reached main** there says.

Every report to the person carries the count of issues closed by a merge in
the run. A split is not a stop: its sub-issues join the run like any other
issue.

## On Linear

- **Queue.** Queuing the PR is unchanged: it goes to
  GitHub's merge queue with the `enqueuePullRequest` mutation, as above.
- **Once it merges.** Set the merged issue to `Done`
  with `save_issue` if the `Fixes` line did not, then each parent up the chain
  with no open sub-issue left, and list what it blocked from `get_issue` with
  `includeRelations` true, its `relations.blocks`.
