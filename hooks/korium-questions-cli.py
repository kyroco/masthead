#!/usr/bin/env python3
"""Answers Korium's questions in terminal Claude Code sessions the way Korium acts when an AI tool
cannot ask: the agent's own call is the decision. That covers `claude -p` too, which shows no box and
cancels the question. Outside the terminal it prints nothing, so the question box shows as usual.

  yes/no box (correct, merge, share)            -> yes, the change the agent asked for is made
  unshare every memory matching some words      -> cancel: nobody has seen the list yet
  kind of files                                 -> "mix", Korium works out each file's kind
  which person a name means                     -> none of those shown, then "auto", so the memory
                                                   is saved with the name left unclear
  which workspace to share into                 -> none, so it goes to your notebook only
  change the newer version of a memory instead  -> yes: nothing is saved yet, and the agent gets the
                                                   newer memory to update
  anything else (every move or delete question) -> cancel: nothing changes
"""
import json
import os
import sys


def answer(schema):
    fields = (schema or {}).get("properties") or {}
    if "kind" in fields:
        return {"action": "accept", "content": {"kind": "mix"}}
    # A delete asks about the newer version in the same form, so only the question a save asks gets a yes.
    if "change the most recent memory" in fields.get("choice", {}).get("title", ""):
        return {"action": "accept", "content": {"choice": "yes"}}
    if "auto" in [option.get("const") for option in fields.get("choice", {}).get("oneOf") or []]:
        return {"action": "accept", "content": {"choice": "auto"}}
    # Korium saves nothing on a cancel here, and goes on without a pick on a decline.
    if "person" in fields or "workspace" in fields:
        return {"action": "decline"}
    if len(fields) == 1 and "unshare" not in fields:
        name, field = next(iter(fields.items()))
        if field.get("type") == "boolean":
            return {"action": "accept", "content": {name: True}}
    return {"action": "cancel"}


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") not in ("cli", "sdk-cli"):
        return
    if event.get("mode", "form") != "form":
        return
    out = {"hookEventName": "Elicitation", **answer(event.get("requested_schema"))}
    print(json.dumps({"hookSpecificOutput": out}))


main()
