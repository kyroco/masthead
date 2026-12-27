#!/usr/bin/env python3
"""A new ADR says how it applies the architecture doc and which builds it must work in.

With an architecture doc recorded, the write gate refuses a new ADR whose Architecture
Alignment section is missing or short, the Stop gate holds it, and a pull request whose
ADR diverges from the doc is refused unless it edits the doc. ADRs already in git
history stay editable. With no doc recorded, nothing new is asked.

Run from anywhere: python3 hooks/tests/architecture-alignment-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECTIONS_GATE = os.path.join(HOOKS, "adr-sections-gate.py")
STRUCTURE_GATE = os.path.join(HOOKS, "adr-structure-gate.sh")

T = os.path.realpath(tempfile.mkdtemp(prefix="arch-alignment-test."))
BASE_ENV = {k: v for k, v in os.environ.items()
            if k not in ("ADR_DIR", "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "ADR_STRUCTURE_GATE")}

passed = failed = 0

DOC = """# Shop architecture

The target shape.

## The parts

- core in lib/core, the shop; billing in lib/billing, an extension.

## One way in and out for each body of data

- Orders are reached only through Orders, which hands back an Order.

## Core and extensions

The core never names billing.

## What each build ships

- Hosted: core and billing.
- Self-hosted: core alone, and it still takes orders.

## The seven rules

- **Direction.** The core never names an extension.
- **Seams.** Does not apply: there is one provider.
"""

ALIGNED = """## Architecture Alignment

- `Core and extensions`: conforms. Billing plugs in through the hook the core offers.
- **Direction**: conforms, the core never names billing.

Builds: Hosted, Self-hosted
"""

DIVERGES = """## Architecture Alignment

- `One way in and out for each body of data`: diverges, because reports read orders straight from the table for speed.

Builds: Hosted
"""

ENTRY = "- `Core and extensions`: conforms, billing plugs in through the hook."
CONFORMS_NOT_DIVERGES = ("- `Core and extensions`: conforms; it does not diverge, billing plugs in through the hook.\n\n"
                         "Nothing else here diverges from the doc.")


def adr(alignment="", title="ADR-0007: take orders"):
    return """# %s

## Status

Proposed

## Principle Alignment

P1 conforms.

## Context

`lib/core/orders.ex:1`.

## Options Considered

One.

## Decision

This one.

## Rationale

Because.

## Acceptance Criteria

- AC-1: an order is taken.
- AC-2: a bad order is refused.

## You Are Done When

Both hold.

## Falsifiability

If orders are lost, revisit.

%s""" % (title, alignment)


def section(body, builds="Builds: Hosted\n"):
    return adr("## Architecture Alignment\n\n%s\n\n%s" % (body, builds))


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, "-c", "core.hooksPath=/dev/null", "-c", "user.name=t",
                           "-c", "user.email=t@example.com"] + list(args),
                          capture_output=True, text=True, check=True).stdout


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def make_repo(name, doc=True, base_doc=DOC):
    """A repository on main with one commit; it records the doc only when `doc`."""
    repo = os.path.join(T, name)
    os.makedirs(os.path.join(repo, ".claude"))
    git(repo, "init", "-q", "-b", "main")
    env = {"ADR_DIR": "docs/adr"}
    if doc:
        env["ARCHITECTURE_DOC"] = "docs/architecture.md"
        write(os.path.join(repo, "docs", "architecture.md"), base_doc)
    write(os.path.join(repo, ".claude", "settings.json"), json.dumps({"env": env}))
    write(os.path.join(repo, "README.md"), "x\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "first")
    return repo


def commit(repo, files, message):
    for rel, text in files.items():
        write(os.path.join(repo, rel), text)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", message)


def gate(repo, tool, tool_input):
    """The write-time gate's decision: "deny" or "allow"."""
    env = dict(BASE_ENV, CLAUDE_PROJECT_DIR=repo)
    ran = subprocess.run([sys.executable, SECTIONS_GATE],
                         input=json.dumps({"tool_name": tool, "tool_input": tool_input, "cwd": repo}),
                         capture_output=True, text=True, cwd=repo, env=env)
    out = ran.stdout
    if not out.strip():
        # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
        return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


def write_adr(repo, text):
    return gate(repo, "Write", {"file_path": os.path.join(repo, "docs/adr/ADR-0007-take-orders.md"), "content": text})


