#!/usr/bin/env python3
"""Answer a code search from the Korium code index in place of the grep.

search (PreToolUse Bash): when an agent searches across its repository's code (grep -r, rg, ag, ack, ug or
git grep, at the start of a command) for a name the index holds, the search does not run: the refusal
carries the index's answer, each hit's file:line, name and caller count. The same search sent again runs,
and every search runs for three searches after the agent asks code_locate or code_links. A search of named
files, of non-code files only, a filter after a pipe, a path outside the repository, or git grep on an
older revision always runs. Anything that goes wrong (no korium-cli, signed out, slow, no hit) lets the
search run.

index (PostToolUse code_locate or code_links): records that the agent asked the index.

Measured elsewhere (codebase-memory-mcp issue 200): a refusal that carries the index's answer moved the
index's share of code searches from 27% to 79%; context added next to a grep moved it by one point.

"""
import json
import os
import re
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from project_fact import private_dir, private_open, safe_session

FREE_SEARCHES = 3
LOOKUP_TIMEOUT_S = 4
MAX_HITS = 8
WORDS_ASKED = 2
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
REGEX_ESCAPE = re.compile(r"\\[A-Za-z]")
NON_CODE = {"md", "markdown", "txt", "rst", "log", "csv", "tsv", "json", "jsonl", "lock", "html", "htm", "css",
            "svg", "xml", "toml", "ini", "cfg", "conf", "env", "pdf", "png", "jpg", "gif"}
NON_CODE_TYPES = {"md", "markdown", "txt", "json", "html", "css", "csv", "log", "toml", "xml", "svg"}
DEFINES = {"def", "defp", "defmodule", "defmacro", "defmacrop", "defprotocol", "defimpl", "defstruct",
           "function", "func", "fn", "class", "module", "struct", "interface", "type", "alias", "use", "import"}
# Flags that take the next word as their value, per program; a cluster like -rn takes none.
VALUE_FLAGS = {
    "grep": {"-e", "-f", "-m", "-A", "-B", "-C", "-d", "-D", "--include", "--exclude", "--exclude-dir",
             "--include-dir", "--regexp", "--file", "--max-count", "--label", "--context", "--exclude-from"},
    "rg": {"-e", "-f", "-g", "-t", "-T", "-m", "-A", "-B", "-C", "-M", "-j", "-d", "-E", "-r", "--regexp",
           "--file", "--glob", "--iglob", "--type", "--type-not", "--max-count", "--context", "--max-columns",
           "--threads", "--max-depth", "--encoding", "--replace", "--sort", "--sortr", "--type-add", "--pre",
           "--pre-glob", "--max-filesize", "--engine", "--ignore-file", "--path-separator", "--colors"},
    "ag": {"-G", "-A", "-B", "-C", "-m", "--ignore", "--ignore-dir", "--depth", "--file-search-regex"},
    "ack": {"-A", "-B", "-C", "-m", "--ignore-dir", "--type"},
    "git-grep": {"-e", "-f", "-A", "-B", "-C", "-m", "--max-depth", "--threads", "--max-count", "--context"},
}
SEARCHERS = {"grep": "grep", "egrep": "grep", "fgrep": "grep", "ugrep": "grep", "ug": "rg", "rg": "rg",
             "ag": "ag", "ack": "ack"}
WRAPPERS = {"env", "command", "nice", "nohup", "time", "builtin", "caffeinate", "stdbuf"}


def text_search(pattern):
    """A phrase (a definition keyword and its name is a name), a quoted string, a hyphenated word or a key:
    text the index, which holds names, cannot answer."""
    for alt in re.split(r"\\?\|", pattern):
        words = alt.split()
        if len(words) > 1 and not (len(words) == 2 and words[0] in DEFINES):
            return True
        if re.search(r"[\"']|\w-\w|\w:$", alt):
            return True
    return False


def segments(command):
    """(words, joined_by_pipe) for each simple command, in order. A heredoc's body is not a command."""
    at = command.find("<<")
    if at >= 0:
        newline = command.find("\n", at)
        command = command if newline < 0 else command[:newline]
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    tokens = list(lexer)
    out, current, piped, k = [], [], False, 0
    while k < len(tokens):
        tok = tokens[k]
        if tok and set(tok) <= set("<>&") and ("<" in tok or ">" in tok):
            k += 2  # a redirect and its target
            continue
        if tok and set(tok) <= set(";&|()"):
            if current:
                out.append((current, piped))
            current, piped = [], tok == "|"
        else:
            current.append(tok)
        k += 1
    if current:
        out.append((current, piped))
    return out


