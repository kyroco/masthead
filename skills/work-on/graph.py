#!/usr/bin/env python3
"""The work graph: the agents' own map of the work, kept in the repository.

One
small file per item, named for the work, in a folder per chapter. It lands with
the code, so the graph and the code always agree. Korium holds the why behind
each item; the graph holds only where the work stands.

    graph/<chapter>/<item>.json      one item
    graph/<chapter>/log/<entry>.txt  the progress log, one file per entry
    graph/claims/<item>.txt          who claimed an item

An item is one thing a person can do end to end, with the check that proves it,
small enough for one session:

    {"chapter": "rgro-save-the-call", "title": "Pull out action items",
     "check": "every action item names its owner", "issue": "",
     "needs": ["save-from-the-ai-tool"], "status": "claimed"}

Statuses: ready, claimed, waiting, done, dropped, deferred. An item with a need that is
not done is waiting whatever its file says, so finishing an item never has to
edit another item's file, and two sessions never write the same file. The ready
list is worked out from the files and stored nowhere, for the same reason, and
the log is one file per entry.

A deferred item belongs to a chapter whose issue the person moved to a later
milestone. It is kept, with its check, and names the milestone it waits for in
`deferred_to`; nobody can claim it, `ready` does not list it, and no item is
added to its chapter, until that milestone's foreman resumes the chapter. An
item that needs a deferred item waits, since a deferred item is not done.

Run from a checkout of the repository:

    graph.py add <chapter> <item> --title T --check C --issue KEY [--needs a,b]
                 [--found-during <item>] [--outcome]
    graph.py link <item> --needs a,b
    graph.py ready [<chapter>]          the items a worker can claim now
    graph.py list [<chapter>]           every item and where it stands
    graph.py claim <item> --as <worker>
    graph.py done <item> [--note N]
    graph.py release <item> --reason R [--discard]   back to ready
    graph.py drop <item> --reason R     an item is never deleted, only dropped
    graph.py asked <item> --question Q  this item waits on the person
    graph.py defer <chapter> --to M --reason R   its items wait for a later milestone
    graph.py resume <chapter>           a deferred chapter's items go back to work
    graph.py log [<chapter>]
    graph.py packet <item>              the searches that build its Korium packet
    graph.py packet-check <item>        the packet holds its five parts, outside git
    graph.py guard --base <ref> [--head <ref>]
    graph.py turn <item> [--pile landing|hotfix] [--leave --reason R]
    graph.py line [--pile landing|hotfix]   who lands now, and who waits
    graph.py same-code <old> <new>      the two differ only in the graph's files
    graph.py carries --base <merge base with main>   the push check's last pass stands for HEAD
    graph.py turn-check --pile <branch> [--head <ref>]

The graph's files live on the shared branch: `landing`, or `main` in a repository that ships the pull
request way and has no `landing`. A worker reads them there. A worker claims for itself, and never pushes
to the shared branch to do it: it writes the claim file in one commit on top of the shared branch's newest
commit and pushes that commit as a new branch of its own, its task branch, `item-<item>`. If git refuses
the push, that branch is already there: another worker holds the item, the claim is lost (exit 3), and the
worker picks another. Source: Anthropic's post on the C compiler built by parallel agents, where each
agent claimed a task by committing one small named file and git refused the second claimer.

An item is held while its task branch is on the remote and the item is not done on the shared branch, so
every reader sees who holds what by listing the remote's task branches. The worker builds on that branch
and hands it in, the done mark in the same hand-in as the code. `release` removes the task branch from
the remote, which is how a worker gives an item up and how a foreman frees the item of a worker whose
session ended.

The guard is what keeps passing from being redefined: agents add, split and link items freely,
but compared with <base>, no item file, log entry or claim is gone, no item's
check, chapter, issue or outcome mark has changed, and an outcome check is
never dropped. The push gate runs it on every push, and the go runs it on the
pile before a batch starts.

Landing takes turns. In the first run through the graph, twenty
workers lost six finished test runs because the pile moved under them, and the
foreman ordered the landings by hand. Two things replace that. First, a commit
that changes only the graph's files (a claim, a turn, a question, a done mark
with no code) does not undo a test run: `same-code` tells the push gate that
the commit to push differs from the one the tests passed on only in the
graph's folder, and the gate lets it land. Second, `turn` puts an item in line
to land: one log entry pushed onto the pile, as a claim is. The line is the
claimed items whose last such entry says turn, in the order those entries
reached the pile, which is git's order and nobody's clock. A worker gets in
line before it runs the push check. When `turn` says the turn is its own, it
rebases and runs the check once, and nobody lands code under it meanwhile;
`turn-check` is how the push gate refuses a landing that marks an item done
out of turn. An item leaves the line when it is done,
released or dropped, or with `turn --leave`, which anyone may run for a
worker that is gone.

Only the claim sits on the task branch until it lands with the code: the items, their checks, their order
and their done marks stay on the shared branch, so the graph is not split in two. A claim no longer sets
the item's status in its file; an item file that still says claimed is one claimed before claims moved
to task branches, and counts as held.

Exit 0 when all is well, 1 with the reason when not, 3 when a claim was lost,
4 when `turn` put the item in line and it is not its turn yet.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "hooks"))
import project_fact  # noqa: E402

REMOTE = "origin"
DEFAULT_PILE = "landing"
GRAPH_FACT = "PROJECT_GRAPH_DIR"
GRAPH_DEFAULT = "graph"
SCOPE_FACT = "PROJECT_KORIUM_SCOPE"
CLAIMS = "claims"
# A worker's task branch, the branch that holds its claim and then its work: item-<item>.
TASK = "item-"
LOG = "log"
STATUSES = ("ready", "claimed", "waiting", "done", "dropped", "deferred")
# What the guard holds still on an item once it has landed.
FIXED = ("chapter", "check", "issue", "outcome")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
PILES = ("landing", "hotfix")
# The one line a push check writes, in the checkout's own git folder, when its tests pass.
TESTED_RECORD = "masthead-push-check-passed"
CLAIM_TRIES = 5
LOST = 3
WAIT = 4
# A turn is a log entry like any other: <stamp>-<item>-turn.txt gets in line, <stamp>-<item>-left.txt leaves it.
TURN_ENTRY = re.compile(r"\d{8}T\d{12}Z-([a-z0-9][a-z0-9-]{0,79})-(turn|left)\.txt")
PACKET_DIR = "masthead-packets"
PACKET_PARTS = ("The story and chapter", "The person's decisions", "Past failures", "Code nearby",
                "Decision record lines")


class Stop(Exception):
    """The command ends here and says why."""


class Lost(Exception):
    """Someone else holds the item."""


class Moved(Exception):
    """git refused the push because the pile moved."""


def say(line=""):
    print(line, flush=True)


def git(*args, check=True, cwd=None):
    r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)
    if check and r.returncode != 0:
        raise Stop("git {} failed: {}".format(" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r


def top(cwd=None):
    return git("rev-parse", "--show-toplevel", cwd=cwd).stdout.strip()


def graph_dir(root):
    try:
        value = project_fact.fact(GRAPH_FACT, GRAPH_DEFAULT, root)
    except Exception:
        value = GRAPH_DEFAULT
    value = (value or GRAPH_DEFAULT).strip().strip("/")
    if not value or value.startswith(".") or ".." in value.split("/"):
        return GRAPH_DEFAULT
    return value


def graph_dir_at_in(ref, cwd=None):
    """graph_dir_at, from the checkout at `cwd`."""
    r = git("show", "{}:.claude/settings.json".format(ref), check=False, cwd=cwd)
    if r.returncode != 0:
        return GRAPH_DEFAULT
    try:
        return clean_dir((json.loads(r.stdout).get("env") or {}).get(GRAPH_FACT))
    except (ValueError, AttributeError):
        return GRAPH_DEFAULT


def clean_dir(value):
    value = (value if isinstance(value, str) else "").strip().strip("/")
    if not value or value.startswith(".") or ".." in value.split("/"):
        return GRAPH_DEFAULT
    return value


def graph_dir_at(ref):
    """The graph's folder as the commit `ref` names it in its own .claude/settings.json. The guard reads the
    fact from the commits it compares, never from the checkout, so a setting changed on the side, or one no
    commit holds, cannot point the guard at an empty folder."""
    return graph_dir_at_in(ref)


def named(name, what):
    if not NAME.fullmatch(name or "") or name in (CLAIMS, LOG):
        raise Stop("{} '{}' is not a name the graph can hold: lowercase letters, digits and hyphens, "
                   "named for the work.".format(what, name))
    return name


# ------------------------------------------------------------------ reading

def read_item(text, path):
    try:
        item = json.loads(text)
    except ValueError:
        raise Stop("{} is not JSON.".format(path))
    if not isinstance(item, dict):
        raise Stop("{} is not one item.".format(path))
    return item


def item_paths(names, gdir):
    """{item name: path} for the item files among `names`, the paths of one tree."""
    found = {}
    for path in names:
        parts = path.split("/")
        base = gdir.split("/")
        if parts[:len(base)] != base:
            continue
        rest = parts[len(base):]
        if len(rest) == 2 and rest[0] != CLAIMS and rest[1].endswith(".json"):
            found.setdefault(rest[1][:-5], []).append(path)
    return found


def load(root):
    """Every item in the checkout at `root`: {name: (path, item)}."""
    gdir = graph_dir(root)
    names = []
    base = os.path.join(root, gdir)
    for folder, _dirs, files in os.walk(base):
        for leaf in files:
            names.append(os.path.relpath(os.path.join(folder, leaf), root).replace(os.sep, "/"))
    items = {}
    for name, paths in sorted(item_paths(names, gdir).items()):
        if len(paths) > 1:
            raise Stop("Two items are named '{}': {}. An item's name is its own across the graph."
                       .format(name, " and ".join(sorted(paths))))
        with open(os.path.join(root, paths[0]), encoding="utf-8") as handle:
            items[name] = (paths[0], read_item(handle.read(), paths[0]))
    return items


def standing(name, items, held=()):
    """Where an item stands: its file's status, except that an item with a task branch in `held` is claimed
    unless its file says done, dropped or deferred, and an item not yet claimed, done or dropped is waiting
    while any item it needs is not done, and ready once they all are."""
    item = items[name][1]
    status = item.get("status")
    if status in ("claimed", "done", "dropped", "deferred"):
        return status
    if name in held:
        return "claimed"
    for need in item.get("needs") or []:
        if need not in items or items[need][1].get("status") != "done":
            return "waiting"
    return "ready"


def shared_branch(root):
    """The branch the graph's files live on: `main` in a repository that ships the pull request way,
    otherwise `landing` when the remote has it, else `main`."""
    try:
        if project_fact.trusted(root) and project_fact.ships(root) == project_fact.SHIPS_PR:
            return "main"
    except Exception:
        pass
    there = git("ls-remote", "--exit-code", "--heads", REMOTE, DEFAULT_PILE, check=False, cwd=root)
    return DEFAULT_PILE if there.returncode == 0 else "main"


def fetch_shared(root, branch):
    """Fetch the shared branch's newest commit and return its remote ref."""
    ref = "refs/remotes/{}/{}".format(REMOTE, branch)
    git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/{0}:{1}".format(branch, ref), cwd=root)
    return ref


