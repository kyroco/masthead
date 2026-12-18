# The worker in the Landfall way

Read this only when `project_fact.py --ships` prints `landfall`. It changes
the steps of `${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` and of
**Opening a PR** as below.

## The worker's steps

When `project_fact.py --ships` prints `landfall`, the repository's settings
say it lands through Landfall (`PROJECT_LANDFALL`): you build in the folder
Landfall gives you and hand the work in by pushing your own work branch to
GitHub, and Landfall, on the owner's machine, lands it on the shared branch
on GitHub. Every step of `worker.md` holds, with these changes:

- **Step 1, a folder from Landfall, not a worktree.** Make no worktree. You
  need only the installed `landfall` program: no server address, no name and
  no key, since Landfall takes your work and answers you through the
  repository's own remote, with the git sign-in you already have. With no
  `landfall` command, install it with the command in Landfall's readme. Your
  work branch is your name to Landfall: in a cloud session it is the branch
  the session may push to, and elsewhere make one named for the issue.
  `<folder>` is your work branch with each / made -. Other sessions may share
  this machine, so start a helper of your own, with its own socket, in your
  clone, on that branch:
  `cd <your clone> && git switch <your work branch> && (nohup landfall helper --remote origin --branch landing --socket ~/.landfall/<folder>.sock --folders ~/landfall > /tmp/landfall-<folder>.log 2>&1 &)`.
  Give every later `landfall` command the same socket,
  `landfall <command> --socket ~/.landfall/<folder>.sock`, so it reaches
  your helper and never another session's. Then, with your shell outside
  the folder, `landfall start --socket ~/.landfall/<folder>.sock`: it gives
  your folder, `~/landfall/<folder>`, which holds the newest shared
  branch. Work and commit there with git; Masthead reads
  the repository's settings there as it does in a worktree. The folder is
  outside the session's own folders, so the shell goes back to its start
  folder after each command: put the `cd` and the command in one call
  (`cd ~/landfall/<folder> && git commit ...`), and give the edit tools the
  folder's full paths.
- **Step 3.** Make no other branch, and push nothing yourself: `landfall
  done` puts your hand-in on your work branch. Set the issue's status as
  step 3 says.
- **Step 4, what done is.** Every scenario has a test that passes, if your
  work involves UI every UI element related to this issue is functional, the
  tests you chose pass, Landfall has landed your work, the change's record
  is a comment on the issue, the issue is Done, and you have cleaned up
  (steps 10 and 11 below). Then you stop. No batch run is part of done.
- **Step 6.** **Opening a PR**, with its steps 8 to 11 below: run the
  tests you chose, never the push check, hand the work in once with
  `landfall done`.
  It answers landed, taken by a merge agent, or a clash, with what to do.
- **Step 7.** Your report names your work branch, so your foreman can find
  you when another worker's work meets yours.
- **On a work graph.** Started with `/work-on item`, your work branch is
  your task branch, `item-<item>`, which `graph.py claim` pushed: start your
  helper on it. That claim is the one push you make yourself, and it never
  goes to the shared branch. `work-graph.md` says the rest.
- **After the landing.** Your foreman may give you your next issue in the
  same session: start a helper and a folder again for it, as step 1 says.
  Until your foreman accepts your landing, answer its messages: another
  agent's clash with your work comes to you through it, to agree a fix. This
  replaces `worker.md`'s **After the landing**: you set Done and clean up at
  the landing, not when a batch moves main.

## Opening a PR, steps 8 to 11

Steps 1 to 7 of **Opening a PR** hold. You work in the folder Landfall gave
you, as above, and commit there with git as usual. Steps 8 to 11 are these:

8. Commit. Each commit message is a short summary that names the issue
   (`#<issue>`, or its key, such as `DEF-12`): Landfall keeps every commit
   as it is, and the batch go refuses a pile with a commit that names no
   issue. Then, once the last fix is in, decide which tests your change can
   affect and run them yourself. The choice is yours: `bash
   hooks/run-tests.sh --since origin/landing` lists the suites that read a
   file you changed and can guide you, but it does not decide for you. Fix
   what failed and run those tests again. Write in the change's record which
   tests you ran and why those. Do not run the repository's push check: the
   tests you chose take its place, and the push gate lets your hand-in
   through without its receipt.
9. Hand the work in: `landfall done`. There is no rebase and no push
   of your own: it hands your work in once, on your work branch, Landfall
   merges your commits with the newest shared branch and lands them there,
   and the answer comes back the same way. It answers one of three ways,
   or refuses.
   - `Landed`: your work is on the shared branch as the commit it names.
   - Taken by a merge agent: your work and another agent's changed the same
     lines, and a merge agent on the Landfall machine combines them and lands
     the result. Your code is finished, but your issue is not: run
     `landfall wait` until `landfall state` says your work landed, then go
     on to step 10 with the commit it names. When it says the merge agent
     did not land it, fix it as a clash, below. Keep your helper running
     until then, since step 11 stops it.
   - Not landed, a clash, when no merge agent can start: it names the files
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
10. Once your work has landed, post the change's record on the issue as a
    comment, in plain words: the landing commit `landfall done` named, the
    tests you ran and why those, what you did not prove, each review item you
    fixed, rejected or sent to the foreman with its score, and each check the
    repo lacks. Then set the issue Done and close it
    yourself (in Linear, `save_issue` with `state` `Done`; on GitHub,
    `gh issue close <n>`, then `set-status.sh` with Done). Work a merge agent
    took has landed only once `landfall state` says so (step 9). The landing is the
    end of the issue's work: no batch run is started for it and none is
    waited on. A batch run tests `landing` only when the person says go
    before a deploy to dev, and if it goes red on your change, the foreman
    reopens the issue and hands the change back to you. On a work graph
    (`/work-on item`) you build one item, not the issue: set no status and
    close nothing, since your foreman sets the issue Done once every item of
    its chapter has landed (`work-graph.md`).
11. Clean up at once, without waiting for any batch run: bring down your
    test stack and tunnels and delete your code index with the cleanup skill,
    and stop your helper as step 3 of `/cleanup` says, which removes
    your Landfall folder. There is no worktree or branch of yours to remove.
    A change handed back after a red batch starts again from step 1: a new
    helper and a new folder, with the fix handed in on top.
