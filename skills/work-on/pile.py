#!/usr/bin/env python3
"""Piles: where unfinished work waits, so that `landing` holds only whole things (INFRA-373).

Robert, November 29, 2026: landing holds only whole things, because whatever
lands ships when it is proven. A milestone builds on a pile of its own and
lands in one move when its last issue is done. A standalone issue, a fix
included, has a pile of its own too and lands alone.

A pile is a branch, `pile/<name>/<n>`. Its first commit is its record,
`.claude/piles/<name>.json`, which names the issues it is for and whether the
project is continuously deployed. Workers add their commits to it with a
plain push of their own, so the push check reads it like any other push.
Nothing of it reaches `landing` until `land` finds it whole.

    pile.py open <name> --issue KEY [--issue KEY ...] [--not-cd]
    pile.py current <name>       the branch a worker rebases onto and adds to
    pile.py add <name>           check HEAD holds the pile, and print the plain push that adds it
    pile.py land <name> [--go]   land the whole pile on landing, in one move
    pile.py catch-up [<name>]    rebuild every pile main has moved under
    pile.py list

When main moves, a pile that does not hold the new main catches up by itself
(Robert, December 2, 2026, Korium 88d76698 and 1d25f459). `catch-up` builds a
fresh branch, `pile/<name>/<n+1>`, from the new main and carries each commit
across. A commit that no longer fits is left behind with every later commit of
the same item, and that item goes back to ready in the work graph, where a
worker claims it and builds it again against the same fixed check. The old
branch is never touched: it stays as the record, so nothing is force-pushed.

A commit says which graph item it belongs to with a trailer, `Item: <name>`.
A commit with no trailer belongs to its issue, and a conflict sends every
claimed or done item of that issue back.

`land` refuses a pile that is not whole: an issue of the record with no commit
on the pile, a commit of an issue the record does not name, a graph item of
one of its issues that is neither done nor dropped, or a pile that does not
hold what `landing` holds. A pile marked not continuously deployed lands only
with `--go`, which the foreman passes on the person's word.

Exit 0 when all is well, 1 with the reason when not.
"""
import argparse
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(PLUGIN, "hooks"))
import project_fact  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# A commit's issue is read the way the go reads it, so the two cannot disagree on whose a commit is.
go = _load("batch_go", os.path.join(HERE, "batch-go.py"))
graph = go.graph

REMOTE = "origin"
MAIN = "main"
LANDING = "landing"
PREFIX = "pile"
RECORDS = ".claude/piles"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
ITEM_TRAILER = re.compile(r"^Item:\s*([a-z0-9][a-z0-9-]{0,79})\s*$", re.M)
# The pile's own commits, which open it and catch it up, carry this trailer and are nobody's work.
OWN_TRAILER = re.compile(r"^Pile:\s*\S+\s*$", re.M)
# The name a catch-up's own commits carry when the machine that runs it has none set.
MACHINE = ("Masthead pile catch-up", "masthead@users.noreply.github.com")


class Stop(Exception):
    """The command ends here and says why."""


def say(line=""):
    print(line, flush=True)


def git(*args, check=True, cwd=None, env=None):
    r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd, env=env)
    if check and r.returncode != 0:
        raise Stop("git {} failed: {}".format(" ".join(args[:2]), (r.stderr or r.stdout).strip()))
    return r


def named(name):
    if not NAME.fullmatch(name or ""):
        raise Stop("'{}' is not a name a pile can have: lowercase letters, digits and hyphens, named for the "
                   "milestone or the issue.".format(name))
    return name


def tracking(branch):
    return "refs/remotes/{}/{}".format(REMOTE, branch)


def rev(ref, cwd=None):
    r = git("rev-parse", "--verify", "-q", ref + "^{commit}", check=False, cwd=cwd)
    return r.stdout.strip() if r.returncode == 0 else None


def is_ancestor(a, b, cwd=None):
    return git("merge-base", "--is-ancestor", a, b, check=False, cwd=cwd).returncode == 0


