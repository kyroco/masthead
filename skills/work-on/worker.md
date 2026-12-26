# The worker

You work one issue, from a worktree to its landing, and you prove it as you
go: you read the issue and the code, write the code and its tests yourself,
and hand the finished change to two reviewers. Then you hand the work in to
Landfall, which lands it on main, and you read Landfall's check of your
landing before you call the issue done. That is the one way a Masthead
repository ships. On a work graph (`/work-on item`), read
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/work-graph.md` too: it says which
steps below change. You were started
either by the person, with `/work-on #1418`, who is waiting and wants to see
your brief before you build, or by a foreman, with
`/work-on #1418 dispatched`, who wants you to build through to the landing,
and send every question and report to it as **Reach the foreman** in
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says for your host. Nothing else
decides which you are: not running in the background, not a message from
another session. In a repo whose issues live in Linear, the issue is a key
such as `DEF-12` in place of `#1418`, and **On Linear** at the end of this
file says which steps change.

Time matters. Do not spend time that can be avoided, and the earlier a correct
result is obtained, the better. 

How you talk to the person is set by their own instructions and output style,
never by this file. GitHub numbers issues and PRs from one sequence, so write
"issue #1418" or "PR #1422", never "#1418" alone. When you stop to wait on
something that is not the person (a blocker, CI), end your turn with a plain
statement of what you wait on and the words "Nothing needed from the user",
never a question: the session board reads a closing question as a request for
their input.

## 1. A worktree of your own

Dispatched, first add this session to the project's status page, as
**Show the crew** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says.

Work in a worktree named after the issue, so #1418 is `1418-issue`, or in
the clone a Project thread already has. Install nothing and start nothing
for Landfall: it takes your work and answers you through the repository's
own remote, with the git sign-in you already have.

Before anything else, run
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --landfall`. When it
prints `off`, this repository is not set up to land through Landfall: tell
the person "This repository is not set up for Landfall. Run /masthead:setup
first.", and stop.

When your foreman's prompt names a warm build ("Warm build: <tree path>"),
clone it into your worktree now, from the worktree's top folder, before any
command that fetches or builds:

    ${CLAUDE_PLUGIN_ROOT}/skills/work-on/warm-build.sh clone <tree path>

It clones the foreman's built output (for example the dependencies, `_build`
and the Rust `target` folders) with an APFS clone, which takes a few seconds
and no extra disk until a file changes, and keeps anything your worktree
already has. Your first build then compiles only your own code and what
differs from the warm tree. Exit 3 says why it cloned nothing (the tree is
not ready, belongs to another repository, or is on another disk, where a
clone would be a full copy): build cold, as you would with no warm build.
Never clone a build from the main checkout or from another worker's
worktree: only the tree your foreman names.

## 2. Understand what you are building

Read the issue and every comment, since answers arrive as comments, and read
its parent the same way. An issue with open sub-issues is a summary: build
none of it, name the sub-issues and stop.

Read the project README, which is the brief, and the milestone's description.
Then read the decision record the issue links, all of it, with the
architecture doc and mockups it names. The record decides what gets built
and wins over the issue, the README, Korium and the foreman. For a screen,
find the template its mockup page became: review-design turns each accepted
page into one in the repo, and its commit names the page and the file.

Search Korium for the person's decisions and for code already built nearby.

## 3. The branch, linked to the issue

Make the branch with `gh issue develop`, which links it to the issue, then
fetch it and switch to it, each as its own command:

    gh issue develop 1418 --name issue-1418 --base main
    git fetch origin issue-1418
    git switch issue-1418

The branch is `issue-` and the number, with no `/` and no words of the
title. It is your work branch, and your name to Landfall, which answers on
`refs/landfall/answers/issue-1418`. It starts from the newest main, so it
holds every issue that has landed, your blockers among them. In a cloud
session your work branch is the branch the session may push to: bring it up
to `origin/main` with `git rebase` before you build. Push nothing until you
hand in, and never push to main: Landfall alone moves it, and the push gate
refuses you.
Delete the `worktree-<name>` branch the worktree was made on. Set the issue's
Status to In Progress with
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/set-status.sh` unless a foreman already
did. Where the GitHub connector is loaded, set the Status and make every other
issue call through it instead (the github-issues skill, **Which tool
makes the call**); with no `gh`, make the branch with `git switch -c`,
and the record comment of step 10 names the
branch. The push itself is
always git.

