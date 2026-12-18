#!/usr/bin/env python3
"""The batch runs only when the person says go, on exactly the pile the go checked.

Each case builds a throwaway repository (a bare "GitHub" remote and a checkout) that opted in to the batch
run, lands commits on `landing`, and runs the real skills/work-on/batch-go.py as the foreman would when the
person says go. gh is a stand-in that records each call, which is the run GitHub is asked to start. Where a
go starts a run, the case then runs the exact shell of the plan step (.github/workflows/batch-plan.yml) and
the move step (.github/workflows/batch-move.yml) with what GitHub would give them for that go.

Run from anywhere: python3 hooks/tests/batch-go-test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
GO = os.path.join(PLUGIN, "skills", "work-on", "batch-go.py")
PLAN = os.path.join(PLUGIN, ".github", "workflows", "batch-plan.yml")
MOVE = os.path.join(PLUGIN, ".github", "workflows", "batch-move.yml")
GATE_PY = os.path.join(PLUGIN, "skills", "setup", "gate.py")
GATE = ".github/workflows/gate.yml"
STARTER = ".github/workflows/masthead-batch.yml"
PLAIN_GATE = "name: Gate\non: [workflow_call, workflow_dispatch]\njobs:\n  gate:\n    runs-on: ubuntu-latest\n"
# A Gate that reruns only what failed after a red batch, as Korium's does: it takes the red run's commit and jobs.
RERUN_GATE = """name: Gate
on:
  workflow_call:
    inputs:
      since:
        type: string
        default: ""
      rerun:
        type: string
        default: ""
  workflow_dispatch:
jobs:
  gate:
    runs-on: ubuntu-latest
"""

OLD_STARTER = """name: Masthead batch
on:
  push:
    branches: [landing]
concurrency:
  group: masthead-batch
  cancel-in-progress: false
jobs:
  plan:
    uses: kyroco/masthead/.github/workflows/batch-plan.yml@main
  gate:
    needs: plan
    permissions: { contents: read }
    uses: ./.github/workflows/gate.yml
    secrets: inherit
