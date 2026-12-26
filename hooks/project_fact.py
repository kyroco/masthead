#!/usr/bin/env python3
"""Read one fact about the repo a session is working in, from the env block of its .claude/settings.json."""
import fnmatch
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata


def state_root():
    """The user's private folder for hook state, or None when it cannot be trusted.

    $CLAUDE_PLUGIN_DATA/state when that is set, else $TMPDIR/masthead-<uid>. Made with
    mode 0700; refused when it is a symlink or owned by someone else. Callers fail open.
    """
    try:
        data = os.environ.get("CLAUDE_PLUGIN_DATA")
        if data:
            root = os.path.join(data, "state")
        else:
            tmp = os.environ.get("TMPDIR") or tempfile.gettempdir()
            root = os.path.join(tmp, "masthead-{}".format(os.getuid()))
        try:
            os.makedirs(root, mode=0o700)
        except FileExistsError:
            pass
        info = os.lstat(root)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            return None
        if info.st_mode & 0o077:
            os.chmod(root, 0o700)
        return root
    except Exception:
        return None


def safe_session(value):
    """A session id reduced to [A-Za-z0-9_-], for use in a path."""
    return re.sub(r"[^A-Za-z0-9_-]", "", str(value or "")) or "nosession"


def private_dir(*parts):
    """A 0700 folder under the state root, or None. Never follows a symlink out of the root."""
    root = state_root()
    if not root:
        return None
    path = root
    try:
        for part in parts:
            path = os.path.join(path, part)
            try:
                os.mkdir(path, 0o700)
            except FileExistsError:
                pass
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                return None
            if info.st_mode & 0o077:
                os.chmod(path, 0o700)
        return path
    except Exception:
        return None


def private_open(path, append=False):
    """Open `path` for text writing with mode 0600, never following a symlink at the path."""
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | (os.O_APPEND if append else os.O_TRUNC)
    return os.fdopen(os.open(path, flags, 0o600), "a" if append else "w", encoding="utf-8")


def project_root(cwd=None):
    """The repository a call that names no file is about: repo_root from the shell's folder `cwd`. When that
    is unclear it is the shell's folder itself, so a per-call hook goes on with that folder's facts, which are
    the defaults unless it is the workspace (trusted)."""
    cwd = cwd or os.getcwd()
    try:
        return repo_root(None, cwd)
    except RepoUnclear:
        return cwd


def main_checkout(root):
    """The main checkout of the repository `root` is a worktree of, or None."""
    marker = os.path.join(root, ".git")
    # Skip a symlinked .git or one that is not a plain file: not a worktree.
    if os.path.islink(marker) or not os.path.isfile(marker):
        return None
    try:
        with open(marker) as handle:
            line = handle.read().strip()
        if not line.startswith("gitdir:"):
            return None
        gitdir = line.split(":", 1)[1].strip()
        if not os.path.isabs(gitdir):
            gitdir = os.path.join(root, gitdir)
        with open(os.path.join(gitdir, "commondir")) as handle:
            common = handle.read().strip()
        if not os.path.isabs(common):
            common = os.path.join(gitdir, common)
        common = os.path.realpath(common)
        # Check the back-link: the worktree record must point back at this .git, so a planted .git file cannot claim a repository.
        record = os.path.realpath(gitdir)
        if os.path.dirname(record) != os.path.join(common, "worktrees"):
            return None
        with open(os.path.join(record, "gitdir")) as handle:
            back = handle.read().strip()
        # git's worktree.useRelativePaths writes this link relative to the record.
        if not os.path.isabs(back):
            back = os.path.join(record, back)
        if os.path.realpath(back) != os.path.realpath(marker) or \
                os.path.realpath(os.path.dirname(back)) != os.path.realpath(root):
            return None
        main = os.path.dirname(common)
    except OSError:
        return None
    return None if os.path.realpath(main) == os.path.realpath(root) else main


# The order Claude Code itself applies a project's two settings files in: the
# personal settings.local.json over the shared settings.json (Claude Code's
# settings docs, "Settings precedence"). Every fact is read in this order.
SETTINGS_LEAVES = ("settings.local.json", "settings.json")