def task_ref(name):
    return "refs/remotes/{}/{}{}".format(REMOTE, TASK, name)


def held_items(root):
    """{item: who holds it} for every task branch on the remote, read as it is now. A task branch whose
    claim file is gone (the worker's hand-in replaced it) still holds its item."""
    r = git("fetch", "--quiet", "--no-tags", "--prune", REMOTE,
            "+refs/heads/{0}*:refs/remotes/{1}/{0}*".format(TASK, REMOTE), check=False, cwd=root)
    if r.returncode != 0:
        raise Stop("git cannot read the task branches on {}, so who holds what is unknown: {}".format(
            REMOTE, (r.stderr or r.stdout).strip()))
    prefix = "refs/remotes/{}/{}".format(REMOTE, TASK)
    refs = git("for-each-ref", "--format=%(refname)", prefix + "*", cwd=root).stdout.split()
    gdir = graph_dir(root)
    held = {}
    for ref in refs:
        name = ref[len(prefix):]
        if not NAME.fullmatch(name):
            continue
        who = git("show", "{}:{}/{}/{}.txt".format(ref, gdir, CLAIMS, name), check=False, cwd=root)
        held[name] = (who.stdout.strip() if who.returncode == 0 else "") or "nobody named"
    return held


def find(name, items):
    if name not in items:
        raise Stop("The graph holds no item named '{}'.".format(name))
    return items[name]


def write_item(root, path, item):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as handle:
        json.dump(item, handle, indent=1, ensure_ascii=False)
        handle.write("\n")


