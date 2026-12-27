#!/usr/bin/env python3
"""Prove the brief check on the Agent tool refuses and allows what it must.

    python3 hooks/test-brief-gates.py

Every dispatch goes through agent-brief-gates.sh, the hook Claude Code runs on the Agent tool, in a
throwaway checkout.

The hook exits 0 whether it allows or denies; a denial is JSON on stdout, so each case reads the decision.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
import own_tmp  # noqa: E402,F401

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent-brief-gates.sh")
SESSION = "aaaa1111-0000-4000-8000-000000000001"
BRANCH = "octocat/acm-38-cap"
SCRATCH = tempfile.mkdtemp(prefix="brief-gates-")

CLAIMS = """read_only: true
Scenario: Given a saved note, When the plan limit is reached, Then the save is refused.
Verify git diff abc123..def456.

Claims:
- the refusal sentence names the month the limit resets
- nothing is written when the save is refused
Not proven: the refusal under two saves at once.
"""
THIN = "Verify this diff and report what you find.\n"
NONE_CLAIMS = "Verify git diff abc123..def456.\n\nClaims: none\n"
SHORT_BULLET = "Verify git diff abc123..def456.\n\nClaims:\n- limit sentence true\n"
FOUR_WORD_BULLET = "Verify git diff abc123..def456.\n\nClaims:\n- limit sentence is true\n"
def architecture_brief(doc_line="Architecture doc: docs/architecture.md",
                       alignment="ADR alignment:\n- \"Billing data is reached only through Billing.Accounts.\"",
                       adr="ADR: docs/adr/ADR-0007-billing.md"):
    return """read_only: true
Issue: ACM-34.
Review git diff abc123..def456.
{}
{}
{}
Principles: CLAUDE.md
Mockup: none
""".format(adr, alignment, doc_line)


# Setup's review of existing code, in the shape references/dispatch-brief.md gives.
SWEEP_BRIEF = """read_only: true
Sweep: the files listed in .claude/state/architecture-review-batch-1.txt, at commit 824f48c0.
Lenses: Direction, One way in and out.
ADR: none
ADR alignment: none, this reviews existing code against the doc
Architecture doc: docs/architecture.md
Principles: CLAUDE.md.
"""


def checkout(branch=BRANCH, doc="docs/architecture.md"):
    """A throwaway checkout on `branch` (None: a folder outside any git checkout) that records `doc`."""
    root = os.path.realpath(tempfile.mkdtemp(dir=SCRATCH))
    if branch:
        subprocess.run(["git", "init", "-q", "-b", branch, "."], cwd=root, check=True, capture_output=True,
                       env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull))
    os.makedirs(os.path.join(root, "docs"))
    with open(os.path.join(root, "docs", "architecture.md"), "w") as fh:
        fh.write("# Architecture\n")
    with open(os.path.join(root, "docs", "other.md"), "w") as fh:
        fh.write("# Other\n")
    os.makedirs(os.path.join(root, ".claude"))
    with open(os.path.join(root, ".claude", "settings.json"), "w") as fh:
        json.dump({"env": {"ARCHITECTURE_DOC": doc}} if doc else {"env": {}}, fh)
    return root


def dispatch(root, kind, brief, session=SESSION, model=None, env_extra=None):
    """Send one Agent call through agent-brief-gates.sh: (decision, reason)."""
    tool_input = {"subagent_type": kind, "prompt": brief, "name": "case"}
    if model:
        tool_input["model"] = model
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("MASTHEAD_", "CLAUDE_PLUGIN_OPTION_"))}
    env.update(CLAUDE_PROJECT_DIR=root, TMPDIR=SCRATCH + "/", CLAUDE_CONFIG_DIR=SCRATCH)
    env.update(env_extra or {})
    ran = subprocess.run(["bash", HOOK], capture_output=True, text=True, check=False, env=env,
                         input=json.dumps({"session_id": session, "cwd": root, "tool_name": "Agent",
                                           "tool_input": tool_input}))
    out = ran.stdout.strip()
    if not out:
        # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
        return ("allow", "") if ran.returncode == 0 else ("crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:]), "")
    try:
        decoded = json.loads(out)["hookSpecificOutput"]
        return decoded["permissionDecision"], decoded.get("permissionDecisionReason", "")
    except Exception:
        return "unparseable: " + out[:80], out


failures = []


def check(label, actual, expected):
    if actual != expected:
        failures.append(label)
        print("FAIL  {}: expected {}, got {}".format(label, expected, actual))


def decision(*args, **kwargs):
    return dispatch(*args, **kwargs)[0]


def main():
    plain = checkout()
    sec = "masthead:security-reviewer"
    check("a security reviewer brief with a claims list", decision(plain, sec, CLAIMS), "allow")
    check("a thin brief to the security reviewer", decision(plain, sec, THIN), "deny")
    check("Claims: none is no list", decision(plain, sec, NONE_CLAIMS), "deny")
    check("a first claim of three words", decision(plain, sec, SHORT_BULLET), "deny")
    check("a first claim of four words", decision(plain, sec, FOUR_WORD_BULLET), "allow")
    check("general-purpose is not screened", decision(plain, "general-purpose", THIN, model="haiku"), "allow")
    check("another plugin's security reviewer is not screened", decision(plain, "otherplugin:security-reviewer", THIN), "allow")
    check("MASTHEAD_BRIEF_GATE=off lets a thin brief through",
          decision(plain, sec, THIN, env_extra={"MASTHEAD_BRIEF_GATE": "off"}), "allow")

    # The architecture reviewer's brief names the recorded doc, the ADR by path, and the ADR's alignment lines.
    arch = "masthead:architecture-reviewer"
    check("an architecture brief naming the recorded doc", decision(plain, arch, architecture_brief()), "allow")
    verdict, reason = dispatch(plain, arch, architecture_brief(doc_line=""))
    check("no doc line", verdict, "deny")
    check("the refusal gives the recorded doc's path", "docs/architecture.md" in reason, True)
    check("none recorded when a doc is recorded",
          decision(plain, arch, architecture_brief(doc_line="Architecture doc: none recorded")), "deny")
    check("another file than the recorded doc",
          decision(plain, arch, architecture_brief(doc_line="Architecture doc: docs/other.md")), "deny")
    check("no doc recorded, and the brief says so",
          decision(checkout(doc=None), arch, architecture_brief(doc_line="Architecture doc: none recorded")), "allow")
    for doc in ("docs/missing.md", "../architecture.md"):
        check("a recorded but unusable path cannot be called unrecorded: " + doc,
              decision(checkout(doc=doc), arch, architecture_brief(doc_line="Architecture doc: none recorded")), "deny")
    check("no ADR alignment line", decision(plain, arch, architecture_brief(alignment="")), "deny")
    check("a bare none is no alignment", decision(plain, arch, architecture_brief(alignment="ADR alignment: none")), "deny")
    check("an ADR given as a link",
          decision(plain, arch, architecture_brief(adr="ADR: https://github.com/acme/site/wiki/ADR-0007")), "deny")
    check("setup's review of existing code", decision(plain, arch, SWEEP_BRIEF), "allow")

    shutil.rmtree(SCRATCH, ignore_errors=True)
    print("{} failed".format(len(failures)) if failures else "every case correct")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
