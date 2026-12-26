# Masthead

Masthead is a plugin for [Claude Code](https://code.claude.com), Anthropic's AI
coding tool. You give it a list of things to build, as GitHub or Linear issues or a
whole milestone, and it builds them. A **foreman** session plans the work and
starts **worker** sessions that each write, test and land one piece. Two reviewers
who never saw the work being done check each piece before it lands. Each piece
reaches main as its own pull request, or, if your repository ships through
Landfall, waits on a `landing` branch until you say go and one test run checks
everything together. You make only the decisions that are yours to make.

![A run, from your issues to main: you review the issues, a foreman plans, workers build side by side, and the work ships as a pull request or through Landfall](docs/images/workflow.svg)

It is for anyone who already uses Claude Code on a real codebase and wants to hand
it a list of work without watching over its shoulder: a solo developer or a team,
with issues in GitHub or in Linear.

Version 2.0.10. Made by [Kyroco](https://kyroco.ai). Apache 2.0.

## Contents

- [What's new in 2.0](#whats-new-in-20)
- [What Masthead does](#what-masthead-does)
- [Quick start on your own computer](#quick-start-on-your-own-computer)
- [Words this page uses](#words-this-page-uses)
- [How work flows from issue to main](#how-work-flows-from-issue-to-main)
- [Reviews and the batch run](#reviews-and-the-batch-run)
- [The work map](#the-work-map)
- [Run in the cloud with a Claude Code Project](#run-in-the-cloud-with-a-claude-code-project)
- [Commands and settings](#commands-and-settings)
- [The checks that keep the rules](#the-checks-that-keep-the-rules)
- [Troubleshooting](#troubleshooting)
- [Learn more](#learn-more)

## What's new in 2.0

- **Two ways to ship.** Each issue becomes one pull request, or
  [Landfall](https://github.com/kyroco/landfall) lands it on the `landing` branch. The turns are gone. The Landfall way needs
  Landfall 0.3.7 or later; the pull request way needs no Landfall.
- **Hand in with git alone.** In the Landfall way a worker runs
  `hand-in.py commit`, pushes its own work branch with plain `git push`, and
  reads the answer with `hand-in.py answer`. No helper, no `landfall` program.
- **A landing ends an issue's work.** The worker posts its record, sets the
  issue Done and cleans up at once. The batch run starts only when you say go.
- **The work map works with Landfall.** A worker claims a task by pushing its
  own task branch, never the shared one.
- **No hotfix pile, and no agent push to `landing`.**
- **New in 2.0.7: Korium's questions no longer stop a terminal session.**
  With Korium memory on, Masthead answers them the way Korium does when no
  one can be asked.
- **New in 2.0.6: the tool names Linear and Korium have now.** Agents read
  and edit Linear issues with the connector's new calls, the checks on an
  issue edit watch them, and agents find Korium through the claude.ai
  connector again.
- **New in 2.0.5: the database designer writes her design onto the issue.**
  In a design or an evaluation she saves the Database design section and
  adds comments herself; in a review she still writes nothing.
- **New in 2.0.4: a red that was never a real failure can be closed.** A
  red Landfall closed as false no longer shows as open, and a foreman closes
  one on your word with `hand-in.py close`. Closing needs Landfall 0.3.13
  or newer.
- **New in 2.0.3: a database designer you talk to yourself can do a design.**
  Started as a session of her own, she takes her job from the first line of
  her first message, and she may list, start and stop a local database
  container.
- **New in 2.0.2: a foreman's cleanup ends the workers that are done.** Tell
  a foreman to clean up and it ends each worker of its run that has reported
  its own cleanup, which frees the disk space that worker's session held.
- **New in 2.0.1: a worker picks its tests from the code index.** It follows
  the callers of what it changed to the tests that reach it and runs those,
  with no full run and no receipt. Landfall checks each landing afterwards,
  and `hand-in.py check` reads the result: a failed check goes straight back
  to the worker whose landing broke the test.
- **New in 2.0.1: a fixed red closes.** A worker claims the red it fixes
  with `hand-in.py claim`, and `hand-in.py reds` shows each open red with
  the end of what it printed.

Every release's notes: [docs/whats-new.md](docs/whats-new.md).

## What Masthead does

| It... | So that... |
|---|---|
| Checks every issue before work starts, fixes only what fails, and splits issues that are too big | No worker builds from a vague or wrong issue |
| Asks you only what the sources do not answer, one question at a time | Your time goes to real decisions, and each answer is saved on the issue |
| Plans the run and starts one worker per piece of work, many at once | A milestone is built in parallel, not one issue at a time |
| Has every piece proved by tests, then checked by two reviewers who never saw it being built | A worker never grades its own work |
| Runs small checks before risky actions, such as a push with no passing tests or a read of a secret file | The rules hold even when a session forgets them |
| Optionally tests a whole batch of finished work together before main moves | Main only ever moves to code that passed as a whole |
| Optionally remembers what earlier sessions learned, with [Korium](https://kyroco.ai) | The next session does not repeat old mistakes |

The idea under all of it: a rule written in a prompt is a suggestion that fades
over a long session. A rule checked in front of the action holds. The story of why
we built it is in [docs/a-day-with-masthead.md](docs/a-day-with-masthead.md).

## Quick start on your own computer

You need Claude Code and a GitHub repository. Masthead also uses GitHub's `gh`
command-line tool for some steps (`brew install gh`, then `gh auth login`).

1. **Install the plugin.** Open Claude Code in your repository and type these two
   lines inside the session, not in a terminal. Only the in-session install asks
   you the four install options.

   ```
   /plugin marketplace add kyroco/masthead
   /plugin install masthead@masthead
   ```

2. **Set up the repository.** Run `/masthead:setup`. It looks around first, then
   asks a few short questions: just you or a team, which command runs your tests
   before a push, whether your issues live in GitHub or Linear, and whether to
   connect a memory. It writes nothing until you say yes. Run it again any time to
   change an answer. Every question is in [docs/setup.md](docs/setup.md).
3. **Try one issue.** Type `/work-on #123`, or with Linear, `/work-on DEF-12`. You
   are the foreman. The worker tells you in a few lines what it will build and
   waits for your go.
4. **Run a milestone.** Type `/kickoff milestone 4`, a project name, or
   `/kickoff` alone and then say what to run. The foreman asks how many workers
   to run at once, and starts them. Each worker runs `/work-on` for its own
   issue by itself.

This page writes the commands as `/kickoff` and `/work-on`. Their full names
are `/masthead:kickoff` and `/masthead:work-on`.

**Where the workers run.** In the terminal, each worker is a background Claude Code
session. In the Claude desktop app, each worker is a session with its own copy of
the repository. Turn off the desktop app's setting that archives sessions when
their pull request closes, for the length of a run.

## Words this page uses

| Word | Meaning |
|---|---|
| **Session** | One conversation with Claude Code. In the cloud it is called a **thread**. |
| **Foreman** | The session that runs a milestone or a list of issues. You start it with `/kickoff`. It plans, starts workers, and brings you questions. It writes no code and runs no tests. |
| **Worker** | A session that does one piece of work: it writes the code and its tests, proves it, has it reviewed, and lands it or opens its pull request. It runs `/work-on` for that one piece. A worker the foreman starts runs it on its own. |
| **Reviewers** | Helper agents that check a worker's finished change: two **reviewers** on every change, who never see the worker's notes, and a **security reviewer** or the **database designer** when the change calls for one. |
| **Scenario** | One line of "Given this, When that, Then this is true" in an issue. Each one needs a test that proves it. |
| **Check** (or hook) | A small script Claude Code runs before or after an action. It lets the action through or refuses it with a reason. |
| **Milestone** | A set of issues that is useful to a customer together. |
| **Work map** (work graph) | The list of small tasks for a milestone, kept as files in your repository. |
| **Wave** | A group of tasks that can be built at the same time, because everything they wait on is done in earlier waves. |
| **Landfall** | [Landfall](https://github.com/kyroco/landfall) is Kyroco's program that lets many agents land their work on one shared branch at the same time, with no waiting line. It runs on your Mac. Each agent hands in by pushing its own branch to GitHub, and Landfall merges it onto the shared branch in about a second. When two changes edit the same lines, it starts a merge agent to combine them, and after a landing a check agent runs the tests the change could break. Optional: only the Landfall way needs it. |
| **`landing`** | A branch where Landfall lands finished work, where it waits before it goes to main. |
| **Batch run** | One run of your CI tests on everything waiting on `landing`. Main moves only when it passes. |
| **Gate** | Your repository's CI workflow that runs the tests. |
| **CD** | Continuous delivery: work ships as soon as it lands and passes. |
| **Korium** | Kyroco's memory for AI agents. Optional. |

## How work flows from issue to main

![How Masthead works: you review your issues, the foreman plans, your yes starts three workers that each write and then get two blind reviews, and the work ships as a pull request or through Landfall](docs/images/how-masthead-works.svg)

In words:

1. **Review.** Before the run, `/masthead:review-issue` walks you through each
   drafted issue, starting with the ones waiting on you: what it is about, your
   why, the steps today, then one question at a time. Your answers go in word
   for word, and an issue moves to Todo only on your yes.
2. **Read.** The foreman reads your project's brief and every issue in Todo with
   every comment. It never checks or edits an issue, and names any issue not yet
   reviewed.
3. **Plan.** The foreman says what it is about to do and asks how many workers to
   run at once. On a work map it runs one worker per ready task instead, and a
   Linear milestone on a work map first gets a description and a roadmap for your yes ([below](#before-a-milestone-starts-the-description-and-your-yes)).
4. **Build.** Each worker gets its own copy of the repository and a branch, and
   writes the code, its tests and its SQL itself. A bug is fixed test first: the
   failing test in its own commit, then the fix.
5. **Review.** Two reviewers who never saw the work check it side by side, as
   [Reviews](#reviews-and-the-batch-run) says.
6. **Ship.** By default each issue becomes one pull request, and the issue is
   Done when it merges. With Landfall, the issue is Done when Landfall lands
   its work on `landing`, and the work waits there until you say go.

There are two ways to ship, and no worker ever pushes to `landing` itself.

| | Pull request way (default) | Landfall way |
|---|---|---|
| Where finished work goes | One pull request per issue | Landfall lands it on the `landing` branch |
| When it is tested together | CI on each pull request | One batch run when you say go |
| When main moves | Each merge | Once, when the batch run is green |

With `PROJECT_LANDFALL` set to `on`, each worker hands its work to
[Landfall](https://github.com/kyroco/landfall), a separate program on your machine that lands it on the shared branch. Any other
repository ships the pull request way, one that set up the batch run included.
With `PROJECT_LANDFALL_BRANCH` set to `main` as well, Landfall lands on main itself and there is no batch run.

## Reviews and the batch run

### Who reviews a change

| Reviewer | When | What it asks |
|---|---|---|
| Reviewer | Two, side by side, on every change | Is each scenario true in every state production can reach, and does a test prove it? Does the change keep to your decision record, architecture doc and principles? Are its queries and tests sound? |
| Database designer | When the change adds or changes a migration, or alters a table or an index | Does it keep to the measured table design? |
| Security reviewer | When the change touches permissions, secrets or input from outside, or your security rules call for it | Does it break your repository's security rules? |

The two reviewers see the code, never the worker's notes, and score each
finding from 1 to 10 for what a customer would see or lose. The database
designer also reads the worker's reason for each difference from the design.
Neither it nor the security reviewer scores. None of them can edit files with
Claude's editing tools. When both are done, the first reviewer merges the
two lists. The same fault on the same line becomes one item, found by both.
For each finding raised by just one reviewer, the other checks the code
and cites the line that settles it or says what is missing.

- **Found by both or confirmed by the other reviewer:** fixed. One the worker
  thinks is outside the issue goes to the foreman.
- **Disproved by the other reviewer:** dropped at any score.
- **Unresolved, scored 8 or more:** fixed, or rejected with the file and line
  that show the code is right.
- **Unresolved, scored under 8:** dropped.
- **A reason a worker gives for a test having no label** (only where
  `PROJECT_TEST_LABELS` is on): the reviewer shows it is right or names the
  label to add. When the worker disagrees, it comes to you, whatever its score.
- **From the database designer or the security reviewer:** fixed, or sent to the
  foreman when the worker thinks it is wrong.

The first reviewer then re-checks the fixes and rejections, once. What it still
upholds, the worker fixes or sends to the foreman, which asks you and posts your
answer on the issue as the ruling. Masthead's check before every push refuses a
pull request while an upheld item has neither a fix commit nor that ruling. No
check looks at a Landfall hand-in for them: the worker's own steps say never to
hand in while one is open, and the foreman checks each item again before it
accepts the landing. No issue is ever filed from a review. Every detail is in
[docs/a-day-with-masthead.md](docs/a-day-with-masthead.md#blind-review).

When the issue's database design names a snapshot of your data, the database
designer measures each new or changed query on a large copy of it (an
`Evaluate:` brief) before the review, and writes a faster version of any that
needs one. A query nobody measured is an open item for the reviewers.

### The batch run (optional)

In the Landfall way, finished work piles up on the `landing` branch. That waiting
work is called the **pile**. A push there costs nothing and starts nothing.

1. **You say go**, for a milestone, or for a set of issues you name.
2. **One run of your Gate** tests everything on the pile. A pile that changes only
   documents skips the Gate. The same code is never tested twice.
3. **Green:** main moves to the pile, through a GitHub App you own. The issues it
   carried are already Done, since each was set Done when it landed. You are told
   the run's billed GitHub minutes.
4. **Red:** nothing is rerun on GitHub, and the foreman runs no test itself. One
   Haiku helper reads the failed run's log, runs the failing test on your computer
   or a cloud machine, once on the pile and once with the suspect issue's commits
   taken out, and names the change that broke it. The foreman reopens that
   change's issue and hands it back to a worker on it, who fixes it on top.
   Nothing is taken off `landing`.

Setup walks you through turning the batch run on, the GitHub App
and any changes your Gate needs: [docs/batch-run-setup.md](docs/batch-run-setup.md).

## The work map

Every agent session starts with no memory of the last one. Without help, each
worker rebuilds the picture from the issue, its comments, the docs and the code.
The work map (the code calls it the work graph) keeps the state of the work in
your repository instead, as small files next to the code. It lands with the code,
so the map and the code always agree. It works in every way of shipping,
Landfall included.

![A work map: an online shop's checkout split into five tasks across three waves, each task done, claimed, ready or waiting on another](docs/images/work-map.svg)

- **No limit on workers.** Nobody hands out work. Each worker claims a ready task
  for itself, so the foreman can run as many workers as there are ready tasks.
- **No two workers build the same task.** A worker claims a task by pushing a small
  claim file on a branch of its own, named for the task. If two reach for the same
  task, git refuses the second push and that worker picks another. No worker pushes
  to the shared branch to claim, and a worker gives a task up by removing its
  branch.
- **Nobody can redefine "done".** Agents cannot delete a task or change the check
  that says when it passes. Masthead's check before every push refuses it, and so
  does the go.
- **Work starts as soon as it can.** A task becomes ready the moment everything it
  waits on has landed. Nobody has to notice.
- **A fresh session gets a brief.** When a worker claims a task, it builds a short
  brief from Korium: your past decisions, past failures, and the code nearby. The
  brief is never committed.

Agents may add, split and link tasks freely: work found along the way is added and
linked back to the task that found it. A task is never deleted, only dropped with a
reason. When you move an issue to a later milestone, its tasks are deferred:
kept, claimed by no one, and resumed by that milestone's foreman. Task statuses, file layout, commands and the brief
are in [docs/work-graph.md](docs/work-graph.md).

### Before a milestone starts: the description and your yes

Every issue and every milestone is written from one template, so each reads the
same way. The issue drafter, a Sonnet agent, writes them from
[references/issue-template.md](references/issue-template.md) and
[references/milestone-template.md](references/milestone-template.md), by the
spec for a good issue in [references/good-issue.md](references/good-issue.md),
leaves every gap as an open question for you, and marks anything it took from
the code, not from you, as not your ruling.

A milestone's description has ten sections: Why, What, Roadmap, Open questions,
Issues, Database changes, CD or Not CD, Can it go to prod in parts, Not in this
milestone, and My yes. The roadmap is the work map drawn as a left-to-right
flowchart: one column per wave, titled with how many workers it uses, and arrows
for what waits on what. You approve the description the way you would approve a
mockup, your yes is quoted under My yes, and no worker starts until it is there.

## Run in the cloud with a Claude Code Project

A [Claude Code Project](https://code.claude.com/docs/en/claude-projects) is one
ongoing conversation in the Claude desktop app (or at claude.ai/code) where Claude
starts **threads** to do the work. Each thread is a separate session on its own
cloud machine. Masthead runs the foreman as one thread and each worker as another,
so your own computer is not the limit: with a work map, the foreman starts as many
workers as there are ready tasks.

You can open any thread and talk to it. In the pull request way, a worker's
thread stays open until its pull request merges. In the Landfall way, the foreman
tells the thread once its landing is accepted and the thread closes itself; if a
batch run later finds its change broken, the foreman sends the fix back to that
same thread, which opens it again.

### What you need

- A plan with Projects: Pro, Max, Ultra, Team or Enterprise. Projects are in public
  beta. Look for **Projects** in the sidebar of the desktop app's Code tab.
- Your repository on github.com, with the Claude GitHub App installed on it and
  push access from your GitHub account.

### Set it up, step by step

1. **Create a cloud environment.** On the new-session screen, open the environment
   selector under the message box and choose **New environment**. Give it a name.
2. **Set its network access.** Keep **Limited** with **Allow package managers**
   checked. Under **Allowed domains**, add any host your tools download from that is
   not a common package registry.
3. **Add a setup script.** Select the **Setup script** row and paste a script that
   installs your tools at the exact versions your repository pins, then installs
   Masthead. Cloud threads do not see plugins installed on your computer, so this is
   how Masthead gets onto each machine. The Masthead part is:

   ```bash
   C=$(command -v claude || echo /opt/claude-code/bin/claude)
   "$C" plugin marketplace add kyroco/masthead
   "$C" plugin install masthead@masthead --config korium=false --config code_index=false \
     --config strict_commits=true --config haiku_default=false
   exit 0
   ```

   The script runs before Claude starts, on Ubuntu, as root. It must exit 0, or the
   thread fails to start. Keep it under about five minutes, so the finished machine
   is saved and reused. A fuller script that checks every tool's version is in
   [docs/cloud.md](docs/cloud.md). Select **Add environment** to save.
4. **Create the project.** In the desktop app's Code tab, select **Projects**, then
   **New project**. Name it, add your repository under **Context**, and leave
   **Project coordinator** on. Select **Create project**.
5. **Choose the environment.** Open **Project settings > Environment** and pick the
   environment from step 1. In **Project settings > General**, set the model and
   effort for new threads. A thread's effort comes from the project, so Masthead
   does not set it per worker.
6. **Check one thread.** Ask the project conversation for one small task and open
   the thread. Run `claude plugin list` there: it should show `masthead@masthead`,
   enabled.
7. **Start a run.** In the project conversation, ask for a foreman thread. For
   example:

   > Start one thread titled "Milestone 4 foreman" with this prompt: "Read the
   > Masthead plugin's skills/kickoff/SKILL.md (under ~/.claude/plugins/cache/masthead/)
   > and follow it as if `/kickoff milestone 4` had been typed. You are the foreman
   > thread of this run."

   From then on, the foreman asks the project conversation to start each worker
   thread, and asks you its questions in its own thread. Each worker thread runs
   `/work-on` on its own, so you never type anything in one. Workers report to
   the foreman, not to you.

### Good to know

- **A saved machine keeps its Masthead version** until you change the setup script
  or about seven days pass. To pick up a new Masthead sooner, change the script.
- **Each worker builds on its own machine**, so the first build on a fresh machine
  can be slow. [docs/cloud.md](docs/cloud.md) shows how keeping compiled
  dependencies in the project's shared files folder cut one repository's first test
  from 13 minutes 46 seconds to 3 minutes 23 seconds.
- **Hooks and settings from your repository's `.claude/settings.json` are not
  applied** to cloud threads by Claude Code. Masthead's own checks still run,
  because they come with the plugin.

## Commands and settings

### Commands

| Command | What it does |
|---|---|
| `/masthead:setup` | Sets Masthead up for this repository. Run again to change an answer. |
| `/work-on #123` or `/work-on DEF-12` | Works one issue with you as the foreman. The worker says what it will build and waits for your go. A worker a foreman started runs `/work-on` on its own, so you never type it there. |
| `/kickoff milestone 4`, a project name, or several issues | Runs that work with this session as the foreman. Only you can start it. |
| `/kickoff` | Starts a foreman and asks what to run. |
| `/masthead:review-issue DEF-12` or `milestone 4` | Walks you through one drafted issue, or each in a milestone, before any is built. A milestone starts with the issues waiting on you. Each issue opens with what it is about and your why, then the steps today, then one question at a time. Only your words change it, and an issue is ready only on your yes to "Can I mark it ready?" |
| `/masthead:post-mortem DEF-12` | Reads what landed for an issue from its code alone and tells you what it does for a customer. You ask the questions; each bug you name is filed under one Bug fixes issue, in your words. |
| `/masthead:cleanup` | Cleans up after this session's own work: its Docker containers, networks and data, what it started, its code index, its worktree and its local branch. It first proves the work is safe, and never touches another session's work, with one exception: told to clean up, a foreman also ends the workers of its run that are done. |
| `/masthead:review-design` | Checks a decision record, its architecture doc and its mockups against each other and the code, before issues are written. |
| `/masthead:migrate-issues` | Moves a set of issues from GitHub to Linear or back. It shows the plan and writes nothing until you say yes. See [docs/issues.md](docs/issues.md). |
| `/plugin configure masthead@masthead` | Changes an install option. |
| `claude plugin uninstall masthead@masthead` | Removes Masthead. The settings file and push check script setup wrote are yours to delete. |

### Install options

| Option | Default | What it does |
|---|---|---|
| Connect Korium memory | off | Each session searches what earlier sessions learned before its first change, and saves what it learned at the end. In a terminal it also answers the questions Korium asks, so no box stops the work: a share, a merge or a correction your agent asked for gets a yes without asking you. Needs a Korium account; there is a free plan. |
| Keep a code index in Korium | off | Lets Claude ask a code index before it searches the files, and answers a search across the code for a name the index holds from the index instead of running it; the same search sent again runs. Needs Korium memory on and `korium-cli`. The names and structure of your code go to your Korium account. |
| Keep AI attribution out of commits | on | Refuses a commit message or pull request body with an AI co-author line, a session link or a generated-with footer. |
| Start a helper that names no model on Opus at medium effort | off | A helper agent sent with no model, whose file names none, runs on Opus at medium effort instead of this session's model and effort. A model named on the call or in the helper's file holds. Claude Code's built-in Explore helper is refused unless it is sent on Haiku at high effort, whether this option is on or off. |

In a cloud setup script, the same options are `korium`, `code_index`,
`strict_commits` and `haiku_default`.

### Repository settings

These live in the `env` block of `.claude/settings.json`. Setup writes the first
five; set the others by hand when you need them.

| Setting | What it is |
|---|---|
| `PROJECT_PUSH_CHECK` | The script that runs your tests before a push, such as `.claude/push-check.sh` |
| `ISSUE_TRACKER` | `github` or `linear` |
| `LINEAR_TEAM_KEY` | Your Linear team's key, such as `DEF` |
| `ADR_DIR` | The folder of decision records, such as `docs/adr` |
| `ARCHITECTURE_DOC` | Your architecture doc, such as `docs/architecture.md` |
| `PROJECT_LANDFALL` | `on` when this repository lands through Landfall. Workers then build in their own checkout, run the tests the code index names for their change, and hand their work in on their own work branch with git alone, with no `landfall` program, server address, name or key |
| `PROJECT_LANDFALL_BRANCH` | `main` when Landfall lands straight on main here. There is then no `landing` branch and no batch run, so main can be briefly broken between a landing and its fix, and your own workflow must run the full tests before a deploy. Coming from the batch run, first move what is on `landing` to main with a last batch, then delete the ruleset that locks main to the batch App, or Landfall cannot land. Leave it out for `landing`. Start Landfall's own server on the same branch |
| `PROJECT_TEST_LABELS` | `on` when this repository labels its tests with the function each one checks, as [Pluck](https://hex.pm/packages/pluck) does for Elixir. Whoever writes an issue or a test then asks for that function's labeled tests first. Off when missing, and nothing asks for labels |
| `PROJECT_WARM_BUILD` | A command that builds the repository once, so local workers copy the build instead of each building from nothing |
| `PROJECT_WARM_PATHS` | Which built paths a worker copies (by default, every path git ignores) |
| `PROJECT_GRAPH_DIR` | The work map's folder, if not `graph` |
| `PROJECT_KORIUM_SCOPE` | The start of the Korium scope where lessons from each issue's tasks are saved |

A push check of your own meets two rules. Run with `--check`, it exits 0
only when its tests passed on the tree of HEAD. And when its tests pass, it
writes one line to the file `git rev-parse --git-path masthead-push-check-passed`
names:

    masthead push check passed 1 tree=<git rev-parse HEAD^{tree}> base=<git merge-base HEAD origin/main, or none>

With that line, a commit that differs from the tested one only in the work
map's files, such as your own work rebased onto a claim, keeps the pass and
is not tested again. The script setup writes does both.

The batch run keeps its own facts in `.claude/gate.json`, which setup writes.

## The checks that keep the rules

About two dozen small checks run underneath every session. You don't see them unless
one says no, and when it does, it says why and what to do instead. A few of them:

- No session reads a secret file, such as `.env` or a key, not even to check it.
- No push goes out until your tests passed on that exact commit, once setup
  knows your test command. The exceptions are pushes of a worker's own work
  branch to Landfall: a hand-in, where the worker ran the tests the code index
  named for its change and wrote which ones in its record, and a claim or a
  release of a red, which carry no change of their own.
- In a repository that ships through Landfall, a `git push` to `landing` typed by
  an agent is refused. The foreman's own steps still write to `landing`: a go
  that brings main in, and moving work map tasks to a later milestone or back.
- No pull request goes out while a review item the reviewer still upholds has
  neither a fix nor your ruling. A Landfall hand-in is not checked for this; the
  worker's steps and the foreman's acceptance of the landing hold it instead.
- No force push, hard reset or other step that throws work away.
- Reviewers cannot edit files with Claude's editing tools, and their shells
  refuse a typed command that writes, changes git or reaches beyond this machine.
  They can still run your tests and scripts, which the check does not look
  inside.
- No issue edit drops a line quoted as yours.

**What Masthead never sends.** There is no telemetry. The only data Masthead itself
sends anywhere goes to Korium, and only if you connect it; the code index is a
second switch, off unless you turn it on.

Every check, what it refuses, and where it falls short:
[docs/checks.md](docs/checks.md).

## Troubleshooting

| What you see | What to do |
|---|---|
| A push is refused because the tests have not passed on this commit | Run your push check (setup's default is `bash .claude/push-check.sh`), then push the same commit. |
| A pull request is refused because a review item is still upheld | The worker fixes the item and puts `Finding-fixed:` in the fix commit's message, or sends it to the foreman, which asks you, and puts `Finding-ruled:` with the link to your ruling in a commit's message. |
| A cloud thread cannot find Masthead, or `claude plugin list` does not show it | The plugin is not on that machine. Check the setup script's output and `claude plugin list` in the thread. Fix the script, then start a new thread. |
| A cloud thread runs an older Masthead | Its saved machine predates the release. Change the setup script, which rebuilds the machine. |
| "Setup script failed" when a thread starts | The script exited with an error. End it with `exit 0` and report failures with a message instead. |
| A worker says its claim was lost | Normal: another worker took that task first. It picks the next ready one. |
| The go refuses because `landing` holds work of an issue you did not name | Name those issues too, or say go for the whole milestone. |
| The batch move stopped because main moved while the batch ran | Say the same go again. It brings main in and tests the two together. |
| A batch run is red | Do not rerun it. The foreman sends a helper to find the bad change, then hands it back to a worker on that issue. |
| A step says `gh` is needed | Install and sign in: `brew install gh`, then `gh auth login`. |
| A session stops because Korium does not answer | The memory option is on but Korium cannot be reached. Reconnect Korium, or turn the option off. |
| A thread looks stuck | Open it. It may be waiting on a permission prompt, which only you can answer. |

## Learn more

| Page | What it covers |
|---|---|
| [docs/a-day-with-masthead.md](docs/a-day-with-masthead.md) | Why we built it, and a full run told as one day |
| [docs/setup.md](docs/setup.md) | Every setup question and install option |
| [docs/cloud.md](docs/cloud.md) | Cloud threads in detail: a fuller setup script, fast fresh machines, how threads talk |
| [docs/work-graph.md](docs/work-graph.md) | The work map's files, statuses, commands, claims and briefs |
| [docs/batch-run-setup.md](docs/batch-run-setup.md) | Turning on the batch run, the GitHub App, and Gate changes |
| [docs/issues.md](docs/issues.md) | What an issue has to say, and moving issues between GitHub and Linear |
| [docs/checks.md](docs/checks.md) | Every check, what it refuses, and where it falls short |
| [docs/whats-new.md](docs/whats-new.md) | Every release's notes |
| [docs/architecture.md](docs/architecture.md) | How the plugin itself is built |
| [references/hosts.md](references/hosts.md) | What differs between the terminal, the desktop app and a Project |

### What's in the plugin

The skills under `skills/` are the written procedures Claude follows: `kickoff`
(the foreman), `work-on` (the worker), `review-design`, `review-issue`, `post-mortem`, `cleanup` (removes
a session's own worktree, containers, networks and branch once its work is safe, and for a foreman the workers of its run that are done), `github-issues`
(how the tracker is used), `linear-issues` (the same for Linear),
`migrate-issues`, `setup`, and the two Korium skills. `agents/` holds the
reviewer, the security reviewer, the database designer, the diagnoser, the reader
(a Haiku helper other agents start to read files, search or run tests), the issue
drafter (a Sonnet agent that writes issues from the issue template), and the
architecture reviewer and judge (the `adjudicator` agent) that setup sends once on
your existing code. `hooks/` holds the checks. `references/` holds the steps agents
follow, such as the pull request steps and the brief format.

To run every check's tests: `bash hooks/run-tests.sh`. To run only the suites that
read a file you changed: `bash hooks/run-tests.sh --since origin/main`. A change to
documents alone runs none.

Masthead is made by [Kyroco](https://kyroco.ai). It's the setup we run on our own
repositories every day. Apache 2.0.