def log_entry(root, chapter, item, event, text):
    """One file per entry, so two sessions writing the log at once never touch the same file."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    rel = "{}/{}/{}/{}-{}-{}.txt".format(graph_dir(root), chapter, LOG, stamp, item, event)
    full = os.path.join(root, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as handle:
        handle.write(" ".join(text.split()) + "\n")
    return rel


# ----------------------------------------------------------------- commands

def needs_of(value, items, own=None):
    needs = [named(n.strip(), "The need") for n in (value or "").split(",") if n.strip()]
    for need in needs:
        if need == own:
            raise Stop("An item cannot need itself.")
        if need not in items:
            raise Stop("The graph holds no item named '{}' to need.".format(need))
    return needs


def cmd_add(args):
    root = top()
    items = load(root)
    chapter = named(args.chapter, "The chapter")
    name = named(args.item, "The item")
    later = deferred_to(chapter, items)
    if later:
        raise Stop("Chapter {} is deferred to {}, so nothing is added to it. Its items are kept; when {} starts, "
                   "its foreman runs graph.py resume {}.".format(chapter, later, later, chapter))
    if name in items:
        raise Stop("An item named '{}' is already in the graph, at {}. Name this one for its own work."
                   .format(name, items[name][0]))
    check = args.check
    if args.check_file:
        with open(args.check_file, encoding="utf-8") as handle:
            check = handle.read().strip()
    if not (check or "").strip():
        raise Stop("An item needs its check: what shows it is done.")
    if not args.issue.strip():
        raise Stop("An item names the issue its check comes from.")
    item = {"chapter": chapter, "title": args.title.strip(), "check": check.strip(), "issue": args.issue.strip()}
    needs = needs_of(args.needs, items)
    if needs:
        item["needs"] = needs
    if args.found_during:
        find(args.found_during, items)
        item["found_during"] = args.found_during
    if args.outcome:
        item["outcome"] = True
    item["status"] = "waiting" if needs else "ready"
    path = "{}/{}/{}.json".format(graph_dir(root), chapter, name)
    write_item(root, path, item)
    where = " while on {}".format(args.found_during) if args.found_during else ""
    log_entry(root, chapter, name, "added", "{} added{}: {}".format(name, where, item["title"]))
    say("Added {} ({}).".format(path, item["status"]))


def cmd_link(args):
    root = top()
    items = load(root)
    path, item = find(args.item, items)
    needs = list(item.get("needs") or [])
    for need in needs_of(args.needs, items, own=args.item):
        if need not in needs:
            needs.append(need)
    item["needs"] = needs
    if item.get("status") in ("ready", "waiting"):
        item["status"] = standing(args.item, {**items, args.item: (path, item)})
    write_item(root, path, item)
    log_entry(root, item["chapter"], args.item, "linked", "{} now needs {}.".format(args.item, ", ".join(needs)))
    say("{} needs {}.".format(args.item, ", ".join(needs)))


def deferred_to(chapter, items):
    """The milestone a chapter waits for when any of its items is deferred, or None."""
    for _path, item in items.values():
        if item.get("chapter") == chapter and item.get("status") == "deferred":
            return item.get("deferred_to") or "a later milestone"
    return None


def rows(items, chapter=None, held=()):
    for name, (_path, item) in sorted(items.items()):
        if chapter and item.get("chapter") != chapter:
            continue
        yield name, item, standing(name, items, held)


def cmd_ready(args):
    root = top()
    items = load(root)
    held = held_items(root)
    count = 0
    for name, item, status in rows(items, args.chapter, held):
        if status == "ready":
            count += 1
            say("{}\t{}\t{}\t{}".format(name, item.get("chapter", ""), item.get("issue", ""), item.get("title", "")))
    if not count:
        say("No item is ready.")


def cmd_list(args):
    root = top()
    items = load(root)
    held = held_items(root)
    for name, item, status in rows(items, args.chapter, held):
        extra = ""
        if status == "claimed":
            extra = " by " + held.get(name, holder(root, name))
        elif status == "waiting":
            extra = " on " + ", ".join(n for n in item.get("needs") or []
                                        if n not in items or items[n][1].get("status") != "done")
        elif status == "deferred":
            extra = " to " + (item.get("deferred_to") or "a later milestone")
        mark = " (outcome check)" if item.get("outcome") else ""
        say("{}\t{}{}\t{}\t{}{}".format(name, status, extra, item.get("chapter", ""), item.get("title", ""), mark))
    for chapter in sorted({i.get("chapter") for _n, i, _s in rows(items, args.chapter)}):
        outcome = [(n, s) for n, i, s in rows(items, chapter) if i.get("outcome")]
        if outcome and all(s == "done" for _n, s in outcome):
            say("Chapter {}: every outcome check is done.".format(chapter))


def claim_path(root, name):
    return "{}/{}/{}.txt".format(graph_dir(root), CLAIMS, name)


def holder(root, name):
    try:
        with open(os.path.join(root, claim_path(root, name)), encoding="utf-8") as handle:
            return handle.read().strip() or "nobody named"
    except OSError:
        return "nobody named"


def on_pile(root, pile, change):
    """Make one commit on top of the pile's newest commit and push it, with no force. `change(tree)` writes
    the files in a checkout of that commit and returns (paths, message), or None when there is nothing to
    push. Returns the commit the pile is at afterwards, and raises Moved when git refused the push because
    someone pushed first: that refusal is the lock."""
    ref = "refs/remotes/{}/{}".format(REMOTE, pile)
    git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/{0}:{1}".format(pile, ref), cwd=root)
    work = tempfile.mkdtemp(prefix="masthead-claim-")
    tree = os.path.join(work, "tree")
    try:
        git("worktree", "add", "--quiet", "--detach", tree, ref, cwd=root)
        made = change(tree)
        if made is None:
            return git("rev-parse", ref, cwd=root).stdout.strip()
        paths, message = made
        git("add", "--", *paths, cwd=tree)
        git("commit", "--quiet", "-m", message, "--", *paths, cwd=tree)
        sha = git("rev-parse", "HEAD", cwd=tree).stdout.strip()
        push = git("push", "--quiet", REMOTE, "{}:refs/heads/{}".format(sha, pile), check=False, cwd=tree)
        if push.returncode == 0:
            git("update-ref", ref, sha, cwd=root)
            return sha
        refusal = (push.stderr or push.stdout).strip()
        # Someone pushed first: git says so in one of these ways. Any other refusal (a server rule, no
        # permission, no network) is not a lost race, and trying again would only repeat it.
        if not re.search(r"\[rejected\]|non-fast-forward|fetch first|cannot lock ref", refusal):
            raise Stop("git could not push to {}, and not because someone pushed first: {}".format(pile, refusal))
        raise Moved()
    finally:
        git("worktree", "remove", "--force", tree, check=False, cwd=root)
        shutil.rmtree(work, ignore_errors=True)


def a_pile(root, pile):
    """The pile's name, checked: `landing` or `hotfix`."""
    if pile not in PILES:
        raise Stop("A pile is {}, and '{}' is neither.".format(" or ".join(PILES), pile))
    return pile


def lost_race(refusal):
    """Whether git refused a push because the ref was there first, or moved: someone pushed first."""
    return bool(re.search(r"\[rejected\]|non-fast-forward|fetch first|cannot lock ref|already exists", refusal))


