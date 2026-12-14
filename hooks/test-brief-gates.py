#!/usr/bin/env python3
"""Prove the brief check on the Agent tool refuses and allows what it must.

    python3 hooks/test-brief-gates.py

Every dispatch goes through agent-brief-gates.sh, the hook Claude Code runs on the Agent tool, in a
throwaway checkout. The dispatch log a case counts is written by those same dispatches, so the record
and the round counter are proven together. A round is every verifier and architecture reviewer sent
between two runs of the adjudicator, and a change gets two.

The hook exits 0 whether it allows or denies; a denial is JSON on stdout, so each case reads the decision.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent-brief-gates.sh")
SESSION = "aaaa1111-0000-4000-8000-000000000001"
OTHER = "bbbb2222-0000-4000-8000-000000000002"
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
FIRST_VERIFY = "Verify git diff abc123..def456.\n\nClaims:\n- the refusal sentence names the month the limit resets\n"
JUDGE_BRIEF = "Model-choice: opus, judges which findings hold\nJudge the round's findings."


def re_verify(n, marker=""):
    return marker + """Re-verify: round {}, claims 2 and 3
Verify git diff def456..0a1b2c, the fix commits only.

Claims:
- claim 2: nothing is written when the save is refused
- claim 3: the limit sentence names the reset month
""".format(n)


def re_verify_extra(name):
    return """Re-verify: extra {}, a saved file is no longer cut short
Verify git diff def456..0a1b2c, the extra's fix commits only.

Claims:
- a save that fails halfway leaves the old file whole
""".format(name)


def architecture_brief(doc_line="Architecture doc: docs/architecture.md",
                       alignment="ADR alignment:\n- \"Billing data is reached only through Billing.Accounts.\"",
                       adr="ADR: docs/adr/ADR-0007-billing.md", reverify=""):
    return reverify + """read_only: true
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
    out = subprocess.run(["bash", HOOK], capture_output=True, text=True, check=False, env=env,
                         input=json.dumps({"session_id": session, "cwd": root, "tool_name": "Agent",
                                           "tool_input": tool_input})).stdout.strip()
    if not out:
        return "allow", ""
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


def setup(root, kind, brief, session=SESSION, **kwargs):
    """A dispatch a case builds its log from; it must go through, or the case proves nothing."""
    check("setup: {} goes through".format(brief.splitlines()[0]), decision(root, kind, brief, session, **kwargs), "allow")


def judge(root, session=SESSION):
    setup(root, "masthead:adjudicator", JUDGE_BRIEF, session)


def rounds(root, n, session=SESSION):
    """A first verification and `n` re-verify rounds, each judged."""
    setup(root, "masthead:verifier", FIRST_VERIFY, session)
    judge(root, session)
    for i in range(1, n + 1):
        setup(root, "masthead:verifier", re_verify(i), session)
        judge(root, session)


