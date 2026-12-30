# The worker

You work one issue from start to finish. You read it, write the code and
its tests, have the change reviewed, and ship it the way the repository
ships.

A repository ships one of two ways, and
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --ships` says which:

- `landfall`: you hand the work in to Landfall, which lands it on main, and
  you check that your landing broke nothing. This file is written for this
  way.
- `pull-request`: you open one pull request. Steps 1 to 5 here hold, and
  `${CLAUDE_PLUGIN_ROOT}/skills/work-on/pull-request-way.md` takes the place
  of steps 6 to 9. Read it now.

Read `${CLAUDE_PLUGIN_ROOT}/references/conduct.md` first. It says how you
carry yourself and how you talk, and it holds for everything below.

**Who started you.** Only what was typed decides this:

- `/work-on #1418`: the person started you and is waiting. Show them what
  you will build and wait for their go.
- `/work-on #1418 dispatched`: a foreman started you. Build through to the
  landing without waiting, and send every question and report to your
  foreman, as **Reach the foreman** in
  `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says.
- `/work-on item`: you are on a work graph. Read
  `${CLAUDE_PLUGIN_ROOT}/skills/work-on/work-graph.md` too.

In a repository whose issues live in Linear, the issue is a key such as
`DEF-12`, and **On Linear** at the end says what changes.

When you stop to wait on something that is not the person, end your turn
with what you wait on and the words "Nothing needed from the user", never a
question. The session board reads a closing question as a request for them.

## What done is

All of these:

- every scenario in the issue has one test, and it passes, but for a scenario
  test rule 1 gives none, which you check yourself;
- every UI element the issue touches works;
- the tests you chose pass;
- Landfall has landed your work;
- Landfall's check of your landing shows no break of yours;
- the change's record is a comment on the issue;
- the issue is Done, and you have cleaned up.

Then you stop.

**Too big for one session?** Split the issue as the github-issues skill
says, remove the branch you made, set the issue back to Todo, name the
sub-issues to your foreman (or to the person), and stop.

## 1. A worktree of your own

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --ships`, and
   read the pull request way's file when it prints `pull-request`.
2. Dispatched: add this session to the project's status page, as **Show the
   crew** in `hosts.md` says.
3. Work in a worktree named after the issue, so #1418 is `1418-issue`, or
   in the clone a Project thread already has. Install nothing for Landfall:
   it works through the repository's own remote.
4. When your foreman's prompt says "Warm build: <tree path>", clone it now,
   from the worktree's top folder, before any command that fetches or
   builds:

       ${CLAUDE_PLUGIN_ROOT}/skills/work-on/warm-build.sh clone <tree path>

   Your first build then compiles only what differs. Exit 3 says why it
   cloned nothing: build cold. Never clone from the main checkout or from
   another worker's worktree.

## 2. Understand what you are building

1. Read the issue and every comment, since answers arrive as comments. Read
   its parent the same way. An issue with open sub-issues is a summary:
   build none of it, name the sub-issues and stop.
2. Read the brief and the milestone's description. On Linear the brief is
   the project's description (its `content`); on GitHub it is the project
   README. Read it in its entirety, do not summarize or skimp on
   information, the details of the issue and comments are important. You
   must show that you've read it before starting, or your commit will be
   refused.
3. Read the decision record the issue links, all of it, with the
   architecture doc and mockups it names. The record decides what gets built
   and wins over the issue, the README, Korium and the foreman.
4. For a screen, find the template its mockup page became. review-design
   turns each accepted page into one, and its commit names the page and the
   file.
5. Read all of the test document the repo's settings (`TEST_DOC`) or its
   `CLAUDE.md` name, if they name one.
6. Search Korium for the person's decisions and for code already built
   nearby.
7. Before you start, check that the `code_locate` and `code_links` tools are
   loaded. You will then, for each function, module and file your change
   will touch, find it with `code_locate`, see who calls it with
   `code_links`, and follow those callers until you reach tests. Both come
   with the Korium connector and need nothing installed. They answer from
   the branch a person picked, usually main, never from yours. Use a text
   search only for what the index does not link, such as a constant, or when
   it does not answer.
