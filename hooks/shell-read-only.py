#!/usr/bin/env python3
"""Read-only shell for the helpers that judge or look (PreToolUse Bash).

The verifier, security reviewer, architecture reviewer, diagnoser, reader, database designer and builder read code,
run its tests and look at git history. Any command that only reads passes, however it is spelled: cd, git -C,
sed -n, globs, pipes, quotes and backslashes. Refused are the commands that change something or reach out:

- writing or deleting files (rm, mv, cp, sed -i, a > redirect, and the like), except into /tmp or /dev/null;
- changing git state (commit, checkout, reset, push, stash, and the like);
- the network: network programs, a URL other than this machine, /dev/tcp, gh beyond reading;
- starting or stopping things: containers, databases, servers, installs, kill;
- reading credentials (.env, ssh keys, cloud and package-manager tokens).

The builder writes code, so its shell is held to an allow-list as well: reads, and a test run by its runner or a
script by its path, with no inline code, no git -c and no GIT_ or PAGER variable (MAST-92).
The database designer's database programs are judged by designer-gate.py, not here.
Robert, December 11, 2026, on the hundreds of refused reads: "fix this shit". Every other agent passes.
"""
import json
import os
import re
import shlex
import sys

from db_program import PROGRAMS as DESIGNER_PROGRAMS, program

AGENTS = ("verifier", "security-reviewer", "architecture-reviewer", "adjudicator", "diagnoser", "reader",
          "database-designer", "builder")

NETWORK = {"nc", "ncat", "netcat", "telnet", "ssh", "scp", "sftp", "rsync", "ftp", "dig",
           "nslookup", "host", "aws", "gcloud", "az", "kubectl", "fly", "flyctl", "heroku", "vercel"}
WRITES = {"rm", "rmdir", "mv", "cp", "dd", "truncate", "shred", "chmod", "chown", "chgrp", "ln", "install",
          "touch", "mkdir", "unlink", "patch", "tar", "unzip", "zip", "gzip", "gunzip"}
STARTS = {"docker", "podman", "docker-compose", "pg_ctl", "postgres", "pg_ctlcluster", "redis-server",
          "mysqld", "mongod", "systemctl", "service", "launchctl", "brew", "apt", "apt-get", "yum", "pip",
          "pip3", "pipx", "gem", "kill", "pkill", "killall", "sudo", "su", "shutdown", "reboot", "crontab",
          "open", "osascript", "claude", "psql", "pg_restore", "createdb", "dropdb", "pg_dump", "mysql", "redis-cli"}
GIT_READS = {"status", "diff", "log", "show", "blame", "rev-parse", "ls-files", "ls-tree", "describe", "grep",
             "shortlog", "cat-file", "merge-base", "rev-list", "name-rev", "reflog", "whatchanged",
             "for-each-ref", "show-ref", "range-diff", "annotate", "count-objects", "var", "version", "help",
             "branch", "tag", "remote", "worktree", "stash", "config", "check-ignore", "check-attr", "notes"}
# Read only with no argument or only these list flags; anything else changes state.
GIT_LIST_ONLY = {"branch": {"-a", "-r", "-v", "-vv", "--all", "--list", "-l", "--show-current", "--contains",
                            "--merged", "--no-merged", "--remotes", "--verbose", "--sort", "--points-at"},
                 "tag": {"-l", "--list", "--contains", "--points-at", "--sort", "-n"},
                 "remote": {"-v", "--verbose", "show", "get-url"},
                 "worktree": {"list", "--porcelain"},
                 "stash": {"list", "show", "-p"},
                 "config": {"--get", "--get-all", "--list", "-l", "--get-regexp", "--show-origin"},
                 "notes": {"list", "show"}}
GH_READS = {"view", "list", "diff", "status", "checks"}
PACKAGE_WRITES = {"install", "add", "remove", "uninstall", "publish", "update", "upgrade", "link", "ci"}
CREDENTIALS = re.compile(
    r"(^|[/:=])\.env($|[./])|\.pgpass|\.netrc|(^|/)\.aws(/|$)|(^|/)\.ssh(/|$)|\.gnupg|\.docker/config|"
    r"\.kube/config|\.npmrc|\.pypirc|\.git-credentials|id_(rsa|dsa|ecdsa|ed25519)|\.(pem|key|p12|pfx)$|"
    r"(^|/)credentials(\.json)?$|gh/hosts\.yml|\.config/gcloud|\.azure(/|$)|(^|/)secrets?\.(ya?ml|json|env)$")
