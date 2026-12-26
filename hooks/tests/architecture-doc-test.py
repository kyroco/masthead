#!/usr/bin/env python3
"""/setup finds or starts the project's architecture doc.

`architecture-doc.py find` names the architecture docs at the common paths.
`project_fact.py --architecture-doc` prints the recorded doc's path, as a skill's
shell runs it. `architecture-doc.py check` passes a doc only when it states each of
the seven lenses as a rule, cites the principles by number, and copies none of
their text; with --draft it also needs the template's sections filled.

Run from anywhere: python3 hooks/tests/architecture-doc-test.py
"""
import json
import os
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
FACT = os.path.join(PLUGIN, "hooks", "project_fact.py")
DOC = os.path.join(PLUGIN, "skills", "setup", "architecture-doc.py")

passed = 0
failed = 0


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


def repo():
    root = os.path.realpath(tempfile.mkdtemp(prefix="arch-doc-"))
    os.mkdir(os.path.join(root, ".git"))
    os.mkdir(os.path.join(root, ".claude"))
    return root


def write(root, rel, text=""):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)
    return path


def settings(root, env, leaf="settings.json"):
    write(root, os.path.join(".claude", leaf), json.dumps({"env": env}))


def clean_env(project=None):
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("CLAUDE_CODE_REMOTE", None)
    env.pop("MASTHEAD_WORKSPACE", None)
    if project:
        env["CLAUDE_PROJECT_DIR"] = project
    return env


