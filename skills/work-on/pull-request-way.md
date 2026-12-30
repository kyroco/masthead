# The worker in the pull request way

Read this only when `project_fact.py --ships` prints `pull-request`: each
issue reaches main through one reviewed pull request. Steps 1 to 5 of
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` hold as written. This file
takes the place of its steps 6 to 9, and **A red** does not apply.

## What changes in the other steps

- **What done is.** Four things: every scenario in the issue has its one
  test, and it passes, but for a scenario test rule 1 gives none, which you
  check yourself; every UI element the issue touches works; the repo's
  pre-push check passes; and the PR is open. Then you stop.
- **Step 3.** Never commit or push to main: main changes only by merging the
  reviewed PR once its checks are green.
- **Step 5d.** `hard-gate.sh` refuses the PR while an upheld item has neither
  a `Finding-fixed:` nor a `Finding-ruled:` line.
- **Step 10.** Your report gives the PR number in place of a landing commit.

## Steps 6 to 9, in the pull request way

6. Commit, then run the repo's pre-push check on that last commit: the script
   its settings name as `PROJECT_PUSH_CHECK` (`settings.local.json` over
   `settings.json`, as `hooks/project_fact.py` reads them), or its own test
   command when it names none, in one command with nothing sourced.
   - Run it one time, after the last fix is in. Do not start it early, with
     the reviewers: any commit made after it starts makes its receipt stale.
   - Do not commit while it runs: its receipt would name a commit that is no
     longer the last one.
   - Read the output, not the exit code. When it cannot reach its test
     stack, do what it prints, and stop and report only when that fails too.
   - `hard-gate.sh` refuses the push and the PR until the check's receipt
     matches the commit.
   - A commit that changes a file under `.github/` or `scripts/ci/` needs
     the person's OK first: ask, with the reason, and once they say OK in a
     comment on the issue, add `CI-change-OK: <link to that comment>` to
     that commit's message.
7. Push and open one PR to main. Its body gives the unproven list, each
   review item fixed, rejected or sent to the foreman with its score, and
   `Fixes #<issue>`, or `Fixes <key>`, such as `Fixes DEF-12`, when the issue
   lives in Linear. Once the PR is open, set the Status to In Review with
   `set-status.sh`.
8. Wait for the merge.
   - Dispatched: when your foreman says it is ready to queue your PR, bring
     down your test stack and tunnels, then tell it "cleaned up". Keep your
     worktree and branch: your foreman may reuse this session, and GitHub
     deletes the branch after the merge.
     If the merge queue sends the PR back, fix it on the same branch.
   - Started by the person: once the PR has merged, check the issue closed
     and its Status reads Done, and fix either if not. Close each parent up
     the chain that has no open sub-issue left.
9. Once it merges, clean up what your own work created with the cleanup
   skill: your test stack, tunnels, worktree and local branch,
   and the remote branch named for the person to delete.

## On Linear

The branch is the key in lowercase, such as `def-12`, never `gitBranchName`,
and starts from `origin/main`. The PR body says `Fixes DEF-12`. Set
`In Review` with `UpdateIssue` once the PR is open. `Fixes DEF-12` moves the
issue to Done when the PR merges: check its status reads Done, and set it
with `UpdateIssue` if not.
