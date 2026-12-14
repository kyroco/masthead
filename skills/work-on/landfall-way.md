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
  the session may push to, and elsewhere make one named for the issue. Your
  folder is `~/landfall/<folder>`, where `<folder>` is your work branch with
  each / made -. Start your own helper in your clone, on that branch, with a
  socket of its own, since other workers may share this machine:
  `cd <your clone> && git switch <your work branch> && (nohup landfall helper --socket ~/.landfall/<folder>.sock > /tmp/landfall-<folder>.log 2>&1 &)`.
  Run every `landfall` command with that socket in front of it,
  `LANDFALL_HELPER=~/.landfall/<folder>.sock landfall <command>`, so it
  reaches your helper and never another worker's. Then, with your shell
  outside the folder, `landfall start`: it gives your folder, which holds
  the newest shared branch. Work and commit there with git; Masthead reads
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
  project's checks pass through Landfall, Landfall has landed your work, and
  the change's record is a comment on the issue. Then you stop.
- **Step 6.** **Opening a PR**, with its steps 8 to 11 below: run the
  checks with `landfall check`, never the push check, hand the work in with
  `landfall done`, and take no turn in any line (`graph.py turn` is not run).
  When the shared branch moved under your work, the helper runs the checks
  again on top of it and hands in again by itself; you wait for landed, a
  clash or a failed check. A clash or a failed check together with another
  agent's work comes back to you there, with what to do.
- **Step 7.** Your report names your work branch, so your foreman can find
  you when another worker's work meets yours.
- **No work graph.** A repository that lands through Landfall runs no work
  graph, since a claim is a push to GitHub: you are started for an issue.
- **After the landing.** Your foreman may give you your next issue in the
  same session: leave the folder and `landfall start` again for it. Until
  your foreman accepts your landing, answer its messages: another agent's
  clash with your work comes to you through it, to agree a fix.

## Opening a PR, steps 8 to 11

Steps 1 to 7 of **Opening a PR** hold. You work in the folder Landfall gave
you, as above, and commit there with git as usual. Steps 8 to 11 are these:

8. Commit. Each commit message is a short summary that names the issue
   (`#<issue>`, or its key, such as `DEF-12`): Landfall keeps every commit
   as it is, and the batch go refuses a pile with a commit that names no
   issue. Then run the project's checks through Landfall, once, after the
   last fix is in: `landfall check` runs every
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
