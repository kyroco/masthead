---
name: cleanup
description: Clean up after this session's own work so it leaves no mess - its Docker containers, networks and data, the tunnels and servers it started, its branch's code index, its worktree and its local branch - and only once its commits are safe. Use when an issue's work has landed and the batch moved main past it, Landfall landed it (in the Landfall way, at once), a pull request merged, a foreman's check worktree is done, a session is about to end, or the person says to clean up. /cleanup
---

# Clean up after yourself

Several sessions run on this Mac at once, each with its own worktree and its
own test stack. Remove only what this session made, found by where it lives or
the name you gave it, never by a pattern or a prune. Lose nothing: prove the
work is safe before anything goes.

Never run `docker system prune`, `docker container prune`, `docker network
prune`, `docker volume prune`, `pkill`, or `git worktree remove --force`. Each
one reaches past your own work into another session's.

What your helpers and review agents started counts as yours: their stacks and
containers are yours to take down.

## 1. Prove nothing is lost

1. `git -C <worktree> status --porcelain` prints nothing. If it prints files,
   stop and name them to the person.
2. `git fetch origin`, then check the branch's last commit is on landing or
   main: `git merge-base --is-ancestor <last commit> origin/landing` (or
   `origin/main`). A pull request that was squash merged fails this check;
   then `gh pr view <branch> --json state` must read `MERGED`. When the last
   commit is a Landfall hand-in (titled `landfall: hand in`), Landfall landed
   its first parent, not the hand-in itself: check `<last commit>^1` in its
   place. If none of these holds, stop and say which commits are not safe.

A foreman's check worktree, made detached with nothing committed, skips this
step.

## 2. Bring down your stack

Do this step whenever a test run ends, yours or a helper's, not only at the
end of the issue. Keep a stack only while a test is still using it.

1. When the repo names its own way down (a `down` recipe in the justfile or
   Makefile, or a step in its README or CLAUDE.md), run that from your
   worktree first.
2. List every stack: `docker compose ls --all --format json`. Yours are the
   ones whose `ConfigFiles` all sit inside your worktree. For each:
   `docker compose -p <Name> down --volumes --remove-orphans`. It works even
   after the folder is gone, and takes the containers, their data and their
   networks.
3. Check nothing of it is left: `docker ps -aq`, `docker volume ls -q` and
   `docker network ls -q`, each with
   `--filter label=com.docker.compose.project=<Name>`. Remove what is left
   one id at a time, then list again: a `docker rm` given many ids can
   print success and remove nothing. The label proves it is yours.
4. Containers and networks you made yourself with `docker run --name` or
   `docker network create`: `docker rm -f <name>` and
   `docker network rm <name>`. When Docker refuses a network because another
   container still uses it, leave it and report it.
5. Images you built for this work alone, such as a scratch tag or a test
   image named after your issue: `docker rmi <image>`. Leave base images
   and the build cache, which every session shares.
6. A stack whose files sit in the main checkout or another folder is not
   yours. Leave it and report it.

## 3. Stop what you started

Tunnels, port forwards, dev servers and watchers you started: stop each by the
process or task id you started it with. If you no longer know the id, report
it rather than guess by name or port.

A Landfall helper an older session started (`landfall stop --socket
~/.landfall/<folder>.sock`, with the socket it was started with): a worker
now hands in with git alone and starts none. "Stopped: ..." means its folder,
its copy of the repository, its notes and its socket are gone. On "Refused:
..." (exit 1), tell the person what it said, and leave the helper running:
never kill it or delete its files yourself.

## 4. Delete your code index

`korium-cli delete <branch>` when the branch had one.

## 5. Remove your worktree and branch

A worker its foreman dispatched keeps its worktree and branch until the
foreman says to remove them; skip this step until then.

1. Go to the main checkout first: a session cannot remove the folder it
   stands in.
2. `git worktree remove <path>`, never forced. When git refuses, report why.
3. `git branch -d <branch>`. When it refuses only because the pull request
   was squash merged, and step 1 read `MERGED`, use `git branch -D`. Delete
   the `worktree-<name>` branch too if it is still there.
4. Never delete a remote branch: the irreversible-action gate refuses it.
   Name it for the person to delete.
5. Delete the folders you made under `/tmp` or the scratchpad. Leave
   everything under `$CLAUDE_JOB_DIR`, a background session's own folder, your
   scratchpad included when it sits there: Claude Code removes it when the
   session is removed, which your foreman does.

## A foreman ends the workers that are done

When the person tells a foreman to clean up, the foreman also ends each worker
of its run that is done, as **End a worker** in
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says for its host. That is what
frees a worker's leftovers: its session's own folder stays on disk until the
session is removed.

A worker is done when it has told you "cleaned up" and you have given it no
work since. Leave every other session: one still working or cleaning up, one
that waits on the person, one that is not a worker of your run, and your own.
Leave one the host refuses to end, too, and never force it.

The report has one row for each worker of the run: Ended, or Left with why.

## 6. Report

Open with one line that says it is done and why nothing was lost, then one
row per thing in a table. Every row reads Removed, Deleted, Stopped, Left
(with why) or There was none (with why). For example:

> Everything for KOR-960 is cleaned up. Nothing was lost: the branch's last
> commit, 21af8cfc5, is on landing.

| What | State |
|---|---|
| This worktree's Postgres and Valkey containers, with their data | Removed |
| The worktree folder | Removed |
| Local branch kor-960 | Deleted |
| Remote branch | There was none, since the work was pushed straight to landing |
