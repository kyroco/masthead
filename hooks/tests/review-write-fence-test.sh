#!/usr/bin/env bash
# review-write-fence-test.sh: a reviewer writes only its own findings file and its scratch folder.
#
# Feeds review-write-fence.py PreToolUse payloads against a throwaway checkout and asserts which writes it refuses.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
HOOK="$SCRIPT_DIR/../review-write-fence.py"
pass=0
fail=0

W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT
W="$(cd "$W" && pwd -P)"
mkdir -p "$W/repo/.git" "$W/repo/.claude/state/review" "$W/repo/lib" "$W/norepo/.claude/state/review"
echo x > "$W/repo/lib/a.ex"
ln -s "$W/repo/lib/a.ex" "$W/repo/.claude/state/review/findings-reviewer-planted.json"
# The session's own repository; it states no PROJECT_STATE_DIR, so the default folder is in play.
export CLAUDE_PROJECT_DIR="$W/repo"

# case_ <expect: allow|deny> <label> <json>
case_() {
  local got
  if printf '%s' "$3" | python3 "$HOOK" | grep -q '"permissionDecision": "deny"'; then got=deny; else got=allow; fi
  if [ "$got" = "$1" ]; then pass=$((pass + 1)); else fail=$((fail + 1)); printf 'FAIL  %s: expected %s, got %s\n' "$2" "$1" "$got" >&2; fi
}

# p <agent_type or ""> <path> [cwd]: a Write call as Claude Code sends it.
p() {
  local field=""
  [ -n "$1" ] && field="\"agent_type\": \"$1\","
  printf '{"tool_name": "Write", %s "cwd": "%s", "tool_input": {"file_path": "%s", "content": "[]"}}' "$field" "${3:-$W/repo}" "$2"
}

R="$W/repo/.claude/state/review"
case_ allow "reviewer writes its findings file"        "$(p masthead:reviewer "$R/findings-reviewer-contract.json")"
case_ allow "security reviewer writes a named findings file" "$(p masthead:security-reviewer "$R/findings-security-reviewer-devop.json")"
case_ allow "architecture reviewer writes a sweep findings file" "$(p masthead:architecture-reviewer "$R/findings-architecture-reviewer-sweep-1-boundaries.json")"
case_ allow "a relative findings path from the root"   "$(p masthead:reviewer ".claude/state/review/findings-reviewer-omission.json")"
case_ deny  "reviewer writes source"                   "$(p masthead:reviewer "$W/repo/lib/a.ex")"
case_ deny  "architecture reviewer writes source"      "$(p masthead:architecture-reviewer "$W/repo/lib/a.ex")"
case_ deny  "reviewer writes the security findings"    "$(p masthead:reviewer "$R/findings-security-reviewer.json")"
case_ allow "another plugin's reviewer is not fenced"  "$(p acme:reviewer "$W/repo/lib/a.ex")"
case_ allow "the main session writes source"           "$(p "" "$W/repo/lib/a.ex")"
case_ deny  "a traversal out of the review folder"     "$(p masthead:reviewer "$R/../../lib/findings-reviewer-x.json")"
case_ deny  "a symlinked findings file"                "$(p masthead:reviewer "$R/findings-reviewer-planted.json")"
case_ deny  "a review folder outside any checkout"     "$(p masthead:reviewer "$W/norepo/.claude/state/review/findings-reviewer-x.json")"
case_ deny  "an unparseable payload"                   "not json"

# The scratch folder: a throwaway copy a reviewer may change to run a test, never the checkout under review.
mkdir -p "$R/scratch"
ln -s "$W/repo/lib" "$R/scratch/out"
case_ allow "a scratch folder not made yet"            "$(p masthead:reviewer "$R/scratch/new/deep/x.exs")"
case_ deny  "a scratch path through a symlinked folder" "$(p masthead:reviewer "$R/scratch/out/a.ex")"

# A repo whose settings state PROJECT_STATE_DIR keeps its review folder there.
mkdir -p "$W/repo3/.git" "$W/repo3/.kyroco/review" "$W/repo3/.claude"
echo '{"env": {"PROJECT_STATE_DIR": ".kyroco"}}' > "$W/repo3/.claude/settings.json"
export CLAUDE_PROJECT_DIR="$W/repo3"
case_ allow "a repo's own state folder takes the findings" "$(p masthead:reviewer "$W/repo3/.kyroco/review/findings-reviewer-x.json" "$W/repo3")"

printf '[review-write-fence-test] %d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
