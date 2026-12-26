#!/usr/bin/env bash
# Korium memory protocol: the gates that make search-before-edit, capture-before-finish and an honest brief mechanical.
# Runs in every repo through shared-run.sh; nothing here names one repository.
#
# Modes, each wired on one hook event:
#   mark-search, mark-capture, mark-edit  (PostToolUse) record a search, a capture, an edit
#   gate-edit         refuses the first edit until a Korium search ran
#   gate-verify-brief  refuses a security-reviewer brief with no claims list, and an architecture-reviewer brief without the ADR alignment lines or the architecture doc the project records
#   gate-capture      refuses a capture by an agent that saves nothing (a blind reviewer), a capture before the session searched Korium, a capture over 2,000 characters, a decision with no decider or no word on what it replaces, and a subagent capture filed under another agent's name
#   gate-substop      refuses one helper finish with no capture, never one by an agent that saves nothing
# The helper finish check refuses once per session, then stands down; every other gate refuses each time. MASTHEAD_<NAME>_GATE=off in the operator's environment switches a gate off.

set -uo pipefail

mode="${1:?usage: engram-protocol.sh <mode>}"
payload="$(cat 2>/dev/null || echo '{}')"

field() { printf '%s' "$payload" | jq -r "$1" 2>/dev/null || echo ""; }
# With no jq, json_field.py reads a plain path such as '.tool_input.prompt // ""', so the gates that read
# only plain paths (the brief check among them) hold the same. Any other filter reads as empty.
if ! command -v jq >/dev/null 2>&1; then
  _json_field="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)/json_field.py"
  field() { printf '%s' "$payload" | python3 -I "$_json_field" "$1" 2>/dev/null || echo ""; }
fi

# The tool response as one line of text, as jq's tostring gives it; json_field.py prints the same value with no jq.
response_text() {
  if command -v jq >/dev/null 2>&1; then
    printf '%s' "$payload" | jq -r '.tool_response | tostring' 2>/dev/null
  else
    field '.tool_response'
  fi
}

# The dispatched agent: Claude Code sends this plugin's reviewer as masthead:masthead-reviewer, or masthead:<folder>:masthead-reviewer for one in a subfolder of agents/, so a masthead: name is matched on the part after the last colon. Another plugin's agent keeps its prefix, so it is never taken for ours.
# The masthead: namespace is trusted as this plugin's identity. A fork also named masthead would pass as ours, but reading the name from .claude-plugin/plugin.json would not tell it apart either, since a fork's plugin.json says masthead too.
# Of a masthead: name's parts, the last one naming a masthead agent is the agent, as in the fences; else the last part.
agent_type() {
  local t; t="$(field '.tool_input.subagent_type // ""')"
  case "$t" in
    masthead:*) printf '%s' "${t#masthead:}" | awk -F: '{ for (i = NF; i >= 1; i--) if ($i ~ /^(masthead-reviewer|security-reviewer|architecture-reviewer|adjudicator|diagnoser|reader)$/) { printf "%s", $i; exit } printf "%s", $NF }' ;;
    *) printf '%s' "$t" ;;
  esac
}

# The folder this hook lives in; empty when unknown.
hook_dir=""
if [ -n "${BASH_SOURCE[0]:-}" ]; then
  hook_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || hook_dir=""
fi
# Fed to bash -c there is no file to start from; the plugin's own folder is the one Claude Code names.
if [ ! -r "$hook_dir/project_fact.py" ] && [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -r "$CLAUDE_PLUGIN_ROOT/hooks/project_fact.py" ]; then
  hook_dir="$CLAUDE_PLUGIN_ROOT/hooks"
fi

sid="$(field '.session_id // "nosession"')"
sid="${sid//[^A-Za-z0-9_-]/}"
[ -n "$sid" ] || sid="nosession"
umask 077
# The session's folder under the user's private state root, from project_fact.py, the one place that finds
# it and checks it (0700, ours, no symlink). With no trusted folder every mode stands aside.
dir="$(python3 -I "$hook_dir/project_fact.py" --private-dir claude-engram "$sid" 2>/dev/null | head -1)"
if [ -z "$dir" ] || [ ! -d "$dir" ]; then
  # No folder: python3 did not run, project_fact.py is missing, or the private root is not ours. The brief
  # check refuses; every other gate says it is off; the marks have nothing to say (round 0, A5).
  why="no private state folder could be found (python3 did not run hooks/project_fact.py, or the state root is a symlink or not yours)"
  case "$mode" in
    gate-verify-brief)
      printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "The brief check cannot run: %s, so the dispatch is refused rather than sent unchecked. Fix that, then send it again."}}\n' "$why" ;;
    gate-substop)
      printf '{"systemMessage": "Masthead: the Korium capture check is off this session: %s."}\n' "$why" ;;
    gate-*)
      printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "Masthead: the %s gate is off: %s."}}\n' "$mode" "$why" ;;
  esac
  exit 0