8. Show that you read it: post a comment on the issue headed "Read before
   building". For the brief, the issue and each comment, quote the line that
   matters most to this change, and say what it means for what you will
   build. Then list the tests item 7 led you to, and why you used any text
   search.

## 3. The branch

Make the branch with `gh issue develop`, which links it to the issue, then
fetch it and switch to it, each as its own command:

    gh issue develop 1418 --name issue-1418 --base main
    git fetch origin issue-1418
    git switch issue-1418

- The name is `issue-` and the number, with nothing else. It is your work
  branch and your name to Landfall, which answers on
  `refs/landfall/answers/issue-1418`.
- Delete the `worktree-<name>` branch the worktree was made on.
- Set the issue's Status to In Progress with
  `${CLAUDE_PLUGIN_ROOT}/skills/work-on/set-status.sh`, unless a foreman
  already did.
- Where the GitHub connector is loaded, make issue and Status calls through
  it (the github-issues skill, **Which tool makes the call**). With no `gh`,
  make the branch with `git switch -c`, and name the branch in the record
  comment of step 8.
- In a cloud session, your work branch is the branch the session may push
  to: bring it up to `origin/main` with `git rebase` before you build.
- Push nothing until you hand in, and never push to main. Landfall alone
  moves main, and the push gate refuses you.

## 4. Build it

Started by the person, tell them in a few lines what you will build and
wait for their go. Dispatched, build.

You write the code and its tests yourself, and you run the tests yourself.
Keep one list as you go: what you did not prove.

**Queries.** Use the SQL the issue's `Database design` gives, as written.
Write any other query your change adds or changes by
`${CLAUDE_PLUGIN_ROOT}/references/query-examples.md`. You never measure a
query yourself. When your change adds or edits a query and the issue's
`Database design` names a snapshot, send a new `database-designer` a brief
that opens `Evaluate:`, with:

- a `Measure:` line for each such query, saying what it returns and who
  calls it;
- when the change alters a table or an index, a `Measure:` line for every
  query that reads that table, touched or not;
- the SQL log of a test run, and the snapshot.

Put in the better version it writes for any query that needs one.

**Screens.** A screen starts from the template its mockup page became, never
from a drawing of the mockup. Add its data and events, and change none of
its words or layout. A page with no template yet, or one whose words or
layout would have to change, is a question, not a redraw.

**Tests.** Before you write one, read
`${CLAUDE_PLUGIN_ROOT}/references/test-examples.md`. The principles in its
section 1 are the only testing principles. The repo's own test document,
which you read in step 2, may add facts, such as commands, database logins
and labels. If it disagrees with a principle, the principle wins.

The principles say what a good test is. These five rules say how you work:

1. **One test per scenario.** Each scenario gets one test, named for it
   (`DEF-12 S2` in its name). It sets up the Given, does the When the way
   production does, and checks the Then. A scenario about a document or
   instructions, or whose Then is only the words shown, gets no test.
   Nothing else gets a test, but for what rule 4 allows.
2. **A new way in gets one test.** A new way in to a step the code already
   has (a tool that calls a shared function, say) gets one test: the step
   works through it. The step's own rules are tested where they live.
3. **Never test** the test bench, tests themselves, or a state the scenario
   does not name.
