#!/usr/bin/env python3
"""The migrate-issues skill, run the way a person runs it once, in each direction.

GitHub to Linear: copy makes the Linear project, milestones, issues, labels, comments and links; a
rerun writes nothing; finish closes each copied GitHub issue as not planned. Linear to GitHub:
structure makes the GitHub project and milestones, copy-to-github makes the issues in them, finish-to-github
cancels each copied Linear issue. A run stopped partway is finished by the next. No command writes
without the person's saved plan, and the key never shows in any output.

Runs the real migrate.py against one fake `gh` on PATH and one fake Linear on 127.0.0.1, both keeping
what they are sent. Run from anywhere: python3 hooks/tests/migrate-test.py
"""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

import own_tmp  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "skills", "migrate-issues", "migrate.py")
KEY = "lin_api_TESTKEY0123456789abcdefSECRET"
BASE = tempfile.mkdtemp(prefix="migrate-test-")

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL {}{}".format(name, (": " + str(detail)[:1500]) if detail else ""))


# ---------------------------------------------------------------- a fake gh that keeps what it is sent

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
stdin = sys.stdin.read() if "--input" in args else ""
path = os.environ["FAKE_GH_WORLD"]
world = json.load(open(path))
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(json.dumps(args) + "\n")
if any(r in " ".join(args) for r in world["refuse"]):
    sys.exit(1)
fields = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a in ("-f", "-F"))
sent = json.loads(stdin) if stdin else {}


def flag(name):
    return args[args.index(name) + 1] if name in args else None


def out(value, save=False):
    if save:
        json.dump(world, open(path, "w"))
    print(json.dumps(value))
    sys.exit(0)


def made(number):
    return [i for i in world["issues"] if i["number"] == number][0]


def link(n):
    return {"number": n, "repository": {"nameWithOwner": "acme/site"}}


def page(nodes):
    return {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}


if args[:2] == ["issue", "close"]:
    sys.exit(0)
if args[:2] == ["api", "user"]:
    out({"login": "Octocat"})
if args[:2] == ["project", "list"]:
    out({"projects": [p for p in world["projects"] if p["owner"] == flag("--owner")]})
if args[:2] == ["project", "create"]:
    n = len(world["projects"]) + 1
    # A new GitHub project's Status field holds only these three.
    world["projects"].append({"number": n, "id": "PVT_%d" % n, "title": flag("--title"), "owner": flag("--owner"),
                              "readme": "", "shortDescription": "", "status": ["Todo", "In Progress", "Done"]})
    out(world["projects"][-1], True)
if args[:2] == ["project", "edit"]:
    p = [p for p in world["projects"] if p["number"] == int(args[2])][0]
    p["readme"] = flag("--readme") or p["readme"]
    p["shortDescription"] = flag("--description") or p["shortDescription"]
    out({}, True)
if args[:2] == ["project", "link"]:
    world["links"].append([int(args[2]), flag("--repo")])
    out({}, True)
if args[:2] == ["project", "field-list"]:
    p = [p for p in world["projects"] if p["number"] == int(args[2])][0]
    out({"fields": [{"id": "F_STATUS", "name": "Status",
                     "options": [{"id": "OPT_" + o, "name": o} for o in p["status"]]}]})