def main():
    plain = checkout()
    check("a verifier brief with a claims list", decision(plain, "masthead:verifier", CLAIMS), "allow")
    check("a thin brief to the verifier", decision(plain, "masthead:verifier", THIN), "deny")
    check("Claims: none is no list", decision(plain, "masthead:verifier", NONE_CLAIMS), "deny")
    check("a first claim of three words", decision(plain, "masthead:verifier", SHORT_BULLET), "deny")
    check("a first claim of four words", decision(plain, "masthead:verifier", FOUR_WORD_BULLET), "allow")
    check("a security reviewer with no claims", decision(plain, "masthead:security-reviewer", THIN), "deny")
    check("general-purpose is not screened", decision(plain, "general-purpose", THIN, model="haiku"), "allow")
    check("another plugin's verifier is not screened", decision(plain, "otherplugin:verifier", THIN), "allow")
    check("a re-verify line as a list item is not the form",
          decision(checkout(), "masthead:verifier", re_verify(1, marker="- ")), "deny")
    check("re-verify round 1 on an empty log", decision(checkout(), "masthead:verifier", re_verify(1)), "allow")
    check("MASTHEAD_BRIEF_GATE=off lets a thin brief through",
          decision(plain, "masthead:verifier", THIN, env_extra={"MASTHEAD_BRIEF_GATE": "off"}), "allow")

    # The cap counts the change's rounds on its branch, from any session, whatever number the brief writes.
    capped = checkout()
    rounds(capped, 2, OTHER)
    check("a third round written as round 1, from a new session", decision(capped, "masthead:verifier", re_verify(1)), "deny")
    check("MASTHEAD_REVERIFY_CAP=3 allows a third round",
          decision(capped, "masthead:verifier", re_verify(3), env_extra={"MASTHEAD_REVERIFY_CAP": "3"}), "allow")

    # Verifiers sent together are one round, even at the cap.
    joining = checkout()
    rounds(joining, 1)
    setup(joining, "masthead:verifier", re_verify(2))
    setup(joining, "masthead:verifier", re_verify(2))
    check("a third verifier joins the open round 2", decision(joining, "masthead:verifier", re_verify(2)), "allow")

    # Outside a branch only this session's rows count; on a branch, only that branch's.
    loose = checkout(branch=None)
    rounds(loose, 2, OTHER)
    check("outside a branch, another session's rounds do not count",
          decision(loose, "masthead:verifier", re_verify(1)), "allow")
    moved = checkout(branch="octocat/acm-9-last-issue")
    rounds(moved, 2)
    subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/" + BRANCH], cwd=moved, check=True)
    check("on a branch, another branch's rounds do not count", decision(moved, "masthead:verifier", re_verify(1)), "allow")

    # The security reviewer spends no round.
    secured = checkout()
    setup(secured, "masthead:verifier", re_verify(1))
    judge(secured)
    setup(secured, "masthead:security-reviewer", re_verify(1))
    judge(secured)
    check("a security reviewer's round spends none", decision(secured, "masthead:verifier", re_verify(2)), "allow")

    # A refused dispatch spends nothing: a refused adjudicator judged nothing.
    unjudged = checkout()
    setup(unjudged, "masthead:verifier", FIRST_VERIFY)
    check("setup: an Opus adjudicator with no Model-choice line is refused",
          decision(unjudged, "masthead:adjudicator", "Judge the round's findings.", model="opus"), "deny")
    check("a refused adjudicator judged nothing", decision(unjudged, "masthead:verifier", FIRST_VERIFY), "allow")
    check("first verifiers before any adjudicator", decision(unjudged, "masthead:verifier", FIRST_VERIFY), "allow")

    judged = checkout()
    setup(judged, "masthead:verifier", FIRST_VERIFY)
    judge(judged)
    check("after the adjudicator, a brief with no Re-verify line", decision(judged, "masthead:verifier", FIRST_VERIFY), "deny")
    # A verifier that ran with no Re-verify line after judging (here with the check off) is a round all the same.
    setup(judged, "masthead:verifier", re_verify(1))
    judge(judged)
    setup(judged, "masthead:verifier", FIRST_VERIFY, env_extra={"MASTHEAD_BRIEF_GATE": "off"})
    judge(judged)
    check("a verifier sent with no Re-verify line after judging counts as a round",
          decision(judged, "masthead:verifier", re_verify(2)), "deny")

    # An extra gets one round of its own outside the cap, and a new name past the cap buys none.
    extras = checkout()
    rounds(extras, 2)
    check("an extra's round after both scenario rounds", decision(extras, "masthead:verifier", re_verify_extra("E1")), "allow")
    check("a second round for the same extra", decision(extras, "masthead:verifier", re_verify_extra("E1")), "deny")
    setup(extras, "masthead:verifier", re_verify_extra("E2"))
    check("a third extra's name once two extras had rounds", decision(extras, "masthead:verifier", re_verify_extra("E3")), "deny")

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
    check("no ADR alignment line", decision(plain, arch, architecture_brief(alignment="")), "deny")
    check("a bare none is no alignment", decision(plain, arch, architecture_brief(alignment="ADR alignment: none")), "deny")
    check("an ADR given as a link",
          decision(plain, arch, architecture_brief(adr="ADR: https://github.com/acme/site/wiki/ADR-0007")), "deny")
    check("setup's review of existing code", decision(plain, arch, SWEEP_BRIEF), "allow")

    # Architecture rounds count toward the same cap.
    arch_rounds = checkout()
    setup(arch_rounds, "masthead:verifier", re_verify(1))
    check("an architecture re-check joins the round-1 verifier",
          decision(arch_rounds, arch, architecture_brief(reverify="Re-verify: round 1, findings arch-2\n")), "allow")
    arch_only = checkout()
    for n in (1, 2):
        setup(arch_only, arch, architecture_brief(reverify="Re-verify: round {}, findings arch-2\n".format(n)))
        judge(arch_only)
    check("after two architecture-only rounds, a verifier round", decision(arch_only, "masthead:verifier", re_verify(1)), "deny")
    check("a third architecture round",
          decision(arch_only, arch, architecture_brief(reverify="Re-verify: round 3, findings arch-2\n")), "deny")

    shutil.rmtree(SCRATCH, ignore_errors=True)
    print("{} failed".format(len(failures)) if failures else "every case correct")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