def fetch(*branches):
    """Read the named branches from GitHub. A branch GitHub does not have is left out, and said so."""
    have = []
    for branch in branches:
        r = git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/{0}:{1}".format(branch, tracking(branch)),
                check=False)
        if r.returncode == 0:
            have.append(branch)
    return have


def generations(name=None):
    """{pile name: [n, ...]} for every pile branch GitHub holds, or for one pile."""
    pattern = "refs/heads/{}/{}/*".format(PREFIX, name or "*")
    r = git("ls-remote", "--heads", REMOTE, pattern, check=False)
    if r.returncode != 0:
        raise Stop("Could not read the piles from GitHub: {}".format((r.stderr or r.stdout).strip()))
    found = {}
    for line in r.stdout.splitlines():
        ref = line.split("\t", 1)[-1]
        m = re.fullmatch(r"refs/heads/{}/([a-z0-9][a-z0-9-]*)/(\d+)".format(PREFIX), ref)
        if m:
            found.setdefault(m.group(1), []).append(int(m.group(2)))
    return {key: sorted(value) for key, value in found.items()}


def branch_of(name, n):
    return "{}/{}/{}".format(PREFIX, name, n)


def current(name):
    """The pile's newest branch, or Stop when GitHub holds no such pile."""
    found = generations(name).get(name)
    if not found:
        raise Stop("GitHub holds no pile named '{}'. The foreman opens one with pile.py open.".format(name))
    return branch_of(name, found[-1])


def record_path(name):
    return "{}/{}.json".format(RECORDS, name)


def record_at(ref, name, cwd=None):
    r = git("show", "{}:{}".format(ref, record_path(name)), check=False, cwd=cwd)
    if r.returncode != 0:
        return None
    try:
        record = json.loads(r.stdout)
    except ValueError:
        return None
    return record if isinstance(record, dict) and isinstance(record.get("issues"), list) else None


class Tree:
    """A throwaway checkout of one commit, so a pile is built with no change to the caller's own."""

    def __init__(self, root, ref):
        self.root = root
        self.work = tempfile.mkdtemp(prefix="masthead-pile-")
        self.path = os.path.join(self.work, "tree")
        git("worktree", "add", "--quiet", "--detach", self.path, ref, cwd=root)

    def __enter__(self):
        return self.path

    def __exit__(self, *_exc):
        git("worktree", "remove", "--force", self.path, check=False, cwd=self.root)
        shutil.rmtree(self.work, ignore_errors=True)


def identity(cwd):
    """The -c flags that give a commit an author where the machine has none, as a GitHub runner does not."""
    flags = []
    for key, value in (("user.name", MACHINE[0]), ("user.email", MACHINE[1])):
        if not git("config", key, check=False, cwd=cwd).stdout.strip():
            flags += ["-c", "{}={}".format(key, value)]
    return flags


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=1, ensure_ascii=False)
        handle.write("\n")


def top():
    try:
        return project_fact.repo_root(None, os.getcwd())
    except project_fact.RepoUnclear as unclear:
        raise Stop(str(unclear))


# ------------------------------------------------------------------- open

