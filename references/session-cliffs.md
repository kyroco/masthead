# Conditional operating procedures (every repo)

This file is the runtime source for `hooks/prime-context.py`.
Each bold lead below is an API: the hook matches it exactly and injects the
block when a user prompt touches that operation. A repo can carry its own
`.claude/references/session-cliffs.md`; a lead found there wins over the same
lead here, so a repo states its own version of a procedure and this file holds
the general one. Renaming or removing a lead requires changing the hook and its
tests in the same edit.

These are procedures, not authorization. The active request, permissions,
sandbox, and hooks still decide whether an action may run.

**Reading a test result at all.** A green count proves nothing about which tests
ran. A red run naming tests proves they did. Read the output, not the exit code,
and check removals as well as presence; a green run on a dirty tree
proves nothing about the intended tree. The proof a test works is that it
failed before the change and passes after. Nothing breaks code on purpose to
prove a test, not once and not on every run, except to prove a delete: break
the code the test guards once, run that area's tests, put the code back, and
never commit the break. More ways a run lies about itself:

- An edit that changes line count moves the test, so a line-numbered selection
  matches nothing and prints "All tests have been excluded. Result: 0 tests" with
  exit 0. Re-find line numbers after any such edit.
- `assert/2`'s message is evaluated on every pass, because `assert/2` is a
  function (only `assert/1` is a macro). Put anything expensive, or anything that
  observes the system under test, in `if cond do flunk(...) end`.
- To test an old version of a hook, check that sha out as a worktree and run it in
  place; a copy in `/tmp` resolves its own location to the scratch directory and
  refuses everything.
- Give every run its own output file (`mktemp`, or a name with the pid). Two runs
  redirected to one path overwrite each other and leave one header and two
  summaries without looking corrupt; a capture with more summaries than headers
  is not a run.
- Output position is not time when Logger is in the stream; Logger stamps at the
  call and writes later. Never infer concurrency from output position.
- On macOS bash 3.2 under `set -u`, `"${a[@]}"` on an empty array aborts, so a
  trap handler that opens by looping over a list dies before cleaning anything.
  Guard with `${#a[@]}` or `"${a[@]+"${a[@]}"}"`.

**Committing in a shared worktree.** `git commit` commits the whole index, not the
paths you just added. Staging one file and committing takes everything anyone
else left staged with it, under your message. Always pass a pathspec.

    git add -- <intended paths>
    git commit -m "..." -- <the same paths>

The pathspec goes after the message. `git commit -- <paths> -m "..."` reads the
message as another pathspec and refuses; that refusal is the good case.

- Take before-and-after measurements on a copy, never by reverting or moving the
  file in place: a wide `git add` picks up the deletion under somebody else's
  commit message.
- `git status --short` printing nothing is the only cheap proof that a file you
  are about to write is not held by another lane.
- After a rebase a commit has a new sha, so `git merge-base --is-ancestor <old
  sha>` says not merged forever. Compare `git patch-id --stable`, or find the
  subject in `git log <branch> --oneline`.

Four spellings of the same mistake, because a bulk command does not know what
else lives under the path:
<!-- Not bold-at-line-start on purpose: prime-context.py bounds a cliff at the
next bold lead, so a bold opener here silently truncates the injection. -->

    git add -A                     sweeps in other work
    git commit  (no pathspec)      takes the whole index
    git checkout -- <dir>          reverts every file under it
    git checkout HEAD -- <file>    destroys your own uncommitted work

To undo an edit of your own, reverse it with an Edit call, or copy the file
to the scratchpad first and restore from the copy. Commit first, so
HEAD is where your work is.

