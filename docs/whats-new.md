# What's new

What changed in each release of Masthead, newest first. The version you have is in
`.claude-plugin/plugin.json`. Back to the [README](../README.md).

## 0.6.6

- Before you are asked to approve a milestone, its work graph is written and
  drawn as a roadmap in the milestone's description in Linear: who works on
  what, wave by wave, and what waits on what.
- CD or Not CD is decided per milestone, not per project, and written as the
  first line of the milestone's description.

## 0.6.5

- The work graph is back: one file per item, claims that git settles, and a
  guard at the push gate and at the go on what passing means.
- A go passes over a merge that only joins work already on the pile, even
  when the merge names no issue. It still stops on a merge that someone
  edited or settled by hand, and names it.
- The host steps now say how a worker catches up with the landing branch:
  rebase onto it, never merge it, in a Project thread too.
- Workers on a work graph no longer lose a finished test run to each
  other. A claim, or any other landing that changes only the graph's files,
  no longer sends a worker back to its tests: the push gate lets the same work
  land once it is rebased.
- Landings take turns. `graph.py turn <item>` puts a worker in line and
  tells it when to go, and `graph.py line` shows the line, so nobody has to
  order landings by hand.
- A done mark that changes only the graph's files lands with no test run.
- When a landing did change code or tests, the next worker's tests run
  again before it lands, as before.

## 0.5.0

The optional `landing` branch run is now simpler and cheaper.

- The batch run starts only when you say go, for a milestone or for a set of
  issues you name. Pushes to `landing` cost nothing.
- A hotfix gets its own `hotfix` branch and goes straight to `main`.
- A red run is read, not run again: the foreman reads its log and the
  pile's commits, tests the one failing test on your Mac or a cloud machine,
  and names the bad change, with no run on GitHub. Its worker fixes it on
  top. Nothing is taken off `landing`.
- Code that already passed is never tested again.
- A pile of only documents moves with no test run, once setup knows your
  document paths.

It's opt-in. Setup walks you through it: [The optional batch
run](batch-run-setup.md#the-optional-batch-run).