def unwrap(words):
    """The command after VAR=value settings and wrappers like env, time and timeout."""
    i = 0
    while i < len(words):
        w = words[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1
        elif os.path.basename(w) in WRAPPERS:
            i += 1
        elif os.path.basename(w) == "timeout":
            i += 2
        else:
            break
    return words[i:]


def split_args(words, values):
    """(patterns from -e, positional words, filter values) of a search's arguments."""
    patterns, positional, filters, i, after_dashes = [], [], [], 0, False
    while i < len(words):
        w = words[i]
        if after_dashes or not w.startswith("-") or w == "-":
            positional.append(w)
        elif w == "--":
            after_dashes = True
        else:
            name, eq, value = w.partition("=")
            if name in values and not eq:
                value = words[i + 1] if i + 1 < len(words) else ""
                i += 1
            if name in ("-e", "--regexp"):
                patterns.append(value)
            elif name in ("--include", "-g", "--glob", "--iglob", "-t", "--type", "-G"):
                filters.append(value)
        i += 1
    return patterns, positional, filters


def recursive(flags):
    for w in flags:
        if w in ("-r", "-R", "--recursive", "--dereference-recursive"):
            return True
        if re.match(r"^-[A-Za-z]+$", w) and ("r" in w or "R" in w):
            return True
    return False


def non_code_only(filters):
    if not filters:
        return False
    for f in filters:
        ext = f.rsplit(".", 1)[-1].strip("*{}") if "." in f else f
        if ext.lower() not in NON_CODE and f.lower() not in NON_CODE_TYPES:
            return False
    return True


def search_of(words, cwd):
    """(pattern, targets, filters) when `words` is a search across code, else None."""
    words = unwrap(words)
    if not words:
        return None
    prog = os.path.basename(words[0])
    if prog == "git":
        rest = words[1:]
        while rest and rest[0] in ("-C", "-c") and len(rest) > 1:
            if rest[0] == "-C":
                cwd = os.path.join(cwd, rest[1])
            rest = rest[2:]
        if not rest or rest[0] != "grep":
            return None
        kind, args = "git-grep", rest[1:]
    elif prog in SEARCHERS:
        kind, args = SEARCHERS[prog], words[1:]
        if kind == "grep" and not recursive([w for w in args if w.startswith("-")]):
            return None
    else:
        return None
    patterns, positional, filters = split_args(args, VALUE_FLAGS[kind])
    if not patterns:
        if not positional:
            return None
        patterns, positional = [positional[0]], positional[1:]
    if any(text_search(p) for p in patterns):
        return None  # text, not a code name: the index holds names
    if kind == "git-grep":
        dashes = args.index("--") if "--" in args else len(args)
        before = split_args(args[:dashes], VALUE_FLAGS[kind])[1]
        revisions = [w for w in before if w not in patterns and not os.path.exists(os.path.join(cwd, w))]
        if revisions:
            return None  # an older revision: the index holds the branch, not history
        filters += [w for w in positional if any(c in w for c in "*?")]
        positional = [w for w in positional if not any(c in w for c in "*?")]
    return " ".join(patterns), positional, filters, cwd


def repo_root(cwd):
    try:
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                           timeout=2, stdin=subprocess.DEVNULL)
    except Exception:
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def across_code(targets, filters, cwd, root):
    """True when the search reaches a folder of the repository and is not limited to non-code files."""
    if non_code_only(filters):
        return False
    if not targets:
        return True
    reaches = False
    for t in targets:
        if "$" in t or "`" in t:
            return False  # a path the hook cannot resolve
        path = os.path.realpath(os.path.join(cwd, os.path.expanduser(t)))
        if path != root and not path.startswith(root + os.sep):
            return False  # outside the repository
        if os.path.isdir(path):
            reaches = True
    return reaches


def search_words(pattern):
    plain = REGEX_ESCAPE.sub(" ", pattern.replace("\\.", "."))
    found = []
    for w in sorted(WORD.findall(plain), key=len, reverse=True):
        if len(w.rsplit(".", 1)[-1]) >= 4 and w not in found and w not in DEFINES:
            found.append(w)
    return found[:WORDS_ASKED]


def korium_cli():
    for path in [os.environ.get("KORIUM_CLI", "")] + [p for p in os.environ.get("PATH", "").split(os.pathsep)]:
        candidate = path if path.endswith("korium-cli") else os.path.join(path, "korium-cli")
        if path and os.access(candidate, os.X_OK):
            return candidate
    for candidate in ("/usr/local/bin/korium-cli", "/opt/homebrew/bin/korium-cli",
                      os.path.expanduser("~/.local/bin/korium-cli")):
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def lookup(cli, root, word):
    try:
        r = subprocess.run([cli, "search", "--json", "--limit", "10", "--repo-root", root, word],
                           capture_output=True, text=True, timeout=LOOKUP_TIMEOUT_S, stdin=subprocess.DEVNULL,
                           cwd=root)
        data = json.loads(r.stdout) if r.returncode == 0 else {}
    except Exception:
        return []
    rows = data if isinstance(data, list) else (data.get("results") or data.get("hits") or [])
    return [row for row in rows if isinstance(row, dict)]


