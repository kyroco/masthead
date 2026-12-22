#!/usr/bin/env python3
"""One Gate run per batch on `landing`, and main moves only when it is green.

The batch run is two workflows in this repository, called by a starter file in
each repository (skills/setup/batch-starter.yml). The tests run the exact
shell each workflow step runs, read out of the workflow file, against
throwaway git repositories, so what is tested is what GitHub runs.

A green Gate moves main to exactly the batch's commit; anything else leaves main. The plan runs only the
Gate stored in .claude/gate.json, only on a go, and only on the pile the go checked.

Run from anywhere: python3 hooks/tests/batch-run-test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

import own_tmp

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
PLAN = os.path.join(PLUGIN, ".github", "workflows", "batch-plan.yml")
MOVE = os.path.join(PLUGIN, ".github", "workflows", "batch-move.yml")
STARTER = os.path.join(PLUGIN, "skills", "setup", "batch-starter.yml")
GATE = ".github/workflows/gate.yml"

# The plan step reads .claude/gate.json with jq, as GitHub's runners have it.
# Without it this suite cannot run that step: skip, as run-tests.sh expects.
if not shutil.which("jq"):
    print("skipped: jq is not installed, and the batch plan step reads .claude/gate.json with it")
    sys.exit(77)

passed = 0
failed = 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL " + label + ("\n     " + detail if detail else ""))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def step_script(path, step_id):
    """The `run: |` block of the step with `id: <step_id>`, dedented, as GitHub runs it."""
    lines = read(path).splitlines()
    start = None
    for i, line in enumerate(lines):
        if re.match(r"^\s+id:\s*" + re.escape(step_id) + r"\s*$", line):
            start = i
            break
    if start is None:
        raise SystemExit("no step with id {} in {}".format(step_id, path))
    for j in range(start + 1, len(lines)):
        m = re.match(r"^(\s+)run:\s*\|\s*$", lines[j])
        if m:
            indent = len(m.group(1))
            body = []
            for line in lines[j + 1:]:
                if line.strip() and len(line) - len(line.lstrip()) <= indent:
                    break
                body.append(line)
            return textwrap.dedent("\n".join(body)) + "\n"
        if re.match(r"^\s+-\s", lines[j]):
            break
    raise SystemExit("step {} in {} has no run block".format(step_id, path))


def git(cwd, *args, check_ok=True):
    env = dict(os.environ, GIT_AUTHOR_NAME="Worker", GIT_AUTHOR_EMAIL="w@example.com",
               GIT_COMMITTER_NAME="Worker", GIT_COMMITTER_EMAIL="w@example.com",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    out = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True)
    if check_ok and out.returncode != 0:
        raise SystemExit("git {} failed: {}".format(" ".join(args), out.stderr))
    return out.stdout.strip()


def commit(work, name):
    with open(os.path.join(work, name), "w", encoding="utf-8") as handle:
        handle.write(name + "\n")
    git(work, "add", name)
    git(work, "commit", "-q", "-m", "Land " + name)
    return git(work, "rev-parse", "HEAD")


def run_script(script, cwd, env):
    summary = os.path.join(cwd, "..", "summary.md")
    output = os.path.join(cwd, "..", "output.txt")
    for path in (summary, output):
        open(path, "w").close()
    full = dict(os.environ, GITHUB_STEP_SUMMARY=summary, GITHUB_OUTPUT=output,
                GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                GIT_COMMITTER_NAME="Worker", GIT_COMMITTER_EMAIL="w@example.com")
    full.update(env)
    # GitHub runs a run block with `bash --noprofile --norc -eo pipefail {0}`.
    proc = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", own_tmp.MKTEMP + script],
                          cwd=cwd, env=full, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr, read(summary), read(output)


class Repo:
    """A bare origin with main and landing, served to the workflows' own fetch steps the way GitHub serves it."""

    def __init__(self, top):
        self.top = top
        self.origin = os.path.join(top, "origin.git")
        self.work = os.path.join(top, "work")
        self.job = os.path.join(top, "job", "checkout")
        git(top, "init", "-q", "--bare", "-b", "main", self.origin)
        # GitHub lets a fetch name any commit and ask for commits and folders only.
        git(self.origin, "config", "uploadpack.allowFilter", "true")
        git(self.origin, "config", "uploadpack.allowAnySHA1InWant", "true")
        git(top, "clone", "-q", self.origin, self.work)
        self.base = commit(self.work, "base.txt")
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/main", "HEAD:refs/heads/landing")
        git(self.work, "switch", "-q", "-c", "landing", "--track", "origin/landing")

    def land(self, *names):
        shas = [commit(self.work, n) for n in names]
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/landing")
        return shas

    def main(self):
        return git(self.origin, "rev-parse", "refs/heads/main")

    def move(self, sha, gate_result="success", ref="refs/heads/landing", proof=""):
        if os.path.exists(os.path.dirname(self.job)):
            shutil.rmtree(os.path.dirname(self.job))
        os.makedirs(os.path.dirname(self.job))
        os.makedirs(self.job)
        env = self.github(SHA=sha, GATE_RESULT=gate_result, GITHUB_REF=ref, PROOF=proof)
        code, out, summary, output = run_script(step_script(MOVE, "checkout"), self.job, env)
        if code != 0:
            return code, out, summary, output
        return run_script(step_script(MOVE, "move"), self.job, env)

    def github(self, **env):
        """What GitHub hands a step: where the repository is, and a token GitHub would mint."""
        return dict(env, GITHUB_SERVER_URL="file://" + self.top, GITHUB_REPOSITORY="origin.git", TOKEN="t0ken")

    def put(self, name, text):
        full = os.path.join(self.work, name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "Put " + name)
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/landing")
        return git(self.work, "rev-parse", "HEAD")


