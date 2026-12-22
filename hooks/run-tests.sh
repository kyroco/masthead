#!/usr/bin/env bash
# Run the test suites for Masthead's hooks and scripts. CI runs this on Linux and macOS (.github/workflows/tests.yml).
#
#   bash hooks/run-tests.sh                every suite (what the push check runs)
#   bash hooks/run-tests.sh --all          every suite, on GitHub too (what a release runs)
#   bash hooks/run-tests.sh --since REF    only the suites that read a file changed since REF
#   RUN_ONLY="<label>" bash hooks/run-tests.sh   that one suite
#
# With no option, in GitHub Actions it runs as --since origin/main, so a batch tests only what it changes.
#
# Each suite names the files it reads, after its label. A suite runs when one of those files changed,
# or its own test file did. No suite reads a document (.md, .html, .svg) but the agent files' settings (agents/*.md), so a change to documents alone
# runs nothing. A change to a SHARED file below, or to any file no suite names, runs every suite, so a
# gap in this list never leaves a change untested.
#
# CLAUDE_PROJECT_DIR, MASTHEAD_WORKSPACE and CLAUDE_EFFORT are unset so the calling session cannot make a hook stand
# down or point a suite at the real repository. A suite that exits 77 was skipped: its last line
# says why, and it is not a failure.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
top="$(cd "$here/.." && pwd -P)"
unset CLAUDE_PROJECT_DIR MASTHEAD_WORKSPACE CLAUDE_EFFORT
set -f # the file patterns below are matched with case, never expanded against a folder

# Files many suites read through other hooks: a change to one runs everything.
SHARED="hooks/project_fact.py hooks/run.sh hooks/json_field.py hooks/hooks.json hooks/run-tests.sh"
# Files no suite reads: a change to these alone runs nothing.
DOCUMENTS="*.md *.html *.svg LICENSE NOTICE .gitignore scripts/build-explainer.py .claude/settings.json
  .claude-plugin/marketplace.json"
# The memory protocol and the gates it calls.
ENGRAM="hooks/engram-protocol.sh hooks/agent-brief-gates.sh hooks/dispatch-record-gate.sh hooks/model-choice-gate.sh hooks/designer-gate.py hooks/db_program.py
  hooks/review-write-fence.py
  .claude-plugin/plugin.json"
SHELL_SCOPE="hooks/shell-read-only.py hooks/db_program.py hooks/review-write-fence.py"
SECRETS="hooks/block-secret-reads.py hooks/block-secret-fetches.py"
ADR="hooks/adr-sections-gate.py hooks/adr-structure-gate.sh hooks/adr_shape.py hooks/prime-context.py"
BATCH="skills/setup/gate.py skills/setup/batch.py skills/setup/batch-starter.yml skills/work-on/batch-go.py
  skills/work-on/batch-issues.py skills/work-on/red-run.py .github/workflows/batch-plan.yml .github/workflows/batch-move.yml
  .github/workflows/masthead-batch.yml .claude/gate.json hooks/ci_change_ok.py hooks/tests/fake_gh.py hooks/tests/fake-gh.py"
PUSH="hooks/hard-gate.sh hooks/ci_change_ok.py skills/work-on/graph.py skills/setup/push-check.sh .claude/push-check.sh
  .claude/push-check.cmd"
MIGRATE="skills/migrate-issues/migrate.py"

since=""
case "${1:-}" in
  --since) since="${2:?--since needs a git ref, such as origin/main}" ;;
  --all) ;;
  "") [ "${GITHUB_ACTIONS:-}" = true ] && [ -z "${RUN_ONLY:-}" ] && since=origin/main ;;
  *) echo "usage: bash hooks/run-tests.sh [--all | --since REF]" >&2; exit 2 ;;
esac

# After a red batch run (MAST-113), the Gate sets GATE_SINCE to the red run's commit, GATE_RERUN to the jobs that
# failed or were cancelled there (a JSON list), and GATE_JOB to this job's name. A job that passed there retests
# only what changed since that commit; a job on the list, or a list that cannot be read, runs as before.
if [ "$since" = origin/main ] && [ "${GITHUB_ACTIONS:-}" = true ] && [ -n "${GATE_SINCE:-}" ] && [ -n "${GATE_JOB:-}" ] \
   && printf '%s' "$GATE_SINCE" | grep -qE '^[0-9a-f]{40}$' \
   && python3 -c 'import json, sys
names = json.loads(sys.argv[1])
sys.exit(1 if not isinstance(names, list) or any(str(n).split(" / ")[-1] == sys.argv[2] for n in names) else 0)' \
        "${GATE_RERUN:-}" "$GATE_JOB" 2>/dev/null \
   && git -C "$top" fetch --quiet --no-tags --depth=1 origin "$GATE_SINCE" 2>/dev/null; then
  echo "$GATE_JOB passed on the red run's commit, so only what changed since it runs."
  since="$GATE_SINCE"
