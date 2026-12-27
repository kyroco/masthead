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
    1 cannot start  not on a work branch, or HEAD is not a hand-in, a claim or a release

A red is a check that failed on the shared branch. Landfall marks one fixed only when work lands from the
branch that holds it, and a branch holds a red only by claiming it (landfall ADR-0033), so a fix handed in
with no claim leaves its red open for good (MAST-149):

    python3 hand-in.py reds               every open red, with who holds it and the end of what it printed;
                                          exit 2 when the reds could not be read, which is not "no open reds"
    python3 hand-in.py claim <red>        make the claim commit; push it, then read the answer
    python3 hand-in.py release <branch>   let go of the reds a worker that ended still holds

Landfall checks each landing itself, some minutes after it lands, and writes what it ran as a git note on the
landing commit (refs/notes/landfall). A worker hands in on the tests the code index named, so that check is
where a break it missed shows, and the break goes straight back to the worker that made the landing (MAST-150):

    python3 hand-in.py check <landing>    what Landfall's check of that landing found. Exit codes:

    0 passed        the note is a finished check and every test it ran passed, some only when run again
    10 old failure  the note is a finished check with no new break, but a test in it still fails that failed
                    before this landing or has an open red; it names each one. A landing made to fix that test
                    did not fix it
    4 failed        a test failed; it names each failed line, and the landing's worker fixes it
    11 not finished Landfall's note says its check waits or runs. It ends as checked or not checked: run it again
    3 not checked   no check will come: Landfall's note says so and why, or it wrote no note, or the note is not
                    a finished check with every test run (it ran none, left tests without an answer, or is one
                    this does not know); it shows the note's own words. Go on, and say so in the report
    2 unread        the notes could not be read, which is none of the above; read again

`claim` and `release` each make one empty commit on top of your own branch, titled "landfall: claim" with
the body {"red": n}, or "landfall: release" with the body {"holder": branch}. A red is claimed and fixed on a
branch made for it from the newest shared branch, never on a branch that holds other work or a hand-in with
no answer yet: the claim's answer and a hand-in's answer are written to the same ref, and whatever the branch
holds lands with the fix. Push the commit as a hand-in is pushed, read Landfall's answer with `answer`, then
go back with `git reset --keep HEAD^1`: the fix is built below the claim, never on it, and its hand-in takes
the claim as a second parent. Exit codes of
`answer` for these two:

    0 claimed       the red is yours to fix: fix it on top of your work and hand in
    6 held          another branch holds the red; it names the branch, and the red is not yours to fix
    7 fixed         a landing already fixed the red; it names the commit, and there is nothing to do
    0 released      it names the reds that are open again
    8 kept          some reds stay with a fix the holder handed in that has no answer yet; it names them, and
                    the same release is sent again once that hand-in is answered and did not land
"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hooks"))
import project_fact  # noqa: E402

HAND_IN = "landfall: hand in"
CLAIM = "landfall: claim"
RELEASE = "landfall: release"
CLOSE = "landfall: close"
MARKS = (HAND_IN, CLAIM, RELEASE, CLOSE)
PRINTED = 1500
ANSWER = "landfall: answer"
TAKEN = "landfall: taken"
ANSWERS = "refs/landfall/answers/"
REDS = "refs/landfall/reds"
NOTES_IN = "+refs/notes/*:refs/notes/landfall-read/*"
NOTES_READ = "landfall-read/landfall"
CHECKED = "Checked by Landfall's check agent"
# The other two first lines Landfall gives a landing's note (landfall ADR-0047): its check waits or runs, or no
# check will come, with the reason after the colon.
UNFINISHED = "Landfall's check of this landing has not finished."
UNCHECKED = "Not checked by Landfall after "
OPENING = (CHECKED, "Work: ", "Landed alone on: ", "Landed since its base: ", "Ran ")
REDS_FILE = "reds.json"
# The endings of a test Landfall ran again itself: one that still fails and is no new break, and one that passed.
OLD = ("(failing before this landing)", "(passed, then failed when run again)")
FLAKY = "(failed, then passed when run again)"
SHARED = ("main",)
EVERY = 2