"""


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
        print("FAIL " + label + ("\n     " + str(detail) if detail else ""))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def step_script(path, step_id):
    """The `run: |` block of the step with `id: <step_id>`, dedented, as GitHub runs it."""
    lines = read(path).splitlines()
    start = next(i for i, line in enumerate(lines) if re.match(r"^\s+id:\s*" + re.escape(step_id) + r"\s*$", line))
    for j in range(start + 1, len(lines)):
        m = re.match(r"^(\s+)run:\s*\|\s*$", lines[j])
        if m:
            indent, body = len(m.group(1)), []
            for line in lines[j + 1:]:
                if line.strip() and len(line) - len(line.lstrip()) <= indent:
                    break
                body.append(line)
            return textwrap.dedent("\n".join(body)) + "\n"
    raise SystemExit("step {} in {} has no run block".format(step_id, path))


ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
           GIT_AUTHOR_NAME="Worker", GIT_AUTHOR_EMAIL="w@example.com",
           GIT_COMMITTER_NAME="Worker", GIT_COMMITTER_EMAIL="w@example.com")


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("git {} failed: {}".format(" ".join(args), r.stderr))
    return r.stdout.strip()


def run_step(script, cwd, env):
    summary, output = os.path.join(cwd, "..", "summary.md"), os.path.join(cwd, "..", "output.txt")
    for path in (summary, output):
        open(path, "w").close()
    full = dict(ENV, GITHUB_STEP_SUMMARY=summary, GITHUB_OUTPUT=output)
    full.update(env)
    proc = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
                          cwd=cwd, env=full, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr, read(summary), read(output)


class Repo:
    """A bare remote opted in to the batch run, a checkout of it, and a gh that logs each call."""

    def __init__(self, top, linear=True, opted_in=True, starter=None, gh_fails="", gate=PLAIN_GATE, landfall=False):
        self.top = top
        self.remote = os.path.join(top, "remote.git")
        self.work = os.path.join(top, "work")
        self.log = os.path.join(top, "gh-calls.jsonl")
        self.answers_path = os.path.join(top, "gh-answers.json")
        git(top, "init", "-q", "--bare", "-b", "main", self.remote)
        git(top, "clone", "-q", self.remote, self.work)
        git(self.work, "switch", "-q", "-c", "main")
        env = {"ISSUE_TRACKER": "linear", "LINEAR_TEAM_KEY": "ABC"} if linear else {}
        if landfall:
            env["PROJECT_LANDFALL"] = "on"
        self.write(".claude/settings.json", json.dumps({"env": env}))
        self.write(GATE, gate)
        self.write(".claude/gate.json", json.dumps({"workflow": GATE, "starts": ["workflow_call", "workflow_dispatch"]}))
        if starter is not None:
            self.write(STARTER, starter)
        elif opted_in:
            # The starter exactly as setup writes it for this Gate.
            self.write(STARTER, subprocess.run([sys.executable, GATE_PY, "starter", "--root", self.work], env=ENV,
                                               capture_output=True, text=True, check=True).stdout)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "Base")
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/main", "HEAD:refs/heads/landing")
        git(self.work, "switch", "-q", "-c", "landing", "--track", "origin/landing")
        self.base = git(self.work, "rev-parse", "HEAD")
        bin_dir = os.path.join(top, "bin")
        os.makedirs(bin_dir)
        shim = os.path.join(bin_dir, "gh")
        with open(shim, "w") as handle:
            handle.write("#!/usr/bin/env python3\nimport json, sys\n"
                         "with open({!r}, 'a') as h:\n    h.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                         "fail = {!r}\n"
                         "if fail and sys.argv[1:3] == ['workflow', 'run']:\n"
                         "    sys.stderr.write(fail + '\\n')\n    sys.exit(1)\n"
                         # what GitHub answers a read, set per case with repo.answer.
                         "import os\nanswers = {{}}\n"
                         "if os.path.exists({!r}):\n    answers = json.load(open({!r}))\n"
                         "key = ' '.join(sys.argv[1:3] + sys.argv[3:4] * (sys.argv[1:3] == ['run', 'view']))\n"
                         "said = answers.get(key)\n"
                         "if isinstance(said, dict) and 'fail' in said:\n"
                         "    sys.stderr.write(said['fail'] + '\\n')\n    sys.exit(1)\n"
                         "if said is not None:\n    sys.stdout.write(json.dumps(said))\n".format(
                             self.log, gh_fails, self.answers_path, self.answers_path))
        os.chmod(shim, 0o755)
        self.path = bin_dir + os.pathsep + os.environ.get("PATH", "")

    def write(self, rel, text):
        full = os.path.join(self.work, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as handle:
            handle.write(text)

    def land(self, message, name=None, branch="landing", onto=None, text=None):
        """A worker's landing: start from the newest pile (or `onto`), commit, push to the pile's branch."""
        git(self.work, "fetch", "-q", "origin")
        git(self.work, "switch", "-q", "--detach", onto or "origin/" + branch)
        name = name or re.sub(r"\W+", "-", message)[:40] + ".txt"
        self.write(name, (text if text is not None else message) + "\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", message)
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/" + branch)
        return git(self.work, "rev-parse", "HEAD")

    def land_hotfix(self, message, name=None, text=None):
        """A hotfix worker: rebase onto what `--hotfix --base` prints, then push to hotfix."""
        code, out = self.go("--hotfix", "--base")
        if code != 0:
            raise SystemExit("--hotfix --base failed: " + out)
        return self.land(message, name=name, branch="hotfix", onto=out.splitlines()[0], text=text)

    def join(self, message, edit=None):
        """A worker that merged landing into its own branch before it pushed: its commit is made on the pile
        as it was one landing ago, the newest pile is merged in with a merge commit, and the merge is pushed.
        `edit` adds a file by hand to the merge. Returns (the worker's commit, the merge)."""
        git(self.work, "fetch", "-q", "origin")
        git(self.work, "switch", "-q", "--detach", "origin/landing~1")
        name = re.sub(r"\W+", "-", message)[:40] + ".txt"
        self.write(name, message + "\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", message)
        own = git(self.work, "rev-parse", "HEAD")
        subprocess.run(["git", "merge", "-q", "--no-ff", "--no-commit", "origin/landing"], cwd=self.work, env=ENV,
                       capture_output=True, text=True)
        if edit:
            self.write(edit, "added by hand in the merge\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "Merge remote-tracking branch 'origin/landing' into work")
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/landing")
        return own, git(self.work, "rev-parse", "HEAD")

    def go(self, *args, extra_env=None):
        env = dict(ENV, PATH=self.path, CLAUDE_PROJECT_DIR=self.work)
        env.update(extra_env or {})
        r = subprocess.run([sys.executable, GO, *args], cwd=self.work, env=env, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def answer(self, answers):
        """What the stand-in gh prints: {"run list": [...], "run view <id>": {...}, "run rerun": {"fail": "..."}}."""
        with open(self.answers_path, "w") as handle:
            json.dump(answers, handle)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        return [json.loads(line) for line in read(self.log).splitlines() if line.strip()]

    def ref(self, name):
        return git(self.remote, "rev-parse", "refs/heads/" + name)

    def inputs(self, call):
        return dict(call[i + 1].split("=", 1) for i, arg in enumerate(call) if arg == "-f")

    def run_batch(self, call, gate_result="success"):
        """What GitHub runs for this dispatch: the plan at the pile's head as it is now, then the move."""
        job = os.path.join(self.top, "job")
        if os.path.exists(job):
            shutil.rmtree(job)
        os.makedirs(job)
        checkout = os.path.join(job, "checkout")
        git(job, "clone", "-q", self.remote, checkout)
        branch = call[call.index("--ref") + 1]
        head = self.ref(branch)
        git(checkout, "checkout", "-q", head)
        inputs = self.inputs(call)
        ref = "refs/heads/" + branch
        code, out, summary, output = run_step(step_script(PLAN, "plan"), checkout, {
            "GITHUB_REF": ref, "GITHUB_SHA": head, "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REPOSITORY": "acme/shop", "STARTER_REF": "acme/shop/" + STARTER + "@" + ref,
            "GO_SHA": inputs.get("sha", ""), "GO_PILE": inputs.get("pile", ""), "GO_ISSUES": inputs.get("issues", "")})
        if code != 0:
            return "plan", code, out
        sha = output.strip().split("=", 1)[1]
        # the plan's second step says whether the Gate runs; when it does not, the Gate
        # job is skipped and the move is told so, as the starter wires it.
        _, said, _, proof_output = run_step(step_script(PLAN, "proof"), checkout,
                                            {"GITHUB_SHA": head, "TOKEN": "unused"})
        outputs = dict(line.split("=", 1) for line in proof_output.split() if "=" in line)
        self.last_plan = outputs
        if outputs.get("test") == "false":
            gate_result = "skipped"
        code, out, moved, _ = run_step(step_script(MOVE, "move"), checkout,
                                       {"SHA": sha, "GATE_RESULT": gate_result, "GITHUB_REF": ref,
                                        "PROOF": outputs.get("proof", ""), "GITHUB_SERVER_URL": "https://github.com"})
        self.last_log, self.last_summary = out, moved
        return "move", code, said + out + summary


def dispatches(calls):
    return [c for c in calls if c[:2] == ["workflow", "run"]]


def parents(repo, sha):
    return git(repo.remote, "rev-list", "--parents", "-n", "1", sha).split()[1:]


# ---- MAST-143 S4: in a Landfall repository, a go for a milestone is one run on landing's head, and a green run
# moves main there ----------
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top, landfall=True)
    repo.land("Add the go script (ABC-285)")
    repo.land("Give a hotfix its own pile\n\nFixes ABC-286")
    c = repo.land("Follow up on the go script (ABC-285)")
    code, out = repo.go("--milestone", "Batch on go", "ABC-285", "abc-286", "ABC-287")
    runs = dispatches(repo.calls())
    call = runs[0] if runs else ["workflow", "run", "", "--ref", "landing"]
    inputs = repo.inputs(call)
    check("a milestone go starts exactly one run, on landing, for landing's head and the pile's issues",
          code == 0 and len(runs) == 1 and call[2:5] == ["masthead-batch.yml", "--ref", "landing"]
          and inputs.get("sha") == c and inputs.get("issues") == "ABC-285 ABC-286", (out, repo.calls()))
    where, code, out = repo.run_batch(call)
    check("a green run moves main to the whole pile", where == "move" and code == 0 and repo.ref("main") == c, out)

# GitHub numbers work the same way.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top, linear=False)
    repo.land("Fix the login page (#12)")
    repo.land("Fixes #14\n\nTidy the copy, see #12 too")
    code, out = repo.go("#12", "14")
    runs = dispatches(repo.calls())
    check("a repository whose issues live on GitHub names them by number",
          code == 0 and len(runs) == 1 and repo.inputs(runs[0]).get("issues") == "#12 #14", out)

# ---- What starts nothing -------------------------------------------------------------------
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Add the go script (ABC-285)")
    repo.land("Start the next milestone (ABC-310)")
    repo.land("Bump a version")
    code, out = repo.go("--milestone", "Batch on go", "ABC-285")
    check("a pile holding another issue's commits, or a commit of none, starts nothing", code != 0 and repo.calls() == [], out)

ITEM = "graph/save-the-call/write-the-summary.json"
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    item = {"chapter": "save-the-call", "title": "Write the summary", "issue": "ABC-285", "status": "ready",
            "check": "Given a saved call, When it ends, Then a summary shows."}
    repo.land("Set up the graph (ABC-285)", name=ITEM, text=json.dumps(item))
    repo.go("ABC-285")
    repo.run_batch(dispatches(repo.calls())[0])
    before = len(repo.calls())
    repo.land("Loosen the check (ABC-285)", name=ITEM, text=json.dumps(dict(item, check="Then anything shows.")))
    code, out = repo.go("ABC-285")
    check("a pile that edits a landed work-graph check starts nothing",
          code != 0 and len(dispatches(repo.calls()[before:])) == 0, out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    code, out = repo.go("ABC-285")
    check("with nothing on landing past main nothing starts", code != 0 and repo.calls() == [], out)
    repo.land("Add the go script (ABC-285)")
    code, out = repo.go("--check", "ABC-285")
    check("--check checks the pile and starts nothing", code == 0 and repo.calls() == [], out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top, opted_in=False)
    repo.land("Add the go script (ABC-285)")
    code, out = repo.go("ABC-285")
    check("a repository with no batch run starts nothing", code != 0 and repo.calls() == [], out)

# A repository set up before still holds the starter that runs on every push; GitHub would refuse a go to it.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top, starter=OLD_STARTER)
    repo.land("Add the go script (ABC-285)")
    code, out = repo.go("ABC-285")
    check("a go in a repository whose starter still runs on every push starts nothing", code != 0 and repo.calls() == [], out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top, gh_fails="HTTP 404: Not Found (https://api.github.com/repos/acme/shop/actions/workflows/masthead-batch.yml/dispatches)")
    repo.land("Add the go script (ABC-285)")
    code, out = repo.go("ABC-285")
    check("a go GitHub refuses fails", code != 0, out)

# A commit naming another team's issue stops the go until that issue is named too.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Add the go script (ABC-285)")
    repo.land("Fix the sign-in copy (ENG-5)")
    code, out = repo.go("ABC-285")
    check("a commit whose subject names another team's issue stops the go", code != 0 and repo.calls() == [], out)
    code, out = repo.go("ABC-285", "ENG-5")
    check("naming it too lets the go start", code == 0 and len(dispatches(repo.calls())) == 1, out)
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Add the go script (ABC-285)")
    repo.land("Tidy the sign-in copy\n\nFixes ENG-7")
    repo.land("Move the sign-in copy\n\nrefs ENG-8")
    code, out = repo.go("ABC-285")
    check("a Fixes line and a refs line naming another team's issues stop the go", code != 0 and repo.calls() == [], out)

# ---- A hotfix has its own pile that lands and goes straight to main ---------------------------
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Add the go script (ABC-285)")
    b = repo.land("Follow up on the go script (ABC-285)")
    bases = [repo.go("--hotfix", "--base")[1].splitlines()[0]]
    hot = repo.land_hotfix("Stop the sign-in page crashing (ABC-290)")
    bases += [repo.go("--hotfix", "--base")[1].splitlines()[0], repo.go("--base")[1].splitlines()[0]]

    code, out = repo.go("--hotfix", "ABC-290")
    runs = dispatches(repo.calls())
    call = runs[0] if runs else ["workflow", "run", "", "--ref", "hotfix"]
    check("a hotfix go starts one run, on hotfix, for the hotfix's head",
          code == 0 and len(runs) == 1 and call[2:5] == ["masthead-batch.yml", "--ref", "hotfix"]
          and repo.inputs(call).get("sha") == hot, (out, runs))
    where, code, out = repo.run_batch(call)
    check("a green hotfix run moves main to the hotfix alone",
          where == "move" and code == 0 and git(repo.remote, "rev-list", "{}..main".format(repo.base)).split() == [hot], out)
    bases.append(repo.go("--hotfix", "--base")[1].splitlines()[0])
    check("--base names origin/main with no hotfix waiting, origin/hotfix while one waits, origin/landing for a "
          "milestone worker, and origin/main once the hotfix is on main",
          bases == ["origin/main", "origin/hotfix", "origin/landing", "origin/main"], bases)

    # A later go brings main into the untouched pile with one merge, and main ends at that merge.
    code, out = repo.go("--check", "--milestone", "Batch on go", "ABC-285")
    check("--check after a hotfix pushes nothing and starts nothing",
          code == 0 and repo.ref("landing") == b and len(dispatches(repo.calls())) == 1, out)
    code, out = repo.go("--milestone", "Batch on go", "ABC-285")
    runs = dispatches(repo.calls())
    head = repo.ref("landing")
    check("the go makes one merge of the pile and the hotfix, and the run tests that merge",
          code == 0 and len(runs) == 2 and parents(repo, head) == [b, hot] and repo.inputs(runs[-1]).get("sha") == head,
          (out, parents(repo, head)))
    where, code, out = repo.run_batch(runs[-1])
    check("a green run moves main to that merge", where == "move" and code == 0 and repo.ref("main") == head, out)

# A hotfix that touches the same lines as the pile: the go stops, pushes nothing, starts nothing.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    b = repo.land("Change the greeting (ABC-285)", name="greeting.txt", text="hello from the milestone")
    repo.land_hotfix("Fix the greeting (ABC-290)", name="greeting.txt", text="hello from the hotfix")
    repo.go("--hotfix", "ABC-290")
    repo.run_batch(dispatches(repo.calls())[0])
    code, out = repo.go("ABC-285")
    check("a pile and a hotfix changing the same lines stop the go, with nothing pushed or started",
          code != 0 and repo.ref("landing") == b and len(dispatches(repo.calls())) == 1, out)

# Both sides changing one CI file leaves the merge's file unlike either side, and the push check refuses it.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    lint = "\n".join("line {}".format(n) for n in range(1, 21))
    repo.write(".github/workflows/lint.yml", lint + "\n")
    git(repo.work, "add", "-A")
    git(repo.work, "commit", "-q", "-m", "Add lint")
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main", "HEAD:refs/heads/landing")
    repo.base = repo.ref("main")
    before = repo.land("Tune lint (ABC-285)\n\nCI-change-OK: https://linear.app/x/issue/ABC-285/x#comment-2",
                       name=".github/workflows/lint.yml", text=lint.replace("line 20", "line twenty"))
    repo.land_hotfix("Fix lint (ABC-290)\n\nCI-change-OK: https://linear.app/x/issue/ABC-290/x#comment-1",
                     name=".github/workflows/lint.yml", text=lint.replace("line 1\n", "line one\n", 1))
    repo.go("--hotfix", "ABC-290")
    repo.run_batch(dispatches(repo.calls())[-1])
    code, out = repo.go("ABC-285")
    check("a merge whose CI file differs from both sides stops the go, with nothing pushed or started",
          code != 0 and repo.ref("landing") == before and len(dispatches(repo.calls())) == 1, out)

# The merge's push loses the race with a worker landing at the same moment: the go makes the merge again on
# the new pile, never forcing. A hook on the remote lands a commit just before the go's push is applied, once.
# git keeps a push's objects apart until its hooks pass and forbids a hook to move a ref, so the hook's own
# landing runs outside that, as another push would.
RACE_HOOK = """#!/bin/sh
[ -f "{marker}" ] && exit 0
touch "{marker}"
unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
old=$(git rev-parse refs/heads/landing)
new=$(git commit-tree "$old^{{tree}}" -p "$old" -m "{message}")
git update-ref refs/heads/landing "$new" "$old"
"""
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    b = repo.land("Add the go script (ABC-285)")
    hot = repo.land_hotfix("Stop the sign-in page crashing (ABC-290)")
    repo.go("--hotfix", "ABC-290")
    repo.run_batch(dispatches(repo.calls())[-1])
    hook = os.path.join(repo.remote, "hooks", "pre-receive")
    with open(hook, "w") as handle:
        handle.write(RACE_HOOK.format(marker=os.path.join(repo.top, "raced"), message="Follow up on the go script (ABC-285)"))
    os.chmod(hook, 0o755)
    code, out = repo.go("ABC-285")
    head = repo.ref("landing")
    racer = parents(repo, head)[0] if parents(repo, head) else ""
    check("a merge push that loses the race is made again on the new pile, and the go starts",
          code == 0 and len(dispatches(repo.calls())) == 2, out)
    check("the merge sits on the commit that won the race, and the run tests it",
          racer != b and parents(repo, racer) == [b] and parents(repo, head) == [racer, hot]
          and repo.inputs(dispatches(repo.calls())[-1]).get("sha") == head, (head, racer))


# ---- An earlier run of the same commit decides what the go does ---------------------------------
def job(name, conclusion):
    return {"name": name, "conclusion": conclusion}


def earlier_run(repo, head, jobs, run_id=4242, status="completed"):
    repo.answer({"run list": [{"databaseId": run_id, "headSha": head, "status": status,
                               "conclusion": "failure", "createdAt": "2026-11-19T21:00:00Z"},
                              {"databaseId": 1, "headSha": "f" * 40, "status": "in_progress",
                               "conclusion": "", "createdAt": "2026-11-19T22:00:00Z"}],
                 "run view {}".format(run_id): {"jobs": jobs}})


GREEN_GATE = [job("plan / plan", "success"), job("gate / tests", "success"), job("gate / publish", "skipped"),
              job("gate / gate", "success")]

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    head = repo.land("Add the go script (ABC-285)")
    earlier_run(repo, head, GREEN_GATE + [job("move / move", "failure")])
    code, out = repo.go("ABC-285")
    calls = repo.calls()
    check("a commit whose Gate passed, one Gate job skipped, and whose move failed runs only the move again",
          code == 0 and dispatches(calls) == [] and ["run", "rerun", "4242", "--failed"] in calls, (out, calls))

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    head = repo.land("Add the go script (ABC-285)")
    earlier_run(repo, head, [job("plan / plan", "success"), job("gate / tests", "cancelled"),
                             job("gate / gate", "success"), job("move / move", "failure")])
    repo.go("ABC-285")
    check("when a Gate job was cancelled the move is not run again",
          not any(c[:2] == ["run", "rerun"] for c in repo.calls()), repo.calls())

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    head = repo.land("Add the go script (ABC-285)")
    earlier_run(repo, head, [job("plan / plan", "success"), job("gate / tests", "failure"), job("move", "skipped")])
    code, out = repo.go("ABC-285")
    check("a commit a run already tested red starts nothing", code != 0 and dispatches(repo.calls()) == [], out)

def gate_gets(repo):
    """The inputs the starter setup wrote hands the Gate job (its `with:` keys)."""
    lines = read(os.path.join(repo.work, STARTER)).splitlines()
    start = lines.index("  gate:")
    names, under = set(), False
    for line in lines[start + 1:]:
        if line.strip() and not line.startswith("    "):
            break
        if line.startswith("    ") and not line.startswith("     "):
            under = line.strip() == "with:"
        elif under and line.strip() and not line.strip().startswith("#"):
            names.add(line.strip().split(":", 1)[0])
    return names


# A go after a red run names the red run's commit and the jobs that failed in it, and the starter hands both
# to a Gate that takes them, so it reruns only those and what the fix touched (MAST-113).
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top, gate=RERUN_GATE)
    red = repo.land("Add the go script (ABC-285)")
    repo.answer({"run list": [{"databaseId": 4242, "headSha": red, "status": "completed", "conclusion": "failure",
                               "createdAt": "2026-11-19T21:00:00Z"}],
                 "run view 4242": {"jobs": [job("plan / plan", "success"), job("gate / tests", "failure"),
                                            job("gate / tests (macos)", "cancelled"), job("gate / lint", "success"),
                                            job("move", "skipped")]}})
    repo.land("Fix the go script (ABC-285)")
    code, out = repo.go("ABC-285")
    runs = dispatches(repo.calls())
    sent = repo.inputs(runs[-1]) if runs else {}
    with tempfile.TemporaryDirectory() as other:
        plain = Repo(other)
        check("a go after a red run sends the red commit and its failed or cancelled jobs, and the Gate gets both "
              "only when it takes them",
              code == 0 and len(runs) == 1 and sent.get("since") == red
              and json.loads(sent.get("rerun") or "null") == ["gate / tests", "gate / tests (macos)"]
              and gate_gets(repo) == {"since", "rerun"} and gate_gets(plain) == set(),
              (out, repo.calls(), gate_gets(repo), gate_gets(plain)))

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    head = repo.land("Add the go script (ABC-285)")
    earlier_run(repo, head, GREEN_GATE, status="in_progress")
    code, out = repo.go("ABC-285")
    check("a go while a run of the same commit is running starts nothing", code != 0 and dispatches(repo.calls()) == [], out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Add the go script (ABC-285)")
    repo.answer({"run list": {"fail": "HTTP 502"}})
    code, out = repo.go("ABC-285")
    check("a go whose run list fails starts nothing", code != 0 and dispatches(repo.calls()) == [], out)

# A second go seconds after the first, before GitHub lists the run the first one started, starts nothing.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Add the go script (ABC-285)")
    repo.go("ABC-285")
    code, out = repo.go("ABC-285")
    check("a second go moments later starts nothing", code != 0 and len(dispatches(repo.calls())) == 1, out)
    repo.land("Follow up on the go script (ABC-285)")
    code, out = repo.go("ABC-285")
    check("a go for a newer commit starts", code == 0 and len(dispatches(repo.calls())) == 2, out)

# ---- A merge that only joins work already on the pile is passed over -----------------------------
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Build the first part (ABC-1)")
    repo.land("Build the second part (ABC-2)")
    own, merge = repo.join("Build the third part (ABC-3)")
    code, out = repo.go("ABC-1", "ABC-2", "ABC-3")
    runs = dispatches(repo.calls())
    check("the go starts one run on a merge that joins only work on the pile", code == 0 and len(runs) == 1
          and repo.inputs(runs[0]).get("sha") == merge and repo.inputs(runs[0]).get("issues") == "ABC-1 ABC-2 ABC-3", out)

with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.land("Build the first part (ABC-1)")
    repo.land("Build the second part (ABC-2)")
    repo.join("Build the third part (ABC-3)", edit="slipped-in.txt")
    code, out = repo.go("ABC-1", "ABC-2", "ABC-3")
    check("a merge edited by hand that names no issue starts nothing", code != 0 and repo.calls() == [], out)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
