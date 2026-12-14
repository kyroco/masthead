# Every check, what it refuses, and where it falls short

Back to the [README](../README.md). The full catalog, with the file and line each
check reads, is in [references/gate-catalog.md](../references/gate-catalog.md).

Each check is a short script under `hooks/`. Claude Code runs it at a fixed moment:
before a tool call, after one, or when a session or helper stops. It reads what is
about to happen and either lets it through or refuses it with a reason Claude can
act on.

## Contents

- [Always on](#always-on)
- [On once setup writes a fact](#on-once-setup-writes-a-fact)
- [On or off with an install option](#on-or-off-with-an-install-option)
- [Off switches](#off-switches)

## Always on

### Secrets

| Check | Runs | Refuses |
|---|---|---|
| `block-secret-reads.py` | Before a Read, Grep or shell command | Reading a credential file: `.env`, keys, tokens, password files, cloud and SSH credentials, even through the masked reader |
| `block-secret-fetches.py` | Before a shell command | Pulling a secret out of a vault or secret store on the command line |
| `scan-tool-output-for-secrets.py` | After a shell command | Nothing. It warns when the output looks like a credential. |

Where they fall short:

- Both block checks match file names and command text, so a secret in an oddly
  named file is not recognized.
- A 1Password reference passes inside `op run`, which hands the value only to the
  command and masks it in output. It is refused if the same command also runs
  `op read`, `op inject`, `op item get` or `op document get`.
- The output scan is a backstop after the fact.

### Issues and commits

| Check | Runs | Refuses |
|---|---|---|
| `issue-edit-gate.py` | Before a shell command, a GitHub connector issue edit or a Linear `save_issue` | An issue edit that drops a line quoted as yours, or adds a `[NEEDS CLARIFICATION]` question with no `looked in:` part |
| `connector-commit-gate.py` | Before a GitHub connector call | `push_files`, `create_or_update_file` and `delete_file`. These write a commit on GitHub that never passes the push gate's test check. Work goes up with `git push`. |

How `issue-edit-gate.py` reads an edit:

- **A line quoted as yours** is three or more words in quotes, with your name on
  the line or on a heading above it. It knows you by the first name in git config,
  or "the user" when you are the one speaking. A document quote on the same line
  as your words is kept too.
- **A `looked in:` part** names the decision record, the README rule and the
  Korium query searched. A question already on the issue is left alone.
- **On the shell**, it reads the new body only from `--body-file <path>`: a real
  file (not a link) inside the git checkout, with the edit alone in its own
  command. It refuses `--body`, standard input, a heredoc, a here-string, a session
  folder that is no checkout, and anything around the edit, such as `sudo`, `env`,
  `$(...)`, a shell keyword, a `cd` or another command.
- **A connector edit with no `gh`, and every Linear edit** of an issue's text, is
  checked against the issue as the session last read it. It is refused when the
  session has not read it. A Linear `patch` is applied to that copy first.

Where they fall short: `issue-edit-gate.py` guards against a line dropped by
accident, like the other checks. It does not stop a session set on getting past
it. `connector-commit-gate.py` also refuses another server's tool with the same
name.

### Risky actions and the web

| Check | Runs | Refuses | Falls short |
|---|---|---|---|
| `irreversible-action-gate.sh` | Before a shell command | Force pushes, hard resets, `git clean`, deleting a remote branch, `--no-verify`, and destructive data and infrastructure commands | It refuses; it does not ask |
| `untrusted-domain-deny.py` | Before a web fetch or search | Requests to paste sites and other hosts code should not reach | The host list is in the script |
| `web-to-memory-gate.py` | After a web fetch, and before a write | Copying web text into files every session loads, or into memory, without a marker saying the web was read | Files inside a git repository are left alone, since a pull request shows them |

### Helpers and reviewers

| Check | Runs | Refuses |
|---|---|---|
| `agent-brief-gates.sh` | Before a helper is sent | A verifier or security reviewer brief that leaves out the claims to check; a third re-verify round; an architecture reviewer brief without the decision record's path, its alignment lines or the architecture doc's path |
| `dispatch-record-gate.sh` | Before a helper is sent | Nothing. It records which model each helper ran on, and whether it was a re-verify round. |
| `review-write-fence.py` | Before a file write | A verifier or the architecture reviewer writing anything but its own findings file, or a scratch file under the review folder |
| `shell-read-only.py` | Before a shell command | A verifier, security reviewer, architecture reviewer, judge, diagnoser, reader or database designer running a command that deletes or writes a file outside /tmp and the review scratch folder, changes git, reaches beyond this machine, reads a credential, or starts or stops something |
| `helper-gate.py` | Before a helper is sent; before a file write; before a reader's web or Korium call | A helper starting any agent but the reader, or a reader on another model, effort or checkout; a reader using a tool the helper that started it may not use; a builder brief without its four lines (Files:, Done:, Rules: and Leave alone:), or a builder on another model, effort or checkout; a builder writing a file its brief did not name |
| `lead-gate.py` | When `/work-on` starts on one issue; before and after a file write | The issue lead writing code or tests itself: a write to a code or test file in its checkout that no builder it started has written, once the lead's own change, with no builder, would reach a second file or more than 10 lines (counted only for writes that went through, an edit that replaces in many places counted for each). Documents (the paths `.claude/gate.json` lists, or Markdown and the like when it lists none) and files outside the checkout pass |
| `designer-gate.py` | Before a helper is sent; before a shell command | A designer brief that does not open with its job (Design:, Review: or Evaluate:); a database program from the designer in a review; in a design or an evaluation, a database program chained to anything |
| `verdict-gate.sh` | When a session or helper stops | A diagnosis case file whose verdict names no file and line, or has fewer than two numbered observations |

What the helpers' shells may run: any command that only reads, however it is written (cd, git -C, sed -n, pipes, globs, quotes), and the repository's tests. The database designer also runs `psql`, `pg_restore`, `createdb` or `dropdb`, by its path or inside `docker exec`, in a design or an evaluation.

Where they fall short:

- Both block checks match file names and command text, so a secret in an oddly
  named file is not recognized.
- A 1Password reference passes inside `op run`, which hands the value only to the
  command and masks it in output. It is refused if the same command also runs
  `op read`, `op inject`, `op item get` or `op document get`.
- The output scan is a backstop after the fact.

### Issues and commits

| Check | Runs | Refuses |
|---|---|---|
| `issue-edit-gate.py` | Before a shell command, a GitHub connector issue edit or a Linear `save_issue` | An issue edit that drops a line quoted as yours, or adds a `[NEEDS CLARIFICATION]` question with no `looked in:` part |
| `connector-commit-gate.py` | Before a GitHub connector call | `push_files`, `create_or_update_file` and `delete_file`. These write a commit on GitHub that never passes the push gate's test check. Work goes up with `git push`. |

How `issue-edit-gate.py` reads an edit:

- **A line quoted as yours** is three or more words in quotes, with your name on
  the line or on a heading above it. It knows you by the first name in git config,
  or "the user" when you are the one speaking. A document quote on the same line
  as your words is kept too.
- **A `looked in:` part** names the decision record, the README rule and the
  Korium query searched. A question already on the issue is left alone.
- **On the shell**, it reads the new body only from `--body-file <path>`: a real
  file (not a link) inside the git checkout, with the edit alone in its own
  command. It refuses `--body`, standard input, a heredoc, a here-string, a session
  folder that is no checkout, and anything around the edit, such as `sudo`, `env`,
  `$(...)`, a shell keyword, a `cd` or another command.
- **A connector edit with no `gh`, and every Linear edit** of an issue's text, is
  checked against the issue as the session last read it. It is refused when the
  session has not read it. A Linear `patch` is applied to that copy first.

Where they fall short: `issue-edit-gate.py` guards against a line dropped by
accident, like the other checks. It does not stop a session set on getting past
it. `connector-commit-gate.py` also refuses another server's tool with the same
name.

### Risky actions and the web

| Check | Runs | Refuses | Falls short |
|---|---|---|---|
| `irreversible-action-gate.sh` | Before a shell command | Force pushes, hard resets, `git clean`, deleting a remote branch, `--no-verify`, and destructive data and infrastructure commands | It refuses; it does not ask |
| `untrusted-domain-deny.py` | Before a web fetch or search | Requests to paste sites and other hosts code should not reach | The host list is in the script |
| `web-to-memory-gate.py` | After a web fetch, and before a write | Copying web text into files every session loads, or into memory, without a marker saying the web was read | Files inside a git repository are left alone, since a pull request shows them |

### Helpers and reviewers

| Check | Runs | Refuses |
|---|---|---|
| `agent-brief-gates.sh` | Before a helper is sent | A verifier or security reviewer brief that leaves out the claims to check; a third re-verify round; an architecture reviewer brief without the decision record's path, its alignment lines or the architecture doc's path |
| `dispatch-record-gate.sh` | Before a helper is sent | Nothing. It records which model each helper ran on, and whether it was a re-verify round. |
| `review-write-fence.py` | Before a file write | A verifier or the architecture reviewer writing anything but its own findings file, or a scratch file under the review folder |
| `shell-read-only.py` | Before a shell command | A verifier, security reviewer, architecture reviewer, judge, diagnoser, reader or database designer running a command that deletes or writes a file outside /tmp and the review scratch folder, changes git, reaches beyond this machine, reads a credential, or starts or stops something |
| `helper-gate.py` | Before a helper is sent; before a file write; before a reader's web or Korium call | A helper starting any agent but the reader, or a reader on another model, effort or checkout; a reader using a tool the helper that started it may not use; a builder brief without its four lines (Files:, Done:, Rules: and Leave alone:), or a builder on another model, effort or checkout; a builder writing a file its brief did not name |
| `lead-gate.py` | When `/work-on` starts on one issue; before and after a file write | The issue lead writing code or tests itself: a write to a code or test file in its checkout that no builder it started has written, once the lead's own change, with no builder, would reach a second file or more than 10 lines (counted only for writes that went through, an edit that replaces in many places counted for each). Documents (the paths `.claude/gate.json` lists, or Markdown and the like when it lists none) and files outside the checkout pass |
| `designer-gate.py` | Before a helper is sent; before a shell command | A designer brief that does not open with its job (Design:, Review: or Evaluate:); a database program from the designer in a review; in a design or an evaluation, a database program chained to anything |
| `verdict-gate.sh` | When a session or helper stops | A diagnosis case file whose verdict names no file and line, or has fewer than two numbered observations |

What the reviewers' shells may run:

| Agent | Allowed |
|---|---|
| Verifier, security reviewer | Read-only git, the repository's tests, semgrep and opengrep with their calls home off, a few reading tools, and `rm` of its own scratch files |
| Architecture reviewer | `git diff`, `git show` or `git log` with plain revisions and paths, `project_fact.py --tracker` or `--architecture-doc`, and `gh issue view <n>`, bare or with `--comments` |
| Database designer | In a design or an evaluation, one `psql`, `pg_restore`, `createdb` or `dropdb` at a time; in a review, nothing |
| Diagnoser, reader | Running tests, reading git history, and inspecting files |

Where they fall short:

- `agent-brief-gates.sh` checks the shape of a brief, not whether it is true.
- `review-write-fence.py` does not see a shell write.
- `shell-read-only.py` reads the command typed, not what a test or script it
  runs then does, and it refuses by what a command does, so a program it does
  not know passes.
- `helper-gate.py` reads a helper's brief and starter from the run files Claude
  Code keeps beside the session transcript; where Claude Code keeps them
  elsewhere, a builder's writes and a started reader's calls are refused.
- `lead-gate.py` sees the edit tools only: a file the lead writes through the
  shell is out of its sight. Once a builder has written a file, the lead may
  rewrite it whole, since fixing a builder's miss is the lead's job.

### Session

| Check | Runs | Refuses | Falls short |
|---|---|---|---|
| `scope-gate.py` | Before and after a write | While a scope file exists in the checkout, writes outside its allowed paths. It puts back a protected file a command changed. | A background command's later writes are not seen |
| `skill-review-gate.py` | Before a skill or helper runs | Running a changed project skill or agent nobody in the session has read | Project files only |
| `prime-context.py` | At session start and on each prompt | Nothing. It says once when the repository is unclear or the decision records folder is outside the repository, and adds the procedure that fits the prompt (before a commit, before a push, before reading a test result). | |

## On once setup writes a fact

| Check | Runs | Needs |
|---|---|---|
| `hard-gate.sh` | Before `git push`, `gh pr create` or a connector's `create_pull_request` | Nothing for the secret scan and stack checks. The test command from setup (`PROJECT_PUSH_CHECK`) for the test receipt. |
| `adr-sections-gate.py`, `adr-structure-gate.sh` | Before a write, at stop, and at session start | A decision records folder (`ADR_DIR`) inside the repository |
| `elixir-toolchain-env.sh`, `elixir-format-after-edit.sh` | At session start, and after an edit | An Elixir root (`PROJECT_ELIXIR_ROOT`) |

### What the push gate refuses

It runs the test receipt and the secret scan first, then the stack checks. It
refuses:

1. A push that carries something shaped like a secret.
2. A push of a commit that changes a file under `.github/` or `scripts/ci/` with no
   `CI-change-OK:` line pointing to the comment where the person said OK.
3. A push that fails a changed stack's format, compile, lint or type check. These
   are skipped when this exact commit already passed them.
4. With a test command set: a push until the push check reports the tests passed
   on this exact commit, a push of any other commit, and a command line that
   changes the commit before it pushes (a rebase, commit or pull ahead of the
   push).

### What the decision record gates refuse

- A decision record written without the sections in `hooks/adr_shape.py`, or an
  edit that drops one.
- With an architecture doc recorded: a new record that does not say how it applies
  the doc and which builds it must work in, and a pull request whose record
  differs from the doc while leaving the doc unchanged.
- A finish that leaves a record short of them, or with an unchecked claims list.
- At session start, one line when `ADR_DIR` names a folder outside the repository,
  since decision records live in the repository.

Nothing is held in a repository that named no folder, or a folder outside it.

The Elixir checks refuse nothing. They pin the Elixir toolchain and format an
edited file.

### Where these fall short

The fact names a file, and the copy that runs is the one in your checkout. A branch
can change the push check script or the toolchain file, the same way CI runs a pull
request's own tests. The record of which commit passed is a file in the checkout
too. So the push check guards against forgetting, not against intent. The guard
against intent is you, since a change to the checks themselves waits for your OK.

### How the push gate remembers a passed commit

It keeps one line in the checkout's git folder, so a second push of the same commit
does not wait for the stack checks again. The line holds only while all of these
are the same:

- the files, and the base on main,
- the gate script and the pinned toolchain,
- the place on the path of the main tools the checks call,
- nothing uncommitted or untracked, and
- no file git ignores (installed packages, build output) added, removed, or changed
  in size or time stamp.

Nothing is remembered in a checkout that holds a submodule, or after a run that
skipped a check because its tool was not installed. It does not see a tool upgraded
in place, or a change inside another worktree kept in the checkout. That worktree
is a checkout of its own, with its own files and its own line.

## On or off with an install option

| Check | Option | Refuses |
|---|---|---|
| `engram-protocol.sh` | Connect Korium memory | The first edit before a memory search; a helper finish with nothing saved (once, never a blind reviewer); a save before the session's first memory search; a save by a blind reviewer; a capture over 2,000 characters; a capture filed under another agent's name; a decision saved with no `decided_by` field, or with no word on what it replaces |
| `capture-finding-reminder.py` | Connect Korium memory | Nothing. Reminders only. |
| `prime-context.py`, the line at session start | Keep a code index in Korium | Nothing. It tells each session to look code up with `code_locate` before searching. |
| `code-search-answer.py` | Keep a code index in Korium | A search across the repository's code (`grep -r`, `rg`, `ag`, `ack`, `ug`, `git grep`) for a name the index holds: the refusal carries the index's answer, each hit's file:line and caller count. The same search sent again runs, and so do the next three after a `code_locate` or `code_links` call. Searches of named files or non-code files, filters after a pipe, paths outside the repository, git grep on an older revision, and any search korium-cli cannot answer in 4 seconds run. |
| `commit-attribution-gate.py` | Keep AI attribution out of commits | A commit message or pull request body with an AI co-author line, a session link or a generated-with footer |
| `model-choice-gate.sh` | Ask for a reason before a helper runs on the biggest model | A helper sent to the big model, by the call or by inheriting this session's, with no reason on the first line of its brief. With any options: an edit or a helper sent from a session at low effort, and a helper sent at low effort |

Notes:

- `engram-protocol.sh` checks that `decided_by` is there, not who it names.
- `model-choice-gate.sh` does not ask about a call that names no model when the
  helper's file in the project's, your own (`~/.claude/agents`) or the plugin's
  agents folder names one, looked up in that order, or for
  another plugin's helper.
- `model-choice-gate.sh` lets the built-in Explore helper start only on Haiku at
  high effort, named on the call; a reason on the first line does not let it
  run on the biggest model. This rule holds even with the model option off.
- Nothing in Masthead runs at low effort: `model-choice-gate.sh` refuses every
  edit and every helper a session at low effort sends, and any helper sent with
  `effort: "low"`, whatever the options and off switches say.

## Off switches

Each switch is an environment variable set to `off`. It is read from the check's
own environment, so a session cannot switch a check off for itself.

| Switch |
|---|
| `MASTHEAD_SEARCH_GATE` |
| `MASTHEAD_CAPTURE_GATE` |
| `MASTHEAD_MODEL_GATE` |
| `MASTHEAD_BRIEF_GATE` |
| `MASTHEAD_DONE_GATE` |

A switch set in a repository's own committed settings file is ignored, so a clone
cannot turn a check off for the sessions that open it.