starter = read(STARTER)

# ---- The move: main moves to exactly the batch's commit, and only on green -----------
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    b, c = repo.land("b.txt", "c.txt")
    code, out, summary, _ = repo.move(c)
    check("a green batch's move puts main at the batch's last commit", code == 0 and repo.main() == c, out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    (c,) = repo.land("c.txt")
    code, out, _, _ = repo.move(c, gate_result="failure")
    check("a failed Gate fails the move and leaves main", code != 0 and repo.main() == repo.base, out)

# Main does not move when the batch is not on landing, or main holds a commit the batch does not.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    (c,) = repo.land("c.txt")
    git(repo.work, "switch", "-q", "-c", "side", repo.base)
    stray = commit(repo.work, "stray.txt")
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/side")
    code, out, _, _ = repo.move(stray)
    check("a commit not on landing is refused", code != 0 and repo.main() == repo.base, out)
    git(repo.work, "push", "-q", "origin", stray + ":refs/heads/main")
    code, out, _, _ = repo.move(c)
    check("main holding a commit the batch lacks is refused, and main is left alone",
          code != 0 and repo.main() == stray, out)

# The move after a Gate the plan skipped for documents: main's own list decides, and code or a CI change
# never reaches main without a Gate.
DOC_GATE = json.dumps({"workflow": GATE, "starts": ["workflow_call"], "documents": ["docs/*", "README.md"]})
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.put(".claude/gate.json", DOC_GATE)
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main")
    repo.put("docs/how.md", "how\n")
    head = repo.put("README.md", "read me\n")
    code, out, summary, _ = repo.move(head, gate_result="skipped", proof="documents")
    check("a pile of only documents moves main with the Gate skipped", code == 0 and repo.main() == head, out)
    code_head = repo.put("lib/app.py", "code\n")
    code, out, _, _ = repo.move(code_head, gate_result="skipped", proof="documents")
    check("a skipped Gate on a pile with code never moves main", code != 0 and repo.main() == head, out)
    code, out, _, _ = repo.move(code_head, gate_result="skipped", proof="")
    check("a skipped Gate with no proof never moves main", code != 0 and repo.main() == head, out)
    ci = repo.put(".github/workflows/other.yml", "on: push\n")
    code, out, _, _ = repo.move(ci, gate_result="skipped", proof="documents")
    check("a change to the checks is never a document", code != 0 and repo.main() == head, out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.put(".claude/gate.json", DOC_GATE)
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main")
    repo.put(".claude/gate.json", json.dumps({"workflow": GATE, "starts": ["workflow_call"], "documents": ["lib/*"]}))
    head = repo.put("lib/app.py", "code\n")
    code, out, _, _ = repo.move(head, gate_result="skipped", proof="documents")
    check("a pile that calls its own code a document still never moves main without a Gate",
          code != 0 and repo.main() != head, out)

# ---- The plan: only the stored Gate, only on a go, only on the pile the go checked -------
PLAN_SCRIPT = step_script(PLAN, "plan")
SHA = "a" * 40
STARTER_FILE = ".github/workflows/masthead-batch.yml"
STORED = {"workflow": GATE, "starts": ["workflow_call", "workflow_dispatch"]}


def plan(stored, runs=None, event="workflow_dispatch", go_sha=SHA):
    """Run the plan step in a checkout holding `stored` as gate.json and the starter as setup writes it,
    its Gate job running `runs` (the stored Gate by default)."""
    runs = GATE if runs is None else runs
    with tempfile.TemporaryDirectory() as top:
        checkout = os.path.join(top, "checkout")
        os.makedirs(os.path.join(checkout, ".claude"))
        if stored is not None:
            with open(os.path.join(checkout, ".claude", "gate.json"), "w", encoding="utf-8") as handle:
                handle.write(json.dumps(stored))
        # Workflows that would make a guess find something, to show none is looked at.
        os.makedirs(os.path.join(checkout, ".github", "workflows"))
        with open(os.path.join(checkout, ".github", "workflows", "gate.yml"), "w") as handle:
            handle.write("name: Gate\non: [pull_request, workflow_call]\n")
        with open(os.path.join(checkout, STARTER_FILE), "w", encoding="utf-8") as handle:
            handle.write(starter.replace("uses: ./__GATE__", "uses: ./" + runs))
        ref = "refs/heads/landing"
        return run_script(PLAN_SCRIPT, checkout, {
            "GITHUB_REF": ref, "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": event, "GO_SHA": go_sha,
            "GO_PILE": "milestone Batch on go", "GO_ISSUES": "ABC-285 ABC-286",
            "GITHUB_REPOSITORY": "acme/shop", "STARTER_REF": "acme/shop/" + STARTER_FILE + "@" + ref})


code, out, _, output = plan(STORED, event="push")
check("a run started by a push stops at the plan, and the Gate never runs", code != 0 and output.strip() == "", out)
code, out, _, output = plan(STORED, go_sha="b" * 40)
check("landing that moved after the go stops the run", code != 0 and output.strip() == "", out)
code, out, _, output = plan(None)
check("with no Gate stored the batch run does not start", code != 0 and output.strip() == "", out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]},
                            runs=GATE + "\n  extra:\n    uses: ./.github/workflows/checks.yml")
