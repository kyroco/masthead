# The worker in the Landfall way

Read this only when `project_fact.py --ships` prints `landfall`. It changes
the steps of `${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` and of
**Opening a PR** as below.

## Where Landfall lands on main

`project_fact.py --landfall-branch` prints the branch Landfall lands on,
`landing` or `main`. When it prints `main`, there is no `landing` branch and
no batch run: read `landing` as `main` in every command and step below, in
`worker.md` and in `work-graph.md`, and skip what they say of a batch run.
Never push to main: Landfall alone moves it, and the push gate refuses you.

## The worker's steps

When `project_fact.py --ships` prints `landfall`, the repository's settings
say it lands through Landfall (`PROJECT_LANDFALL`): you build on your own
work branch and hand the work in by pushing that branch to GitHub, and
Landfall, on the owner's machine, lands it on the shared branch on GitHub.
The steps are the same in a terminal, the desktop app and a Project thread,
and need only git: no `landfall` program, no helper, no server address, name
or key, since Landfall takes your work and answers you through the
repository's own remote, with the git sign-in you already have. Every step of
`worker.md` holds, with these changes:

- **Step 1.** Work in the checkout your session already has: your worktree,
  or a thread's own clone. Install nothing and start nothing for Landfall.
- **Step 3.** Your work branch is the branch step 3 makes, but made from
  the newest shared branch, never from main: `--base landing` with
  `gh issue develop`, and `git switch -c <key> origin/landing` in Linear,
  after `git fetch origin`. It then holds every issue that has landed,
  your blockers among them. In a cloud session it is the branch the session
  may push to, brought up to `origin/landing` with `git rebase` before you
  build. It is your name to
  Landfall, which answers on `refs/landfall/answers/<your work branch>`.
  Push nothing until you hand in, and never push to the shared branch. Set
  the issue's status as step 3 says.
- **Step 4, what done is.** Every scenario has a test that passes, if your
  work involves UI every UI element related to this issue is functional, the
  tests you chose pass, Landfall has landed your work, the change's record
  is a comment on the issue, the issue is Done, and you have cleaned up
  (steps 10 and 11 below). Then you stop. No batch run is part of done.
- **Step 6.** **Opening a PR**, with its steps 8 to 11 below: run the
  tests you chose, never the push check, and hand the work in with git.
  Landfall answers landed, taken by a merge agent, or a clash.
- **Step 7.** Your report names your work branch, so your foreman can find
  you when another worker's work meets yours.
- **On a work graph.** Started with `/work-on item`, your work branch is
  your task branch, `item-<item>`, which `graph.py claim` pushed. Your hand-in
  is the only other push you make, and neither goes to the shared branch.
  `work-graph.md` says the rest.
- **After the landing.** Your foreman may give you your next issue in the
  same session: start it on a new work branch from the newest shared
  branch, as step 3 above says.
  Until your foreman accepts your landing, answer its messages: another
  agent's clash with your work comes to you through it, to agree a fix. This
  replaces `worker.md`'s **After the landing**: you set Done and clean up at
  the landing, not when a batch moves main.
  You answer for your landing after it lands. Landfall checks each landing
  itself, some minutes later, and writes what it ran on the landing commit;
  `python3 hand-in.py check <the landing commit>` reads it. Your foreman
  reads it, and when a test failed there it reopens your issue and hands
  the break back to you, in this session or a new one. It is yours to fix
  before anything else you hold: on a branch made for the fix, claiming the
  red first when an open red names the check, as **A red** below says, with
  the test the check ran added to the ones you run. Started by the person,
  with no foreman, put that command with the landing commit in your last
  message, so they can read the check when it is in.

## Opening a PR, steps 8 to 11

Steps 1 to 7 of **Opening a PR** hold. You work and commit on your own work
branch, in your own checkout, with git as usual. `hand-in.py` below is
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/hand-in.py`, run with `python3` from
your checkout. Steps 8 to 11 are these:

8. Commit. Each commit message is a short summary that names the issue
   (`#<issue>`, or its key, such as `DEF-12`): Landfall keeps every commit
   as it is, and the batch go refuses a pile with a commit that names no
   issue. Then, once the last fix is in, find the tests your change can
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
   landing itself afterwards, and a break you missed comes straight back to
   you (**After the landing**).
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
     `git rebase origin/landing`, and settle what clashes keeping both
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
    repo lacks. Then set the issue Done and close it
    yourself (in Linear, `UpdateIssue` with `state` `Done`; on GitHub,
    `gh issue close <n>`, then `set-status.sh` with Done). Work a merge agent
    took has landed only once `hand-in.py answer` says so (step 9). The landing is the
    end of the issue's work: no batch run is started for it and none is
    waited on. A batch run tests `landing` only when the person says go
    before a deploy to dev, and if it goes red on your change, the foreman
    reopens the issue and hands the change back to you. On a work graph
    (`/work-on item`) you build one item, not the issue: set no status and
    close nothing, since your foreman sets the issue Done once every item of
    its chapter has landed (`work-graph.md`).
11. Clean up at once, without waiting for any batch run: bring down your
    test stack and tunnels and delete your code index with the cleanup skill.
    A change handed back after a red batch is fixed on top, on the same work
    branch: go back to your work and up to the newest shared branch as a
    clash does in step 9 (`git reset --keep HEAD^1`, `git fetch origin`,
    `git rebase origin/landing`), make the fix, and hand it in again.

## A red

A red is a check that failed on the shared branch after a landing. Landfall
finds most of them itself, some minutes after the landing, so you rarely
hear of the one your own landing opened: your foreman does, and hands it to
you. `python3 hand-in.py reds` lists every open red at any time, each with
its number, its check, the landings it came after, who holds it and what it
printed. Read what it printed before you believe it: a check that could not
start (no database, the wrong folder) is a red too, and needs no fix in your
code. Tell your foreman so, with the printed words: the foreman closes it
as false on the person's word, and you do not. A claim on a red someone
closed is answered with who closed it and why (exit 9): there is nothing to
fix, so go back and tell your foreman. When the command says the
reds could not be read, that is not "no open reds": run it again.

Landfall marks a red fixed only when work lands from the branch that holds
it, and a branch holds a red only by claiming it. A fix handed in with no
claim lands and leaves its red open for good. So when a red is yours to fix,
in this order, each its own command:

1. Make a branch for this fix alone, from the newest shared branch, named
   for the issue whose landing the red came after and for the red:
   `git fetch origin`, then `git switch -c <key>-red-<n> origin/landing`,
   such as `def-12-red-3`. When your checkout holds other work, the next
   issue or anything uncommitted, leave it as it is and make the branch in a
   worktree of its own: `git worktree add -b <key>-red-<n> <path>
   origin/landing`. Never claim on a branch that holds other work, since all
   of it would land with the fix, unreviewed, nor on one whose hand-in has no
   answer yet, since the claim's answer would take that answer's place.
2. `python3 hand-in.py claim <n>`, then `git push origin <key>-red-<n>`,
   then `python3 hand-in.py answer`. The answer is one of:
   - `Claimed`: the red is yours. Go on.
   - `Held`: another branch holds it, and the answer names the branch. It is
     not yours to fix: tell your foreman which branch.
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
your foreman before you stop, naming the branch that holds it: it releases
the claim, so another worker can take it.
