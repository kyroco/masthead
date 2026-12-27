#!/usr/bin/env bash
# hard-gate.sh -- the done gate for every stack: a PreToolUse hook on Bash that runs on `git push` and `gh pr create`,
# and on a GitHub connector's create_pull_request.
# It blocks (exit 2) when a check on the files the branch changed fails; every other command passes.

set -uo pipefail

case "${MASTHEAD_DONE_GATE:-on}" in off|0|false|no) exit 0 ;; esac

_HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)"
# Print one fact about the repo at ROOT, or nothing.
project_fact() {
  local root="$1"
  shift
  python3 "$_HOOK_DIR/project_fact.py" --root "$root" "$@" 2>/dev/null
}

# Read the PreToolUse JSON and gate only a command that pushes or opens a PR; the match is loose on purpose.
_PAYLOAD=""
if [ ! -t 0 ]; then
  _PAYLOAD="$(cat 2>/dev/null || true)"
fi
# Pass any call that is not a push before starting an interpreter.
case "$_PAYLOAD" in
  *push*|*"pr create"*|*create-pr*|*create_pull_request*) ;;
  *) exit 0 ;;
esac
# Parse the payload in one python3 call: the cwd on the first line, the command after it.
# A GitHub connector's create_pull_request opens a PR the way `gh pr create` does, so it is read as that (issue #27).
_PARSED="$(printf '%s' "$_PAYLOAD" | python3 -c 'import json,re,sys
try: d=json.load(sys.stdin)
except Exception: sys.exit(0)
print(d.get("cwd",""))
if re.match(r"^mcp__.+__create_pull_request$", str(d.get("tool_name") or "")): print("gh pr create")
else: print((d.get("tool_input") or {}).get("command",""))' 2>/dev/null || true)"
_CWD="$(printf '%s\n' "$_PARSED" | head -1)"
_CMD="$(printf '%s\n' "$_PARSED" | tail -n +2)"
# The Python that reads the words of the command. It is held in a plain here-document, outside any $,
# because bash 3.2 reads a quote or a backtick in a here-document nested inside $ as its own.
_CMD_READER=""
IFS= read -r -d '' _CMD_READER <<'PYEOF' || true
import re, subprocess, sys
# What a push sends, from the command CMD and the tree of HEAD: skip, check, or other REFSPEC.
cmd, head_tree = sys.argv[1], sys.argv[2]
VALUED = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}


def shell_words(seg):
    """Split one command into words the way a shell does, leaving out its redirections:
    2>&1, >file, >>file, &>file, <file, and an operator whose target is the next word.
    A quoted or escaped > or < is part of a word, as it is to the shell."""
    words, cur, plain, drop, i, n = [], None, True, False, 0, len(seg)
    while i <= n:
        c = seg[i] if i < n else " "
        redirect = c in "<>" or (c == "&" and seg[i + 1:i + 2] == ">")
        if c in " \t\r\n" or redirect:
            # A word made only of the bare digits 0 to 9, right against the operator, is its file descriptor.
            # Only those ten: str.isdigit and \d also take digits of other scripts, which the shell reads as a word.
            if redirect and cur is not None and plain and re.fullmatch(r"[0-9]+", cur):
                cur = None
            if cur is not None:
                if drop:
                    drop = False  # this word was the target of the redirect before it
                else:
                    words.append(cur)
            cur, plain = None, True
            if redirect:
                while i < n and seg[i] in "<>&|":
                    i += 1
                drop = True
                continue
        elif c == "'":
            end = seg.find("'", i + 1)
            if end < 0:
                raise ValueError("no closing quote")
            cur, plain, i = (cur or "") + seg[i + 1:end], False, end
        elif c == '"':
            cur, plain, i = cur or "", False, i + 1
            while i < n and seg[i] != '"':
                if seg[i] == "\\" and seg[i + 1:i + 2] in ('"', "\\", "$", "`"):
                    i += 1
                cur += seg[i]
                i += 1
            if i >= n:
                raise ValueError("no closing quote")
        elif c == "\\":
            if i + 1 >= n:
                raise ValueError("nothing after the backslash")
            cur, plain, i = (cur or "") + seg[i + 1], False, i + 1
        else:
            cur = (cur or "") + c
        i += 1
    return words


def loose_words(seg):
    """The same for a piece shell_words cannot read (a quote cut in half): split on spaces, drop what is shaped like a redirect."""
    words, drop = [], False
    for word in seg.split():
        if drop:
            drop = False
        elif re.match(r"^([0-9]*|&)[<>]", word):
            drop = re.match(r"^([0-9]*|&)[<>]+[&|]?$", word) is not None
        else:
            words.append(word)
    return words


def parts(text):
    """The commands in one command line, cut at newlines, ;, &&, || and |, quotes not read."""
    return re.split(r"\n|;|&&|\|\||\|", text)


def drop_assignments(words):
    while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
        words.pop(0)
    return words


def shell_parts(text):
    """The commands in one command line, cut where the shell cuts them: at a newline, ;, &&, ||, | or a lone &
    that is not inside quotes, with a line continued by a backslash joined first. Also says what the line holds
    that this reader does not follow: a command inside it ($( ), backticks, <( ), >( ), which stay live inside
    double quotes), a command sent to the background, or a here-document. Raises ValueError on a quote left open."""
    pieces, holds, cur, quote, i, n = [], set(), "", None, 0, len(text)
    while i < n:
        c, two = text[i], text[i:i + 2]
        if quote == "'":
            quote = None if c == "'" else quote
        elif c == "\\" and i + 1 < n:
            if text[i + 1] != "\n":
                cur += two
            i += 2
            continue
        elif two == "$(" or c == "`":
            holds.add("a command inside it")
        elif quote == '"':
            quote = None if c == '"' else quote
        elif c in "'\"":
            quote = c
        elif text[i:i + 3] == "<<<":
            cur, i = cur + "<<<", i + 3
            continue
        elif two in ("<(", ">("):
            holds.add("a command inside it")
        elif two == "<<":
            holds.add("a here-document")
        elif two in ("&&", "||") or c in ";|\n":
            pieces.append(cur)
            cur, i = "", i + (2 if two in ("&&", "||") else 1)
            continue
        elif c == "&" and not (text[i - 1:i] in ("<", ">") or text[i + 1:i + 2] == ">"):
            holds.add("a command sent to the background")
            pieces.append(cur)
            cur, i = "", i + 1
            continue
        cur += c
        i += 1
    if quote:
        raise ValueError("no closing quote")
    pieces.append(cur)
    return pieces, holds


# A command that names create-pr.sh is taken for a run of it, whatever else it does and however the name
# reaches the shell (a word, a redirect, a here-string), so it needs the receipt. The top of the gate decides
# the same way: there is no rule that tells a read of the file from a run. One was tried and taken out, because
# every review of it found a new way to run the script past it.
verdict = "check" if "create-pr.sh" in cmd else "skip"
# Two readings of the command, and a push that either one shows is read. The first cuts the line without
# reading quotes, as this gate always has, so a push written inside a quoted command line is still seen. The
# second cuts it where the shell does, so a push whose words a line continuation, or a; or | inside quotes,
# would split is read whole.
readings = []
for seg in parts(cmd):
    try:
        readings.append(shell_words(seg))
    except ValueError:
        readings.append(loose_words(seg))
try:
    second = [shell_words(seg) for seg in shell_parts(cmd)[0]]
except ValueError:
    second = []  # a quote left open: only the first reading stands


def git_sub(words):
    """The git subcommand a command runs, past git's own options, or None when it is not git."""
    words = drop_assignments(list(words))
    if not words or words[0] != "git":
        return None, []
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    return (words[i], words[i + 1:]) if i < len(words) else (None, [])


# The folder rung asks where the push runs: the folders given to git's own -C, ahead of the word push, one
# per line, for the first push of the line. A -C of any other command (grep -C 2, make -C dir) is not read.
# A push inside a quoted word (bash -c "git -C dir push") is read too.
def push_dirs(lines, depth=0):
    for words in lines:
        words = drop_assignments(list(words))
        if words and words[0] == "git":
            dirs, i = [], 1
            while i < len(words) and words[i].startswith("-"):
                if words[i] == "-C" and i + 1 < len(words):
                    dirs.append(words[i + 1])
                i += 2 if words[i] in ("-C", "-c") else 1
            if i < len(words) and words[i] == "push":
                return dirs
        for word in words if depth < 3 else []:
            if "push" in word and re.search(r"\s", word):
                try:
                    inner = push_dirs([shell_words(s) for s in shell_parts(word)[0]], depth + 1)
                except ValueError:
                    continue
                if inner is not None:
                    return inner
    return None