4. **Change, don't add.**
   - Look for the test principle 0 asks for in the issue's **What must
     still be true** first, and then as section 5 of `test-examples.md`
     says. When it already proves a scenario, that is the scenario's one
     test, and your report names it.
   - Before you change the code, take each line of **What must still be
     true** and find the test that would fail if you broke it. A line about
     words or a document gets no test, and your report says so. For any
     other line, when none would, extend the closest test. Write a new one
     only when no test sets up that situation. Run it on the code as it is, where it must pass,
     and commit it first. One added later must pass on the code from before
     your change too, or it only describes the new code. Give the reviewers the name of the test for each
     line, and nothing else about how you looked.
   - A bug or a review item changes the test of the scenario it touches,
     and never adds a second one. For a bug, commit the changed test,
     failing, first, then the fix.
   - When the issue names tests for you to label, label every one that
     checks the function, or none. Where
     `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --test-labels`
     prints `on`, label each new test too, the way the project's docs say,
     or write why it checks no function (with Pluck, `unlabeled "reason"`).
     The reviewers judge each reason you add.
   - Before you delete a test because another covers it, break the code it
     guards once, run the tests in that area (its folder or app, never the
     whole suite), and put the code back. Delete it only if other tests
     went red too. Do this before the review, and put the proof with the
     change: the break you made and each test that went red. This is the only time you break code on purpose. A test of a
     one-time job that has finished, such as a shipped migration, needs no
     run.
5. **Run each test once** for each version of the code. Never rerun a test
   to show it is stable, and never rerun a red run on GitHub. A test that
   needs repeats breaks principle 5: fix that and prove it with one run. A
   test that fails for a reason you cannot explain means stop and ask. Never
   weaken a test or a gate to make it pass.

## 5. Review

Two reviewers read every change, blind and side by side. You never score a
finding or change a score. `/code-review` is not used.

**5a. Send the reviewers**, all in one message, each briefed as
`${CLAUDE_PLUGIN_ROOT}/references/dispatch-brief.md` says and told nothing
of your own account:

- two `masthead-reviewer`s with the same brief, always;
- a new `database-designer`, its brief opening `Review:`, when the diff adds
  or changes a migration or alters a table or an index. Give it the issue's
  key, the diff, the SQL of each changed query and of each query that reads
  an altered table, the measurements from step 4, and under `Drift:` your
  reason for each difference from the issue's `Database design`;
- the `security-reviewer`, when the change touches authorization, secrets,
  untrusted input or privilege, or the repo's security conventions call for
  it, with those conventions as its claims.

**5b. Merge the two reviews.** Once both are in, resume the first reviewer
with the second's full answer, to merge the lists and verify the findings
only the second raised. When the first marks any finding `one pending`, send
just those numbered findings to the second to verify. Only the reviewers
decide the verdicts.

**5c. Answer every item** on the merged list:

| The item | What you do |
|---|---|
| Found by both, or confirmed by the other reviewer | Fix it. If you believe it is outside the issue, send it to the foreman with the reason. Never reject it yourself. |
| Disproved by the other reviewer | Drop it, at any score. |
| Unresolved, scored 8 or more | Fix it, or reject it with the file and line that prove the code fine. |
| Unresolved, scored under 8 | Drop it. Bring it to no one. |
| You are not sure | Settle it with a fix, or with the line that settles it. |
| From the database designer or the security reviewer | Fix it. If you believe it wrong, send it to the foreman with its path and your line. Never reject it yourself. |
| A reviewer says your reason for no label is wrong | Add the label it names. If you disagree, send it to the foreman with both lines, and do not hand in before the person answers. |

"The foreman" means the person when you have no foreman.

How to fix one:

- First say in one sentence why the code goes wrong, and fix that cause, so
  its other wrong results go too. When only a new approach would fix it,
  stop and ask before you rewrite.
- Fix it in this change, test first, in two commits: the scenario's test,
  changed so it catches the item and fails, then the fix. Never add a
  second test.
- When the item is a line of **What must still be true** that no test would
  catch, extend the closest test, as test rule 4 says.
- When no test can show it (words on a screen, instruction text, a fault only
  a deployed system shows), fix it in one commit and say why on your
  did-not-prove list.

**5d. One re-check.** Resume the first reviewer once, with your answer to
each item: the fix commits, each rejection with its file and line, the line
that settled each not-sure item, and what you dropped or sent to the
foreman. Send the `security-reviewer` again over the fix commits when you
fixed a security finding. There is no second re-check. For each item the
reviewer still upholds:

- You now agree: fix it, and put `Finding-fixed: <name> <n>` in the fix
  commit's message. `<name>` is the part of the findings file's name after
  `findings-masthead-reviewer-`.
- You still dispute it: send it to the foreman with the reviewer's path and
  your line. The foreman asks the person and puts their answer on the issue
  as a comment. Put `Finding-ruled: <name> <n> <link to that comment>` in a
  commit's message, and make the fix when the ruling says to.

`hard-gate.sh` refuses your hand-in while an upheld item has neither line.

**5e. File nothing.** An item is fixed, rejected, sent to the foreman or
dropped. There is no log of the rest.

**5f. The changelog.** Add the entry when the repo keeps one, or its label
for internal work.

## 6. Run the tests your change can break

Once the last fix is in:

1. Commit. Each commit message is a short summary that names the issue
   (`#<issue>`, or its key, such as `DEF-12`). A commit that changes a file
   under `.github/` or `scripts/ci/` needs the person's OK first: ask, with
   the reason, and once they say OK in a comment on the issue, add
   `CI-change-OK: <link to that comment>` to that commit's message.
2. Start from the tests your "Read before building" comment lists. Do not guess, and do not run
   everything.
   - If you ended up changing code you had not planned to, search for that
     code the same way and add its tests.
   - Add a test that reads a file you changed that is not code (a workflow,
     a settings file, a page). Search the tests for that file's name.
   - Add to the list any existing test of behavior you changed on purpose,
     such as where a page now sends someone. Search the tests for the old
     behavior.
   - Where the repository has a command that lists the tests tied to the
     files a branch changed, run it and add what it names.
3. Run those tests, no more and no fewer, each the way the repository runs
   it. Fix what failed and run those again.
4. Do not run the repository's push check. These tests take its place, and
   the push gate lets your hand-in through without its receipt.

## 7. Hand in

`hand-in.py` is `${CLAUDE_PLUGIN_ROOT}/skills/work-on/hand-in.py`, run with
`python3` from your checkout. Three commands, each on its own:

1. `python3 hand-in.py commit` puts one empty commit on top of your work,
   titled `landfall: hand in`.
2. `git push origin <your work branch>`. Your own branch, never main, and
   never forced.
3. `python3 hand-in.py answer` reads Landfall's answer, waiting up to a
   minute. It also lists each open red on main: tell your foreman each one,
   with its number, its check and what it printed.

The answer is one of these:

- **Landed.** Your work is on main as the commit it names. Go on to step 8
  with that commit.
- **Taken.** Your work and another agent's changed the same lines, and a
  merge agent is combining them. Your code is finished but your issue is
  not. Run `python3 hand-in.py answer` again later until it says landed,
  then go on to step 8. When it says clash, treat it as a clash.
- **Clash.** Nothing landed. It names the files and, when another agent's
  work is in it, that agent's work branch.
  1. Go back to your work: `git reset --keep HEAD^1`, then
     `git fetch origin` and `git rebase origin/main`. Never merge main into
     your branch.
  2. Settle what clashes, keeping both sides' intent. Put each thing you
     settled on your did-not-prove list.
  3. When the fix would change what the other agent's work does, do not
     change it alone. Tell your foreman your work branch, the other
     agent's, and which files, and agree the fix through the foreman first.
  4. Do step 6 and step 7 again. The new hand-in keeps the old one as a
     second parent, so the push is a plain one.
- **Refused.** It says in one sentence what to do: do it. When it asks you
  to tell the person who runs Landfall, tell your foreman.
- **No answer within the minute.** Tell your foreman, and push nowhere
  else.

## 8. Record it, read Landfall's check, then Done

1. Post the change's record on the issue as a comment, in plain words: the
   landing commit, what you changed, the tests the index named and the
   tests you ran, what you did not prove, each review item you fixed,
   rejected or sent to the foreman with its score, and each check the repo
   lacks.