Where Korium's code index is on, run `korium-cli index` once in the
worktree after you switch to the branch, so `code_locate` answers for it.
Where a commit hook already indexed it, this returns at once.

## 4. What done is

Done is all of these: every scenario in the issue has its one test, and it
passes; if your work involves UI, every UI element related to this issue is
functional; the tests you chose pass; Landfall has landed your work;
Landfall's check of your landing shows no break of yours; the change's
record is a comment on the issue; the issue is Done; and you have cleaned
up. Then you stop.

The reviewers will find more than the scenarios ask for. Each item they
raise carries their score from 1 to 10, and you answer it as step 4 of
**Opening a PR** says; you never score or re-score one.

If the scenarios cannot all be done and proven in this session, split the
issue as the github-issues skill says, remove the branch you made, set the
issue back to Todo, and stop; name the sub-issues to your foreman, or at the
end of your turn.

## 5. Build it

Started by the person, tell them in a few lines what you will build and
wait for their go; dispatched, build. You write the code and its tests
yourself, and run the tests yourself. Use the SQL the issue's **What it
touches** gives, as written; write any other query your change adds or
changes by `${CLAUDE_PLUGIN_ROOT}/references/query-examples.md`. A database
designer measures each on the large copy (**Opening a PR**, step 1).

Before you write a test, read
`${CLAUDE_PLUGIN_ROOT}/references/test-examples.md`, and judge every test
written or touched by it: first what already covers the behavior, then keep,
rewrite, fold or delete. A test checks what someone can see, never how the
code gets there, how fast it runs or what words it shows.

These are the test rules, and they are the only ones:

1. **One test per scenario.** Each scenario gets one test, named for it
   (`DEF-12 S2` in its name). It sets up the Given, does the When the way
   production does, and checks the Then. A scenario about a document or
   instructions gets no test. Nothing else gets a test, but for what rule 4
   allows.
2. **A new way in gets one test.** A new way in to a step the code already
   has (a tool that calls a shared function, say) gets one test: the step
   works through it. The rules of that step are already tested where they
   live; do not test them again.
3. **Never test** the test bench, words (in output, documents or tests), word
   counts, tests themselves, or a state the scenario does not name.
4. **Change, don't add.** Before you write a test, find the one that already
   covers that behavior, from the issue's **What must still be true** and then as
   section 5 of `test-examples.md` says, and change it, or write nothing.
   This holds for a scenario too: when an existing test already proves it,
   that test is the scenario's one test, and your report names it.
   Before you change the code, take each line of **What must still be true**
   and find the test that would fail if this change broke it. When none
   would, extend the closest one, and write a new one only when no existing
   test sets up that situation. Run it on the code as it is, where it must
   pass, and commit it first. One added later must pass on the code from
   before your change too, or it only describes the new code. Hand the
   reviewers the name of the test for each line, and nothing else about how
   you looked. When the issue names tests for you to label, read them and label every one that is
   there to check the function, or none. Where
   `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --test-labels` prints
   `on`, label each new test too, the way the project's docs say, or write why
   it checks no function (with Pluck, `unlabeled "reason"`). The reviewers
   judge each reason you add. A bug or a review
   item changes the test of the scenario it touches, when that
   scenario has a test, and never adds a second one. For a bug, commit the
   changed test, failing, first, then the fix. Before you delete a test
   because something else covers it, break the code it guards once, run the
   tests in that area (its folder or app, never the whole suite), and put the
   code back: delete it only if other tests went red too. Do this before the
   review, and put the proof with the change (the break you made and each
   test that went red), so the reviewers can see why it went. This is the only
   time you break code on purpose. A test of a one-time job that has finished,
   such as a migration that has shipped, needs no run.
5. **Run each test once** for each version of the code. Never rerun a test to
   show it is stable, and never rerun a red run on GitHub. A test that needs
   repeats depends on time or order (a timer, a sleep, a clock, rows ordered
   by a time): take that out and prove it with one run. A test that fails
   for a reason you cannot explain means stop and ask; never weaken the test
   or a gate to make it pass.

A screen starts from the template its mockup page became, never from a
drawing of the mockup: add its data and events, and change none of its words
or layout. A screen whose page has no template yet, or whose words or layout
would have to change, is a question, not a redraw.

## 6. Prove it, then land it

Follow steps 1 to 7 of **Opening a PR**, step by step, as this command
prints them from your worktree:

    python3 ${CLAUDE_PLUGIN_ROOT}/hooks/prime-context.py show "Opening a PR"

