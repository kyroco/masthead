#!/usr/bin/env python3
"""Prove issue-edit-gate.py refuses an issue edit that drops a line quoted as
the user's, or adds a [NEEDS CLARIFICATION] question with no "looked in:" part,
through `gh issue edit`, the GitHub connector and Linear's UpdateIssue; refuses
every way of giving a gh body but one real `--body-file` inside the checkout;
and allows every other edit.

    python3 hooks/tests/issue-edit-gate-test.py

A stub `gh` on PATH answers `gh issue view` with a saved body for issues 21
and 22. The checkout's user.name is "Sam Rivera", so the user's first name is
Sam. Connector reads are replayed through the hook's record mode, shaped as
Claude Code sends a PostToolUse answer: a list of text blocks.
"""
import json
import os
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(os.path.dirname(HERE), "issue-edit-gate.py")

OLD = """## Why

Nothing shows the status today. Sam said "one thing should get me account statuses".

**Sam, October 20, 2026:**
- "the code shouldn't know who to call to read and who to update"

## Scenarios

- Given an account, When it is read, Then one call answers. (ADR-0170 Decision 16: "nothing else reads or writes those columns"; the user: "it's basic abstraction concepts".)
- Given a plan named "Foo", When asked, Then it behaves as Small Business. (ADR-0170 Decision 1: "No code checks a plan's name".)

## Out of scope

- Billing: #3372.

## Questions

None open.
"""

OLD_22 = """## Why

Sam said "a second issue keeps its own line".
"""

STUB = r"""#!/bin/sh
[ -n "$STUB_GH_FAIL" ] && { echo 'gh: not signed in' >&2; exit 4; }
case "$1 $2" in
  "issue view")
    case "$3" in
      21|*/21) printf '%s' "$STUB_OLD_BODY" ;;
      22|*/22) printf '%s' "$STUB_OLD_BODY_22" ;;
      *) echo "could not resolve to an issue: $3" >&2; exit 1 ;;
    esac ;;
esac
exit 0
"""

SAID = 'Sam said "one thing should get me account statuses".'
DROP_SAID = OLD.replace(SAID, "Sam said nothing.")
DROP_BULLET = OLD.replace('- "the code shouldn\'t know who to call to read and who to update"\n', "")
DROP_THE_USER = OLD.replace('; the user: "it\'s basic abstraction concepts"', "")
REWRAPPED = OLD.replace(SAID, 'Sam said "one thing should get me\naccount statuses".')
CURLY = OLD.replace('"one thing should get me account statuses"', "“one thing should get me account statuses”")
SWAP_ADR = OLD.replace('"No code checks a plan\'s name"', '"a plan is its settings, never its name"')
DROP_FOO = OLD.replace('named "Foo"', "named Foo")


def questions(line):
    return OLD.replace("None open.", line)


WITH_QUESTION = questions("- [NEEDS CLARIFICATION: which plans show the line?]")
HALF_LOOKED = questions("- [NEEDS CLARIFICATION: which plans show the line? looked in: ADR-0170 Decision 12, README rule 3]")
PROJECT_LOOKED = questions('- [NEEDS CLARIFICATION: which plans show the line?; looked in: ADR-0170 Decision 12, '
                           'project description Rule 5, Korium "sign-in status line"]')
FULL_LOOKED = questions('- [NEEDS CLARIFICATION: which plans show the line?; looked in: ADR-0170 Decision 12, '
                        'README rule 3, Korium "sign-in status line"]')
ANSWERED = questions('- [NEEDS CLARIFICATION: does the user see the line before sign-in?; looked in: '
                     'ADR-0170 Decision 12, README rule 3, Korium "sign-in status line"]')
LABELED = questions('Given the user is signed in, When the page loads, Then they see "Your plan is active".')
RELABELED = LABELED.replace('"Your plan is active"', '"Your plan is live"')
OLD_STYLE = questions("- [NEEDS CLARIFICATION: old style question]")
OLD_STYLE_EDITED = OLD_STYLE.replace('named "Foo"', "named Foo")


def blocks(issue):
    return [{"type": "text", "text": json.dumps(issue)}]


def tool_call(tool, fields, session="s", response=None):
    payload = {"session_id": session, "tool_name": tool, "tool_input": fields}
    if response is not None:
        payload["tool_response"] = response
    return json.dumps(payload)


