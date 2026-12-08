# What's new

What changed in each release of Masthead, newest first. The version you have is in
`.claude-plugin/plugin.json`. Back to the [README](../README.md).

## 0.6.10

| Change | What it means for you |
|---|---|
| The foreman and workers decide, and report | No decision cards and no lists of options. Open questions are settled under your standing rules (fix every review finding, run the full review, keep main waiting until the reviews pass, take the simplest design) and reach you as one line in a report. You are asked only when work cannot go on without you, in one sentence. |
| Workers start from the foreman's prompt | A worker or foreman thread finds Masthead's files itself and reads `/work-on` from them, so nobody has to type the command. |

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
setup walks you through it: [Set up the batch run](batch-run-setup.md).

| Change | What it means for you |
|---|---|
| Starts on your go | The batch run starts only when you say go, for a milestone or a set of issues you name. Pushes to `landing` cost nothing. |
| Hotfix pile | A hotfix gets its own `hotfix` branch and goes straight to `main`. |
| A red run is read, not rerun | The foreman reads its log and the pile's commits, tests the one failing test on your Mac or a cloud machine, and names the bad change, with no run on GitHub. Its worker fixes it on top. Nothing is taken off `landing`. |
| No retesting | Code that already passed is never tested again. |
| Documents move free | A pile of only documents moves with no test run, once setup knows your document paths. |