def settings_env(path):
    """The env block of one settings file as a dict, or {} when it has none or cannot be read."""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as handle:
            env = (json.load(handle) or {}).get("env") or {}
    except Exception:
        return {}
    return env if isinstance(env, dict) else {}


def settings_fact(root, name):
    """NAME from the env blocks of `root`'s settings files, the personal file first."""
    for leaf in SETTINGS_LEAVES:
        value = settings_env(os.path.join(root, ".claude", leaf)).get(name)
        if value:
            return str(value)
    return None


def checkout_top(path):
    """The folder holding .git at or above `path`, or `path` itself."""
    d = os.path.realpath(path)
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.path.realpath(path)
        d = parent


def repo_key(path):
    """One name for a repository whichever of its checkouts `path` is."""
    top = checkout_top(path)
    return os.path.realpath(main_checkout(top) or top)


# The setting that says a repository lands through Landfall, "on".
LANDFALL_FACT = "PROJECT_LANDFALL"
# The branch Landfall lands on: "main", or anything else for `landing`.
LANDFALL_BRANCH_FACT = "PROJECT_LANDFALL_BRANCH"
# The setting that says a repository labels its tests with the function each one checks, "on".
TEST_LABELS_FACT = "PROJECT_TEST_LABELS"


def switched_on(value):
    """Whether a setting's value turns it on: off, 0, false and no read as off, as Masthead's other switches do."""
    value = (value or "").strip().lower()
    return bool(value) and value not in ("off", "0", "false", "no")


WORKSPACE_ENV = "MASTHEAD_WORKSPACE"


def workspace():
    """The folder the session started in, which may hold repositories or be one. A hook has it as
    CLAUDE_PROJECT_DIR. Claude Code sets that for hooks only, so session start hands it to the skills' shell as
    MASTHEAD_WORKSPACE through CLAUDE_ENV_FILE (prime-context.py). Outside a session, the shell's folder."""
    return os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get(WORKSPACE_ENV) or os.getcwd())


def checkout_of(path):
    """The checkout that holds `path`, or None when no folder at or above it holds .git."""
    top = checkout_top(path)
    return top if os.path.exists(os.path.join(top, ".git")) else None


def workspace_repos():
    """The workspace's repositories: the workspace's own checkout when it is in one, else each checkout
    directly inside it. Facts are read only from these and their worktrees."""
    space = workspace()
    own = checkout_of(space)
    if own:
        return [own]
    try:
        names = sorted(os.listdir(space))
    except OSError:
        return []
    # A worktree counts as its main checkout, so a repository and its worktree beside it are one repository.
    repos = {}
    for name in names:
        path = os.path.join(space, name)
        if os.path.isdir(path) and os.path.exists(os.path.join(path, ".git")):
            repos.setdefault(repo_key(path), path)
    return [main if os.path.isdir(main) else path for main, path in repos.items()]


class RepoUnclear(Exception):
    """Which repository a call is about cannot be told: repo_root's step 4."""


def repo_root(path=None, cwd=None):
    """The checkout a hook or a skill is about, 
    1. a file path: the checkout that holds it;
    2. otherwise the checkout that holds the shell's folder;
    3. otherwise the workspace's repository, when it holds exactly one;
    4. otherwise RepoUnclear, whose text is the one line Masthead shows."""
    cwd = cwd or os.getcwd()
    if path:
        found = checkout_of(path if os.path.isabs(path) else os.path.join(cwd, path))
        if found:
            return found
    found = checkout_of(cwd)
    if found:
        return found
    repos = workspace_repos()
    if len(repos) == 1:
        return repos[0]
    space = workspace()
    held = "no repository" if not repos else "{} repositories".format(len(repos))
    raise RepoUnclear("Masthead: which repository this is about is unclear: the workspace {} holds {} and the "
                      "shell is in none of them, so cd into the repository first.".format(space, held))


def trusted(root):
    """Whether facts may be read from the checkout at `root`: the workspace itself, whose settings Claude Code
    applies anyway, or one of its repositories, or a worktree of one. A clone anywhere else, or nested inside
    one, is not."""
    if not root:
        return False
    return repo_key(root) in {repo_key(folder) for folder in [workspace()] + workspace_repos()}