if len(sys.argv) > 3 and sys.argv[3] == "dirs":
    print("\n".join(push_dirs(second or readings) or []))
    sys.exit(0)
# The receipt and the tree are read once, before the line runs (F2). A git command earlier in the
# same line that makes or moves a commit means the push sends a commit nobody checked, so that line is refused
# however the receipt reads. Each reading is walked in order, so a command after the push changes nothing.
MOVERS = {"rebase", "commit", "pull", "merge", "cherry-pick", "reset", "am", "revert", "checkout", "switch"}
# The CI change rung asks another question: which commits does each push of the line send? It
# prints one source per line (a ref, HEAD, or --branches, --all, --tags for a push of many), and "moves SUB"
# when a git command that makes or moves a commit runs ahead of a push.
if len(sys.argv) > 3 and sys.argv[3] == "revs":
    out = ["HEAD"] if "create-pr.sh" in cmd else []
    for ordered in (readings[:], second):
        moved = None
        for words in ordered:
            words = drop_assignments(list(words))
            if re.search(r"(^|\s)gh\s+pr\s+create(\s|$)", " ".join(words)):
                out.append("HEAD")
                continue
            sub, rest = git_sub(words)
            # A branch moved or copied (-f, -m, -c and their capitals) changes what a push of it sends.
            if sub in MOVERS or (sub == "branch" and any(a in ("-f", "--force", "-m", "-M", "-c", "-C") for a in rest)):
                moved = moved or sub
                continue
            if sub != "push" or any(a in ("--delete", "-d") for a in rest):
                continue
            if moved:
                out.append("moves " + moved)
            positional, many, j = [], False, 0
            while j < len(rest):
                a = rest[j]
                if a in ("--all", "--branches", "--mirror", "--tags"):
                    out.append({"--all": "--branches", "--mirror": "--all"}.get(a, a))
                    many = True
                elif a in VALUED:
                    j += 1
                elif not a.startswith("-"):
                    positional.append(a)
                j += 1
            if not positional[1:] and not many:
                out.append("HEAD")
            for spec in positional[1:]:
                src = spec.lstrip("+").split(":", 1)[0]
                if src:
                    out.append(src)
                elif spec.lstrip("+") == ":":
                    out.append("--branches")  # ":" alone pushes every branch origin also has
    print("\n".join(dict.fromkeys(out)))
    sys.exit(0)
# The rungs below ask where each push of the line sends its commits: one branch of origin per
# line, and "?" for a push whose branch this reader cannot name (no refspec, another remote, HEAD or a full
# ref outside refs/heads/ as the target, many branches at once). A "?" gets none of what those rungs allow.
if len(sys.argv) > 3 and sys.argv[3] == "dests":
    out = ["?"] if "create-pr.sh" in cmd else []
    for ordered in (readings[:], second):
        for words in ordered:
            words = drop_assignments(list(words))
            if re.search(r"(^|\s)gh\s+pr\s+create(\s|$)", " ".join(words)):
                out.append("?")
                continue
            sub, rest = git_sub(words)
            if sub != "push" or any(a in ("--delete", "-d") for a in rest):
                continue
            positional, j = [], 0
            while j < len(rest):
                a = rest[j]
                if a in VALUED:
                    j += 1
                elif a.startswith("-"):
                    if a in ("--all", "--branches", "--mirror", "--tags") or a.startswith(("--repo=", "--exec=", "--receive-pack=")):
                        out.append("?")
                else:
                    positional.append(a)
                j += 1
            if len(positional) < 2 or positional[0] != "origin":
                out.append("?")
                continue
            for spec in positional[1:]:
                src, colon, dst = spec.lstrip("+").partition(":")
                if not colon:
                    dst = src
                if not src:
                    continue  # ":branch" deletes it
                if dst.startswith("refs/heads/"):
                    dst = dst[len("refs/heads/"):]
                out.append(dst if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", dst) and dst != "HEAD"
                           and not dst.startswith("refs/") and ".." not in dst else "?")
    print("\n".join(dict.fromkeys(out)))
    sys.exit(0)
# Where Landfall alone moves main, a push passes only when it clearly goes elsewhere. This prints "main" when a
# push of the line goes to main, "?" when one could (no branch named, a spelling or an option this does not know,
# a push inside another command), and nothing when every push names other branches of origin.
if len(sys.argv) > 3 and sys.argv[3] == "past-main":
    PLAIN = {"-u", "--set-upstream", "-f", "--force", "--force-with-lease", "--force-if-includes", "-q", "--quiet",
             "-v", "--verbose", "-n", "--dry-run", "--no-verify", "--porcelain", "--progress", "--tags",
             "--follow-tags", "--delete", "--atomic", "--no-progress"}
    # Commands that only carry the words of a push, such as a search for it or a comment on an issue.
    CARRIES = {"grep", "rg", "echo", "printf", "cat", "sed", "gh"}
    PUSH = r"git\s(.*\s)?push(?=[\s)'\"`;]|$)"

    def config(key):
        return subprocess.run(["git", "config", "--get-all", key], capture_output=True, text=True).stdout.split()

    out = []
    for words in second or readings:
        # A word that starts with # begins a comment.
        words = words[:next((n for n, word in enumerate(words) if word.startswith("#")), len(words))]
        sub, rest = git_sub(words)
        if sub != "push":
            first = (drop_assignments(list(words)) or [""])[0]
            before = r"\$\(\s*" if first in CARRIES else r"(^|[^\w./-])"
            if sub is None and re.search(before + PUSH, " ".join(words), re.S):
                out.append("?")
            continue
        named, j = [], 0
        while j < len(rest):
            a = rest[j]
            if a in ("-o", "--push-option"):
                j += 1
            elif not a.startswith("-"):
                named.append(a)
            elif a not in PLAIN and not re.match(r"-[ufqvnd]+$|--force-with-lease=|--push-option=", a):
                out.append("?")
            j += 1
        if len(named) < 2 or named[0] != "origin":
            out.append("?")
        for spec in named[1:]:
            _, colon, dst = spec.lstrip("+").rpartition(":")
            dst = re.sub(r"^(refs/)?heads/", "", dst)
            if dst == "main":
                out.append("main")
            elif not re.fullmatch(r"\w[\w./@#+%=-]*", dst) or dst == "HEAD" or re.match(r"refs/(?!tags/)", dst):
                out.append("?")
            # A name with no ":" goes where git's settings send it: with push.default "upstream", a branch made
            # from origin/main goes to main.
            elif not colon and (config("remote.origin.push") or (
                    {"upstream", "tracking"} & set(config("push.default"))
                    and "refs/heads/main" in config("branch.{}.merge".format(dst)))):
                out.append("?")
    print("main" if "main" in out else "?" if out else "")
    sys.exit(0)
for ordered in (readings[:], second):
    moved = None
    for words in ordered:
        sub, rest = git_sub(words)
        if sub in MOVERS:
            moved = moved or sub
        elif sub == "push" and moved and not any(a in ("--delete", "-d") for a in rest):
            print("moves " + moved)
            sys.exit(0)
readings.extend(second)
for words in readings:
    words = drop_assignments(words)
    if not words:
        continue
    joined = " ".join(words)
    if re.search(r"(^|\s)gh\s+pr\s+create(\s|$)", joined):
        verdict = "check" if verdict == "skip" else verdict
        continue
    if words[0] != "git":
        continue
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in ("-C", "-c") else 1
    if i >= len(words) or words[i] != "push":
        continue
    args, deleting, positional = words[i + 1:], False, []
    j = 0
    while j < len(args):
        a = args[j]
        if a in ("--delete", "-d"):
            deleting = True
        elif a in ("--all", "--mirror", "--branches"):
            print("other " + a)
            sys.exit(0)
        elif a in VALUED:
            j += 1
        elif not a.startswith("-"):
            positional.append(a)
        j += 1
    refspecs = positional[1:]
    if deleting:
        continue
    if not refspecs:
        verdict = "check"
        continue
    for spec in refspecs:
        src = spec.lstrip("+").split(":", 1)[0]
        if src == "":
            continue  # ":branch" deletes it
        if not head_tree:
            verdict = "check"  # no commit yet: nothing to compare, the check decides
            continue
        tree = subprocess.run(["git", "rev-parse", "--verify", "-q", src + "^{tree}"],
                              capture_output=True, text=True).stdout.strip()
        if tree != head_tree:
            print("other " + spec)
            sys.exit(0)
        verdict = "check"
print(verdict)
PYEOF

# Pass the command unless it is a git push, a `gh pr create` or one that names create-pr.sh; a here-string avoids a SIGPIPE false pass.
# Naming create-pr.sh is enough: a read of the file is gated like a run of it, which is the loose match kept on purpose.
if ! grep -Eq '(^|[^[:alnum:]_./-])git([[:space:]]+[^;&|[:space:]]+)*[[:space:]]+push([[:space:]]|$|[;&|])|gh[[:space:]]+pr[[:space:]]+create|create-pr\.sh' <<<"$_CMD"; then
  exit 0
