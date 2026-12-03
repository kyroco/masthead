#!/usr/bin/env bash
# Run every test suite for the shared hooks in this folder; CI runs this on Linux and macOS (.github/workflows/tests.yml).
# Usage: bash hooks/run-tests.sh (CLAUDE_PROJECT_DIR is unset so the calling repo cannot make a hook stand down).
# MASTHEAD_WORKSPACE is unset for the same reason: since MAST-48 the hooks read it as the workspace when
# CLAUDE_PROJECT_DIR is empty, and a session's own value would point every suite at the real repository.
# RUN_ONLY="<label>" runs that one suite. A suite that exits 77 was skipped: its last line says why, and it is not a failure.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
unset CLAUDE_PROJECT_DIR MASTHEAD_WORKSPACE
# A fresh empty folder, not TMPDIR itself: a hook with no workspace set reads the shell's folder as the
# workspace and checks every repository in it, and a long-lived TMPDIR can hold thousands left by old runs.
work="$(mktemp -d "${TMPDIR:-/tmp}/masthead-tests.XXXXXX")" || exit 1
trap 'rm -rf "$work"' EXIT
cd "$work" || exit 1

failed=0
skipped=0
suites=0
run() {
  local label="$1"
  shift
  [ -n "${RUN_ONLY:-}" ] && [ "$RUN_ONLY" != "$label" ] && return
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

run "install options"        bash "$here/tests/run-sh-test.sh"
run "brief gates"            python3 "$here/test-brief-gates.py"
run "shared safety gates"    python3 "$here/test-shared-safety-gates.py"
run "commit attribution"     python3 "$here/test-commit-attribution-gate.py"
run "redundant grep"         bash "$here/test-redundant-grep-gate.sh"
run "code search judge down" bash "$here/tests/gate-discovery-judge-down-test.sh"
run "code search index judge" bash "$here/tests/korium-index-judge-test.sh"
run "code search index hint" bash "$here/tests/korium-index-hint-test.sh"
run "model choice"           bash "$here/tests/model-choice-gate-test.sh"
run "jq stand-in"            bash "$here/tests/json-field-test.sh"
run "reviewer shell scope"   bash "$here/tests/bash-scope-reviewer-test.sh"
run "diagnoser shell scope"  bash "$here/tests/bash-scope-diagnoser-test.sh"
run "review write fence"     bash "$here/tests/review-write-fence-test.sh"
run "secret fetch cases"     python3 "$here/tests/run-block-secret-fetches-cases.py"
run "secret read gate"       python3 "$here/test-secret-gate.py"
run "masked reader"          python3 "$here/tests/read-redacted-test.py"
run "work gates"             python3 "$here/test-work-gates.py"
run "ADR structure gate"     bash "$here/tests/adr-structure-gate-test.sh"
run "generic parts"          python3 "$here/tests/generic-parts-test.py"
run "own ADR folder"         python3 "$here/tests/own-adr-folder-test.py"
run "Elixir hooks"           bash "$here/tests/elixir-hooks-test.sh"
run "push gate"              bash "$here/tests/hard-gate-test.sh"
run "push check script"      bash "$here/tests/push-check-test.sh"
run "warm build"             bash "$here/tests/warm-build-test.sh"
run "scope gate"             bash "$here/tests/scope-gate-test.sh"
run "verdict gate"           bash "$here/tests/verdict-gate-test.sh"
run "index on stop"          bash "$here/tests/korium-index-on-stop-test.sh"
run "tool output scan"       python3 "$here/tests/run-scan-tool-output-cases.py"
run "tool output incident"   python3 "$here/tests/incident-shape-probe.py"
run "instruction rules"      bash "$here/tests/instruction-rules-test.sh"
# macOS runs bash 3.2, which keeps the quotes around a replacement in ${v/x/"y"};
# bash 5 does the same with BASH_COMPAT=4.2, so Linux catches what macOS would (MAST-47).
run "instruction rules, bash 3" env BASH_COMPAT=4.2 bash "$here/tests/instruction-rules-test.sh"
run "issue tracker fact"     python3 "$here/tests/tracker-fact-test.py"
run "architecture doc"       python3 "$here/tests/architecture-doc-test.py"
run "gate fact"              python3 "$here/tests/gate-fact-test.py"
run "gate snags"             python3 "$here/tests/gate-snags-test.py"
run "ships fact"             python3 "$here/tests/ships-fact-test.py"
run "batch run"              python3 "$here/tests/batch-run-test.py"
run "batch go"               python3 "$here/tests/batch-go-test.py"
run "batch setup"            python3 "$here/tests/batch-setup-test.py"
run "bad commit search"      python3 "$here/tests/bad-commit-test.py"
run "batch issues"           python3 "$here/tests/batch-issues-test.py"
run "work graph"             python3 "$here/tests/work-graph-test.py"
run "landing turns"          python3 "$here/tests/landing-turns-test.py"
run "piles"                  python3 "$here/tests/pile-test.py"
run "state folder"           python3 "$here/tests/state-folder-test.py"
run "architecture trial"     python3 "$here/tests/architecture-trial-test.py"
run "architecture alignment" python3 "$here/tests/architecture-alignment-test.py"
run "architecture review"    python3 "$here/tests/architecture-sweep-test.py"
run "migrate issues"         python3 "$here/tests/migrate-issues-test.py"
run "migrate copy"           python3 "$here/tests/migrate-copy-test.py"
run "migrate structure"      python3 "$here/tests/migrate-structure-test.py"
run "migrate copy to github" python3 "$here/tests/migrate-copy-github-test.py"
run "pictures fit"           python3 "$here/../scripts/svgcheck.py" "$here"/../docs/images/*.svg
run "issue edit gate"        python3 "$here/tests/issue-edit-gate-test.py"
run "connector commit gate"  python3 "$here/tests/connector-commit-gate-test.py"
run "adjudicator model"      bash "$here/tests/adjudicator-model-test.sh"
run "repo root"               python3 "$here/tests/repo-root-test.py"
run "proof: brief gates"     bash "$here/proof/brief-gates-selftest.sh"
run "proof: discovery"       bash "$here/proof/gate-discovery-bash-selftest.sh"
run "proof: mark codesearch" bash "$here/proof/mark-codesearch-selftest.sh"
run "proof: mark grep"       bash "$here/proof/mark-grep-selftest.sh"

echo
if [ "$failed" -gt 0 ]; then
  echo "$failed suite(s) failed"
  exit 1
fi
if [ "$skipped" -gt 0 ]; then
  echo "all $((suites - skipped)) suites that ran pass; $skipped skipped, each saying why above"
else
  echo "all $suites suites pass"
fi