def cmd_claim(args):
    """Claim an item on a task branch of its own, item-<item>, on top of the shared branch's newest commit.
    Nothing is pushed to the shared branch. git refusing the new branch is the lock."""
    root = top()
    name = named(args.item, "The item")
    worker = " ".join(args.worker.split())
    if not worker:
        raise Stop("Say who claims it: --as <your thread or session name>.")
    shared = shared_branch(root)
    ref = fetch_shared(root, shared)
    held = held_items(root)
    branch = TASK + name
    work = tempfile.mkdtemp(prefix="masthead-claim-")
    tree = os.path.join(work, "tree")
    try:
        git("worktree", "add", "--quiet", "--detach", tree, ref, cwd=root)
        items = load(tree)
        _path, item = find(name, items)
        status = standing(name, items, held)
        if status == "claimed" and held.get(name, holder(tree, name)) == worker:
            say("{} is already yours, {}: build on {}.".format(name, worker, branch))
            return
        if status == "claimed":
            raise Lost("{} is claimed by {}. Pick another item.".format(name, held.get(name, holder(tree, name))))
        if status == "deferred":
            raise Lost("{} is deferred to {}.".format(name, item.get("deferred_to") or "a later milestone"))
        if status != "ready":
            raise Lost("{} is {}, not ready. Pick another item.".format(name, status))
        claim = claim_path(tree, name)
        os.makedirs(os.path.dirname(os.path.join(tree, claim)), exist_ok=True)
        with open(os.path.join(tree, claim), "w", encoding="utf-8") as handle:
            handle.write(worker + "\n")
        entry = log_entry(tree, item["chapter"], name, "claimed", "{} claimed by {}.".format(name, worker))
        git("add", "--", claim, entry, cwd=tree)
        git("commit", "--quiet", "-m", "Claim {} for {} ({})".format(name, worker, item.get("issue", "")),
            "--", claim, entry, cwd=tree)
        sha = git("rev-parse", "HEAD", cwd=tree).stdout.strip()
        push = git("push", "--quiet", REMOTE, "{}:refs/heads/{}".format(sha, branch), check=False, cwd=tree)
        if push.returncode != 0:
            refusal = (push.stderr or push.stdout).strip()
            if not lost_race(refusal):
                raise Stop("git could not push {}, and not because another worker holds it: {}".format(
                    branch, refusal))
            # The branch was there first. When an earlier push of this same claim went through and its answer
            # was lost on the way back, the item is this worker's.
            who = held_items(root).get(name)
            if who == worker:
                say("{} is already yours, {}: build on {}.".format(name, worker, branch))
                return
            raise Lost("{} is claimed by {}. Pick another item.".format(name, who or "another worker"))
        git("update-ref", task_ref(name), sha, cwd=root)
    finally:
        git("worktree", "remove", "--force", tree, check=False, cwd=root)
        shutil.rmtree(work, ignore_errors=True)
    say("Claimed {} for {}: {} is on {}, on top of {}. Build on that branch.".format(
        name, worker, sha[:12], branch, shared))


# -------------------------------------------------------------------- turns

def turn_entries(ref, gdir, cwd=None):
    """Every turn and left entry in the commit `ref`, oldest first by when it reached this history:
    [(item, event)]. git's own order decides, so a worker's clock never does; entries one commit added
    together, or that were there when a shallow history starts, fall back to their names."""
    spec = ":(glob){}/*/{}/*".format(gdir, LOG)
    out = git("log", "--format=%x01", "--name-only", "--diff-filter=A", "--no-renames", ref, "--", spec,
              check=False, cwd=cwd)
    if out.returncode != 0:
        raise Stop("git cannot read {}: {}".format(ref, (out.stderr or out.stdout).strip()))
    found = []
    for commit in reversed(out.stdout.split("\x01")):
        for path in sorted(line for line in commit.splitlines() if line.strip()):
            match = TURN_ENTRY.fullmatch(path.rsplit("/", 1)[-1])
            if match:
                found.append((match.group(1), match.group(2)))
    return found


def line_of(entries, claimed):
    """The line to land: the items of `claimed` whose last entry says turn, in the order of that entry."""
    last = {}
    for place, (item, event) in enumerate(entries):
        last[item] = (place, event)
    return [item for item, (_place, event) in sorted(last.items(), key=lambda kv: kv[1][0])
            if event == "turn" and item in claimed]


def line_at(ref, cwd=None, held=None):
    """The line to land as the commit `ref` holds it, with who holds each item: [(item, holder)]. An item is
    held when its file says claimed, or when it has a task branch in `held` and its file does not say done,
    dropped or deferred."""
    held = held or {}
    gdir = graph_dir_at_in(ref, cwd)
    ids = tree_ids_in(ref, gdir, cwd)
    claimed = {}
    for name, paths in item_paths(sorted(ids), gdir).items():
        if len(paths) != 1:
            continue
        try:
            item = read_item(git("show", "{}:{}".format(ref, paths[0]), cwd=cwd).stdout, paths[0])
        except Stop:
            continue
        status = item.get("status")
        if status == "claimed" or (name in held and status not in ("done", "dropped", "deferred")):
            who = git("show", "{}:{}/{}/{}.txt".format(ref, gdir, CLAIMS, name), check=False, cwd=cwd)
            claimed[name] = held.get(name) or (who.stdout.strip() if who.returncode == 0 else "") or "nobody named"
    return [(item, claimed[item]) for item in line_of(turn_entries(ref, gdir, cwd), claimed)]


def nth(place):
    return {1: "first", 2: "second", 3: "third"}.get(place, "number {}".format(place))


def say_line(line, pile, name=None):
    """Says where `name` stands, or the whole line. Returns whether it is `name`'s turn."""
    if not line:
        say("Nobody is in line to land on {}.".format(pile))
        return False
    if name is None:
        for place, (item, who) in enumerate(line, 1):
            say("{}\t{}\t{}\t{}".format(place, item, who, "lands now" if place == 1 else "waits"))
        return False
    place = [item for item, _who in line].index(name) + 1
    if place == 1:
        say("It is {}'s turn to land on {}. Fetch, rebase onto origin/{}, run the push check and push."
            .format(name, pile, pile))
        return True
    say("{} is {} in line on {}. {} lands first, held by {}. Run this again when it has landed."
        .format(name, nth(place), pile, line[0][0], line[0][1]))
    return False


def cmd_turn(args):
    root = top()
    name = named(args.item, "The item")
    pile = a_pile(root, args.pile)
    reason = " ".join((args.reason or "").split())
    if args.leave and not reason:
        raise Stop("Say why it leaves the line: --reason. The reason stays in the log.")
    if not args.leave and find(name, load(root))[1].get("status") != "done":
        raise Stop("{} is not marked done in this checkout. Build it, mark it done with graph.py done, commit, "
                   "have it reviewed, then get in line.".format(name))
    state = {}
    held = held_items(root)

    def change(tree):
        items = load(tree)
        _path, item = find(name, items)
        line = line_at("HEAD", cwd=tree, held=held)
        state["line"] = line
        waiting = name in [i for i, _who in line]
        if args.leave:
            if not waiting:
                return None
            entry = log_entry(tree, item["chapter"], name, "left", "{} left the line to land: {}".format(name, reason))
            state["line"] = [(i, who) for i, who in line if i != name]
            return [entry], "Take {} out of the line to land ({})".format(name, item.get("issue", ""))
        if waiting:
            return None
        if standing(name, items, held) != "claimed":
            raise Stop("{} is {}, and only a claimed item gets in line to land.".format(
                name, standing(name, items, held)))
        entry = log_entry(tree, item["chapter"], name, "turn", "{} is in line to land.".format(name))
        state["line"] = line + [(name, held.get(name) or holder(tree, name))]
        return [entry], "Put {} in line to land ({})".format(name, item.get("issue", ""))

    for _try in range(CLAIM_TRIES):
        try:
            on_pile(root, pile, change)
        except Moved:
            say("git refused the push: {} moved. Looking again.".format(pile))
            continue
        if args.leave:
            say("{} is out of the line to land on {}.".format(name, pile))
            say_line(state["line"], pile)
            return 0
        return 0 if say_line(state["line"], pile, name) else WAIT
    raise Stop("{} moved {} times in a row. Run this again.".format(pile, CLAIM_TRIES))


