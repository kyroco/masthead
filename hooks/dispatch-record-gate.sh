#!/usr/bin/env bash
# dispatch-record-gate.sh: PreToolUse Agent hook that appends each dispatch's model, outcome and branch to the repo's dispatches.tsv; it never refuses and always exits 0.
# The model is the one the agent runs on: the call's (as the model option filled it in, MAST-116), else the agent file's.
# The outcome is dispatched, or refused when agent-brief-gates.sh passes --refused because a check refused. The row is written before the agent runs, so a dispatch that dies or is declined still has its row.

set -uo pipefail

# The one argument the wrapper may pass: --refused, when a brief check said no.
REFUSED=""
[ "${1:-}" = "--refused" ] && REFUSED=yes

INPUT="$(cat 2>/dev/null || true)"
[ -n "$INPUT" ] || exit 0

# jq reads the call when it is installed, json_field.py when it is not, so every dispatch is recorded without jq too.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || HERE="$(dirname "$0")"
if command -v jq >/dev/null 2>&1; then
  field() { printf '%s' "$INPUT" | jq -r "$1" 2>/dev/null; }
else
  field() { printf '%s' "$INPUT" | python3 -I "$HERE/json_field.py" "$1" 2>/dev/null; }
fi

TOOL="$(field '.tool_name // empty' || true)"
[ "$TOOL" = "Agent" ] || exit 0

PROMPT="$(field '.tool_input.prompt // ""' || true)"
# Skip a payload with no prompt.
[ -n "$PROMPT" ] || exit 0
SUBTYPE="$(field '.tool_input.subagent_type // "(default)"' || echo "(default)")"
NAME="$(field '.tool_input.name // .tool_input.description // "(unnamed)"' || echo "(unnamed)")"
MODEL="$(field '.tool_input.model // "(inherited)"' || echo "(inherited)")"
SID="$(field '.session_id // "nosession"' || echo nosession)"

ROOT="$(field '.cwd // empty' || true)"
[ -n "$ROOT" ] || ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
# The checkout's state folder, from its top: the folder PROJECT_STATE_DIR names, .claude/state when it names
# none. With no answer, nothing is recorded.
RECORD_DIR="$(python3 -I "$HERE/project_fact.py" --root "$ROOT" --state-path 2>/dev/null | head -1)"
[ -n "$RECORD_DIR" ] || exit 0
RECORD="$RECORD_DIR/dispatches.tsv"

# Flatten tabs and newlines so a field stays on one row.
flatten() { printf '%s' "$1" | tr '\t\n' '  ' | sed 's/  */ /g'; }

record() {
  # Append one row, best effort; every failure is ignored.
  mkdir -p "$RECORD_DIR" 2>/dev/null || return 0
  if [ ! -s "$RECORD" ]; then
    printf 'when\tsession\tagent\ttype\tmodel\toutcome\treason\tbranch\n' >> "$RECORD" 2>/dev/null || return 0
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(printf '%s' "$SID" | cut -c1-8)" \
    "$(flatten "$NAME")" "$(flatten "$SUBTYPE")" "$(flatten "$MODEL")" \
    "$1" "$(flatten "$2")" "$(flatten "$BRANCH")" >> "$RECORD" 2>/dev/null || return 0
  return 0
}

# The checkout's branch, so each issue's rows can be told apart; "-" outside a branch.
BRANCH="$(git -C "$ROOT" branch --show-current 2>/dev/null || true)"
[ -n "$BRANCH" ] || BRANCH="-"

# Read the model from the agent's own file (project, then your own, then the plugin's folder) when the call sets none.
agent_file_model() {
  case "$1" in
    ''|*[!A-Za-z0-9_-]*) return 0 ;;
  esac
  local file="${CLAUDE_PROJECT_DIR:-$ROOT}/.claude/agents/$1.md"
  [ -r "$file" ] || file="${HOME:-}/.claude/agents/$1.md"
  [ -r "$file" ] || file="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)}/agents/$1.md"
  [ -r "$file" ] || return 0
  tr -d '\r' < "$file" 2>/dev/null | awk '
    NR == 1 { if ($0 ~ /^---[[:space:]]*$/) { inside = 1; next } else exit }
    inside && /^---[[:space:]]*$/ { exit }
    inside && /^model:/ { sub(/^model:[[:space:]]*/, ""); sub(/[[:space:]]+$/, ""); print; exit }'
}
if [ "$SUBTYPE" = "fork" ]; then
  # A fork runs on the parent's model.
  MODEL="(parent)"
elif [ "$MODEL" = "(inherited)" ]; then
  FROM_FILE="$(agent_file_model "$SUBTYPE")"
  [ -n "$FROM_FILE" ] && MODEL="$FROM_FILE (agent file)"
fi

# The outcome: refused when the wrapper says so, else dispatched.
OUTCOME="dispatched"
[ -n "$REFUSED" ] && OUTCOME="refused"
# The reason column is kept so older rows still line up; nothing is recorded in it now.
record "$OUTCOME" "-"
exit 0
