#!/usr/bin/env python3
"""Setup puts the batch run into a repository and locks main to it.

skills/setup/batch.py writes the starter file, makes the landing branch and the
masthead-batch environment, and locks main with a ruleset whose only bypass is
the batch App. Its GitHub calls go through `gh api`, which these tests replace
with hooks/tests/fake_gh.py, a stand-in keeping a pretend repository on GitHub.
That GitHub really refuses a push and runs the starter is proven on a scratch
repository, not here.

Run from anywhere: python3 hooks/tests/batch-setup-test.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
BATCH = os.path.join(PLUGIN, "skills", "setup", "batch.py")
GATE_PY = os.path.join(PLUGIN, "skills", "setup", "gate.py")
GATE = ".github/workflows/gate.yml"
STARTER_PATH = ".github/workflows/masthead-batch.yml"
REPO = "acme/site"
MAIN_SHA = "a" * 40
RULESET = "Masthead batch: only the batch run moves main"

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


class GitHub:
    """A temp folder with a fake `gh` first on PATH and the pretend repository it keeps."""

    def __init__(self, top, **state):
        self.dir = os.path.join(top, "gh")
        os.makedirs(self.dir)
        self.state_path = os.path.join(self.dir, "state.json")
        base = {"repo": REPO, "refs": {"main": MAIN_SHA}, "environments": {}, "rulesets": [],
                "repo_secrets": [], "org_secrets": []}
        base.update(state)
        self.save(base)
        shim = os.path.join(self.dir, "gh")
        with open(shim, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\nexec '{}' '{}' \"$@\"\n".format(sys.executable, os.path.join(HERE, "fake_gh.py")))
        os.chmod(shim, os.stat(shim).st_mode | stat.S_IEXEC)

    def save(self, state):
        with open(self.state_path, "w", encoding="utf-8") as handle:
            json.dump(state, handle)

    def state(self):
        return json.loads(read(self.state_path))

    def env(self):
        env = dict(os.environ, PATH=self.dir + os.pathsep + os.environ.get("PATH", ""),
                   FAKE_GH_STATE=self.state_path)
        env.pop("CLAUDE_PROJECT_DIR", None)
        return env


def batch(gh, top, *args):
    return subprocess.run([sys.executable, BATCH, *args, "--root", top], capture_output=True, text=True, env=gh.env())


def repo_with_gate(top, gate_text="name: Gate\non: [pull_request, workflow_call]\njobs:\n  t:\n    runs-on: x\n    steps: []\n"):
    work = os.path.join(top, "work")
    os.makedirs(os.path.join(work, ".github", "workflows"))
    with open(os.path.join(work, GATE), "w", encoding="utf-8") as handle:
        handle.write(gate_text)
    os.makedirs(os.path.join(work, ".claude"))
    with open(os.path.join(work, ".claude", "gate.json"), "w", encoding="utf-8") as handle:
        json.dump({"workflow": GATE, "starts": ["workflow_call"]}, handle)
    return work


def lands_through_landfall(work):
    """The repository's settings say it lands through Landfall, the only kind the batch run serves (MAST-143)."""
    with open(os.path.join(work, ".claude", "settings.json"), "w", encoding="utf-8") as handle:
        json.dump({"env": {"PROJECT_LANDFALL": "on"}}, handle)


def starter_text(work):
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    return subprocess.run([sys.executable, GATE_PY, "starter", "--root", work], capture_output=True, text=True, env=env).stdout


def parts(run):
    try:
        return {p["part"]: p for p in json.loads(run.stdout)["parts"]}
    except (ValueError, KeyError) as error:
        return {"error": {"ok": False, "say": "{}: {}".format(error, run.stdout + run.stderr)}}


def ready_for_lock(gh, work, **leave_out):
    """GitHub as setup leaves it just before the lock: landing holds the starter, the environment both secrets."""
    state = gh.state()
    state["refs"]["landing"] = MAIN_SHA
    secrets = [s for s in ("BATCH_APP_ID", "BATCH_APP_PRIVATE_KEY") if s not in leave_out.get("secrets", ())]
    state["environments"]["masthead-batch"] = {"custom": True, "protected": False, "secrets": secrets,
                                               "policies": [{"id": 1, "name": "landing", "type": "branch"}]}
    if not leave_out.get("starter"):
        state.setdefault("files", {}).setdefault("landing", {})[STARTER_PATH] = leave_out.get("starter_text") or starter_text(work)
    gh.save(state)


def offer(run):
    try:
        found = json.loads(run.stdout)
        return found.get("offer"), found.get("why", "")
    except ValueError:
        return None, run.stdout + run.stderr


