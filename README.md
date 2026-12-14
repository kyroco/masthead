# Masthead

Masthead is a plugin for [Claude Code](https://code.claude.com), Anthropic's AI
coding tool. You give it a list of things to build, as GitHub or Linear issues or a
whole milestone, and it builds them. A **foreman** session plans the work and
starts **worker** sessions that build, test and land each piece. Reviewers who
never saw the work being done check it before it lands. If you choose, one test
run then checks everything together before your main branch moves. You make only
the decisions that are yours to make.

It is for anyone who already uses Claude Code on a real codebase and wants to hand
it a list of work without watching over its shoulder: a solo developer or a team,
with issues in GitHub or in Linear.

Version 1.6.0. Made by [Kyroco](https://kyroco.ai). Apache 2.0.

## Contents

- [What's new](#whats-new)
- [What Masthead does](#what-masthead-does)
- [Words this page uses](#words-this-page-uses)
- [How work flows from issue to main](#how-work-flows-from-issue-to-main)
- [Quick start on your own computer](#quick-start-on-your-own-computer)
- [Run in the cloud with a Claude Code Project](#run-in-the-cloud-with-a-claude-code-project)
- [Planning a milestone: the roadmap and your yes](#planning-a-milestone-the-roadmap-and-your-yes)
- [The work map](#the-work-map)
- [Reviews and the batch run](#reviews-and-the-batch-run)
- [Commands and settings](#commands-and-settings)
- [The checks that keep the rules](#the-checks-that-keep-the-rules)
- [Troubleshooting](#troubleshooting)
- [Learn more](#learn-more)

## What's new

- **The worker writes its own code, and two reviewers check it** (1.6.0).
  A worker writes and tests its own code and SQL again, with no builders. Two
  reviewers read the finished change side by side, each scores what it finds
  from 1 to 10, and one merges the two lists. The worker fixes what both
  found and judges the rest by score; the same reviewer re-checks once, and
  the foreman, or you, settles what is still disputed. The foreman hands a red
  batch to one Haiku agent that runs the tests.
- **Workers start at medium effort, and Masthead's own tests check what you see** (1.4.0).
  The foreman starts each worker at medium and asks you, with a reason, before
  starting one at high. Every Haiku helper starts at high effort, and Explore
  runs only on Haiku at high effort. The files no longer quote a person or name
  real tracker issues.
- **The worker leads the issue, and Haiku builders write the code** (1.3.0).
  A worker plans its issue and cuts it into pieces. Each piece goes to a
  builder with a brief that names its files, the test that proves it, the rules
  it follows and what to leave alone; pieces that share no file and need
  nothing from each other are built at the same time. Readers run the tests. The worker checks each piece before it
  is committed, and writes code itself only for a fix or a change of a few
  lines. Verifiers now run on Haiku at high effort. The judge and the
  architecture reviewer stay on Opus at high effort.
- **Helpers start Haiku readers, and a builder takes handed-off work** (1.2.0).
  Every helper can start readers of its own on Haiku, the cheapest model, and
  no other agent. A worker can hand a piece of code, a test or a fix to the
  new builder, which changes only the files the worker names, holds no shell so
  it types no commit, has a reader run its tests, and reports what changed and
  what was run so the worker checks it before it lands.
- **A testing guide for workers** (1.1.0). Workers write tests by
  `references/test-examples.md`: check what someone can see, fold or delete a
  test something else covers, and prove a delete by a run. The verifier
  judges tests by the same principles.
- **Workers land through Landfall with no address or key** (1.0.1). Set
  `PROJECT_LANDFALL` to `on`, and a worker needs only the installed `landfall`
  program: it hands its work in on its own work branch and reads Landfall's
  answer there.
- **The database designer writes every query** (1.0.1). A worker never writes
  SQL: it asks the designer for each new or changed query and puts the
  designer's measured SQL in word for word.
- **Masthead 1.0: a code search answered from the index** (1.0.0). With the code
  index on, a search across your code for a name the index holds does not run:
  Claude gets the index's answer instead, each hit's file, line and caller count,
  and the call that lists every caller. Sending the same search again runs it.
  Elsewhere this moved the index's share of code searches from 27% to 79%.
- **Workers can ask the database designer for faster queries** (1.0.0). When a
  query is too slow, or a review flags one, the worker sends the designer an
  `Evaluate:` brief and gets back a measured faster version.
- **A roadmap before anything starts** (0.6.6). Before you are asked to approve a
  milestone, its work map is written and drawn as a roadmap in the milestone's
  description in Linear: who works on what, wave by wave, and what waits on what.
- **CD or Not CD, per milestone** (0.6.6). Each milestone says on its first line
  whether it can ship as its work lands (CD) or waits to go out whole (Not CD),
  with the reasons, for your yes.
- **The work map is back** (0.6.5). One small file per task, claims that git
  settles, and landings that take turns, so workers stop losing finished test runs
  to each other. With it, the foreman runs as many workers as there are ready
  tasks.
- **Run in the cloud.** The foreman and every worker can run as threads of a Claude
  Code Project, each on its own cloud machine. The setup is
  [below](#run-in-the-cloud-with-a-claude-code-project).

Full release notes: [docs/whats-new.md](docs/whats-new.md).

## What Masthead does

| It... | So that... |
|---|---|
| Checks every issue before work starts, fixes only what fails, and splits issues that are too big | No worker builds from a vague or wrong issue |
| Asks you only what the sources do not answer, one question at a time | Your time goes to real decisions, and each answer is saved on the issue |
| Plans the run and starts one worker per piece of work, many at once | A milestone is built in parallel, not one issue at a time |
| Has every piece proved by tests, then checked by reviewers who never saw it being built | A worker never grades its own work |
| Runs small checks before risky actions, such as a push with no passing tests or a read of a secret file | The rules hold even when a session forgets them |
| Optionally tests a whole batch of finished work together before main moves | Main only ever moves to code that passed as a whole |
| Optionally remembers what earlier sessions learned, with [Korium](https://kyroco.ai) | The next session does not repeat old mistakes |

The idea under all of it: a rule written in a prompt is a suggestion that fades
over a long session. A rule checked in front of the action holds. The story of why
we built it is in [docs/a-day-with-masthead.md](docs/a-day-with-masthead.md).

## Words this page uses

| Word | Meaning |
|---|---|
| **Session** | One conversation with Claude Code. In the cloud it is called a **thread**. |
| **Foreman** | The session that runs a milestone or a list of issues. You start it with `/kickoff`. It plans, starts workers, and brings you questions. It writes no code. |
| **Worker** | A session that does one piece of work: it writes the code and its tests, proves it, has it reviewed and lands it. It runs `/work-on` for that one piece. A worker the foreman starts runs it on its own. |
| **Reviewers** | Helper agents that check a worker's finished change without seeing its notes: two **reviewers** side by side on every change, and a **security reviewer** when needed. |
| **Reader** | A small helper that runs on Haiku, the cheapest model, at high effort. Every helper can start readers of its own to read files, search or run tests, and no other agent. |
| **Scenario** | One line of "Given this, When that, Then this is true" in an issue. Each one needs a test that proves it. |
| **Check** (or hook) | A small script Claude Code runs before or after an action. It lets the action through or refuses it with a reason. |
| **Milestone** | A set of issues that is useful to a customer together. |
| **Work map** (work graph) | The list of small tasks for a milestone, kept as files in your repository. |
| **Wave** | A group of tasks that can be built at the same time, because everything they wait on is done in earlier waves. |
| **`landing`** | A branch where finished work waits before it goes to main, if you use the batch run. |
| **Batch run** | One run of your CI tests on everything waiting on `landing`. Main moves only when it passes. |
| **Gate** | Your repository's CI workflow that runs the tests. |
| **CD** | Continuous delivery: work ships as soon as it lands and passes. |
| **Korium** | Kyroco's memory for AI agents. Optional. |

## How work flows from issue to main

```mermaid
flowchart TD
    A["Your issues or milestone"] --> B["Foreman reads and checks every issue"]
    B --> C["Questions only you can answer come to you"]
    C --> D["Plan and roadmap"]
    D --> E{"Your yes"}
    E --> F["Workers build in parallel, test first"]
    F --> G["Blind reviewers check each change"]
    G --> H{"Which way does the repo ship?"}
    H -->|"Pull request way"| I["One pull request per issue, then merge"]
    H -->|"Batch way"| J["Work lands on the landing branch"]
    J --> K{"You say go"}
    K --> L["One batch run tests it all"]
    L -->|"Green"| M["Main moves"]
    L -->|"Red"| N["Foreman names the bad change; its worker fixes it on top"]
    N --> K
    I --> M
```

In words:

1. **Read and check.** The foreman reads your project's brief and every issue with
   every comment. A small agent checks each issue against its sources and fixes
   only what fails. Big issues are split.
2. **Ask.** Anything the issue, the decision record, the docs and past answers do
   not settle comes to you, one question at a time, with a recommendation. Your
   answer goes onto the issue in your words.
3. **Plan.** The foreman says what it is about to do. For a Linear milestone with a
   work map, it draws the roadmap and waits for your yes.
4. **Build.** Each worker gets its own copy of the repository and a branch, and
   writes the code and its tests itself. A bug is fixed test first: the
   failing test in its own commit, then the fix.
5. **Review.** Two reviewers who never saw the work check it side by side and
   score each finding. The worker fixes what both found and judges the rest
   by score, and the same reviewer checks the fixes once. What is still
   disputed goes to the foreman, which decides or asks you.
6. **Ship.** By default each issue becomes one pull request. If you chose the
   batch run, finished work waits on `landing` until you say go.

There are two ways to ship. Setup asks which one you want.

| | Pull request way (default) | Batch way (optional) |
|---|---|---|
| Where finished work goes | One pull request per issue | Commits land on the `landing` branch |
| When it is tested together | CI on each pull request | One batch run when you say go |
| When main moves | Each merge | Once, when the batch run is green |
| Work map and unlimited workers | No | Yes |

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

## Run in the cloud with a Claude Code Project

A [Claude Code Project](https://code.claude.com/docs/en/claude-projects) is one
ongoing conversation in the Claude desktop app (or at claude.ai/code) where Claude
starts **threads** to do the work. Each thread is a separate session on its own
cloud machine. Masthead runs the foreman as one thread and each worker as another,
so your own computer is not the limit: with a work map, the foreman starts as many
workers as there are ready tasks.

You can open any thread and talk to it. A worker's thread stays open until its
work reaches main, so if a batch run finds its change broken, the fix goes back to
the same thread.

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

## Planning a milestone: the roadmap and your yes

This applies to repositories whose issues live in Linear. Before any worker starts
on a milestone, whoever plans it writes three things into the milestone's
description, and nothing starts until you approve them.

1. **Two answers, each with its reasons.**
   - "At the end of this, can it go to production?" If no, the milestone changes
     before anyone builds.
   - "Could any part of this ship alone?" If yes, the milestone is split, so each
     part is its own. A milestone is the smallest set of work that is useful to a
     customer together.
2. **CD or Not CD, as the first line.** CD means the work ships as it lands. Not CD
   means it is tested but waits, and goes out whole on your go. A **stop** is one
   box on the roadmap below. The planner asks, in order:
   1. Can each stop ship as soon as its batch is green, wave by wave? Then CD by
      stop.
   2. If not, can each whole issue ship once all its stops are done? Then CD by
      issue.
   3. Only if neither works: Not CD, with the reason.

   Only milestones are marked, never projects.
3. **The roadmap.** The milestone's work map, drawn as a left-to-right flowchart in
   the milestone's description (never in a comment):
   - a coral circle at the start for your yes, and one at the end for the green
     batch and your go;
   - one column per wave, titled with how many workers it uses;
   - one color per line of work;
   - each stop in plain words: its line of work, what it does, and its issue;
   - arrows for what waits on what.

A small example:

```mermaid
flowchart LR
  yes(("Your yes<br/>on this roadmap")):::you
  subgraph W1["Wave 1 · 1 worker"]
    a1["Approvers<br/>The approver role<br/>APP-53"]:::appr
  end
  subgraph W2["Wave 2 · 1 worker"]
    l1["Legal flags<br/>A flag reaches Legal<br/>APP-54"]:::legal
  end
  done(("Batch green,<br/>then your go")):::you
  yes --> a1 --> l1 --> done
  classDef you fill:#ff6f59,stroke:#b8412f,color:#fff
  classDef appr fill:#ffffff,stroke:#00463c,color:#10201c
  classDef legal fill:#d6effd,stroke:#2b8bc4,color:#10201c
```

You approve the answers and the roadmap the way you would approve a mockup. Your
yes is quoted under the answers. No worker starts on a milestone whose description
lacks the answers, the roadmap or your quoted yes.

## The work map

Every agent session starts with no memory of the last one. Without help, each
worker rebuilds the picture from the issue, its comments, the docs and the code.
The work map (the code calls it the work graph) keeps the state of the work in
your repository instead, as small files next to the code. It lands with the code,
so the map and the code always agree.

### Why it matters

- **No limit on workers.** Nobody hands out work. Each worker claims a ready task
  for itself, so the foreman can run as many workers as there are ready tasks.
- **No two workers build the same task.** A worker claims a task by pushing a small
  claim file. If two reach for the same task, git refuses the second push and that
  worker picks another.
- **Nobody can redefine "done".** Agents cannot delete a task or change the check
  that says when it passes. Masthead's check before every push refuses it, and so
  does the go.
- **Work starts as soon as it can.** A task becomes ready the moment everything it
  waits on has landed. Nobody has to notice.
- **A fresh session gets a brief.** When a worker claims a task, it builds a short
  brief from Korium: your past decisions, past failures, and the code nearby. The
  brief is never committed.

### Task statuses

| Status | Meaning |
|---|---|
| ready | Nothing it waits on is unfinished, and nobody holds it |
| claimed | A worker holds it |
| waiting | Something it needs is not done yet |
| done | Its check passed and the work landed |
| dropped | It will not be built. A task is never deleted, only dropped, with a reason. |

Agents may add, split and link tasks freely: work found along the way is added and
linked back to the task that found it. The work map is used only in the batch way.
File layout, commands, the brief and how landings take turns are in
[docs/work-graph.md](docs/work-graph.md).

## Reviews and the batch run

### Who reviews a change

| Reviewer | When | What it asks |
|---|---|---|
| Reviewer | Two, side by side, every change | Is each scenario true in every state production can reach, and does a test prove it? Does the change keep to your decision record, architecture doc and principles? Is each query measured, and are the tests real? |
| Security reviewer | When the change touches sign-in, secrets or input from outside | Does it break your repository's security rules? |

The reviewers see the code, never the worker's notes, and score each finding
from 1 to 10. None of them can edit files with Claude's editing tools. The
worker fixes every finding both reviewers found, fixes or answers with a line
of code each finding only one found and scored 8 or more, and drops one only
one found and scored under 8. The same reviewer checks that once; a landing
is refused while a finding it still upholds has neither a fix nor the
foreman's ruling. No issue is ever filed from a review. Every detail is in
[docs/a-day-with-masthead.md](docs/a-day-with-masthead.md#blind-review).

The worker writes its own SQL, and the database designer measures every new
or changed query on a large copy of the data (an `Evaluate:` brief) before the
review, writing a faster version of any that needs one. A change that adds or
changes a migration also gets the designer's review, which holds the tables to
the measured design.

### The batch run (optional)

In the batch way, finished work piles up on the `landing` branch. That waiting
work is called the **pile**. A push there costs nothing and starts nothing.

1. **You say go**, for a milestone, or for a set of issues you name.
2. **One run of your Gate** tests everything on the pile. A pile that changes only
   documents skips the Gate. The same code is never tested twice.
3. **Green:** main moves to the pile, through a GitHub App you own, and the issues
   it carried are closed. You are told the run's billed GitHub minutes.
4. **Red:** nothing is rerun on GitHub. The foreman reads the failed run's log,
   runs the one failing test on your computer or a cloud machine, and names the
   change that broke it. That change's worker fixes it on top. Nothing is taken off
   `landing`.

An urgent fix uses its own pile, the `hotfix` branch, which goes to main without
waiting for a go. Setup walks you through turning the batch run on, the GitHub App
and any changes your Gate needs: [docs/batch-run-setup.md](docs/batch-run-setup.md).

## Commands and settings

### Commands

| Command | What it does |
|---|---|
| `/masthead:setup` | Sets Masthead up for this repository. Run again to change an answer. |
| `/work-on #123` or `/work-on DEF-12` | Works one issue with you as the foreman. The worker says what it will build and waits for your go. A worker a foreman started runs `/work-on` on its own, so you never type it there. |
| `/kickoff milestone 4`, a project name, or several issues | Runs that work with this session as the foreman. Only you can start it. |
| `/kickoff` | Starts a foreman and asks what to run. |
| `/masthead:analyze-issues` | Checks a milestone, project or list of issues against their sources before any are built. The foreman runs it for you. |
| `/masthead:review-design` | Checks a decision record, its architecture doc and its mockups against each other and the code, before issues are written. |
| `/masthead:migrate-issues` | Moves a set of issues from GitHub to Linear or back. It shows the plan and writes nothing until you say yes. See [docs/issues.md](docs/issues.md). |
| `/plugin configure masthead@masthead` | Changes an install option. |
| `claude plugin uninstall masthead@masthead` | Removes Masthead. The settings file and push check script setup wrote are yours to delete. |

### Install options

| Option | Default | What it does |
|---|---|---|
| Connect Korium memory | off | Each session searches what earlier sessions learned before its first change, and saves what it learned at the end. Needs a Korium account; there is a free plan. |
| Keep a code index in Korium | off | Lets Claude ask a code index before it searches the files, and answers a search across the code for a name the index holds from the index instead of running it; the same search sent again runs. Needs Korium memory on and `korium-cli`. The names and structure of your code go to your Korium account. |
| Keep AI attribution out of commits | on | Refuses a commit message or pull request body with an AI co-author line, a session link or a generated-with footer. |
| Start a helper that names no model on Opus at medium effort | off | A helper agent sent with no model, whose file names none, runs on Opus at medium effort instead of this session's model and effort. A model named on the call or in the helper's file holds. Claude Code's built-in Explore helper is refused unless it is sent on Haiku at high effort, whether this option is on or off. |

In a cloud setup script, the same options are `korium`, `code_index`,
`strict_commits` and `haiku_default`.

### Repository settings

Setup writes these into the `env` block of `.claude/settings.json`. You can also
edit them by hand.

| Setting | What it is |
|---|---|
| `PROJECT_PUSH_CHECK` | The script that runs your tests before a push, such as `.claude/push-check.sh` |
| `PROJECT_LANDFALL` | `on` when this repository lands through Landfall. With it set, workers build in the folder Landfall gives them, run checks through it and hand their work in on their own work branch, with no push of their own, no line, and no server address, name or key |
| `ISSUE_TRACKER` | `github` or `linear` |
| `LINEAR_TEAM_KEY` | Your Linear team's key, such as `APP` |
| `ADR_DIR` | The folder of decision records, such as `docs/adr` |
| `ARCHITECTURE_DOC` | Your architecture doc, such as `docs/architecture.md` |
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
graph's files, such as your own work rebased onto a claim, keeps the pass and
is not tested again. The script setup writes does both.

The batch run keeps its own facts in `.claude/gate.json`, which setup writes.

## The checks that keep the rules

About two dozen small checks run underneath every session. You don't see them unless
one says no, and when it does, it says why and what to do instead. A few of them:

- No session reads a secret file, such as `.env` or a key, not even to check it.
- No push goes out until your tests passed on that exact commit, once setup
  knows your test command.
- No force push, hard reset or other step that throws work away.
- Reviewers cannot edit files with Claude's editing tools, and their shells run
  only a short list of command shapes.
- No issue edit drops a line quoted as yours.

**What Masthead never does:**

- Send anything anywhere. There's no telemetry. The only network use is the
  Korium memory, and only if you connect it; the code index is a second switch,
  off unless you turn it on.
- Change your code on its own. The checks refuse actions; they don't take them.
- Read a secret file, not even to check it.
- Touch your git history. No co-author trailers, no footers.

Every check, what it refuses, and where it falls short:
[docs/checks.md](docs/checks.md).

## Troubleshooting

| What you see | What to do |
|---|---|
| A push is refused because the tests have not passed on this commit | Run your push check (setup's default is `bash .claude/push-check.sh`), then push the same commit. |
| A cloud thread cannot find Masthead, or `claude plugin list` does not show it | The plugin is not on that machine. Check the setup script's output and `claude plugin list` in the thread. Fix the script, then start a new thread. |
| A cloud thread runs an older Masthead | Its saved machine predates the release. Change the setup script, which rebuilds the machine. |
| "Setup script failed" when a thread starts | The script exited with an error. End it with `exit 0` and report failures with a message instead. |
| A push to `landing` is refused because another worker landed first | Fetch, rebase onto `origin/landing`, run the check again and push. Never merge the landing branch in. |
| A worker says its claim was lost | Normal: another worker took that task first. It picks the next ready one. |
| The go refuses because `landing` holds work of an issue you did not name | Name those issues too, or say go for the whole milestone. |
| The batch move stopped because main moved while the batch ran | Say the same go again. It brings main in and tests the two together. |
| A batch run is red | Do not rerun it. The foreman reads the log, finds the bad change and hands it back to its worker. |
| A step says `gh` is needed | Install and sign in: `brew install gh`, then `gh auth login`. |
| A session stops because Korium does not answer | The memory option is on but Korium cannot be reached. Reconnect Korium, or turn the option off. |
| A thread looks stuck | Open it. It may be waiting on a permission prompt, which only you can answer. |

## Learn more

| Page | What it covers |
|---|---|
| [docs/a-day-with-masthead.md](docs/a-day-with-masthead.md) | Why we built it, and a full run told as one day |
| [docs/setup.md](docs/setup.md) | Every setup question and install option |
| [docs/cloud.md](docs/cloud.md) | Cloud threads in detail: a fuller setup script, fast fresh machines, how threads talk |
| [docs/work-graph.md](docs/work-graph.md) | The work map's files, commands, claims, turns and briefs |
| [docs/batch-run-setup.md](docs/batch-run-setup.md) | Turning on the batch run, the GitHub App, and Gate changes |
| [docs/issues.md](docs/issues.md) | What an issue has to say, and moving issues between GitHub and Linear |
| [docs/checks.md](docs/checks.md) | Every check, what it refuses, and where it falls short |
| [docs/whats-new.md](docs/whats-new.md) | Earlier release notes |
| [docs/architecture.md](docs/architecture.md) | How the plugin itself is built |
| [references/hosts.md](references/hosts.md) | What differs between the terminal, the desktop app and a Project |

### What's in the plugin

The skills under `skills/` are the written procedures Claude follows: `kickoff`
(the foreman), `work-on` (the worker), `review-design`, `analyze-issues`, `github-issues`
(how the tracker is used), `linear-issues` (the same for Linear),
`migrate-issues`, `setup`, and the two Korium skills. `agents/` holds the
reviewer, the security reviewer, the architecture reviewer and the judge (the
`adjudicator` agent) that setup sends on existing code, the diagnoser, the
database designer and the reader. `hooks/` holds the checks.
`references/` holds the steps agents follow, such as the pull request steps and
the brief format.

To run every check's tests: `bash hooks/run-tests.sh`. To run only the suites that
read a file you changed: `bash hooks/run-tests.sh --since origin/main`. A change to
documents alone runs none.

Masthead is made by [Kyroco](https://kyroco.ai). It's the setup we run on our own
repositories every day. Apache 2.0.
