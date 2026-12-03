#!/usr/bin/env python3
"""The work graph: the agents' own map of the work, kept in the repository (MAST-59).

Robert, November 30, 2026: "this needs to go in the plan, this is great". One
small file per item, named for the work, in a folder per chapter. It lands with
the code, so the graph and the code always agree. Korium holds the why behind
each item; the graph holds only where the work stands.

    graph/<chapter>/<item>.json      one item
    graph/<chapter>/log/<entry>.txt  the progress log, one file per entry
    graph/claims/<item>.txt          who holds a claimed item

An item is one thing a person can do end to end, with the check that proves it,
small enough for one session:

    {"chapter": "rgro-save-the-call", "title": "Pull out action items",
     "check": "every action item names its owner", "issue": "KOR-12",
     "needs": ["save-from-the-ai-tool"], "status": "claimed"}

Statuses: ready, claimed, waiting, done, dropped. An item with a need that is
not done is waiting whatever its file says, so finishing an item never has to
edit another item's file, and two sessions never write the same file. The ready
list is worked out from the files and stored nowhere, for the same reason, and
the log is one file per entry.

Run from a checkout of the repository:

    graph.py add <chapter> <item> --title T --check C --issue KEY [--needs a,b]
                 [--found-during <item>] [--outcome]
    graph.py link <item> --needs a,b
    graph.py ready [<chapter>]          the items a worker can claim now
    graph.py list [<chapter>]           every item and where it stands
    graph.py claim <item> --as <worker> [--pile pile/<name>/<n>]
    graph.py done <item> [--note N]
    graph.py release <item> --reason R  back to ready
    graph.py drop <item> --reason R     an item is never deleted, only dropped
    graph.py asked <item> --question Q  this item waits on the person
    graph.py log [<chapter>]
    graph.py packet <item>              the searches that build its Korium packet
    graph.py packet-check <item>        the packet holds its five parts, outside git
    graph.py guard --base <ref> [--head <ref>]

A claim is the one command that pushes. A worker claims for itself: it writes
the claim file on top of the pile's newest commit and pushes that one commit.
If git refuses the push, someone pushed first: when they took this item the
claim is lost (exit 3) and the worker picks another, otherwise the claim is
made again on the new tip. Source: Anthropic's post on the C compiler built by
parallel agents, where each agent claimed a task by committing one small named
file and git refused the second claimer (Korium 1efef783; Robert: "yep").

The guard is what keeps passing from being redefined (Robert's decision of
December 2, 2026, Korium 7fc1d185): agents add, split and link items freely,
but compared with <base>, no item file, log entry or claim is gone, no item's
check, chapter, issue or outcome mark has changed, and an outcome check is
never dropped. The push gate runs it on every push, and the go runs it on the
pile before a batch starts.

Exit 0 when all is well, 1 with the reason when not, 3 when a claim was lost.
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
LOG = "log"
STATUSES = ("ready", "claimed", "waiting", "done", "dropped")
# What the guard holds still on an item once it has landed.
FIXED = ("chapter", "check", "issue", "outcome")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
# A claim goes onto the item's own pile, the branch `pile.py current` prints, so landing never holds
# half-done work (INFRA-373); `landing` itself is still taken, for a repository that works without piles.
PILE_BRANCH = re.compile(r"pile/([a-z0-9][a-z0-9-]{0,59})/(\d+)")
CLAIM_TRIES = 5
LOST = 3
PACKET_DIR = "masthead-packets"
PACKET_PARTS = ("The story and chapter", "The person's decisions", "Past failures", "Code nearby",
                "Decision record lines")


class Stop(Exception):
    """The command ends here and says why."""


class Lost(Exception):
    """Someone else holds the item."""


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


def clean_dir(value):
    value = (value if isinstance(value, str) else "").strip().strip("/")
    if not value or value.startswith(".") or ".." in value.split("/"):
        return GRAPH_DEFAULT
    return value


def graph_dir_at(ref):
    """The graph's folder as the commit `ref` names it in its own .claude/settings.json. The guard reads the
    fact from the commits it compares, never from the checkout, so a setting changed on the side, or one no
    commit holds, cannot point the guard at an empty folder."""
    r = git("show", "{}:.claude/settings.json".format(ref), check=False)
    if r.returncode != 0:
        return GRAPH_DEFAULT
    try:
        return clean_dir((json.loads(r.stdout).get("env") or {}).get(GRAPH_FACT))
    except (ValueError, AttributeError):
        return GRAPH_DEFAULT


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


def standing(name, items):
    """Where an item stands: its file's status, except that an item not yet claimed, done or dropped is
    waiting while any item it needs is not done, and ready once they all are."""
    item = items[name][1]
    status = item.get("status")
    if status in ("claimed", "done", "dropped"):
        return status
    for need in item.get("needs") or []:
        if need not in items or items[need][1].get("status") != "done":
            return "waiting"
    return "ready"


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


def rows(items, chapter=None):
    for name, (_path, item) in sorted(items.items()):
        if chapter and item.get("chapter") != chapter:
            continue
        yield name, item, standing(name, items)


def cmd_ready(args):
    items = load(top())
    count = 0
    for name, item, status in rows(items, args.chapter):
        if status == "ready":
            count += 1
            say("{}\t{}\t{}\t{}".format(name, item.get("chapter", ""), item.get("issue", ""), item.get("title", "")))
    if not count:
        say("No item is ready.")


def cmd_list(args):
    root = top()
    items = load(root)
    for name, item, status in rows(items, args.chapter):
        extra = ""
        if status == "claimed":
            extra = " by " + holder(root, name)
        elif status == "waiting":
            extra = " on " + ", ".join(n for n in item.get("needs") or []
                                        if n not in items or items[n][1].get("status") != "done")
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


def claim_once(root, name, worker, pile):
    """One try at the claim, on top of the pile's newest commit. Returns the commit it pushed, None when
    git refused the push because the pile moved, and raises Lost when someone else holds the item."""
    ref = "refs/remotes/{}/{}".format(REMOTE, pile)
    git("fetch", "--quiet", "--no-tags", REMOTE, "+refs/heads/{0}:{1}".format(pile, ref), cwd=root)
    work = tempfile.mkdtemp(prefix="masthead-claim-")
    tree = os.path.join(work, "tree")
    try:
        git("worktree", "add", "--quiet", "--detach", tree, ref, cwd=root)
        items = load(tree)
        path, item = find(name, items)
        status = standing(name, items)
        if status == "claimed" and holder(tree, name) == worker:
            # An earlier push of this same claim went through and its answer was lost on the way back.
            return git("rev-parse", ref, cwd=root).stdout.strip()
        if status == "claimed":
            raise Lost("{} is claimed by {}. Pick another item.".format(name, holder(tree, name)))
        if status != "ready":
            raise Lost("{} is {}, not ready. Pick another item.".format(name, status))
        item["status"] = "claimed"
        write_item(tree, path, item)
        claim = claim_path(tree, name)
        os.makedirs(os.path.dirname(os.path.join(tree, claim)), exist_ok=True)
        with open(os.path.join(tree, claim), "w", encoding="utf-8") as handle:
            handle.write(worker + "\n")
        entry = log_entry(tree, item["chapter"], name, "claimed", "{} claimed by {}.".format(name, worker))
        paths = [path, claim, entry]
        git("add", "--", *paths, cwd=tree)
        git("commit", "--quiet", "-m", "Claim {} for {} ({})".format(name, worker, item.get("issue", "")),
            "--", *paths, cwd=tree)
        sha = git("rev-parse", "HEAD", cwd=tree).stdout.strip()
        # No force: a pile that moved since the fetch refuses this push, and that refusal is the lock.
        push = git("push", "--quiet", REMOTE, "{}:refs/heads/{}".format(sha, pile), check=False, cwd=tree)
        if push.returncode == 0:
            return sha
        refusal = (push.stderr or push.stdout).strip()
        # Someone pushed first: git says so in one of these ways. Any other refusal (a server rule, no
        # permission, no network) is not a lost race, and trying again would only repeat it.
        if not re.search(r"\[rejected\]|non-fast-forward|fetch first|cannot lock ref", refusal):
            raise Stop("git could not push the claim, and not because someone pushed first: {}".format(refusal))
        return None
    finally:
        git("worktree", "remove", "--force", tree, check=False, cwd=root)
        shutil.rmtree(work, ignore_errors=True)


def cmd_claim(args):
    root = top()
    name = named(args.item, "The item")
    worker = " ".join(args.worker.split())
    if not worker:
        raise Stop("Say who claims it: --as <your thread or session name>.")
    pile = PILE_BRANCH.fullmatch(args.pile)
    if args.pile != DEFAULT_PILE and not pile:
        raise Stop("A claim goes onto a pile: the branch pile.py current prints, such as pile/<name>/1, or {}. "
                   "'{}' is neither.".format(DEFAULT_PILE, args.pile))
    if pile:
        # A pile that caught up with main lives on a fresh branch, and a claim on the old one would be lost.
        heads = git("ls-remote", "--heads", REMOTE, "refs/heads/pile/{}/*".format(pile.group(1)), cwd=root).stdout
        newest = max([int(m) for m in re.findall(r"refs/heads/pile/[^/\s]+/(\d+)\s*$", heads, re.M)] or [0])
        if newest > int(pile.group(2)):
            raise Stop("{} is an old branch of its pile, kept as the record. Claim onto pile/{}/{}."
                       .format(args.pile, pile.group(1), newest))
    for _try in range(CLAIM_TRIES):
        sha = claim_once(root, name, worker, args.pile)
        if sha:
            say("Claimed {} for {}: {} is on {}. Start your branch from it.".format(name, worker, sha[:12], args.pile))
            return
        say("git refused the push: {} moved. Looking again.".format(args.pile))
    raise Stop("{} moved {} times in a row while {} was being claimed. Run the claim again."
               .format(args.pile, CLAIM_TRIES, name))


def set_status(args, status, event, text, need_reason=False):
    root = top()
    items = load(root)
    path, item = find(args.item, items)
    was = standing(args.item, items)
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


def cmd_done(args):
    set_status(args, "done", "done", "{item} done. {note}")


def cmd_release(args):
    set_status(args, "ready", "released", "{item} released: {reason}", need_reason=True)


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
    say("  agent_search  query: {!r}  thought_type: [\"lesson\", \"correction\"]  limit: 20".format(about))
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
    r = git("ls-tree", "-r", "-z", ref, "--", gdir, check=False)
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
    p.add_argument("--pile", default=DEFAULT_PILE)
    p.set_defaults(run=cmd_claim)
    p = sub.add_parser("done")
    p.add_argument("item")
    p.add_argument("--note", default="")
    p.set_defaults(run=cmd_done)
    for name, run in (("release", cmd_release), ("drop", cmd_drop)):
        p = sub.add_parser(name)
        p.add_argument("item")
        p.add_argument("--reason", default="")
        p.set_defaults(run=run)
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
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except Lost as lost:
        say(str(lost))
        return LOST
    except Stop as stop:
        say(str(stop))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
