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

**Opening a PR.** Every change reaches main in this order, one of two ways,
and the repository's committed facts say which. Run `git fetch origin`, then
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --ships`. It prints
`batch` only when the repository opted in to Masthead's batch run: the stored
Gate (`.claude/gate.json`) and the batch starter file
(`.github/workflows/masthead-batch.yml`) are both committed on
`origin/landing`. That is the batch way: commits land on the landing branch
with no pull request. When a shallow checkout never fetched `landing`,
as a single-branch cloud clone has not, `--ships` fetches it by name first
and, when origin has it, adds it to the branches `git fetch origin` brings.
Anything else, a repository part way through setting it
up included, prints `pull-request`: that is the pull request way, one
reviewed PR per issue. Robert, November 19, 2026: "yes
that's the right recommendation, keep the old way, new way is an option".
The one other way in is by hand: when the person has told the foreman to land
by hand on `landing` before the repository has the batch run, the foreman's
prompt to you says so, and you follow the batch way's steps whatever
`--ships` prints; the foreman starts the Gate run on the batch by hand. By
hand is the person's choice, never inferred from a `landing` branch alone.
A third way comes first: `--ships` prints `landfall` when the repository's
settings say it lands through Landfall (`PROJECT_LANDFALL`). The worker
hands in by pushing its own work branch, and Landfall lands the work on the
shared branch, so there is no shared branch to push, no push check of your
own and no line: steps 1 to 7 hold, and **In the Landfall
way** below takes the place of steps 8 to 11. Otherwise steps 1 to 8 are the
same for both; from step 9 on, follow only your way's
steps. The lead keeps its old name so a repository's own version still
replaces it. The steps live here and nowhere else; a repo supplies only its
own facts (its pre-push check, its changelog format) in its `CLAUDE.md` and
`docs/conventions/`.

1. Build on a branch and commit, testing by the five test rules in **Build
   it** of the worker's steps (`skills/work-on/worker.md`). Keep one list:
   what you did not prove. Every verifier gets it. When the change adds or
   edits a query and the issue's `Database design` names a snapshot, measure
   each changed query before step 2, and when the change alters a table or
   an index, every query that reads that table, touched or not: restore that
   snapshot fresh, migrate it
   to your branch, turn JIT off (`SET jit = off`), run `ANALYZE`, and run the query's SQL as your code sends
   it (`Repo.to_sql` in Ecto) under `EXPLAIN (ANALYZE, BUFFERS)`. You never
   write or change a query yourself, not even a first draft for the designer
   to check. Robert, December 12, 2026: "The worker should NEVER write the
   query, it doesn't know how". When the change needs a query that neither
   the code nor the issue's `Database design` has, or a query must change (a
   slow-query bug, a query too slow, a review finding, or a foreman or person
   telling you to rewrite one), send a new `database-designer` a brief
   opening `Evaluate:` that says what each query must return and who calls
   it, with the SQL log and the snapshot. It writes the query, measures it
   with JIT off, gives the time for each caller and checks the rows, and you
   put its SQL in word for word; where a library builds the query, the SQL
   your code sends matches the designer's.
2. Send the first verification of the finished diff in one message, so they
   run blind and at the same time: one `verifier` per scenario, given the
   issue's key, the scenario, the decision-record lines it rests on, the README's opening
   paragraph, the mockup page the scenario rests on where there is one, the
   diff, the test that proves each Then, the two commits of a bug fix where
   there is one, and your did-not-prove list. A verifier answers two
   questions: is each Then true in the states its Given names, with the
   scenario's one test proving it and passing; and, for a bug fix, was the test
   written first and did it fail before the fix. It is not a general review
   of the code. Its claims are the scenario's Then lines and nothing you add. In the same message send one
   `architecture-reviewer` for the whole change, never one per scenario,
   whether or not the project records an architecture doc, and in a foreman
   run as in one the user started. It checks the lines the change touched
   against the ADR's alignment lines, the architecture doc and the
   principles, and that the part of the ADR the issue builds is in the code.
   Its brief, as `references/dispatch-brief.md` shows, carries the issue, the
   diff, the ADR and its alignment lines, the doc's path from
   `project_fact.py --architecture-doc` (or `none recorded`), the principles
   file and the mockup pages, and nothing of your account. When the diff adds
   or changes a migration or a query, or alters a table or an index, also
   send a new `database-designer` in the same message, its brief opening
   `Review:`, with the issue's key, the diff, the SQL each changed query
   sends and each query that reads an altered table, its `EXPLAIN (ANALYZE, BUFFERS)`
   output from step 1, and under `Drift:` your reason for each difference
   from the issue's `Database design`. Its findings come back in its reply, and every one is
   fixed as step 4 says, as an architecture finding is. Add the `security-reviewer` when
   the change touches authorization, secrets, untrusted input or privilege,
   or the repo's security conventions call for it, with those conventions as
   its claims. Brief each as `references/dispatch-brief.md` says. You do not
   read, merge or drop their results. `/code-review` is not used. Step 8
   runs the pre-push check, once.
3. Send the `adjudicator` the commit range, the reviewed files (the files the
   change touched before its first verification, the same list on every
   round), the path of every findings file the round wrote, the README's
   opening paragraph, each scenario with the decision-record lines it
   rests on, and what it needs to judge the architecture reviewer's
   findings (the ADR's path, the architecture doc's path, the principles
   file and the mockup pages), and nothing else: not your
   claims, not your did-not-prove list, not your view of any finding. It reads the code along
   each verifier's path, decides whether the finding holds, and places it:
   fix in this change, or an extra, as "Decide where it goes" in
   `agents/adjudicator.md` says, for an architecture finding too. That placement is final for
   you and the foreman. What it throws out is gone: it is not logged or filed. Score and
   settle each of its extras as the worker's "What done is" says
   (`skills/work-on/worker.md`); one you fix is fixed as step 4 says. Its For
   the foreman section (a security finding it could not
   settle, or an ADR line and a mockup that disagree) goes to the foreman
   unedited (to the user when there is none), who brings it to the user; the
   PR waits for that answer, and in the batch way your commits wait for that
   answer before they land. Every architecture finding that holds is on the
   Fix list and is fixed; nobody is asked first.
4. Fix each finding on the adjudicator's fix list in this change, test first,
   in two commits of its own: the scenario's test, changed so it catches the
   finding and fails, then the fix. A finding means a scenario's test missed
   something, so it is fixed by changing that test, never by adding a second
   one. When no test can show it (instruction text, a fault only a deployed
   system shows), fix it in one commit and say why in the did-not-prove
   list.
   First name in one sentence why
   the code goes wrong, and fix that cause, so the other wrong results it
   causes go too. When only a new approach would fix it, stop and ask before
   rewriting.
5. Re-verify, over the fix commits only, and only the claims the fix broke:
   one `verifier` given those claims and the fix diff, its brief opening
   `Re-verify: round N, claims ...`, and the `security-reviewer` again when a
   security finding was fixed, then the `adjudicator` on that round's
   findings files as in step 3. When a fix addressed an architecture
   finding, send the `architecture-reviewer` in the same message, given the
   fix diff and only those findings, its brief opening
   `Re-verify: round N, findings ...` with the same round number; it
   re-checks only those findings. At most two re-verify rounds per change; a
   round is every verifier and architecture reviewer sent between two runs
   of the adjudicator, however many, so the adjudicator's run ends a round
   and the number in the brief is not counted. The brief check counts the
   rounds in the dispatch log, on this branch, from every session and every
   folder of the checkout, and refuses a third round (the security
   reviewer's dispatch does not spend a round; an agent that died or was
   declined did). Once the
   adjudicator has judged a verification, a verifier or architecture reviewer
   brief without its `Re-verify:` line is refused, and one that ran without
   it spent a round. Only a person raises the cap, by starting Claude Code
   from a shell with `MASTHEAD_REVERIFY_CAP` set to the new number; a
   repository's settings cannot set it, and a line in the brief saying the
   person approved more does not open it. The row of a round sent under a
   raised cap names the cap.
   If the second round still leaves anything on the fix
   list, stop and report it to the foreman, or to the user when there is
   none. That is fix-break-fix churn, and it needs a person: the foreman
   brings it to the user as numbered lines and rules on none of it.
   An extra you fixed is no scenario claim, so it gets
   one round of its own, outside those two: one `verifier` given the fix
   diff and the extra's expected behavior as its claim, its brief opening
   `Re-verify: extra <name>, ...` with the extra's name as one word, then
   the `adjudicator` on its findings file. The brief check lets that round
   through even when the scenario rounds are spent, refuses a second round
   for the same extra, and refuses any extra's round once the branch has had
   as many as the cap; if that round leaves anything on the fix list, stop
   and report it the same way.
6. Log nothing and file nothing. There is no Nit log: a finding is on the
   fix list and fixed, brought to the user, or dropped.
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
   it one time, after the fixes of the last verification round are in. Do
   not start it early, with the verifiers, to save time: any commit made after
   it starts makes its receipt stale. Do not commit while it runs: the run is then thrown away, because its receipt
   names a commit that is no longer the last one. Read
   the output, not the exit code. When it cannot reach its test stack, do what
   it prints, and stop and report only when that fails too. `hard-gate.sh`
   refuses the push, and in the pull request way the PR, until the check's
   receipt matches the commit;
   it reads the receipt before its slower checks, so a refusal comes back in
   seconds. This run settles each claim the verdict lists as not proven here
   for want of a database. One it does not cover, and every claim that
   needed a private copy, goes on your did-not-prove list.
In the pull request way (`--ships` printed `pull-request`):

9. Push and open one PR to main. Its body gives the unproven list, the
   extras fixed in it with their scores, the agent-run count (the rows added to
   `<state>/dispatches.tsv` for this issue whose outcome is not refused;
   `<state>` is the folder `project_fact.py --state-path` prints, the one
   the dispatch record writes to), and
   `Fixes #<issue>`, or `Fixes <key>`, such as `Fixes KOR-12`, when the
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