if args[:2] == ["api", "graphql"]:
    q = fields["query"]
    if "projectV2(number" in q:
        if "organization(" in q and world["person_owned"]:
            sys.exit(1)
        out({"data": {"organization" if "organization(" in q else "user": {"projectV2": world["project"]}}})
    if "subIssues(first" in q:
        issue = dict(world["source"][fields["number"]])
        issue["comments"] = page(issue["comments"])
        out({"data": {"repository": {"issue": issue}}})
    if "projectsV2(first" in q:
        out({"data": {"repository": {"projectsV2": page([{"number": n} for n, r in world["links"]])}}})
    if "issues(first" in q:
        out({"data": {"repository": {"issues": page([
            {"number": i["number"], "databaseId": 5000 + i["number"], "id": "I_%d" % i["number"], "body": i["body"],
             "author": {"login": "octocat"}} for i in world["issues"]])}}})
    if "issue(number" in q:
        i = made(int(fields["number"]))
        out({"data": {"repository": {"issue": {
            "title": i["title"], "body": i["body"], "parent": link(i["parent"]) if i.get("parent") else None,
            "blockedBy": page([link(b) for b in i["blocked_by"]]),
            "comments": page([{"body": c} for c in i["comments"]])}}}})
    if "addProjectV2ItemById" in q:
        item = world["items"].setdefault(fields["content"], {"project": fields["project"], "status": None})
        out({"data": {"addProjectV2ItemById": {"item": {
            "id": "ITEM_" + fields["content"],
            "fieldValueByName": {"name": item["status"]} if item["status"] else None}}}}, True)
    if "updateProjectV2ItemFieldValue" in q:
        world["items"][fields["item"][5:]]["status"] = fields["option"][4:]
        out({"data": {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": fields["item"]}}}}, True)
    sys.exit(4)
if args[0] == "api" and args[1].startswith("repos/"):
    where, post = args[1].split("?")[0], "POST" in args
    if where.endswith("/milestones"):
        if post:
            world["milestones"].append({"title": fields["title"], "description": fields.get("description")})
            out({"number": len(world["milestones"])}, True)
        out([[{"title": m["title"], "number": n} for n, m in enumerate(world["milestones"], 1)]])
    if where.endswith("/labels"):
        if post:
            world["labels"].append(sent)
            out(sent, True)
        out([world["labels"]])
    if where.endswith("/issues") and post:
        n = 101 + len(world["issues"])
        world["issues"].append(dict(sent, number=n, comments=[], parent=None, blocked_by=[]))
        out({"number": n, "node_id": "I_%d" % n, "id": 5000 + n}, True)
    if where.endswith("/comments") and post:
        made(int(where.split("/")[-2]))["comments"].append(sent["body"])
        out({"id": 1}, True)
    if where.endswith("/sub_issues") and post:
        made(sent["sub_issue_id"] - 5000)["parent"] = int(where.split("/")[-2])
        out({"id": 1}, True)
    if where.endswith("/blocked_by") and post:
        made(int(where.split("/")[-3]))["blocked_by"].append(sent["issue_id"] - 5000)
        out({"id": 1}, True)
sys.exit(3)
'''


def github(source=None, person_owned=False):
    """A fresh GitHub: the project and issues a GitHub to Linear move reads, or an empty repository."""
    tmp = tempfile.mkdtemp(dir=BASE)
    os.mkdir(os.path.join(tmp, "bin"))
    with open(os.path.join(tmp, "bin", "gh"), "w") as handle:
        handle.write(FAKE_GH)
    os.chmod(os.path.join(tmp, "bin", "gh"), 0o755)
    source = source or {}
    nodes = [{"content": {"__typename": "Issue", "number": n, "state": i["state"], "milestone": i["milestone"],
                          "repository": {"nameWithOwner": i.pop("repo", "acme/site")}}} for n, i in source.items()]
    nodes.append({"content": {"__typename": "DraftIssue"}})
    world = {"person_owned": person_owned, "refuse": [], "projects": [], "links": [], "milestones": [], "items": {},
             "labels": [{"name": "bug", "color": "d73a4a"}], "issues": [],
             "project": {"title": "Website relaunch", "items": {"pageInfo": {"hasNextPage": False}, "nodes": nodes}},
             "source": {str(n): i for n, i in source.items()}}
    env = dict(os.environ, PATH=os.path.join(tmp, "bin") + os.pathsep + os.environ.get("PATH", ""),
               FAKE_GH_WORLD=os.path.join(tmp, "world.json"), FAKE_GH_LOG=os.path.join(tmp, "log"),
               MASTHEAD_LINEAR_URL=LINEAR_URL, MY_LINEAR_KEY=KEY, TMP=tmp)
    save(env, world)
    clear(env)
    return env


def world(env):
    return json.load(open(env["FAKE_GH_WORLD"]))


def save(env, value):
    json.dump(value, open(env["FAKE_GH_WORLD"], "w"))


def clear(env):
    open(env["FAKE_GH_LOG"], "w").close()


def gh_calls(env):
    return [json.loads(line) for line in open(env["FAKE_GH_LOG"]) if line.strip()]


def writes(env):
    """Every gh call since the log was cleared that writes to GitHub."""
    return [c for c in gh_calls(env) if c[:2] in (["issue", "close"], ["project", "create"], ["project", "edit"],
                                                  ["project", "link"])
            or "POST" in c or any(a.startswith("query=mutation") for a in c)]


# ---------------------------------------------------------------- a fake Linear that keeps what it is sent

def as_linear_saves(text):
    """Text as Linear saves it: a list bullet as `*`, a `~` with a backslash before it."""
    return re.sub(r"(?m)^- ", "* ", text).replace("~", "\\~")


class Store:
    def __init__(self, needs_human=True, fail_after=None):
        self.n, self.fail_after, self.echo_key = 0, fail_after, False
        self.states = [{"id": "st-backlog", "name": "Backlog"}, {"id": "st-todo", "name": "Todo"}]
        self.states += [{"id": "st-human", "name": "Needs Human"}] if needs_human else []
        self.team_labels = [{"id": "lb-feature", "name": "Feature"}]
        self.workspace_labels = [{"id": "lb-bug", "name": "Bug"}]
        self.projectCreate, self.projectMilestoneCreate, self.issueLabelCreate = [], [], self.team_labels
        self.issueCreate, self.commentCreate, self.issueRelationCreate = [], [], []
        self.writes, self.auths, self.canceled = [], [], {}


def answer(store, query, v):
    if query.lstrip().startswith("mutation"):
        store.writes.append(query)
        data = v.get("input") or {}
        name = query.split("{", 1)[1].split("(", 1)[0].strip()
        if name == "issueUpdate":
            if "stateId" in data:
                store.canceled[v["id"]] = data["stateId"]
            else:
                [i for i in store.issueCreate if i["id"] == v["id"]][0].update(data)
            return {name: {"success": True, "issue": {"id": v["id"]}}}
        if name == "issueCreate" and store.fail_after is not None and len(store.issueCreate) >= store.fail_after:
            raise ValueError("Linear is down")
        kind = name[:-len("Create")]
        store.n += 1
        record = dict(data, id="{}-{}".format(kind, store.n), createdAt="2026-11-03T15:00:{:02d}Z".format(store.n))
        for field in ("description", "body"):
            if field in record:
                record[field] = as_linear_saves(record[field])
        getattr(store, name).append(record)
        return {name: {"success": True, kind: {"id": record["id"]}}}
    copies = store.issueCreate
    copy = ([i for i in copies if i["id"] == v.get("id")] or [{}])[0]
    if "viewer{" in query:
        return {"viewer": {"name": "Pat Doe"}, "organization": {"name": "Acme"},
                "teams": {"nodes": [{"name": "Web", "key": "WEB"}]}}
    if "issueLabels(" in query:
        return {"teams": {"nodes": [{"id": "team-web", "key": "WEB", "states": {"nodes": store.states},
                                     "labels": {"nodes": store.team_labels}}]},
                "issueLabels": {"nodes": store.workspace_labels}}
    if "parent{ id labels" in query:
        return {"team": {"parent": None}}
    if "team(id" in query:
        return {"team": {"states": {"nodes": [{"id": "st-dup", "name": "Duplicate", "type": "canceled"},
                                              {"id": "st-cancel", "name": "Canceled", "type": "canceled"}]}}}
    if "projects(first" in query:
        return {"projects": {"nodes": [
            {"id": p["id"], "name": p["name"], "teams": {"nodes": [{"id": t} for t in p["teamIds"]]},
             "projectMilestones": {"nodes": [m for m in store.projectMilestoneCreate if m["projectId"] == p["id"]]}}
            for p in store.projectCreate if p["name"] == v["name"]]}}
    if "projects(filter" in query:
        return {"projects": {"nodes": [LINEAR_PROJECT] if v["name"] == LINEAR_PROJECT["name"] else []}}
    if "containsIgnoreCase" in query:
        return {"issues": page([dict(i, project={"id": i["projectId"]}) for i in copies
                                if v["mark"].lower() in i["description"].lower()])}
    if "project(id" in query:
        return {"project": {"issues": page([{k: i[k] for k in ("identifier", "state", "projectMilestone")}
                                            for i in LINEAR_ISSUES.values()])}}
    if "inverseRelations" in query:
        return {"issue": {k: val for k, val in LINEAR_ISSUES[v["id"]].items() if k != "comments"}}
    if "botActor" in query:
        return {"issue": {"comments": page(LINEAR_ISSUES[v["id"]]["comments"])}}
    if "title description" in query:
        return {"issue": {"title": copy["title"], "description": copy["description"]}}
    if "parent{ id }" in query:
        return {"issue": {"parent": {"id": copy["parentId"]} if copy.get("parentId") else None}}
    if "relations(" in query:
        return {"issue": {"relations": page([{"type": r["type"], "relatedIssue": {"id": r["relatedIssueId"]}}
                                             for r in store.issueRelationCreate if r["issueId"] == v["id"]])}}
    if "comments(" in query:
        return {"issue": {"comments": page([c for c in store.commentCreate if c["issueId"] == v["id"]])}}
    raise ValueError("unexpected query " + query)


def page(nodes):
    return {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": list(nodes)}


class Linear(http.server.BaseHTTPRequestHandler):
    store = None

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        auth = self.headers.get("Authorization")
        Linear.store.auths.append(auth)
        status = 200
        if Linear.store.echo_key:
            status, payload = 401, {"errors": [{"message": "Authentication failed for key " + auth}]}
        else:
            try:
                payload = {"data": answer(Linear.store, body["query"], body.get("variables") or {})}
            except ValueError as error:
                payload = {"errors": [{"message": str(error)}]}
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


server = http.server.HTTPServer(("127.0.0.1", 0), Linear)
threading.Thread(target=server.serve_forever, daemon=True).start()
LINEAR_URL = "http://127.0.0.1:{}/graphql".format(server.server_address[1])


def run(env, *args):
    """Run one migrate.py command as the SKILL does. Whatever it does, no part of the key is printed."""
    result = subprocess.run([sys.executable, SCRIPT] + list(args), env=env, capture_output=True, text=True,
                            timeout=60)
    check("{} prints no part of the key".format(args[0]), KEY[8:] not in result.stdout + result.stderr,
          result.stdout + result.stderr)
    return result.returncode, result.stdout + result.stderr


def name_file(env):
    path = os.path.join(env["TMP"], "project-name.txt")
    with open(path, "w") as handle:
        handle.write("Website relaunch\n")
    return path


def plan(env, direction, kept="op://Private/Linear/credential"):
    """Save the person's plan with the real plan command, as SKILL step 4 does."""
    path = os.path.join(env["TMP"], "plan.json")
    source = ["--source", "acme/site#7", "--target", "WEB"] if direction == "github-to-linear" else [
        "--source-file", name_file(env), "--target", "acme/site"]
    code, out = run(env, "plan", "--direction", direction, *source, "--access", "key", "--key-env", "MY_LINEAR_KEY",
                    "--kept", kept, "--out", path)
    return path, code, out


def to_linear(env, command, plan_path):
    return run(env, command, "--repo", "acme/site", "--project", "7", "--team", "WEB", "--key-env", "MY_LINEAR_KEY",
               "--plan", plan_path)


def to_github(env, command, plan_path):
    return run(env, command, "--project-file", name_file(env), "--repo", "acme/site", "--key-env", "MY_LINEAR_KEY",
               "--plan", plan_path)


# ================================================================ GitHub to Linear

def gh_issue(title, milestone=None, labels=(), state="OPEN", body=None, comments=(), **links):
    return dict({"title": title, "body": body, "bodyHTML": "", "state": state,
                 "milestone": {"title": milestone} if milestone else None,
                 "labels": {"nodes": [{"name": n} for n in labels]},
                 "projectItems": {"nodes": [{"project": {"title": "Website relaunch"}}]}, "comments": list(comments),
                 "parent": None, "subIssues": refs(), "blockedBy": refs(), "blocking": refs()}, **links)


def ref(n):
    return {"number": n, "repository": {"nameWithOwner": "acme/site"}}


def refs(*numbers):
    return {"pageInfo": {"hasNextPage": False}, "nodes": [ref(n) for n in numbers]}


def source():
    issues = {
        1: gh_issue("Ship the launch page", "Website relaunch: 2. Launch", ["Feature"],
                    body="See ![shot](https://ex.test/shot.png).", blockedBy=refs(3),
                    bodyHTML='<p>See <img src="https://camo.githubusercontent.com/1" '
                             'data-canonical-src="https://ex.test/shot.png" alt="shot">.</p>',
                    comments=[{"author": {"login": "octocat"}, "createdAt": "2026-11-03T18:27:00Z",
                               "body": "First thought.", "bodyHTML": '<p>First <img src="https://ex.test/note.png"></p>'},
                              {"author": {"login": "hubot"}, "createdAt": "2026-11-04T15:00:00Z",
                               "body": "Second thought.", "bodyHTML": ""}]),
        2: gh_issue("Build the header", "Website relaunch: 1. Build", ["BUG", "needs-decision"], subIssues=refs(5)),
        3: gh_issue("Write the copy", None, ["parked"], blocking=refs(1)),
        4: gh_issue("Old cleanup", "Website relaunch: 3. Retire", state="CLOSED"),
        5: gh_issue("Fix footer", "Website relaunch: 1. Build", ["Polish"], body="- first part\n- second ~ish part",
                    parent=ref(2)),
        9: dict(gh_issue("Store page", "Apps: 1. Store"), repo="acme/apps"),
    }
    for n, issue in issues.items():
        issue["number"] = n
        issue["body"] = "Body of {}.".format(n) if issue["body"] is None else issue["body"]
    return issues


def copy_of(store, number):
    found = [i for i in store.issueCreate if "acme/site#{} -->".format(number) in i["description"]]
    return found[0] if len(found) == 1 else found


def body(copy):
    return copy["description"].rsplit("\n\n<!-- copied from GitHub", 1)[0]


# --- The copy, with the plan saved by the plan command.

Linear.store = store = Store()
env = github(source())
plan_path, code, out = plan(env, "github-to-linear")
check("plan with a key reference saves the plan", code == 0 and os.path.exists(plan_path), out)
code, out = to_linear(env, "copy", plan_path)
check("copy runs", code == 0, out)
check("Linear holds one project with the GitHub project's name, on the team",
      [(p["name"], p["teamIds"]) for p in store.projectCreate] == [("Website relaunch", ["team-web"])], store.projectCreate)
milestones = {m["id"]: m["name"] for m in store.projectMilestoneCreate}
check("inside it, a milestone for each GitHub milestone with an open issue, in build order",
      [m["name"] for m in sorted(store.projectMilestoneCreate, key=lambda m: m["sortOrder"])] == ["1. Build", "2. Launch"]
      and all(m["projectId"] == store.projectCreate[0]["id"] for m in store.projectMilestoneCreate),
      store.projectMilestoneCreate)
check("one copy of each open issue of the repository, in the project, with its title, body and milestone",
      sorted((i["title"], body(i), milestones.get(i.get("projectMilestoneId")), i["projectId"]) for i in store.issueCreate)
      == sorted([("Ship the launch page", "See ![shot](https://ex.test/shot.png).", "2. Launch", "project-1"),
                 ("Build the header", "Body of 2.", "1. Build", "project-1"),
                 ("Write the copy", "Body of 3.", None, "project-1"),
                 ("Fix footer", as_linear_saves("- first part\n- second ~ish part"), "1. Build", "project-1")]),
      store.issueCreate)
label_names = {l["id"]: l["name"] for l in store.team_labels + store.workspace_labels}
check("MAST-115 S1 labels: a team label reused, a workspace label matched whatever its case, a missing one made",
      {i["title"]: sorted(label_names[l] for l in i.get("labelIds", [])) for i in store.issueCreate}
      == {"Ship the launch page": ["Feature"], "Build the header": ["Bug"], "Write the copy": [],
          "Fix footer": ["Polish"]},
      store.issueCreate)
check("needs-decision and parked land as the Needs Human status, the others keep the team's first",
      {i["title"]: i.get("stateId") for i in store.issueCreate}
      == {"Ship the launch page": None, "Build the header": "st-human", "Write the copy": "st-human", "Fix footer": None},
      store.issueCreate)
said = [c["body"] for c in store.commentCreate if c["issueId"] == copy_of(store, 1)["id"]]
check("every comment is copied, oldest first, with its text and its time in Eastern",
      len(said) == 2 and "November 3, 2026, 1:27 PM" in said[0] and said[0].endswith("First thought.")
      and said[1].endswith("Second thought."), said)
check("the sub-issue and blocked-by links hold between the copies",
      {i["id"]: i.get("parentId") for i in store.issueCreate if i.get("parentId")} == {copy_of(store, 5)["id"]: copy_of(store, 2)["id"]}
      and [(r["issueId"], r["relatedIssueId"], r["type"]) for r in store.issueRelationCreate]
      == [(copy_of(store, 3)["id"], copy_of(store, 1)["id"], "blocks")],
      (store.issueCreate, store.issueRelationCreate))

before = len(store.writes)
code, out = to_linear(env, "copy", plan_path)
check("a second copy succeeds and sends Linear no write", code == 0 and store.writes[before:] == [], out)

clear(env)
code, out = to_linear(env, "finish", plan_path)
check("finish closes exactly the copied open issues as not planned, its only GitHub writes",
      code == 0 and sorted(int(c[2]) for c in writes(env)) == [1, 2, 3, 5]
      and all(c[:2] == ["issue", "close"] and c[-2:] == ["--reason", "not planned"] for c in writes(env))
      and store.writes[before:] == [], out + str(writes(env)))
# The image addresses are values the person opens to move each picture by hand.
check("finish lists the image in a body and the one in a comment",
      "#1: https://ex.test/shot.png" in out and "#1: https://ex.test/note.png" in out, out)

# --- A run stopped partway: Linear went down after two issues.


def stopped_copy():
    Linear.store = Store(fail_after=2)
    stopped = github(source())
    path = plan(stopped, "github-to-linear")[0]
    code, out = to_linear(stopped, "copy", path)
    check("a copy Linear stops partway fails", code != 0 and len(Linear.store.issueCreate) == 2, out)
    return stopped, path


env, plan_path = stopped_copy()
Linear.store.fail_after = None
code, out = to_linear(env, "copy", plan_path)
check("the next run copies the rest, and no issue twice",
      code == 0 and all(isinstance(copy_of(Linear.store, n), dict) for n in (1, 2, 3, 5))
      and len(Linear.store.issueCreate) == 4, out + str(Linear.store.issueCreate))

env, plan_path = stopped_copy()
code, out = to_linear(env, "finish", plan_path)
check("finish with issues not copied closes only the copied ones, and fails",
      code != 0 and sorted(int(c[2]) for c in writes(env)) == [1, 2], out + str(writes(env)))

Linear.store = store = Store(needs_human=False)
env = github(source())
code, out = to_linear(env, "copy", plan(env, "github-to-linear")[0])
check("a team with no Needs Human status stops the copy with nothing written", code != 0 and store.writes == [], out)

# ================================================================ Linear to GitHub

BRIEF = "## Why\n\nThe site is old."


def ms(name, order, description=""):
    return {"name": name, "sortOrder": order, "description": description}


LINEAR_PROJECT = {"id": "p-web", "name": "Website relaunch", "description": "Relaunch the website.", "content": BRIEF,
                  "projectMilestones": {"nodes": [ms("Launch", 2.0, "Go live."), ms("Build", 1.0, "Make it."),
                                                  ms("Retire", 4.0), ms("3. Polish", 3.0)]}}


def linear_issue(key, state, kind, milestone, title=None, description="", labels=(), comments=(), parent=None,
                 children=(), blocks=(), blocked_by=(), related=()):
    return {"id": "uuid-" + key, "identifier": key, "team": {"id": "team-WEB"}, "title": title or "Do " + key,
            "description": description, "state": {"name": state, "type": kind},
            "labels": {"nodes": [{"name": n, "color": c} for n, c in labels]},
            "projectMilestone": {"name": milestone} if milestone else None, "project": LINEAR_PROJECT,
            "parent": {"identifier": parent} if parent else None,
            "children": page({"identifier": c} for c in children),
            "relations": page([{"type": "blocks", "relatedIssue": {"identifier": k}} for k in blocks]
                              + [{"type": "related", "relatedIssue": {"identifier": k}} for k in related]),
            "inverseRelations": page({"type": "blocks", "issue": {"identifier": k}} for k in blocked_by),
            "comments": list(comments)}


def said_in_linear(text, when):
    return {"body": text, "createdAt": when, "user": {"name": "Sam Rivera"}, "botActor": None}


LINEAR_ISSUES = {i["identifier"]: i for i in [
    linear_issue("WEB-1", "Backlog", "backlog", "Build", title="Build the home page", description="Make the home page.",
                 labels=[("Bug", "#eb5757"), ("Feature", "#bb87fc")], children=["WEB-2"], related=["WEB-7"],
                 comments=[said_in_linear("Second thought.", "2026-11-03T18:27:00.000Z"),
                           said_in_linear("First thought.", "2026-11-03T12:10:15.715Z")]),
    linear_issue("WEB-2", "Todo", "unstarted", "Launch", parent="WEB-1"),
    linear_issue("WEB-3", "Done", "completed", "Launch", blocks=["WEB-6"]),
    linear_issue("WEB-4", "In Progress", "started", None, blocks=["WEB-6"]),
    linear_issue("WEB-5", "Canceled", "canceled", "Retire"),
    linear_issue("WEB-6", "In Review", "started", "3. Polish", blocked_by=["WEB-4", "WEB-3"]),
    linear_issue("WEB-7", "Needs Human", "started", "Build"),
]}
OPEN_KEYS = ["WEB-1", "WEB-2", "WEB-4", "WEB-6", "WEB-7"]


def number_of(env, key):
    found = [i["number"] for i in world(env)["issues"] if i["body"].endswith("<!-- copied from Linear {} -->".format(key))]
    return found[0] if len(found) == 1 else found


def add_statuses(env):
    """The person adds Backlog and In Review to the new project's Status field, as SKILL step 8 says."""
    w = world(env)
    w["projects"][0]["status"] += ["Backlog", "In Review"]
    save(env, w)


# --- structure, then the copy, with the plan saved by the plan command from the name file.

Linear.store = store = Store()
env = github()
plan_path, code, out = plan(env, "linear-to-github")
code, out = to_github(env, "structure", plan_path)
w = world(env)
check("structure makes one GitHub project with the Linear name, brief, summary, linked to the repository",
      code == 0 and [(p["title"], p["owner"], p["readme"], p["shortDescription"]) for p in w["projects"]]
      == [("Website relaunch", "acme", BRIEF, "Relaunch the website.")] and w["links"] == [[1, "acme/site"]],
      out + str(w["projects"]))
check("structure makes a milestone for each Linear milestone with an open issue, in Linear's order",
      [(m["title"], m["description"]) for m in w["milestones"]]
      == [("Website relaunch: 1. Build", "Make it."), ("Website relaunch: 2. Launch", "Go live."),
          ("Website relaunch: 3. Polish", None)], w["milestones"])
clear(env)
code, out = to_github(env, "structure", plan_path)
check("a second structure run writes nothing to GitHub", code == 0 and writes(env) == [], out + str(writes(env)))

code, out = to_github(env, "copy-to-github", plan_path)
check("a GitHub project lacking a Status the issues need stops the copy with nothing written",
      code != 0 and writes(env) == [], out + str(writes(env)))

add_statuses(env)
code, out = to_github(env, "copy-to-github", plan_path)
w = world(env)
titles = {n: m["title"] for n, m in enumerate(w["milestones"], 1)}
check("copy-to-github makes one GitHub issue per open Linear issue, with its body, labels, milestone and Status",
      code == 0 and sorted((i["title"], i["body"].rsplit("\n\n<!--", 1)[0] if "\n\n<!--" in i["body"] else "",
                            sorted(i.get("labels", [])), titles.get(i.get("milestone")),
                            w["items"].get("I_%d" % i["number"])) for i in w["issues"])
      == sorted([("Build the home page", "Make the home page.", ["Feature", "bug"], "Website relaunch: 1. Build",
                  {"project": "PVT_1", "status": "Backlog"}),
                 ("Do WEB-2", "", [], "Website relaunch: 2. Launch", {"project": "PVT_1", "status": "Todo"}),
                 ("Do WEB-4", "", [], None, {"project": "PVT_1", "status": "In Progress"}),
                 ("Do WEB-6", "", [], "Website relaunch: 3. Polish", {"project": "PVT_1", "status": "In Review"}),
                 ("Do WEB-7", "", ["needs-decision"], "Website relaunch: 1. Build",
                  {"project": "PVT_1", "status": "Todo"})]),
      out + json.dumps(w["issues"]) + json.dumps(w["items"]))
comments = [i for i in w["issues"] if i["title"] == "Build the home page"][0]["comments"]
check("each copy holds every Linear comment, oldest first, with its text and its time in Eastern",
      len(comments) == 2 and "November 3, 2026, 7:10 AM" in comments[0] and comments[0].endswith("First thought.")
      and comments[1].endswith("Second thought."), comments)
check("the sub-issue and blocked-by links hold between the copies, each once",
      {i["number"]: i["parent"] for i in w["issues"] if i["parent"]} == {number_of(env, "WEB-2"): number_of(env, "WEB-1")}
      and {i["number"]: i["blocked_by"] for i in w["issues"] if i["blocked_by"]}
      == {number_of(env, "WEB-6"): [number_of(env, "WEB-4")]}, w["issues"])

before = world(env)
code, out = to_github(env, "copy-to-github", plan_path)
check("a second copy-to-github makes nothing on GitHub twice", code == 0 and world(env) == before, out)
clear(env)

code, out = to_github(env, "finish-to-github", plan_path)
check("finish-to-github cancels each copied Linear issue with Canceled and writes nothing to GitHub",
      code == 0 and store.canceled == {"uuid-" + k: "st-cancel" for k in OPEN_KEYS} and writes(env) == [],
      out + str(store.canceled))

# --- A run stopped partway: GitHub refused to add the first issue to the project.

Linear.store = store = Store()
env = github()
plan_path = plan(env, "linear-to-github")[0]
to_github(env, "structure", plan_path)
add_statuses(env)
w = world(env)
w["refuse"] = ["addProjectV2ItemById"]
save(env, w)
code, out = to_github(env, "copy-to-github", plan_path)
check("a copy GitHub stops partway fails", code != 0 and len(world(env)["issues"]) == 1, out)
code, out = to_github(env, "finish-to-github", plan_path)
check("finish-to-github with issues not copied cancels only the copied one, and fails",
      code != 0 and store.canceled == {"uuid-WEB-1": "st-cancel"}, out + str(store.canceled))
w = world(env)
w["refuse"] = []
save(env, w)
code, out = to_github(env, "copy-to-github", plan_path)
check("the next run copies the rest, and no issue twice",
      code == 0 and all(isinstance(number_of(env, k), int) for k in OPEN_KEYS) and len(world(env)["issues"]) == 5, out)

# ================================================================ no write without the person's plan

Linear.store = store = Store()
env = github(source())
other = os.path.join(env["TMP"], "other.json")
with open(other, "w") as handle:
    json.dump({"direction": "github-to-linear", "source": "acme/site#7", "target": "OPS",
               "access": {"kind": "key", "key_env": "MY_LINEAR_KEY", "kept": "op://x/y/z"}}, handle)
elsewhere = os.path.join(env["TMP"], "elsewhere.json")
with open(elsewhere, "w") as handle:
    json.dump({"direction": "linear-to-github", "source": "Website relaunch", "target": "acme/other",
               "access": {"kind": "key", "key_env": "MY_LINEAR_KEY", "kept": "op://x/y/z"}}, handle)
missing = os.path.join(env["TMP"], "missing.json")
for command, path, how in [("copy", missing, to_linear), ("finish", missing, to_linear),
                           ("structure", missing, to_github), ("copy-to-github", missing, to_github),
                           ("finish-to-github", missing, to_github), ("copy", other, to_linear),
                           ("structure", elsewhere, to_github)]:
    clear(env)
    code, out = how(env, command, path)
    check("{} with {} writes nothing and asks Linear nothing".format(
        command, "no saved plan" if path == missing else "a plan for another target"),
        code != 0 and writes(env) == [] and store.auths == [], out)

# ================================================================ the reads before the plan

env = github(source(), person_owned=True)
code, out = run(env, "read-github", "--repo", "octocat/site", "--project", "7")
check("read-github reads a project a person owns and writes nothing", code == 0 and writes(env) == [], out)
code, out = run(env, "check-linear", "--key-env", "MY_LINEAR_KEY", "--team", "WEB")
check("check-linear reaches Linear with the key as its Authorization", code == 0 and store.auths[-1:] == [KEY], out)
code, out = run(env, "read-linear", "--key-env", "MY_LINEAR_KEY", "--project-file", name_file(env))
check("read-linear reads the project named in the name file", code == 0, out)
store.echo_key = True
code, out = run(env, "check-linear", "--key-env", "MY_LINEAR_KEY")
check("a Linear error holding the key fails the command (and the key stays hidden)", code != 0, out)
path, code, out = plan(env, "github-to-linear", kept=KEY)
check("a key pasted as the place it is kept is refused and saves no plan", code != 0 and not os.path.exists(path), out)

server.shutdown()
shutil.rmtree(BASE, ignore_errors=True)
print("{} passed, {} failed".format(passed, failed))
sys.exit(1 if failed else 0)
