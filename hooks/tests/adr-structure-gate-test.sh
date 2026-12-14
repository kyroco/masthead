#!/usr/bin/env bash
# Tests for adr-structure-gate.sh, each in a throwaway git repository holding
# one changed ADR, opted in with ADR_DIR=docs/adr as /setup writes it. Each ADR
# is 200 KB, larger than a pipe buffer: a 77 KB ADR was once refused for a
# section it had.
#
# Run from anywhere: bash hooks/tests/adr-structure-gate-test.sh

set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
GATE="$HERE/../adr-structure-gate.sh"
# Stop on a failed mktemp: bash 3.2 takes cd "" as success, so T would be the
# working directory and the trap would delete it.
T="$(mktemp -d "${TMPDIR:-/tmp}/adr-structure-gate-test.XXXXXX")" || exit 1
T="$(cd "$T" && pwd)" || exit 1
trap 'rm -rf "$T"' EXIT

pass=0
failures=0

FILLER="$(awk 'BEGIN { for (i = 0; i < 2500; i++) printf "Filler line %05d, long enough to make the ADR larger than any pipe buffer.\n", i }')"

# $1 = case name, $2 = the ADR body. Commits a first file so the repository
# has a HEAD, then writes $2 as a new, uncommitted ADR.
repo() {
  local r="$T/$1"
  mkdir -p "$r/docs/adr"
  git -C "$r" init -q
  echo "first" > "$r/README.md"
  git -C "$r" add . >/dev/null
  git -C "$r" -c core.hooksPath=/dev/null -c user.name=t -c user.email=t@example.com commit -q -m first
  printf '%s\n' "$2" > "$r/docs/adr/ADR-9999-test.md"
  echo "$r"
}

# $1 = expected exit, $2 = label, $3 = repo, $4 = stdin payload.
expect() {
  local code=0
  (cd "$3" && printf '%s' "$4" | ADR_DIR=docs/adr bash "$GATE") >/dev/null 2>&1 || code=$?
  if [ "$code" -eq "$1" ]; then pass=$((pass + 1)); else echo "FAIL - $2: expected exit $1, got $code"; failures=$((failures + 1)); fi
}

sections() {
  cat <<'MD'
# ADR-9999: a test decision

## Status

Accepted

## Principle Alignment

P7.

## Context

See `lib/app/decision.ex:1`.

## Options Considered

One.

## Decision

This one.

## Rationale

Because.

## Acceptance Criteria

- AC-1: the first observable thing.
- AC-2: the second observable thing.

## You Are Done When

Both criteria hold.
MD
}

FALSIFIABILITY="## Falsifiability

If it breaks, revisit."

r="$(repo complete "$(sections)
$FALSIFIABILITY
$FILLER")"
expect 0 "a 200 KB ADR with every section passes" "$r" ""

r="$(repo missing "$(sections)
$FILLER")"
expect 2 "a 200 KB ADR missing Falsifiability blocks the main session's stop" "$r" '{"session_id":"s"}'
expect 0 "a named agent's stop is not held" "$r" '{"agent_name":"reviewer"}'

claims() {
  printf '%s\n%s\n\n### Factual Claims\n\n- The table has an index. %s\n\n%s\n' \
    "$(sections)" "$FALSIFIABILITY" "$1" "$FILLER"
}
expect 2 "Factual Claims with no verification marker block" "$(repo claims-unmarked "$(claims '')")" ""
expect 0 "Factual Claims marked verified pass" "$(repo claims-marked "$(claims '[verified: code]')")" ""

# A committed record in an older shape.
r="$(repo committed-old "# ADR-9999

## Status

Accepted

## Decision

Old shape.")"
git -C "$r" add . >/dev/null
git -C "$r" -c core.hooksPath=/dev/null -c user.name=t -c user.email=t@example.com commit -q -m more
printf '%s\n' "# ADR-9999

## Status

Superseded

## Decision

Old shape." > "$r/docs/adr/ADR-9999-test.md"
expect 0 "a committed record in an older shape can change without adding sections" "$r" ""
printf '%s\n' "# ADR-9999

## Status

Superseded" > "$r/docs/adr/ADR-9999-test.md"
expect 2 "a change that drops one of its sections blocks" "$r" ""

r="$T/no-adr"
mkdir -p "$r"
git -C "$r" init -q
echo "x" > "$r/notes.md"
expect 0 "a change with no ADR in it passes" "$r" ""

echo "$pass passed, $failures failed"
[ "$failures" -eq 0 ]
