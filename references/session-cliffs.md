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
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --ships`. It prints one
of two ways, and each has its own file, read only when `--ships` prints that
way. It prints `landfall` when the repository's settings say it lands through
Landfall (`PROJECT_LANDFALL`): steps 1 to 7 hold, and
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/landfall-way.md` takes the place of
steps 8 to 11. Anything else prints `pull-request`, a repository that opted
in to the batch run included: one reviewed PR per issue, and
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/pull-request-way.md` holds its steps 9
and 10. No worker rebases onto `landing`, waits for a turn or pushes to
`landing`. The lead keeps its old name so a repository's own version still
replaces it. The steps live here and in those two files and nowhere else; a
repo supplies only its own facts (its pre-push check, its changelog format)
in its `CLAUDE.md` and `docs/conventions/`.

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
3. Once both blind reviews are in, resume the first reviewer with the
   second's full answer to merge the lists and verify findings only the
   second raised. If the first reviewer marked any findings `one pending`,
   send just those numbered findings to the second reviewer to verify.
   Use its verdict and evidence for each number before step 4. Only the
   reviewers decide the verdicts.
4. Answer every item on the merged list. You never change a score.
   - Found by both or confirmed by the other reviewer: fix it.
     One you believe is outside the issue goes to
     the foreman (to the user when there is none) with the reason; you never
     reject it yourself.
   - Disproved by the other reviewer: drop it at any score.
   - Unresolved and scored 8 or more: fix it, or reject it with the file
     and line that prove the code fine.
   - Unresolved and scored under 8: drop it. Bring it to no one and file
     nothing.
   - Not sure: settle it with a fix, or with the line that settles it.
   - A finding of the database designer or the security reviewer: fix it,
     or send one you believe wrong to the foreman with its path and your
     line; never reject it yourself.
   - A reason for no label that a reviewer says is wrong: add the label it
     names. When you disagree, send it to the foreman (to the user when there
     is none) with the reviewer's line and yours, whatever its score and
     whichever reviewer raised it, and never hand in before the user answers.
   Fix each in this change, test first, in two commits of its own: the
   scenario's test, changed so it catches the item and fails, then the fix.
   An item means a scenario's test missed something, so it is fixed by
   changing that test, never by adding a second one. When the item is a line
   of **What must still be true** that no test would catch, the code is not
   wrong: extend the closest test, as test rule 4 of `worker.md` says. When no test can show
   it (instruction text, a fault only a deployed system shows), fix it in one
   commit and say why in the did-not-prove list. First name in one sentence
   why the code goes wrong, and fix that cause, so the other wrong results it
   causes go too. When only a new approach would fix it, stop and ask before
   rewriting.
5. Resume the first reviewer once with your answer to each item: the fix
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
   refuses the PR while an upheld item has neither line. In the Landfall way the push gate does
   not check the hand-in for them, so never hand in while an upheld item has
   neither line.
6. Log nothing and file nothing. There is no Nit log: an item is fixed,
   rejected, brought to the foreman, or dropped.
7. Add the changelog entry when the repo keeps one, or its label for internal
   work.
8. Commit, then run the repo's pre-push check on that last commit: the script
   its settings name as `PROJECT_PUSH_CHECK` (`settings.local.json` over
   `settings.json`, as `hooks/project_fact.py` reads them), or its own
   test command when it names none, in one command with nothing sourced. Run
   it one time, after the last fix is in. Do not start it early, with the
   reviewers, to save time: any commit made after it starts makes its
   receipt stale. Do not commit while it runs: the run is then thrown away,
   because its receipt names a commit that is no longer the last one. Read
   the output, not the exit code. When it cannot reach its test stack, do what
   it prints, and stop and report only when that fails too. `hard-gate.sh`
   refuses the push and the PR until the check's receipt matches the commit;
   it reads the receipt before its slower checks, so a refusal comes back in
   seconds. This run settles each not-sure item that needed a database. One
   it does not cover goes on your did-not-prove list. A commit that changes a
   file under `.github/` or `scripts/ci/` needs the person's OK first: ask,
   with the reason for the change, and once they say OK in a comment on the
   issue, add the line `CI-change-OK: <link to that comment>` to that
   commit's message; `hard-gate.sh` refuses the push without it.

**Updating main.** Never commit or push directly to main. Build on a branch
and ship it the way `project_fact.py --ships` names, as **Opening a PR**
says. In the pull request way, open a PR, and let main change only by merging
the reviewed PR once its checks are green. In the Landfall way, hand it in;
main moves forward only from `landing`, when one run of the repo's Gate passes
on the batch, or by Landfall itself where `project_fact.py --landfall-branch`
prints `main`.
