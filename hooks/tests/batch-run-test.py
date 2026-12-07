#!/usr/bin/env python3
"""Linear issue INFRA-270: one Gate run per batch on `landing`, and main moves only when it is green.

The batch run is two workflows in this repository, called by a starter file in
each repository (skills/setup/batch-starter.yml). The tests run the exact
shell each workflow step runs, read out of the workflow file, against
throwaway git repositories, so what is tested is what GitHub runs.

Scenario 1: the starter keeps one batch at a time and lets a newer push replace
the waiting one; the next run moves main once, over every commit landed meanwhile.
Scenario 2: a green Gate moves main to exactly the batch's last commit.
Scenario 3: a red Gate (or a cancelled or skipped one) leaves main where it was.
Scenario 4: the batch run runs the Gate stored in .claude/gate.json and never
works it out; with none stored it does not start and says so.

INFRA-285: the starter starts on a go only, never on a push or a schedule, and
the plan stops a run that no go started or whose landing moved after the go.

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

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
PLAN = os.path.join(PLUGIN, ".github", "workflows", "batch-plan.yml")
MOVE = os.path.join(PLUGIN, ".github", "workflows", "batch-move.yml")
STARTER = os.path.join(PLUGIN, "skills", "setup", "batch-starter.yml")
GATE = ".github/workflows/gate.yml"

# The plan step reads .claude/gate.json with jq, as GitHub's runners have it.
# Without it this suite cannot run that step: skip, as run-tests.sh expects (arch-2).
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
    proc = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
                          cwd=cwd, env=full, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr, read(summary), read(output)


class Repo:
    """A bare origin with main and landing, in git's SHA-1 or SHA-256 format, served to the
    workflows' own fetch steps the way GitHub serves it (MAST-79)."""

    def __init__(self, top, fmt="sha1"):
        self.top = top
        self.origin = os.path.join(top, "origin.git")
        self.work = os.path.join(top, "work")
        self.job = os.path.join(top, "job", "checkout")
        git(top, "init", "-q", "--bare", "-b", "main", "--object-format=" + fmt, self.origin)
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


# ---- Scenario 2: green moves main to the batch's last commit ----------------
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    b, c = repo.land("b.txt", "c.txt")
    code, out, summary, _ = repo.move(c)
    check("S2 a green batch's move exits 0", code == 0, out)
    check("S2 main points at the batch's last commit", repo.main() == c, "main is " + repo.main())
    check("S2 the summary names every commit the batch carried",
          "Land b.txt" in summary and "Land c.txt" in summary, summary)
    code, out, summary, _ = repo.move(c)
    check("S2 a second move of the same batch is a no-op", code == 0 and repo.main() == c, out)

# ---- Scenario 3: red leaves main where it was ---------------------------------
for result in ("failure", "cancelled", "skipped", ""):
    with tempfile.TemporaryDirectory() as top:
        repo = Repo(top)
        (c,) = repo.land("c.txt")
        code, out, _, _ = repo.move(c, gate_result=result)
        check("S3 a Gate that ended '{}' fails the move".format(result), code != 0, out)
        check("S3 main has not moved after a Gate that ended '{}'".format(result), repo.main() == repo.base,
              "main is " + repo.main())
        check("S3 the move says why main stayed ('{}')".format(result),
              "so main does not move" in out, out)

# The starter never runs the move after a red Gate: `move` needs `gate`, with no
# condition that would run it anyway, and passes the Gate's own result.
starter = read(STARTER)
move_job = starter.split("\n  move:\n", 1)[-1]
check("S3 the starter's move job waits on the Gate job",
      re.search(r"^    needs: \[plan, gate\]$", move_job, re.M) is not None, move_job)
# INFRA-287: the move also runs after a Gate the plan skipped for documents, so its condition names
# exactly the two ends it accepts, and none that runs it after a red Gate.
MOVE_IF = ("    if: ${{ !cancelled() && needs.plan.result == 'success' && (needs.gate.result == 'success' || "
           "(needs.gate.result == 'skipped' && needs.plan.outputs.test == 'false')) }}")
