#!/usr/bin/env python3
"""Hand work in to Landfall with git alone, and read Landfall's answer (MAST-142).

Landfall's server lands any branch whose newest commit is titled "landfall: hand in", and writes its
answer as a commit on refs/landfall/answers/<branch>, whose first parent is that hand-in. So a worker
hands in the same way in a terminal, the desktop app and a Project thread, from the checkout its session
already has, with nothing installed and no helper running:

    python3 hand-in.py commit     make the hand-in commit on top of your work
    git push origin <branch>      push your own work branch, never the shared one
    python3 hand-in.py answer     wait for Landfall's answer and say what it means

`commit` makes an empty commit titled "landfall: hand in" with the body {"results":[]}, the checks the
agent ran itself being written in the change's record instead. Landfall reads the work from that commit's
first parent only (landfall crates/door/src/remote.rs, `{hand_in}^1`), and refuses work that still holds
an older hand-in. So a hand-in after a clash, when the worker has gone back to its work with
`git reset --keep HEAD^1` and brought it up to the shared branch, takes the branch's old tip as a second
parent: the push stays a plain fast-forward of the worker's own branch, with no forced push and no deleted
branch, and the work Landfall reads holds no old hand-in.

`answer` reads refs/landfall/answers/<branch> until it holds the answer to HEAD, the hand-in, for at most
MASTHEAD_LANDFALL_WAIT seconds (60 when unset), then reads the open reds on refs/landfall/reds. Exit codes:

    0 landed        the work is on the shared branch as the commit it names
    3 taken         a merge agent is landing it with another agent's work; read again later
    4 clash         nothing landed; it names the files and any other agent's work branch
    5 refused       Landfall refused it, or answered something this does not know; it says what
    2 no answer     Landfall did not answer in time; tell the foreman, push nowhere else
    1 cannot start  not on a work branch, or HEAD is not a hand-in
"""
import json
import os
import subprocess
import sys
import time

HAND_IN = "landfall: hand in"
ANSWER = "landfall: answer"
TAKEN = "landfall: taken"
ANSWERS = "refs/landfall/answers/"
REDS = "refs/landfall/reds"
REDS_FILE = "reds.json"
SHARED = ("main", "landing", "hotfix")
EVERY = 2


def git(*args, check=True):
    r = subprocess.run(["git"] + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit("git {} failed: {}".format(" ".join(args), r.stderr.strip()))
    return r


def out(*args):
    return git(*args).stdout.strip()


def work_branch():
    branch = git("branch", "--show-current", check=False).stdout.strip()
    if not branch or branch in SHARED:
        print("Hand in from your own work branch, not {}: switch to the branch named for your issue."
              .format(branch or "a detached HEAD"))
        raise SystemExit(1)
    return branch


def subject(commit):
    return out("log", "-1", "--format=%s", commit)


def commit():
    branch = work_branch()
    if subject("HEAD") == HAND_IN:
        print("HEAD is already a hand-in. Push it with 'git push origin {0}', or go back to your work with "
              "'git reset --keep HEAD^1'.".format(branch))
        return 1
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        print("Commit your changes first: the hand-in carries only what is committed.")
        return 1
    parents = ["-p", "HEAD"]
    # The branch's tip on GitHub, when it has one: an earlier hand-in after a clash, which this one keeps as a
    # second parent so the push is a fast-forward and the work Landfall reads (the first parent) holds no old hand-in.
    if git("fetch", "--quiet", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(branch), check=False).returncode == 0:
        theirs = out("rev-parse", "refs/remotes/origin/" + branch)
        if git("merge-base", "--is-ancestor", theirs, "HEAD", check=False).returncode != 0:
            parents += ["-p", theirs]
    made = out("commit-tree", "HEAD^{tree}", *parents, "-m", HAND_IN, "-m", '{"results":[]}')
    git("merge", "--quiet", "--ff-only", made)
    print("Hand-in {0} made on {1}. Push it with 'git push origin {1}', then read the answer.".format(made, branch))
    return 0


def answer_to(hand_in, ref):
    """The answer commit on `ref` when it answers `hand_in`, else None."""
    tip = git("rev-parse", "-q", "--verify", ref, check=False).stdout.strip()
    if not tip or git("rev-parse", "-q", "--verify", tip + "^1", check=False).stdout.strip() != hand_in:
        return None
    return tip


def answer():
    branch = work_branch()
    hand_in = out("rev-parse", "HEAD")
    if subject(hand_in) != HAND_IN:
        print("HEAD is not a hand-in, so there is no answer to read. Make one with 'hand-in.py commit' and push it.")
        return 1
    ref = ANSWERS + branch
    wait = float(os.environ.get("MASTHEAD_LANDFALL_WAIT") or 60)
    until = time.monotonic() + wait
    taken = False
    said = None
    while True:
        git("fetch", "--quiet", "origin", "+{0}:{0}".format(ref), check=False)
        tip = answer_to(hand_in, ref)
        if tip and subject(tip) == TAKEN:
            taken = True
        elif tip:
            said = git("log", "-1", "--format=%b", tip).stdout
            break
        if time.monotonic() >= until:
            break
        time.sleep(EVERY)
    code = tell(said, taken, branch)
    reds()
    return code


def tell(said, taken, branch):
    if said is None and taken:
        print("Taken: your work and another agent's changed the same lines, and a merge agent is landing them "
              "together. Your code is finished. Run 'hand-in.py answer' again later to learn whether it landed.")
        return 3
    if said is None:
        print("Landfall has not answered. Tell your foreman, and do not push to the shared branch.")
        return 2
    try:
        told = json.loads(said)["answer"]
        kind = told["answer"]
    except (ValueError, KeyError, TypeError):
        print("Landfall answered something that cannot be read: {}. Tell your foreman.".format(said.strip()))
        return 5
    if kind == "landed":
        print("Landed: your work is on the shared branch as {}.".format(told.get("commit")))
        return 0
    if kind == "clash":
        others = told.get("with") or []
        print("Clash: nothing landed. The files: {}. {}".format(
            ", ".join(told.get("files") or []) or "none named",
            "Other agents' work branches: {}.".format(", ".join(others)) if others
            else "It clashed with work already on the shared branch, so the fix is yours alone."))
        print("Settle it as step 9 of landfall-way.md says: 'git reset --keep HEAD^1', 'git fetch origin', "
              "'git rebase origin/landing', then hand in again.")
        return 4
    if kind == "refused":
        print("Refused: {}. Do what it says; when it asks you to tell the person who runs Landfall, tell your foreman."
              .format(told.get("why")))
        return 5
    print("Landfall answered: {}. Tell your foreman.".format(json.dumps(told)))
    return 5


def reds():
    """Say each open red on the shared branch, as refs/landfall/reds holds them."""
    if git("fetch", "--quiet", "origin", "+{0}:{0}".format(REDS), check=False).returncode != 0:
        return
    shown = git("show", "{}:{}".format(REDS, REDS_FILE), check=False)
    try:
        listed = json.loads(shown.stdout) if shown.returncode == 0 else []
    except ValueError:
        return
    for red in listed:
        if red.get("fixed"):
            continue
        print("Open red {} on the shared branch: check {}, held by {}. Tell your foreman.".format(
            red.get("red"), red.get("check"), red.get("claimed_by") or "no one"))


def main(argv):
    if argv == ["commit"]:
        return commit()
    if argv == ["answer"]:
        return answer()
    print("usage: hand-in.py commit | answer")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