**Opening a PR.** Every change reaches main in this order, and the
repository's committed facts say which way. Run `git fetch origin`, then
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --ships`. It prints
`batch` only when the repository opted in to Masthead's batch run: the stored
Gate (`.claude/gate.json`) and the batch starter file
(`.github/workflows/masthead-batch.yml`) are both committed on
`origin/landing`. That is the batch way: commits land on the landing branch
with no pull request. When a shallow checkout never fetched `landing`,
as a single-branch cloud clone has not, `--ships` fetches it by name first
and, when origin has it, adds it to the branches `git fetch origin` brings.
When the person has told the foreman to land by hand on `landing` before the
repository has the batch run, the foreman's prompt to you says so, and you
follow the batch way's steps whatever `--ships` prints; by hand is the
person's choice, never inferred from a `landing` branch alone. Two other
ways have their own file, read only when `--ships` prints that way. Anything
else, a repository part way through setting up the batch run included,
prints `pull-request`: one reviewed PR per issue, and
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/pull-request-way.md` holds its steps 9
and 10. It prints `landfall` when the repository's settings say it lands
through Landfall (`PROJECT_LANDFALL`): steps 1 to 7 hold, and
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/landfall-way.md` takes the place of
steps 8 to 11. The lead keeps its old name so a repository's own version
still replaces it. The steps live here and in those two files and nowhere
else; a repo supplies only its own facts (its pre-push check, its changelog
format) in its `CLAUDE.md` and `docs/conventions/`.

1. Build on a branch and commit, testing by the five test rules in **Build
   it** of the worker's steps (`skills/work-on/worker.md`). Keep one list:
   what you did not prove. Use the SQL the issue's `Database design` gives,
   as written, and write any other query your change adds or changes
   yourself, by `${CLAUDE_PLUGIN_ROOT}/references/query-examples.md`. When
   the change adds or edits a query and the issue's `Database design` names a
   snapshot, send a new `database-designer` a brief opening `Evaluate:` with
   a `Measure:` line for each such query, saying what it returns and who calls
   it, and, when the change alters a table or an index, for every query that
   reads that table, touched or not, with the SQL log of a test run and the
   snapshot. It measures each on the large copy with JIT off, gives the time
   for each caller and checks the rows; put in the better version it writes
   for any query that needs one. Measuring is the designer's, never yours.
2. Send two `masthead-reviewer`s in one message, so they review side by side and
   blind, each with the same brief, as `references/dispatch-brief.md` (**The
   reviewer's brief**) says, and nothing of your account. Each reviews the
   change scenario by scenario, then design, queries and tests, and scores
   each finding from 1 to 10 for what a customer would see or lose. When the
   diff adds or changes a migration, or alters a table or an index, also
   send a new `database-designer` in the same message, its brief opening
   `Review:`, with the issue's key, the diff, the SQL each changed query
   sends and each query that reads an altered table, the measurements from
   step 1's evaluation, and under `Drift:` your reason for each difference
   from the issue's `Database design`. Add the `security-reviewer` when the
   change touches authorization, secrets, untrusted input or privilege, or
   the repo's security conventions call for it, with those conventions as
   its claims. Brief each as `references/dispatch-brief.md` says.
   `/code-review` is not used. Step 8 runs the pre-push check, once.
3. When both reviewers are done, resume the first one with the second one's
   answer, word for word, and tell it to merge. It folds the two lists into
   one: the same file, line and fault becomes one item marked found by
   both. That reviewer does the re-check in step 5. You do not merge, drop
   or re-score anything yourself.
4. Answer every item on the merged list. You never change a score.
   - Found by both: fix it. One you believe is outside the issue goes to
     the foreman (to the user when there is none) with the reason; you never
     reject it yourself.
   - Found by one and scored 8 or more: fix it, or reject it with the file
     and line that prove the code fine.
   - Found by one and scored under 8: drop it. Bring it to no one and file
     nothing.
   - Not sure: settle it with a fix, or with the line that settles it.
   - A finding of the database designer or the security reviewer: fix it,
     or send one you believe wrong to the foreman with its path and your
     line; never reject it yourself.
   Fix each in this change, test first, in two commits of its own: the
   scenario's test, changed so it catches the item and fails, then the fix.
   An item means a scenario's test missed something, so it is fixed by
   changing that test, never by adding a second one. When no test can show
   it (instruction text, a fault only a deployed system shows), fix it in one
   commit and say why in the did-not-prove list. First name in one sentence
   why the code goes wrong, and fix that cause, so the other wrong results it
   causes go too. When only a new approach would fix it, stop and ask before
   rewriting.
5. Resume the same reviewer once with your answer to each item: the fix
   commits, each rejection with its file and line, the line that settled
   each not-sure item, and what you dropped or sent to the foreman. It
   re-checks the fix's new lines and each rejection, upholds a rejection only
   with the path from the entry point to the wrong result, and writes what it
   still upholds to the findings file its brief names. Send the
   `security-reviewer` again over the fix commits when you fixed a security
   finding. There is no second re-check. Fix each item still upheld that you
   now agree with, and put `Finding-fixed: <name> <n>` in the fix commit's
   message (`<name>` is the part of the findings file's name after
   `findings-masthead-reviewer-`). Send each one you still dispute to the foreman (to
   the user when there is none) with the reviewer's path and your line; the
   foreman asks the user and puts the user's answer on the issue as a
   comment, the ruling. Then put `Finding-ruled: <name> <n> <link to that comment>` in a
   commit's message, and make the fix when the ruling says to. `hard-gate.sh`
   refuses the landing push, and in the pull request way the PR, while an
   upheld item has neither line. In the Landfall way no check sees
   `landfall done`, so never hand in while an upheld item has neither line.
6. Log nothing and file nothing. There is no Nit log: an item is fixed,
   rejected, brought to the foreman, or dropped.
7. Add the changelog entry when the repo keeps one, or its label for internal
   work.
8. Commit. In the batch way, then bring your branch up to date with the
   landing branch before you run the check, since its receipt is for the tree
   you push:
   `git fetch origin`, then `git rebase origin/landing`. When origin has no
   `landing` yet, rebase onto `origin/main` instead; your push creates it
   in step 9. When the rebase stops on a conflict, keep both sides' intent,
   finish it, and put each conflict you settled on your did-not-prove list.
   Do this as **Catch up with the landing branch** in
   `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says for your host, and never
   merge it into your branch: a merge names no issue, and the go refuses one
   that was settled or edited by hand.
   Then run the repo's pre-push check on that last commit: the script
   its settings name as `PROJECT_PUSH_CHECK` (`settings.local.json` over
   `settings.json`, as `hooks/project_fact.py` reads them), or its own
   test command when it names none, in one command with nothing sourced. Run
   it one time, after the last fix is in. Do not start it early, with the
   reviewers, to save time: any commit made after it starts makes its
   receipt stale. Do not commit while it runs: the run is then thrown away,
   because its receipt names a commit that is no longer the last one. Read
   the output, not the exit code. When it cannot reach its test stack, do what
   it prints, and stop and report only when that fails too. `hard-gate.sh`
   refuses the push, and in the pull request way the PR, until the check's
   receipt matches the commit;
   it reads the receipt before its slower checks, so a refusal comes back in
   seconds. This run settles each not-sure item that needed a database. One
   it does not cover goes on your did-not-prove list.

