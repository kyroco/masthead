#!/usr/bin/env bash
# Prove an unexplained Opus dispatch is refused and the rest go through. Haiku is the default for helper
# work; Opus takes a first line `Model-choice: opus, <why>`. Every call goes through agent-brief-gates.sh,
# the hook Claude Code runs on the Agent tool.
set -u
unset MASTHEAD_MODEL_GATE CLAUDE_PLUGIN_OPTION_HAIKU_DEFAULT
HOOKS="$(cd "$(dirname "$0")/.." && pwd)"
pass=0
fail=0

check() {
  if [ "$2" = "$3" ]; then pass=$((pass + 1)); else printf '  FAIL  %s: want %s got %s\n' "$1" "$2" "$3"; fail=$((fail + 1)); fi
}

# A throwaway project and plugin folder, so agent files are under test control.
ROOT="$(mktemp -d)"
mkdir -p "$ROOT/proj/.claude/agents" "$ROOT/conf/agents"
printf -- '---\nname: judge\nmodel: opus\n---\nbody\n' > "$ROOT/conf/agents/judge.md"

# $1 subagent_type, $2 model ("" for none), $3 prompt, $4 effort (optional). Prints deny or allow.
run() {
  local out
  out="$(jq -n --arg t "$1" --arg m "$2" --arg p "$3" --arg e "${4:-}" --arg cwd "$ROOT/proj" \
    '{session_id:"model-choice", cwd:$cwd, tool_name:"Agent", tool_input:({subagent_type:$t, prompt:$p} + (if $m == "" then {} else {model:$m} end) + (if $e == "" then {} else {effort:$e} end))}' \
    | env CLAUDE_PROJECT_DIR="$ROOT/proj" CLAUDE_PLUGIN_ROOT="$ROOT/conf" bash "$HOOKS/agent-brief-gates.sh" 2>/dev/null)"
  [ -n "$out" ] || { echo allow; return; }
  printf '%s' "$out" | jq -r '.hookSpecificOutput.permissionDecision // "allow"' 2>/dev/null | head -1
}

WHY=$'Model-choice: opus, this writes the fix and nothing checks its judgement\nDo the work.'
NONE=$'Fix the bug in Extractor.Pool.'

check "general-purpose, no model, no line"             deny  "$(run general-purpose "" "$NONE")"
check "a Model-choice line that is not the first line" deny  "$(run general-purpose "" $'Do the work.\nModel-choice: opus, because')"
check "a Model-choice line naming another tier"        deny  "$(run general-purpose opus $'Model-choice: haiku, cheap\nDo it.')"
check "Explore on Haiku without effort high"           deny  "$(run Explore haiku "$NONE")"
check "general-purpose with model haiku"               allow "$(run general-purpose haiku "$NONE")"
check "general-purpose, Model-choice: opus line"       allow "$(run general-purpose "" "$WHY")"
check "an agent whose file sets a model"               allow "$(run judge "" "$NONE")"
check "a fork runs on the parent's model"              allow "$(run fork "" "$NONE")"
check "Explore on Haiku at high"                       allow "$(run Explore haiku "$NONE" high)"
check "a plugin agent picks its own model"             allow "$(run acme:rescue "" "$NONE")"
check "MASTHEAD_MODEL_GATE=off"                        allow "$(MASTHEAD_MODEL_GATE=off; export MASTHEAD_MODEL_GATE; run general-purpose "" "$NONE")"

# With the haiku_default install option off, only the Explore rule still runs.
export CLAUDE_PLUGIN_OPTION_HAIKU_DEFAULT=false
check "option off: Explore not on Haiku at high"       deny  "$(run Explore "" "$NONE")"
check "option off: an Opus brief with no line"         allow "$(run general-purpose "" "$NONE")"

rm -rf "$ROOT"
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