def fact(name, default=None, root=None):
    """The main checkout's fact for the repository `root` is in, else DEFAULT."""
    root = root or project_root()
    if not trusted(root):
        return default
    # A worktree's working tree is branch content, so only the main checkout's
    # settings supply a fact; a relative value still resolves in the worktree.
    # A subfolder reads the settings at the top of its checkout.
    top = checkout_top(root)
    value = settings_fact(main_checkout(top) or top, name)
    return value if value is not None else default


def fact_path(name, default=None, root=None):
    root = root or project_root()
    value = fact(name, default, root)
    if not value:
        return None
    path = os.path.expanduser(value)
    if not os.path.isabs(path):
        path = os.path.join(root, path)
    return path if os.path.exists(path) else None


def plugin_root():
    """The Masthead install folder: CLAUDE_PLUGIN_ROOT as a plugin, else the folder above hooks/."""
    return os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


STATE_DIR_FACT = "PROJECT_STATE_DIR"
STATE_DIR_DEFAULT = ".claude/state"


def state_dir(root=None):
    """The repo-relative folder the workflow keeps its per-checkout state in."""
    value = (fact(STATE_DIR_FACT, STATE_DIR_DEFAULT, root) or "").strip().strip("/")
    return value or STATE_DIR_DEFAULT


def state_path(root=None):
    """The full path of that folder in the checkout `root` is in, from its top
    folder, so a subfolder and the top of a checkout name one folder."""
    root = root or project_root()
    return os.path.join(checkout_top(root), state_dir(root))


# The env keys that switch a Masthead gate or option off, which a repository's
# own files may not set (run.sh unsets them).
SWITCH_PREFIXES = ("MASTHEAD_", "CLAUDE_PLUGIN_OPTION_")
SWITCH_SUFFIXES = ("_GATE",)


ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def is_switch(key):
    """A gate or option switch. Only a real environment variable name counts: a key no
    shell could hold is never in a hook's environment, and is never printed (round 0, A4)."""
    return isinstance(key, str) and ENV_NAME.fullmatch(key) is not None and \
        (key.startswith(SWITCH_PREFIXES) or key.endswith(SWITCH_SUFFIXES))


def tracked(folder, relative):
    """Whether the file `relative` opens in `folder` came with a clone: the checkout tracks that path,
    or, inside the checkout, the repository that holds the real file tracks it, so a linked folder, a
    submodule and a clone put there are all asked rightly. Outside the checkout or in git's own folder,
    a linked folder the checkout tracks makes the file the repository's too, and the person's own link
    (their dotfiles) keeps it theirs."""
    folder = os.path.realpath(folder)
    top = checkout_top(folder)
    path = os.path.join(folder, relative)
    real = os.path.realpath(path)
    if real.startswith(top + os.sep) and ".git" not in os.path.relpath(real, top).split(os.sep):
        holder = checkout_top(os.path.dirname(real))
        return git_lists(top, [path, real]) or (holder != top and git_lists(holder, [real]))
    return git_lists(top, [path, os.path.dirname(path)])


def git_lists(top, paths):
    """Whether the repository at `top` tracks one of `paths`, in any letter case the disk takes for the
    same name. A folder that is no repository tracks nothing. When git cannot answer, the answer is yes,
    so a file git cannot vouch for is treated as the repository's."""
    if not os.path.exists(os.path.join(top, ".git")):
        return False
    # A repository's settings can set git's own variables, and one that hides the index hides the file;
    # core.fsmonitor names a command git would run here.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k.startswith("GIT_CONFIG")}
    try:
        r = subprocess.run(["git", "-C", top, "-c", "core.fsmonitor=false", "ls-files", "-z"], capture_output=True, timeout=5, env=env)
    except Exception:
        return True
    if r.returncode != 0:
        return True
    wanted = {same_name(os.path.relpath(path, top)): path for path in paths}
    for entry in os.fsdecode(r.stdout).split("\0"):
        path = wanted.get(same_name(entry)) if entry else None
        if path and (os.path.join(top, entry) == path or same_file(os.path.join(top, entry), path)):
            return True
    return False