check("S3 the starter's move job runs only after a Gate that passed or one the plan skipped for documents",
      re.findall(r"^    if:.*$", move_job, re.M) == [MOVE_IF] and "always()" not in starter, move_job)
check("INFRA-287 S4 the starter's Gate job is skipped only when the plan says false, so it runs by default",
      "  gate:\n    needs: plan\n    # No Gate run when the batch changes only documents since main, or nothing (the "
      "plan says so).\n    if: needs.plan.outputs.test != 'false'\n" in starter, starter)
check("INFRA-287 the starter hands the plan's proof to the move", "      proof: ${{ needs.plan.outputs.proof }}\n" in move_job,
      move_job)
check("S3 the starter passes the Gate job's own result to the move",
      "gate-result: ${{ needs.gate.result }}" in move_job, move_job)

# Main does not move when the batch is no longer on landing, or main holds a commit the batch does not.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    (c,) = repo.land("c.txt")
    git(repo.work, "switch", "-q", "-c", "side", repo.base)
    stray = commit(repo.work, "stray.txt")
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/side")
    code, out, _, _ = repo.move(stray)
    check("S3 a commit not on landing is refused", code != 0 and repo.main() == repo.base, out)
    git(repo.work, "push", "-q", "origin", stray + ":refs/heads/main")
    code, out, _, _ = repo.move(c)
    check("S3 main holding a commit the batch lacks is refused, and main is left alone",
          code != 0 and repo.main() == stray and "would drop work" in out, out)
    code, out, _, _ = repo.move(c, ref="refs/heads/side")
    check("S3 a run off a branch other than landing never moves main", code != 0 and repo.main() == stray, out)
    code, out, _, _ = repo.move("main")
    check("S3 a sha that is not a full commit id is refused", code != 0 and repo.main() == stray, out)

# INFRA-286: a hotfix's own pile, on the branch hotfix, moves main from there, and only with a commit on hotfix.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    (pile,) = repo.land("pile.txt")
    git(repo.work, "switch", "-q", "-c", "hot", repo.base)
    hot = commit(repo.work, "hot.txt")
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/hotfix")
    code, out, _, _ = repo.move(pile, ref="refs/heads/hotfix")
    check("INFRA-286 a run on hotfix refuses a commit that is not on hotfix", code != 0 and repo.main() == repo.base
          and "no longer on hotfix" in out, out)
    code, out, _, _ = repo.move(hot, ref="refs/heads/hotfix")
    check("INFRA-286 a green run on hotfix moves main to the hotfix alone",
          code == 0 and repo.main() == hot and git(repo.origin, "rev-list", repo.base + "..main").split() == [hot], out)
    check("INFRA-286 the milestone pile on landing is left where it was",
          git(repo.origin, "rev-parse", "refs/heads/landing") == pile)

# ---- Scenario 1: one run per batch, carrying everything landed meanwhile ------
on_block = re.search(r"^on:\n((?:  .*\n|\n)*?)(?=^\S)", starter, re.M)
on_block = on_block.group(1) if on_block else ""
check("INFRA-285 S1/S4 the starter starts on a go (workflow_dispatch) and on nothing else: no push, no schedule",
      re.findall(r"^  (\w+):", on_block, re.M) == ["workflow_dispatch"], on_block)
check("INFRA-285 S1 nothing in the starter starts it on a push to landing",
      "push:" not in starter and "schedule:" not in starter and "branches:" not in starter, starter)
check("INFRA-285 the go names its pile, its issues and landing's commit, and the starter hands them to the plan",
      all(re.search(r"^      {}:\n        description: .+\n        required: true\n        type: string\n".format(k),
                    on_block, re.M) for k in ("pile", "issues", "sha"))
      and all("{0}: ${{{{ inputs.{0} }}}}".format(k) in starter for k in ("sha", "pile", "issues")), starter)
check("S1 the starter keeps one batch at a time on each pile, in one group per branch (INFRA-286)",
      re.search(r"^concurrency:\n  group: masthead-batch-\$\{\{ github.ref_name \}\}\n  cancel-in-progress: false\n",
                starter, re.M) is not None, starter)