fi

deny_tool() {
  if ! command -v jq >/dev/null 2>&1; then
    python3 -I "$_json_field" --deny "$1"
    return
  fi
  jq -n --arg r "$1" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: $r
    }
  }'
}

# A Stop or PostToolUse block carrying the reason; json_field.py writes it when jq is missing.
block_decision() {
  if ! command -v jq >/dev/null 2>&1; then
    python3 -I "$_json_field" --block "$1"
    return
  fi
  jq -n --arg r "$1" '{decision: "block", reason: $r}'
}

# True when the acting agent saves nothing to Korium: a blind reviewer, a database designer sent to review, or a
# reader one of them started (helper-gate.py may-save exits 1). The main session and every other helper save.
saves_nothing() {
  printf '%s' "$payload" | python3 -I "$hook_dir/helper-gate.py" may-save >/dev/null 2>&1
  [ $? -eq 1 ]
}

# Block once, then stand down, so a short Korium outage cannot trap a helper at its finish. When Korium
# production is down, work stops and waits for the person rather than going on without it.
block_stop() {
  local once="$dir/stop-blocked-$2"
  [ -f "$once" ] && exit 0
  : > "$once"
  block_decision "$1"
}

# Tell the model, every time, that a capture was refused and why.
report_refusal() {
  block_decision "$1"
}

# Classify a capture's tool_response: stored, unfixable, rejected or unknown.
capture_outcome() {
  local resp
  resp="$(response_text | tr -d '\\ ')"

  case "$resp" in
    # stored: the tool returned a thought id.
    *'"thought_id":'*) echo stored ;;
    # unfixable: a ceiling is spent or the payer must act.
    *'"class":"quota"'* | *'"class":"payment"'*) echo unfixable ;;
    # rejected: any other named refusal.
    *'"status":"rejected"'*) echo rejected ;;
    # An outage, an error frame, or a shape nobody here recognises.
    *) echo unknown ;;
  esac
}