def stop_gate(repo):
    env = dict(BASE_ENV, CLAUDE_PROJECT_DIR=repo)
    return subprocess.run(["bash", STRUCTURE_GATE], input="", capture_output=True, text=True,
                          cwd=repo, env=env).returncode


def open_pr(repo):
    return gate(repo, "Bash", {"command": "gh pr create --title 'Take orders' --body 'Builds the order page.'"})


def hand_in(repo, landfall=True):
    """The gate's decision on a worker's hand-in: the hand-in commit goes on top, the push is gated, and the
    worker is back on its work."""
    if landfall:
        path = os.path.join(repo, ".claude", "settings.json")
        with open(path) as handle:
            settings = json.load(handle)
        settings["env"]["PROJECT_LANDFALL"] = "on"
        write(path, json.dumps(settings))
    git(repo, "commit", "-q", "--allow-empty", "-m", "landfall: hand in", "-m", '{"results":[]}')
    said = gate(repo, "Bash", {"command": "git push origin feature"})
    git(repo, "reset", "-q", "--soft", "HEAD^1")
    return said


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL - %s: expected %s, got %s" % (name, want, got))


# A new ADR with a doc recorded: each refusal is short in exactly one way.
r = make_repo("new")
expect("a new ADR with no alignment section is refused", write_adr(r, adr()), "deny")
expect("a section that names no part of the doc is refused", write_adr(r, section("We follow the doc.")), "deny")
expect("a part named with no verdict is refused",
       write_adr(r, section("- `Core and extensions`: billing plugs in.")), "deny")
expect("a divergence with no why is refused", write_adr(r, section("- `Core and extensions`: diverges.")), "deny")
expect("a section with no Builds line is refused", write_adr(r, section(ENTRY, builds="")), "deny")
expect("a build the doc does not name is refused",
       write_adr(r, section(ENTRY, builds="Builds: Hosted, Cloud\n")), "deny")
expect("a full section is accepted", write_adr(r, adr(ALIGNED)), "allow")
expect("one heading per part and a bulleted Builds list are accepted",
       write_adr(r, adr("## Architecture Alignment\n\n### Core and extensions\n\nConforms: billing plugs in "
                        "through the hook.\n\n**Builds:**\n\n- Hosted\n- Self-hosted\n")), "allow")

FLAT_DOC = "\n\n".join("# %s\n\nThe core never names an extension." % lens for lens in (
    "Direction", "One way in and out", "Call shape", "Seams", "What each build carries",
    "Leftovers", "Tests and checks"))
r = make_repo("flat-doc", base_doc=FLAT_DOC)
expect("a doc whose parts are top-level headings has parts an ADR can name",
       write_adr(r, section("- Direction: conforms, the core names no extension.")), "allow")

r = make_repo("stop")
write(os.path.join(r, "docs/adr/ADR-0007-take-orders.md"), adr())
expect("the Stop gate holds a new ADR with no alignment section", stop_gate(r), 2)

r = make_repo("empty-then-edit")
path = os.path.join(r, "docs/adr/ADR-0007-take-orders.md")
write(path, "\n")
expect("an Edit that fills an empty new ADR without the section is refused",
       gate(r, "Edit", {"file_path": path, "old_string": "\n", "new_string": adr()}), "deny")

r = make_repo("shell-write")
git(r, "switch", "-q", "-c", "feature")
expect("a shell write of a new ADR is refused even when the same command opens a pull request",
       gate(r, "Bash", {"command": "cat > docs/adr/ADR-0009-new.md <<'EOF'\n# ADR-0009\nEOF\n"
                                   "git add -A && git commit -m x && gh pr create --title t --body b"}), "deny")

# ADRs already in git history.
r = make_repo("committed-old")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr()}, "an ADR from before")
expect("an Edit of a committed ADR is not asked for the section",
       gate(r, "Edit", {"file_path": os.path.join(r, "docs/adr/ADR-0007-take-orders.md"),
                        "old_string": "Proposed", "new_string": "Accepted"}), "allow")

r = make_repo("moved")
commit(r, {"docs/adr/proposed/ADR-0007-take-orders.md": adr()}, "an ADR from before")
os.makedirs(os.path.join(r, "docs/adr/current"))
os.rename(os.path.join(r, "docs/adr/proposed/ADR-0007-take-orders.md"),
          os.path.join(r, "docs/adr/current/ADR-0007-take-orders.md"))
