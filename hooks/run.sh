#!/usr/bin/env bash
# run.sh: run one Masthead hook by name, unless the install option that governs it is off.
# Options arrive as CLAUDE_PLUGIN_OPTION_<KEY>; an unset option keeps the hook on, so a copy of
# these files outside a plugin behaves as it always did.
name="${1:-}"
[ -n "$name" ] || exit 0
shift
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
[ -f "$here/$name" ] || exit 0
# An off switch the repository's own files set is ignored, so a cloned repository cannot switch a check off:
# its settings.json, and a settings.local.json git tracks. project_fact.py reads both files, in
# the order Claude Code applies them, so a hook's facts and this list come from the one reader.
proj="${CLAUDE_PROJECT_DIR:-}"
if [ -n "$proj" ]; then
  if keys="$(python3 -I "$here/project_fact.py" --repo-switch-keys 2>/dev/null)"; then
    for key in $keys; do
      case "$key" in *[!A-Za-z0-9_]*|'') continue ;; esac
      unset "$key"
    done
  else
    # The reader did not run, so which switches the repository set is unknown: every switch is ignored and
    # every gate runs, and the session is told (rule 2: never a silent allow).
    for key in $(compgen -e); do
      case "$key" in MASTHEAD_*|CLAUDE_PLUGIN_OPTION_*|*_GATE) unset "$key" ;; esac
    done
    echo "Masthead: project_fact.py could not say which switches this repository's settings set (python3 did not run it), so every Masthead switch is ignored and every gate is on." >&2
  fi
fi
off() { case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in false|0|no|off) return 0 ;; *) return 1 ;; esac; }
korium_off() { off "${CLAUDE_PLUGIN_OPTION_KORIUM:-${MASTHEAD_KORIUM:-on}}"; }
case "$name" in
  engram-protocol.sh)
    # The Korium memory gates: only with a connected Korium. The plugin's default is off.
    korium_off && exit 0 ;;
  capture-finding-reminder.py)
    korium_off && exit 0 ;;
  korium-questions-cli.py)
    # This one says yes for the person, so doubt means off, and the question box shows: when the memory
    # option is not set, and when any settings file in the checkout names a variable that decides it.
    # The script is Korium's, word for word, so its switches are read here.
    off "${CLAUDE_PLUGIN_OPTION_KORIUM:-${MASTHEAD_KORIUM:-off}}" && exit 0
    off "${MASTHEAD_KORIUM_QUESTIONS:-on}" && exit 0
    [ -n "$proj" ] || exit 0
    [ "$(python3 -I "$here/project_fact.py" --settings-clear-of CLAUDE_PLUGIN_OPTION_KORIUM MASTHEAD_KORIUM \
      MASTHEAD_KORIUM_QUESTIONS CLAUDE_CODE_ENTRYPOINT 2>/dev/null)" = clear ] || exit 0 ;;
  code-search-answer.py)
    # Answers a code search from the code index: only with the code index option on.
    off "${CLAUDE_PLUGIN_OPTION_CODE_INDEX:-on}" && exit 0 ;;
  commit-attribution-gate.py)
    off "${CLAUDE_PLUGIN_OPTION_STRICT_COMMITS:-on}" && exit 0 ;;
esac
case "$name" in
  *.py) exec python3 "$here/$name" "$@" ;;
  *.sh) exec bash "$here/$name" "$@" ;;
  *) exit 0 ;;
esac