fi

# changed: the files that differ from $since, one per line, or "all" when that cannot be read.
changed=""
if [ -n "$since" ]; then
  if [ "$since" = origin/main ] && [ "${GITHUB_ACTIONS:-}" = true ]; then
    git -C "$top" fetch --quiet --no-tags --depth=1 origin +refs/heads/main:refs/remotes/origin/main 2>/dev/null
  fi
  if changed="$(git -C "$top" diff --no-renames --name-only "$since" -- 2>/dev/null)"; then
    echo "Changed since $since: $(printf '%s\n' "$changed" | grep -c .) file(s)."
  else
    echo "Could not compare with $since, so every suite runs."
    changed=all
  fi
fi

matches() { # matches PATH PATTERNS...: is PATH one of the patterns (a * matches a / too)?
  local path="$1" pattern
  shift
  for pattern in $*; do
    case "$path" in $pattern) return 0 ;; esac
  done
  return 1
}

# A fresh empty folder, not TMPDIR itself: a hook with no workspace set reads the shell's folder as the
# workspace and checks every repository in it, and a long-lived TMPDIR can hold thousands left by old runs.
work="$(mktemp -d "${TMPDIR:-/tmp}/masthead-tests.XXXXXX")" || exit 1
trap 'rm -rf "$work"' EXIT
# What a test puts in the temp folder goes in it too, so a test that leaves something leaves it here.
mkdir "$work/cwd" "$work/tmp" || exit 1
export TMPDIR="$work/tmp"
cd "$work/cwd" || exit 1