def cmd_line(args):
    root = top()
    pile = a_pile(root, args.pile)
    ref = "refs/remotes/{}/{}".format(REMOTE, pile)
    git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/{0}:{1}".format(pile, ref), cwd=root)
    say_line(line_at(ref, cwd=root, held=held_items(root)), pile)


def outside_graph(old, new, cwd=None):
    """The files that differ between two commits (or trees) outside the graph's folder. The folder is the
    one `new` names; when `old` names another, the settings file that names it differs, and it is outside."""
    gdir = graph_dir_at_in(new, cwd)
    out = git("diff-tree", "-r", "-z", "--name-only", "--no-renames", old, new, check=False, cwd=cwd)
    if out.returncode != 0:
        raise Stop("git cannot compare {} with {}: {}".format(old, new, (out.stderr or out.stdout).strip()))
    # The graph holds item files (<chapter>/<item>.json), claims (claims/<item>.txt) and log entries
    # (<chapter>/log/<entry>.txt). Anything else in its folder, such as a product's graph/schema.json, is
    # not the graph's, and counts as outside it.
    def graph_file(path):
        rest = path[len(gdir) + 1:].split("/") if path.startswith(gdir + "/") else []
        return ((len(rest) == 2 and rest[1].endswith((".json", ".txt")))
                or (len(rest) == 3 and rest[1] == LOG and rest[2].endswith(".txt")))
    return sorted(path for path in out.stdout.split("\0") if path and not graph_file(path))


def carries(root, base):
    """Whether HEAD is the tree the push check last passed on with only the graph's files changed, on the same
    merge base with main. Returns (yes, why not). A commit whose tree is the tested one is not carried: the
    check said no for a reason of its own."""
    path = project_fact.git_state_path(root, TESTED_RECORD)
    try:
        with open(path or "", encoding="utf-8") as handle:
            line = handle.readline().strip()
    except OSError:
        return False, ""
    match = re.fullmatch(r"masthead push check passed 1 tree=([0-9a-f]{40,64}) base=(\S+)", line)
    if not match or match.group(2) != base:
        return False, ""
    tested = match.group(1)
    tree = git("rev-parse", "--verify", "-q", "HEAD^{tree}", check=False, cwd=root).stdout.strip()
    if not tree or tree == tested or git("cat-file", "-e", tested + "^{tree}", check=False, cwd=root).returncode:
        return False, ""
    try:
        outside = outside_graph(tested, "HEAD", cwd=root)
    except Stop:
        return False, ""
    return (False, outside_line(outside)) if outside else (True, "")


def outside_line(outside):
    return "Files outside the work graph differ: {}{}.".format(
        ", ".join(outside[:5]), " and {} more".format(len(outside) - 5) if len(outside) > 5 else "")


def cmd_carries(args):
    """For the push gate: the push check's last pass stands for HEAD (exit 0), or why not (exit 1)."""
    yes, why = carries(top(), args.base)
    if not yes:
        if why:
            say(why)
        raise SystemExit(1)


def cmd_same_code(args):
    """For the push gate: a commit that differs from a tested one only in the graph's files keeps its tests."""
    outside = outside_graph(args.old, args.new)
    if outside:
        say(outside_line(outside))
        raise SystemExit(1)
    say("Only the work graph's files differ.")


def cmd_turn_check(args):
    """For the push gate: a push that marks an item done while another item is first in line is refused.
    A push that changes only the graph's files is nobody's landing, and a push that marks nothing done is
    not ordered: work outside the graph lands when it lands, and the tests run again for whoever it passes."""
    head = args.head or "HEAD"
    ref = "refs/remotes/{}/{}".format(REMOTE, args.pile)
    if git("rev-parse", "--verify", "--quiet", ref + "^{commit}", check=False).returncode != 0:
        return
    if not outside_graph(ref, head):
        return
    try:
        held = held_items(top())
    except Stop:
        # The task branches cannot be read just now: the line is what the files on the pile say.
        held = {}
    line = line_at(ref, held=held)
    if not line:
        return
    gdir = graph_dir_at(head)
    before, after = tree_ids(ref, gdir), tree_ids(head, gdir)
    landing = []
    for name, paths in sorted(item_paths(sorted(after), gdir).items()):
        path = paths[0]
        if len(paths) != 1 or before.get(path) == after[path]:
            continue
        try:
            if read_item(blob(head, path), path).get("status") != "done":
                continue
            if path in before and read_item(blob(ref, path), path).get("status") == "done":
                continue
        except Stop:
            continue
        landing.append(name)
    first, who = line[0]
    if not landing or first in landing:
        return
    say("It is {}'s turn to land on {} (held by {}), and this push lands {}.".format(
        first, args.pile, who, ", ".join(landing)))
    waiting = [item for item, _who in line]
    for name in landing:
        if name in waiting:
            say("  {} is {} in line. Push when graph.py turn {} says it is its turn.".format(
                name, nth(waiting.index(name) + 1), name))
        else:
            say("  {} is not in line. Get in line: graph.py turn {}{}".format(
                name, name, "" if args.pile == DEFAULT_PILE else " --pile " + args.pile))
    say("A worker that is gone is taken out of the line with: graph.py turn {} --leave --reason \"...\"".format(first))
    raise SystemExit(1)


def set_status(args, status, event, text, need_reason=False, held=()):
    root = top()
    items = load(root)
    path, item = find(args.item, items)
    was = standing(args.item, items, held)
    reason = " ".join((getattr(args, "reason", None) or "").split())
    if need_reason and not reason:
        raise Stop("Say why: --reason. The reason stays in the item's file and in the log.")
    if status == "done" and was != "claimed":
        raise Stop("{} is {}, and only a claimed item is marked done.".format(args.item, was))
    if status == "dropped" and item.get("outcome"):
        raise Stop("{} is an outcome check, and an outcome check is never dropped.".format(args.item))
    if status == "ready" and was not in ("claimed", "done"):
        raise Stop("{} is {}, so there is nothing to release.".format(args.item, was))
    item["status"] = status
    if status == "dropped":
        item["dropped_reason"] = reason
    if status == "ready":
        item["status"] = standing(args.item, {**items, args.item: (path, {**item, "status": "ready"})})
    if status == "done" and args.item in held:
        carry_claim(root, args.item, item["chapter"], held[args.item])
    write_item(root, path, item)
    log_entry(root, item["chapter"], args.item, event, text.format(item=args.item, reason=reason,
                                                                   note=" ".join((getattr(args, "note", None) or "").split())))
    say("{} is {}.".format(args.item, item["status"]))
    if status == "done":
        # The item is written and logged by now. Listing what it frees is a courtesy, and a graph file that
        # cannot be read just then (a rebase in progress) must not turn a done item into a failed command.
        try:
            after = load(root)
            freed = [n for n, i, s in rows(after) if s == "ready" and args.item in (i.get("needs") or [])]
        except (Stop, OSError, ValueError):
            freed = []
        if freed:
            say("Now ready: {}.".format(", ".join(freed)))