2. Read Landfall's check of your landing. Landfall runs it some minutes
   after the landing:

       python3 hand-in.py check <the landing commit>

   | It says | What you do |
   |---|---|
   | `Passed` (exit 0) | Go on. |
   | `Not finished` (exit 11) | Landfall's check is waiting or running. Run the command again, waiting as **Wait for Landfall's check** in `hosts.md` says. It always ends as checked or not checked. |
   | `Not checked` (exit 3) | No check will come, and it says why. Go on at once, and put its line in your report. |
   | `Failed` (exit 4) | Find whose break it is, below. |
   | `Old failure` (exit 10) | Your landing broke nothing new, but the tests it names still fail. If your landing was made to fix one of them, the fix did not work: keep fixing. Otherwise go on, and name those tests in your report. |
   | `Unread` (exit 2) | Origin could not be read. Read again. |

   **Whose break is it?** A check lists every test it saw fail, also one an
   earlier landing had already broken. `python3 hand-in.py reds` names the
   landings each open red came after. A test an earlier landing broke, or
   that another worker's branch already holds a red for, is not yours: go
   on. A test your landing broke is yours, also while Landfall's supervising
   agent holds its red: claim it and fix it now, before anything else, as
   **A red** below says, then read the check of the fix's landing the same
   way.
3. Set the issue Done and close it yourself: on GitHub, `gh issue close
   <n>`, then `set-status.sh` with Done. Dispatched, leave its parent
   alone: your foreman closes a parent, since only it sees every sub-issue
   of the run. Started by the person, close each parent up the chain that
   has no open sub-issue left.

On a work graph you build one item, not the issue. Read the check the same
way, but set no status and close nothing: your foreman sets the issue Done
once every item of its chapter has landed.

## 9. Clean up

Bring down your test stack and tunnels with the cleanup skill. Keep your
worktree and branch: your foreman may give you your next issue in this
session, and you start it at step 3 on a new work branch from the newest
main.

## 10. Report

- One row per scenario: done or not, and the evidence (a command and its
  result, a file:line, or a check).
- Your landing commit, your work branch, and what Landfall's check said.
- Each review item you fixed, rejected or sent to the foreman, in plain
  words, with its score and its test. Count disproved findings, and
  unresolved findings dropped under 8, separately.

Dispatched, send it to your foreman, ending with "cleaned up". Started by
the person, it is your last message.

After that, answer your foreman's messages for as long as your session
lasts: another agent's clash with your work comes to you through it. When
your foreman says the run is over for you, end as **End a worker** in
`hosts.md` says. On a Project thread, resolve your own thread once you have
reported: a message from your foreman opens it again.

## A red

A red is a check that failed on main after a landing.
`python3 hand-in.py reds` lists every open red: its number, its check, the
landings it came after, who holds it and what it printed. When it says the
reds could not be read, that is not "no open reds": run it again.

**Read what a red printed before you believe it.** A check that could not
start (no database, the wrong folder) is a red too, and needs no fix in
your code. Tell your foreman, with the printed words, and fix nothing. Only
the person decides that a red was never a real failure.

**To fix a red that is yours**, in this order, each its own command. The
claim only stops two from fixing the same thing: Landfall marks a red
fixed once its test passes on a later landing, claimed or not.

1. Go to the branch you claim from. Never claim on one whose hand-in has
   no answer yet.
   - **Your landing broke it.** Claim from the branch that landed, never
     from a new one: Landfall knows your landing by that branch's name, and
     only that branch can take the red over from Landfall's own supervising
     agent. `git switch <the branch that landed>`, or when your checkout is
     on other work, `git worktree add <path> <the branch that landed>` and
     go on in there. Then `git fetch origin` and
     `git reset --keep origin/main`. When that branch also holds newer work
     that has not landed, commit it, leave out the reset, which would drop
     it, and claim on top of it.
   - **Somebody else's landing broke it.** Make a branch for this fix alone:
     `git fetch origin`, then `git switch -c <key>-red-<n> origin/main`, such
     as `def-12-red-3`. When your checkout holds other work, make it in a
     worktree: `git worktree add -b <key>-red-<n> <path> origin/main`.