check("S1 the starter runs the Gate once per run, after the plan",
      starter.count("uses: ./__GATE__") == 1 and re.search(r"^  gate:\n    needs: plan\n", starter, re.M) is not None,
      starter)
check("S1 main moves to the commit the plan names, the one the run started on",
      "sha: ${{ needs.plan.outputs.sha }}" in starter and 'echo "sha=$GITHUB_SHA"' in step_script(PLAN, "plan"))
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    (b,) = repo.land("b.txt")
    repo.move(b)
    # While the batch at b ran, three commits landed; the run that waited tests the newest.
    c, d, e = repo.land("c.txt", "d.txt", "e.txt")
    code, out, summary, _ = repo.move(e)
    check("S1 the next run moves main once, to the newest commit", code == 0 and repo.main() == e, out)
    check("S1 that one move carries every commit landed meanwhile, together",
          all("Land {}.txt".format(n) in summary for n in "cde") and "Land b.txt" not in summary, summary)

# ---- Scenario 4: the stored Gate, or no start ----------------------------------
PLAN_SCRIPT = step_script(PLAN, "plan")
SHA = "a" * 40


STARTER_FILE = ".github/workflows/masthead-batch.yml"


def plan(stored, ref="refs/heads/landing", link=False, runs=None, event="workflow_dispatch", go_sha=SHA):
    """Run the plan step in a checkout holding `stored` as gate.json and the starter
    as setup writes it, its Gate job running `runs` (the stored Gate by default)."""
    runs = GATE if runs is None else runs
    with tempfile.TemporaryDirectory() as top:
        checkout = os.path.join(top, "checkout")
        os.makedirs(os.path.join(checkout, ".claude"))
        path = os.path.join(checkout, ".claude", "gate.json")
        if stored is not None:
            target = os.path.join(top, "elsewhere.json") if link else path
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(stored if isinstance(stored, str) else json.dumps(stored))
            if link:
                os.symlink(target, path)
        # Workflows that would make a guess find something, to show none is looked at.
        os.makedirs(os.path.join(checkout, ".github", "workflows"))
        with open(os.path.join(checkout, ".github", "workflows", "gate.yml"), "w") as handle:
            handle.write("name: Gate\non: [pull_request, workflow_call]\n")
        with open(os.path.join(checkout, STARTER_FILE), "w", encoding="utf-8") as handle:
            handle.write(starter.replace("uses: ./__GATE__", "uses: ./" + runs))
        return run_script(PLAN_SCRIPT, checkout, {
            "GITHUB_REF": ref, "GITHUB_SHA": SHA, "GITHUB_EVENT_NAME": event, "GO_SHA": go_sha,
            "GO_PILE": "milestone Batch on go", "GO_ISSUES": "INFRA-285 INFRA-286",
            "GITHUB_REPOSITORY": "acme/shop", "STARTER_REF": "acme/shop/" + STARTER_FILE + "@" + ref})


code, out, summary, output = plan({"workflow": GATE, "starts": ["workflow_call", "workflow_dispatch"]})
check("S4 a stored Gate the starter runs lets the batch start", code == 0, out)
check("S4 the plan names the batch's commit for the Gate and the move", output.strip() == "sha=" + SHA, output)
check("S4 the plan says which stored Gate runs", GATE in summary and "as stored in .claude/gate.json" in summary, summary)
check("INFRA-285 S2 the plan says which go the batch is for, and its issues",
      "milestone Batch on go" in summary and "INFRA-285 INFRA-286" in summary, summary)

STORED = {"workflow": GATE, "starts": ["workflow_call", "workflow_dispatch"]}
code, out, summary, output = plan(STORED, event="push")
check("INFRA-285 S1 a run an older starter starts on a push to landing stops at the plan, and the Gate never runs",
      code != 0 and output.strip() == "" and "starts only when the person says go" in out
      and "run /masthead:setup to write it again" in out, out)