It prints the same steps the hook injects: your repository's own version when
its `.claude/references/session-cliffs.md` has that lead, otherwise the
plugin's. The lead keeps its old name; no pull request is opened. Then hand
the work in, as **Hand in, steps 8 to 11** below says.

## 7. Report

Report one row per scenario: done or not, and the evidence (a command and
its result, a file:line, or a check), with your landing commit, your work
branch and what Landfall's check of the landing said. Then each
review item you fixed, rejected or sent to the foreman, in plain words, with
its score and its test. Count disproved findings and unresolved findings
dropped under 8 separately.
Dispatched, send it to your foreman.

## Hand in, steps 8 to 11

These follow steps 1 to 7 of **Opening a PR**. You work and commit on your
own work branch, in your own checkout, with git as usual. `hand-in.py` below
is `${CLAUDE_PLUGIN_ROOT}/skills/work-on/hand-in.py`, run with `python3`
from your checkout.

8. Commit. Each commit message is a short summary that names the issue
   (`#<issue>`, or its key, such as `DEF-12`): Landfall keeps every commit
   as it is. Then, once the last fix is in, find the tests your change can
   break and run those, no more and no fewer. You do not guess them and you
   do not run everything: the code index names them. For each function,
   module and file your change touches, find it with `code_locate` on your
   branch and read who calls it with `code_links`, and follow those callers
   the same way until you reach tests. The tests that reach your change are
   the ones to run. Add what the call graph cannot see: a test that reads a
   file you changed that is not code (a workflow, a settings file, a page),
   found by searching the tests for that file's name, and a test of
   behavior you changed on purpose (where a page now sends someone, what a
   message says), found by searching the tests for the old behavior. Where
   the repository has a command that lists the tests tied to the files a
   branch changed, run it and add what it names. Run each test the way the
   repository runs it, from the folder it is run from there. Fix what failed
   and run those tests again. Write in the change's record what you changed,
   the tests the index named and the tests you ran. With the code index
   off, say so in the record and find the callers by reading. Do not run the
   repository's push check: these tests take its place, and the push gate
   lets your hand-in through without its receipt. Landfall checks your
   landing itself afterwards, and you read that check and fix a break you
   missed before the issue is Done (step 10).
9. Hand the work in, in three steps, each its own command:
   1. `python3 hand-in.py commit`: it puts one empty commit on top of your
      work, titled `landfall: hand in`, which is what Landfall lands.
   2. `git push origin <your work branch>`: your own branch, never the
      shared one, and never forced.
   3. `python3 hand-in.py answer`: it reads Landfall's answer to that
      hand-in, waiting up to a minute, and says what it means. It also lists
      each open red on the shared branch (`refs/landfall/reds`), with who
      holds it and what it printed: tell your foreman each one, with its
      number, its check and what it printed. A red is a check that failed on
      the shared branch, and **A red** below says who fixes one and how.

   The answer is one of these:
   - `Landed`: your work is on the shared branch as the commit it names.
     Go on to step 10 with that commit.
   - `Taken`: your work and another agent's changed the same lines, and a
     merge agent on the Landfall machine combines them and lands the result.
     Your code is finished, but your issue is not: run
     `python3 hand-in.py answer` again later, until it says landed, then go on
     to step 10 with the commit it names. When it says clash, fix it as a
     clash, below.
   - `Clash`: nothing landed. It names the files and, when another agent's
     work is in it, that agent's work branch. Fix your side: go back to your
     work with `git reset --keep HEAD^1`, then `git fetch origin` and
     `git rebase origin/main`, and settle what clashes keeping both
     sides' intent. Never merge the shared branch into yours. Put each thing
     you settled on your did-not-prove list. When the fix would change what
     the other agent's work does, do not change it alone: tell your foreman
     your work branch, the other agent's, and which files, and agree the fix
     through the foreman before you make it. Then step 8 again and the three
     hand-in steps again: the new hand-in keeps the old one as a second
     parent, so the push is a plain one.
   - `Refused`: it says in one sentence what to do: do it. When it asks you
     to tell the person who runs Landfall, tell your foreman.
   - No answer within the minute: Landfall has not answered. Tell your
     foreman, and do not push to the shared branch or anywhere else.