fi
[ -n "$_CWD" ] && { cd "$_CWD" 2>/dev/null || true; }
# Move into the checkout the push acts on: a leading `cd DIR`, then each `git -C DIR` on the push, with quotes stripped.
_unquote() { printf '%s' "$1" | sed -E "s/^[\"']//; s/[\"']$//"; }
# Expand $VAR, ${VAR} and a leading ~ the way the shell will, and refuse when the folder cannot be entered, so the gate never checks another checkout.
_enter() {
  local d; d="$(python3 -c 'import os,sys; print(os.path.expanduser(os.path.expandvars(sys.argv[1])))' "$(_unquote "$1")")"
  cd "$d" 2>/dev/null && return 0
  echo "BLOCK: this push runs in '$1', which the push check could not open, so it cannot check that checkout's tests. Run the push from that folder, or name the folder without a variable the check cannot read. Nothing was pushed." >&2
  exit 2
}
_LEAD_CD="$(printf '%s' "$_CMD" | sed -nE 's/^[[:space:]]*cd[[:space:]]+("[^"]+"|'"'"'[^'"'"']+'"'"'|[^[:space:];&|]+)[[:space:]]*&&.*/\1/p' | head -1)"
[ -n "$_LEAD_CD" ] && _enter "$_LEAD_CD"
# Only git's own -C on the push counts: grep -C 2 or make -C dir in the same line names no folder for it.
while IFS= read -r _d; do
  [ -n "$_d" ] && _enter "$_d"
done < <(python3 -c "$_CMD_READER" "$_CMD" "" dirs 2>/dev/null)

# Outside a checkout (a pull request opened from the workspace), the repository is the workspace's one
# (project_fact.py --repo-root). When that is unclear, refuse a push or a pull request: they never pass unchecked.
# A command the reader above finds no push or pull request in (it only mentions one, as `grep -rn git push .`
# does) passes: it sends nothing, so it has nothing to check (arch-5).
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if ! _ROOT="$(python3 "$_HOOK_DIR/project_fact.py" --repo-root 2>&1)"; then
    [ "$(python3 -c "$_CMD_READER" "$_CMD" "" 2>/dev/null)" = skip ] && exit 0
    echo "$_ROOT Nothing was pushed and no pull request was opened." >&2
    exit 2
  fi
  cd "$_ROOT" || exit 2
fi

# List the files the branch changed since origin/main, committed or not, plus untracked files, as absolute paths.
TOP="$(git rev-parse --show-toplevel)"
cd "$TOP" || exit 0
# Run checks only in one of the workspace's repositories (project_fact.py trusted).
if ! python3 "$_HOOK_DIR/project_fact.py" --trusted "$TOP" 2>/dev/null; then
  echo "WARN: $TOP is not this session's repository, so the push gate ran none of its checks there." >&2
  exit 0
fi
BASE="$(git merge-base HEAD origin/main 2>/dev/null || true)"
if [ -z "$BASE" ]; then
  echo "WARN: no origin/main to compare against, so only uncommitted files were checked. Run 'git fetch origin main' and push again for a full check." >&2
fi

# Remember a pass. When every rung has passed, one line goes into this worktree's git directory, and a later
# call whose state matches that line skips the slow stack rungs. The quick rungs always run. The line names
# what the slow rungs read: the tree of HEAD, the merge base with origin/main, this script with the fact
# reader beside it, the pinned toolchain file, and a print of the files git ignores (see ignored_print). A
# checkout with anything uncommitted, untracked or hidden from git status has no key, and neither has a call
# whose environment can point git somewhere else. So no variable and no setting can aim the gate at a record
# made for another commit: the most one can do is switch the reuse off. What the line cannot see is listed in
# the gate catalog.
pass_key() {
  local name dirty hidden links tree gate toolchain toolsum tools
  [ -n "$BASE" ] || return 0
  # Any GIT_ variable outside this list may move the repository, the index, the objects or the config git reads.
  for name in $(env | sed -n 's/^\(GIT_[A-Za-z0-9_]*\)=.*/\1/p'); do
    case "$name" in
      GIT_EDITOR|GIT_SEQUENCE_EDITOR|GIT_PAGER|GIT_TERMINAL_PROMPT|GIT_ASKPASS|GIT_SSH|GIT_SSH_COMMAND) ;;
      GIT_CEILING_DIRECTORIES|GIT_OPTIONAL_LOCKS|GIT_AUTHOR_*|GIT_COMMITTER_*|GIT_TRACE*) ;;
      # A Claude Code cloud machine sets these. GIT_SSL_CAINFO only changes the certificates git
      # trusts. Config passed as GIT_CONFIG_COUNT with GIT_CONFIG_KEY_n and GIT_CONFIG_VALUE_n is let through
      # only when every key is credential.interactive or a url.<base>.insteadOf rewrite: neither changes what
      # the checks read. Any other key gives no key, as does a malformed set, which git itself refuses to run.
      GIT_SSL_CAINFO|GIT_CONFIG_COUNT|GIT_CONFIG_VALUE_*) ;;
      GIT_CONFIG_KEY_*)
        case "${!name}" in
          credential.interactive|url.*.insteadOf) ;;
          *) return 0 ;;
        esac ;;
      *) return 0 ;;
    esac
  done
  # The rungs check files on disk, so one uncommitted or untracked file means the tree of HEAD is not what they saw.
  dirty="$(git status --porcelain --untracked-files=all --ignore-submodules=none 2>/dev/null)" || return 0
  [ -z "$dirty" ] || return 0
  # A file marked assume-unchanged or skip-worktree can differ on disk while git status calls the tree clean.
  hidden="$(git ls-files -v 2>/dev/null)" || return 0
  grep -q '^[a-zS] ' <<<"$hidden" && return 0
  # A submodule keeps an index of its own, where a file can be hidden the same way out of this checkout's sight,
  # and files git ignores that this checkout cannot list. A checkout that holds one has no key.
  links="$(git ls-files -s 2>/dev/null)" || return 0
  grep -q '^160000 ' <<<"$links" && return 0
  tree="$(git rev-parse --verify -q 'HEAD^{tree}' 2>/dev/null)" || return 0
  [ -n "$tree" ] || return 0
  # A plugin update changes this script or the fact reader, and so voids every record made before it.
  gate="$(cat "$_HOOK_DIR/$(basename "${BASH_SOURCE[0]}")" "$_HOOK_DIR/project_fact.py" 2>/dev/null | git hash-object --stdin 2>/dev/null)" || return 0
  [ -n "$gate" ] || return 0
  toolsum=none
  toolchain="$(project_fact "$TOP" --path PROJECT_TOOLCHAIN_ENV)"
  if [ -n "$toolchain" ] && [ -f "$toolchain" ]; then
    toolsum="$(git hash-object --no-filters -- "$toolchain" 2>/dev/null)" || return 0
    [ -n "$toolsum" ] || return 0
  fi
  # Where each tool the stack rungs call is found on PATH, or that it is not found: a tool installed, removed
  # or moved since the pass changes which checks run, so it changes the key. A tool upgraded in place is not seen.
  tools="$(for name in mix elixir node npx npm swift swiftformat swiftlint tofu terraform tflint checkov trivy; do
    printf '%s=%s\n' "$name" "$(command -v "$name" 2>/dev/null || true)"
  done | git hash-object --stdin 2>/dev/null)" || return 0
  [ -n "$tools" ] || return 0
  printf 'masthead push gate pass 3 tree=%s base=%s gate=%s toolchain=%s tools=%s\n' "$tree" "$BASE" "$gate" "$toolsum" "$tools"
}
# The files git ignores are read by the stack rungs too: installed packages, build output. This prints one
# hash over the path, size and time stamp of every one of them, so a file that is added, changed or removed
# after a pass shows as a different print. An ignored folder that is a git clone of its own (a package
# fetched from git) comes from git as one entry, so its files are walked. One whose .git is a file is a
# linked worktree, another checkout with a gate of its own, and is not walked: a main checkout can hold
# dozens of them, each as large as itself. The rungs write build output themselves, so the print is taken
# after they pass, and it is not part of the key that is compared across the run. Prints nothing when the
# files cannot be listed, and then nothing is remembered or reused.
ignored_print() {
  local print
  # Under pipefail a git that fails fails the pipe, so a list that could not be made is never read as an empty one.
  print="$(git ls-files --others --ignored --exclude-standard -z 2>/dev/null | python3 -I -c 'import hashlib, os, sys
seen = hashlib.sha1()
def note(path):
    try:
        info = os.lstat(path)
        seen.update(os.fsencode(path) + b"\0" + ("%d %d %d" % (info.st_size, info.st_mtime_ns, info.st_mode)).encode() + b"\n")
    except OSError:
        seen.update(os.fsencode(path) + b"\0gone\n")
for raw in sorted(sys.stdin.buffer.read().split(b"\0")):
    if not raw:
        continue
    path = os.fsdecode(raw)
    note(path)
    if path.endswith("/") and os.path.isdir(os.path.join(path, ".git")):
        for folder, folders, files in os.walk(path):
            folders[:] = sorted(name for name in folders if name != ".git")
            for name in sorted(files):
                note(os.path.join(folder, name))
print(seen.hexdigest())' 2>/dev/null)" || return 0
  printf '%s' "$print"
}
# Take the key before the changed files are listed, so a commit that lands after this line shows up at the
# end as a key that no longer matches, and that run is not remembered.
PASS_KEY="$(pass_key)"
PASS_RECORD="$(python3 -I "$_HOOK_DIR/project_fact.py" --root "$PWD" --git-state masthead-push-gate-pass 2>/dev/null || true)"
# What a push of another branch sends (MAST-107): for each source the push names that is not HEAD, where it
# left origin/main and its commit, one "base commit" pair per line. The changed-file list and the secret scan
# read these too, so such a push from a clean checkout is checked rather than read as sending nothing.
_HEAD_COMMIT="$(git rev-parse --verify -q HEAD 2>/dev/null || true)"
# A function, because bash 3.2 cannot read a case inside $( ).
other_sends() {
  local src b c
  { python3 -c "$_CMD_READER" "$_CMD" "" revs 2>/dev/null || true; } | while IFS= read -r src; do
    case "$src" in ""|HEAD|-*|"moves "*) continue ;; esac
    c="$(git rev-parse --verify -q "$src^{commit}" 2>/dev/null)" || continue
    [ "$c" = "$_HEAD_COMMIT" ] && continue
    b="$(git merge-base "$c" origin/main 2>/dev/null)" || continue
    printf '%s %s\n' "$b" "$c"
  done
}
_OTHER_SENDS="$(other_sends)"
CHANGED="$( {
  [ -n "$BASE" ] && git diff --name-only "$BASE" HEAD 2>/dev/null
  while read -r b c; do [ -n "$c" ] && git diff --name-only "$b" "$c" 2>/dev/null; done <<<"$_OTHER_SENDS"
  git status --porcelain --untracked-files=all 2>/dev/null | awk '{print $NF}'
} | sort -u | sed "s|^|$TOP/|")"