expect("an old ADR moved to another folder, unstaged, does not hold the stop", stop_gate(r), 0)

r = make_repo("committed-aligned")
path = os.path.join(r, "docs/adr/ADR-0007-take-orders.md")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(ALIGNED)}, "Write ADR-0007")
expect("an Edit that leaves a committed ADR's entry with no verdict is refused",
       gate(r, "Edit", {"file_path": path,
                        "old_string": "- `Core and extensions`: conforms. Billing plugs in through the hook the core offers.",
                        "new_string": "- `Core and extensions`: reports read orders straight from billing."}), "deny")

r = make_repo("doc-changed")
path = os.path.join(r, "docs/adr/ADR-0007-take-orders.md")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(ALIGNED)}, "Write ADR-0007")
commit(r, {"docs/architecture.md": DOC.replace("Self-hosted", "On-premises")
           .replace("## Core and extensions", "## The core and its extensions")}, "Rename a build and a part")
expect("after the doc renames a part and a build, an Edit of an old ADR is allowed",
       gate(r, "Edit", {"file_path": path, "old_string": "Proposed", "new_string": "Superseded"}), "allow")

r = make_repo("no-doc", doc=False)
expect("with no doc recorded, a new ADR without the section is accepted", write_adr(r, adr()), "allow")

# The pull request.
r = make_repo("pr-diverges")
git(r, "switch", "-q", "-c", "feature")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(DIVERGES)}, "Write ADR-0007")
expect("a pull request whose ADR diverges and leaves the doc unchanged is refused", open_pr(r), "deny")
expect("the connector's pull request is refused the same way",
       gate(r, "mcp__github__create_pull_request",
            {"title": "Take orders", "body": "x", "base": "main", "head": "feature"}), "deny")
commit(r, {"docs/architecture.md": DOC + "\nReports may read orders from the table (ADR-0007).\n"}, "Update the doc")
expect("the same pull request with the doc edited is allowed", open_pr(r), "allow")

r = make_repo("pr-conforms")
git(r, "switch", "-q", "-c", "feature")
commit(r, {"docs/adr/ADR-0007-take-orders.md": section(CONFORMS_NOT_DIVERGES)}, "Write ADR-0007")
expect("a pull request whose ADR conforms ('it does not diverge') is allowed", open_pr(r), "allow")

r = make_repo("pr-old-divergence")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(DIVERGES)}, "an older divergence, already answered")
git(r, "switch", "-q", "-c", "feature")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(DIVERGES).replace("Proposed", "Accepted")}, "Accept it")
expect("a pull request that adds no new divergence is allowed", open_pr(r), "allow")

# The Landfall hand-in.
r = make_repo("hand-in-diverges")
git(r, "switch", "-q", "-c", "feature")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(DIVERGES)}, "Write ADR-0007")
expect("a push of the work branch with no hand-in on it is not checked",
       gate(r, "Bash", {"command": "git push origin feature"}), "allow")
expect("outside a repository that lands through Landfall, a commit with that title is no hand-in",
       hand_in(r, landfall=False), "allow")
expect("a hand-in whose ADR diverges and leaves the doc unchanged is refused", hand_in(r), "deny")
commit(r, {"docs/architecture.md": DOC + "\nReports may read orders from the table (ADR-0007).\n"}, "Update the doc")
expect("the same hand-in with the doc edited is allowed", hand_in(r), "allow")

r = make_repo("hand-in-conforms")
git(r, "switch", "-q", "-c", "feature")
commit(r, {"docs/adr/ADR-0007-take-orders.md": section(CONFORMS_NOT_DIVERGES)}, "Write ADR-0007")
expect("a hand-in whose ADR conforms is allowed", hand_in(r), "allow")

r = make_repo("hand-in-old-divergence")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(DIVERGES)}, "an older divergence, already answered")
git(r, "switch", "-q", "-c", "feature")
commit(r, {"docs/adr/ADR-0007-take-orders.md": adr(DIVERGES).replace("Proposed", "Accepted")}, "Accept it")
expect("a hand-in that adds no new divergence is allowed", hand_in(r), "allow")

shutil.rmtree(T, ignore_errors=True)
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