# ---- Setup writes the small starter file ----------------------------------------
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    run = batch(gh, work, "write")
    path = os.path.join(work, STARTER_PATH)
    check("write puts exactly what gate.py starter prints for the stored Gate",
          run.returncode == 0 and os.path.isfile(path) and starter_text(work) != "" and read(path) == starter_text(work),
          run.stdout + run.stderr)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("old\n")
    batch(gh, work, "write")
    check("writing again replaces an old starter with the current one", read(path) == starter_text(work))

with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = os.path.join(top, "work")
    os.makedirs(work)
    run = batch(gh, work, "write")
    check("with no Gate stored nothing is written, and the run exits 1",
          run.returncode == 1 and not os.path.exists(os.path.join(work, ".github")), run.stdout + run.stderr)

with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    elsewhere = os.path.join(top, "elsewhere.yml")
    with open(elsewhere, "w", encoding="utf-8") as handle:
        handle.write("theirs\n")
    os.symlink(elsewhere, os.path.join(work, STARTER_PATH))
    run = batch(gh, work, "write")
    check("a starter path that is a link is refused and nothing is written through it",
          run.returncode == 1 and read(elsewhere) == "theirs\n", run.stdout + run.stderr)

# ---- Main is locked to the batch App --------------------------------------------
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    ready_for_lock(gh, work)
    run = batch(gh, work, "lock", "--app-id", "5832645")
    mine = [r for r in gh.state()["rulesets"] if r["name"] == RULESET]
    check("lock makes one active ruleset on main refusing update, force push and delete, with the App its only bypass",
          run.returncode == 0 and len(mine) == 1 and mine[0]["enforcement"] == "active"
          and mine[0]["conditions"]["ref_name"]["include"] == ["refs/heads/main"]
          and sorted(rule["type"] for rule in mine[0]["rules"]) == ["deletion", "non_fast_forward", "update"]
          and mine[0]["bypass_actors"] == [{"actor_id": 5832645, "actor_type": "Integration", "bypass_mode": "always"}],
          mine or run.stdout + run.stderr)
    batch(gh, work, "lock", "--app-id", "5832645")
    check("locking again leaves one ruleset", len([r for r in gh.state()["rulesets"] if r["name"] == RULESET]) == 1)

# Lock refuses, and makes no ruleset, until landing holds the starter and the environment the App key.
for label, leave in (("the starter is not on landing", {"starter": True}),
                     ("the environment lacks the App key", {"secrets": ("BATCH_APP_PRIVATE_KEY",)})):
    with tempfile.TemporaryDirectory() as top:
        gh = GitHub(top)
        work = repo_with_gate(top)
        ready_for_lock(gh, work, **leave)
        run = batch(gh, work, "lock", "--app-id", "5832645")
        check("lock is refused when " + label + ", and no ruleset is made",
              run.returncode == 1 and gh.state()["rulesets"] == [], run.stdout + run.stderr)

# ---- The landing branch: made from main when missing, left alone when there -------
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    run = batch(gh, work, "landing")
    check("landing is made from main's commit when missing",
          run.returncode == 0 and gh.state()["refs"].get("landing") == MAIN_SHA, run.stdout + run.stderr)
    state = gh.state()
    state["refs"]["landing"] = "b" * 40
    gh.save(state)
    run = batch(gh, work, "landing")
    check("an existing landing branch is left where it is",
          run.returncode == 0 and gh.state()["refs"]["landing"] == "b" * 40, run.stdout + run.stderr)

# ---- The App steps: the exact commands the person pastes ------------------------
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    steps = batch(gh, work, "steps").stdout
    check("steps give the exact commands for the App id and key, with this repository filled in",
          "gh secret set BATCH_APP_ID --env masthead-batch --repo acme/site --body " in steps
          and "gh secret set BATCH_APP_PRIVATE_KEY --env masthead-batch --repo acme/site < " in steps, steps)

# ---- The App key is kept from every workflow but the batch run's ------------------
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    state = gh.state()
    state["environments"] = {"masthead-batch": {"custom": True, "protected": False, "secrets": [],
                                                "policies": [{"id": 1, "name": "*", "type": "branch"},
                                                             {"id": 2, "name": "landing", "type": "branch"},
                                                             {"id": 3, "name": "landing", "type": "tag"},
                                                             {"id": 4, "name": "hotfix", "type": "branch"}]}}
    gh.save(state)
    run = batch(gh, work, "environment")
    env = gh.state()["environments"].get("masthead-batch", {})
    check("MAST-146 S2: environment opens masthead-batch to the landing branch only, removing wider rules",
          run.returncode == 0 and env.get("custom") is True and env.get("protected") is False
          and sorted((p["name"], p["type"]) for p in env.get("policies", [])) == [("landing", "branch")],
          env)
    batch(gh, work, "environment")
    check("running it again adds nothing", len(gh.state()["environments"]["masthead-batch"]["policies"]) == 1, gh.state())