def decide(tmp, command=None, raw=None, old=OLD, cwd=None, records=(), env_extra=None):
    payload = raw if raw is not None else json.dumps({
        "session_id": "s", "cwd": cwd or tmp, "tool_name": "Bash", "tool_input": {"command": command}})
    env = dict(os.environ)
    env["PATH"] = os.path.join(tmp, "bin") + os.pathsep + env.get("PATH", "")
    env["STUB_OLD_BODY"] = old or ""
    env["STUB_OLD_BODY_22"] = OLD_22
    env["STUB_GH_FAIL"] = "1" if old is None else ""
    for key in ("CLAUDE_PLUGIN_OPTION_KORIUM", "MASTHEAD_KORIUM"):
        env.pop(key, None)
    env.update(env_extra or {})
    # Each case starts with no recorded reads, then replays the reads it names.
    env["TMPDIR"] = tempfile.mkdtemp(prefix="state-", dir=tmp)
    for record in records:
        subprocess.run(["python3", HOOK, "record"], input=record, capture_output=True,
                       text=True, check=False, env=env, cwd=tmp)
    ran = subprocess.run(["python3", HOOK], input=payload, capture_output=True,
                         text=True, check=False, env=env, cwd=tmp)
    out = ran.stdout.strip()
    if not out:
        # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
        return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "unparseable: " + out[:70]