for event in ("schedule", "pull_request", "merge_group", ""):
    code, out, _, output = plan(STORED, event=event)
    check("INFRA-285 S4 a run started by '{}' and not a go stops at the plan".format(event or "no event"),
          code != 0 and output.strip() == "", out)
code, out, _, output = plan(STORED, go_sha="")
check("INFRA-285 a go that names no commit does not start", code != 0 and output.strip() == "" and "names no commit" in out, out)
code, out, summary, output = plan(STORED, go_sha="b" * 40)
check("INFRA-285 S2/S3 landing that moved after the go checked the pile stops the run, so the Gate tests only the "
      "checked pile", code != 0 and output.strip() == "" and "The landing branch moved after the go" in out
      and "b" * 40 in out and SHA in out, out)

NONE = "No Gate is stored in .claude/gate.json, so the batch run does not start and main does not move."
code, out, summary, output = plan(None)
check("S4 with no Gate stored the batch run does not start", code != 0 and output.strip() == "", out)
check("S4 with no Gate stored it says so", NONE in out and NONE in summary, out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]}, link=True)
check("S4 a gate.json that is a link is not a stored Gate", code != 0 and NONE in out and output.strip() == "", out)

for label, stored in (("no workflow named", {"starts": ["workflow_call"]}),
                      ("a workflow that is not text", {"workflow": 7, "starts": ["workflow_call"]}),
                      ("not JSON", "{not json"),
                      ("an empty file", "")):
    code, out, _, output = plan(stored)
    check("S4 gate.json with {} does not start the batch".format(label),
          code != 0 and output.strip() == "" and "does not start" in out, out)

code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_dispatch"]})
check("S4 a stored Gate that workflow_call cannot start stops the batch and says so",
      code != 0 and output.strip() == "" and "cannot be started with workflow_call" in out, out)
code, out, _, output = plan({"workflow": ".github/workflows/checks.yml", "starts": ["workflow_call"]})
check("S4 a starter that runs a Gate other than the stored one does not start",
      code != 0 and output.strip() == "" and "runs only the stored Gate" in out, out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]}, runs=".github/workflows/checks.yml")
check("S4 a starter whose Gate job runs another workflow than the stored one does not start (V-S4-J2)",
      code != 0 and output.strip() == "" and "runs only the stored Gate" in out, out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]},
                            runs=GATE + "\n  extra:\n    uses: ./.github/workflows/checks.yml")
check("S4 a starter that runs a second workflow of its own beside the stored Gate does not start (V-S4-J2)",
      code != 0 and output.strip() == "" and "runs only the stored Gate" in out, out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]}, ref="refs/heads/feature")
check("S4 a batch run off landing does not start", code != 0 and output.strip() == "", out)
check("INFRA-286 a run off both piles says it tests only landing and hotfix",
      "only the landing and hotfix branches" in out, out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]}, ref="refs/heads/hotfix")
check("INFRA-286 a hotfix's own run on hotfix passes the plan, and the Gate tests its commit",
      code == 0 and output.strip() == "sha=" + SHA, out)
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]}, ref="refs/heads/hotfix", go_sha="b" * 40)
check("INFRA-286 a hotfix pile that moved after its go stops the run",
      code != 0 and output.strip() == "" and "The hotfix branch moved after the go" in out, out)

# s1-C1: a starter written before INFRA-285 still starts on every push and calls the plan at @main.
# The plan job must fail there, not be skipped: GitHub documents that a job whose need failed is
# skipped, but not what a caller sees when every job of a called workflow was skipped, and a
# "success" there would run the whole Gate on every push. So the plan job carries no `if:` and its
# step stops any run a go did not start (checked above with a push event).
plan_job = read(PLAN).split("\njobs:\n  plan:\n", 1)[-1]
check("s1-C1 the plan job has no condition of its own, so an older starter's push run fails at the plan",
      re.match(r"    if:", plan_job) is None and not re.search(r"^    if:", plan_job.split("\n    steps:\n", 1)[0], re.M),
      plan_job[:300])