def cmd_open(args):
    root = top()
    name = named(args.name)
    keys = go.keys_of(args.issue or [])
    if generations(name).get(name):
        raise Stop("A pile named '{}' is already open, at {}/{}.".format(name, REMOTE, current(name)))
    # A pile starts from landing, which is main once its batch has run, so a fix for a red batch starts
    # on top of what it fixes.
    if LANDING not in fetch(LANDING):
        raise Stop("GitHub has no {} branch, so there is nothing to start a pile from.".format(LANDING))
    branch = branch_of(name, 1)
    with Tree(root, tracking(LANDING)) as tree:
        if os.path.exists(os.path.join(tree, record_path(name))):
            raise Stop("{} is already on {}: a pile of that name has landed. Pick another name."
                       .format(record_path(name), LANDING))
        write_json(os.path.join(tree, record_path(name)), {
            "name": name, "issues": keys, "cd": not args.not_cd,
            "opened": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")})
        git("add", "--", record_path(name), cwd=tree)
        git(*identity(tree), "commit", "--quiet", "-m", "Open the pile {} ({})\n\nPile: {}".format(name, keys[0], name), cwd=tree)
        push = git("push", "--quiet", REMOTE, "HEAD:refs/heads/{}".format(branch), check=False, cwd=tree)
        if push.returncode != 0:
            raise Stop("GitHub refused the new pile: {}".format((push.stderr or push.stdout).strip()))
    fetch(branch)
    say("Opened {}/{} for {}{}.".format(REMOTE, branch, " ".join(keys),
                                       "" if not args.not_cd else ", not continuously deployed: it lands on the "
                                                                  "person's go"))
    say("Workers start from it, claim onto it (graph.py claim --pile {0}) and add to it (pile.py add {1}, then the push it prints)."
        .format(branch, name))


# ---------------------------------------------------------------- current

def cmd_current(args):
    top()
    branch = current(named(args.name))
    fetch(branch)
    say("{}/{}".format(REMOTE, branch))


# -------------------------------------------------------------------- add

def cmd_add(args):
    top()
    name = named(args.name)
    branch = current(name)
    fetch(branch)
    head = rev("HEAD")
    if not is_ancestor(tracking(branch), head):
        raise Stop("Your branch does not hold what {0}/{1} holds: the pile moved, or it caught up with main onto a "
                   "fresh branch. Rebase onto {0}/{1}, then add again."
                   .format(REMOTE, branch))
    # The worker makes the push itself, so the push check and the gates on a push read it like any other.
    say("{} holds {}/{}. Add it with a plain push, never forced; nothing of it is on {} until the pile is whole:"
        .format(head[:9], REMOTE, branch, LANDING))
    say("    git push {} HEAD:{}".format(REMOTE, branch))


# ------------------------------------------------------------------- land

def commits_past(base, head, pattern, cwd=None):
    """[(sha, subject, issue, item)] for each commit of `head` past `base` that is not a merge, oldest first."""
    out = git("log", "--reverse", "--no-merges", "--format=%H%x1f%s%x1f%B%x1e", "{}..{}".format(base, head),
              cwd=cwd).stdout
    found = []
    for entry in out.split("\x1e"):
        if "\x1f" not in entry:
            continue
        sha, subject, body = entry.split("\x1f", 2)
        trailer = ITEM_TRAILER.findall(body)
        found.append((sha.strip(), subject.strip(), go.owner(body, pattern), trailer[-1] if trailer else None))
    return found


def own_commits(base, head):
    """The commits of `head` past `base` that pile.py itself made."""
    out = git("log", "--format=%H%x1f%B%x1e", "{}..{}".format(base, head)).stdout
    return {entry.split("\x1f", 1)[0].strip() for entry in out.split("\x1e")
            if "\x1f" in entry and OWN_TRAILER.search(entry.split("\x1f", 1)[1])}


def records_past(base, head, name):
    """Every state the pile's record has had past `base`, newest first, so a commit on the pile cannot take back
    what an earlier one said."""
    shas = git("log", "--format=%H", "{}..{}".format(base, head), "--", record_path(name)).stdout.split()
    return [r for r in (record_at(sha, name) for sha in shas) if r is not None]


def unfinished(root, head, keys):
    """The graph items of the pile's issues that are neither done nor dropped at `head`, as lines."""
    with Tree(root, head) as tree:
        try:
            items = graph.load(tree)
        except graph.Stop as stop:
            raise Stop("The work graph on the pile cannot be read: {}".format(stop))
        lines = []
        for name, (_path, item) in sorted(items.items()):
            if str(item.get("issue") or "").upper() not in keys:
                continue
            status = graph.standing(name, items)
            if status not in ("done", "dropped"):
                lines.append("{} ({}) is {}".format(name, item.get("issue"), status))
        return lines


def late_work(record, head):
    """Why work is still on the branch the pile caught up from, as lines: a push that reached the old branch after
    the catch-up read it is on no branch that lands, until the same change is on the pile's current branch."""
    caught = [c for c in record.get("caught_up") or [] if isinstance(c, dict) and c.get("head") and c.get("from")]
    if not caught:
        return []
    last = caught[-1]
    if last["from"] not in fetch(last["from"]):
        return []
    now = rev(tracking(last["from"]))
    if now == last["head"]:
        return []
    # git cherry marks with "+" each late commit whose change the pile's head does not hold.
    missing = [line for line in git("cherry", head, now, last["head"], check=False).stdout.splitlines()
               if line.startswith("+")]
    if not missing and is_ancestor(last["head"], now):
        return []
    return ["{0}/{1} gained work after the pile caught up from it ({2} then, {3} now). Rebase that work onto the "
            "pile's current branch and add it again.".format(REMOTE, last["from"], last["head"][:9], now[:9])]


def whole(root, name, branch, head, record):
    """Why the pile is not whole, as lines; none when it may land."""
    # Every issue the record has ever named, so taking one out of the record does not make the pile whole.
    keys = []
    for state in [record] + records_past(tracking(LANDING), head, name):
        keys += [k for k in (str(k).upper() for k in state["issues"]) if k not in keys]
    pattern = go.key_pattern(keys, project_fact.linear_team(root))
    own = own_commits(tracking(LANDING), head)
    # The commits that opened the pile and caught it up carry an issue's key and are not that issue's work.
    commits = [c for c in commits_past(tracking(LANDING), head, pattern) if c[0] not in own]
    refused = []
    strays = [(sha, subject, issue) for sha, subject, issue, _ in commits if issue not in keys]
    for sha, subject, issue in strays:
        refused.append("{} {} belongs to {}, which the pile's record does not name.".format(
            sha[:9], subject, issue or "no issue"))
    for key in keys:
        if not any(issue == key for _, _, issue, _ in commits):
            refused.append("Nothing on the pile for {}: it is not done.".format(key))
    refused += late_work(record, head)
    refused += ["Graph item {}.".format(line) for line in unfinished(root, head, keys)]
    try:
        refused += graph.guard(tracking(LANDING), head, root)
    except graph.Stop as stop:
        refused.append("The work graph cannot be read: {}".format(stop))
    return refused


def cmd_land(args):
    root = top()
    name = named(args.name)
    branch = current(name)
    have = fetch(MAIN, LANDING, branch)
    if LANDING not in have:
        raise Stop("GitHub has no {} branch, so there is nowhere to land.".format(LANDING))
    head = rev(tracking(branch))
    record = record_at(head, name)
    if record is None:
        raise Stop("{}/{} holds no record, {}, so it is not a pile pile.py opened and nothing lands."
                   .format(REMOTE, branch, record_path(name)))
    if is_ancestor(head, tracking(LANDING)):
        say("{} is already on {}; nothing to land.".format(name, LANDING))
        return
    if not is_ancestor(tracking(LANDING), head):
        raise Stop("{0} holds work the pile {1} does not, so landing it would drop that work and nothing lands. "
                   "A pile catches up by itself when main moves (pile.py catch-up {1}); land again once it has."
                   .format(LANDING.capitalize(), name))
    refused = whole(root, name, branch, head, record)
    if refused:
        raise Stop("\n".join(["The pile {} is not whole, so nothing of it reaches {}:".format(name, LANDING)]
                             + ["  " + line for line in refused]))
    # Once a pile has been marked as not continuously deployed, no later commit on it takes the mark back.
    states = [record] + records_past(tracking(LANDING), head, name)
    if any(state.get("cd") is not True for state in states) and not args.go:
        raise Stop("The pile {} is whole, but its project is not continuously deployed: it lands on the person's go. "
                   "When the person has said go, land it with --go.".format(name))
    push = git("push", "--quiet", REMOTE, "{}:refs/heads/{}".format(head, LANDING), check=False)
    if push.returncode != 0:
        raise Stop("GitHub refused the landing: {}\n{} moved; the pile catches up when main does, then land again."
                   .format((push.stderr or push.stdout).strip(), LANDING.capitalize()))
    say("Landed the pile {} on {} in one move, at {}: {}.".format(name, LANDING, head[:9], " ".join(record["issues"])))


# --------------------------------------------------------------- catch-up

def conflicted(tree):
    return bool(git("diff", "--name-only", "--diff-filter=U", cwd=tree).stdout.strip())


def carry(tree, commits, flags):
    """Cherry-pick each commit onto the tree. Returns (carried, left): what came across, and what did not,
    each left commit with why. A commit that conflicts is left behind with every later commit of its item."""
    carried, left, gone = [], [], {}
    for sha, subject, issue, item in commits:
        key = ("item", item) if item else (("issue", issue) if issue else ("commit", sha))
        if key in gone:
            left.append({"commit": sha, "subject": subject, "issue": issue, "item": item,
                         "why": "follows {}, which no longer fits".format(gone[key][:9])})
            continue
        pick = git(*flags, "cherry-pick", "--allow-empty", sha, check=False, cwd=tree)
        if pick.returncode == 0:
            carried.append(sha)
            continue
        if conflicted(tree):
            git("cherry-pick", "--abort", check=False, cwd=tree)
            gone[key] = sha
            left.append({"commit": sha, "subject": subject, "issue": issue, "item": item,
                         "why": "conflicts with main"})
            continue
        # Nothing left to commit: main already holds this change.
        if git("cherry-pick", "--skip", check=False, cwd=tree).returncode != 0:
            git("cherry-pick", "--abort", check=False, cwd=tree)
            raise Stop("git could not carry {} across, and not because of a conflict: {}".format(
                sha[:9], (pick.stderr or pick.stdout).strip()))
    return carried, left


def send_back(tree, left):
    """Put every graph item a left commit belongs to back to ready, each with a log entry. Returns their names."""
    if not left:
        return []
    try:
        items = graph.load(tree)
    except graph.Stop:
        return []
    back = []
    for entry in left:
        if entry["why"] != "conflicts with main":
            continue
        if entry.get("item") and entry["item"] in items:
            names = [entry["item"]]
        else:
            names = [n for n, (_p, i) in sorted(items.items())
                     if entry.get("issue") and str(i.get("issue") or "").upper() == entry["issue"]]
        for name in names:
            path, item = items[name]
            if name in back or item.get("status") not in ("claimed", "done"):
                continue
            item["status"] = "ready"
            graph.write_item(tree, path, item)
            graph.log_entry(tree, item["chapter"], name, "sent-back",
                            "{} sent back to ready: {} no longer fits main. Build it again against the same check."
                            .format(name, entry["commit"][:9]))
            back.append(name)
    return back


def catch_up_one(root, name, n, main):
    """Rebuild one pile on `main`. Returns its new branch and what was left behind, or None when the pile
    needs no catch-up."""
    old = branch_of(name, n)
    head = rev(tracking(old))
    if is_ancestor(head, main):
        return None  # landed: main holds all of it
    if is_ancestor(main, head):
        return None  # current: it already holds this main
    # A record that cannot be read is taken as not continuously deployed, so the pile lands only on a go.
    record = record_at(head, name) or {"name": name, "issues": [], "cd": False}
    keys = [str(k).upper() for k in record.get("issues") or []]
    pattern = go.key_pattern(keys or ["#0"], project_fact.linear_team(root))
    commits = commits_past(main, head, pattern)
    new = branch_of(name, n + 1)
    with Tree(root, main) as tree:
        flags = identity(tree)
        carried, left = carry(tree, commits, flags)
        back = send_back(tree, left)
        record = record_at("HEAD", name, cwd=tree) or record
        record.setdefault("caught_up", []).append({
            "from": old, "head": head, "onto": main, "left": left, "sent_back": back,
            "on": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")})
        write_json(os.path.join(tree, record_path(name)), record)
        git("add", "-A", "--", record_path(name), graph.graph_dir(tree), check=False, cwd=tree)
        git("add", "--", record_path(name), cwd=tree)
        key = (keys or [c[2] for c in commits if c[2]] or ["no issue"])[0]
        subject = "Catch the pile {} up with main".format(name)
        if back:
            subject += ", and send {} back to ready".format(", ".join(back))
        git(*flags, "commit", "--quiet", "-m", "{} ({})\n\nPile: {}".format(subject, key, name), cwd=tree)
        push = git("push", "--quiet", REMOTE, "HEAD:refs/heads/{}".format(new), check=False, cwd=tree)
        if push.returncode != 0:
            raise Stop("GitHub refused the fresh pile branch {}: {}".format(new, (push.stderr or push.stdout).strip()))
    return {"pile": name, "branch": new, "was": old, "carried": len(carried), "left": left, "sent_back": back}


def cmd_catch_up(args):
    root = top()
    if MAIN not in fetch(MAIN):
        raise Stop("Could not read main from GitHub, so no pile catches up.")
    main = rev(tracking(MAIN))
    piles = generations(named(args.name) if args.name else None)
    if args.name and args.name not in piles:
        raise Stop("GitHub holds no pile named '{}'.".format(args.name))
    done, failed = [], []
    for name, found in sorted(piles.items()):
        fetch(branch_of(name, found[-1]))
        try:
            result = catch_up_one(root, name, found[-1], main)
        except Stop as stop:
            failed.append("{}: {}".format(name, stop))
            continue
        if result is None:
            continue
        done.append(result)
        say("{} caught up with main onto {}/{}: {} commit(s) carried across, {} left behind. {} stays as the record."
            .format(name, REMOTE, result["branch"], result["carried"], len(result["left"]), result["was"]))
        for entry in result["left"]:
            say("  left {} {} ({})".format(entry["commit"][:9], entry["subject"], entry["why"]))
        if result["sent_back"]:
            say("  back to ready: {}".format(", ".join(result["sent_back"])))
    if not done and not failed:
        say("Every open pile already holds main; nothing to catch up.")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(done, handle)
            handle.write("\n")
    if failed:
        raise Stop("\n".join(["Some piles could not catch up:"] + ["  " + line for line in failed]))


# ------------------------------------------------------------------- list

def cmd_list(_args):
    top()
    fetch(MAIN, LANDING)
    piles = generations()
    if not piles:
        say("No piles.")
        return
    for name, found in sorted(piles.items()):
        branch = branch_of(name, found[-1])
        fetch(branch)
        head = rev(tracking(branch))
        record = record_at(head, name) or {}
        if rev(tracking(MAIN)) and is_ancestor(head, tracking(MAIN)):
            state = "on main"
        elif rev(tracking(LANDING)) and is_ancestor(head, tracking(LANDING)):
            state = "on landing"
        elif rev(tracking(MAIN)) and not is_ancestor(tracking(MAIN), head):
            state = "open, behind main"
        else:
            state = "open"
        say("{}  {}/{}  {}  {}{}".format(name, REMOTE, branch, state, " ".join(record.get("issues") or []),
                                         "" if record.get("cd", True) else "  (not continuously deployed)"))


def main(argv):
    parser = argparse.ArgumentParser(prog="pile.py", description="Piles (see the top of this file).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("open")
    p.add_argument("name")
    p.add_argument("--issue", action="append")
    p.add_argument("--not-cd", action="store_true")
    p.set_defaults(run=cmd_open)
    for name, run in (("current", cmd_current), ("add", cmd_add)):
        p = sub.add_parser(name)
        p.add_argument("name")
        p.set_defaults(run=run)
    p = sub.add_parser("land")
    p.add_argument("name")
    p.add_argument("--go", action="store_true")
    p.set_defaults(run=cmd_land)
    p = sub.add_parser("catch-up")
    p.add_argument("name", nargs="?")
    p.add_argument("--out")
    p.set_defaults(run=cmd_catch_up)
    p = sub.add_parser("list")
    p.set_defaults(run=cmd_list)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (Stop, go.Stop, graph.Stop) as stop:
        say(str(stop))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