def fact(root, cwd=None, project=True, option="--architecture-doc"):
    """project=False is a skill's Bash call, where Claude Code sets no CLAUDE_PROJECT_DIR."""
    out = subprocess.run([sys.executable, FACT, option], cwd=cwd or root,
                         env=clean_env(root if project else None),
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def doc_status(root):
    return fact(root, project=False, option="--architecture-doc-status")


def find(root, cwd=None):
    out = subprocess.run([sys.executable, DOC, "find"], cwd=cwd or root, env=clean_env(),
                         capture_output=True, text=True)
    return out.returncode, out.stdout.split()


def check(doc, principles=None):
    args = [sys.executable, DOC, "check", doc] + ([principles] if principles else [])
    out = subprocess.run(args, env=clean_env(), capture_output=True, text=True)
    return out.returncode, out.stdout


# find: the architecture docs at the common paths.
root = repo()
expect("no doc anywhere", find(root), (0, []))
write(root, "ARCHITECTURE.md", "# Architecture\n")
write(root, "docs/architecture.md", "# Architecture\n")
write(root, "docs/shop/architecture.md", "# Shop\n")
write(root, "docs/architecture/README.md", "# Architecture\n")
write(root, "node_modules/pkg/docs/architecture.md", "not ours\n")
write(root, "docs/notes.md", "not a doc\n")
expect("each common path, and nothing under node_modules and no other note", find(root),
       (0, sorted(["ARCHITECTURE.md", "docs/architecture.md", "docs/shop/architecture.md",
                   "docs/architecture/README.md"])))

# The recorded path, read as a skill's shell reads it (Claude Code sets no CLAUDE_PROJECT_DIR there).
root = repo()
write(root, "docs/architecture.md", "# Architecture\n")
settings(root, {"ISSUE_TRACKER": "linear", "ARCHITECTURE_DOC": "docs/architecture.md"})
expect("a skill's shell prints the recorded doc", fact(root, project=False),
       os.path.join(root, "docs", "architecture.md"))
write(root, "ARCHITECTURE.md", "# Mine\n")
settings(root, {"ARCHITECTURE_DOC": "ARCHITECTURE.md"}, "settings.local.json")
expect("the personal settings file wins", fact(root, project=False), os.path.join(root, "ARCHITECTURE.md"))
expect("the status uses the personal path", doc_status(root), "found " + os.path.join(root, "ARCHITECTURE.md"))
root = repo()
expect("no architecture doc setting", doc_status(root), "unset")
settings(root, {"ARCHITECTURE_DOC": "docs/gone.md"})
expect("a recorded doc that is no longer there", fact(root, project=False), "")
expect("a missing file inside the repository", doc_status(root), "missing docs/gone.md")
outside = write(os.path.realpath(tempfile.mkdtemp()), "architecture.md", "# Not this repo\n")
inside = write(root, "docs/my architecture.md", "# Architecture\n")
os.symlink(outside, os.path.join(root, "link.md"))
for path in (os.path.relpath(outside, root), inside, "link.md", "docs"):
    settings(root, {"ARCHITECTURE_DOC": path})
    expect("a rejected path gives no usable file: " + path, fact(root, project=False), "")
    expect("a rejected path is invalid: " + path, doc_status(root), "invalid " + path)

# A worktree: the main checkout's fact, the worktree's own copy of the doc.
main = os.path.realpath(tempfile.mkdtemp(prefix="arch-main-"))
subprocess.run(["git", "init", "-q", main], check=True)
write(main, "docs/architecture.md", "# Architecture\n")
subprocess.run(["git", "-C", main, "add", "."], check=True)
subprocess.run(["git", "-C", main, "-c", "user.name=t", "-c", "user.email=t@t",
                "commit", "-q", "-m", "init"], check=True)
settings(main, {"ARCHITECTURE_DOC": "docs/architecture.md"})
tree = os.path.join(os.path.realpath(tempfile.mkdtemp(prefix="arch-tree-")), "wt")
subprocess.run(["git", "-C", main, "worktree", "add", "-q", tree], check=True)
expect("a worker's shell in a worktree", fact(tree, project=False),
       os.path.join(tree, "docs", "architecture.md"))
expect("the status resolves in the worktree", doc_status(tree), "found " + os.path.join(tree, "docs", "architecture.md"))

# check: the doc states the seven lenses as rules and cites principles by number.
PRINCIPLES = """# Project

## Principles

- P1. Tenants are kept apart at two layers: the database's row security is the
  real filter, and code sets the tenant once per request.
- P4. A route that carries business logic hands it to a service and stays thin.
- P9. One way in and out. A body of data is reached through one module: the
  caller asks for what it needs, and nothing else reads or writes its tables.
"""
GOOD = """# Architecture

## The seven rules

- **Direction.** The core never names an extension, and extensions do not lean on each other.
- **One way in and out.** Billing data is reached only through one module, which hands back an object (P9).
- **Call shape.** A route asks one service one question and gets a whole answer back (P4).
- **Seams.** Does not apply: this project has one provider of each kind, so no seam is a real swap yet.
- **What each build carries.** The open-source build runs every page with billing absent.
- **Leftovers.** One rule lives in one place; a copy left behind by a move is deleted in the same PR.
- **Tests and checks.** A test proves behavior through the module's door, never by reading its tables (P1).
"""
root = repo()
principles = write(root, "CLAUDE.md", PRINCIPLES)
good = write(root, "docs/architecture.md", GOOD)
code, out = check(good, principles)
expect("a doc that states all seven rules and cites principles", code, 0)

bad = write(root, "missing.md", GOOD.replace(
    "- **Leftovers.** One rule lives in one place; a copy left behind by a move is deleted in the same PR.\n", ""))
expect("a lens left out fails", check(bad, principles)[0], 1)
bad = write(root, "copied.md", GOOD + "\nP9: A body of data is reached through one module: the caller asks for what it needs.\n")
expect("principle text copied into the doc fails", check(bad, principles)[0], 1)
uncited_rules = GOOD.replace(" (P9)", "").replace(" (P4)", "").replace(" (P1)", "")
uncited = write(root, "uncited.md", uncited_rules)
expect("principles exist but none is cited", check(uncited, principles)[0], 1)
headings = write(root, "principles-heading.md", "# Rules\n\n"
                 "## P1. Tenants apart\n\nTenants are kept apart at two layers of the system always.\n\n"
                 "## P9. One way in and out\n\nA body of data is reached through one module only and nothing else.\n")
expect("principles written as headings: an uncited doc fails", check(uncited, headings)[0], 1)

PROSE = """# Architecture

Direction of travel for the team this year is to ship faster.
One way in and out of the cluster is the load balancer.
Call shape varies a lot across the codebase today.
Seams are where we split the monolith into services.
What each build carries depends on the customer contract.
Leftovers from the old system are still being cleaned up (P1).
Tests and checks run on every push to the main branch.
"""
code, out = check(write(root, "prose.md", PROSE), principles)
expect("sentences that start with lens names are not rules", code, 1)

SECTIONS = """# Shop architecture

Shop sells boxes online. This doc is the target shape every decision record and
pull request is checked against.

## The parts

The core app lives in apps/core; billing in apps/billing is an extension.

## One way in and out for each body of data

Orders are reached only through Shop.Orders, which hands back an Order struct (P9).

## Core and extensions

The core never names billing; billing registers itself with the core at start.

## What each build ships

The open build ships the core alone; the hosted build adds billing.

"""
full_draft = SECTIONS + GOOD.split("\n", 2)[2]


def check_draft(doc, principles=None):
    args = [sys.executable, DOC, "check", "--draft", doc] + ([principles] if principles else [])
    out = subprocess.run(args, env=clean_env(), capture_output=True, text=True)
    return out.returncode, out.stdout


code, out = check_draft(write(root, "draft.md", full_draft), principles)
expect("a full draft passes the draft check", code, 0)
bad = write(root, "draft-placeholder.md", full_draft.replace(
    "The open build ships the core alone; the hosted build adds billing.",
    "<Each build or edition this project ships, one line each.>"))
expect("a draft with a section left as a placeholder fails", check_draft(bad, principles)[0], 1)
bad = write(root, "draft-dropped.md", full_draft.replace(
    "## Core and extensions\n\nThe core never names billing; billing registers itself with the core at start.\n\n", ""))
expect("a draft missing a section fails", check_draft(bad, principles)[0], 1)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