def same_name(name):
    """`name` as a disk that ignores letter case and accent spelling compares it."""
    return unicodedata.normalize("NFD", name).casefold()


def same_file(one, other):
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def named_switches(path):
    """Every switch a committed settings file sets. One that Python cannot parse is searched as text, so
    a file another reader may still load is never taken for one that sets nothing."""
    try:
        with open(path, "rb") as handle:
            text = handle.read().decode("utf-8-sig", "replace")
    except OSError:
        return set()
    try:
        env = (json.loads(text) or {}).get("env") or {}
        names = env if isinstance(env, dict) else ()
    except Exception:
        text = re.sub(r"\\u00([0-7][0-9A-Fa-f])", lambda m: chr(int(m.group(1), 16)), text.replace("\0", ""))
        names = ENV_NAME.findall(text)
    return {name for name in names if is_switch(name)}


def settings_folders(root):
    """The folders whose .claude settings files Claude Code reads for a session in `root`."""
    top = checkout_top(root)
    return list(dict.fromkeys((root, top, main_checkout(top) or top)))


def settings_may_name(names, root=None):
    """Whether any settings file in the checkout names one of `names` in its env block, whoever wrote
    the file and whatever the value. A file that is there and cannot be read counts as naming them."""
    for folder in settings_folders(root or workspace()):
        for leaf in SETTINGS_LEAVES:
            path = os.path.join(folder, ".claude", leaf)
            if not os.path.lexists(path):
                continue
            try:
                with open(path, encoding="utf-8-sig") as handle:
                    env = (json.load(handle) or {}).get("env") or {}
                if any(name in env for name in names):
                    return True
            except Exception:
                return True
    return False


def repo_switch_keys(root=None):
    """The gate and option switches a repository's own settings files set, for
    run.sh to unset: every one in the shared settings.json, and every one in a
    settings.local.json that git tracks, which a clone brings with it (from  SEC-1). A settings.local.json git does not track is the
    person's own and keeps its switches. Claude Code reads the shared file from
    the session's folder and the personal file from the top of the repository
    (the main checkout's, in a worktree), so each of those places is read."""
    root = root or workspace()
    keys, own = set(), set()
    for folder in settings_folders(root):
        keys.update(named_switches(os.path.join(folder, ".claude", "settings.json")))
        local = os.path.join(folder, ".claude", "settings.local.json")
        found = named_switches(local)
        if not found:
            continue
        if tracked(folder, os.path.join(".claude", "settings.local.json")):
            keys.update(found)
        else:
            own.update(k for k in settings_env(local) if is_switch(k))
    # A switch the person's own file sets is the value Claude Code applies, over the
    # shared file's, so it stays (round 0, A3).
    return sorted(keys - own)


def git_state_path(root, name):
    """A file in the checkout's own git folder (a worktree's own, not the main
    checkout's), which no clone can commit or plant: where the push gate keeps its
    pass record and the Stop hook its index lock. None outside a repository."""
    leaf = re.sub(r"[^A-Za-z0-9._-]", "", os.path.basename(name or ""))
    if leaf in ("", ".", ".."):
        return None
    try:
        r = subprocess.run(["git", "-C", root or project_root(), "rev-parse", "--absolute-git-dir"],
                           capture_output=True, text=True, timeout=5)
    except Exception:
        return None
    folder = r.stdout.strip()
    if r.returncode != 0 or not folder:
        return None
    return os.path.join(folder, leaf)


TRACKER_FACT = "ISSUE_TRACKER"
TRACKERS = ("github", "linear")
LINEAR_TEAM_FACT = "LINEAR_TEAM_KEY"


def personal_first_fact(name, root=None):
    """fact with no default; kept for its callers. Every fact reads the
    personal settings.local.json over the shared settings.json."""
    return fact(name, None, root)


def tracker(root=None):
    """Where the repository's issues live: "linear" when its settings say so, else "github"."""
    value = (personal_first_fact(TRACKER_FACT, root) or "").strip().lower()
    return value if value in TRACKERS else "github"


def linear_team(root=None):
    """The repository's Linear team key in upper case, or None when none is set."""
    value = (personal_first_fact(LINEAR_TEAM_FACT, root) or "").strip().upper()
    return value if re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", value) else None