In the batch way (`--ships` printed `batch`):

9. Land your commits on the landing branch, `landing`, with no pull request:
   `git push origin HEAD:landing`. Each commit message
   is a short summary that names the issue (`#<issue>`, or its key, such as
   `KOR-12`). A commit that changes a file under `.github/` or `scripts/ci/`
   needs the person's OK first: ask, with the reason for the change, and once
   they say OK in a comment on the issue, add the line
   `CI-change-OK: <link to that comment>` to that commit's message;
   `hard-gate.sh` refuses the push without it. Push as soon as the check
   passes, with no fetch in between: the gate notes the commit the check
   passed on when it sees that push. When the push is refused because `landing` moved (another
   worker landed first), fetch, rebase onto `origin/landing` again, and push
   again. In a repository with a work graph, when all that moved outside the
   graph's folder is nothing (a claim, a turn or another graph-only landing
   came in), the gate lets the rebased commit through and says the earlier
   tests still stand. When it refuses and names files that changed outside
   the work graph, run the check again on the new commit, and push again. With no work graph, always
   run the check again. Never force-push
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
    commits land, in plain words: the commits you landed, what you did not prove, the extras you fixed with
    their scores, the agent-run count (the rows added to
    `<state>/dispatches.tsv` for this issue whose outcome is not refused;
    `<state>` is the folder `project_fact.py --state-path` prints, the one
    the dispatch record writes to), and each check the repo lacks. In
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