def carry_claim(root, name, chapter, who):
    """Put the claim file and the claim's log entry in this checkout, so they land with the code, naming who
    built it, even when the hand-in started from the shared branch rather than from the claim's own commit."""
    claim = os.path.join(root, claim_path(root, name))
    if not os.path.exists(claim):
        os.makedirs(os.path.dirname(claim), exist_ok=True)
        with open(claim, "w", encoding="utf-8") as handle:
            handle.write(who + "\n")
    folder = "{}/{}/{}".format(graph_dir(root), chapter, LOG)
    listed = git("ls-tree", "-r", "--name-only", task_ref(name), "--", folder, check=False, cwd=root)
    for rel in listed.stdout.splitlines() if listed.returncode == 0 else []:
        if not rel.endswith("-{}-claimed.txt".format(name)) or os.path.exists(os.path.join(root, rel)):
            continue
        entry = git("show", "{}:{}".format(task_ref(name), rel), check=False, cwd=root)
        if entry.returncode == 0:
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w", encoding="utf-8") as handle:
                handle.write(entry.stdout)


def unlanded(root, name, shared_ref):
    """The files the task branch of `name` changes, beyond its claim and log entries, that the shared branch
    does not hold as the branch has them: work handed in or pushed that has not landed."""
    tip = task_ref(name)
    base = git("merge-base", tip, shared_ref, check=False, cwd=root).stdout.strip()
    if not base:
        return []
    changed = git("diff-tree", "-r", "-z", "--name-only", "--no-renames", base, tip, cwd=root).stdout.split("\0")
    gdir = graph_dir(root)
    claim = claim_path(root, name)
    rest = [path for path in changed if path and path != claim
            and not (path.startswith(gdir + "/") and "/{}/".format(LOG) in path)]
    if not rest:
        return []
    differs = git("diff", "--name-only", "-z", tip, shared_ref, "--", *rest, cwd=root).stdout.split("\0")
    return sorted(path for path in differs if path)


def cmd_done(args):
    root = top()
    set_status(args, "done", "done", "{item} done. {note}", held=held_items(root))


def cmd_release(args):
    """Give an item up: its task branch goes from the remote, so it is ready again for every worker. An item
    whose file on this checkout says claimed or done (a claim from before task branches, or an item a red
    batch sends back) is set back in the file too, and that change lands like any other."""
    root = top()
    name = named(args.item, "The item")
    reason = " ".join((args.reason or "").split())
    if not reason:
        raise Stop("Say why: --reason. The foreman reads it, and the log keeps it when the graph's files land.")
    items = load(root)
    find(name, items)
    held = held_items(root)
    in_file = items[name][1].get("status") in ("claimed", "done")
    if name not in held and not in_file:
        raise Stop("{} is {}, so there is nothing to release.".format(name, standing(name, items, held)))
    if name in held and not args.discard:
        work = unlanded(root, name, fetch_shared(root, shared_branch(root)))
        if work:
            raise Stop("{}{} holds work that has not landed: {}{}. If its worker handed it in, wait for the "
                       "landing; Landfall or the pull request still needs that branch. To throw the work away, "
                       "release with --discard.".format(TASK, name, ", ".join(work[:5]),
                                                        " and {} more".format(len(work) - 5) if len(work) > 5 else ""))
    if name in held:
        gone = git("push", "--quiet", REMOTE, "--delete", TASK + name, check=False, cwd=root)
        if gone.returncode != 0 and not re.search(r"remote ref does not exist", gone.stderr or ""):
            raise Stop("git could not remove {} from {}: {}".format(TASK + name, REMOTE,
                                                                    (gone.stderr or gone.stdout).strip()))
        git("update-ref", "-d", task_ref(name), check=False, cwd=root)
        say("{}{} is gone from {}, so nobody holds {}. Reason: {}".format(TASK, name, REMOTE, name, reason))
    if in_file:
        set_status(args, "ready", "released", "{item} released: {reason}", need_reason=True)
        say("Commit the graph's files and land them, so every worker sees {} back on the list.".format(name))
    else:
        say("{} is ready again.".format(name))


def cmd_drop(args):
    set_status(args, "dropped", "dropped", "{item} dropped: {reason}", need_reason=True)


def cmd_asked(args):
    """A worker that waits on the person says so in the log, the moment it waits. The log is the record:
    the guard keeps every entry, so a wait that happened stays counted."""
    root = top()
    _path, item = find(args.item, load(root))
    question = " ".join(args.question.split())
    if not question:
        raise Stop("Say what the item waits on: --question.")
    log_entry(root, item["chapter"], args.item, "asked", "{} waits on the person: {}".format(args.item, question))
    say("Logged. Set the chapter's issue to Needs Human now, and send the question to your foreman.")


def on_pile_tries(root, pile, change, what):
    """on_pile, tried again while git refuses the push because someone pushed first."""
    for _try in range(CLAIM_TRIES):
        try:
            return on_pile(root, pile, change)
        except Moved:
            say("git refused the push: {} moved. Looking again.".format(pile))
    raise Stop("{} moved {} times in a row while {}. Run this again.".format(pile, CLAIM_TRIES, what))


def cmd_defer(args):
    """The person moved the chapter's issue to a later milestone: every item of it not done or dropped is
    kept and waits for that milestone. It reads and lands on the pile's newest commit, as a claim does, so
    an item a worker claimed a moment ago is seen as held, and a held item is refused."""
    root = top()
    chapter = named(args.chapter, "The chapter")
    later = " ".join(args.to.split())
    reason = " ".join(args.reason.split())
    if not later:
        raise Stop("Say which milestone the chapter waits for: --to.")
    if not reason:
        raise Stop("Say why: --reason, in the person's words. It stays in each item's file and in the log.")
    pile = a_pile(root, args.pile)
    moved = []
    branches = held_items(root)

    def change(tree):
        items = load(tree)
        names = [n for n, _i, _s in rows(items, chapter)]
        if not names:
            raise Stop("The graph holds no item in chapter {}.".format(chapter))
        held = [n for n, _i, s in rows(items, chapter, branches) if s == "claimed"]
        if held:
            raise Stop("Chapter {} is not deferred: {}. Its worker finishes or releases it first.".format(
                chapter, "; ".join("{} is held by {}".format(n, branches.get(n, holder(tree, n))) for n in held)))
        del moved[:]
        paths = []
        for name in names:
            path, item = items[name]
            if item.get("status") in ("done", "dropped"):
                continue
            item.update(status="deferred", deferred_to=later, deferred_reason=reason)
            write_item(tree, path, item)
            paths += [path, log_entry(tree, chapter, name, "deferred",
                                      "{} deferred to {}: {}".format(name, later, reason))]
            moved.append(name)
        if not moved:
            raise Stop("Every item of chapter {} is done or dropped, so there is nothing to defer.".format(chapter))
        return paths, "Defer {} to {} ({})".format(chapter, later, items[names[0]][1].get("issue", ""))

    sha = on_pile_tries(root, pile, change, "{} was being deferred".format(chapter))
    say("Deferred to {}: {}. {} is on {}.".format(later, ", ".join(moved), sha[:12], pile))