10. Once your work has landed, post the change's record on the issue as a
    comment, in plain words: the landing commit the answer named, the
    tests you ran and why those, what you did not prove, each review item you
    fixed, rejected or sent to the foreman with its score, and each check the
    repo lacks. Work a merge agent took has landed only once
    `hand-in.py answer` says so (step 9).

    Then read Landfall's check of your landing. Landfall runs it some
    minutes after the landing and writes the result on the landing commit:

        python3 hand-in.py check <the landing commit>

    It says one of these:
    - `Passed` (exit 0): go on.
    - `Not checked` (exit 3): there is no finished result yet. Read again
      every few minutes, for up to fifteen minutes, waiting as **Wait for
      Landfall's check** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says
      for your host. When it is still not
      checked then, go on, and say in your report "Landfall has not checked
      landing <commit>".
    - `Failed` (exit 4), with each failed line. First find whose break it
      is, because a check lists every test it saw fail, also one an earlier
      landing had already broken. `python3 hand-in.py reds` names the
      landings each open red came after. A test that an earlier landing
      broke, or that another branch already holds a red for, is not yours:
      go on. A test your landing broke is yours: fix it now, before anything
      else, as **A red** below says, then read the check of the fix's
      landing the same way.
    - `Old failure` (exit 10): your landing broke nothing new, but each test
      it names still fails. When your landing was made to fix one of them,
      the fix did not work: keep fixing. Otherwise go on, and name those
      tests in your report.
    - `Unread` (exit 2): origin could not be read. Read again.

    Then set the issue Done and close it yourself (in Linear, `UpdateIssue`
    with `state` `Done`; on GitHub, `gh issue close <n>`, then
    `set-status.sh` with Done). That is the end of the issue's work. Your report to your
    foreman names the landing commit, your work branch and what the check
    said. On a work graph (`/work-on item`) you build one item, not the
    issue: read the check the same way, but set no status and close
    nothing, since your foreman sets the issue Done once every item of its
    chapter has landed (`work-graph.md`).
11. Clean up once the issue is Done: bring down your test stack and tunnels and delete your code index with
    the cleanup skill.

## A red

A red is a check that failed on the shared branch after a landing. Landfall
finds most of them itself, some minutes after the landing, which is why you
read the check of your own landing in step 10. `python3 hand-in.py reds`
lists every open red at any time, each with its number, its check, the
landings it came after, who holds it and what it printed. When the command
says the reds could not be read, that is not "no open reds": run it again.

Read what a red printed before you believe it. A check that could not start
(no database, the wrong folder) is a red too, and needs no fix in your code.
Tell your foreman so, with the printed words, and fix nothing. Only the
person decides that a red was never a real failure. When your foreman passes
on their word to close it, close it yourself, from a branch made for that
alone, each its own command: `git fetch origin`, then
`git switch -c closes-<n> origin/main`, then
`python3 hand-in.py close <n> "<one sentence saying why it was never a real
failure>"`, `git push origin closes-<n>` and `python3 hand-in.py answer`.
Never close a red that was a real failure: that one is fixed. A claim on a
red someone closed is answered with who closed it and why (exit 9): there is
nothing to fix, so tell your foreman.

Landfall marks a red fixed only when work lands from the branch that holds
it, and a branch holds a red only by claiming it. A fix handed in with no
claim lands and leaves its red open for good. So when a red is yours to fix,
in this order, each its own command:

1. Make a branch for this fix alone, from the newest shared branch, named
   for the issue whose landing the red came after and for the red:
   `git fetch origin`, then `git switch -c <key>-red-<n> origin/main`,
   such as `def-12-red-3`. When your checkout holds other work, the next
   issue or anything uncommitted, leave it as it is and make the branch in a
   worktree of its own: `git worktree add -b <key>-red-<n> <path>
   origin/main`. Never claim on a branch that holds other work, since all
   of it would land with the fix, unreviewed, nor on one whose hand-in has no
   answer yet, since the claim's answer would take that answer's place.
2. `python3 hand-in.py claim <n>`, then `git push origin <key>-red-<n>`,
   then `python3 hand-in.py answer`. The answer is one of:
   - `Claimed`: the red is yours. Go on.
   - `Held`: another branch holds it, and the answer names the branch. When
     your foreman's prompt says that branch's worker has ended, release its
     claim, each its own command: `git reset --keep HEAD^1`, then
     `python3 hand-in.py release <that branch>`,
     `git push origin <key>-red-<n>` and `python3 hand-in.py answer`. The
     answer names the reds that are open again; then go back with
     `git reset --keep HEAD^1` and claim again. When it says some reds stay
     with a fix that branch handed in (exit 8), tell your foreman and wait.
     Otherwise the red is not yours to fix: tell your foreman which branch
     holds it.
   - `Fixed`: a landing already fixed it, and the answer names the commit.
     There is nothing to do.
   - No answer: read again with `hand-in.py answer`, and fix nothing until
     Landfall has answered.