failed=0
skipped=0
suites=0
passed_over=0
named=""
# run LABEL "FILES IT READS" COMMAND...: the command's own arguments under the plugin, documents aside,
# count as read too.
# With collect=1 it only notes what each suite reads, so a changed file no suite names can be found first.
run() {
  local label="$1" reads="$2" arg path
  shift 2
  for arg in "$@"; do
    case "$arg" in "$top"/*) matches "${arg#"$top"/}" $DOCUMENTS || reads="$reads ${arg#"$top"/}" ;; esac
  done
  if [ -n "${collect:-}" ]; then
    named="$named $reads"
    return
  fi
  [ -n "${RUN_ONLY:-}" ] && [ "$RUN_ONLY" != "$label" ] && return
  if [ -n "$since" ] && [ "$changed" != all ]; then
    local hit=""
    while IFS= read -r path; do
      [ -n "$path" ] || continue
      case "$path" in agents/*.md) ;; *) matches "$path" $DOCUMENTS && continue ;; esac # agent settings are read
      matches "$path" $reads && { hit=1; break; }
    done <<< "$changed"
    if [ -z "$hit" ]; then
      passed_over=$((passed_over + 1))
      return
    fi
  fi
  suites=$((suites + 1))
  local out status
  out="$("$@" 2>&1)"
  status=$?
  if [ "$status" -eq 0 ]; then
    printf 'ok    %-28s %s\n' "$label" "$(printf '%s' "$out" | tail -1 | cut -c1-90)"
  elif [ "$status" -eq 77 ]; then
    skipped=$((skipped + 1))
    printf 'skip  %-28s %s\n' "$label" "$(printf '%s' "$out" | tail -1)"
  else
    failed=$((failed + 1))
    printf 'FAIL  %-28s\n' "$label"
    printf '%s\n' "$out" | tail -15
  fi
}

suites_in_order() {
run "install options"         "hooks/commit-attribution-gate.py hooks/untrusted-domain-deny.py $ENGRAM" \
  bash "$here/tests/run-sh-test.sh"
run "brief gates"             "hooks/helper-gate.py $ENGRAM" python3 "$here/test-brief-gates.py"
run "shared safety gates"     "hooks/untrusted-domain-deny.py hooks/helper-gate.py agents/masthead-reviewer.md agents/security-reviewer.md $ENGRAM" python3 "$here/test-shared-safety-gates.py"
run "commit attribution"      "hooks/commit-attribution-gate.py" python3 "$here/test-commit-attribution-gate.py"
run "model choice"            "hooks/helper-gate.py hooks/hooks.json hooks/run.sh $ENGRAM" bash "$here/tests/model-choice-gate-test.sh"
run "read-only shell"         "$SHELL_SCOPE" python3 "$here/tests/shell-read-only-test.py"
run "database designer gate"  "hooks/helper-gate.py $ENGRAM" python3 "$here/tests/designer-gate-test.py"
run "code search answer"      "hooks/code-search-answer.py" python3 "$here/tests/code-search-answer-test.py"
run "review write fence"      "$SHELL_SCOPE" bash "$here/tests/review-write-fence-test.sh"
run "secret read gate"        "$SECRETS" python3 "$here/test-secret-gate.py"
run "work gates"              "hooks/irreversible-action-gate.sh hooks/web-to-memory-gate.py hooks/skill-review-gate.py
  hooks/prime-context.py" python3 "$here/test-work-gates.py"
run "ADR structure gate"      "$ADR" bash "$here/tests/adr-structure-gate-test.sh"
run "generic parts"           "$ADR" python3 "$here/tests/generic-parts-test.py"
run "Elixir hooks"            "hooks/elixir-toolchain-env.sh hooks/elixir-format-after-edit.sh" bash "$here/tests/elixir-hooks-test.sh"
run "push gate"               "$PUSH" bash "$here/tests/hard-gate-test.sh"
run "push check script"       "$PUSH" bash "$here/tests/push-check-test.sh"
run "warm build"              "skills/work-on/warm-build.sh" bash "$here/tests/warm-build-test.sh"
run "scope gate"              "hooks/scope-gate.py" bash "$here/tests/scope-gate-test.sh"
run "verdict gate"            "hooks/verdict-gate.sh" bash "$here/tests/verdict-gate-test.sh"
run "tool output scan"        "hooks/scan-tool-output-for-secrets.py" python3 "$here/tests/run-scan-tool-output-cases.py"
run "issue tracker fact"      "" python3 "$here/tests/tracker-fact-test.py"
run "architecture doc"        "skills/setup/architecture-doc.py hooks/project_fact.py" python3 "$here/tests/architecture-doc-test.py"
run "gate fact"               "skills/setup/gate.py skills/setup/batch-starter.yml" python3 "$here/tests/gate-fact-test.py"
run "gate snags"              "skills/setup/gate.py skills/setup/batch-starter.yml" python3 "$here/tests/gate-snags-test.py"
run "ships fact"              "" python3 "$here/tests/ships-fact-test.py"
run "batch run"               "$BATCH" python3 "$here/tests/batch-run-test.py"
run "batch go"                "$BATCH skills/work-on/graph.py" python3 "$here/tests/batch-go-test.py"
run "batch setup"             "skills/setup/batch.py skills/setup/gate.py skills/setup/batch-starter.yml hooks/tests/fake_gh.py" python3 "$here/tests/batch-setup-test.py"
run "batch issues"            "skills/work-on/batch-issues.py skills/work-on/red-run.py hooks/tests/fake-gh.py" python3 "$here/tests/batch-issues-test.py"
run "work graph"              "skills/work-on/graph.py" python3 "$here/tests/work-graph-test.py"
run "hand in"                 "skills/work-on/hand-in.py" python3 "$here/tests/hand-in-test.py"
run "helper gate"             "hooks/helper-gate.py agents/*.md $ENGRAM $SHELL_SCOPE" python3 "$here/tests/helper-gate-test.py"
run "state folder"            "hooks/run.sh hooks/project_fact.py hooks/skill-review-gate.py hooks/commit-attribution-gate.py" python3 "$here/tests/state-folder-test.py"
run "architecture alignment"  "$ADR" python3 "$here/tests/architecture-alignment-test.py"
run "architecture review"     "skills/setup/architecture-sweep.py skills/setup/architecture-doc.py" \
  python3 "$here/tests/architecture-sweep-test.py"
run "migrate issues"          "$MIGRATE" python3 "$here/tests/migrate-test.py"
run "issue edit gate"         "hooks/issue-edit-gate.py" python3 "$here/tests/issue-edit-gate-test.py"
run "connector commit gate"   "hooks/connector-commit-gate.py" python3 "$here/tests/connector-commit-gate-test.py"
run "korium questions"        "hooks/korium-questions-cli.py" python3 "$here/tests/korium-questions-test.py"
run "repo root"               "hooks/* skills/work-on/warm-build.sh" python3 "$here/tests/repo-root-test.py"
}

# A changed file that is shared, or that no suite and no document pattern names, runs everything.
if [ -n "$since" ] && [ "$changed" != all ]; then
  collect=1 suites_in_order
  while IFS= read -r path; do
    [ -n "$path" ] || continue
    if matches "$path" $SHARED; then
      echo "$path is read by many suites, so every suite runs."; changed=all; break
    fi
    case "$path" in agents/*.md) matches "$path" $named && continue ;; *) matches "$path" $DOCUMENTS $named && continue ;; esac
    echo "No suite names $path, so every suite runs."; changed=all; break
  done <<< "$changed"
fi
suites_in_order

echo
if [ -n "$since" ] && [ "$changed" != all ]; then
  echo "$passed_over suite(s) not run: nothing they read changed since $since."
fi
if [ "$failed" -gt 0 ]; then
  echo "$failed suite(s) failed"
  exit 1
fi
if [ "$skipped" -gt 0 ]; then
  echo "all $((suites - skipped)) suites that ran pass; $skipped skipped, each saying why above"
elif [ "$suites" -eq 0 ]; then
  echo "no suite needed to run"
else
  echo "all $suites suites pass"
fi
