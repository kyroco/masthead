#!/usr/bin/env python3
"""Check the pile after work lands, and take a bad item back off (MAST-77).

In a project that lands first and checks after (PROJECT_LANDING=check-after in
.claude/settings.json), a worker lands as soon as its own push check passed and
its work goes on top of landing with no hand changes. Nobody waits in line, so
two items that each passed alone can still break together. This is the check
that finds it. Robert, December 6, 2026: "No build 2", for the plan in MAST-77:
"A standing checker tests the pile and takes bad items back off."

The foreman runs it from a clean checkout of the repository, after work lands:

    python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/pile-check.py

It runs one checker at a time; start it again only once it has ended. It uses
the checkout it runs in, so the project's build stays warm, and puts the
checkout back where it was when it ends. It never waits for anything: when
nothing landed since the last checked pile it ends at once.

1. It reads landing and `landing-green`, the newest commit of landing the check
   passed on (before the first pass, where landing left main).
2. It runs the project's push check once on landing's newest commit. When it
   passes, that commit becomes `landing-green`.
3. When it fails, it finds the first commit with code since `landing-green`
   that fails, by halving: about four runs of the check for ten landings.
4. It takes that commit's item back off landing: the item is the one whose done
   mark is the first at or after that commit, and its commits are the ones with
   code since the done mark before it. Their code is reverted in one commit on
   top of landing, pushed plainly; the work graph's files are kept, the item is
   set back to claimed, and its log says why, with the end of the failing
   output. Work that marks no item is taken off one commit at a time.
5. It starts again at step 1, since landing may have moved meanwhile, and ends
   once landing's newest commit is `landing-green`.

Exit 0 when landing is checked, 1 with the reason when it stops.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "hooks"))
sys.path.insert(0, HERE)
import project_fact  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("graph", os.path.join(HERE, "graph.py"))
graph = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(graph)

Stop = graph.Stop
git = graph.git
say = graph.say
REMOTE = graph.REMOTE
PILE = graph.DEFAULT_PILE
GREEN = graph.GREEN
# Rounds of check and take-off before it ends and says landing keeps moving.
ROUNDS = 20
TAIL = 20


def run_check(root, script, sha):
    """Run the push check on commit `sha` in this checkout. Returns (passed, output)."""
    git("checkout", "--quiet", "--detach", sha, cwd=root)
    r = subprocess.run(["bash", script], cwd=root, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def code_commits(root, green, tip):
    """The commits on landing's own line from `green` (not included) to `tip` that change files outside the
    work graph, oldest first."""
    shas = git("rev-list", "--reverse", "--first-parent", "{}..{}".format(green, tip), cwd=root).stdout.split()
    return [sha for sha in shas if graph.outside_graph(sha + "^", sha, cwd=root)]


def first_bad(root, script, code, tip_output):
    """The first commit of `code` the check fails on, and that run's output. The commit before the first
    passed and the last failed (landing's newest commit has the last one's code)."""
    low, high, output = -1, len(code) - 1, tip_output
    while high - low > 1:
        middle = (low + high) // 2
        say("Checking {} ({} of {}).".format(code[middle][:12], middle + 1, len(code)))
        passed, out = run_check(root, script, code[middle])
        if passed:
            low = middle
        else:
            high, output = middle, out
    return code[high], output


def done_marks(root, sha):
    """The items whose status becomes done in commit `sha`."""
    gdir = graph.graph_dir_at_in(sha, root)
    before, after = graph.tree_ids_in(sha + "^", gdir, root), graph.tree_ids_in(sha, gdir, root)
    marked = []
    for name, paths in graph.item_paths(sorted(after), gdir).items():
        path = paths[0]
        if len(paths) != 1 or before.get(path) == after[path]:
            continue
        try:
            if graph.read_item(git("show", "{}:{}".format(sha, path), cwd=root).stdout, path).get("status") != "done":
                continue
            if path in before and graph.read_item(git("show", "{}^:{}".format(sha, path), cwd=root).stdout,
                                                  path).get("status") == "done":
                continue
        except Stop:
            continue
        marked.append(name)
    return marked


def item_of(root, bad, green, tip):
    """The item `bad` belongs to and its commits with code: (item or None, [sha])."""
    line = git("rev-list", "--reverse", "--first-parent", "{}..{}".format(green, tip), cwd=root).stdout.split()
    at = line.index(bad)
    for end in range(at, len(line)):
        marked = done_marks(root, line[end])
        if marked:
            start = at
            while start > 0 and not done_marks(root, line[start - 1]):
                start -= 1
            commits = [sha for sha in line[start:end + 1] if graph.outside_graph(sha + "^", sha, cwd=root)]
            return marked[0], commits
    return None, [bad]


def take_off(root, item, commits, output):
    """Revert the code of `commits` on top of landing in one commit and push it; set `item` back to claimed
    with the failing output in its log."""
    tail = " / ".join(output.splitlines()[-TAIL:])
    subjects = [git("log", "-1", "--format=%s", sha, cwd=root).stdout.strip() for sha in commits]

    def change(tree):
        gdir = graph.graph_dir(tree)
        for sha in reversed(commits):
            r = git("revert", "--no-commit", sha, check=False, cwd=tree)
            if r.returncode != 0:
                raise Stop("{} does not revert cleanly on top of landing, so it was not taken off: {}\nTake it off by "
                           "hand.".format(sha[:12], (r.stderr or r.stdout).strip()))
        git("restore", "--source=HEAD", "--staged", "--worktree", "--", gdir, check=False, cwd=tree)
        if item:
            items = graph.load(tree)
            path, data = graph.find(item, items)
            data["status"] = "claimed"
            graph.write_item(tree, path, data)
            graph.log_entry(tree, data["chapter"], item, "taken-off",
                            "{} was taken off landing because the pile check failed on it. Fix it on top of origin/{}"
                            " and land it again. The end of the check's output: {}".format(item, GREEN, tail))
        git("add", "-A", cwd=tree)
        if not git("diff", "--cached", "--name-only", cwd=tree).stdout.strip():
            return None
        what = item or subjects[0]
        return [], "Take {} off landing: the pile check failed on it (MAST-77)".format(what)

    for _try in range(graph.CLAIM_TRIES):
        try:
            graph.on_pile(root, PILE, change)
            break
        except graph.Moved:
            say("git refused the push: landing moved. Trying again on top of it.")
    else:
        raise Stop("Landing moved {} times in a row. Run this again.".format(graph.CLAIM_TRIES))
    who = graph.holder(root, item) if item else ""
    if item:
        say("Took {} off landing: {}. It is claimed again; tell its worker ({}) to fix it on top of origin/{} and "
            "land it again.".format(item, ", ".join(s[:12] for s in commits), who, GREEN))
    else:
        say("Took {} off landing ({}): it marks no item, so tell whoever landed it.".format(commits[0][:12], subjects[0]))
    say("The end of the check's output:")
    for row in output.splitlines()[-TAIL:]:
        say("  " + row)


def check_pile(root):
    if not graph.checks_after(root):
        raise Stop("This project lands through the line, not check-after (PROJECT_LANDING), so there is no pile to "
                   "check after.")
    script = project_fact.fact_path(graph.PUSH_CHECK_FACT, None, root)
    if not script or not os.path.isfile(script):
        raise Stop("This repository names no push check that this checkout holds, so the pile cannot be checked.")
    if git("status", "--porcelain", "--untracked-files=no", cwd=root).stdout.strip():
        raise Stop("This checkout has changes that are not committed. Run the pile check from a clean checkout.")
    for _round in range(ROUNDS):
        tip, green = graph.fetch_pile(root)
        if not green:
            raise Stop("Landing and main share no commit, so there is no checked pile to start from.")
        if tip == green:
            say("Landing is checked: the pile check passed on its newest commit, {}.".format(tip[:12]))
            return 0
        if git("merge-base", "--is-ancestor", green, tip, check=False, cwd=root).returncode:
            raise Stop("origin/{} is not on landing's history any more. Set it to a commit of landing that passed.".format(
                GREEN))
        code = code_commits(root, green, tip)
        passed, output = (True, "") if not code else run_check(root, script, tip)
        if passed:
            push = git("push", "--quiet", REMOTE, "{}:refs/heads/{}".format(tip, GREEN), check=False, cwd=root)
            if push.returncode:
                raise Stop("git could not move {} to {}: {}".format(GREEN, tip[:12], (push.stderr or push.stdout).strip()))
            say("The pile check passed on {}; it is now origin/{}.".format(tip[:12], GREEN))
            continue
        say("The pile check failed on landing's newest commit, {}. Finding the item that broke it.".format(tip[:12]))
        bad, output = first_bad(root, script, code, output)
        item, commits = item_of(root, bad, green, tip)
        take_off(root, item, commits, output)
    raise Stop("Landing kept moving through {} rounds. Run this again.".format(ROUNDS))


def main(argv):
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    try:
        root = graph.top()
    except Stop as stop:
        say(str(stop))
        return 1
    where = git("symbolic-ref", "--quiet", "--short", "HEAD", check=False, cwd=root).stdout.strip() or \
        git("rev-parse", "HEAD", cwd=root).stdout.strip()
    try:
        return check_pile(root)
    except Stop as stop:
        say(str(stop))
        return 1
    finally:
        git("checkout", "--quiet", where, check=False, cwd=root)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