URL = re.compile(r"(?i)\b(?:https?|ftp|wss?)://([^/\s'\"]+)")
LOCAL_HOSTS = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)(:\d+)?$")
SAFE_TARGET = re.compile(r"^(/dev/null|/dev/stdout|/dev/stderr|/tmp/|/private/tmp/|/var/folders/|\$TMPDIR/|"
                         r"\$\{TMPDIR\}/|\$CLAUDE_JOB_DIR/tmp/|(?!.*\.\./).*\.claude/state/review/scratch/)")
INLINE_RISK = re.compile(r"urllib|requests|http\.client|socket|fetch\(|subprocess|os\.system|os\.remove|"
                         r"os\.unlink|rmtree|shutil\.(move|copy)|open\([^)]*['\"][wax]|write_text|write_bytes|"
                         r"\.unlink\(|child_process|writeFile|unlinkSync|rmSync")
WRAPPERS = {"env", "command", "nice", "nohup", "time", "xargs", "builtin", "timeout", "stdbuf", "caffeinate"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "eval"}
INTERPRETERS = re.compile(r"^(python[0-9.]*|node|ruby|perl|php|deno|bun)$")
# The builder writes code, so its shell is held to what it may run, not to what it may not (MAST-92): reads,
# and a test run by its runner or a script by its path. Its files change only through its edit tools.
BUILDER_READS = {"cat", "ls", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "find", "diff", "cmp", "file",
                 "stat", "pwd", "echo", "printf", "true", "false", "test", "[", "sort", "uniq", "cut", "tr",
                 "basename", "dirname", "realpath", "which", "date", "jq", "tree", "du", "git", "cd"}
BUILDER_TESTS = {"pytest": None, "rspec": None, "jest": None, "vitest": None, "phpunit": None,
                 "mix": {"test"}, "npm": {"test", "t"}, "pnpm": {"test"}, "yarn": {"test"}, "bun": {"test"},
                 "go": {"test", "vet"}, "cargo": {"test", "check"}, "make": {"test", "check"},
                 "npx": {"jest", "vitest", "pytest"}, "bundle": {"exec"}, "deno": {"test"}}
BUILDER_MODULES = {"pytest", "unittest", "doctest"}


class Refused(Exception):
    pass


def agent_of(data):
    for field in ("agent_type", "subagent_type", "agent_name"):
        value = data.get(field)
        if not isinstance(value, str) or not value:
            continue
        parts = value[len("masthead:"):].split(":") if value.startswith("masthead:") else [value]
        for part in reversed(parts):
            for name in AGENTS:
                if part == name or re.match(re.escape(name) + r"[-_.]", part):
                    return name
    return None


def inner_commands(text):
    """The commands inside $( ) and backticks, which the shell runs too."""
    found, i = [], 0
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "'":  # nothing runs inside single quotes
            j = text.find("'", i + 1)
            i = len(text) if j < 0 else j + 1
            continue
        if text.startswith("$(", i) and not text.startswith("$((", i):
            depth, j = 1, i + 2
            while j < len(text) and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            found.append(text[i + 2:j - 1])
            i = j
        elif text[i] == "`":
            j = text.find("`", i + 1)
            j = len(text) if j < 0 else j
            found.append(text[i + 1:j])
            i = j + 1
        else:
            i += 1
    return found