# A change to the CI checks waits for the person's OK: every new CI lane needs a reason, and a change is
# caught before it reaches GitHub. Each commit the push sends
# that touches .github/ or scripts/ci/ must carry a CI-change-OK line pointing to the comment that holds the
# OK; ci_change_ok.py says how it reads them. It runs in every repository, push check named or not, and before
# the early exit below, since a push can send commits that change nothing against origin/main (another branch).
gate_ci_change() {
  local revs out
  # The sources of every push in the line, one per line, and "moves SUB" when a git command that makes or
  # moves a commit runs ahead of a push; when the command cannot be read, HEAD. ci_change_ok.py reads them
  # on stdin, so a source with a space or a * in it reaches it whole.
  revs="$(python3 -c "$_CMD_READER" "$_CMD" "" revs 2>/dev/null)" || revs=HEAD
  [ -n "$revs" ] || return 0
  out="$(printf '%s\n' "$revs" | python3 "$_HOOK_DIR/ci_change_ok.py" 2>&1)" && return 0
  echo "BLOCK: $out" >&2
  return 1
}

# The work graph is held still on every push. agents add,
# split and link items freely, an item is never deleted, only marked dropped with a reason, and the checks
# stay fixed, so an agent cannot make work pass by changing what passing means. graph.py guard says what it
# reads. The base is main as it is now, so only what this push adds is read; a repository with no graph
# folder passes at once.
gate_work_graph() {
  local graph base out
  graph="$_HOOK_DIR/../skills/work-on/graph.py"
  [ -f "$graph" ] || return 0
  # Read main as it is now: an old copy would hide an item that landed since the last fetch.
  git fetch --quiet --no-tags origin '+refs/heads/main:refs/remotes/origin/main' 2>/dev/null || true
  base=""
  git rev-parse --verify --quiet 'refs/remotes/origin/main^{commit}' >/dev/null 2>&1 && base="origin/main"
  [ -n "$base" ] || base="$BASE"
  local from
  # $base is split on purpose: each name is one branch to hold the push to.
  for from in $base; do
    out="$(python3 "$graph" guard --base "$from" 2>&1)" && continue
    echo "BLOCK: $out" >&2
    return 1
  done
  return 0
}

# A landing waits on what the reviewer still upholds (MAST-118). After its one re-check the reviewer writes
# findings-masthead-reviewer-<name>.json in the checkout's review folder, {"upheld": [{"n": 3, ...}]}. A hand-in
# to Landfall, or a pull request, is refused until each upheld item has a line in a commit message in the branch's
# history or in main's: "Finding-fixed: <name> <n>" on its fix, or "Finding-ruled: <name> <n>
# <link to the ruling>" for the person's ruling. Main is read too because a reused checkout keeps an earlier
# issue's findings file, and that issue's lines are on main once it landed (MAST-119); the name holds the issue and the reviewed commit, so no other review's line can
# settle it. Like the CI-change-OK line, the line is trusted, so this catches a mistake, not a lie.
gate_upheld_findings() {
  local review out rc refs pile hands_in=pr
  if [ -n "${_GRAPH_ONLY:-}" ]; then
    local d done=""
    while IFS= read -r d; do
      [ -n "$d" ] && git diff --no-color "refs/remotes/origin/$d" HEAD 2>/dev/null | grep '^+ *"status": "done"' >/dev/null && done=yes
    done <<<"${_DESTS:-}"
    [ -z "$done" ] && return 0
  fi
  # A hand-in is the push that lands the work: HEAD is the hand-in commit, in a repository that lands through Landfall.
  case "$_CMD" in
    *"pr create"*|*create-pr*) ;;
    *) [ "$(git log -1 --format=%s HEAD 2>/dev/null)" = "landfall: hand in" ] && [ "$(project_fact "$TOP" --landfall)" = on ] || return 0
       hands_in=hand-in ;;
  esac
  review="$(project_fact "$TOP" --state-path)/review"
  # A hand-in with no record of a review is not a hand-in with a clean review: the reviewer writes its findings
  # file at its re-check even when it upholds nothing, so a hand-in with no such file for this branch is refused.
  # A pull request is held only to the findings that exist, as before.
  if [ ! -d "$review" ]; then
    [ "$hands_in" = hand-in ] || return 0
    echo "BLOCK: no review of this work is recorded: $review does not exist. Send the two reviewers, and have the first one do its re-check and write its findings file (step 5 of $(cd "$_HOOK_DIR/../skills/work-on" 2>/dev/null && pwd)/worker.md), then hand in again. Nothing was pushed." >&2
    return 1
  fi
  refs=HEAD
  for pile in main; do
    git rev-parse -q --verify "refs/remotes/origin/$pile" >/dev/null && refs="$refs refs/remotes/origin/$pile"
  done
  # $refs is split on purpose: each name is one argument to git log.
  out="$( git log --format=%B -E --grep='^[[:space:]]*Finding-(fixed|ruled):' $refs 2>/dev/null \
    | python3 -c 'import glob, json, os, re, subprocess, sys
lines = sys.stdin.buffer.read().decode("utf-8", "replace").splitlines()
open_items = []
def git_ok(*args):
    return subprocess.run(["git"] + list(args), capture_output=True).returncode == 0
def of_this_branch(name):
    # The file is named for the issue and the short commit the review read. That commit is this branch work
    # when HEAD holds it and main does not yet.
    commit = name.rsplit("-", 1)[-1]
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit) or not git_ok("rev-parse", "-q", "--verify", commit + "^{commit}"):
        return False
    if not git_ok("merge-base", "--is-ancestor", commit, "HEAD"):
        return False
    main = "refs/remotes/origin/main"
    return not (git_ok("rev-parse", "-q", "--verify", main) and git_ok("merge-base", "--is-ancestor", commit, main))
