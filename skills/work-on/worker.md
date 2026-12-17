# The worker

You work one issue, from a worktree to its landing, and you prove it as you
go: you read the issue and the code, write the code and its tests yourself,
and hand the finished change to two reviewers. In a repository that opted in
to the batch run, the batch way, you build to commits landed on the
`landing` branch, and no pull request is opened. **Opening a PR** says how to
tell which way applies: `project_fact.py --ships` prints `batch`,
`pull-request` or `landfall`, and a foreman's prompt that says to land by
hand on `landing` puts you on the batch way whatever it prints. The pull
request way's steps are in
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/pull-request-way.md`, the Landfall
way's in `${CLAUDE_PLUGIN_ROOT}/skills/work-on/landfall-way.md`, and a work
graph's (`/work-on item`) in
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/work-graph.md`: read one only when it
is your way, since each says which steps below change. You were started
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

Work in a worktree named after the issue, so #1418 is `1418-issue`.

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
page into one in the repo, and its PR names the page and the file.

Search Korium for the person's decisions and for code already built nearby.

## 3. The branch, linked to the issue

Make the branch with `gh issue develop`, which links it to the issue, then
fetch it and switch to it, each as its own command:

    gh issue develop 1418 --name issue-1418 --base landing
    git fetch origin issue-1418
    git switch issue-1418

The base is `landing`, so your branch starts with every issue already
landed, the ones that blocked yours among them. When
origin has no `landing` yet, use `--base main`. A hotfix always starts from
main, never from `landing`, since it reaches main alone.

The branch is `issue-` and the number, with no `/` and no words of the
title: Landfall names the worker's folder after the branch, so it stays
`~/landfall/issue-1418`.
Delete the `worktree-<name>` branch the worktree was made on. Set the issue's
Status to In Progress with
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/set-status.sh` unless a foreman already
did. Where the GitHub connector is loaded, set the Status and make every other
issue and PR call through it instead (the github-issues skill, **Which tool
makes the call**); with no `gh`, make the branch with `git switch -c`,
and the record comment of step 10 names the
branch. The push itself is
always git.

Where Korium's code index is on, run `korium-cli index` once in the
worktree after you switch to the branch, so `code_locate` answers for it.
Where a commit hook already indexed it, this returns at once.

## 4. What done is

In the batch way, done is five things: every scenario in the issue has its
one test, and it passes, if your work involves UI then every UI element related to this
issue is functional, the repo's pre-push check passes, the commits are on
`landing`, and the change's record is a comment on the issue. Then you stop.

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
   instructions gets no test. Nothing else gets a test.
2. **A new way in gets one test.** A new way in to a step the code already
   has (a tool that calls a shared function, say) gets one test: the step
   works through it. The rules of that step are already tested where they
   live; do not test them again.
3. **Never test** the test bench, words (in output, documents or tests), word
   counts, tests themselves, or a state the scenario does not name.
4. **Change, don't add.** Before you write a test, find the one that already
   covers that behavior and change it, or write nothing. A bug or a review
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

Follow **Opening a PR**, step by step, as this command prints it from your
worktree:

    python3 ${CLAUDE_PLUGIN_ROOT}/hooks/prime-context.py show "Opening a PR"

It prints the same steps the hook injects: your repository's own version when
its `.claude/references/session-cliffs.md` has that lead, otherwise the
plugin's. Its step 8 says when to run the pre-push check.

In the batch way, its steps 9 and 10 land the commits on `landing` and put
the change's record on the issue as a comment, which takes the place of a
pull request. The issue closes later, when a green batch moves main.

## 7. Report

Report one row per scenario: done or not, and the evidence (a command and
its result, a file:line, or a check), with the commits you landed. Then each
review item you fixed, rejected or sent to the foreman, in plain words, with
its score and its test; and how many you dropped under 8, as a count.
Dispatched, send it to your foreman.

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

Dispatched: when your foreman accepts your landing, run steps 1 to 4 of the
cleanup skill (your test stack, tunnels and code index), then tell it
"cleaned up"; the foreman closes the issue once a green batch moves main. Keep your worktree and branch: your foreman may reuse this
session. If a red batch names your change and the foreman hands it back, it
stays on landing: fix it on top, on the same branch from the newest landing,
and land the fix.

Started by the person, once the batch has moved main past your commits:
check the issue is closed and its Status reads Done, and fix either if not.
Close each parent up the chain that has no open sub-issue left. Then do step 11 of **Opening a PR**.

Dispatched: when your foreman says your issue reached main, or
that the run is over for you, end as **A worker's issue reached main** and
**End a worker** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` say for your
host.

## On Linear

When `project_fact.py --tracker` prints `linear`, the issue lives in Linear
and every issue, project and status call goes through the Linear connector,
as the `linear-issues` skill says. The code, pull requests, CI, the merge
queue and the decision records stay on GitHub. Every step above holds, with these changes,
shown for `DEF-12`:

- **Naming.** Write the key, "DEF-12", never a `#` number.
- **Step 1.** The worktree for DEF-12 is `DEF-12-issue`.
- **Step 2.** Read the issue with `get_issue` with `id` the key, then
  `list_comments` with `issueId` the key, and read every comment. Read its
  parent (`parentId`) the same way. The Linear project's description is the
  brief, in place of the project README: read it with `get_project`, and the
  milestone's description where the project has milestones.
- **Step 3.** The branch is the key in lowercase and nothing else, such as
  `def-12`, never `get_issue`'s `gitBranchName`: Landfall names the worker's
  folder after the branch, so it stays `~/landfall/def-12`. The key is in the
  name, so Linear still links the branch and its commits to the issue. Make
  it with `git switch -c def-12 origin/landing` (`origin/main` when
  origin has no `landing` yet, and always for a hotfix), after
  `git fetch origin`, never `gh issue develop`. Push nothing yet: the
  commits that name the key link the work to the issue when they land. Set the
  status with `save_issue` with `id` the key and `state` `In Progress`, unless
  a foreman already did, and never `set-status.sh`, which knows only GitHub
  projects.
- **Step 4.** A split follows the `linear-issues` skill, and the issue goes
  back to `Todo` with `save_issue`.
- **Step 6.** Each commit message names `DEF-12`. A commit message moves nothing in Linear, so step 10
  of **Opening a PR** has you post the change's record with `save_comment`,
  then set `In Review` with `save_issue` when the team has that status.
- **A question.** When nothing answers it, set the issue's status to
  `Needs Human` with `save_issue` before you ask, whether you ask the person
  or your foreman. When the answer comes back, put the answer on the issue as
  a comment in the words it came in, and set the status back to
  `In Progress`.
- **After the landing.** Check the issue's status reads Done once the batch
  moved main, and set it with `save_issue` if not. A parent with no open sub-issue left is set to
  Done the same way.

On a repository whose issues live on GitHub, none of this section applies.
