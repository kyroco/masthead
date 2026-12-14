#!/usr/bin/env bash
# json_field.py stands in for jq on a machine without it (MAST-37). These cases check that it does not stop on a lone surrogate in a command, and that a refusal carrying a stray byte still prints.
set -uo pipefail
HELPER="$(cd "$(dirname "$0")/.." && pwd -P)/json_field.py"

pass=0; fail=0

# A lone surrogate, which JSON can carry as \ud800, must not stop the command being read (MAST-37).
out="$(printf '%s' '{"tool_input":{"command":"git push --force origin main # \ud800"}}' | python3 -I "$HELPER" '.tool_input.command' 2>/dev/null)"
case "$out" in "git push --force origin main # "*) pass=$((pass + 1)) ;; *) fail=$((fail + 1)); echo "FAIL: a lone surrogate gave '$out'" >&2 ;; esac
out="$(python3 -I "$HELPER" --deny "$(printf 'x \355\240\200 y')" 2>/dev/null)"
case "$out" in *'"deny"'*) pass=$((pass + 1)) ;; *) fail=$((fail + 1)); echo "FAIL: a refusal with a stray byte printed '$out'" >&2 ;; esac

echo "passed $pass, failed $fail"
[ "$fail" -eq 0 ]
