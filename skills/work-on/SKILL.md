---
name: work-on
description: Work one GitHub or Linear issue as its worker in this repo, to its hand-in through Landfall in the Landfall way, or to one PR in the pull request way. /work-on #1418 or /work-on DEF-12 shows the person a brief and waits for their go. Add dispatched (or /work-on item dispatched on a work graph) when a foreman started this session, and it builds without waiting; a worker runs this skill itself from its start prompt. A run of several issues, a milestone or a project starts with /kickoff.
---

# Work on an issue

One session works on one issue, on GitHub or in Linear. Starting hundreds of short sessions is
fine; one session carrying several issues drifts.

The worker writes and tests the issue's code itself, then hands the finished change to two blind
`masthead-reviewer`s side by side. Each verifies findings only the other raised. The worker
answers the merged list and has the first reviewer re-check once.
`worker.md` says how.

## What you typed decides the role

Read the text typed after `/work-on`:

- **`#1418`**: you are the **worker** for that issue, started by the user,
  who is waiting. Read `${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` and follow it.
- **`#1418 dispatched`**: you are a worker a foreman started. The word
  `dispatched` means you write no sheet and build through to the landing,
  or to the PR in the pull request way, without waiting for a go; a question the issue, its ADR, the architecture doc, the
  mockups and Korium do not answer goes to your foreman. Read `worker.md`.
- **A Linear key** such as `DEF-12` (the team's key, which may hold
  letters and digits, such as `K8S-12`, then a hyphen and a number), in a repo whose issues live in Linear: the same as `#1418`, so you
  are the worker for that issue, and `DEF-12 dispatched` makes a dispatched
  worker, the same as `#1418 dispatched`. A key is never read as a project or
  milestone name. Read `worker.md`, and its **On Linear** section.
- **`item dispatched`**, with or without a chapter after `item`: you are a
  worker a foreman started on the work graph. You claim a ready item for
  yourself and build that one item. Read `worker.md`, and
  `${CLAUDE_PLUGIN_ROOT}/skills/work-on/work-graph.md` first.

With nothing typed, ask for an issue; do not guess and do not offer a list. A
typo is not a missing argument: do what was meant. The word `foreman`, a
project, a milestone or several issues is a run, not one issue: only the
person starts a run, with `/kickoff` (`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/SKILL.md`).
Say so in one line and stop.

## Which tracker

Before reading any issue, run `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --tracker`.
On `linear`, this repo's issues live in Linear only: follow the `linear-issues`
skill for every issue, project and status call below, and never look in GitHub
issues. Where no `linear-issues` skill is installed, say Masthead cannot work
Linear issues yet, and stop. On `github`, everything below holds as written.

## Which repo

Work in the repo the session was started in; this skill never moves a session
to another repo, and every `gh` command and GitHub connector call runs
against this one. Where the connector is loaded, issue, pull request, comment
and Status calls go through it and `gh` is the fallback; git keeps the
commits and pushes, and the merge queue and what an issue unblocks stay on `gh` (the github-issues
skill, **Which tool makes the call**). The repo's own
facts come first: where its `CLAUDE.md` or `docs/conventions/` sets a test
command, a pre-push check, its changelog or a worktree
standard, those bind. When a step names a
file this repo does not have, do what the step is for with what the repo has,
and list in the issue's record comment, or in the pull request way the PR body, each check the repo lacks. The `masthead-reviewer`
and `security-reviewer` agents live in `${CLAUDE_PLUGIN_ROOT}/agents` and review every repo;
`/code-review` is not part of the flow.

## Korium, at every step

Search Korium before each step and before each change, not only at the start:
`agent_search` for what the step is about, and `code_locate` (with the `repo`
value from `CLAUDE.md`) for code you are about to read or change. For what is
adopted, use `stance: "position"` with a `limit` of 10, so a ruling that ranks
low is still read. Every other `agent_search` takes a `limit` of 5: each hit comes
back whole, and at the default of 10 one search has filled 40,000 characters.
Use what comes back, and put this rule in every subagent brief except the reviewer's,
the security reviewer's, the architecture reviewer's and the adjudicator's, which hold no memory search
and judge from the code alone. Error -32029 is the
limit of 60 searches a minute, not an outage: wait the `retry_after_ms` it
gives and search again.

Korium is off when the `korium` install option is off: the session then
starts with no Korium memory protocol, and the gates that ask for a search
stand down. Skip every step in these files that says to search or capture
Korium, say so in one line where its result would go: "Korium is off, so no
search.", and put the line "Korium is off." in every brief you send. Nothing
else changes, and a question's "looked in:" part names the decision record
and the README rule without a Korium query. With the option on and no Korium
tool found, Korium is down, not off: stop and tell the person.

## What enforces this

These steps are checked by a hook; the check list in `docs/checks.md` says
where each falls short:

- `gate-edit` refuses the first edit until a Korium search has run, with the
  Korium memory option on.
- `read-first-gate.py` refuses a worker's commit on a Linear issue until it
  has read the whole project description, issue, comments and test document
  (`TEST_DOC`), and posted its "Read before building" comment.
- `hard-gate.sh` refuses `git push` and `gh pr create` until the repo's local
  test receipt matches the commit, when the repo names a push check (a
  Landfall hand-in of the worker's own branch excepted). It refuses a PR, or
  in the Landfall way a hand-in, while an item the
  reviewer upheld after its re-check has no `Finding-fixed:` or
  `Finding-ruled:` line in a commit message, and in the Landfall way it
  refuses an agent's own push to main. A hand-in of work-graph files alone that marks no item done
  is asked for neither.
- `agent-brief-gates.sh` refuses a security reviewer brief with no claims
  list, and `dispatch-record-gate.sh` records which model each agent ran on.
- `review-write-fence.py` keeps a reviewer's writes to its own findings file.
- `issue-edit-gate.py` refuses an issue edit that drops a line quoted as the
  person's.

The rest, sending two reviewers and the merge included, rests on the text.