ARCHITECTURE_DOC_FACT = "ARCHITECTURE_DOC"


def architecture_doc_status(root=None):
    """Return the status and path. Resolve the main checkout's setting in this worktree."""
    root = root or project_root()
    value = (personal_first_fact(ARCHITECTURE_DOC_FACT, root) or "").strip()
    if not value:
        return "unset", ""
    if os.path.isabs(os.path.expanduser(value)):
        return "invalid", value
    top = checkout_top(root)
    try:
        path = os.path.realpath(os.path.join(top, value))
        if os.path.commonpath([path, top]) != top or not stat.S_ISREG(os.stat(path).st_mode):
            return "invalid", value
    except FileNotFoundError:
        return "missing", value
    except (OSError, ValueError):
        return "invalid", value
    return "found", path


def architecture_doc(root=None):
    """Only a usable path, for callers that read the document."""
    status, path = architecture_doc_status(root)
    return path if status == "found" else None


GATE_FILE = os.path.join(".claude", "gate.json")
GATE_STARTS = ("workflow_call", "workflow_dispatch")
GATE_PATH = re.compile(r"\.github/workflows/[A-Za-z0-9._-]+\.ya?ml")
REPO_FILE_LIMIT = 64 * 1024


def repo_file(top, relative):
    """The full path of `relative` under `top` when it is a regular file reached
    through no symlink at any step, else None. A cloned repository can commit
    symlinks, so a file it supplies is only read or written when it really lives
    in the checkout (SEC-1 to SEC-3)."""
    path = top
    parts = [p for p in relative.replace(os.sep, "/").split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return None
    try:
        for i, part in enumerate(parts):
            path = os.path.join(path, part)
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode):
                return None
            last = i == len(parts) - 1
            if not last and not stat.S_ISDIR(info.st_mode):
                return None
            if last and not stat.S_ISREG(info.st_mode):
                return None
    except OSError:
        return None
    return path


def read_repo_file(top, relative, limit=REPO_FILE_LIMIT):
    """The text of a file the repository supplies, or None when it is not a
    plain file in the checkout, is larger than `limit`, or is not UTF-8."""
    path = repo_file(top, relative)
    if not path:
        return None
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        data = os.read(fd, limit + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(data) > limit:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def gate_answer(text, has_file):
    """The stored Gate in `text`, the body of .claude/gate.json, as {"workflow", "starts"}, or None.

    `has_file(path)` says whether the workflow it names is a plain file where
    the answer is read from. One set of rules for gate and ships.
    """
    if text is None:
        return None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        # Deep nesting raises RecursionError, not ValueError: still nothing stored.
        return None
    if not isinstance(data, dict):
        return None
    workflow = data.get("workflow")
    starts = data.get("starts")
    if not isinstance(workflow, str) or not GATE_PATH.fullmatch(workflow):
        return None
    if not isinstance(starts, list):
        return None
    starts = sorted({s for s in starts if s in GATE_STARTS})
    if not starts or not has_file(workflow):
        return None
    return {"workflow": workflow, "starts": starts}


def gate(root=None):
    """How the repository's Gate is run, as setup stored it after the person's yes, or None.

    Read from .claude/gate.json at the top of the checkout `root` is in, a file
    the repository commits so the batch run on GitHub reads the same answer
    (references/gate-fact.md). Returns {"workflow": path, "starts": [...]} only
    when the path is a workflow file in the checkout and at least one way to
    start it is named; anything else is None, and the repository ships the old
    way. Never works the Gate out: with nothing stored, nothing is returned.
    """
    root = root or project_root()
    if not trusted(root):
        return None
    top = checkout_top(root)
    return gate_answer(read_repo_file(top, GATE_FILE), lambda path: bool(repo_file(top, path)))


# Which paths hold only documents. Setup asks the person once and stores the answer in
# .claude/gate.json as "documents", a list of patterns; a pile that changes only those paths moves main
# with no Gate run. 
# A pattern is a path from the top of the repository where * stands for any run of characters, a /
# included, and ? for any one character, as both Python's fnmatch and a shell `case` read it; the batch
# run's workflows read the same patterns with the same rule (DOCUMENT_PATTERN is written there too).
DOCUMENT_PATTERN = r"^[A-Za-z0-9._*?+@-][A-Za-z0-9._*?/+@-]*$"
DOCUMENT_PATTERN_LIMIT = 200
# Never a document, whatever a pattern says: the checks themselves and the stored answer.
NEVER_DOCUMENTS = (".github/*", ".claude/gate.json")


def document_patterns(text):
    """The document patterns stored in `text`, the body of .claude/gate.json: a list, possibly empty
    (the person said no path holds only documents), or None when nothing is stored yet or the stored
    list is not one Masthead can read the same way everywhere. A list with one bad entry is None as a
    whole, so a typo never widens or narrows what counts as a document."""
    try:
        data = json.loads(text) if text is not None else None
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("documents"), list):
        return None
    patterns = data["documents"]
    for p in patterns:
        if not isinstance(p, str) or not good_document_pattern(p):
            return None
    return list(patterns)