code, out, _, output = plan({"workflow": GATE, "starts": ["workflow_call"]}, event="push")
check("s1-C1 that failure comes before any sha is handed on, so the Gate (needs: plan) and the move are skipped",
      code != 0 and output.strip() == "", out)
check("s1-C1 the older starter's Gate and move both need the plan",
      re.search(r"^  gate:\n    needs: plan\n", starter, re.M) and re.search(r"^    needs: \[plan, gate\]$", starter, re.M))

# ---- The starter calls this repository's workflows as they are written -------
plan_text, move_text = read(PLAN), read(MOVE)
check("the starter calls batch-plan.yml and batch-move.yml in kyroco/masthead",
      "uses: kyroco/masthead/.github/workflows/batch-plan.yml@" in starter
      and "uses: kyroco/masthead/.github/workflows/batch-move.yml@" in starter)
check("batch-plan.yml can be called with the go's three inputs, none required, so an older starter reaches the plan "
      "and is told why it stops",
      "workflow_call:" in plan_text
      and all(re.search(r"^      {}:\n        description: .+\n        required: false\n".format(k), plan_text, re.M)
              for k in ("sha", "pile", "issues"))
      and re.search(r"^  plan:\n    uses: [^\n]+\n    with:\n(      \w+: [^\n]+\n){3}  gate:\n", starter, re.M) is not None)
check("batch-move.yml can be called, with the inputs and secrets the starter passes",
      all(re.search(r"^      {}:\n".format(re.escape(k)), move_text, re.M)
          for k in ("sha", "gate-result", "BATCH_APP_ID", "BATCH_APP_PRIVATE_KEY")))
for path in (PLAN, MOVE):
    for step_id in {PLAN: ["plan"], MOVE: ["move"]}[path]:
        check("{} step {} puts no expression inside its shell".format(os.path.basename(path), step_id),
              "${{" not in step_script(path, step_id))

# ---- arch-1: the starter grants the Gate the token permissions it asks for -----
# A called workflow may ask for no more than its caller job grants, or GitHub
# refuses the whole run before any job starts. Setup fills the Gate job's grant
# from the stored Gate's own permissions (gate.py starter).
GATE_PY = os.path.join(PLUGIN, "skills", "setup", "gate.py")


def gate_cli(top, *args):
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    return subprocess.run([sys.executable, GATE_PY, *args, "--root", top], capture_output=True, text=True, env=env)

KYROCO_LIKE = """name: Gate
on:
  pull_request:
  workflow_call:
permissions:
  contents: read
jobs:
  changes:
    runs-on: ubuntu-latest
    permissions:
      actions: read
      contents: read
      pull-requests: read
    steps: []
  tests:
    runs-on: ubuntu-latest
    steps: []
  drop-build:
    runs-on: ubuntu-latest
    permissions:
      actions: write
      contents: read
    steps: []
"""
CLOUD = """name: Gate
on: [workflow_call]
jobs:
  deploy-check:
    runs-on: ubuntu-latest
    permissions: { id-token: write, checks: write }
    steps: []
  lint:
    runs-on: ubuntu-latest
    steps: []
"""
WRITE_ALL = "name: Gate\non: [workflow_call]\npermissions: write-all\njobs:\n  a:\n    runs-on: x\n    steps: []\n"


def rendered(gate_text, others=None):
    with tempfile.TemporaryDirectory() as top:
        os.makedirs(os.path.join(top, ".github", "workflows"))
        for rel, body in dict(others or {}, **{GATE: gate_text}).items():
            with open(os.path.join(top, rel), "w", encoding="utf-8") as handle:
                handle.write(body)
        os.makedirs(os.path.join(top, ".claude"))
        with open(os.path.join(top, ".claude", "gate.json"), "w", encoding="utf-8") as handle:
            json.dump({"workflow": GATE, "starts": ["workflow_call"]}, handle)
        run = gate_cli(top, "starter")
        return run.stdout if run.returncode == 0 else "error: " + run.stderr


def gate_job(text):
    return text.split("\n  gate:\n", 1)[-1].split("\n  move:\n", 1)[0]