reviewed = False
for path in sorted(glob.glob(os.path.join(sys.argv[1], "findings-masthead-reviewer-*.json"))):
    name = os.path.basename(path)[len("findings-masthead-reviewer-"):-len(".json")]
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("upheld"), list):
            raise ValueError("it holds no \"upheld\" list")
        upheld = data["upheld"]
        numbers = [str(item["n"]).strip() for item in upheld]
        reviewed = reviewed or of_this_branch(name)
    except Exception as err:
        print("the reviewer'"'"'s findings file %s could not be read (%s), so what it upholds is unknown. Have the reviewer write it again." % (path, err))
        continue
    for n in numbers:
        fixed = re.compile(r"^\s*Finding-fixed:\s*%s\s+%s\s*$" % (re.escape(name), re.escape(n)))
        ruled = re.compile(r"^\s*Finding-ruled:\s*%s\s+%s\s+https?://\S+\s*$" % (re.escape(name), re.escape(n)))
        if not any(fixed.match(l) or ruled.match(l) for l in lines):
            open_items.append("%s %s" % (name, n))
if open_items:
    print("the reviewer still upholds " + ", ".join(open_items) + " after its re-check, with no fix commit and no ruling of the person'"'"'s on this branch. Fix each one and put \"Finding-fixed: <name> <n>\" in the fix commit'"'"'s message, or send it to the foreman, which asks the person, and once they rule, put \"Finding-ruled: <name> <n> <link to the comment that holds the ruling>\" in a commit'"'"'s message.")
if sys.argv[2] == "hand-in" and not reviewed:
    print("no review of this work is recorded: no findings file in %s is named for a commit of this branch. Send the two reviewers, and have the first one do its re-check and write its findings file, named for the commit it read (step 5 of worker.md). After a clash or a fix made since the review, have it re-check once more with a new file. Then hand in again." % sys.argv[1])' "$review" "$hands_in")"
  rc=$?
  # A crash prints nothing, and nothing printed must not read as nothing upheld.
  [ "$rc" -ne 0 ] && [ -z "$out" ] && out="the reviewer's findings in $review could not be checked against this branch's commit messages, so the landing waits. Run the push again; if it is refused the same way, tell the foreman."
  [ -z "$out" ] && return 0
  printf '%s\n' "$out" | sed 's/^/BLOCK: /' >&2
  return 1
}

# Where the pushes of the line land: the reader's "dests", one branch of origin per line, and "?" when unknown.
_DESTS="$(python3 -c "$_CMD_READER" "$_CMD" "" dests 2>/dev/null || echo '?')"
[ -n "$_DESTS" ] || _DESTS='?'
# Only Landfall moves the branch it lands on. This runs before the exit below, since an empty commit changes no file.
gate_landfall_branch() {
  # In a repository that lands through Landfall, an agent hands its work in on its own work branch and never
  # pushes to main itself, so a push that goes to main or could is refused before any receipt is asked for
  # (MAST-140, MAST-164).
  local lands_on="" past
  if [ "$(project_fact "$TOP" --landfall)" = on ]; then
    past="$(python3 -c "$_CMD_READER" "$_CMD" "" past-main 2>/dev/null || echo '?')"
    if [ -n "$past" ]; then
      lands_on=main
      if [ "$past" != main ]; then
        echo "BLOCK: Landfall alone moves main in this repository, and this check cannot tell that this push goes elsewhere. Run the push as a command of its own that names your branch on both sides: git push origin <your work branch>:refs/heads/<your work branch>. Nothing was pushed." >&2
        return 1
      fi
    fi
  fi
  if [ -n "$lands_on" ]; then
    echo "BLOCK: this repository lands through Landfall, so an agent does not push to $lands_on. Hand the work in on your own work branch, as step 7 of $(cd "$_HOOK_DIR/../skills/work-on" 2>/dev/null && pwd)/worker.md says. Nothing was pushed." >&2
    return 1
  fi
  return 0
}
gate_landfall_branch || exit 2

# With no origin/main an empty list does not mean nothing new is pushed, so the receipt rung still runs.
if [ -z "$CHANGED" ] && [ -n "$BASE" ]; then
  gate_ci_change && gate_work_graph && gate_upheld_findings && exit 0
  echo "" >&2
  echo "Nothing was pushed. Fix the failures above and push again; the gate re-runs on the branch." >&2
  exit 2
fi
# Warn that uncommitted edits are checked on disk but the push carries the committed copy.
_DIRTY="$(git diff --name-only HEAD 2>/dev/null | head -5)"
[ -n "$_DIRTY" ] && echo "WARN: uncommitted edits are checked as they are on disk, but this push carries the committed version of: $(printf '%s' "$_DIRTY" | tr '\n' ' ')" >&2

pick() { printf '%s\n' "$CHANGED" | grep -E "$1" || true; }

ELIXIR="$(pick '\.(ex|exs)$')"
NODE="$(pick '\.(ts|tsx|js|jsx|mjs|cjs)$')"
SWIFT="$(pick '\.swift$|/korium-cli/(Native/|Scripts/build-extractor\.sh$|Package\.(swift|resolved)$)')"
KOTLIN="$(pick '\.(kt|kts)$')"
TF="$(pick '\.tf$')"
# Every changed source or config file, for the stack-independent secret rung.
SECRETSCAN="$(pick '\.(ex|exs|ts|tsx|js|jsx|mjs|cjs|rs|swift|kt|kts|tf|tfvars|py|rb|go|java|sh|json|ya?ml|toml|plist|xcconfig|properties|entitlements|xml|env)$')"

fail=0

# Keep only the paths that still exist, for the rungs that take a file list.
existing() {
  out=""
  for f in $1; do [ -f "$f" ] && out="$out $f"; done
  printf '%s' "$out"
}

block() { echo "BLOCK: $1" >&2; fail=1; }
warn()  { echo "WARN: $1" >&2; }
# A check skipped because its tool is not on this machine. It warns the same way, and it leaves a mark in a
# file, because the rungs run in subshells: a run with a mark is not remembered as a pass (see the end).
_SKIPPED=""
skipped() { warn "$1"; [ -n "$_SKIPPED" ] && echo skipped >> "$_SKIPPED"; return 0; }

# Secrets: block a credential compiled into source, with a repo-owned allow-secret waiver on the line or the line above.
gate_secrets() {
  # Build repeat counts by writing them out, because some awks have no {n}.
  rep() { local s='' i; for ((i = 0; i < $2; i++)); do s="$s$1"; done; printf '%s' "$s"; }
  # Match high-confidence issuer shapes only: AWS, Google, GitHub and Slack keys and PEM armor.
  issuer="AKIA$(rep '[0-9A-Z]' 16)|AIza$(rep '[0-9A-Za-z_-]' 35)|gh[pousr]_$(rep '[A-Za-z0-9]' 36)|xox[baprs]-$(rep '[0-9A-Za-z-]' 10)|-----BEGIN [A-Z ]*PRIVATE KEY-----"
  # Match a quoted literal of 16 or more characters assigned to a credential-named field, skipping interpolated lines.
  assign='(api[_-]?key|secret|token|passwd|password)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"']'"$(rep "[^\"']" 16)"'[^"'"'"']*["'"'"']'

  # Check that awk matches two built test keys first, and block if it cannot.
  canary="AKIA$(rep A 16)
api_key: \"$(rep a 16)\""
  seen="$(printf '%s\n' "$canary" | awk -v issuer="$issuer" -v assign="$assign" '
    $0 ~ issuer || tolower($0) ~ tolower(assign) { n++ } END { print n + 0 }' 2>&1)"
  if [ "$seen" != 2 ]; then
    block "the secret scan could not run: this machine's awk did not match the two test keys built to match (it answered '$seen'), so no file was checked for secrets."
    return
  fi

  for f in $(existing "$SECRETSCAN"); do
    # Scan with awk so the waiver can sit on the line above the hit.
    hits="$(awk -v issuer="$issuer" -v assign="$assign" -v waiver="allow-secret" '
      {
        line = $0
        hit = 0
        if (line ~ issuer) hit = 1
        if (tolower(line) ~ tolower(assign)) hit = 1
        if (hit && index(line, waiver) == 0 && index(prev, waiver) == 0 \
            && line !~ /[$#]\{/ && line !~ /\$\(/ && line !~ /\\\(/) {
          printf "line %d\n", NR
        }
        prev = line
      }' "$f" 2>/dev/null)"
    if [ -n "$hits" ]; then
      block "possible secret in $f. A secret never ships in source: serve it from the backend, or read it from the platform keystore. A known placeholder may carry an 'allow-secret' marker on the line, or on the line above it."
      printf '%s\n' "$hits" | sed 's/^/  /' >&2
    fi
  done

  # Scan the lines the branch's commits added too, so a secret removed later is still caught.
  [ -n "$BASE" ] || return 0
  hist="$( { git log -p --format= "$BASE"..HEAD 2>/dev/null
    while read -r b c; do [ -n "$c" ] && git log -p --format= "$b..$c" 2>/dev/null; done <<<"$_OTHER_SENDS"
  } | awk -v issuer="$issuer" -v assign="$assign" -v waiver="allow-secret" '
    /^\+\+\+ / { file = substr($0, 7); next }
    /^\+/ {
      line = substr($0, 2)
      hit = 0
      if (line ~ issuer) hit = 1
      if (tolower(line) ~ tolower(assign)) hit = 1
      if (hit && index(line, waiver) == 0 && index(prev, waiver) == 0 \
          && line !~ /[$#]\{/ && line !~ /\$\(/ && line !~ /\\\(/) {
        printf "%s\n", file
      }
      prev = line
      next
    }
    { prev = "" }')"
  if [ -n "$hist" ]; then
    block "a commit on this branch adds a possible secret. Removing it in a later commit does not help: the history still carries it. Rewrite the commit, or mark a known placeholder with 'allow-secret'."
    printf '%s\n' "$hist" | sort -u | head -20 | sed 's/^/  /' >&2
  fi
}

