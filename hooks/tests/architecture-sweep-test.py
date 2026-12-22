#!/usr/bin/env python3
"""/setup brings an existing project in line with its architecture doc.

`parts` says when a repository holds no code. `plan` hands reviewers every code
file (a sweep) or only the named parts, in batches no larger than the budget. A
review hands out one session's share, says what it left, and keeps its findings
for the judge. `rules` and `builds` print the doc lines an issue quotes.

Run from anywhere: python3 hooks/tests/architecture-sweep-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
SWEEP = os.path.join(PLUGIN, "skills", "setup", "architecture-sweep.py")
STATE = os.path.join(".claude", "state", "architecture-review.json")

passed = 0
failed = 0


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


def repo(files):
    root = os.path.realpath(tempfile.mkdtemp(prefix="arch-sweep-"))
    for rel, lines in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write("".join("line {}\n".format(i) for i in range(lines)))
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        subprocess.run(["git"] + args, cwd=root, env=env, check=True, capture_output=True)
    return root


def run(root, *args):
    out = subprocess.run([sys.executable, SWEEP] + list(args), cwd=root, capture_output=True, text=True)
    return out.returncode, out.stdout


def handed(root, ledger):
    """Every batch `next` hands a reviewer, in order, walked the way the review's sessions walk it: a
    new session (`resume`) when `next` says this run's share is reviewed. The walk runs on a copy of
    the ledger, so the review itself is left as the test made it."""
    walk = os.path.join(os.path.dirname(ledger), "walk")
    os.makedirs(walk, exist_ok=True)
    copy = os.path.join(walk, os.path.basename(ledger))
    shutil.copy(ledger, copy)
    batches = []
    while True:
        code, out = run(root, "next", "--ledger", copy)
        if code == 5:
            return batches
        if code == 6:
            assert run(root, "resume", "--ledger", copy)[0] == 0
            continue
        assert code == 0, out
        batch = json.loads(out)
        batches.append(batch)
        assert run(root, "done", "--ledger", copy, str(batch["id"]))[0] == 0


def covered_by(batches):
    """Every file the batches hand the reviewers, a line range counted as its file."""
    return {entry.split("#L")[0] for batch in batches for entry in batch["files"]}


expect("a repository of docs holds no code", run(repo({"README.md": 5, "docs/architecture.md": 20}), "parts")[0], 3)

# A sweep hands over every code file, in any language and in folders named like build output,
# and no doc, lock file, licence, image or kept dependency.
CODE = {
    "mix.exs": 10, "lib/billing/plan.ex": 30, "lib/billing/meter.ex": 25, "lib/account/status.ex": 20,
    "lib/app.ex": 15, "src/main.zig": 40, "engine/core.cxx": 50, "site/index.html": 20,
    "lib/shop/build/release.ex": 10, "src/doc/render.py": 10, "CMakeLists.txt": 12,
    "requirements.txt": 5, "dev-requirements.txt": 4, "requirements/base.txt": 6,
}
OTHER = {
    "pnpm-lock.yaml": 900, "Cargo.lock": 400, "LICENSE": 200, "LICENSE.txt": 20, "notes.txt": 9,
    "README.md": 8, "docs/architecture.md": 40, "logo.png": 3, "node_modules/x/index.js": 500,
    "assets/node_modules/x/index.js": 50, "vendor/lib/a.go": 50,
}
root = repo(dict(CODE, **OTHER))
ledger = os.path.join(root, STATE)
run(root, "plan", "--ledger", ledger)
expect("a sweep hands reviewers every code file and nothing else", covered_by(handed(root, ledger)), set(CODE))

# A targeted plan hands over only the named parts.
expect("plan refuses over a review that is part done", run(root, "plan", "--ledger", ledger, "--budget", "60")[0], 4)
run(root, "plan", "--ledger", ledger, "--fresh", "--budget", "60", "lib/billing", "lib/account/")
expect("a targeted plan hands over only the named parts", covered_by(handed(root, ledger)),
       {"lib/billing/plan.ex", "lib/billing/meter.ex", "lib/account/status.ex"})
run(root, "plan", "--ledger", ledger, "--fresh", "lib/*")
expect("lib/* hands over the folder's own files only", covered_by(handed(root, ledger)), {"lib/app.ex"})
code, out = run(root, "next", "--ledger", ledger)
batch = json.loads(out)
with open(os.path.join(root, batch["list"])) as handle:
    expect("next writes the batch's exact file list for the reviewers", handle.read().split("\n")[:-1], batch["files"])
expect("a part with no code is refused", run(root, "plan", "--ledger", ledger, "--fresh", "lib/payments")[0], 2)

# A file over the budget is handed over in line ranges, and no batch is over the budget.
huge = repo({"lib/huge.ex": 120, "lib/small.ex": 10})
ledger = os.path.join(huge, STATE)
run(huge, "plan", "--ledger", ledger, "--budget", "50")
batches = handed(huge, ledger)
expect("a file over the budget is read in ranges that fit", [b["files"] for b in batches],
       [["lib/huge.ex#L1-50"], ["lib/huge.ex#L51-100"], ["lib/huge.ex#L101-120", "lib/small.ex"]])
expect("no batch is over the budget", [b["lines"] for b in batches if b["lines"] > 50], [])

# One session's share, then stop and say what is left; the judge gets every run's findings.
big = repo({"src/part{}/m.py".format(i): 40 for i in range(9)})
ledger = os.path.join(big, STATE)
run(big, "plan", "--ledger", ledger, "--budget", "50")
ids = []
for _ in range(6):
    batch = json.loads(run(big, "next", "--ledger", ledger)[1])
    ids.append(batch["id"])
    run(big, "done", "--ledger", ledger, str(batch["id"]), "f-{}.json".format(batch["id"]))
expect("next hands out six batches once each, in order, then refuses a seventh",
       (ids, run(big, "next", "--ledger", ledger)[0]), ([1, 2, 3, 4, 5, 6], 6))
expect("left names each part not reviewed", run(big, "left", "--ledger", ledger)[1].split(),
       ["src/part6/**", "src/part7/**", "src/part8/**"])
expect("a new session resumes the review", run(big, "resume", "--ledger", ledger)[0], 0)
for _ in range(3):
    batch = json.loads(run(big, "next", "--ledger", ledger)[1])
    run(big, "done", "--ledger", ledger, str(batch["id"]), "f-{}.json".format(batch["id"]))
expect("next exits 5 when every batch is reviewed, and left says nothing is left",
       (run(big, "next", "--ledger", ledger)[0], run(big, "left", "--ledger", ledger)[1].strip()), (5, "nothing left"))
expect("findings names every batch reviewed and not judged, from any run",
       run(big, "findings", "--ledger", ledger)[1].split(), ["f-{}.json".format(i) for i in range(1, 10)])
expect("a review reviewed and not judged is not planned over", run(big, "plan", "--ledger", ledger, "--budget", "50")[0], 4)
run(big, "judged", "--ledger", ledger)
expect("a judged batch is not judged twice", run(big, "findings", "--ledger", ledger)[1].split(), [])
expect("a judged review can be planned again", run(big, "plan", "--ledger", ledger, "--budget", "50")[0], 0)

# The doc's rules and builds, for the issue to quote.
doc = os.path.join(root, "docs", "architecture.md")
with open(doc, "w") as handle:
    handle.write("""# Shop architecture

## What each build ships

- Hosted: core and billing; billing must meter every save.
- Marketplace: core only; sign-in and erasure must still work without billing.

## The seven rules

- **Direction.** The core never names the billing app, and no extension names
  another extension.
- **One way in and out.** Billing data is reached only through Billing.Accounts.
- **Call shape.** Callers ask one question of a service and get one answer.
- **Seams.** Does not apply: there is one provider of everything.
- **What each build carries.** Each build in the list above starts and serves its pages.
- **Leftovers.** No rule is written in two apps.
- **Tests and checks.** Each rule above has a check that reads code, not text.
""")
expect("builds lists each build the doc names", run(root, "builds", doc)[1].splitlines(), [
    "Hosted: core and billing; billing must meter every save.",
    "Marketplace: core only; sign-in and erasure must still work without billing."])
rules = run(root, "rules", doc)[1].splitlines()
expect("rules prints seven lines, a wrapped rule whole",
       (len(rules), rules[0]), (7, "Direction: The core never names the billing app, and no extension names another extension"))
expect("a doc that names no build says so by its exit", run(root, "builds", os.path.join(root, "README.md"))[0], 1)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