check("a starter that runs a second workflow beside the stored Gate does not start", code != 0 and output.strip() == "", out)


# ---- The plan job's own fetch steps, as GitHub runs them on a go -------------------------
def plan_on(repo, sha):
    """The plan job's steps in order, on a fresh job folder, as GitHub runs them on a go for `sha`."""
    job = os.path.join(repo.top, "plan-job", "checkout")
    if os.path.exists(os.path.dirname(job)):
        shutil.rmtree(os.path.dirname(job))
    os.makedirs(job)
    env = repo.github(GITHUB_REF="refs/heads/landing", GITHUB_SHA=sha, GITHUB_EVENT_NAME="workflow_dispatch",
                      GO_SHA=sha, GITHUB_REPOSITORY="origin.git",
                      STARTER_REF="origin.git/" + STARTER_FILE + "@refs/heads/landing")
    outputs = ""
    for step_id in ("checkout", "plan", "proof"):
        code, out, _, output = run_script(step_script(PLAN, step_id), job, env)
        outputs += output
        if code != 0:
            return code, out, outputs
    return 0, out, outputs


with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.put(STARTER_FILE, starter.replace("uses: ./__GATE__", "uses: ./" + GATE))
    repo.put(GATE, "name: Gate\non: [workflow_call]\n")
    repo.put(".claude/gate.json", DOC_GATE)
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main")
    head = repo.put("lib/app.py", "code\n")
    code, out, outputs = plan_on(repo, head)
    check("the plan fetches a pile with code, passes, and runs the Gate on its commit",
          code == 0 and "sha=" + head in outputs and "test=true" in outputs and "proof=gate" in outputs, out + outputs)
    repo.move(head)
    doc = repo.put("docs/how.md", "how\n")
    code, out, outputs = plan_on(repo, doc)
    check("a pile of documents only skips the Gate",
          code == 0 and "test=false" in outputs and "proof=documents" in outputs, out + outputs)
    configs = [read(os.path.join(job, ".git", "config")) for job in (repo.job, os.path.join(top, "plan-job", "checkout"))]
    check("the token is never written into either job's git config",
          not any("AUTHORIZATION" in c or "extraheader" in c for c in configs), configs)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