text = rendered(KYROCO_LIKE)
check("arch-1 the rendered starter runs the stored Gate", "    uses: ./" + GATE + "\n" in gate_job(text), text)
check("arch-1 the Gate job grants every permission a Gate job asks for, the strongest level of each",
      "    permissions: { actions: write, contents: read, pull-requests: read }\n" in gate_job(text), text)
check("arch-1 the rendered starter keeps no placeholder", "__" not in text, text)
text = rendered(CLOUD)
check("arch-1 a Gate job asking for id-token and checks write gets them, and a job that asks for nothing keeps contents read",
      "    permissions: { checks: write, contents: read, id-token: write, packages: read }\n" in gate_job(text), text)
check("arch-1 a Gate asking for write-all is granted write-all",
      "    permissions: write-all\n" in gate_job(rendered(WRITE_ALL)), rendered(WRITE_ALL))
# A Gate job that hands its checks to a workflow of the same repository and names
# no permissions passes the grant down; that workflow's jobs ask of it too (arch-1, round 1).
HANDS_OFF = """name: Gate
on: [pull_request, workflow_call]
jobs:
  checks:
    uses: ./.github/workflows/checks.yml
  lint:
    runs-on: ubuntu-latest
    steps: []
"""
CHECKS = """name: Checks
on:
  workflow_call:
jobs:
  cloud:
    runs-on: ubuntu-latest
    permissions:
      id-token: write
      contents: read
    steps: []
  report:
    uses: "./.github/workflows/report.yml"  # one level further down
"""
REPORT = "on: workflow_call\njobs:\n  publish:\n    runs-on: x\n    permissions: { checks: write }\n    steps: []\n"
LOOP = "on: workflow_call\njobs:\n  again:\n    uses: ./.github/workflows/loop.yml\n"
text = rendered(HANDS_OFF, {".github/workflows/checks.yml": CHECKS, ".github/workflows/report.yml": REPORT})
check("arch-1 a Gate job that runs a local workflow is granted what that workflow's jobs ask, at every level",
      "    permissions: { checks: write, contents: read, id-token: write, packages: read }\n" in gate_job(text), text)
NAMED = HANDS_OFF.replace("    uses: ./.github/workflows/checks.yml",
                          "    permissions: { contents: read }\n    uses: ./.github/workflows/checks.yml")
text = rendered(NAMED, {".github/workflows/checks.yml": CHECKS, ".github/workflows/report.yml": REPORT})
check("arch-1 a calling job that names its permissions caps what it passes down, so only that is granted",
      "    permissions: { contents: read, packages: read }\n" in gate_job(text), text)
text = rendered(HANDS_OFF.replace("checks.yml", "loop.yml"), {".github/workflows/loop.yml": LOOP})
check("arch-1 a local workflow that calls itself still gives a starter", "    permissions: { contents: read, packages: read }\n"
      in gate_job(text), text)
with tempfile.TemporaryDirectory() as top:
    run = gate_cli(top, "starter")
    check("arch-1 with no Gate stored there is no starter to write, and setup is told why",
          run.returncode == 1 and run.stdout == "" and "No Gate is stored" in run.stderr, run.stdout + run.stderr)

