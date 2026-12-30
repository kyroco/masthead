# What's new

What changed in each release of Masthead, newest first. The version you have is in
`.claude-plugin/plugin.json`. Back to the [README](../README.md).

## 2.0.16

For everyone.

| Change | What it means for you |
|---|---|
| One set of testing principles | Principles 0 to 8 in `references/test-examples.md` are now the only testing principles. Each is written in full sentences, with good and bad examples. Lines elsewhere in Masthead that repeated or contradicted them are gone. |
| A principle wins over your test document | The document `TEST_DOC` names can still add facts, such as commands, database logins and labels. If it disagrees with a principle, workers follow the principle. Since 2.0.14 its rules had counted beside Masthead's. Now a testing rule of your own that disagrees with a principle no longer holds, wherever you write it. |
| No test checks words | A worker writes no test for the words on a page, in an email, in an error message or in a document, and the reviewers do not ask for one. An issue no longer lists a document or its words under **What must still be true**. |
| Mocks stand in for outside services | A test may mock a service such as Stripe, and never your own code. |
| A worker claims a test its landing broke from the branch that landed | Only with a Landfall newer than 1.2.1. That lets the worker take the fix over from Landfall's own supervising agent. On 1.2.1 a worker is still told that agent holds it, as before. |

Not yet proven: no worker has written a test, and no reviewer has judged one, by the new principles yet. No claim of this kind has been made against a real Landfall server. Tests you already have that check words are not changed.

## 2.0.15

For anyone whose issues live in Linear.

| Change | What it means for you |
|---|---|
| A worker shows it read everything before its first commit | It reads the whole project description, the issue, every comment and your test document, then posts a "Read before building" comment on the issue: the line that matters most from each, and what it means for the build. Until then its commit is refused, and the refusal names what is missing. On GitHub issues the steps are the same, with no refusal. |
| `TEST_DOC` names your test document | Add it to the `env` block of your repository's `.claude/settings.json`, such as `"TEST_DOC": "docs/testing.md"`. Without it, the check does not cover your test document. |
| The code search comes before the build | A worker checks that `code_locate` and `code_links` are loaded, follows the code it will change to its tests, and lists those tests in the same comment. Before it hands in it runs them, and adds the tests of any code it had not planned to change. |

The check sees that the text was asked for whole and that the comment is there. It cannot tell a good comment from an empty one. `MASTHEAD_READ_FIRST_GATE=off` turns it off.

Not yet proven: no worker has run with this check on a real issue yet.

## 2.0.14

For everyone. If your sessions run in the cloud, update to get your reviewers back on the code index.

| Change | What it means for you |
|---|---|
| Reviewers reach Korium in cloud sessions | A cloud session names the connector `Korium`, and an agent's tool list is matched letter for letter, so the reviewers, the database designer and the other helpers started with no Korium tools. Their lists now hold that name too. The blind reviewers still search no memory. |
| A worker finds its tests with `code_locate` and `code_links` | Both come with the Korium connector, so nothing has to be installed. A worker uses a text search only for what the index does not link or when it does not answer, and its record lists the index searches it ran. |
| Nobody indexes a worker's branch | Korium indexes the branches a person picks, and a search from any other branch reads the primary. The steps that told a worker, a reviewer's sender or `/cleanup` to make or delete an index of a work branch are gone. |
| On Linear, the brief is the project's description | A worker reads it in step 2, and the reviewers' brief quotes it, where both used to say the README. On GitHub it is still the README. |
| Your repository's test rules count | Before it writes a test, a worker reads the test document your `CLAUDE.md` names, beside Masthead's own five rules. |

Not yet proven: no reviewer or designer has run in a cloud session with the new lists yet.

## 2.0.13

For anyone who lands through Landfall. Update to this before or along with Landfall 1.1.1.

| Change | What it means for you |
|---|---|
| Masthead reads the note Landfall 1.1.1 writes | Landfall's note on a checked landing now begins "Checked by Landfall after" in place of "Checked by Landfall's check agent after". Masthead reads both, so notes on older landings still work. |

## 2.0.12

For everyone.

| Change | What it means for you |
|---|---|
| A leftover test file is gone | `landfall-proof.txt`, one line a Landfall test left at the top of the plugin in 2.0.11, is removed. Nothing read it. |

## 2.0.11

For everyone. Read this before you upgrade a repository that runs the batch run or lands on a `landing` branch.