def cmd_resume(args):
    """The later milestone has started: each deferred item of the chapter goes back to ready, or waiting.
    It lands on the pile's newest commit, as defer does."""
    root = top()
    chapter = named(args.chapter, "The chapter")
    pile = a_pile(root, args.pile)
    back = []

    def change(tree):
        items = load(tree)
        names = [n for n, _i, s in rows(items, chapter) if s == "deferred"]
        if not names:
            raise Stop("No item of chapter {} is deferred.".format(chapter))
        for name in names:
            path, item = items[name]
            for field in ("deferred_to", "deferred_reason"):
                item.pop(field, None)
            item["status"] = "ready"
        del back[:]
        paths = []
        for name in names:
            path, item = items[name]
            item["status"] = standing(name, items)
            write_item(tree, path, item)
            paths += [path, log_entry(tree, chapter, name, "resumed", "{} resumed, {}.".format(name, item["status"]))]
            back.append("{} is {}".format(name, item["status"]))
        return paths, "Resume {} ({})".format(chapter, items[names[0]][1].get("issue", ""))

    sha = on_pile_tries(root, pile, change, "{} was being resumed".format(chapter))
    say("Resumed: {}. {} is on {}.".format("; ".join(back), sha[:12], pile))


def cmd_log(args):
    root = top()
    gdir = os.path.join(root, graph_dir(root))
    entries = []
    for chapter in sorted(os.listdir(gdir)) if os.path.isdir(gdir) else []:
        if args.chapter and chapter != args.chapter:
            continue
        folder = os.path.join(gdir, chapter, LOG)
        if os.path.isdir(folder):
            entries += [(leaf, os.path.join(folder, leaf)) for leaf in os.listdir(folder)]
    for leaf, full in sorted(entries):
        with open(full, encoding="utf-8") as handle:
            say("{}  {}".format(leaf[:16], handle.read().strip()))


# ------------------------------------------------------------------- packet

def packet_path(root, name):
    folder = project_fact.git_state_path(root, PACKET_DIR)
    if not folder:
        raise Stop("This is not a git checkout, so there is nowhere outside git to keep a packet.")
    return os.path.join(folder, name + ".md")


def chapter_scope(root, chapter):
    try:
        prefix = project_fact.fact(SCOPE_FACT, None, root)
    except Exception:
        prefix = None
    prefix = (prefix or os.path.basename(root)).strip(".")
    prefix = re.sub(r"[^A-Za-z0-9_.-]", "_", prefix) or "work"
    return "{}.chapters.{}".format(prefix, chapter)


def cmd_packet(args):
    root = top()
    items = load(root)
    _path, item = find(args.item, items)
    path = packet_path(root, args.item)
    scope = chapter_scope(root, item["chapter"])
    about = "{}: {}".format(item.get("title", args.item), item.get("check", ""))
    say("Packet for {} ({}, {}).".format(args.item, item["chapter"], item.get("issue", "")))
    say("Write it to {}".format(path))
    say("That file is inside git's own folder, so no commit can hold it. A packet holds memory content and")
    say("never goes into git. Give it these five headings, each with what its search or file returned:")
    say("")
    say("## {}".format(PACKET_PARTS[0]))
    say("  The story file and the chapter in the repository. Until chapters exist, issue {} with every".format(
        item.get("issue", "")))
    say("  comment, and its Given/When/Then, which is this item's check and stays as written.")
    say("## {}".format(PACKET_PARTS[1]))
    say("  agent_search  query: {!r}  stance: \"position\"  limit: 10".format(about))
    say("## {}".format(PACKET_PARTS[2]))
    say("  agent_search  query: {!r}  thought_type: [\"lesson\", \"correction\"]  limit: 5".format(about))
    say("  No scope: a lesson from one chapter often applies to another.")
    say("## {}".format(PACKET_PARTS[3]))
    say("  code_locate  query: {!r}  with the repo value from CLAUDE.md, then code_links on each hit you".format(
        item.get("title", args.item)))
    say("  will read or change: what calls it and what it calls.")
    say("## {}".format(PACKET_PARTS[4]))
    say("  The lines of the decision record the issue links that bear on this item, with their section names.")
    say("")
    say("Save this session's lessons under the Korium scope {}".format(scope))
    say("Then run: graph.py packet-check {}".format(args.item))


def cmd_packet_check(args):
    root = top()
    find(args.item, load(root))
    path = packet_path(root, args.item)
    if not os.path.isfile(path):
        raise Stop("No packet for {} at {}. Build it: graph.py packet {}".format(args.item, path, args.item))
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    sections = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    missing = [part for part in PACKET_PARTS if not "".join(sections.get(part, [])).strip()]
    if missing:
        raise Stop("The packet for {} is missing or empty under: {}. When a search found nothing, say so under "
                   "its heading with the query you ran.".format(args.item, ", ".join(missing)))
    gitdir = git("rev-parse", "--absolute-git-dir", cwd=root).stdout.strip()
    if os.path.commonpath([os.path.realpath(path), os.path.realpath(gitdir)]) != os.path.realpath(gitdir):
        raise Stop("The packet at {} is not inside git's own folder, so a commit could hold it.".format(path))
    say("The packet for {} holds its five parts, and it is outside what git can commit.".format(args.item))


# -------------------------------------------------------------------- guard

def tree_ids(ref, gdir):
    """{path: blob id} for every file under the graph's folder in the commit `ref`."""
    return tree_ids_in(ref, gdir)


def tree_ids_in(ref, gdir, cwd=None):
    r = git("ls-tree", "-r", "-z", ref, "--", gdir, check=False, cwd=cwd)
    if r.returncode != 0:
        raise Stop("git cannot read {}: {}".format(ref, (r.stderr or r.stdout).strip()))
    ids = {}
    for line in r.stdout.split("\0"):
        if line:
            meta, path = line.split("\t", 1)
            ids[path] = meta.split()[2]
    return ids


def blob(ref, path):
    return git("show", "{}:{}".format(ref, path)).stdout


def same(old, new):
    """Whether a fixed field is unchanged, to the letter: true and 1 are equal in Python and not here."""
    return json.dumps(old, sort_keys=True) == json.dumps(new, sort_keys=True)