def named(row, word):
    """True when the hit's own name holds the word: a fuzzy neighbour is not an answer."""
    name = re.split(r"[.:/#]", str(row.get("fq_name") or ""))[-1]
    return word.rsplit(".", 1)[-1].lower() in name.lower()


def answer(words, rows_by_word):
    lines, seen = [], set()
    for word in words:
        for row in rows_by_word.get(word, []):
            if not named(row, word):
                continue
            key = (row.get("rel_path"), row.get("start_line"))
            if key in seen:
                continue
            seen.add(key)
            callers = row.get("callers")
            told = "" if callers is None else f", {callers} caller{'s' if callers != 1 else ''}"
            ident = f" (id {row.get('id')})" if row.get("id") else ""
            lines.append(f"- {row.get('rel_path')}:{row.get('start_line')}-{row.get('end_line')} "
                         f"{row.get('kind') or 'symbol'} {row.get('fq_name')}{told}{ident}")
            if len(lines) >= MAX_HITS:
                return lines
    return lines


def links_call(root):
    """The repo and head_sha code_links needs, as this checkout names them, or nothing when git cannot say."""
    try:
        first = subprocess.run(["git", "-C", root, "rev-list", "--max-parents=0", "HEAD"], capture_output=True,
                               text=True, timeout=2, stdin=subprocess.DEVNULL).stdout.split()
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=2,
                              stdin=subprocess.DEVNULL).stdout.strip()
    except Exception:
        return ""
    return f", repo rootsha:{first[0]} and head_sha {head}" if first and head else ""


def state_path(data):
    folder = private_dir("claude-code-search", safe_session(data.get("session_id")))
    agent = re.sub(r"[^A-Za-z0-9_-]", "", str(data.get("agent_id") or "")) or "main"
    return os.path.join(folder, agent + ".json") if folder else None


def read_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


def write_state(path, state):
    try:
        with private_open(path) as f:
            json.dump(state, f)
    except Exception:
        pass


def search(data):
    if data.get("tool_name") != "Bash":
        return
    command = str((data.get("tool_input") or {}).get("command") or "")
    if not re.search(r"\b(grep|rg|ag|ack|ug|ugrep)\b", command):
        return
    cwd = str(data.get("cwd") or os.getcwd())
    found = None
    for words, piped in segments(command):
        plain = unwrap(words)
        if plain and plain[0] == "cd" and len(plain) > 1:
            cwd = os.path.join(cwd, os.path.expanduser(plain[1]))
            continue
        if piped:
            continue  # a filter of another command's output
        found = search_of(words, cwd)
        if found:
            break
    if not found:
        return
    pattern, targets, filters, where = found
    root = repo_root(where)
    if not root or not across_code(targets, filters, where, os.path.realpath(root)):
        return
    path = state_path(data)
    state = read_state(path) if path else {}
    if state.get("answered") == command:
        state.pop("answered", None)
        write_state(path, state)
        return
    since = state.get("since_index")
    if isinstance(since, int) and since < FREE_SEARCHES:
        state["since_index"] = since + 1
        write_state(path, state)
        return
    words = search_words(pattern)
    cli = korium_cli()
    if not words or not cli:
        return
    with ThreadPoolExecutor(max_workers=len(words)) as pool:
        rows = dict(zip(words, pool.map(lambda w: lookup(cli, root, w), words)))
    lines = answer(words, rows)
    if not lines:
        return
    links = links_call(root)
    state["answered"] = command
    if path:
        write_state(path, state)
    reason = ("The Korium code index answers this search, so the grep did not run. Where "
              + " and ".join(f'"{w}"' for w in words) + " is named in this checkout's index:\n"
              + "\n".join(lines)
              + "\nRead those spans with offset and limit. To see every place that calls one, and what it calls, "
                f"send code_links with its id{links}. To run the search anyway, as for a string, a comment or a file type the index does not "
                "read, send the same command again and it runs. After a code_locate or code_links call, your "
                f"next {FREE_SEARCHES} searches run without this.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def index(data):
    path = state_path(data)
    if not path:
        return
    state = read_state(path)
    state["since_index"] = 0
    write_state(path, state)


def main():
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            return
        mode = sys.argv[1] if len(sys.argv) > 1 else ""
        if mode == "search":
            search(data)
        elif mode == "index":
            index(data)
    except Exception:
        return  # a search is never stopped by this hook's own failure


if __name__ == "__main__":
    main()