case "$mode" in
  # mark-search: record the search's query and hit count.
  mark-search)
    : > "$dir/searched"
    q="$(field '.tool_input.query // ""' | tr '\t\n' '  ')"
    resp="$(response_text | tr -d '\\ ')"
    n="$(printf '%s' "$resp" | grep -oE '"result_count":[0-9]+' | head -1 | grep -oE '[0-9]+$')"
    [ -n "$n" ] || n="-"
    printf '%s\t%s\n' "$n" "$q" >> "$dir/searches.tsv" 2>/dev/null || true
    ;;
  mark-edit)    : > "$dir/edited"   ;;

  mark-capture)
    case "$(capture_outcome)" in
      stored)
        : > "$dir/captured"
        ;;
      unfixable)
        : > "$dir/refused-unfixable"
        report_refusal "Korium refused that capture: a plan limit is reached, so nothing was stored. This does NOT resolve on a retry, so do not send the same capture again. Read the reason and the numbers in the tool response, tell the user in one plain sentence what limit was hit and what clears it, and carry on with the work. Captures stay refused for the rest of this session unless the limit is raised, and reads, searching and linking all still work."
        ;;
      rejected)
        report_refusal "Korium refused that capture and nothing was stored. Read the reason in the tool response: it names what to change. A payload refused for size can be saved by splitting it into smaller memories, so fix it and capture again rather than dropping the thought."
        ;;
      unknown)
        # No capture recorded; gate-substop handles it.
        :
        ;;
    esac
    ;;

  gate-edit)
    # Operator off switch, read before any refusal so it turns off the first one too.
    case "${MASTHEAD_SEARCH_GATE:-}" in off|0|false|no) exit 0 ;; esac

    [ -f "$dir/searched" ] || deny_tool "Korium memory protocol: search Korium before changing files. Run the korium MCP server's agent_search tool (mcp__korium__agent_search, or mcp__claude_ai_Korium__agent_search if your client reaches it through the hosted connector) with 1-2 focused queries (the feature, the files you are touching, the subsystem) and fold prior decisions and lessons into your approach. This is the first file change this session."

    # No record of searches (an older session or a failed write): allow.
    [ -s "$dir/searches.tsv" ] || exit 0

    # Refuse only when every search returned nothing and one wording was tried.
    hits="$(awk -F'\t' '$1 ~ /^[0-9]+$/ && $1 > 0' "$dir/searches.tsv" 2>/dev/null | wc -l | tr -d ' ')"
    tries="$(cut -f2 "$dir/searches.tsv" 2>/dev/null | sort -u | wc -l | tr -d ' ')"
    if [ "${hits:-0}" -eq 0 ] && [ "${tries:-0}" -le 1 ]; then
      deny_tool "Korium memory protocol: your Korium search came back empty and was only tried one way, so nothing was learned before this edit. Search again with a different wording: name the file or the subsystem, or the error, or the decision you expect somebody made. If Korium genuinely holds nothing on this, two different queries returning nothing is the evidence for that and this gate stands aside once you have it."
      # deny_tool prints, it does not exit.
      exit 0
    fi

    exit 0
    ;;

  # gate-capture: refuse a capture by an agent that saves nothing, a capture before the session searched Korium, a capture over 2,000 characters, a decision with no decider or no word on what it replaces, and a subagent capture filed under another agent's name.
  gate-capture)
    case "${MASTHEAD_CAPTURE_GATE:-}" in off|0|false|no) exit 0 ;; esac

    # MAST-103 S6: a blind reviewer's findings go in its reply and its findings file, never in Korium.
    if saves_nothing; then
      deny_tool "This agent saves nothing to Korium: a reviewer's findings go in its reply and its findings file. Leave the save out and finish. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
      exit 0
    fi

    # MAST-103 S1: a memory is checked against what Korium already holds, so the session (helpers share its
    # record) searches before any save, a bulk save included.
    if [ ! -f "$dir/searched" ]; then
      deny_tool "Search Korium for this memory before you save it, with agent_search (mcp__korium__agent_search, or mcp__claude_ai_Korium__agent_search through the hosted connector). If the same decision is there, or a memory like this one, save nothing and move on. If this changes a decision, save it with a supersedes relation to the old one. If it is different, or nothing relevant is there, save it. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
      exit 0
    fi

    # A bulk save takes whole files, which Korium cuts itself, so the length rule is not for it. Its first line here says whether it holds a decision, which it has no field to name a decider for; the rest are the names it files under.
    bulk=""
    case "$(field '.tool_name // ""')" in *__korium_import_files|*__korium_file_upload)
      bulk="$(printf '%s' "$payload" | python3 -I -c 'import json, sys
ti = json.load(sys.stdin).get("tool_input") or {}
items = [i for i in ti["thoughts"] if isinstance(i, dict)] if isinstance(ti.get("thoughts"), list) else [ti]
print("decision" if any(i.get("thought_type") == "decision" for i in items) else "files")
print("\n".join(sorted({" ".join(str(i["source_agent"]).split()) for i in items if i.get("source_agent") and not i.get("captured_by")})))' 2>/dev/null)"
      if [ "${bulk%%$'\n'*}" = "decision" ]; then
        deny_tool "A decision saved to Korium must say who decided and what it replaces, and a bulk save has no field for either. Save each decision with agent_capture, and send the rest in bulk. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
        exit 0
      fi ;;
    esac

    # Issue #63: a 7,339 character verdict took 12.5 seconds to embed and blocked the account's drain for two hours. Any session or agent; content that is not text is left to Korium to refuse.
    # With no jq, field reads nothing and deny_tool prints nothing, so python3 does both here and this rule still holds.
    if command -v jq >/dev/null 2>&1; then
      size="$(field '.tool_input.content | if type == "string" then length else 0 end')"
    else
      size="$(printf '%s' "$payload" | python3 -I -c 'import json, sys
content = json.load(sys.stdin)["tool_input"]["content"]
print(len(content) if isinstance(content, str) else 0)' 2>/dev/null)"
    fi
    if [ -z "$bulk" ] && [ "${size:-0}" -gt 2000 ]; then
      reason="This capture's content is $(printf '%d,%03d' $((size / 1000)) $((size % 1000))) characters, and the limit is 2,000. Split it into the claims it makes, one memory each. Save one short memory first, then give each of the others a relation to it: {\"target_id\": \"<its id>\", \"relation_type\": \"supports\"}. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
      if command -v jq >/dev/null 2>&1; then
        deny_tool "$reason"
      else
        python3 -I -c 'import json, sys
