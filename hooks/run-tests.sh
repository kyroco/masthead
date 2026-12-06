#!/usr/bin/env bash
# Run the test suites for Masthead's hooks and scripts. CI runs this on Linux and macOS (.github/workflows/tests.yml).
#
#   bash hooks/run-tests.sh                every suite (what the push check runs)
#   bash hooks/run-tests.sh --since REF    only the suites that read a file changed since REF
#   RUN_ONLY="<label>" bash hooks/run-tests.sh   that one suite
#
# In GitHub Actions it runs as --since origin/main, so a batch tests only what it changes (MAST-71).
#
# Each suite names the files it reads, after its label. A suite runs when one of those files changed,
# or its own test file did. No suite reads a document (.md, .html, .svg) but the agent files' settings (agents/*.md), so a change to documents alone
# runs nothing. A change to a SHARED file below, or to any file no suite names, runs every suite, so a
# gap in this list never leaves a change untested.
#
# CLAUDE_PROJECT_DIR and MASTHEAD_WORKSPACE are unset so the calling repository cannot make a hook stand
# down or point a suite at the real repository (MAST-48). A suite that exits 77 was skipped: its last line
# says why, and it is not a failure.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
top="$(cd "$here/.." && pwd -P)"
unset CLAUDE_PROJECT_DIR MASTHEAD_WORKSPACE
svgs=("$top"/docs/images/*.svg)
set -f # the file patterns below are matched with case, never expanded against a folder

# Files many suites read through other hooks: a change to one runs everything.
SHARED="hooks/project_fact.py hooks/run.sh hooks/json_field.py hooks/hooks.json hooks/run-tests.sh"
# Files no suite reads: a change to these alone runs nothing.
DOCUMENTS="*.md *.html *.svg LICENSE NOTICE .gitignore scripts/build-explainer.py .claude/settings.json
  .claude-plugin/marketplace.json hooks/proof/gate-redundant-grep-selftest.sh"
# The memory protocol and the gates it calls.
ENGRAM="hooks/engram-protocol.sh hooks/agent-brief-gates.sh hooks/dispatch-record-gate.sh hooks/model-choice-gate.sh
  hooks/korium-index-hint.py hooks/korium-index-judge.py hooks/shell-search-pattern.py hooks/review-write-fence.py
  .claude-plugin/plugin.json"
SHELL_SCOPE="hooks/bash-scope-reviewer.sh hooks/bash-scope-diagnoser.sh hooks/reviewer_shapes.py hooks/review-write-fence.py"
SECRETS="hooks/block-secret-reads.py hooks/block-secret-fetches.py hooks/read-redacted.py hooks/tests/block-secret-fetches-cases.txt"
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
  "") [ "${GITHUB_ACTIONS:-}" = true ] && [ -z "${RUN_ONLY:-}" ] && since=origin/main ;;
  *) echo "usage: bash hooks/run-tests.sh [--since REF]" >&2; exit 2 ;;
esac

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
cd "$work" || exit 1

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
      case "$path" in agents/*.md) ;; *) matches "$path" $DOCUMENTS && continue ;; esac # agent settings are read (MAST-74)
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
run "install options"         "hooks/commit-attribution-gate.py hooks/korium-index-on-stop.sh hooks/untrusted-domain-deny.py $ENGRAM" \
  bash "$here/tests/run-sh-test.sh"
run "brief gates"             "$ENGRAM" python3 "$here/test-brief-gates.py"
run "shared safety gates"     "hooks/untrusted-domain-deny.py $ENGRAM" python3 "$here/test-shared-safety-gates.py"
run "commit attribution"      "hooks/commit-attribution-gate.py" python3 "$here/test-commit-attribution-gate.py"
run "redundant grep"          "$ENGRAM" bash "$here/test-redundant-grep-gate.sh"
run "code search judge down"  "$ENGRAM" bash "$here/tests/gate-discovery-judge-down-test.sh"
run "code search index judge" "$ENGRAM" bash "$here/tests/korium-index-judge-test.sh"
run "code search index hint"  "$ENGRAM" bash "$here/tests/korium-index-hint-test.sh"
run "model choice"            "hooks/model-choice-gate.sh" bash "$here/tests/model-choice-gate-test.sh"
run "jq stand-in"             "" bash "$here/tests/json-field-test.sh"
run "reviewer shell scope"    "$SHELL_SCOPE" bash "$here/tests/bash-scope-reviewer-test.sh"
run "diagnoser shell scope"   "$SHELL_SCOPE" bash "$here/tests/bash-scope-diagnoser-test.sh"
run "review write fence"      "$SHELL_SCOPE" bash "$here/tests/review-write-fence-test.sh"
run "secret fetch cases"      "$SECRETS" python3 "$here/tests/run-block-secret-fetches-cases.py"
run "secret read gate"        "$SECRETS" python3 "$here/test-secret-gate.py"
run "masked reader"           "$SECRETS" python3 "$here/tests/read-redacted-test.py"
run "work gates"              "hooks/irreversible-action-gate.sh hooks/web-to-memory-gate.py hooks/skill-review-gate.py
  hooks/prime-context.py hooks/test-shared-safety-gates.py skills/setup/batch.py" python3 "$here/test-work-gates.py"
run "ADR structure gate"      "$ADR" bash "$here/tests/adr-structure-gate-test.sh"
run "generic parts"           "$ADR $ENGRAM" python3 "$here/tests/generic-parts-test.py"
run "own ADR folder"          "$ADR" python3 "$here/tests/own-adr-folder-test.py"
run "Elixir hooks"            "hooks/elixir-toolchain-env.sh hooks/elixir-format-after-edit.sh" bash "$here/tests/elixir-hooks-test.sh"
run "push gate"               "$PUSH" bash "$here/tests/hard-gate-test.sh"
run "push check script"       "$PUSH" bash "$here/tests/push-check-test.sh"
run "warm build"              "skills/work-on/warm-build.sh" bash "$here/tests/warm-build-test.sh"
run "scope gate"              "hooks/scope-gate.py" bash "$here/tests/scope-gate-test.sh"
run "verdict gate"            "hooks/verdict-gate.sh" bash "$here/tests/verdict-gate-test.sh"
run "index on stop"           "hooks/korium-index-on-stop.sh" bash "$here/tests/korium-index-on-stop-test.sh"
run "tool output scan"        "hooks/scan-tool-output-for-secrets.py" python3 "$here/tests/run-scan-tool-output-cases.py"
run "tool output incident"    "hooks/scan-tool-output-for-secrets.py" python3 "$here/tests/incident-shape-probe.py"
run "issue tracker fact"      "skills/setup/push-check.sh .claude/push-check.sh" python3 "$here/tests/tracker-fact-test.py"
run "architecture doc"        "skills/setup/architecture-doc.py" python3 "$here/tests/architecture-doc-test.py"
run "gate fact"               "$BATCH" python3 "$here/tests/gate-fact-test.py"
run "gate snags"              "$BATCH" python3 "$here/tests/gate-snags-test.py"
run "ships fact"              "$BATCH" python3 "$here/tests/ships-fact-test.py"
run "batch run"               "$BATCH" python3 "$here/tests/batch-run-test.py"
run "batch go"                "$BATCH skills/work-on/graph.py" python3 "$here/tests/batch-go-test.py"
run "batch setup"             "$BATCH" python3 "$here/tests/batch-setup-test.py"
run "batch issues"            "$BATCH" python3 "$here/tests/batch-issues-test.py"
run "work graph"              "skills/work-on/graph.py" python3 "$here/tests/work-graph-test.py"
run "landing turns"           "$PUSH" python3 "$here/tests/landing-turns-test.py"
run "check after"             "$PUSH skills/work-on/pile-check.py skills/work-on/batch-go.py hooks/tests/landing-turns-test.py" \
  python3 "$here/tests/check-after-test.py"
run "agent settings"          "agents/*.md" python3 "$here/tests/agent-settings-test.py"
run "state folder"            "hooks/*" python3 "$here/tests/state-folder-test.py"
run "architecture trial"      "" python3 "$here/tests/architecture-trial-test.py"
run "architecture alignment"  "$ADR" python3 "$here/tests/architecture-alignment-test.py"
run "architecture review"     "skills/setup/architecture-sweep.py skills/setup/architecture-doc.py" \
  python3 "$here/tests/architecture-sweep-test.py"
run "migrate issues"          "$MIGRATE" python3 "$here/tests/migrate-issues-test.py"
run "migrate copy"            "$MIGRATE" python3 "$here/tests/migrate-copy-test.py"
run "migrate structure"       "$MIGRATE" python3 "$here/tests/migrate-structure-test.py"
run "migrate copy to github"  "$MIGRATE" python3 "$here/tests/migrate-copy-github-test.py"
# Checks that the pictures diagrams.py draws fit their boxes; a change to an .svg alone runs nothing.
run "pictures fit"            "scripts/diagrams.py" python3 "$top/scripts/svgcheck.py" "${svgs[@]}"
run "issue edit gate"         "hooks/issue-edit-gate.py" python3 "$here/tests/issue-edit-gate-test.py"
run "connector commit gate"   "hooks/connector-commit-gate.py hooks/hard-gate.sh" python3 "$here/tests/connector-commit-gate-test.py"
run "repo root"               "hooks/* skills/setup/gate.py skills/work-on/*" python3 "$here/tests/repo-root-test.py"
run "proof: brief gates"      "$ENGRAM" bash "$here/proof/brief-gates-selftest.sh"
run "proof: discovery"        "$ENGRAM" bash "$here/proof/gate-discovery-bash-selftest.sh"
run "proof: mark codesearch"  "$ENGRAM" bash "$here/proof/mark-codesearch-selftest.sh"
run "proof: mark grep"        "$ENGRAM" bash "$here/proof/mark-grep-selftest.sh"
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