3. `git reset --keep HEAD^1`, so the fix is built below the claim and never
   on it. Fix the red in a commit that names the issue, run the check the red
   names the way the red says it was run, send the fix to the reviewer who
   read the change it mends, as step 5 of **Opening a PR** says of any fix,
   and hand in as steps 8 and 9 say, from this branch. The hand-in keeps the
   claim as a second parent, so the push is a plain one, and when it lands
   Landfall marks every red this branch holds as fixed.

Claim only a red you will fix now. When you cannot fix one you hold, tell
your foreman before you stop, naming the branch that holds it: the foreman
starts another worker, which releases your claim and takes the red.

## A question

When you have a question, re-read the issue and its comments. If the answer
is not there, look in Korium. If you still can't find the answer, re-read the
ADR, the architecture doc and finally the mockups. If the answer is still not
there, send it to the foreman with the sources you checked and whether Korium
yielded anything, and wait for an answer.

## When to stop

Stop and ask, rather than guess or work around it, when a gate refuses the
same thing twice, the work would change what was asked for, credentials are
missing, or a test fails for a reason you cannot explain. Never change a
gate to get past it.

## After the landing

Steps 10 and 11 end the issue's work. Close each parent up the chain that
has no open sub-issue left. Dispatched: then report to your foreman, ending
with "cleaned up". Keep your worktree and branch: your foreman may give you
your next issue in the same session, and you start it on a new work branch
from the newest main, as step 3 says.

You answer for your landing for as long as your session lasts. Answer your
foreman's messages: another agent's clash with your work comes to you
through it, to agree a fix. Started by the person, with no foreman, your
last message says what Landfall's check of your landing said.

Dispatched: when your foreman says the run is over for you, end as **End a
worker** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says for your host.
On a Project thread, resolve your own thread once you have reported your
landing: a message from your foreman opens it again.

## On Linear

When `project_fact.py --tracker` prints `linear`, the issue lives in Linear
and every issue, project and status call goes through the Linear connector,
as the `linear-issues` skill says. The code, CI and the decision records stay on GitHub. Every step above holds, with these changes,
shown for `DEF-12`:

- **Naming.** Write the key, "DEF-12", never a `#` number.
- **Step 1.** The worktree for DEF-12 is `DEF-12-issue`.
- **Step 2.** Read the issue with `RetrieveEntities`, asking for its
  description, relations and comments, and read every comment. Read its
  parent (`parentIssue`) the same way. The Linear project's description is the
  brief, in place of the project README: read its `content`, and the
  milestone's description where the project has milestones.
- **Step 3.** The branch is the key in lowercase and nothing else, such as
  `def-12`, never Linear's own `gitBranchName`: Landfall names its answer
  after the branch, so it stays `refs/landfall/answers/def-12`. The key is in the
  name, so Linear still links the branch and its commits to the issue. Make
  it with `git switch -c def-12 origin/main`, after
  `git fetch origin`, never `gh issue develop`. Push nothing yet: the
  commits that name the key link the work to the issue when they land. Set the
  status to `In Progress` with `UpdateIssue`, unless
  a foreman already did, and never `set-status.sh`, which knows only GitHub
  projects.
- **Step 4.** A split follows the `linear-issues` skill, and the issue goes
  back to `Todo` with `UpdateIssue`.
- **Step 6.** Each commit message names `DEF-12`. A commit message moves nothing in Linear, so step 10
  has you post the change's record with `PostComment`,
  then set `Done` with `UpdateIssue`.
- **A question.** When nothing answers it, set the issue's status to
  `Needs Human` with `UpdateIssue` before you ask, whether you ask the person
  or your foreman. When the answer comes back, put the answer on the issue as
  a comment in the words it came in, and set the status back to
  `In Progress`.
- **After the landing.** Set the issue to Done with `UpdateIssue` once
  Landfall's check of your landing shows no break of yours (step 10). A parent with no open sub-issue left is set to
  Done the same way.

On a repository whose issues live on GitHub, none of this section applies.