# ---- INFRA-287: the move after a Gate the plan skipped for documents ------------
DOC_GATE = json.dumps({"workflow": GATE, "starts": ["workflow_call"], "documents": ["docs/*", "README.md"]})
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.put(".claude/gate.json", DOC_GATE)
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main")
    start = repo.main()
    repo.put("docs/how.md", "how\n")
    head = repo.put("README.md", "read me\n")
    code, out, summary, _ = repo.move(head, gate_result="skipped", proof="documents")
    check("INFRA-287 S2 a pile of only documents moves main with the Gate skipped",
          code == 0 and repo.main() == head and "No Gate run was needed" in summary, out)
    code_head = repo.put("lib/app.py", "code\n")
    code, out, _, _ = repo.move(code_head, gate_result="skipped", proof="documents")
    check("INFRA-287 S4 the move checks again: a skipped Gate on a pile with code never moves main",
          code != 0 and repo.main() == head and "changes more than documents" in out, out)
    code, out, _, _ = repo.move(code_head, gate_result="failure", proof="documents")
    check("INFRA-287 S4 a red Gate never moves main, whatever the proof says", code != 0 and repo.main() == head, out)
    code, out, _, _ = repo.move(code_head, gate_result="skipped", proof="")
    check("INFRA-287 a skipped Gate with no proof never moves main", code != 0 and repo.main() == head, out)
    code, out, _, _ = repo.move(code_head, gate_result="skipped", proof="gate")
    check("INFRA-287 a skipped Gate with the proof gate never moves main", code != 0 and repo.main() == head, out)
    ci = repo.put(".github/workflows/other.yml", "on: push\n")
    code, out, _, _ = repo.move(ci, gate_result="skipped", proof="documents")
    check("INFRA-287 S4 a change to the checks is never a document", code != 0 and repo.main() == head, out)

# Main's own list decides, not the pile's.
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.put(".claude/gate.json", DOC_GATE)
    git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main")
    repo.put(".claude/gate.json", json.dumps({"workflow": GATE, "starts": ["workflow_call"], "documents": ["lib/*"]}))
    head = repo.put("lib/app.py", "code\n")
    code, out, _, _ = repo.move(head, gate_result="skipped", proof="documents")
    check("INFRA-287 S4 a pile that calls its own code a document still never moves main without a Gate",
          code != 0 and repo.main() != head, out)

# Both workflows hold the same matcher, and it reads a pattern as setup's Python does.
blocks = []
for path in (PLAN, MOVE):
    text = read(path)
    m = re.search(r"\n( *# documents-only: begin\..*?# documents-only: end\.\n)", text, re.S)
    blocks.append(m.group(1) if m else None)
check("INFRA-287 batch-plan.yml and batch-move.yml hold the same document matcher, line for line",
      blocks[0] is not None and blocks[0] == blocks[1], blocks)
sys.path.insert(0, os.path.join(PLUGIN, "hooks"))
import project_fact  # noqa: E402
check("INFRA-287 the workflows test a pattern with the same rule as setup",
      blocks[0] is not None and project_fact.DOCUMENT_PATTERN in blocks[0], project_fact.DOCUMENT_PATTERN)
PATTERNS = ["docs/*", "README.md", "*.md", "guide/??.txt", "a+b@c-d_e.txt"]
PATHS = ["docs/a.md", "docs/deep/b.png", "docsx/a.md", "README.md", "readme.md", "x/README.md", "lib/a.py",
         "lib/notes.md", "guide/ab.txt", "guide/abc.txt", "guide/a/.txt", "a+b@c-d_e.txt", ".github/x.md",
         ".claude/gate.json", "with space.md", "new\nline.md"]