print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": sys.argv[1]}}))' "$reason"
      fi
      exit 0
    fi

    # Issue #57: Korium answers what is adopted only when a decision says who ruled and which earlier rulings stop being live. Any session or agent; a jq error reads as the field missing, so a wrong shape is refused.
    if [ "$(field '.tool_input.thought_type // ""')" = "decision" ]; then
      if command -v jq >/dev/null 2>&1; then
        decider="$(field '.tool_input.decided_by | . != null and . != {} and . != "" and . != []')"
        replaces="$(field '.tool_input | (.relations | if type == "array" then any(.[]; type == "object" and .relation_type == "supersedes") else false end) or ((.metadata | if type == "object" then .replaces else null end) == "none")')"
      else
        # With no jq the same two answers come from python3, as the length rule's do. A payload python3 cannot read gives neither, so it is refused.
        decider="$(printf '%s' "$payload" | python3 -I -c 'import json, sys
decided = (json.load(sys.stdin).get("tool_input") or {}).get("decided_by")
print("true" if decided not in (None, {}, "", []) else "false")' 2>/dev/null)"
        replaces="$(printf '%s' "$payload" | python3 -I -c 'import json, sys
ti = json.load(sys.stdin).get("tool_input") or {}
relations, metadata = ti.get("relations"), ti.get("metadata")
supersedes = isinstance(relations, list) and any(isinstance(r, dict) and r.get("relation_type") == "supersedes" for r in relations)
replaces_none = isinstance(metadata, dict) and metadata.get("replaces") == "none"
print("true" if supersedes or replaces_none else "false")' 2>/dev/null)"
      fi
      if [ "$decider" != "true" ]; then
        deny_tool "A decision saved to Korium must say who decided. Name them in decided_by, an object such as {\"name\": \"<who ruled>\"}. If nobody ruled, this is a finding, not a decision: save it with thought_type insight. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
        exit 0
      fi
      if [ "$replaces" != "true" ]; then
        deny_tool "A decision saved to Korium must say what it replaces. Search what is adopted (agent_search with stance \"position\" and limit 10), then list every record this one replaces in relations, each as {\"target_id\": \"<id>\", \"relation_type\": \"supersedes\"}. If it replaces nothing, state that with metadata {\"replaces\": \"none\"}. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
        exit 0
      fi
    fi

    acting="$(field '.agent_name // .agent_type // ""')"
    [ -n "$acting" ] || exit 0
    if [ -n "$bulk" ]; then
      claims="$(printf '%s\n' "$bulk" | tail -n +2)"
    else
      [ -n "$(field '.tool_input.captured_by // ""')" ] && exit 0
      claims="$(field '.tool_input.source_agent // ""')"
    fi

    # The name to file under is the bare agent name: masthead:diagnoser files as diagnoser, since Korium refuses a colon.
    a="$(printf '%s' "${acting##*:}" | tr 'A-Z' 'a-z')"
    while IFS= read -r claimed; do
    [ -n "$claimed" ] || continue
    c="$(printf '%s' "${claimed##*:}" | tr 'A-Z' 'a-z')"
    # Korium's own source_agent pattern; a name it would refuse is refused here, with the name that passes both.
    if ! printf '%s' "$claimed" | grep -qE '^[a-z][a-z0-9_-]{1,63}$'; then
      deny_tool "Korium refuses source_agent '$claimed': it must match ^[a-z][a-z0-9_-]{1,63}\$, so no colon and no capital. File this capture as source_agent '$a', your agent name without the plugin prefix. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns this gate off."
      exit 0
    fi
    [ "$a" = "$c" ] && continue
    case "$c" in "$a"-*|"$a"_*) continue ;; esac
    deny_tool "This capture is filed under '$claimed' but the agent making it is '$acting'. source_agent is the one field that answers who decided this, and filing under another name falsifies exactly that. File it as source_agent '$a', your agent name without any plugin prefix. If you are genuinely re-filing for an agent whose own capture failed, keep their source_agent and set captured_by to your name, which this gate allows. MASTHEAD_CAPTURE_GATE=off in the operator's environment turns it off."
    exit 0
    done <<<"$claims"
    ;;

  # gate-verify-brief: refuse a brief to the security reviewer that carries no claims list, and an architecture reviewer brief without its ADR and doc lines.
  gate-verify-brief)
    case "${MASTHEAD_BRIEF_GATE:-}" in off|0|false|no) exit 0 ;; esac

    # Only the security reviewer, which verifies claims, and the architecture reviewer are screened.
    case "$(agent_type)" in
      security-reviewer|architecture-reviewer) : ;;
      *) exit 0 ;;
    esac

    prompt="$(field '.tool_input.prompt // ""')"
    reasons=""

    # The architecture reviewer (scenario 6): no claims list, but the ADR's alignment lines and the architecture doc the project records, each in one exact form.
    if [ "$(agent_type)" = architecture-reviewer ]; then
      ALIGN_FORM="the form is a line that is exactly 'ADR alignment:' at column zero, and the next non-blank line is a bullet starting '- ' of at least four words quoting the ADR's lines on how it applies the architecture doc, one bullet each; when the issue builds no ADR, that line reads 'ADR alignment: none, <why>' with the reason in at least three words"
      align_state="$(printf '%s' "$prompt" | awk '
        {
          line = $0; sub(/\r$/, "", line)
          if (!seen) {
            bare = line; gsub(/^[[:space:]>*_#`-]+|^[0-9]+\.[[:space:]]*/, "", bare); gsub(/[*_`]+/, "", bare)
            if (tolower(bare) ~ /^adr alignment[[:space:]]*:/) {
              seen = 1
              if (line ~ /^ADR alignment:[[:space:]]*none,/) {
                rest = line; sub(/^ADR alignment:[[:space:]]*none,[[:space:]]*/, "", rest)
                if (split(rest, words, /[[:space:]]+/) >= 3) print "yes"; else print "short"
                exit
              }
              if (line !~ /^ADR alignment:[[:space:]]*$/) { print "variant"; exit }
            }
            next
          }
          if (line ~ /[^[:space:]]/) {
            if (line ~ /^- [^[:space:]]/ && split(substr(line, 3), words, /[[:space:]]+/) >= 4) print "yes"; else print "short"
            exit
          }
        }
        END { if (!seen) print "missing"; else print "empty" }' | head -1)"
      if [ "$align_state" != yes ]; then
        reasons="Architecture review brief rule: the reviewer checks the change against the ADR's alignment with the architecture doc, so the brief carries those lines; $ALIGN_FORM. Then retry."
      fi

      # The ADR line names a path the reviewer can read, or none: it cannot open a link (round 1, fix F3).
      adr_line="$(printf '%s' "$prompt" | awk '
        {
          line = $0; sub(/\r$/, "", line)
          bare = line; gsub(/^[[:space:]>*_#`-]+|^[0-9]+\.[[:space:]]*/, "", bare); gsub(/[*_`]+/, "", bare)
          if (tolower(bare) ~ /^adr[[:space:]]*:/) {
            if (line ~ /^ADR: [^[:space:]]/) { sub(/^ADR: [[:space:]]*/, "", line); print "line\t" line } else print "variant\t"
            exit
          }
        }' | head -1)"
      case "$adr_line" in
        line$'\t'*://*|variant*|"")
          [ -n "$reasons" ] && reasons="$reasons

"
          reasons="${reasons}Architecture review brief rule: the reviewer reads the ADR from a file and cannot open a link, so the brief has a line that is exactly 'ADR: <path>' at column zero, the ADR's path in this checkout, or 'ADR: none' when the issue builds no ADR. Then retry." ;;
      esac

      # Only an unset path permits a review with no recorded document.
      cwd="$(field '.cwd // ""')"
      [ -n "$cwd" ] || cwd="${CLAUDE_PROJECT_DIR:-$PWD}"
      doc_status="$(CLAUDE_PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$cwd}" python3 "$hook_dir/project_fact.py" --root "$cwd" --architecture-doc-status 2>/dev/null)" || doc_status=""
      case "$doc_status" in
        "found "*) recorded="${doc_status#found }" ;;
        unset) recorded="" ;;
        "missing "*|"invalid "*)
          deny_tool "Architecture review cannot start. ARCHITECTURE_DOC is $doc_status. Ask for a repository-relative path to a file inside the checkout."
          exit 0 ;;
        *) deny_tool "Architecture review cannot start. The architecture doc lookup failed."
           exit 0 ;;
      esac
      doc_line="$(printf '%s' "$prompt" | awk '
        {
          line = $0; sub(/\r$/, "", line)
          bare = line; gsub(/^[[:space:]>*_#`-]+|^[0-9]+\.[[:space:]]*/, "", bare); gsub(/[*_`]+/, "", bare)
          if (tolower(bare) ~ /^architecture doc[[:space:]]*:/) {
            if (line ~ /^Architecture doc: /) { sub(/^Architecture doc: [[:space:]]*/, "", line); sub(/[[:space:]]+$/, "", line); print "line\t" line }
            else print "variant\t"
            exit
          }
        }' | head -1)"
      doc_kind="${doc_line%%$'\t'*}"
      doc_value="${doc_line#*$'\t'}"
      doc_value="${doc_value//\`/}"
      if [ -n "$recorded" ]; then
        DOC_FORM="this project records its architecture doc at $recorded, so write 'Architecture doc: <that path>' at column zero, as the path from the repository's top or in full"
      else
        DOC_FORM="this project records no architecture doc, so write 'Architecture doc: none recorded' at column zero, and the reviewer works from the project's principles alone"
      fi
      doc_ok=0
      if [ "$doc_kind" = line ] && [ -n "$doc_value" ]; then
        case "$doc_value" in
          none*|None*)
            [ -z "$recorded" ] && doc_ok=1 ;;
          *)
            if [ -n "$recorded" ]; then
              top="$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null || printf '%s' "$cwd")"
              case "$doc_value" in /*) named="$doc_value" ;; *) named="$top/$doc_value" ;; esac
              named="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$named" 2>/dev/null)"
              [ -n "$named" ] && [ "$named" = "$recorded" ] && doc_ok=1
            fi ;;
        esac
      fi
      if [ "$doc_ok" -ne 1 ]; then
        [ -n "$reasons" ] && reasons="$reasons

"
        reasons="${reasons}Architecture review brief rule: the brief names the architecture doc the reviewer holds the change to, and the check reads one exact form; $DOC_FORM. Then retry."
      fi
      [ -n "$reasons" ] && deny_tool "$reasons"
      exit 0
    fi

    # The form is exact, on purpose: a line that is exactly "Claims:" at column zero, whose next non-blank line is a "- " bullet of at least four words. Every other spelling is refused with the form to use, so no variant is ever half-read.
    CLAIMS_FORM="the form is a line that is exactly 'Claims:' at column zero (no marker before it, nothing after the colon), and the next non-blank line is a bullet starting '- ' with at least four words; put the claims under the first Claims: line, since only that one is read"

    # The first "Claims:" line: exact, or a variant that must be refused.
    claims_state="$(printf '%s' "$prompt" | awk '
      {
        line = $0; sub(/\r$/, "", line)
        if (!seen) {
          bare = line; gsub(/^[[:space:]>*_#`-]+|^[0-9]+\.[[:space:]]*/, "", bare); gsub(/[*_`]+/, "", bare)
          if (tolower(bare) ~ /^(what the author )?claims[[:space:]]*:/) {
            seen = 1
            if (line !~ /^Claims:[[:space:]]*$/) { print "variant"; exit }
            next
          }
          next
        }
        if (line ~ /[^[:space:]]/) {
          if (line ~ /^- [^[:space:]]/ && split(substr(line, 3), words, /[[:space:]]+/) >= 4) print "yes"; else print "short"
          exit
        }
      }
      END { if (!seen) print "missing"; else if (seen) print "empty" }' | head -1)"
    case "$claims_state" in
      yes) ;;
      *) reasons="Security review brief rule: the security reviewer is told what it must confirm, never just handed a diff, and the check reads one exact form: $CLAIMS_FORM. List under it the repository's security conventions, one bullet each. Then retry." ;;
    esac

    [ -n "$reasons" ] && deny_tool "$reasons"
    exit 0
    ;;

  gate-substop)
    # gate-substop: refuse one finish when a subagent saved nothing, whether or not it wrote files. The main
    # session's finish is not checked (MAST-106): Claude Code runs Stop after every reply, so it forced filler saves.
    # An agent that saves nothing is never held for it (MAST-103 S6).
    saves_nothing && exit 0
    [ -f "$dir/captured" ] && exit 0
    [ -f "$dir/refused-unfixable" ] && exit 0
    block_stop "Korium memory protocol: this subagent is returning without writing to Korium. What you report back to your caller IS the capture: call agent_capture (mcp__korium__agent_capture, or mcp__claude_ai_Korium__agent_capture through the hosted connector) with your findings, then return the thought_id it gives you so the caller can read the full text back. If nothing durable happened, capture that and say why, which is itself worth knowing. This gate refuses only once." "sub"
    ;;

  *) exit 0 ;;
esac

exit 0