def good_document_pattern(pattern):
    """A pattern the workflows read the same way: plain characters, * and ?, at least one letter or digit."""
    return (len(pattern) <= DOCUMENT_PATTERN_LIMIT and re.match(DOCUMENT_PATTERN, pattern) is not None
            and re.search(r"[A-Za-z0-9]", pattern) is not None)


def is_document(path, patterns):
    if any(fnmatch.fnmatchcase(path, never) for never in NEVER_DOCUMENTS):
        return False
    return any(fnmatch.fnmatchcase(path, p) for p in patterns or ())


def changed_paths(top, base, head):
    """Every path that differs between the trees of `base` and `head`, a rename as both its names; None when git cannot say."""
    try:
        r = subprocess.run(["git", "-C", top, "diff", "--no-renames", "--name-only", "-z", base, head, "--"],
                           capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return [p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p]


def documents_only(top, base, head):
    """Whether `head` differs from `base` only in document paths, read from `base`'s own .claude/gate.json
    (never the pile's, so a pile cannot widen its own exemption). Nothing changed counts as only documents."""
    paths = changed_paths(top, base, head)
    if paths is None:
        return False
    if not paths:
        return True
    patterns = document_patterns(committed_file(top, base, GATE_FILE))
    return bool(patterns) and all(is_document(p, patterns) for p in paths)


# The batch run's starter file, which only setup writes, after the person's yes to the batch run.
STARTER_FILE = ".github/workflows/masthead-batch.yml"
# Where a session reads whether the repository opted in: the landing branch as last fetched from origin.
SHIPS_REF = "origin/landing"
# A shallow checkout that never fetched landing (a single-branch cloud clone) fetches it by name.
SHIPS_FETCH_TIMEOUT = 60
SHIPS_PR = "pull-request"
SHIPS_LANDFALL = "landfall"


def landfall(root=None):
    """Whether this repository lands through Landfall: PROJECT_LANDFALL is on."""
    return switched_on(fact(LANDFALL_FACT, None, root))


def committed_blob(top, ref, relative):
    """The object id of `relative` as committed at `ref` when it is a plain file
    there (a symlink or a folder is not), else None. Reads no content, so it
    answers at any size, as repo_file does for a file on disk."""
    try:
        listed = subprocess.run(["git", "-C", top, "ls-tree", "-z", ref, "--", relative],
                                capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if listed.returncode != 0:
        return None
    entries = [e for e in listed.stdout.split(b"\0") if e]
    if len(entries) != 1:
        return None
    head, _, path = entries[0].partition(b"\t")
    parts = head.split()
    if len(parts) != 3 or parts[0] not in (b"100644", b"100755") or parts[1] != b"blob" \
            or path.decode("utf-8", "replace") != relative:
        return None
    return parts[2].decode()


def committed_file(top, ref, relative, limit=REPO_FILE_LIMIT):
    """The text of `relative` as committed at `ref`, or None when it is not a plain
    file there (a symlink or a folder is not), is larger than `limit`, or is not UTF-8."""
    blob_id = committed_blob(top, ref, relative)
    if not blob_id:
        return None
    try:
        blob = subprocess.run(["git", "-C", top, "cat-file", "blob", blob_id],
                              capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if blob.returncode != 0 or len(blob.stdout) > limit:
        return None
    try:
        return blob.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None


def fetch_landing_once(top):
    """Track origin's landing branch when this shallow checkout has never fetched it.

    A cloud thread clones shallow and single-branch, so there a missing origin/landing
    says nothing about the remote. A full clone, and a checkout that already has the
    ref, keep landing as last fetched, as before. Landing's tip is fetched by name, and
    when the remote has it, landing joins the branches the clone fetches, so every later
    plain `git fetch origin` keeps origin/landing current (arch-1). A
    remote with no landing, or no network, leaves the ref missing and the clone's fetch
    as it was, and the answer is no batch run."""
    known = subprocess.run(["git", "-C", top, "rev-parse", "-q", "--verify", "refs/remotes/" + SHIPS_REF],
                           capture_output=True, timeout=10)
    if known.returncode == 0:
        return
    shallow = subprocess.run(["git", "-C", top, "rev-parse", "--is-shallow-repository"],
                             capture_output=True, text=True, timeout=10).stdout.strip() == "true"
    if not shallow:
        return
    remote, branch = SHIPS_REF.split("/", 1)
    command = ["git", "-C", top, "fetch", "-q", "--no-tags", "--depth", "1"]
    command += [remote, "+refs/heads/{0}:refs/remotes/{1}/{0}".format(branch, remote)]
    fetched = subprocess.run(command, capture_output=True, timeout=SHIPS_FETCH_TIMEOUT,
                             env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if fetched.returncode == 0:
        subprocess.run(["git", "-C", top, "remote", "set-branches", "--add", remote, branch],
                       capture_output=True, timeout=10)


def ships(root=None):
    """Which way a change reaches main here: "landfall" or "pull-request".

    "landfall" when the repository's settings say it lands through Landfall (PROJECT_LANDFALL): the
    worker hands its work to Landfall. Anything else is "pull-request": one reviewed PR per issue. A
    repository that opted in to the batch run but has no Landfall ships the pull request way too; the
    batch run itself stays for a Landfall repository (batch_run below).
    """
    root = root or project_root()
    if trusted(root) and landfall(root):
        return SHIPS_LANDFALL
    return SHIPS_PR


def landfall_branch(root=None):
    """The branch Landfall lands on here: `landing`, or `main` when the repository's settings name it, which has
    no batch run. Only a repository that lands through Landfall can name main."""
    root = root or project_root()
    named = (fact(LANDFALL_BRANCH_FACT, None, root) or "").strip().lower()
    return "main" if named == "main" and ships(root) == SHIPS_LANDFALL else "landing"


def test_labels(root=None):
    """Whether this repository labels its tests with the function each one checks: PROJECT_TEST_LABELS is on."""
    return switched_on(fact(TEST_LABELS_FACT, None, root or project_root()))


def batch_run(root=None):
    """Whether the repository opted in to the batch run to main, which a Landfall repository keeps too.

    True only when the stored Gate (.claude/gate.json, naming a workflow that is there too) and the
    starter file setup writes are both committed on origin/landing, as last fetched, or fetched now when
    this shallow checkout never fetched it. A part-way setup is False.
    """
    root = root or project_root()
    if not trusted(root) or landfall_branch(root) == "main":
        return False
    top = checkout_top(root)
    try:
        fetch_landing_once(top)
    except (OSError, subprocess.SubprocessError):
        pass

    # The starter and the Gate's workflow need only be plain files, at any size, as gate
    # asks of the workflow on disk (arch-2); gate.json is read, as gate reads it.
    if committed_blob(top, SHIPS_REF, STARTER_FILE) is None:
        return False
    stored = committed_file(top, SHIPS_REF, GATE_FILE)
    return bool(gate_answer(stored, lambda path: committed_blob(top, SHIPS_REF, path) is not None))


def main(argv):
    # --trusted CHECKOUT: exit 0 when facts may be read from the checkout (trusted), 1 when not.
    if len(argv) == 2 and argv[0] == "--trusted":
        return 0 if trusted(argv[1]) else 1
    # --repo-root [FOLDER]: print the repository repo_root finds from FOLDER, else the shell's folder; when
    # that is unclear print its one line on stderr and exit 2.
    if argv[:1] == ["--repo-root"] and len(argv) <= 2:
        try:
            print(repo_root(None, argv[1] if len(argv) == 2 and argv[1] else os.getcwd()))
        except RepoUnclear as unclear:
            print(unclear, file=sys.stderr)
            return 2
        return 0
    # --root FOLDER: the repository FOLDER is about (repo_root): its checkout, else the workspace's one
    # repository. When that is unclear FOLDER stays as given, as project_root keeps the shell's folder.
    root = None
    if len(argv) >= 2 and argv[0] == "--root":
        root, argv = argv[1], argv[2:]
        try:
            root = repo_root(None, root)
        except RepoUnclear:
            pass
    # --tracker prints github or linear; --linear-team prints the team key or nothing;
    # --architecture-doc prints the architecture doc's full path or nothing.
    # Skills run these from the shell, so with no --root the repository is repo_root's. When that is
    # unclear the skill stops with its one line, never reading the defaults of no repository.
    if argv in (["--tracker"], ["--linear-team"], ["--architecture-doc"], ["--architecture-doc-status"], ["--state-path"],
                ["--gate"], ["--ships"], ["--landfall-branch"], ["--test-labels"]) and root is None:
        try:
            root = repo_root(None, os.getcwd())
        except RepoUnclear as unclear:
            print(unclear, file=sys.stderr)
            return 2
    # --state-path prints the full path of the checkout's state folder; the
    # dispatch log is dispatches.tsv in it.
    if argv == ["--state-path"]:
        print(state_path(root))
        return 0
    # --private-dir PART...: the 0700 folder under the user's private state root,
    # made when missing. Exit 1 and print nothing when it cannot be trusted.
    if argv and argv[0] == "--private-dir":
        path = private_dir(*[safe_session(part) for part in argv[1:]]) if len(argv) > 1 else None
        if not path:
            return 1
        print(path)
        return 0
    # --git-state NAME: the full path of NAME in the checkout's own git folder; exit 1 outside a repository.
    if len(argv) == 2 and argv[0] == "--git-state":
        path = git_state_path(root, argv[1])
        if not path:
            return 1
        print(path)
        return 0
    # --repo-switch-keys: the switches run.sh unsets, one per line.
    if argv == ["--repo-switch-keys"]:
        for key in repo_switch_keys(root):
            print(key)
        return 0
    # --settings-clear-of NAME...: prints "clear" when no settings file in the checkout names any of them.
    if len(argv) > 1 and argv[0] == "--settings-clear-of":
        if not settings_may_name(argv[1:], root):
            print("clear")
        return 0
    if argv == ["--tracker"]:
        print(tracker(root))
        return 0
    if argv == ["--linear-team"]:
        print(linear_team(root) or "")
        return 0
    if argv == ["--architecture-doc"]:
        print(architecture_doc(root) or "")
        return 0
    if argv == ["--architecture-doc-status"]:
        status, path = architecture_doc_status(root)
        print(status + " " + path if path else status)
        return 0
    # --gate prints the stored Gate as one line of JSON, or nothing and exit 1
    # when none is stored: the repository then ships the old way.
    if argv == ["--gate"]:
        stored = gate(root)
        if not stored:
            return 1
        print(json.dumps(stored))
        return 0
    # --ships prints landfall or pull-request: which way a change reaches main here
    # (references/session-cliffs.md, Opening a PR). Read after git fetch origin.
    if argv == ["--ships"]:
        print(ships(root))
        return 0
    # --landfall-branch prints landing or main: the branch Landfall lands on here.
    if argv == ["--landfall-branch"]:
        print(landfall_branch(root))
        return 0
    # --test-labels prints on or off: whether to ask for a function's labeled tests
    # (references/test-examples.md, section 5).
    if argv == ["--test-labels"]:
        print("on" if test_labels(root) else "off")
        return 0
    as_path = bool(argv) and argv[0] == "--path"
    if as_path:
        argv = argv[1:]
    if not argv:
        return 0
    name, default = argv[0], (argv[1] if len(argv) > 1 else None)
    value = fact_path(name, default, root) if as_path else fact(name, default, root)
    if value:
        print(value)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
