# Every check, what it refuses, and where it falls short

Back to the [README](../README.md). The full catalog, with the file and line each
check reads, is in [references/gate-catalog.md](../references/gate-catalog.md).

Each check is a short script under `hooks/`, run by Claude Code at a fixed
moment: before a tool call, after one, or when a session or helper stops. It
reads what is about to happen and either lets it through or refuses it with a
reason Claude can act on.

## Always on

| Check | Runs | Refuses | Where it falls short |
|---|---|---|---|
| `block-secret-reads.py` | before a Read, Grep or shell command | reading a credential file: `.env`, keys, tokens, password files, cloud and SSH credentials, even through the masked reader | matches file names and command text, so a secret in an oddly named file isn't recognized; a 1Password reference passes inside `op run`, which hands the value only to the command and masks it in output, unless the same command also runs `op read`, `op inject`, `op item get` or `op document get` |
| `block-secret-fetches.py` | before a shell command | pulling a secret out of a vault or secret store on the command line | matches command text |
| `scan-tool-output-for-secrets.py` | after a shell command | nothing; warns when the output looks like a credential | a backstop after the fact |
| `issue-edit-gate.py` | before a shell command, a GitHub connector issue edit or a Linear `save_issue` | an issue edit whose new body drops a line quoted as yours (three or more words in quotes, with your name on the line or on a heading above it), or adds a `[NEEDS CLARIFICATION]` question with no `looked in:` part naming the decision record, the README rule and the Korium query searched | on the shell it reads the body from `--body-file <path>` only, a real file (not a link) inside the git checkout, with the edit alone in its own command, and refuses with that form to use `--body`, standard input, a heredoc, a here-string, a session folder that is no checkout, and anything around the edit (a wrapper such as `sudo` or `env`, `$(...)`, a shell keyword, a `cd`, another command); a connector edit with no `gh`, and every Linear edit of an issue's text, is checked against the issue as the session last read it, and refused when it has not read it; a Linear `patch` is applied to that copy first; knows you by the first name in git config, or "the user" when it is the one speaking; a document quote on the same line as your words is kept too; a question already on the issue is left alone; it guards against a line dropped by accident, like the other checks, and does not resist a session set on getting past it |
| `connector-commit-gate.py` | before a GitHub connector call | `push_files`, `create_or_update_file` and `delete_file`, which write a commit on GitHub that never passes the push gate's test check; work goes up with `git push` | another server's tool with the same name is refused too |
| `irreversible-action-gate.sh` | before a shell command | force pushes, hard resets, `git clean`, deleting a remote branch, skipping the checks with `--no-verify`, and destructive data and infrastructure commands | emits a refusal, not a question |
| `untrusted-domain-deny.py` | before a web fetch or search | requests to paste sites and other hosts code shouldn't reach | the host list is in the script |
| `web-to-memory-gate.py` | after a web fetch; before a write | copying text fetched from the web into files every session loads, or into memory, without a marker saying the web was read | files inside a git repository are left alone, since a pull request shows them |
| `agent-brief-gates.sh` | before a helper is sent | a brief to a verifier or security reviewer that leaves out the claims it must check; a third re-verify round; a brief to the architecture reviewer without the decision record's path, its alignment lines or the architecture doc's path | checks the shape of the brief, not whether it's true |
| `dispatch-record-gate.sh` | before a helper is sent | nothing; records which model each helper ran on, and whether it was a re-verify round | |
| `review-write-fence.py` | before a file write | a verifier or the architecture reviewer writing anything but its own findings file, or a scratch file under the review folder | a shell write isn't seen |
| `bash-scope-reviewer.sh` | before a shell command | a verifier or security reviewer running any command but the shapes in `reviewer_shapes.py` (read-only git, the repository's tests, semgrep and opengrep with their calls home off, a few reading tools, rm of its own scratch files); an architecture reviewer running a common network program (curl, ssh, gh and the like) or any command with a URL, though it may run `gh issue view <n>` for its issue | reads the command typed, not what a test or script it runs then does; with no jq, the verifier's and security reviewer's every command is refused |
| `bash-scope-diagnoser.sh` | before a shell command | the diagnoser or reader doing anything but running tests, reading git history and inspecting files; the architecture reviewer running anything but `git diff`, `git show` or `git log` with plain revisions and paths, `project_fact.py --tracker` or `--architecture-doc`, and `gh issue view <n>`, bare or with `--comments` | scoped by the agent's type |
| `verdict-gate.sh` | when a session or helper stops | a diagnosis case file whose verdict names no file and line, or has fewer than two numbered observations | |
| `scope-gate.py` | before and after a write | while a scope file exists in the checkout, writes outside its allowed paths; puts back a protected file a command changed | a background command's later writes aren't seen |
| `skill-review-gate.py` | before a skill or helper runs | invoking a changed project skill or agent nobody in the session has read | project files only |
| `prime-context.py` | at session start and on each prompt | nothing; says once when the repository is unclear or the decision records folder is outside the repository, and injects the procedure that fits the prompt (before a commit, before a push, before reading a test result) | |

## Fully on once the repository states the fact setup writes

| Check | Runs | Refuses | Needs |
|---|---|---|---|
| `hard-gate.sh` | before `git push`, `gh pr create` or a GitHub connector's `create_pull_request`; the test receipt and the secret scan first, then the stack checks, which are skipped when this exact commit already passed them | a push that carries something shaped like a secret, a push of a commit that changes a file under `.github/` or `scripts/ci/` with no `CI-change-OK:` line pointing to the comment where the person said OK, or fails a changed stack's format, compile, lint or type check; with the test command, a push until the push check reports the tests passed on this exact commit, a push of any other commit, and a command line that changes the commit before it pushes (a rebase, commit or pull ahead of the push) | nothing for the secret scan and the stack checks; the test command from setup (`PROJECT_PUSH_CHECK`) for the test receipt |
| `adr-sections-gate.py`, `adr-structure-gate.sh` | before a write; at stop; at session start | a decision record written without the sections in `hooks/adr_shape.py`, or an edit that drops one; with an architecture doc recorded, a new record that does not say how it applies the doc and which builds it must work in, and a pull request whose record diverges from the doc while leaving the doc unchanged; a finish that leaves one short of them or with an unchecked claims list; at session start, one line when `ADR_DIR` names a folder outside the repository, since decision records live in the repository | the two gates only with a decision records folder named (`ADR_DIR`, which setup writes when you ask for the fixed shape) inside the repository, and nothing is held in a repository that named none or named a folder outside it |
| `elixir-toolchain-env.sh`, `elixir-format-after-edit.sh` | at session start; after an edit | nothing; pins the Elixir toolchain and formats an edited file | an Elixir root (`PROJECT_ELIXIR_ROOT`) |

Where these three fall short, together: the fact names a file, and the copy
that runs is the one in the checkout you are in. A branch can change the push
check script or the toolchain file, the same way CI runs a pull request's own
tests. The record of which commit passed is a file in the checkout too. So the
push check is a guard against forgetting, not against intent; the guard
against intent is you, since a change to the checks themselves waits for your
OK.

The push gate also remembers that a commit passed its stack checks, in one
line in the checkout's git folder, so a second push of the same commit does
not wait for them again. The line holds for the same files,
the same base on main, the same gate script, the same pinned toolchain and the
same place on the path for the main tools the checks call, and
only while nothing is uncommitted or untracked and no file git ignores
(installed packages, build output) has been added, removed, or changed in size
or time stamp. Nothing is remembered in a checkout that holds a submodule, or
after a run that skipped a check because its tool was not installed. It does
not see a tool upgraded in place, or a change inside another worktree of the
repository kept in the checkout: that one is a checkout of its own, with its
own files and its own line.

## On or off with an install option

| Check | Option | Refuses |
|---|---|---|
| `engram-protocol.sh` | Connect Korium memory | the first edit before a memory search; a finish with nothing saved; a capture over 2,000 characters; a capture filed under another agent's name; a decision saved with no `decided_by` field, or with no word on what it replaces (it checks the field is there, not who it names) |
| `capture-finding-reminder.py` | Connect Korium memory | nothing; reminders only |
| `korium-index-on-stop.sh` and the code index gates in `engram-protocol.sh` | Keep a code index in Korium | a grep for a name the code index holds until the index is asked (and every grep while korium-cli is signed out or Korium does not answer), a search that repeats a name it just answered, and, once, a whole-file read of a file it just placed; the index refresh at the end of a session refuses nothing |
| `commit-attribution-gate.py` | Keep AI attribution out of commits | a commit message or pull request body with an AI co-author line, a session link or a generated-with footer |
| `model-choice-gate.sh` | Ask for a reason before a helper runs on the biggest model | a helper sent to the big model, by the call or by inheriting this session's, with no reason on the first line of its brief; a call that names no model is not asked for a helper whose file in the project's or the plugin's agents folder names one, or for another plugin's helper |

The off switches are environment variables read from the check's own
environment, so a session can't switch a check off for itself:
`MASTHEAD_CODE_GATE`, `MASTHEAD_SEARCH_GATE`, `MASTHEAD_CAPTURE_GATE`,
`MASTHEAD_MODEL_GATE`, `MASTHEAD_BRIEF_GATE`, `MASTHEAD_DONE_GATE` and
`MASTHEAD_INDEX_ON_STOP`, each set to `off`. A switch that a repository's
own committed settings file sets is ignored, so a clone can't turn a check off
for the sessions that open it.