def main():
    tmp = tempfile.mkdtemp(prefix="issue-edit-gate-")
    outside = tempfile.mkdtemp(prefix="issue-edit-gate-outside-")
    os.makedirs(os.path.join(tmp, "bin"))
    os.makedirs(os.path.join(tmp, "sub"))
    with open(os.path.join(tmp, "bin", "gh"), "w") as fh:
        fh.write(STUB)
    os.chmod(os.path.join(tmp, "bin", "gh"), 0o755)
    subprocess.run(["git", "init", "-q", tmp], check=True)
    subprocess.run(["git", "-C", tmp, "config", "user.name", "Sam Rivera"], check=True)
    subprocess.run(["git", "-C", tmp, "config", "user.email", "sam@example.com"], check=True)

    def body(name, text, refs="21"):
        """Write a body file in the checkout and return the edit that sends it."""
        with open(os.path.join(tmp, name), "w") as fh:
            fh.write(text)
        return "gh issue edit {} --body-file {}".format(refs, name)

    body("clean.md", OLD)
    body("drop-said.md", DROP_SAID)
    with open(os.path.join(outside, "clean.md"), "w") as fh:
        fh.write(OLD)
    os.symlink(os.path.join(tmp, "clean.md"), os.path.join(tmp, "inner-link.md"))
    korium_off = {"env_extra": {"CLAUDE_PLUGIN_OPTION_KORIUM": "false"}}

    bash_cases = [
        # A line quoted as the user's is gone.
        ("MAST-109 S3: drops a quote on a line naming the user", "deny", {"command": body("a.md", DROP_SAID)}),
        ("drops a quote bullet under the user's heading", "deny", {"command": body("b.md", DROP_BULLET)}),
        ("drops a quote on a 'the user:' line", "deny", {"command": body("c.md", DROP_THE_USER)}),
        ("drops a quote wrapped over two lines in the old body", "deny",
         {"command": "gh issue edit 21 --body-file drop-said.md", "old": REWRAPPED}),
        ("the second issue number is checked too", "deny", {"command": "gh issue edit 21 22 --body-file clean.md"}),
        # A question without its "looked in:" part.
        ("question without looked in", "deny", {"command": body("q.md", WITH_QUESTION)}),
        ("question naming two of the three", "deny", {"command": body("half.md", HALF_LOOKED)}),
        ("korium off: the record and README rule are enough", "allow",
         dict(korium_off, command="gh issue edit 21 --body-file half.md")),
        # Each way of reading the body file reaches the check.
        ("--body-file=", "deny", {"command": "gh issue edit 21 --body-file=drop-said.md"}),
        ("-F joined to its file", "deny", {"command": "gh issue edit 21 -Fdrop-said.md"}),
        ("URL reference with --repo", "deny",
         {"command": "gh issue edit https://github.com/acme/site/issues/21 --repo acme/site --body-file drop-said.md"}),
        ("value flag before the issue number", "deny",
         {"command": "gh issue edit --add-label bug 21 --body-file drop-said.md"}),
        # Every other way of giving the body is refused, even a clean one.
        ("--body", "deny", {"command": "gh issue edit 21 --body 'nothing'"}),
        ("-F - from stdin", "deny", {"command": "cat clean.md | gh issue edit 21 -F -"}),
        ("heredoc on the edit line", "deny", {"command": "gh issue edit 21 --body-file clean.md <<'X'\nX"}),
        ("body file missing", "deny", {"command": "gh issue edit 21 --body-file does-not-exist.md"}),
        ("body file outside the checkout", "deny",
         {"command": "gh issue edit 21 --body-file " + os.path.join(outside, "clean.md")}),
        ("link to a file inside the checkout", "deny", {"command": "gh issue edit 21 --body-file inner-link.md"}),
        ("session folder that is not a checkout", "deny",
         {"command": "gh issue edit 21 --body-file clean.md", "cwd": outside}),
        ("sudo wrapper", "deny", {"command": "sudo -u me gh issue edit 21 --body-file clean.md"}),
        ("cd into another folder first", "deny", {"command": "cd sub && gh issue edit 21 --body-file clean.md"}),
        ("unbalanced quote", "deny", {"command": "gh issue edit 21 --title 'half --body-file clean.md"}),
        # The user's lines survive; document quotes may change.
        ("same body", "allow", {"command": "gh issue edit 21 --body-file clean.md"}),
        ("quote re-wrapped across lines", "allow", {"command": body("rewrapped.md", REWRAPPED)}),
        ("quote in curly quotes", "allow", {"command": body("curly.md", CURLY)}),
        ("swaps an ADR quote on a line without the user", "allow", {"command": body("swap.md", SWAP_ADR)}),
        ("relabels a scenario where the user does not speak", "allow",
         {"command": body("relabeled.md", RELABELED), "old": LABELED}),
        ("drops a two-word quote", "allow", {"command": body("foo.md", DROP_FOO)}),
        ("removes an answered question naming the user", "allow",
         {"command": "gh issue edit 21 --body-file clean.md", "old": ANSWERED}),
        ("leaves an old-style question untouched", "allow",
         {"command": body("old-style.md", OLD_STYLE_EDITED), "old": OLD_STYLE}),
        ("question naming all three", "allow", {"command": body("full.md", FULL_LOOKED)}),
        # Shapes that are fine.
        ("clean body file on a continued line", "allow", {"command": "gh issue edit 21 \\\n  --body-file clean.md"}),
        ("comment line above the edit", "allow", {"command": "# send the body\ngh issue edit 21 --body-file clean.md"}),
        ("title with shell marks in quotes", "allow",
         {"command": "gh issue edit 21 --title 'a; b && c | d' --body-file clean.md"}),
        ("no-body edit beside other commands", "allow",
         {"command": "gh issue edit 21 --add-label parked && gh issue comment 21 --body 'parked'"}),
        ("MAST-109 S1: labels and a title holding << change no body", "allow",
         {"command": "gh issue edit 21 --add-label x --title 'use << in C++'"}),
        ("MAST-109 S2: a commit message quoting an edit with --body", "allow",
         {"command": "git commit -m 'Refuse gh issue edit 21 --body x'"}),
        ("issue create", "allow", {"command": "gh issue create --title t --body-file drop-said.md"}),
        ("gh cannot read the old body", "allow", {"command": "gh issue edit 21 --body-file drop-said.md", "old": None}),
    ]

    # The GitHub connector. With gh answering, the old body comes from gh; with
    # no gh, from the issue as the session last read or wrote it.
    write = "mcp__claude_ai_GitHub__issue_write"
    read = "mcp__claude_ai_GitHub__issue_read"
    repo = {"owner": "acme", "repo": "site"}

    def gh_edit(new):
        return tool_call(write, dict(repo, method="update", issue_number=21, body=new))

    read_21 = tool_call(read, dict(repo, method="get", issue_number=21), response=blocks({"number": 21, "body": OLD}))
    wrote_21 = tool_call(write, dict(repo, method="update", issue_number=21, body=OLD),
                         response=blocks({"number": 21, "body": OLD}))
    comments_21 = tool_call(read, dict(repo, method="get_comments", issue_number=21),
                            response=blocks([{"body": "a comment"}]))
    no_gh = {"old": None}
    connector_cases = [
        ("connector: drops a quote, gh answers", "deny", {"raw": gh_edit(DROP_SAID)}),
        ("connector: older update_issue tool drops a quote", "deny",
         {"raw": tool_call("mcp__github__update_issue", dict(repo, issue_number=21, body=DROP_SAID))}),
        ("connector, no gh: drops a quote the session read", "deny", dict(no_gh, raw=gh_edit(DROP_SAID), records=[read_21])),
        ("connector, no gh: drops a quote the session wrote", "deny", dict(no_gh, raw=gh_edit(DROP_SAID), records=[wrote_21])),
        ("connector, no gh: nothing read", "deny", dict(no_gh, raw=gh_edit(OLD))),
        ("connector, no gh: only the comments read", "deny", dict(no_gh, raw=gh_edit(OLD), records=[comments_21])),
        ("connector: keeps every line, gh answers", "allow", {"raw": gh_edit(OLD)}),
        ("connector, no gh: keeps every line of the read", "allow", dict(no_gh, raw=gh_edit(OLD), records=[read_21])),
        ("connector: update with no body", "allow",
         {"raw": tool_call(write, dict(repo, method="update", issue_number=21, labels=["bug"]))}),
        ("connector: create", "allow", {"raw": tool_call(write, dict(repo, method="create", title="t", body=DROP_SAID))}),
    ]

    # Linear. The old description is always the one this session last read
    # or wrote. A connector may still have the older names, save_issue and get_issue.
    update, read_now = "mcp__Linear__UpdateIssue", "mcp__claude_ai_Linear__RetrieveEntities"
    save = "mcp__Linear__save_issue"
    get = "mcp__Linear__get_issue"
    uuid = "bb43ac5c-4ef8-4cbc-a6cb-60bcf3bfbb25"

    def issue(description, key="ACM-4", uid=uuid):
        return blocks({"id": key, "uuid": uid, "title": "t", "description": description})

    def saved(description, ref=uuid):
        return tool_call(update, {"issue": {"id": ref}, "description": description})

    def patched(*ops):
        return tool_call(save, {"id": "ACM-4", "patch": list(ops)})

    def diffed(*lines):
        return saved([{"type": "patch", "value": "\n".join(lines)}])

    def got(description, asked=True):
        return tool_call(read_now, {"entities": [{"type": "Issue", "id": "ACM-4"}],
                                    "selectByType": {"Issue": {"description": asked}}},
                         response=blocks({"entities": [{"id": uuid, "identifier": "ACM-4", "description": description}]}))

    def answered(key="ACM-4", uid=uuid):
        return blocks({"issue": {"id": uid, "identifier": key, "title": "t"}})

    got_4 = got(OLD)
    said_line = next(line for line in OLD.split("\n") if SAID in line)
    tag = '<issue id="9f1c" label="ACM-1" href="https://linear.app/acme/issue/ACM-1/x" />'
    keyed_plain = questions('Sam said "fix it the way ACM-1 did".')
    got_keyed = got(keyed_plain.replace("ACM-1", tag))
    linear_cases = [
        ("linear: drops a quote the session read", "deny", {"raw": saved(DROP_SAID), "records": [got_4]}),
        ("linear: drops a quote the session last saved", "deny",
         {"raw": saved(DROP_SAID), "records": [tool_call(update, {"issue": {"id": uuid}, "description": OLD}, response=answered())]}),
        ("linear, older names: read by key, edited by uuid", "deny",
         {"raw": tool_call(save, {"id": uuid, "description": DROP_SAID}),
          "records": [tool_call(get, {"id": "ACM-4"}, response=issue(OLD))]}),
        ("linear: drops a quote of an issue this session created", "deny",
         {"raw": saved(DROP_SAID, ref="1111"),
          "records": [tool_call("mcp__Linear__CreateIssue", {"team": {"key": "ACM"}, "title": "t", "description": OLD},
                                response=answered("ACM-6", "1111"))]}),
        ("linear: patch removes the quote", "deny",
         {"raw": diffed("@@ ## Why", " ", "-" + said_line, "+Gone."), "records": [got_4]}),
        ("linear: patch removes a quote an earlier patch left in", "deny",
         {"raw": diffed("@@", "-" + said_line),
          "records": [got_4, tool_call(update, {"issue": {"id": uuid}, "description": [{"type": "patch", "value": "@@\n-None open.\n+None."}]},
                                       response=answered())]}),
        ("linear: patch whose lines are not in the read", "deny",
         {"raw": diffed("@@", "-not in the body", "+x"), "records": [got_4]}),
        ("linear: a whole replacement drops the quote", "deny",
         {"raw": saved([{"type": "replace", "value": DROP_SAID}]), "records": [got_4]}),
        ("linear: nothing read", "deny", {"raw": saved(OLD)}),
        ("linear: patch replaces the quote", "deny",
         {"raw": patched({"op": "replace", "old_string": SAID, "new_string": "Sam said nothing."}), "records": [got_4]}),
        ("linear: patch deletes a range holding the quote", "deny",
         {"raw": patched({"op": "replace_range", "from": "## Why", "to": "## Scenarios",
                          "new_string": "## Why\n\nGone.\n\n"}), "records": [got_4]}),
        ("linear: patch whose anchor is not in the read", "deny",
         {"raw": patched({"op": "replace", "old_string": "not in the body", "new_string": "x"}), "records": [got_4]}),
        ("linear: a save answered without the description keeps the read", "deny",
         {"raw": saved(DROP_SAID),
          "records": [got_4, tool_call(update, {"issue": {"id": uuid}, "state": {"name": "Done"}}, response=answered())]}),
        ("linear: a read of only part of the description", "deny",
         {"raw": saved("## Why\n"), "records": [got("## Why", asked={"limit": 1})]}),
        ("linear: patch on what this session's own edit left", "allow",
         {"raw": diffed("@@", "-None.", "+Settled."),
          "records": [got_4, tool_call(update, {"issue": {"id": uuid}, "description": [{"type": "patch", "value": "@@\n-None open.\n+None."}]},
                                       response=answered())]}),
        ("linear, older names: a read, then an edit that keeps the quote", "allow",
         {"raw": tool_call(save, {"id": uuid, "description": OLD + "\nMore."}),
          "records": [tool_call(get, {"id": "ACM-4"}, response=issue(OLD))]}),
        ("linear: patch that keeps the quote", "allow",
         {"raw": diffed("@@ ## Questions", " ", "-None open.", "+None."), "records": [got_4]}),
        ("linear: keeps every line", "allow", {"raw": saved(OLD + "\nMore.\n"), "records": [got_4]}),
        ("linear: question naming a project description rule", "allow", {"raw": saved(PROJECT_LOOKED), "records": [got_4]}),
        ("linear: patch of five kinds that keeps the quote", "allow",
         {"raw": patched({"op": "replace", "old_string": "None open.", "new_string": "None."},
                         {"op": "insert_before", "anchor": "## Out of scope", "text": "Note.\n\n"},
                         {"op": "insert_after", "anchor": "## Questions", "text": "\n"},
                         {"op": "prepend", "text": "Top.\n"},
                         {"op": "append", "text": "End.\n"}),
          "records": [got_4]}),
        ("linear: status only, nothing read", "allow", {"raw": tool_call(update, {"issue": {"id": uuid}, "state": {"name": "In Progress"}})}),
        ("linear: create", "allow", {"raw": tool_call("mcp__Linear__CreateIssue", {"title": "t", "description": DROP_SAID})}),
        ("linear: quote naming an issue, key sent plain", "allow", {"raw": saved(keyed_plain), "records": [got_keyed]}),
        ("linear: patch with a plain key on a tagged read", "allow",
         {"raw": patched({"op": "replace", "old_string": "ACM-1 did", "new_string": "ACM-1 did it"}),
          "records": [got_keyed]}),
        ("linear: a title-only issue lets the first description in", "allow",
         {"raw": saved("## Why\n"),
          "records": [got(None)]}),
    ]

    cases = bash_cases + connector_cases + linear_cases
    failures = 0
    for label, expected, extra in cases:
        got = decide(tmp, **extra)
        if got != expected:
            failures += 1
            print("FAIL {}: expected {}, got {}".format(label, expected, got))
    print("{} passed, {} failed".format(len(cases) - failures, failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