with tempfile.TemporaryDirectory() as top:
    repo = Repo(top)
    repo.put(".claude/gate.json", json.dumps({"workflow": GATE, "starts": ["workflow_call"], "documents": PATTERNS}))
    base = git(repo.work, "rev-parse", "HEAD")
    script = blocks[0] + 'documents_only "$BASE" "$HEAD_SHA"\n'
    agree = []
    for path in PATHS:
        git(repo.work, "switch", "-q", "--detach", base)
        full = os.path.join(repo.work, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as handle:
            handle.write("x\n")
        git(repo.work, "add", "-A")
        git(repo.work, "commit", "-q", "-m", "one path")
        head = git(repo.work, "rev-parse", "HEAD")
        code, out, _, _ = run_script(script, repo.work, {"BASE": base, "HEAD_SHA": head})
        expect = project_fact.is_document(path, PATTERNS)
        agree.append((path, code == 0, expect))
        git(repo.work, "reset", "-q", "--hard", base)
    check("INFRA-287 the shell matcher and setup's Python agree on every path",
          all(shell == py for _, shell, py in agree), [a for a in agree if a[1] != a[2]])
    check("INFRA-287 the cases cover both answers", {py for _, _, py in agree} == {True, False}, agree)

# Bad lists are never read as documents, in the shell and in Python alike.
for label, documents in (("a pattern with a bracket", ["docs/[a]*"]), ("a pattern of only wildcards", ["*"]),
                         ("a pattern from the root", ["/docs/*"]), ("a pattern that is not text", [7]),
                         ("a list that is not a list", "docs/*"), ("an empty list", [])):
    with tempfile.TemporaryDirectory() as top:
        repo = Repo(top)
        base = repo.put(".claude/gate.json", json.dumps({"workflow": GATE, "starts": ["workflow_call"],
                                                         "documents": documents}))
        head = repo.put("docs/a.md", "x\n")
        code, out, _, _ = run_script(blocks[0] + 'documents_only "$BASE" "$HEAD_SHA"\n', repo.work,
                                     {"BASE": base, "HEAD_SHA": head})
        stored = project_fact.document_patterns(json.dumps({"documents": documents}))
        check("INFRA-287 {} makes nothing a document, in the shell and in Python".format(label),
              code != 0 and not stored, (out, stored))

# ---- MAST-79: the batch run's own fetch steps, in both of git's formats ------
# On SHA-256, scenarios 1 and 3: the plan fetches, passes, runs the Gate, and the move moves main; a pile
# of documents only skips the Gate and main still moves. On SHA-1, scenario 2: the same plan, proof and move.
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


for fmt, length in (("sha256", 64), ("sha1", 40)):
    with tempfile.TemporaryDirectory() as top:
        repo = Repo(top, fmt=fmt)
        repo.put(STARTER_FILE, starter.replace("uses: ./__GATE__", "uses: ./" + GATE))
        repo.put(GATE, "name: Gate\non: [workflow_call]\n")
        repo.put(".claude/gate.json", DOC_GATE)
        git(repo.work, "push", "-q", "origin", "HEAD:refs/heads/main")
        head = repo.put("lib/app.py", "code\n")
        check("MAST-79 the test repository is in git's {} format".format(fmt), len(head) == length, head)
        code, out, outputs = plan_on(repo, head)
        check("MAST-79 on {} the plan fetches the batch, passes, and runs the Gate on its commit".format(fmt),
              code == 0 and "sha=" + head in outputs and "test=true" in outputs and "proof=gate" in outputs,
              out + outputs)
        code, out, _, _ = repo.move(head)
        check("MAST-79 on {} a green Gate moves main to the batch's commit".format(fmt),
              code == 0 and repo.main() == head, out)
        doc = repo.put("docs/how.md", "how\n")
        code, out, outputs = plan_on(repo, doc)
        check("MAST-79 on {} a pile of documents only skips the Gate".format(fmt),
              code == 0 and "test=false" in outputs and "proof=documents" in outputs, out + outputs)
        code, out, _, _ = repo.move(doc, gate_result="skipped", proof="documents")
        check("MAST-79 on {} main still moves after the skipped Gate".format(fmt), code == 0 and repo.main() == doc, out)
        configs = [read(os.path.join(job, ".git", "config"))
                   for job in (repo.job, os.path.join(top, "plan-job", "checkout"))]
        check("MAST-79 on {} the token is never written into either job's git config".format(fmt),
              not any("AUTHORIZATION" in c or "extraheader" in c for c in configs), configs)

# ---- arch-2: without jq the suite skips, as run-tests.sh expects --------------
if not os.environ.get("BATCH_RUN_NO_JQ_CHILD"):
    with tempfile.TemporaryDirectory() as empty:
        child = subprocess.run([sys.executable, os.path.abspath(__file__)], capture_output=True, text=True,
                               env={"PATH": empty, "BATCH_RUN_NO_JQ_CHILD": "1", "HOME": empty})
        last = (child.stdout + child.stderr).strip().splitlines()[-1:] or [""]
        check("arch-2 with no jq on the path the suite exits 77 and says why",
              child.returncode == 77 and "jq" in last[0], child.stdout + child.stderr)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