def segments(command):
    """Split a command line into simple commands and redirect targets, the way the shell reads it."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        raise Refused("the command's quotes do not close, so it cannot be read")
    current, out = [], []
    k = 0
    while k < len(tokens):
        tok = tokens[k]
        if tok and set(tok) <= set("<>&|") and (">" in tok or "<" in tok):
            target = tokens[k + 1] if k + 1 < len(tokens) else ""
            if ">" in tok and not tok.endswith("&") and not target.startswith("&") and not target.isdigit():
                if current and current[-1].isdigit():
                    current.pop()
                if not SAFE_TARGET.match(target):
                    raise Refused(f"it writes to {target or 'a file'} (only /tmp and /dev/null take a > redirect)")
            elif current and current[-1].isdigit():
                current.pop()
            k += 2
            continue
        if tok and set(tok) <= set(";&|()"):
            if current:
                out.append(current)
            current = []
        else:
            current.append(tok)
        k += 1
    if current:
        out.append(current)
    return out


def flag_value(words, *names):
    for i, w in enumerate(words):
        for n in names:
            if w == n and i + 1 < len(words):
                return words[i + 1]
            if w.startswith(n + "="):
                return w.split("=", 1)[1]
    return None


def judge(words, agent, depth=0):
    if depth > 4:
        raise Refused("it nests shells too deep to read")
    i = 0
    while i < len(words):
        w = words[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w) or w in ("!", "{", "}", "then", "do", "else", "elif", "if",
                                                              "while", "until", "for", "in", "done", "fi"):
            i += 1
        elif os.path.basename(w) in WRAPPERS:
            i += 1
            while i < len(words) and (words[i].startswith("-") or re.match(r"^[A-Za-z_]\w*=", words[i])
                                      or re.match(r"^\d+[smhd]?$", words[i])):
                i += 1
        else:
            break
    if i >= len(words):
        return
    prog, args = os.path.basename(words[i]), words[i + 1:]
    for word in words:
        if CREDENTIALS.search(word):
            raise Refused(f"it reads a credential file ({word})")
        if re.search(r"/dev/(tcp|udp)", word):
            raise Refused("/dev/tcp and /dev/udp open a network socket")
    if agent == "database-designer" and program(words) in DESIGNER_PROGRAMS:
        return  # judged by designer-gate.py
    if agent == "builder":
        if any(re.match(r"^(GIT_\w*|\w*PAGER|\w*EDITOR)=", w) for w in words[:i]):
            raise Refused("a GIT_, PAGER or EDITOR variable can make a read run a program")
        builder_runs(prog, args)
    if prog in ("curl", "wget"):
        hosts = [h for a in args for h in URL.findall(a)]
        if not hosts or any(not LOCAL_HOSTS.match(h) for h in hosts):
            raise Refused(f"{prog} may reach only this machine (localhost)")
        out = flag_value(args, "-o", "-O", "--output", "--output-document")
        if out and not SAFE_TARGET.match(out) or any(a in ("-O", "--remote-name") for a in args):
            raise Refused(f"{prog} writes the download to a file (only into /tmp)")
        return
    if prog in NETWORK:
        raise Refused(f"{prog} reaches the network")
    if prog in ("mkdir", "touch", "rm") and all(SAFE_TARGET.match(a) for a in args if not a.startswith("-")):
        return
    if prog in WRITES:
        raise Refused(f"{prog} changes files")
    if prog in STARTS:
        raise Refused(f"{prog} starts, stops or changes something outside the code")
    if prog in ("tee",) and any(not a.startswith("-") and not SAFE_TARGET.match(a) for a in args):
        raise Refused("tee writes a file (only into /tmp or /dev/null)")
    if prog in ("sed", "gsed") and any(a == "-i" or a.startswith("-i") or a.startswith("--in-place") for a in args):
        raise Refused("sed -i changes the file")
    if prog in ("perl",) and any(re.match(r"^-\w*i", a) for a in args):
        raise Refused("perl -i changes the file")
    if prog == "find":
        if any(a in ("-delete", "-fprint", "-fprintf", "-fls") for a in args):
            raise Refused("find -delete or -fprint changes files")
        for k, a in enumerate(args):
            if a in ("-exec", "-execdir", "-ok", "-okdir"):
                run = []
                for b in args[k + 1:]:
                    if b in (";", "+", "\\;"):
                        break
                    run.append(b)
                judge(run, agent, depth + 1)
    if prog == "git":
        j = 0
        while j < len(args) and args[j].startswith("-"):
            j += 2 if args[j] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
        sub = args[j] if j < len(args) else ""
        rest = args[j + 1:]
        if sub and sub not in GIT_READS:
            raise Refused(f"git {sub} changes the repository or reaches the network")
        if sub in GIT_LIST_ONLY:
            allowed = GIT_LIST_ONLY[sub]
            for a in rest:
                if a.startswith("-") and a.split("=")[0] not in allowed:
                    raise Refused(f"git {sub} {a} changes the repository")
            plain = [a for a in rest if not a.startswith("-")]
            if sub == "stash" and not plain:
                raise Refused("git stash puts your changes away")
            if sub in ("remote", "worktree", "stash", "notes") and plain and plain[0] not in allowed:
                raise Refused(f"git {sub} {plain[0]} changes the repository")
            if sub in ("branch", "tag") and plain and not any(a in allowed for a in rest):
                raise Refused(f"git {sub} with a name makes one")
            if sub == "config" and not any(a in allowed for a in rest):
                raise Refused("git config without --get or --list changes settings")
        if any(a.startswith("--output") or (sub == "grep" and (re.match(r"^-[a-zA-Z]*O", a)
                                                              or a.startswith("--open"))) for a in rest):
            raise Refused(f"git {sub} with that flag writes a file or runs a program")
    if prog == "gh":
        plain = [a for a in args if not a.startswith("-")]
        if len(plain) < 2 or plain[1] not in GH_READS or plain[0] in ("api", "auth", "secret", "extension"):
            raise Refused("gh may only view, list or diff")
    if prog in ("npm", "pnpm", "yarn", "bun", "cargo", "mix", "go", "poetry", "uv", "bundle", "composer"):
        if any(a in PACKAGE_WRITES for a in args[:2]) or (prog == "mix" and args[:1] and
                                                          re.match(r"^(deps\.get|ecto\.|phx\.server|release)",
                                                                   args[0])):
            raise Refused(f"{prog} {args[0] if args else ''} installs, publishes or changes a database")
    if prog in ("semgrep", "opengrep"):
        if prog == "semgrep" and "--metrics=off" not in args and flag_value(args, "--metrics") != "off":
            raise Refused(f"{prog} sends usage data home unless run with --metrics=off")
        config = flag_value(args, "--config", "-c", "-f")
        if config and (config in ("auto",) or re.match(r"^(p|r|s)/", config)):
            raise Refused(f"{prog} --config {config} downloads rules; use a local rules file")
    if prog in SHELLS:
        payload = None
        if prog == "eval":
            payload = " ".join(args)
        elif "-c" in args:
            payload = args[args.index("-c") + 1] if args.index("-c") + 1 < len(args) else ""
        elif args and not args[0].startswith("-"):
            return  # a script file by name runs like a test or a tool
        if payload is not None:
            check(payload, agent, depth + 1)
        return
    if INTERPRETERS.match(prog):
        inline = flag_value(args, "-c", "-e", "--eval", "-p")
        if inline is not None and INLINE_RISK.search(inline):
            raise Refused(f"the inline {prog} script writes files, runs programs or reaches the network")


def builder_runs(prog, args):
    """Refuse a builder command that is neither a read nor a test run by its runner or by its script's path."""
    plain = [a for a in args if not a.startswith("-")]
    if prog in BUILDER_READS:
        k = 0
        while prog == "git" and k < len(args) and args[k].startswith("-"):
            if args[k].split("=")[0] in ("-c", "--config-env", "--exec-path"):
                raise Refused("git -c, --config-env and --exec-path can make a read run a program")
            k += 2 if args[k] in ("-C", "--git-dir", "--work-tree", "--namespace") else 1
        return
    if prog in BUILDER_TESTS:
        allowed = BUILDER_TESTS[prog]
        if allowed is None or (plain and plain[0] in allowed and (prog != "bundle" or
                                                                    plain[1:2] in (["rspec"], ["rake"]))):
            return
        raise Refused(f"{prog} {plain[0] if plain else ''} is not a test run")
    if prog in SHELLS and prog != "eval" and "-c" not in args and plain:
        return  # a script by its path, such as the repository's test script
    if INTERPRETERS.match(prog) and prog not in ("perl", "php"):
        if any(a in ("-c", "-e", "--eval", "-p", "--print", "-E", "-r") or re.match(r"^-[a-zA-Z]*[ce]$", a)
               for a in args):
            raise Refused(f"the builder runs no inline {prog} code; put it in a file its brief names")
        module = flag_value(args, "-m")
        if module is not None:
            if module in BUILDER_MODULES:
                return
            raise Refused(f"{prog} -m {module} is not a test run")
        if plain:
            return  # a script or a test file by its path
    if prog in SHELLS and ("-c" in args or prog == "eval"):
        return  # its payload is judged as a command of its own
    raise Refused(f"the builder's shell runs reads and tests, and {prog} is neither")


def check(command, agent, depth=0):
    for inner in inner_commands(command):
        check(inner, agent, depth + 1)
    if depth == 0 and re.search(r"<<-?\s*['\"]?\w+", command):
        # A heredoc's body is the program's input, not a command; judge only its first line.
        first = command.split("\n", 1)[0]
        body = command.split("\n", 1)[1] if "\n" in command else ""
        if re.search(r"^\s*(python[0-9.]*|node|ruby|perl)\b", first) and INLINE_RISK.search(body):
            raise Refused("the script fed to it writes files, runs programs or reaches the network")
        command = first
    for words in segments(command):
        judge(words, agent, depth)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(data, dict) or data.get("tool_name") != "Bash":
        return
    agent = agent_of(data)
    if not agent:
        return
    command = str((data.get("tool_input") or {}).get("command") or "")
    try:
        check(command, agent)
    except Refused as why:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"The {agent}'s shell reads and runs tests, but this command changes or reaches out: {why}. "
                "Anything that only reads passes, however it is written (cd, git -C, sed -n, pipes, globs). "
                "Write findings with the Write tool, into the file your brief names.")}}))


if __name__ == "__main__":
    main()