def guard(base, head, root=None):
    """What `head` changes in the graph against `base` that no agent may change, as a list of lines. The
    graph's folder is the one each commit names, so both are held when a change moves it."""
    refused = []
    for gdir in sorted({graph_dir_at(base), graph_dir_at(head)}):
        refused += guard_dir(base, head, gdir)
    return refused


def guard_dir(base, head, gdir):
    before = tree_ids(base, gdir)
    after = tree_ids(head, gdir)
    refused = []
    for path in before:
        if path not in after:
            if path.endswith(".json"):
                refused.append("{} is gone. An item is never deleted or renamed, only marked dropped with a reason."
                               .format(path))
            else:
                refused.append("{} is gone. The progress log and the claims are the record, and nothing is "
                               "taken out of them.".format(path))
    old_items = item_paths(before, gdir)
    for name, paths in sorted(item_paths(sorted(after), gdir).items()):
        if len(paths) > 1:
            refused.append("Two items are named '{}': {}.".format(name, " and ".join(sorted(paths))))
            continue
        path = paths[0]
        if before.get(path) == after[path]:
            continue
        try:
            item = read_item(blob(head, path), path)
        except Stop as stop:
            refused.append(str(stop))
            continue
        if item.get("status") not in STATUSES:
            refused.append("{} has the status {!r}; an item is one of {}.".format(path, item.get("status"),
                                                                              ", ".join(STATUSES)))
        if not str(item.get("check") or "").strip() or not str(item.get("issue") or "").strip():
            refused.append("{} needs a check and the issue it comes from.".format(path))
        if "outcome" in item and item["outcome"] is not True:
            refused.append("{} marks outcome as {!r}; an outcome check says true, and any other item leaves "
                           "the mark out.".format(path, item["outcome"]))
        if item.get("status") == "dropped":
            if item.get("outcome"):
                refused.append("{} is an outcome check and is marked dropped. An outcome check is never dropped."
                               .format(path))
            elif not str(item.get("dropped_reason") or "").strip():
                refused.append("{} is marked dropped with no reason.".format(path))
        if item.get("status") == "deferred" and not str(item.get("deferred_to") or "").strip():
            refused.append("{} is marked deferred with no milestone it waits for.".format(path))
        if path not in before or name not in old_items:
            continue
        try:
            old = read_item(blob(base, path), path)
        except Stop:
            continue
        for field in FIXED:
            if not same(old.get(field), item.get(field)):
                refused.append("{} changes its {}. What passing means stays as it landed: drop the item with a "
                               "reason and add a new one, or ask the person.".format(path, field))
    for path in sorted(after):
        if "/{}/".format(LOG) in path and path in before and before[path] != after[path]:
            refused.append("{} is a log entry that landed, and it was rewritten.".format(path))
    return refused


def cmd_guard(args):
    root = top()
    head = args.head or "HEAD"
    # Compare with where `head` left the base, not with the base's newest commit: what other workers landed
    # since is not on this branch yet, and it is not gone. A history with several such points is held to
    # each of them, and one with none (a shallow clone) is held to the base itself.
    forks = git("merge-base", "--all", args.base, head, check=False).stdout.split() or [args.base]
    refused = []
    for fork in forks:
        refused += [line for line in guard(fork, head, root) if line not in refused]
    if refused:
        say("The work graph refuses this change ({} against {}):".format(head, args.base))
        for line in refused:
            say("  " + line)
        say("So an agent cannot make work pass by changing what passing means.")
        raise SystemExit(1)
    say("The work graph is in order ({} against {}).".format(head, args.base))


def main(argv):
    parser = argparse.ArgumentParser(prog="graph.py", description="The work graph (see the top of this file).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add")
    p.add_argument("chapter")
    p.add_argument("item")
    p.add_argument("--title", required=True)
    p.add_argument("--check", default="")
    p.add_argument("--check-file")
    p.add_argument("--issue", required=True)
    p.add_argument("--needs", default="")
    p.add_argument("--found-during")
    p.add_argument("--outcome", action="store_true")
    p.set_defaults(run=cmd_add)
    p = sub.add_parser("link")
    p.add_argument("item")
    p.add_argument("--needs", required=True)
    p.set_defaults(run=cmd_link)
    for name, run in (("ready", cmd_ready), ("list", cmd_list), ("log", cmd_log)):
        p = sub.add_parser(name)
        p.add_argument("chapter", nargs="?")
        p.set_defaults(run=run)
    p = sub.add_parser("claim")
    p.add_argument("item")
    p.add_argument("--as", dest="worker", required=True)
    p.set_defaults(run=cmd_claim)
    p = sub.add_parser("done")
    p.add_argument("item")
    p.add_argument("--note", default="")
    p.set_defaults(run=cmd_done)
    for name, run in (("release", cmd_release), ("drop", cmd_drop)):
        p = sub.add_parser(name)
        p.add_argument("item")
        p.add_argument("--reason", default="")
        if name == "release":
            p.add_argument("--discard", action="store_true")
        p.set_defaults(run=run)
    p = sub.add_parser("defer")
    p.add_argument("chapter")
    p.add_argument("--to", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--pile", default=DEFAULT_PILE)
    p.set_defaults(run=cmd_defer)
    p = sub.add_parser("resume")
    p.add_argument("chapter")
    p.add_argument("--pile", default=DEFAULT_PILE)
    p.set_defaults(run=cmd_resume)
    p = sub.add_parser("asked")
    p.add_argument("item")
    p.add_argument("--question", required=True)
    p.set_defaults(run=cmd_asked)
    for name, run in (("packet", cmd_packet), ("packet-check", cmd_packet_check)):
        p = sub.add_parser(name)
        p.add_argument("item")
        p.set_defaults(run=run)
    p = sub.add_parser("guard")
    p.add_argument("--base", required=True)
    p.add_argument("--head")
    p.set_defaults(run=cmd_guard)
    p = sub.add_parser("turn")
    p.add_argument("item")
    p.add_argument("--pile", default=DEFAULT_PILE)
    p.add_argument("--leave", action="store_true")
    p.add_argument("--reason", default="")
    p.set_defaults(run=cmd_turn)
    p = sub.add_parser("line")
    p.add_argument("--pile", default=DEFAULT_PILE)
    p.set_defaults(run=cmd_line)
    p = sub.add_parser("same-code")
    p.add_argument("old")
    p.add_argument("new")
    p.set_defaults(run=cmd_same_code)
    p = sub.add_parser("carries")
    p.add_argument("--base", required=True)
    p.set_defaults(run=cmd_carries)
    p = sub.add_parser("turn-check")
    p.add_argument("--pile", required=True)
    p.add_argument("--head")
    p.set_defaults(run=cmd_turn_check)
    args = parser.parse_args(argv)
    try:
        return args.run(args) or 0
    except Lost as lost:
        say(str(lost))
        return LOST
    except Stop as stop:
        say(str(stop))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