# Elixir: mix format check, compile with warnings as errors, then credo strict.
gate_elixir() {
  [ -f mix.exs ] || { warn "Elixir files changed but no mix.exs at cwd. Run the gate from the project root."; return; }

  # Use the pinned Elixir from the repo's toolchain file when it names one.
  top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
  toolchain=""
  [ -n "$top" ] && toolchain="$(project_fact "$top" --path PROJECT_TOOLCHAIN_ENV)"
  if [ -n "$toolchain" ] && [ -f "$toolchain" ]; then
    # shellcheck disable=SC1090
    . "$toolchain" >/dev/null 2>&1 || true
  fi

  # The test build, unless the session chose one, since a project's own push check compiles that build and a second dev build costs minutes
  export MIX_ENV="${MIX_ENV:-test}"

  command -v mix >/dev/null 2>&1 || { block "Elixir files changed but 'mix' is not installed, so the change cannot be verified. Source the toolchain env before declaring done."; return; }

  files="$(existing "$ELIXIR")"
  # shellcheck disable=SC2086 # $files is a list of paths, split on purpose
  if [ -n "$files" ] && ! mix format --check-formatted $files >/dev/null 2>&1; then
    block "'mix format --check-formatted' failed on the changed files. Run 'mix format'."
  fi

  if ! mix compile --warnings-as-errors >/dev/null 2>&1; then
    block "'mix compile --warnings-as-errors' failed:"
    mix compile --warnings-as-errors >&2 2>&1 || true
  fi

  if mix help credo >/dev/null 2>&1; then
    if ! mix credo --strict >/dev/null 2>&1; then
      block "'mix credo --strict' reported issues:"
      mix credo --strict >&2 2>&1 || true
      echo "Accepted exceptions belong in .credo.exs, which the repo owns and reviews, not in disabling this gate." >&2
    fi
  else
    skipped "credo is not available, so the lint rung was skipped."
  fi

  # The local-tests rung covers the tests.
}

# Node: prettier, eslint, tsc and vitest, for plain Node and React or Next projects.
gate_node() {
  [ -f package.json ] || { warn "JS or TS files changed but no package.json at cwd. Run the gate from the project root."; return; }
  command -v node >/dev/null 2>&1 || { block "JS or TS files changed but 'node' is not installed, so the change cannot be verified."; return; }

  files="$(existing "$NODE")"

  if npx --no-install prettier --version >/dev/null 2>&1; then
    # shellcheck disable=SC2086 # $files is a list of paths, split on purpose
    if [ -n "$files" ] && ! npx --no-install prettier --check $files >/dev/null 2>&1; then
      block "'prettier --check' failed on the changed files. Run 'npx prettier --write' on them."
    fi
  else
    skipped "prettier is not available, so the format rung was skipped."
  fi

  if npx --no-install eslint --version >/dev/null 2>&1; then
    # shellcheck disable=SC2086 # $files is a list of paths, split on purpose
    if [ -n "$files" ] && ! npx --no-install eslint $files >/dev/null 2>&1; then
      block "'eslint' reported problems on the changed files:"
      npx --no-install eslint $files >&2 2>&1 || true
      echo "Accepted exceptions belong in the repo's eslint config, or in an inline '// eslint-disable-* -- <justification>', not in disabling this gate." >&2
    fi
  else
    skipped "eslint is not available, so the lint rung was skipped."
  fi

  if [ -f tsconfig.json ]; then
    if npx --no-install tsc --version >/dev/null 2>&1; then
      if ! npx --no-install tsc --noEmit >/dev/null 2>&1; then
        block "'tsc --noEmit' failed:"
        npx --no-install tsc --noEmit >&2 2>&1 || true
      fi
    else
      skipped "tsconfig.json is present but typescript is not installed, so the typecheck rung was skipped."
    fi
  fi

  if npx --no-install vitest --version >/dev/null 2>&1; then
    if ! npx --no-install vitest run --changed >/dev/null 2>&1; then
      block "'vitest run --changed' failed:"
      npx --no-install vitest run --changed >&2 2>&1 || true
    fi
  elif [ -f package.json ] && node -e 'process.exit(require("./package.json").scripts?.test?0:1)' 2>/dev/null; then
    # Fall back to npm test when vitest is absent but the project has a test script.
    if ! npm test --silent >/dev/null 2>&1; then
      block "'npm test' failed:"
      npm test --silent >&2 2>&1 || true
    fi
  else
    skipped "neither vitest nor an npm test script is available, so the test rung was skipped."
  fi
}