# ---- check: every part in place, and each way a part fails --------------------------
READY = {"masthead-batch": {"custom": True, "protected": False, "secrets": ["BATCH_APP_ID", "BATCH_APP_PRIVATE_KEY"],
                            "policies": [{"id": 1, "name": "landing", "type": "branch"}]}}
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top, environments=READY, refs={"main": MAIN_SHA, "landing": MAIN_SHA})
    work = repo_with_gate(top)
    batch(gh, work, "write")
    ready_for_lock(gh, work)
    batch(gh, work, "lock", "--app-id", "5832645")
    before = gh.state()
    run = batch(gh, work, "check", "--app-id", "5832645")
    p = parts(run)
    check("check passes when every part is in place, and changes nothing on GitHub",
          run.returncode == 0 and all(x["ok"] for x in p.values()) and gh.state() == before, p)
    ok, why = offer(batch(gh, work, "check", "--app-id", "5832645"))
    check("check does not offer the batch run again once it is in place", ok is False, why)

    state = gh.state()
    state["repo_secrets"] = ["BATCH_APP_PRIVATE_KEY"]
    gh.save(state)
    p = parts(batch(gh, work, "check", "--app-id", "5832645"))
    check("check fails when the key is a repository secret", p.get("key nowhere else", {}).get("ok") is False, p)
    state["repo_secrets"] = []
    state["environments"]["masthead-batch"]["policies"].append({"id": 3, "name": "*", "type": "branch"})
    gh.save(state)
    p = parts(batch(gh, work, "check", "--app-id", "5832645"))
    check("check fails when another branch may use the environment", p.get("environment", {}).get("ok") is False, p)

with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    state = gh.state()
    state["rulesets"] = [{"id": 9, "name": RULESET, "target": "branch", "source_type": "Repository",
                          "enforcement": "active", "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
                          "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}, {"type": "update"}],
                          "bypass_actors": [{"actor_id": 1, "actor_type": "RepositoryRole", "bypass_mode": "always"},
                                            {"actor_id": 5832645, "actor_type": "Integration", "bypass_mode": "always"}]}]
    gh.save(state)
    p = parts(batch(gh, work, "check", "--app-id", "5832645"))
    check("check refuses a lock that lets anyone but the App through", p.get("lock", {}).get("ok") is False, p)

# Another active ruleset on main would refuse the App's push too.
OTHER = {"id": 7, "name": "Merge queue", "target": "branch", "source_type": "Organization", "enforcement": "active",
         "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
         "rules": [{"type": "merge_queue"}], "bypass_actors": []}
with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top, rulesets=[OTHER])
    work = repo_with_gate(top)
    p = parts(batch(gh, work, "check", "--app-id", "5832645"))
    check("check fails another active ruleset on main that does not let the App through",
          p.get("other rules on main", {}).get("ok") is False, p)

with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top)
    work = repo_with_gate(top)
    ok, why = offer(batch(gh, work, "check"))
    check("MAST-143: check does not offer the batch run in a repository with no Landfall", ok is False, why)
    lands_through_landfall(work)
    ok, why = offer(batch(gh, work, "check"))
    check("check offers the batch run in an organization's Landfall repository whose Gate can be started",
          ok is True, why)
    with open(os.path.join(work, ".claude", "settings.json")) as handle:
        kept = handle.read()
    settings = json.loads(kept)
    settings["env"]["PROJECT_LANDFALL_BRANCH"] = "main"
    with open(os.path.join(work, ".claude", "settings.json"), "w") as handle:
        json.dump(settings, handle)
    ok, why = offer(batch(gh, work, "check"))
    refused = [batch(gh, work, *step).returncode for step in (("write",), ("landing",), ("environment",),
                                                              ("lock", "--app-id", "5832645"))]
    check("MAST-164 S4: where Landfall lands on main, setup neither offers the batch run nor sets up any part of it",
          ok is False and refused == [1] * 4, (why, refused))
    with open(os.path.join(work, ".claude", "settings.json"), "w") as handle:
        handle.write(kept)
    run = batch(gh, work, "check")
    p = parts(run)
    check("check on a repository with nothing set up fails every part",
          run.returncode == 1 and all(p[k]["ok"] is False for k in
                                      ("starter file", "landing branch", "environment", "key in the environment", "lock")), p)

with tempfile.TemporaryDirectory() as top:
    gh = GitHub(top, owner_type="User")
    work = repo_with_gate(top)
    lands_through_landfall(work)
    ok, why = offer(batch(gh, work, "check"))
    check("check does not offer the batch run for a repository on a personal account", ok is False, why)

print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