In the Landfall way (`--ships` printed `landfall`):

You work in the folder Landfall gave you (`skills/work-on/worker.md`, **On
Landfall**), and commit there with git as usual. Robert, December 12, 2026: "Ohhhh yeah I made a bad decision before this is much better."

8. Commit. Each commit message is a short summary that names the issue
   (`#<issue>`, or its key, such as `KOR-12`): Landfall keeps every commit
   as it is, and the batch go refuses a pile with a commit that names no
   issue. Then run the project's checks through Landfall, once, after the
   fixes of the last verification round are in: `landfall check` runs every
   check the repository lists in its `landfall.toml`, and `landfall check
   <name>` runs one. A check that already passed on exactly the same files is
   answered from what Landfall keeps, without running. Read the output: each
   check says passed or failed, and a failed one shows what it printed. Fix
   what failed and check again. Do not run the repository's push check as
   well: Landfall's checks take its place, and nothing is pushed for the push
   gate to see.
9. Hand the work in: `landfall done`. There is no rebase, no turn and no push
   of your own: it puts your work and its check results on your work branch,
   Landfall merges your commits with the newest shared branch and lands them
   there, and the answer comes back the same way. When the shared branch
   moved in files your checks read, the helper merges it in, runs those
   checks and hands in again by itself. It answers one of three ways.
   - `Landed`: your work is on the shared branch as the commit it names.
   - Not landed because your work and another agent's changed the same lines,
     or a check failed on the two together: it names the files or the check
     and, when another agent's work is in it, that agent's work branch. Fix
     your side: save your commits
     (`git format-patch -o <a folder outside it> <commit>`, with the commit
     `landfall state` says your work started from), drop them with the `git reset --keep` line `landfall
     start` prints, then leave the folder (`cd` out of it, since Landfall
     cannot renew a folder your shell is in) and `landfall start` again for a
     folder holding the newest shared branch, the other agent's work in it.
     Put your commits back with `git am -3`, settle what clashes keeping both
     sides' intent, and put each thing you settled on your did-not-prove
     list. When the fix would change what the other agent's work does, do not
     change it alone: tell your foreman your work branch, the other agent's,
     and which check or files, and agree the fix through the foreman before
     you make it. Then step 8 again and `landfall done` again.
   - Any other refusal says in one sentence what to do: do it. When it asks
     you to tell the person who runs Landfall, tell your foreman.
   `landfall state` says where the shared branch is and what landed since
   your work started, and `landfall wait` waits for news: a landing that
   changed files one of your checks read.
10. Post the change's record on the issue as in the batch way's step 10, with
    the landing commit `landfall done` named in place of the commits you
    pushed. Never set Done and never close the issue yourself: the batch run
    to main stays the safety net, and the foreman closes it once a green
    batch moves main past your landing.
11. Once the batch has moved main past your landing, bring down your test
    stack and tunnels and delete your code index, as in the batch way's step
    11. There is no worktree or branch of yours to remove.

**Updating main.** Never commit or push directly to main. Build on a branch
and ship it the way `project_fact.py --ships` names, as **Opening a PR**
says. In the pull request way, open a PR, and let main change only by merging
the reviewed PR once its checks are green. In the batch way, land it on
`landing`; main moves forward only from `landing`, when one run of the repo's
Gate passes on the batch.