# Swift: swiftformat, swiftlint and swift build, each only when the project configures it.
gate_swift() {
  if [ ! -f Package.swift ] && ! ls -1 ./*.xcodeproj >/dev/null 2>&1 && ! ls -1 ./*.xcworkspace >/dev/null 2>&1; then
    warn "Swift files changed but no Package.swift or Xcode project at cwd. Run the gate from the project root."
    return
  fi

  if [ -f .swiftformat ]; then
    if command -v swiftformat >/dev/null 2>&1; then
      if ! swiftformat --lint . >/dev/null 2>&1; then
        block "'swiftformat --lint' found unformatted Swift. Run 'swiftformat .'."
      fi
    else
      skipped ".swiftformat is present but swiftformat is not installed, so the format rung was skipped."
    fi
  fi

  if [ -f .swiftlint.yml ] || [ -f .swiftlint.yaml ]; then
    if command -v swiftlint >/dev/null 2>&1; then
      if ! swiftlint lint --quiet --strict >/dev/null 2>&1; then
        block "'swiftlint --strict' reported violations:"
        swiftlint lint --quiet --strict >&2 2>&1 || true
        echo "Project-accepted exceptions belong in .swiftlint.yml, which the repo owns and reviews, not in disabling this gate." >&2
      fi
    else
      skipped "a SwiftLint config is present but swiftlint is not installed, so the lint rung was skipped."
    fi
  fi

  # Run a project's own run-tests.sh when it has one, else swift build and swift test.
  if [ -x run-tests.sh ]; then
    # Run once, keep the output, and show it on failure.
    out="$(mktemp "${TMPDIR:-/tmp}/hard-gate-swift.XXXXXX")"
    if [ -x Scripts/build-extractor.sh ] && ! Scripts/build-extractor.sh >"$out" 2>&1; then
      block "'Scripts/build-extractor.sh' failed in $(pwd):"
      tail -40 "$out" >&2
    elif ! ./run-tests.sh >"$out" 2>&1; then
      block "'./run-tests.sh' failed in $(pwd):"
      { grep -E 'error:|✘|failed' "$out" | head -30; echo "  (last lines of the run)"; tail -15 "$out"; } >&2
    fi
    rm -f "$out"
  elif [ -f Package.swift ]; then
    if ! command -v swift >/dev/null 2>&1; then
      block "Swift files changed but the 'swift' toolchain is not installed, so the change cannot be verified."
    else
      if ! swift build >/dev/null 2>&1; then
        block "'swift build' failed:"
        swift build >&2 2>&1 || true
      elif ! swift test >/dev/null 2>&1; then
        block "'swift test' failed:"
        swift test >&2 2>&1 || true
      fi
    fi
  fi
}

# Kotlin: run the ktlint task and the unit tests through the Gradle wrapper.
gate_kotlin() {
  if [ ! -f gradlew ]; then
    warn "Kotlin files changed but no gradlew at cwd. Run the gate from the project root."
    return
  fi

  # Check that the lint task exists before running it.
  kt_task=""
  kt_tasks="$(./gradlew --offline tasks --all 2>/dev/null || true)"
  for t in lintKotlin ktlintCheck; do
    if grep -qE "(^| )$t( |$)" <<<"$kt_tasks"; then
      kt_task="$t"
      break
    fi
  done
  if [ -z "$kt_task" ]; then
    skipped "no ktlint task on this Gradle project, so the lint rung was skipped."
  elif ! ./gradlew --offline "$kt_task" >/dev/null 2>&1; then
    block "'./gradlew $kt_task' reported lint violations:"
    ./gradlew --offline "$kt_task" >&2 2>&1 || true
  fi

  if ! ./gradlew --offline testDebugUnitTest >/dev/null 2>&1; then
    block "'./gradlew testDebugUnitTest' failed:"
    ./gradlew --offline testDebugUnitTest >&2 2>&1 || true
  fi
}

# Terraform: fmt, validate, tflint and a security scan in each directory of a changed .tf file.
gate_tf() {
  RUNTIME=""
  command -v tofu >/dev/null 2>&1 && RUNTIME=tofu
  [ -z "$RUNTIME" ] && command -v terraform >/dev/null 2>&1 && RUNTIME=terraform
  if [ -z "$RUNTIME" ]; then
    block "Terraform files changed but neither 'tofu' nor 'terraform' is installed, so the change cannot be verified."
    return
  fi

  tf_dirs="$(for f in $TF; do d="${f%/*}"; [ "$d" = "$f" ] && d="."; echo "$d"; done | sort -u)"

  for d in $tf_dirs; do
    [ -d "$d" ] || continue
    ( cd "$d" || exit 0

      if ! $RUNTIME fmt -check -recursive >/dev/null 2>&1; then
        echo "BLOCK: '$RUNTIME fmt -check -recursive' found unformatted HCL in $d. Run '$RUNTIME fmt -recursive'." >&2
        exit 1
      fi

      # Initialise without a backend so validate can run on a fresh checkout.
      if [ ! -d .terraform ]; then
        $RUNTIME init -backend=false -input=false >/dev/null 2>&1 || true
      fi
      if [ -d .terraform ]; then
        if ! $RUNTIME validate >/dev/null 2>&1; then
          echo "BLOCK: '$RUNTIME validate' failed in $d:" >&2
          $RUNTIME validate >&2 2>&1 || true
          exit 1
        fi
      else
        skipped "'$RUNTIME init -backend=false' did not initialise $d, so validate was skipped."
      fi

      if command -v tflint >/dev/null 2>&1; then
        if ! tflint >/dev/null 2>&1; then
          echo "BLOCK: 'tflint' reported issues in $d:" >&2
          tflint >&2 2>&1 || true
          exit 1
        fi
      else
        skipped "tflint is not installed, so the lint rung was skipped."
      fi

      if command -v checkov >/dev/null 2>&1; then
        if [ -f .checkov.baseline ]; then
          checkov -d . --baseline .checkov.baseline --compact --quiet >/dev/null 2>&1 \
            || { echo "BLOCK: 'checkov' found NEW findings beyond .checkov.baseline in $d. Fix them, or record accepted risk in the baseline with sign-off." >&2; exit 1; }
        else
          checkov -d . --compact --quiet >/dev/null 2>&1 \
            || { echo "BLOCK: 'checkov' reported findings in $d. Fix them, or create a reviewed baseline with 'checkov -d . --create-baseline'." >&2; exit 1; }
        fi
      elif command -v trivy >/dev/null 2>&1; then
        trivy config --exit-code 1 --quiet . >/dev/null 2>&1 \
          || { echo "BLOCK: 'trivy config' reported findings in $d. Fix them, or record accepted risk in .trivyignore with sign-off." >&2; exit 1; }
      else
        skipped "neither checkov nor trivy is installed, so the security scan was skipped."
      fi
    ) || fail=1
  done
}

# Dispatch: find the project roots that own the changed files.
roots() {
  # Find the nearest directory above each file that holds the first matching marker in the list.
  markers="$1"; list="$2"; out=""
  for f in $list; do
    for marker in $markers; do
      d="$(dirname "$f")"; found=""
      while [ "${d#"$TOP"}" != "$d" ]; do
        # Only a tracked marker makes a root, so an unpacked archive or a scratch folder never gets its build files run.
        if [ -e "$d/$marker" ] && git -C "$TOP" ls-files --error-unmatch "$d/$marker" >/dev/null 2>&1; then found="$d"; break; fi
        [ "$d" = "$TOP" ] && break
        d="$(dirname "$d")"
      done
      if [ -n "$found" ]; then out="$out
$found"; break; fi
    done
  done
  printf '%s\n' "$out" | grep -v '^$' | sort -u
}
each_root() {
  rung="$1"; marker="$2"; var="$3"; eval "list=\"\$$var\""
  # Run each rung in a subshell so its cd stays there and its failure code reaches the parent.
  found_roots="$(roots "$marker" "$list")"
  [ -z "$found_roots" ] && warn "${rung#gate_} files changed but no $marker above them, so that rung was skipped."
  for r in $found_roots; do
    # Cut the stack's file list down to the files under this root.
    mine="$(printf '%s\n' $list | grep -F "$r/" || true)"
    ( cd "$r" || exit 1; fail=0; eval "$var=\"\$mine\""; "$rung"; exit "$fail" ) || fail=1
  done
}

_GRAPH_PY="$_HOOK_DIR/../skills/work-on/graph.py"
# Whether every push of the line lands on a branch origin already has, and adds only work-graph files to
# it. The branch is read from origin now. Anything unknown is a no, and the tests are asked for.
adds_only_graph() {
  local dest
  [ -f "$_GRAPH_PY" ] || return 1
  case "$_DESTS" in *'?'*) return 1 ;; esac
  while IFS= read -r dest; do
    [ -n "$dest" ] || continue
    git fetch --quiet --no-tags origin "+refs/heads/$dest:refs/remotes/origin/$dest" 2>/dev/null || true
    git rev-parse --verify --quiet "refs/remotes/origin/$dest^{commit}" >/dev/null 2>&1 || return 1
    python3 "$_GRAPH_PY" same-code "refs/remotes/origin/$dest" HEAD >/dev/null 2>&1 || return 1
  done <<<"$_DESTS"
  return 0
}
# The tree the push check last passed on, kept in this worktree's git directory with the merge base it
# passed against. Only a pass of the check itself writes it: a commit let through because it differs from
# this tree in graph files alone is never written here, so every such commit is compared with a tree the
# tests really ran on.
_TESTED_RECORD="$(python3 -I "$_HOOK_DIR/project_fact.py" --root "$PWD" --git-state masthead-push-check-passed 2>/dev/null || true)"
remember_tested() {
  local tree
  [ -n "$_TESTED_RECORD" ] || return 0
  tree="$(git rev-parse --verify -q 'HEAD^{tree}' 2>/dev/null)" || return 0
  [ -n "$tree" ] || return 0
  if printf 'masthead push check passed 1 tree=%s base=%s\n' "$tree" "${BASE:-none}" > "$_TESTED_RECORD.$$" 2>/dev/null; then
    mv -f "$_TESTED_RECORD.$$" "$_TESTED_RECORD" 2>/dev/null || rm -f "$_TESTED_RECORD.$$"
  fi
}
# Whether HEAD is the tested tree with only work-graph files changed, on the same merge base with main: the
# rule `graph.py carries` keeps. When the answer is no because other files changed,
# _CARRY_WHY names them for the refusal.
_CARRY_WHY=""
receipt_carries() {
  local out
  [ -f "$_GRAPH_PY" ] || return 1
  out="$(python3 "$_GRAPH_PY" carries --base "${BASE:-none}" 2>/dev/null)" && return 0
  [ -n "$out" ] && _CARRY_WHY="The tests passed on an earlier commit, but this one is not that work with only the work graph moved. $out"
  return 1
}

# Local tests: require the push-check script's receipt for HEAD, and refuse a push of any other commit.
gate_local_tests() {
  # Landfall 0.3.0: the agent picks and runs its own tests and lists them in its hand-in, so a hand-in
  # (HEAD's subject "landfall: hand in") pushed to the agent's own work branch, and nowhere else, needs no
  # receipt (MAST-134), and runs none of the slow stack checks either, since the agent pushes it itself with
  # git (MAST-142). It is noted before the push check is looked up, so a repository with none skips them too.
  # A claim of a red and a release of one reach Landfall the same way, as one empty commit on top of the
  # agent's own branch, and Landfall lands neither, so they pass as a hand-in does (MAST-149). So does a close
  # of a red that was never a real failure (MAST-156).
  case "$(git log -1 --format=%s HEAD 2>/dev/null)" in
    "landfall: hand in"|"landfall: claim"|"landfall: release"|"landfall: close")
      if [ "$(project_fact "$TOP" --landfall)" = on ]; then
        own="$(git branch --show-current 2>/dev/null)"
        case "$own" in ""|main) ;; *) [ "$_DESTS" = "$own" ] && _HAND_IN=yes ;; esac
      fi
      ;;
  esac
  check_named="$(project_fact "$TOP" PROJECT_PUSH_CHECK)"
  [ -n "$check_named" ] || return 0
  check_script="$(project_fact "$TOP" --path PROJECT_PUSH_CHECK)"
  # A named check that is not here refuses, so a branch that lacks the script never pushes untested.
  if [ -z "$check_script" ] || [ ! -f "$check_script" ]; then
    block "this repository names a push check, '$check_named', but it is not in this checkout, so the tests cannot be checked. A worktree has only what its branch carries: in the main checkout, run 'git add $check_named' (with the files it reads, such as .claude/push-check.cmd), commit and merge that to main, then bring main into this branch. Or run /masthead:setup to write it again."
    return 0
  fi
  check_rel="${check_script#"$TOP"/}"
  sends="$(python3 -c "$_CMD_READER" "$_CMD" "$(git rev-parse --verify -q 'HEAD^{tree}' 2>/dev/null)" 2>/dev/null || echo check)"
  case "$sends" in
    skip) return 0 ;;
    moves*)
      block "this command changes the commit before it pushes ('git ${sends#moves }' runs first), and the local test receipt is read before the line runs, so it says nothing about the commit that would be pushed. Run 'git ${sends#moves }' on its own, then 'bash $check_rel', then push."
      return 0
      ;;
    other*)
      block "this push sends '${sends#other }', not HEAD, and the local test receipt is only for HEAD. Check that branch out, run 'bash $check_rel' there, and push it from there."
      return 0
      ;;
  esac
  if [ -n "$_HAND_IN" ]; then
    echo "NOTE: this is a Landfall hand-in, claim or release on your own work branch, so the push check's receipt and the slow checks were not asked for: the tests are the ones you chose and ran." >&2
    return 0
  fi
  # A push that adds only work-graph files to the branch it lands on (a done mark for a check an earlier
  # item already satisfied, a question, a release) carries no code of its own, so it needs no test run.
  if [ -n "$_GRAPH_ONLY" ]; then
    echo "NOTE: this push changes only the work graph's files on the branch it lands on, so the local tests were not asked for. The work graph's own check still runs." >&2
    return 0
  fi
  if out="$(bash "$check_script" --check 2>&1)"; then
    remember_tested
    return 0
  fi
  # The check says no for this commit. When it said yes for an earlier one, and this one differs from it
  # only in the work graph's files (a claim or another graph-only landing moved the branch, and this
  # commit is the same work rebased onto it), the tests that passed still stand.
  if receipt_carries; then
    echo "NOTE: the local tests passed on an earlier commit, and this one differs from it only in the work graph's files, so they were not asked for again." >&2
    return 0
  fi
  block "the local tests have not passed on this commit. Run 'bash $check_rel' (it says what it needs), then push again."
  printf '%s\n' "$out" | sed 's/^/  /' >&2
  [ -n "$_CARRY_WHY" ] && echo "  $_CARRY_WHY" >&2
  return 0
}

# The quick rungs run first: what the push sends and the test receipt, then the secret scan. A refusal from
# either one stops the gate here, so it costs seconds and not the minutes the stack rungs can take.
SLOW="$ELIXIR$NODE$SWIFT$KOTLIN$TF"
# A push of HEAD that adds only work-graph files to the branch it lands on carries no code, so neither the
# slow stack checks nor the review lines apply to it: the code it sits on was checked when it landed.
_GRAPH_ONLY=""
_HAND_IN=""
[ "$(python3 -c "$_CMD_READER" "$_CMD" "$(git rev-parse --verify -q 'HEAD^{tree}' 2>/dev/null)" 2>/dev/null)" = check ] && adds_only_graph && _GRAPH_ONLY=yes
gate_local_tests
gate_ci_change || fail=1
gate_work_graph || fail=1
gate_upheld_findings || fail=1
[ -n "$SECRETSCAN" ] && gate_secrets
if [ "$fail" -ne 0 ]; then
  echo "" >&2
  if [ -n "$SLOW" ]; then
    echo "Nothing was pushed. Fix the failures above and push again. The slower checks of the changed code (format, compile, lint and tests) have not run yet: they run once these pass." >&2
  else
    echo "Nothing was pushed. Fix the failures above and push again; the gate re-runs on the branch." >&2
  fi
  exit 2
fi

[ -n "$SLOW" ] && [ -z "$_GRAPH_ONLY" ] && [ -z "$_HAND_IN" ] || exit 0

# The slow rungs: each changed stack's own format, compile, lint and tests. They are skipped when this exact
# state has passed them before.
if [ -n "$PASS_KEY" ] && [ -n "$PASS_RECORD" ] && [ -f "$PASS_RECORD" ]; then
  _RECORDED="$(cat "$PASS_RECORD" 2>/dev/null)"
  # The print of the ignored files costs a walk of them, so it is taken only when the rest of the line matches.
  case "$_RECORDED" in
    "$PASS_KEY ignored="?*)
      _PRINT="$(ignored_print)"
      if [ -n "$_PRINT" ] && [ "$_RECORDED" = "$PASS_KEY ignored=$_PRINT" ]; then
        echo "NOTE: the checks of the changed code (format, compile, lint and tests) passed earlier on exactly these files and this base, with nothing uncommitted and no ignored file changed since, so they were not run again." >&2
        exit 0
      fi
      ;;
    "masthead push gate pass 3 tree="*)
      # The record is for another tree. When that tree is this one with only work-graph files changed, and
      # everything else the record names is as it was, the checks it passed read the same files.
      _WAS="${_RECORDED#*tree=}"; _WAS="${_WAS%% *}"
      _NOW="$(git rev-parse --verify -q 'HEAD^{tree}' 2>/dev/null || true)"
      if [ -n "$_NOW" ] && [ "$_WAS" != "$_NOW" ] && grep -Eq '^[0-9a-f]{40,64}$' <<<"$_WAS" \
          && [ "$(printf '%s' "$_RECORDED" | sed "s/ tree=$_WAS / tree=$_NOW /")" = "$PASS_KEY ignored=${_RECORDED##* ignored=}" ] \
          && [ -f "$_GRAPH_PY" ] && git cat-file -e "$_WAS^{tree}" 2>/dev/null \
          && python3 "$_GRAPH_PY" same-code "$_WAS" HEAD >/dev/null 2>&1; then
        _PRINT="$(ignored_print)"
        if [ -n "$_PRINT" ] && [ "${_RECORDED##* ignored=}" = "$_PRINT" ]; then
          echo "NOTE: the checks of the changed code (format, compile, lint and tests) passed earlier on a commit that differs from this one only in the work graph's files, with no ignored file changed since, so they were not run again." >&2
          exit 0
        fi
      fi
      ;;
  esac
fi
_SKIPPED="$(mktemp "${TMPDIR:-/tmp}/hard-gate-skipped.XXXXXX" 2>/dev/null || true)"
[ -n "$ELIXIR" ] && each_root gate_elixir "mix.lock mix.exs" ELIXIR
[ -n "$NODE" ]   && each_root gate_node package.json NODE
# No Rust rung; CI runs it.
[ -n "$SWIFT" ]  && each_root gate_swift Package.swift SWIFT
[ -n "$KOTLIN" ] && each_root gate_kotlin gradlew KOTLIN
[ -n "$TF" ]     && gate_tf
# Whether every check ran: no mark, and a file to hold one. When the file could not be made, nothing is known.
_ALL_RAN=no
[ -n "$_SKIPPED" ] && [ -f "$_SKIPPED" ] && [ ! -s "$_SKIPPED" ] && _ALL_RAN=yes
[ -n "$_SKIPPED" ] && rm -f "$_SKIPPED"

if [ "$fail" -ne 0 ]; then
  echo "" >&2
  echo "Nothing was pushed. Fix the failures above and push again; the gate re-runs on the branch." >&2
  exit 2
fi

# Remember the pass, but only when every check ran (a check skipped for a missing tool was not passed, and it
# must run on this commit once the tool is there), and only when the state is still the one the rungs started
# on: a commit, an edit or a new file that arrived while they ran leaves no record.
if [ "$_ALL_RAN" = yes ] && [ -n "$PASS_KEY" ] && [ -n "$PASS_RECORD" ] && [ "$(pass_key)" = "$PASS_KEY" ]; then
  _PRINT="$(ignored_print)"
  if [ -n "$_PRINT" ] && printf '%s ignored=%s\n' "$PASS_KEY" "$_PRINT" > "$PASS_RECORD.$$" 2>/dev/null; then
    mv -f "$PASS_RECORD.$$" "$PASS_RECORD" 2>/dev/null || rm -f "$PASS_RECORD.$$"
  fi
fi

exit 0
