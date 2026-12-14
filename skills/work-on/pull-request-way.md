# The worker in the pull request way

Read this only when `project_fact.py --ships` prints `pull-request`: each
issue reaches main through one reviewed pull request. It changes the steps of
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` and of **Opening a PR** as
below, and every other step holds.

## The worker's steps

- **Step 3.** Make the branch with `--base main`, never `landing`.
- **Step 4, what done is.** Four things: every scenario in the issue has its
  one test, and it passes, if your work involves UI then every UI element
  related to this issue is functional, the repo's pre-push check passes, and
  the PR is open. Then you stop.
- **Step 6.** Once the PR is open, set the Status to In Review with
  `set-status.sh`.
- **Step 7.** Your report gives the PR number in place of the commits you
  landed.
- **After the merge.** Dispatched: when your foreman says it is ready to
  queue your PR, bring down your test stack and tunnels and delete your
  branch's code index, then tell it "cleaned up". Keep your worktree and
  branch: your foreman may reuse this session, and GitHub deletes the branch
  after the merge. If the merge queue sends the PR back, fix it on the same
  branch. Started by the person, once the PR has merged: check the issue
  closed and its Status reads Done, and fix either if not. Close each parent
  up the chain that has no open sub-issue left. Then do step 10 below.
- **On Linear.** The branch from `gitBranchName` starts from `origin/main`.
  The PR body says `Fixes DEF-12`; set `In Review` with `save_issue` once the
  PR is open. `Fixes DEF-12` moves the issue to Done when the PR merges:
  check its status reads Done, and set it with `save_issue` if not.

## Opening a PR, steps 9 and 10

Steps 1 to 8 of **Opening a PR** hold, without the batch way's rebase in
step 8. Then:

9. Push and open one PR to main. Its body gives the unproven list, each
   review item fixed, rejected or sent to the foreman with its score, and
   `Fixes #<issue>`, or `Fixes <key>`, such as `Fixes DEF-12`, when the
   issue lives in Linear. Never
   commit or push to main: main changes only by merging the reviewed PR once
   its checks are green.
10. Once it merges, clean up what your own work created, from the main
    checkout: bring down the test stack and any tunnels as the repo's
    procedures say, delete the branch's code index
    (`korium-cli delete <branch>`), `git worktree remove` the worktree (never
    forced; report what blocks it), delete the branch locally, and name the
    remote branch for the user to delete. The irreversible-action gate
    refuses a session that deletes a remote branch, so the user makes that
    call.