In the batch way (`--ships` printed `batch`):

9. Land your commits on the landing branch, `landing`, with no pull request:
   `git push origin HEAD:landing`. Each commit message
   is a short summary that names the issue (`#<issue>`, or its key, such as
   `DEF-12`). A commit that changes a file under `.github/` or `scripts/ci/`
   needs the person's OK first: ask, with the reason for the change, and once
   they say OK in a comment on the issue, add the line
   `CI-change-OK: <link to that comment>` to that commit's message;
   `hard-gate.sh` refuses the push without it. Push as soon as the check
   passes, with no fetch in between: the gate notes the commit the check
   passed on when it sees that push. When the push is refused because
   `landing` moved (another worker landed first), fetch, rebase onto
   `origin/landing` again, run the check again on the new commit, and push
   again (on a work graph, `skills/work-on/work-graph.md` says when the
   earlier tests still stand). Never force-push
   `landing`. Never commit or push to main: main moves forward only from
   `landing`, or from `hotfix` for a hotfix, after one run of the repo's Gate
   passes on the batch, and the foreman does that, not you. When your foreman's prompt says the issue is
   a hotfix, it has its own pile, `hotfix`, and nothing of it lands on
   `landing`: in step 8, rebase onto the branch
   `python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/batch-go.py --hotfix --base`
   prints in place of `origin/landing`, and land with
   `git push origin HEAD:hotfix`, never forced. The foreman starts the
   hotfix's own run once your landing is accepted.
10. Post the change's record on the issue as a comment as soon as your
    commits land, in plain words: the commits you landed, what you did not
    prove, each review item you fixed, rejected or sent to the foreman with
    its score, and each check the repo lacks. In
    Linear: post it with `save_comment`, then move the issue with
    `save_issue` to the status named In Review, when `list_issue_statuses`
    shows the team has one; with none, leave it In Progress. On GitHub:
    `gh issue comment <n> --body "<record>"`, then set the project Status to
    In Review with `set-status.sh`. Never set Done and never close the issue
    yourself: your commit is not proven until a batch passes, so the
    foreman closes it and sets Done once a green batch moves main past your
    commits. With no foreman, you do that yourself, only after the batch
    moved main. A commit message closes nothing. If a red batch names your
    commit, it stays on landing and comes back to you to fix on top.
11. Once the batch has moved main past your commits, clean up what your own
    work created, from the main checkout: bring down the test stack and any
    tunnels as the repo's procedures say, delete the branch's code index
    (`korium-cli delete <branch>`), `git worktree remove` the worktree (never
    forced; report what blocks it), delete the branch locally, and name the
    remote branch for the user to delete when you pushed one. The
    irreversible-action gate refuses a session that deletes a remote branch,
    so the user makes that call.

**Updating main.** Never commit or push directly to main. Build on a branch
and ship it the way `project_fact.py --ships` names, as **Opening a PR**
says. In the pull request way, open a PR, and let main change only by merging
the reviewed PR once its checks are green. In the batch way, land it on
`landing`; main moves forward only from `landing`, when one run of the repo's
Gate passes on the batch.