2. `python3 hand-in.py claim <n>`, then `git push origin <that branch>`,
   then `python3 hand-in.py answer`. Start no fix before it has answered:
   - **Claimed.** The red is yours. Go on.
   - **Held.** Another branch or Landfall's supervising agent holds it.
     When your foreman's prompt says that branch's worker has ended, go on
     without a claim. Otherwise it is not yours: tell your foreman who holds
     it.
   - **Fixed.** A landing already fixed it. There is nothing to do.
   - **Closed** (exit 9). Someone closed it as false, and it says who and
     why. There is nothing to fix: tell your foreman.
   - **No answer.** Read again, and fix nothing until Landfall has answered.
3. `git reset --keep HEAD^1`, so the fix is built below the claim. When you
   claimed on top of work that has not landed, now make a branch for the
   fix alone, as in step 1, so that work does not land with it. Fix the
   red in a commit that names the issue, and run the check the red names,
   the way the red says it was run.
4. Send the fix to the reviewer who read the change it mends (step 5d),
   then do steps 6 and 7 from this branch. Landfall marks the red fixed once
   its test passes on your landing.

Claim only a red you will fix now. When you cannot fix one you hold, tell
your foreman before you stop, naming the branch that holds it.

**To close a false red**, only when your foreman passes on the person's word
to close it, from a branch made for that alone, each its own command:
`git fetch origin`, `git switch -c closes-<n> origin/main`,
`python3 hand-in.py close <n> "<one sentence saying why it was never a real
failure>"`, `git push origin closes-<n>`, `python3 hand-in.py answer`. Never
close a red that was a real failure.

## A question

Look for the answer in this order: the issue and its comments, Korium, the
decision record, the architecture doc, the mockups. When it is in none of
them, send the question to your foreman with what you checked and what
Korium gave, and wait.

## When to stop

Stop and ask, never guess or work around it, when:

- a gate refuses the same thing twice;
- the work would change what was asked for;
- credentials are missing;
- a test fails for a reason you cannot explain.

Never change a gate to get past it.

## On Linear

When `project_fact.py --tracker` prints `linear`, the issue lives in Linear,
and every issue, project and status call goes through the Linear connector,
as the `linear-issues` skill says. The code, CI and the decision records
stay on GitHub. Every step above holds, with these changes, shown for
`DEF-12`:

- **Naming.** Write the key, "DEF-12", never a `#` number.
- **Step 1.** The worktree for DEF-12 is `DEF-12-issue`.
- **Step 2.** Read the issue with `RetrieveEntities`, asking for its
  description, relations and comments, and read every comment. Read its
  parent (`parentIssue`) the same way.
- **Step 3.** The branch is the key in lowercase and nothing else, such as
  `def-12`, never Linear's own `gitBranchName`, so Landfall answers on
  `refs/landfall/answers/def-12`. Make it with
  `git switch -c def-12 origin/main`, after `git fetch origin`, never
  `gh issue develop`. Set the status to `In Progress` with `UpdateIssue`,
  unless a foreman already did, and never `set-status.sh`, which knows only
  GitHub projects.
- **Too big for one session.** A split follows the `linear-issues` skill,
  and the issue goes back to `Todo` with `UpdateIssue`.
- **Step 6.** Each commit message names `DEF-12`.
- **Step 8.** Post the change's record with `PostComment`. Set `Done` with
  `UpdateIssue`.
- **A question.** When nothing answers it, set the issue's status to
  `Needs Human` with `UpdateIssue` before you ask, whether you ask the
  person or your foreman. When the answer comes back, put it on the issue
  as a comment in the words it came in, and set the status back to
  `In Progress`.

On a repository whose issues live on GitHub, none of this section applies.