def git(*args, check=True):
    r = subprocess.run(["git"] + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit("git {} failed: {}".format(" ".join(args), r.stderr.strip()))
    return r


def out(*args):
    return git(*args).stdout.strip()


def shared():
    """The branch Landfall lands on: main, in every repository."""
    return "main"


def covered():
    """What still tests a landing Landfall's own check did not."""
    return "the repository's next full test run on main covers this landing"


def work_branch():
    branch = git("branch", "--show-current", check=False).stdout.strip()
    if not branch or branch in SHARED:
        print("Hand in from your own work branch, not {}: switch to the branch named for your issue."
              .format(branch or "a detached HEAD"))
        raise SystemExit(1)
    return branch


def subject(commit):
    return out("log", "-1", "--format=%s", commit)


def clean(branch):
    """Whether a mark can go on top of HEAD: HEAD is the work itself, with nothing left uncommitted."""
    if subject("HEAD") in MARKS:
        print("HEAD is already a {0!r} commit. Push it with 'git push origin {1}' and read its answer, or go back "
              "to your work with 'git reset --keep HEAD^1'.".format(subject("HEAD"), branch))
        return False
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        print("Commit your changes first: the hand-in carries only what is committed.")
        return False
    return True


def mark(branch, title, body):
    """Put one empty commit titled `title` on top of HEAD, and say how to push it."""
    parents = ["-p", "HEAD"]
    # The branch's tip on GitHub, when it has one: an earlier hand-in after a clash, or a claim, which this one keeps
    # as a second parent so the push is a fast-forward and the work Landfall reads (the first parent) holds neither.
    if git("fetch", "--quiet", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(branch), check=False).returncode == 0:
        theirs = out("rev-parse", "refs/remotes/origin/" + branch)
        if git("merge-base", "--is-ancestor", theirs, "HEAD", check=False).returncode != 0:
            parents += ["-p", theirs]
    made = out("commit-tree", "HEAD^{tree}", *parents, "-m", title, "-m", body)
    git("merge", "--quiet", "--ff-only", made)
    return made


def waiting(branch):
    """Whether the branch's tip on GitHub is a hand-in Landfall has not answered, or is still landing."""
    if git("fetch", "--quiet", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(branch), check=False).returncode != 0:
        return False
    tip = out("rev-parse", "refs/remotes/origin/" + branch)
    if subject(tip) != HAND_IN:
        return False
    ref = ANSWERS + branch
    git("fetch", "--quiet", "origin", "+{0}:{0}".format(ref), check=False)
    answered = answer_to(tip, ref)
    return answered is None or subject(answered) == TAKEN


def commit():
    branch = work_branch()
    if not clean(branch):
        return 1
    made = mark(branch, HAND_IN, '{"results":[]}')
    print("Hand-in {0} made on {1}. Push it with 'git push origin {1}', then read the answer.".format(made, branch))
    return 0


def claim(number):
    branch = work_branch()
    if not number.isdigit():
        print("Name the red by its number, as 'hand-in.py reds' lists it: hand-in.py claim 3")
        return 1
    if not clean(branch):
        return 1
    if waiting(branch):
        print("{0} holds a hand-in that Landfall has not answered yet, and a claim's answer would take that answer's "
              "place. Claim on a branch made for the fix: 'git switch -c <key>-red-{1} origin/{2}', or a "
              "worktree of its own when this checkout holds other work.".format(branch, number, shared()))
        return 1
    mark(branch, CLAIM, json.dumps({"red": int(number)}))
    print("Claim of red {0} made on {1}. Push it with 'git push origin {1}', then read the answer with "
          "'hand-in.py answer' before you fix anything.".format(number, branch))
    return 0


def release(holder):
    branch = work_branch()
    if not clean(branch):
        return 1
    mark(branch, RELEASE, json.dumps({"holder": holder}))
    print("Release of the reds {0} holds made on {1}. Push it with 'git push origin {1}', then read the answer."
          .format(holder, branch))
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
    asked = subject(hand_in)
    if asked not in MARKS:
        print("HEAD is not a hand-in, a claim, a release or a close, so there is no answer to read. Make one with "
              "'hand-in.py commit' and push it.")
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
    if asked == HAND_IN:
        code = tell(said, taken, branch)
        reds()
        return code
    return tell_red(said, asked)


def close(number, why):
    """Close a red that was never a real failure, with one sentence saying why (Landfall ADR-0049)."""
    branch = work_branch()
    why = " ".join(str(why).split())
    if not number.isdigit() or not why:
        print("Name the red by its number and say in one sentence why it was never a real failure: "
              "hand-in.py close 2 \"the check ran in the wrong folder\"")
        return 1
    if not clean(branch):
        return 1
    if waiting(branch):
        print("{0} holds a hand-in that Landfall has not answered yet, and a close's answer would take that answer's "
              "place. Close from a branch of its own: 'git switch -c closes-<run> origin/{1}'.".format(branch, shared()))
        return 1
    mark(branch, CLOSE, json.dumps({"red": int(number), "why": why}))
    print("Close of red {0} made on {1}. Push it with 'git push origin {1}', then read the answer with "
          "'hand-in.py answer'.".format(number, branch))
    return 0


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
        print("Settle it as step 7 of worker.md says: 'git reset --keep HEAD^1', 'git fetch origin', "
              "'git rebase origin/{}', then hand in again.".format(shared()))
        return 4
    if kind == "refused":
        print("Refused: {}. Do what it says; when it asks you to tell the person who runs Landfall, tell your foreman."
              .format(told.get("why")))
        return 5
    print("Landfall answered: {}. Tell your foreman.".format(json.dumps(told)))
    return 5


def told_by(said):
    """What Landfall answered, as a dict with an `answer` kind, or None when it cannot be read."""
    try:
        told = json.loads(said)
        if isinstance(told.get("answer"), dict):
            told = told["answer"]
        return told if isinstance(told.get("answer"), str) else None
    except (ValueError, AttributeError, TypeError):
        return None


def tell_red(said, asked=CLAIM):
    """Say what Landfall answered to a claim, a release or a close."""
    back = "Go back with 'git reset --keep HEAD^1'."
    if said is None:
        print("Landfall has not answered. Read again with 'hand-in.py answer', and fix nothing until it has.")
        return 2
    told = told_by(said)
    if told is None:
        print("Landfall answered something that cannot be read: {}. Tell your foreman. {}".format(said.strip(), back))
        return 5
    kind, red = told["answer"], told.get("red")
    if kind == "claimed":
        print("Claimed: red {} ({}) is yours. {} Fix it on this branch, which holds nothing else, and hand in: the "
              "landing marks it fixed.".format(red, told.get("check"), back))
        return 0
    if kind == "taken":
        print("Held: red {} ({}) is held by {}, so it is not yours to fix. {} Tell your foreman."
              .format(red, told.get("check"), told.get("by"), back))
        return 6
    if kind == "already_fixed":
        print("Fixed: red {} ({}) was fixed by the landing {}. There is nothing to do. {}"
              .format(red, told.get("check"), told.get("commit"), back))
        return 7
    if kind == "closed" and asked == CLOSE:
        print("Closed: red {} ({}) is closed as false: {}. Nobody holds it, and the same check failing again opens "
              "a new red. {}".format(red, told.get("check"), told.get("why"), back))
        return 0
    if kind == "closed":
        print("Closed: red {} ({}) was closed as false by {}: {}. There is nothing to fix. {}"
              .format(red, told.get("check"), told.get("by"), told.get("why"), back))
        return 9
    if kind == "released":
        free = ", ".join(str(n) for n in told.get("reds") or []) or "none"
        kept = ", ".join(str(n) for n in told.get("with_fix") or [])
        print("Released: the reds {} held that are open again: {}.{} {}".format(
            told.get("holder"), free,
            " Not released, since they stay with a fix it handed in that has no answer yet: {}. Release {} again "
            "once that hand-in is answered and did not land.".format(kept, told.get("holder")) if kept else "", back))
        return 8 if kept else 0
    if kind == "refused":
        print("Refused: {}. {}".format(told.get("why"), back))
        return 5
    print("Landfall answered: {}. Tell your foreman. {}".format(json.dumps(told), back))
    return 5


def tail(printed):
    """The end of what a red printed, line by line: Landfall keeps the end of a check's output, where the
    failing lines and a check agent's own verdict are."""
    kept, room = [], PRINTED
    for line in reversed([l.rstrip() for l in str(printed or "").splitlines() if l.strip()]):
        if room <= 0:
            kept.append("...")
            break
        kept.append(line[-room:])
        room -= len(line)
    return list(reversed(kept)) or ["(nothing)"]


def reds():
    """Say each open red on the shared branch, as refs/landfall/reds holds them, with the end of what it printed.
    Exit 2 when the reds could not be read, so a failed read is never taken for a shared branch with none."""
    fetched = git("fetch", "--quiet", "origin", "+{0}:{0}".format(REDS), check=False)
    known = git("ls-remote", "--exit-code", "origin", REDS, check=False)
    if known.returncode == 2:
        print("No open reds: Landfall has written no reds for this repository.")
        return 0
    shown = git("show", "{}:{}".format(REDS, REDS_FILE), check=False)
    try:
        listed = json.loads(shown.stdout) if fetched.returncode == 0 and shown.returncode == 0 else None
    except ValueError:
        listed = None
    if not isinstance(listed, list):
        print("The open reds could not be read from {} on origin ({}). This is not 'no open reds': read them again "
              "before you act on them.".format(REDS, (fetched.stderr or shown.stderr).strip() or "the file is not a list"))
        return 2
    # Open means neither fixed by a landing nor closed as false (Landfall ADR-0049).
    still = [red for red in listed if isinstance(red, dict) and not red.get("fixed") and not red.get("closed_by")]
    if not still:
        print("No open reds on the shared branch.")
        return 0
    for red in still:
        print("Open red {} on the shared branch, held by {}: check {}. After the landings: {}. The end of what it "
              "printed:".format(red.get("red"), red.get("claimed_by") or "no one", red.get("check"),
                                ", ".join(str(c)[:9] for c in red.get("landings") or []) or "none named"))
        for line in tail(red.get("printed")):
            print("    | " + line)
        print("  Tell your foreman. Whoever fixes it claims it first, on a branch made for the fix: "
              "'hand-in.py claim {}'.".format(red.get("red")))
    return 0


def check(landing):
    """Say what Landfall's check of the landing commit found, from its note on refs/notes/landfall."""
    # One read of origin brings the landing and every notes ref, into a place of its own so no note of the
    # person's is touched: it fails only when origin cannot be read, never because there are no notes yet.
    fetched = git("fetch", "--quiet", "origin", "+refs/heads/*:refs/remotes/origin/*", NOTES_IN, check=False)
    if fetched.returncode != 0:
        print("Landfall's notes could not be read from origin ({}). This says nothing about the landing: read again."
              .format(fetched.stderr.strip() or "no reason given"))
        return 2
    commit = git("rev-parse", "-q", "--verify", landing + "^{commit}", check=False).stdout.strip()
    if not commit:
        print("{} is not a commit this repository holds. Name the landing commit your hand-in's answer gave.".format(landing))
        return 1
    # Landfall writes the note when the landing starts to wait and replaces it when the check ends, so the first
    # line says which it is. One command waits a short while for a note that is not there yet or not finished,
    # as `answer` waits for an answer, and then says so: it never guesses how long a check takes.
    until = time.monotonic() + float(os.environ.get("MASTHEAD_LANDFALL_WAIT") or 60)
    while True:
        shown = git("notes", "--ref=" + NOTES_READ, "show", commit, check=False)
        lines = [l.strip() for l in shown.stdout.splitlines() if l.strip()] if shown.returncode == 0 else []
        if (lines and lines[0] != UNFINISHED) or time.monotonic() >= until:
            break
        time.sleep(EVERY)
        if git("fetch", "--quiet", "origin", NOTES_IN, check=False).returncode != 0:
            break
    if lines and lines[0] == UNFINISHED:
        print("Not finished: Landfall's check of {} is waiting or running. It ends as checked or as not checked, "
              "so run this again.".format(commit[:9]))
        return 11
    if lines and lines[0].startswith(UNCHECKED):
        print("Not checked: no check of {} will come. Landfall says: {} Go on, and put that line in your report."
              .format(commit[:9], lines[0]))
        return 3
    failed = [l for l in lines if l.endswith("(failed)")]
    old, flaky = [l for l in lines if l.endswith(OLD)], [l for l in lines if l.endswith(FLAKY)]
    if failed:
        print("Failed: Landfall's check of {} found {} failing:".format(commit[:9], len(failed)))
        for line in failed:
            print("    | " + line)
        if old or flaky:
            print("  Not from this landing, as Landfall found by running each again:")
            for line in old + flaky:
                print("    | " + line)
        print("  A check lists every test it saw fail, also one an earlier landing broke. The break belongs to the "
              "earliest landing whose check shows it: 'hand-in.py reds' names the landings each open red came after.")
        return 4
    if not lines:
        print("Not checked: Landfall has written no note on {}. It writes one as soon as a landing waits for its "
              "check, so its server is not checking this landing. Go on, and say so in your report: {}."
              .format(commit[:9], covered()))
        return 3
    ran = [l for l in lines if l.endswith(("(passed)", FLAKY) + OLD)]
    # The note says how many tests ran. When it lists another number of results, some are missing or extra, so
    # it is not a finished check, and reading it again will not change it.
    said = [re.match(r"Ran (\d+) of ", l) for l in lines if l.startswith("Ran ")]
    said = [int(m.group(1)) for m in said if m]
    if lines[0].startswith(CHECKED) and said and said[0] != len(ran):
        print("Not checked: Landfall's note on {} says it ran {} and lists {}, so results are missing or extra. "
              "Reading again will not change it: say so in your report. The note says:".format(
                  commit[:9], said[0], len(ran)))
        for line in lines[-12:]:
            print("    | " + line)
        return 3
    # Passed only when the note is a finished check and nothing else: every line is one of a finished check's own
    # opening lines or a test that passed. A check cut short lists what it picked and never ran, so it is not one.
    if lines[0].startswith(CHECKED) and ran and all(l in ran or l.startswith(OPENING) for l in lines):
        if old:
            print("Old failure: Landfall's check of {} ran {} and found no new break, but {} still failing:".format(
                commit[:9], len(ran), len(old)))
        else:
            print("Passed: Landfall's check of {} ran {} and every one passed{}".format(
                commit[:9], len(ran), ", some only when run again:" if flaky else "."))
        for line in old + flaky:
            print("    | " + line)
        if old:
            print("  When this landing was made to fix one of these, the fix did not work. 'hand-in.py reds' says "
                  "which have an open red.")
        return 10 if old else 0
    print("Not checked: Landfall's note on {} is not a finished check with every test run, and it will not change. "
          "Go on, and put what it says in your report: {}. The note says:".format(commit[:9], covered()))
    for line in lines[-12:]:
        print("    | " + line)
    return 3


def main(argv):
    if argv == ["commit"]:
        return commit()
    if argv == ["answer"]:
        return answer()
    if argv == ["reds"]:
        return reds()
    if len(argv) == 2 and argv[0] == "claim":
        return claim(argv[1])
    if len(argv) == 2 and argv[0] == "release":
        return release(argv[1])
    if len(argv) == 3 and argv[0] == "close":
        return close(argv[1], argv[2])
    if len(argv) == 2 and argv[0] == "check":
        return check(argv[1])
    print("usage: hand-in.py commit | answer | reds | claim <red> | release <branch> | close <red> \"<why>\" | "
          "check <landing commit>")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