| Change | What it means for you |
|---|---|
| Two ways to ship, and you choose | By pull request, each worker opens one reviewed pull request per issue and the foreman queues it to merge. This is the default, and it is unchanged. Through [Landfall](https://github.com/kyroco/landfall), with `PROJECT_LANDFALL` set to `on`, each worker hands in its own work branch with git and Landfall lands it on `main`. `/masthead:setup` asks which way, where it asked about the Gate. |
| The `landing` branch and the batch run are gone | For everyone. There is no go, no Gate run on a pile, and no batch setup. `batch-go.py`, `batch-issues.py`, `red-run.py`, the `masthead-batch.yml` starter and `.claude/gate.json` are removed, and so is the batch run's setup page. `PROJECT_LANDFALL_BRANCH` no longer exists, so remove it from your settings: Landfall always lands on `main`. Coming from the batch run, run a last batch before you upgrade, then delete the ruleset that locks main to the batch App, or Landfall cannot land. Start Landfall's own server on `main`. |
| The foreman's job is smaller | It reads the issues and the brief, tells you the plan as a short list, and on your go starts a worker on every issue that can start. It does not ask how many workers to run. If you name a limit, it keeps to it. It brings you questions one at a time, starts what each finished issue unblocked, closes a parent issue once its pieces are done, and reports at the end. In the pull request way it still queues each pull request. In the Landfall way it accepts no landing and reads no check. |
| The worker reads Landfall's note on its own landing | In the Landfall way. After Landfall lands its work, the worker reads the first line of Landfall's note on that landing with `hand-in.py check`. It waits only while the note says the check has not finished, and fixes any test its landing broke. Only then does it set its issue Done, clean up and report. A worker, never the foreman, claims or closes a red. Landfall marks a red fixed once its test passes on a later landing. |
| One file for the worker | The worker's steps are one numbered list in `skills/work-on/worker.md`, with the review steps inside it. `pull-request-way.md` beside it holds the steps that differ by pull request. The foreman and the worker both read `references/conduct.md` first, which says to be careful and steady and to write short, plain messages. |
| A failed rerun of the push check clears the earlier pass | The push check script setup writes clears its last pass before it runs again. A run that fails leaves no pass behind, so a push after it is refused until the tests pass. |
| A hand-in is checked for review items | The push check refuses a Landfall hand-in while an item the reviewer still upholds has neither a `Finding-fixed:` nor a `Finding-ruled:` line in a commit message, as it already did for a pull request. In a repository that ships through Landfall, an agent's own push to `main` is refused. |
| A hand-in is checked against the architecture doc | A hand-in is refused when a decision record in it says it diverges from the architecture doc and the same hand-in leaves the doc unchanged. Before, only a pull request was checked for this. |
| The work map lives on `main` | `graph.py defer` and `graph.py resume` push nothing now. They change the files in the checkout, and the foreman commits them on a work branch and ships that branch the way the repository ships. |

## 2.0.10

For everyone whose issues Masthead writes.

| Change | What it means for you |
|---|---|
| An issue says what must still be true | A new section, What must still be true, comes before Scenarios. It lists what your product already does that the change could break, with the test found for each. It never claims a test is missing, since a search cannot show that. |
| Scenarios hold only what is new | Each scenario becomes a test, so a scenario for something you already have became a test you already have. Now only something new, or a new way to fail, is a scenario. |
| Workers extend the tests you have | Before changing the code, the worker finds the test that would catch a break in each of those lines, and extends the closest one when none would. The reviewers then ask of each line: if this change broke this, which test would fail? |
| Labeled tests are a switch, off by default | If your project labels its tests with the function each one checks, as [Pluck](https://hex.pm/packages/pluck) does for Elixir, set `PROJECT_TEST_LABELS` to `on`. The drafter and the worker then ask for the labeled tests first, and the worker labels each new test. When the worker says a test needs no label, a reviewer checks the reason, and a disagreement comes to you. Leave the setting out and nothing asks for labels. |

Not yet proven: no issue written this way has been built yet.

## 2.0.9

For everyone who installs Masthead.

| Change | What it means for you |
|---|---|
| You only ever get a released version | Installs and updates used to take whatever was on main. They now take the last release, and a release goes out only after every test passes on that exact commit. You install and update the same way as before. |

## 2.0.8

For anyone whose repository lands through Landfall.

| Change | What it means for you |
|---|---|
| Landfall can land straight on main | Set `PROJECT_LANDFALL_BRANCH` to `main` and there is no `landing` branch and no batch run. Workers build from main, an agent's own push to main is refused, and a batch go starts nothing. Main can then be briefly broken, so your own workflow must run the full tests before a deploy. Coming from the batch run, first run a last batch, then delete the ruleset that locks main to the batch App, or Landfall cannot land. Leave it out and nothing changes. |
| An old failure is told apart from a new one | Landfall now runs a failed test again to see whose break it is. `hand-in.py check` reads that: it names a test that was already failing or passed the second time, and says when a fix that landed did not work. |

Not yet proven: no repository has run with Landfall landing on main yet.

## 2.0.7

For anyone who uses Korium memory in a terminal, or opens repositories other people wrote.

| Change | What it means for you |
|---|---|
| Korium's questions are answered for you | Some Korium tools ask before they finish, such as what kind a file is. In a terminal that box stopped an agent until you came back. Masthead now carries Korium's own script that answers it. Shares, merges and corrections the agent asked for go ahead. A delete, a move or an unshare by search words is canceled, though Korium lets the agent confirm a move with a second call. |
| It needs no setup | It is on when Korium memory is on, and updates with Masthead. If you added the script to your own settings by hand, remove that entry, so an old copy does not answer too. Keep it if your Korium connection has another name: Masthead answers only for `korium`, `Korium` or the claude.ai connector. |
| You can have the boxes back | Set `MASTHEAD_KORIUM_QUESTIONS` to `off` in `~/.claude/settings.json`. The desktop app always shows them. |
| A cloned repository cannot turn a check off in disguise | Masthead ignores off switches a repository commits. It missed one in a personal settings file committed in another letter case or behind a linked folder, and one in a file it could not read. Your own file, which git does not track, still holds. |

## 2.0.6

For anyone whose issues live in Linear, or who reaches Korium through claude.ai.

| Change | What it means for you |
|---|---|
| Linear's new calls | Linear's connector renamed its calls on December 21, 2026 (`RetrieveEntities`, `UpdateIssue` and `PostComment`, where it had `get_issue`, `save_issue` and `save_comment`). Reviewers and the database designer hold the new ones, and every skill names them. The older names still work for a connector that has them. |
| The checks watch the new calls | An edit that drops a line quoted as yours is refused through `UpdateIssue`, sent whole or as a patch. The designer's limits hold on the new calls too. |
| Agents reach Korium through claude.ai again | The connector's name now has a capital K, and an agent's tool list is matched letter for letter, so agents started with no Korium at all. Both spellings are listed. |
| Bulk saves to Korium are checked | `korium_hydrate` became `korium_import_files`, beside a new `korium_file_upload`. Both meet the search-first check and the web marker check, and a reader may use neither. |
| Done after a landing | One page said to set In Review after Landfall lands the work. It says Done, as the others do. |

Not yet proven: no reviewer or designer has run with the new lists yet.

## 2.0.5

For the database designer.

| Change | What it means for you |
|---|---|
| She writes her design onto the issue | In a design or an evaluation the designer can save the issue's `Database design` section and add comments with her measurements, in Linear and through the GitHub connector. Before, she could only read the tracker, so her design reached the issue when another agent retyped it. |
| The limits are held by a check, not by her page alone | In a review she writes nothing to the issue, since the issue is what she judges the change by. In any job she files no new issue, moves no status, changes or deletes no comment already there, and through the GitHub connector writes to no repository but the one the session works in. Each of those is refused by the designer gate. |
| A reviewing designer stays a reviewer | A helper's refused brief could leave "design" recorded for the session, which let a designer sent to review run database programs. Only the session itself records a designer's job now. |

On GitHub with only `gh` signed in and no connector, she still cannot save
to the issue: she gives the design in her answer and you or the foreman post
it. A `gh` route was built and taken out, because a shell command can be
pointed at another repository from outside its own words.

Not yet proven: no designer has written to an issue under these rules yet.
Whether a designer session that is already running gains the new calls when
its plugins reload, or only a new session does, was not checked. In Linear
nothing holds her to one issue: a save can reach any issue in your
workspace, not only the one in her brief. The gate refuses a save
that sets a status; whether another field, such as marking an issue a
duplicate, moves a status as a side effect was not checked. No test checks that the
tool names on an agent's list are real. The last security fix was tested but
not read again by a reviewer, and the security scan read no file, because
this repository has no rule pack for it.

## 2.0.4

For a repository that ships the Landfall way, with Landfall 0.3.13 or newer.

| Change | What it means for you |
|---|---|
| A red closed as false is read as closed | Landfall 0.3.13 lets a red that was never a real failure, such as a check that could not start, be closed as false. Each red now says who closed it and why. Masthead read only whether a red was fixed, so a closed red still showed as open and was handed to workers. `hand-in.py reds`, and the reds shown after a hand-in, now leave a closed red out. |
| A foreman can close a false red | `hand-in.py close <red> "<one sentence saying why it was never a real failure>"`, then `git push origin <its branch>` and `hand-in.py answer`. The foreman does this from its release branch, and only once you say so. The answer says it is closed, that a landing fixed it first, or why Landfall refused. The same check failing again opens a new red. |
| A claim on a closed red is told why | A worker that claims a red someone closed is told who closed it and why, and that there is nothing to fix. |

A red that was a real failure is not closed: it is fixed, by a worker that
claims it. Landfall has no way yet to mark a real red fixed after the fact.

Not yet proven: no close has been run against a real Landfall server; the
commit and the answers follow Landfall's own documents. The security scan
read no file, because this repository has no rule pack for it.

## 2.0.3

For the database designer.

| Change | What it means for you |
|---|---|
| A designer you talk to yourself can do a design | A database designer started as a session of her own, so you can talk to her, was sent no brief, so the gate recorded no job and refused her `psql` as if she were reviewing. Her job is now the opening of the first message of her session: `Design:` or `Evaluate:` on its first line lets her run `psql`, `pg_restore`, `createdb` and `dropdb`, as a designer sent by a worker already could. |
| She can list containers | In any job she may run the docker commands that only list or show: `docker ps`, `images`, `logs`, `port`, `version`, `info`, and `docker compose ps`, `ls`, `logs`, `images`, `port`, `top`, `version`. Before, every docker command was refused, so she could not find the database she was told to measure on. |
| She can start and stop the copy she measures on | In a design or an evaluation she may `docker start`, `stop` and `restart` a container that exists, and the same three under `docker compose`, each written plainly as the first thing in its command. |

She makes no container: `docker run` and `docker compose up` stay refused,
because a compose file can ask for any image with any mount. When the copy
does not exist yet, someone else makes it and she starts it. `docker inspect`
and `docker compose config` stay refused too, since both can print a
container's passwords. No other reviewer gains a docker command.

Not yet proven: the gate tells a designer who is the session itself from one
sent as a helper by a field Claude Code leaves out for the first and sets for
the second. One real session agrees, and Claude Code's documents were not
checked; if it is set for both, she is still refused. The last round of fixes
to the docker rule was tested but not read again by a reviewer. The security scan read no file, because this
repository has no rule pack for it. A session already running keeps the
version it started with, so a designer started before the update is still
refused. The docker rule is a rail, not a wall: her shell can already run
the project's tests, which run the project's code.

## 2.0.2

| Change | What it means for you |
|---|---|
| A foreman's cleanup ends the workers that are done | Tell a foreman to clean up, with `/masthead:cleanup` or in words, and it now also ends each worker of its run that has told it "cleaned up" and got no work since. In the terminal that is `claude rm <id>`, which takes the session off the list and deletes its worktree and its own folder, `$CLAUDE_JOB_DIR`; the conversation is kept. In the desktop app the worker is archived, and in a Project its thread is told the run is over. A worker still working, cleaning up or waiting on you is left, and so is one the host refuses to end: nothing is forced. Before this, finished workers stayed until you asked for them to be removed, and one run left 17 GB behind. |
| A worker leaves its session's own folder alone | A background session keeps scratch files under `$CLAUDE_JOB_DIR`. A worker's cleanup no longer tries to delete anything there, since it goes when the session is removed. |

Seen since: on a real run, `claude rm` removed nine finished workers with
their own folders and the worktrees they had made, and freed 11 GB. Not yet
proven: in the desktop app, a cleanup
in the middle of a run archives idle workers the run would have reused, so
the next issue waits for you to start a session. The delete guard is not
changed: a worker that empties a folder in the middle of its work is still
refused unless it is a build folder or sits under `/tmp` or `$TMPDIR`.

## 2.0.1

For a repository that ships the Landfall way. Nothing changes in the pull
request way.

| Change | What it means for you |
|---|---|
| A worker picks its tests from the code index | Before it hands in, a worker follows the Korium code index from what it changed to the tests that reach it, adds the tests of a changed file that is not code and of behavior it changed on purpose, and runs those and no others. There is still no full run and no receipt before a hand-in. Its record lists what it changed, the tests the index named and the tests it ran. |
| A landing's check goes back to its worker | Landfall checks each landing itself, some minutes later. `hand-in.py check <landing commit>` reads the result: passed, failed with each failed line, not checked, or unread. The foreman reads it when a worker reports and before a batch. A failed check reopens the issue and goes once to the worker whose landing broke the test. An issue is still set Done when it lands. |
| A fixed red closes | Landfall marks a red fixed only when work lands from the branch that claimed it. A worker now claims the red it fixes, on a branch made for that fix: `hand-in.py claim <red>`, push, `hand-in.py answer`. A foreman lets go of the reds a worker that ended still holds with `hand-in.py release <branch>`. |
| You see what a red printed | `hand-in.py reds` lists every open red with who holds it, the landings it came after and the end of what it printed, so a check that could not start (no database, the wrong folder) is seen for what it is and given to no worker. It says so when the reds could not be read. |
| The batch starter's comments are one sentence each | The starter file setup writes, `.github/workflows/masthead-batch.yml`, had comment blocks of four, two and two sentences, which failed a repository that checks its comments. Every repository set up before 2.0.1 holds the old file, whether or not anyone edited it, so after you update, `batch.py check` says the starter differs from what setup writes, `/masthead:setup` shows the batch run as not in place, and `batch.py lock` refuses. Run `python3 <plugin>/skills/setup/batch.py write` there and land the file to clear all three. A batch go still works in the meantime. |

Not yet proven: no claim or release has been run against a real Landfall
server, no worker has yet chosen its tests from the code index under these
steps, and a failed check has been read only from notes written in
Landfall 0.3.9's shape, not from a real failed landing. A red is now
claimed and fixed on a branch named for the fix, such as `def-12-red-3`, and
a foreman releases from a branch of its own: whether a Claude Code Project
session may push a second branch name is not settled, so a red fix or a
release from the cloud may be refused. The new starter's comments were
counted by the rule of the one repository whose check failed on the old
ones; that repository's check has not been run on the new file. Until
Landfall 0.3.10, a passed check of a landing that came on top of other new
work ran only the tests the two changes share.

## 2.0.0

A repository ships one of two ways: the pull request way, or the Landfall way.
In the Landfall way you need [Landfall](https://github.com/kyroco/landfall) 0.3.7
or later. In the pull request way
you need no Landfall at all.

| Change | What it means for you |
|---|---|
| Two ways to ship | Each issue becomes one pull request, or Landfall lands it on `landing`. The turns are gone. A repository that set up the batch run but has no Landfall ships the pull request way. |
| Hand in with git alone | In the Landfall way a worker hands in with three commands: `hand-in.py commit`, a plain `git push` of its own work branch, and `hand-in.py answer`. There is no helper, no `landfall` program to run and no folder under `~/landfall`. It works the same in the terminal, the desktop app and a Claude Code Project thread. This replaces the 1.8.0 helper, `landfall done` and `/cleanup` stopping the helper. |
| A landing ends an issue's work | When Landfall lands the work, the worker posts the change's record on the issue, sets it Done and cleans up at once. No batch run is started or waited on for a run of issues. |
| The batch run starts only on your go | You say go before a deploy to dev. A green run moves main. A red run reopens the issue it names, and a worker fixes it on top. |
| No push to `landing` | In a repository that ships through Landfall, a `git push` to `landing` that an agent types is refused before any test runs, with what to do instead. The foreman's go and its work map steps that move tasks to another milestone still write to `landing` themselves. |
| The work map in every way of shipping | In a Landfall repository a worker claims a task by pushing its own task branch, `item-<item>`, and never pushes the shared branch to claim. |
| No hotfix pile | `batch-go.py` has no `--hotfix`, and setup opens the `masthead-batch` environment to `landing` only. |
| A repository set up before 2.0.0 | Its `masthead-batch` environment still lets `hotfix` use it. `batch.py check`, which `/masthead:setup` runs, reports it, and `python3 <plugin>/skills/setup/batch.py environment`, or saying yes to that step in `/masthead:setup`, takes it away. The batch workflows refuse `hotfix` either way. |

Not yet proven: the new hand-in has not been run from a real Claude Code
Project thread, and no work map claim or release has been made from one.

## 1.8.1

| Change | What it means for you |
|---|---|
| A worker's branch is the issue key alone | A Linear worker's branch is the key in lowercase, such as `kor-983`, in place of Linear's long suggested name, so its Landfall folder is `~/landfall/kor-983`. Linear still links the branch and its commits to the issue. A GitHub worker's branch is `issue-1418`, and a work-graph item's is `item-<item>`. |

## 1.8.0

| Change | What it means for you |
|---|---|
| The agent picks and runs its own tests | In a repository that lands through Landfall, the worker decides which tests its change can affect, runs them itself, and writes which ones and why in its record. It never runs `landfall check` of every check or the repository's push check. |
| A hand-in skips the full push check | The push gate lets a `landfall: hand in` push of the agent's own work branch through with no push-check receipt. A push to `landing`, `main` or `hotfix`, or of any other commit, still needs it. |
| `landfall done` hands in once | The Landfall steps match Landfall 0.3: one hand-in, answered landed, taken by a merge agent (the agent is then finished), or a clash. No rerun loop. |
| Each session has its own Landfall helper | A session starts its helper with a socket of its own, so sessions on one Mac never share a helper. Every session's folder sits under one `~/landfall` root. |
| `/cleanup` stops the helper | It runs `landfall stop`, which removes the helper's folder, copy, notes and socket. When Landfall refuses, `/cleanup` tells you what it said and forces nothing. |
| The README is up to date | Its What's new covers the current release, and its commands list `/masthead:cleanup`. |

## 1.7.2

| Change | What it means for you |
|---|---|
| `/cleanup` | A session cleans up after its own work: its Docker containers, networks and data, what it started, its code index, its worktree and its local branch. It first proves the work is safe (nothing left uncommitted, and its commits on landing or main, or its pull request merged), and it never runs a prune or anything that reaches another session's work. |

## 1.7.1

| Change | What it means for you |
|---|---|
| `/review-issue` starts where work waits on you | A milestone review reads the foreman's latest handoff and lists, one line each, the issues that stopped to ask you first, then the ones not yet reviewed. Only issues in the milestone are on the list, and one moved out gets no more questions. |
| Each issue opens in three plain lines | "Next", "What it's about" in three short sentences, and your why in your words, then today's steps or one question. Never a message that leaves you asking what comes next. |
| The review changes only what you rule | It proposes no title, scope or rule of its own, never brings a settled issue back up, reads back where your words go before writing them in, and asks "Can I mark it ready?" before it does. A step the issue took from the code is named as not your decision. |
| `/post-mortem` asks which meaning | When your words for a bug could mean two things, it asks which before it files anything. |
| The drafter marks what came from the code | A step or fact taken from the code, not from you, is written as "From the code, not a ruling", with file and line. |
| Move work to a later milestone | `graph.py defer` keeps an issue's work items, outcome checks included, out of a milestone without dropping them, and the next milestone's foreman resumes them when it sets up its graph. |

## 1.7.0

| Change | What it means for you |
|---|---|
| One template for every issue and milestone | Every issue is written in ten sections, from Why and What happens through Scenarios, What it touches and Open questions, and every milestone in its own ten, from Why to My yes. The templates and the spec for a good issue are in `references/`. |
| An issue drafter | A Sonnet agent at high effort drafts the issues and the milestone from the templates, lists the tests that already cover each behavior, and leaves every gap as a question for you. |
| `/review-issue` replaces `/analyze-issues` | You and an agent walk each drafted issue, one question at a time. Your answers go in word for word, and an issue is ready only on your yes. The foreman starts only issues you said yes to, and never checks or edits one itself. |
| `/post-mortem` | Reads what landed for an issue from its code alone and tells you what it does for a customer. Each bug you name is filed under one Bug fixes issue, in your words. |
| You settle a disputed review item | When a worker disputes an item a reviewer upholds, the foreman brings you both paths and posts your answer as the ruling. |
| A worker uses the issue's SQL | When an issue carries the database designer's SQL under Database design, the worker uses it as written. |

## 1.6.2

| Change | What it means for you |
|---|---|
| A worker gets in line before its push check | On the work graph, a worker takes its place in line once its item is built, marked done and reviewed, and runs the push check once when its turn comes. A landing under it can no longer throw a running check away. An item not yet done cannot take a place in line. |
| Less output fills a run's context | The packet's past-failures search asks for 5 answers, not 20. A CI-file refusal names three commits and a count. The foreman's Korium searches go through one Haiku helper that returns one line per hit. A read two open items need is one graph item, linked to both. |
| Fewer wrong refusals | A worker no longer pushes its branch at the start, which the push gate refused. A code search for a phrase, a quoted string, a hyphenated word or a key runs. A landing push of work-graph files alone skips the tests and stack checks, and the review lines too unless it marks an item done. |
| A test rule against the stub that hid a crash | The test rules now say never to stub the database or the code the test is about. |

## 1.6.1

| Change | What it means for you |
|---|---|
| A settled finding no longer blocks the next landing | A worker session the foreman reused for its next issue kept the earlier issue's findings file, so its next landing push was refused for findings already fixed. The push check now reads the `Finding-fixed:` and `Finding-ruled:` lines from the branch's history and from main, landing and hotfix. |
| The red batch pages match the flow | The batch run page, `red-run.py`, the batch scripts' messages and the setup page now say one Haiku agent finds the bad change, not the foreman. |
| The README matches 1.6 | Rewritten after a review against the plugin's files: the two reviewers and how each item is answered, the ways to ship, and a short What's new. |

## 1.6.0

| Change | What it means for you |
|---|---|
| The worker writes its own code again | A worker writes and tests its own code, with no builders and no lead check on its writes. It writes its own SQL by `references/query-examples.md`, and the database designer measures each new or changed query on the large copy and still reviews each migration. |
| Two reviewers, side by side | Two `masthead-reviewer` agents read each finished change alone, scenario by scenario, then the design, the queries and the tests, and score each finding from 1 to 10. One of them merges both lists: a finding on the same line for the same fault is one item, found by both. The verifier, the per-change architecture reviewer, the judge and the re-verify rounds are gone from the per-issue flow. |
| The worker answers by score | It fixes every item both reviewers found, or sends one it thinks is outside the issue to the foreman. A single item scored 8 or more it fixes or rejects with a line of code; one under 8 it drops. The same reviewer checks the fixes and each rejection once. |
| A disputed finding is settled before landing | What the reviewer still upholds goes to the foreman, which decides or asks you, and posts the ruling on the issue. A landing push, a hotfix push or a pull request is refused while an upheld item has neither a `Finding-fixed:` nor a `Finding-ruled:` line in a commit message. |
| Each worker and foreman reads only its own way | The pull request way, the Landfall way, landing by hand and the work graph each have their own file, read only when `project_fact.py --ships` or the work says so. |
| A red batch goes to one Haiku agent | The foreman runs no test. One Haiku agent at high effort reads the red run, runs the failing test once on the pile and once without the suspect issue's commits, and returns the block with each run's test count. |
| A shorter worker report | A worker's report no longer quotes the README or counts its agent runs. |

## 1.5.0

| Change | What it means for you |
|---|---|
| A push of another branch is checked | Pushing a branch other than the one you are on, from a clean checkout, used to pass with no checks. Now the push check, the secret scan and the other push rules run on what that push sends. |
| Decisions save without jq | On a machine without jq, every decision saved to Korium was refused, even a complete one. A decision that names who decided and what it replaces now saves. |
| No more saving just to finish | A session is no longer stopped at the end of a reply because it saved nothing to Korium. That check made sessions save filler. Helpers are still asked to save what they found, except blind reviewers. |
| Search Korium before saving | A save to Korium, the bulk save included, is refused until the session has searched, so a memory already there is found before it is saved again. Blind reviewers no longer save at all; a database designer saves when it designs or evaluates, not when it reviews. |
| Nothing runs at low effort | A session at low effort is refused its edits and agent starts, and an agent sent at low effort is refused. Raise the effort and carry on. |
| No more "Model-choice:" line | With the model option on, a helper sent with no model, whose file names none, now runs on Opus at medium effort instead of being refused until its brief said why. A helper whose file names a model runs on that, and a model named on the call runs as named. The option is now called "Start a helper that names no model on Opus at medium effort". |
| Your own agents are read | An agent defined in your own ~/.claude/agents folder is read for its model, so one set to haiku is no longer refused as if it ran on Opus. |
| Fewer wrong refusals | A push piped into grep -C no longer reads the grep's number as a folder. A commit message or title that only mentions an issue edit is no longer refused by the issue edit check. The search gate's off switch now turns off its first refusal too. |
| A go after a red run can rerun only what failed | The batch run starter setup writes now passes on a red run's commit and failed jobs, so a Gate that takes `since` and `rerun` inputs reruns only those jobs and the ones the fix touched. Run `/masthead:setup` again to write the new starter. Masthead's own Gate now takes them: a job that passed on the red run tests only what changed since, and a job that failed or was cancelled there runs as before. A Gate without those inputs still tests everything. |
| Migration copies new labels | migrate copy no longer crashes when an issue carries a label the Linear team does not have yet. |
| Masthead's tests cut in half | Masthead's own tests now check only what a customer or a real run can hit: about 8,300 lines, down from 17,800. This changes nothing a project sees. |
| Masked reader removed | The masked secret reader, which nothing could reach, is deleted. Every read of a secret file is refused, as before. |

## 1.4.0

| Change | What it means for you |
|---|---|
| Explore runs only on Haiku at high effort | Claude Code's built-in Explore helper runs on your session's model, Opus on a subscription, unless the call names another. An Explore call is let through only when it names model haiku and effort high; any other is refused, and a reason on the brief's first line does not change that. This holds whether or not the model check option is on. The note that suggested Explore for finding code is gone. |
| Every Haiku helper starts at high effort | The issue check, the answer writers in analyze-issues and the foreman's write-ups now start their Haiku agents at high effort, as the other helpers already do. |
| Workers start at medium effort | The foreman starts each worker at medium. It starts one at high or above only after asking you, with the reason that issue needs it. |
| Masthead's own tests check what you see | Tests that checked wording, the speed of a run, a hook's private files or the exact commands it ran are gone or rewritten to check the result: a refusal, an exit code, a file you get. Copies of the same check are folded into one. This changes nothing a project sees; it makes Masthead's own test run shorter and its failures real. |
| No owner's name or tracker keys in the files | Comments, docs and test data no longer quote a person or name real tracker issues; examples use made-up keys such as `DEF-12`. The batch run's autonomy line says "for the owner only". |

## 1.3.0

| Change | What it means for you |
|---|---|
| The worker is the issue's lead | A worker no longer writes and tests the code itself. It reads the issue and the code, plans, and cuts the work into pieces. Each piece goes to a Haiku builder with a brief of four lines: `Files:` (what it may change), `Done:` (the test that passes), `Rules:` (the repository's rules for those files) and `Leave alone:`. A brief without them is turned back. Pieces that share no file are built at the same time; a piece that needs another's result waits for it. |
| Readers run the tests | A test run, a log or a wide search goes to a Haiku reader, which returns pass or fail with the failing lines, not the whole output. The push check and tests that need a container stay with the worker. |
| The worker checks each piece before it is committed | It reads each builder's uncommitted work against its plan, sends a miss back with what is wrong, or fixes a small one. Blind verifiers and the judge still decide, as before. |
| A worker's own code stays small | A new check refuses the worker's own write to a code or test file that no builder has written, once its own change would reach a second file or more than 10 lines. A change of a few lines in one file it may still make itself. Documents are not checked. |
| Cheaper review models | Verifiers run on Haiku at high effort. The judge (adjudicator) and the architecture reviewer stay on Opus at high effort: a test at medium lost findings. |

## 1.2.0

| Change | What it means for you |
|---|---|
| Helpers start readers of their own | Every Masthead helper may hand reading (several files, a wide search, a test run, a log) to readers of its own, each on Haiku at high effort. A helper is refused any other agent, and a reader it starts uses only the tools that helper may use, so a blind reviewer's reader still never searches memory or the web. |
| A builder writes what a worker hands it | The new `builder` helper, on Haiku at high effort, writes a piece of code, a test or a fix in the worker's own checkout. The brief names the files it may change on a line that opens `Files:`. It is refused any other file and any agent but a reader. It holds no shell, so it types no commit or push, and a reader it starts runs its tests. It reports what changed and what was run, so the worker checks the work before it lands. |

## 1.1.1

| Change | What it means for you |
|---|---|
| The test-work reminder allows the delete proof | It said never to break code on purpose, which stopped a worker from proving a delete. It now allows that one break, put back and never committed. |

## 1.1.0

| Change | What it means for you |
|---|---|
| A testing guide for workers | `references/test-examples.md` holds the principles a test is judged by, then bad and good tests, tests to fold into an older one, and tests to delete. A worker reads it before writing or changing a test. A test checks what someone can see, never how the code works, how fast it runs or what words it shows. Before deleting a test, the worker breaks the code it guards once, runs that area's tests, and deletes it only if other tests go red, and sends that proof with the change. |
| The verifier judges tests by the principles | A scenario's test that checks a query plan, a statement count, timing or wording does not prove the Then. A deleted test with no proof that other tests cover it goes back to the worker. |
| Scenarios say what someone can see | An issue's Then never says how the code works, how fast it runs or what words it shows. |

## 1.0.1

| Change | What it means for you |
|---|---|
| Workers land through Landfall with no address or key | In a repository that lands through Landfall, set `PROJECT_LANDFALL` to `on`. A worker needs only the installed `landfall` program: it starts the helper in its clone on its own work branch, and hands its work in on that branch, where Landfall answers. There is no `landfall connect`, no token and no Landfall name in a worker's prompt. When the shared branch moved under the work, the helper runs the checks again and hands in again by itself. |
| The database designer writes every query | A worker never writes or changes SQL itself. When its change needs a new query, or a query must change (a slow-query bug, a review finding, an instruction to rewrite one), it sends the designer an `Evaluate:` brief with a `Write:` line, and puts the designer's measured SQL in word for word. In review, a query no designer wrote is a finding. |

## 1.0.0

| Change | What it means for you |
|---|---|
| A code search is answered from the code index | With the code index option on, a search across the repository's code (`grep -r`, `rg`, `git grep` and the like) for a name Korium's index holds does not run: the agent gets the index's answer instead, each hit's file and line and how many places call it. Sending the same search again runs it, and so do the next three searches after a `code_locate` or `code_links` call. Searches of single files or non-code files, filters after a pipe, older revisions, and anything the index cannot answer in 4 seconds run as before. Elsewhere this moved the index's share of code searches from 27% to 79%. |
| A worker can ask the database designer for faster queries | When a query is too slow, or a review flags one, the worker sends the designer an `Evaluate:` brief naming those queries. The designer measures them on the snapshot and returns a faster version. Before, only a person or a foreman could ask. |
| A designer brief must name its job | A brief to the database designer that does not open with Design:, Review: or Evaluate: is turned back when it is sent, saying which to use, instead of the designer later being refused its database program. |
| Helpers can list a name's callers | The verifier, adjudicator, security reviewer, architecture reviewer and database designer can call `code_links`, which lists every place that calls a name. |

## 0.9.2

| Change | What it means for you |
|---|---|
| A table change gets every query that reads it reviewed | When a change alters a table or an index, the worker measures every query that reads that table, touched or not, and the database designer reviews them all. A change to where data lives can slow a query whose text never changed. |
| Measured with JIT off | The designer and the worker turn JIT off on the copy before measuring, as production runs. A plan that shows JIT is a finding. |
| Clearer designer briefs | The designer's description says to open its brief with Design:, Review: or Evaluate:, after any Model-choice line, and that a resumed designer keeps its first job. |

## 0.9.1

| Change | What it means for you |
|---|---|
| Helpers can read again | The verifier, security reviewer, architecture reviewer, diagnoser, reader and database designer run any shell command that only reads, however it is written (`cd`, `git -C`, `sed -n`, pipes, quotes). One guard refuses only what changes something or reaches out: deleting or writing files outside /tmp, changing git, the network, credentials, and starting or stopping things. The old command lists refused 653 of 2,622 helper commands in three days; the new guard refuses none of them. |
| The database designer reaches your database | In a design or an evaluation it runs `psql` by its full path or inside `docker exec`, where many projects run Postgres. In a review it reads but runs no database program. |

## 0.9.0

| Change | What it means for you |
|---|---|
| The database designer designs and measures the SQL | Given a large database snapshot, it builds the tables on a copy, writes the SQL for each read that matters, and measures pages read and time. That design goes into each issue under `Database design`. |
| The worker's queries are held to the design | The worker measures each changed query on the same snapshot and gives a reason for each difference. The designer reviews without running anything: more than 40% and 5 ms slower than the design is rejected, and a faster change is judged. Any query change now gets the designer, not only a migration. |
| Evaluate existing queries | Send the designer a brief that opens `Evaluate:` with a folder, a test run's SQL log and a snapshot. It returns the folder's queries worst first, each with a measured better version where one is needed. A worker cannot send one. |
| Reviewers read the issue | The verifier reads the issue itself and holds the change to it, not to the worker's brief. A gap the worker marks as not proven is a no when it bears on a scenario. |
| Code search is yours again | Masthead no longer refuses a grep until Korium's code index is asked, and no longer re-indexes after every reply. Session start says to try `code_locate` first. |

## 0.8.0

| Change | What it means for you |
|---|---|
| One test per scenario | A worker writes one test for each scenario, named for it (`DEF-12 S2`), and nothing else: no tests of the test bench, of words or word counts, or of states the scenario does not name. A review finding changes that scenario's test instead of adding one. Only you or a bug report adds a scenario. |
| Reviewers only judge | The verifier asks whether each scenario's one test proves its Then and passes. It no longer tries every claim with empty input, repeats and old data, and sentences a customer reads are no longer claims to test. |
| Every architecture finding is fixed | The architecture trial is over: no finding comes to you first, and the `ARCHITECTURE_TRIAL` setting is gone. |
| A database designer | Before issues are written, review-design sends it to put a table model in the decision record. A change that adds or changes a migration gets it as a reviewer, and every finding it returns is fixed. It judges by SQL Antipatterns, Refactoring Databases, and two habits: reads checked at real account size, and row security on every login. |

## 0.7.1

| Change | What it means for you |
|---|---|
| `/kickoff` starts a run, and `/work-on` is the worker's | Type `/kickoff milestone 4`, a project, several issues, or `/kickoff` alone to start a foreman; `/work-on` no longer starts one. `/work-on #123` still works one issue with you waiting. A worker a foreman started now runs `/work-on` by itself from its start prompt, so in a Claude Code Project you no longer type the command in each worker thread. |

## 0.7.0

| Change | What it means for you |
|---|---|
| Workers can land through Landfall | In a repository whose settings name a Landfall server (`PROJECT_LANDFALL`), a worker builds in the folder Landfall gives it, runs the checks through Landfall, and hands its work in with no push, no push check of its own and no landing line. A clash with another agent's work comes back to the worker to fix. Repositories without the setting work as before. |

## 0.6.9

| Change | What it means for you |
|---|---|
| The push gate checks Elixir in the test build | The gate no longer compiles a second, dev copy of an Elixir project after the project's own push check built the test copy, which saved about 10 minutes per cloud worker. A session that sets `MIX_ENV` itself keeps its choice. |

## 0.6.8

| Change | What it means for you |
|---|---|
| A practice run before the landing line | A worker joins the line to land only after its push check passes on the newest pile, so its own mistakes no longer hold up everyone behind it. |
| A passed check survives work-graph moves | When only claims, turns or done marks land ahead of a worker, its passed push check still counts, in any project whose push check writes Masthead's one-line pass record. |

## 0.6.7

| Change | What it means for you |
|---|---|
| No more tests of wording | Tests no longer check the exact sentences in docs and instructions, so a doc can be rewritten without editing tests. |
| Tests run only for what changed | A docs-only change runs no tests; a change to one hook runs only the suites that read it. |
| The push check follows the right folder | A push that starts with `cd` into a folder named through a variable is checked in that folder, and refused if the folder cannot be opened. |

## 0.6.6

| Change | What it means for you |
|---|---|
| A roadmap before your yes | Before you approve a milestone, its work graph is written and drawn as a roadmap in the milestone's description in Linear: who works on what, wave by wave, and what waits on what. |
| CD or Not CD per milestone | Decided per milestone, not per project, and written as the first line of the milestone's description. |

## 0.6.5

| Change | What it means for you |
|---|---|
| The work graph is back | One file per item, claims that git settles, and a guard at the push gate and at the go on what passing means. |
| Landings take turns | `graph.py turn <item>` puts a worker in line and tells it when to go. `graph.py line` shows the line. Nobody orders landings by hand. |
| No lost test runs | A claim, or any landing that changes only the graph's files, no longer sends a worker back to its tests. The push gate lets the same work land once it is rebased. |
| Done marks land free | A done mark that changes only the graph's files lands with no test run. |
| Code changes still retest | When a landing changed code or tests, the next worker's tests run again before it lands. |
| Merges that only join work | A go passes over a merge that only joins work already on the pile, even when the merge names no issue. It still stops on a merge someone edited or settled by hand, and names it. |
| Catching up with `landing` | The host steps say how: rebase onto it, never merge it, in a Project thread too. |

## 0.5.0

The optional `landing` branch run is now simpler and cheaper. It is opt-in, and
setup walks you through it.

| Change | What it means for you |
|---|---|
| Starts on your go | The batch run starts only when you say go, for a milestone or a set of issues you name. Pushes to `landing` cost nothing. |
| Hotfix pile | A hotfix gets its own `hotfix` branch and goes straight to `main`. |
| A red run is read, not rerun | The foreman reads its log and the pile's commits, tests the one failing test on your Mac or a cloud machine, and names the bad change, with no run on GitHub. Its worker fixes it on top. Nothing is taken off `landing`. |
| No retesting | Code that already passed is never tested again. |
| Documents move free | A pile of only documents moves with no test run, once setup knows your document paths. |
