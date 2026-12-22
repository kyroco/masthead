#!/usr/bin/env bash
# Prove what an Agent call runs on once Masthead's agent-start checks have seen it (MAST-116): a call that names
# no model, for an agent whose file names none, runs on Opus at medium; any other call runs as sent. Every call
# goes through agent-brief-gates.sh, the hook Claude Code runs on the Agent tool.
set -u
unset MASTHEAD_MODEL_GATE CLAUDE_PLUGIN_OPTION_HAIKU_DEFAULT CLAUDE_EFFORT
HOOKS="$(cd "$(dirname "$0")/.." && pwd)"
pass=0
fail=0

check() {
  if [ "$2" = "$3" ]; then pass=$((pass + 1)); else printf '  FAIL  %s: want %s got %s\n' "$1" "$2" "$3"; fail=$((fail + 1)); fi
}

# A throwaway project and plugin folder, so agent files are under test control.
ROOT="$(mktemp -d)"
export TMPDIR="$ROOT/tmp"
mkdir -p "$TMPDIR" "$ROOT/proj/.claude/agents" "$ROOT/conf/agents" "$ROOT/home/.claude/agents"
printf -- '---\nname: judge\nmodel: opus\n---\nbody\n' > "$ROOT/conf/agents/judge.md"
printf -- '---\nname: scout\nmodel: haiku\n---\nbody\n' > "$ROOT/home/.claude/agents/scout.md"

# $1 subagent_type, $2 model ("" for none), $3 prompt, $4 effort on the call (optional), $5 the session's
# effort as Claude Code sends it (optional). Prints "deny", "as sent", "opus at medium" (the model and effort it
# runs on when the hook fills them in, every other field of the call kept), or "changed" when another field moved.
run() {
  local call out
  call="$(jq -n --arg t "$1" --arg m "$2" --arg p "$3" --arg e "${4:-}" '{subagent_type:$t, prompt:$p} + (if $m == "" then {} else {model:$m} end) + (if $e == "" then {} else {effort:$e} end)')"
  out="$(jq -n --argjson c "$call" --arg s "${5:-}" --arg cwd "$ROOT/proj" \
    '{session_id:"model-choice", cwd:$cwd, tool_name:"Agent", tool_input:$c} + (if $s == "" then {} else {effort:{level:$s}} end)' \
    | env HOME="$ROOT/home" CLAUDE_PROJECT_DIR="$ROOT/proj" CLAUDE_PLUGIN_ROOT="$ROOT/conf" bash "$HOOKS/agent-brief-gates.sh" 2>/dev/null)"
  [ -n "$out" ] || { echo "as sent"; return; }
  printf '%s' "$out" | jq -r --argjson c "$call" '.hookSpecificOutput
    | if .permissionDecision == "deny" then "deny"
      elif (.updatedInput | not) then "as sent"
      elif (.updatedInput | del(.model, .effort)) != ($c | del(.model, .effort)) then "changed"
      else "\(.updatedInput.model // "-") at \(.updatedInput.effort // "-")" end' 2>/dev/null | head -1
}

# An Edit in a session at effort $1, through the command hooks.json runs before an edit. Prints deny or allow.
edit() {
  local out
  out="$(jq -n --arg s "$1" --arg f "$ROOT/proj/a.txt" \
    '{session_id:"model-choice", cwd:"'"$ROOT/proj"'", tool_name:"Edit", tool_input:{file_path:$f, old_string:"a", new_string:"b"}, effort:{level:$s}}' \
    | env HOME="$ROOT/home" CLAUDE_PLUGIN_ROOT="$ROOT/conf" bash "$HOOKS/run.sh" model-choice-gate.sh 2>/dev/null)"
  [ -n "$out" ] || { echo "as sent"; return; }
  printf '%s' "$out" | jq -r '.hookSpecificOutput.permissionDecision // "as sent"' 2>/dev/null | head -1
}

# Both answers when they agree, "mixed" when they do not.
both() { if [ "$1" = "$2" ]; then echo "$1"; else echo mixed; fi; }

NONE=$'Fix the bug in Extractor.Pool.'

check "S1 no model, and no agent file names one"       "opus at medium" "$(run general-purpose "" "$NONE")"
check "S1 the call's own effort is kept"               "opus at high"   "$(run Plan "" "$NONE" high)"
check "S2 an agent whose file sets opus"               "as sent"        "$(run judge "" "$NONE")"
check "S2 a haiku agent in ~/.claude/agents"           "as sent"        "$(run scout "" "$NONE")"
check "S2 a plugin agent picks its own model"          "as sent"        "$(run acme:rescue "" "$NONE")"
check "S2 a fork runs on the parent's model"           "as sent"        "$(run fork "" "$NONE")"
check "S3 a call that names opus, no other line"       "as sent"        "$(run general-purpose opus "$NONE")"
check "S3 a call that names haiku"                     "as sent"        "$(run general-purpose haiku "$NONE")"
check "Explore on Haiku without effort high"           deny             "$(run Explore haiku "$NONE")"
check "Explore on Haiku at high"                       "as sent"        "$(run Explore haiku "$NONE" high)"
check "MAST-104 S1 a session at low: edit and agent"   deny             "$(both "$(edit low)" "$(run general-purpose "" "$NONE" high low)")"
check "MAST-104 S2 an agent sent at low"               deny             "$(run general-purpose "" "$NONE" low high)"
check "MAST-104 S3 medium and above go through"        "as sent"        "$(both "$(both "$(edit medium)" "$(run general-purpose haiku "$NONE" medium medium)")" "$(run Explore haiku "$NONE" high max)")"
check "MASTHEAD_MODEL_GATE=off"                        "as sent"        "$(MASTHEAD_MODEL_GATE=off; export MASTHEAD_MODEL_GATE; run general-purpose "" "$NONE")"

# With the haiku_default install option off, only the Explore rule still runs.
export CLAUDE_PLUGIN_OPTION_HAIKU_DEFAULT=false
check "option off: Explore not on Haiku at high"       deny             "$(run Explore "" "$NONE")"
check "option off: no model is left as sent"           "as sent"        "$(run general-purpose "" "$NONE")"

rm -rf "$ROOT"
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
