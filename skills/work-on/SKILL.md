---
name: work-on
description: Work on GitHub or Linear issues, one session per issue. /work-on #1418, or a Linear key such as /work-on KOR-12, makes this session the worker for that one issue in this repo, from worktree to one PR, or, in a repo that opted in to the batch run, to commits landed on the `landing` branch with no pull request. /work-on foreman makes this session the foreman and then asks what to run (a project, milestone or issue numbers); /work-on <project or milestone> does the same with the work already named. The foreman plans the run and starts it, deciding as it goes under the person's standing rules, and each issue runs in a fresh session of its own through to merge, or in the batch way until its landing is accepted, and the issue closes once a green batch moves main. Run it from the repo the issue lives in.
disable-model-invocation: true
---

# Work on an issue

One session works on one issue, on GitHub or in Linear. Starting hundreds of short sessions is
fine; one session carrying several issues drifts.

## Started from a prompt, not a command

`/work-on` is the person's command: the Skill tool refuses it to a model,
and no session asks the person to type it. A foreman or worker started by
a prompt ("follow it as if `/work-on ...` had been typed") reads this file
and the files it names with the Read tool, and that is the whole start.
Those files write the plugin's folder as `${CLAUDE_PLUGIN_ROOT}`, which only
a hook's shell sets. Find the folder once:

    ls -d ~/.claude/plugins/cache/*/masthead/*/ | sort -V | tail -1

Read every `${CLAUDE_PLUGIN_ROOT}` in Masthead's files as that folder, and
write the folder itself into every command and every prompt you send.

## Decide, don't ask

The foreman and its workers decide; the person reads results. Where a step
in these files once asked the person, the session decides, under the
person's standing rules first (their instructions, the project's
instructions, `CLAUDE.md` and Korium's `stance: "position"` answers), and
where those are silent, under these:

- Fix every review finding: every item on the adjudicator's fix list, every
  item it puts For the foreman, and, while the architecture trial is on,
  every architecture finding.
- Run the full review stage, every round **Opening a PR** asks for.
- Main waits until the reviews pass: no PR is queued and no landing is
  accepted with a finding open.
- Take the simplest design that makes the issue's scenarios true; between
  two proposed designs, the simpler one. Where the decision record and a
  mockup disagree, the record wins.

Write the decision where the answer would have gone (the issue's comment,
Korium), marked as the session's own, and give it in one line in the next
report. Never post a decision card, an option list, a "which do you want"
or a "shall I" question, to the person or to a worker.

Only work that truly cannot continue without the person goes to them, as
one plain sentence saying what they need to do and nothing else: missing
work to run, credentials, a permission prompt, the go for a batch run, a
`CI-change-OK` line, the yes on a milestone's roadmap, or an action only
they may take. Everything else keeps moving.

## What you typed decides the role

Read the text typed after `/work-on`:

- **`#1418`**: you are the **worker** for that issue, started by the user,
  who is waiting. Read `${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` and follow it.
- **`#1418 dispatched`**: you are a worker a foreman started. The word
  `dispatched` means you write no sheet and build through to the PR, or to
  the landing in the batch way, without waiting for a go; a question the issue, its ADR, the architecture doc, the
  mockups and Korium do not answer goes to your foreman. Read `worker.md`.
- **A Linear key** such as `KOR-12` (the team's key, which may hold
  letters and digits, such as `K8S-12`, then a hyphen and a number), in a repo whose issues live in Linear: the same as `#1418`, so you
  are the worker for that issue, and `KOR-12 dispatched` makes a dispatched
  worker, the same as `#1418 dispatched`. A key is never read as a project or
  milestone name. Read `worker.md`, and its **On Linear** section.
- **`item dispatched`**, with or without a chapter after `item`: you are a
  worker a foreman started on the work graph. You claim a ready item for
  yourself and build that one item. Read `worker.md`, and its **On the work
  graph** section first.
- **`foreman`** on its own: you are the **foreman**, with no work yet. Say so
  in one sentence that names what you need: a project, a milestone, issue
  numbers, or a mix, in words or GitHub links. Read
  `${CLAUDE_PLUGIN_ROOT}/skills/work-on/foreman.md`.
- **A project or milestone**, in words or as a link, quoted or not, or
  `foreman` followed by a project, milestone or issue numbers: the foreman,
  with that work named. Read `foreman.md`.

With nothing typed, say in one sentence that you need an issue or a
project; do not guess and do not offer a list. A typo is not a missing argument: do what was meant. The word
`foreman` anywhere, or several issues, means foreman.
Every way to be the foreman, several issues included, starts with **Start
the foreman** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, which says
whether this session is the foreman or starts it elsewhere.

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
standard, those bind. The PR steps are **Opening a PR**, as
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/prime-context.py show "Opening a PR"`
prints them from the worktree: the repo's own version when its
`.claude/references/session-cliffs.md` has that lead, otherwise the plugin's,
the same steps the hook injects. When a step names a
file this repo does not have, do what the step is for with what the repo has,
and list in the PR body, or in the batch way the issue's record comment, each check the repo lacks. The `verifier`,
`security-reviewer` and `architecture-reviewer` agents live in `${CLAUDE_PLUGIN_ROOT}/agents` and review every repo;
`/code-review` is not part of the flow.

## Korium, at every step

Search Korium before each step and before each change, not only at the start:
`agent_search` for what the step is about, and `code_locate` (with the `repo`
value from `CLAUDE.md`) for code you are about to read or change. For what is
adopted, use `stance: "position"` with a `limit` of 10, so a ruling that ranks
low is still read. Every other `agent_search` takes a `limit` of 5: each hit comes
back whole, and at the default of 10 one search has filled 40,000 characters.
Use what comes back, and put this rule in every subagent brief except the verifier's,
the architecture reviewer's and the adjudicator's, which hold no memory search and judge from the code,
the claims and the findings alone. Error -32029 is the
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
- `hard-gate.sh` refuses `git push`, the landing push included, and
  `gh pr create` until the repo's local test receipt matches the commit, when
  the repo names a push check.
- `agent-brief-gates.sh` refuses a verifier brief with no claims list and a third re-verify round (the architecture reviewer's re-check counts toward it),
  and an architecture reviewer's brief without the ADR alignment lines or the
  architecture doc's path, and `dispatch-record-gate.sh` writes the dispatch
  log the agent count is read from.
- `review-write-fence.py` keeps a verifier's or the architecture reviewer's
  writes to its own findings file.
- `issue-edit-gate.py` refuses an issue edit that drops a line quoted as the
  person's.

The rest, sending the architecture reviewer included, rests on the text.

