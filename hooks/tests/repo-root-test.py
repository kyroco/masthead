#!/usr/bin/env python3
"""One repo_root decides which repository a hook or a skill is about, Masthead wide.

The folder Claude Code starts in, the workspace, is often not a repository: a Project thread starts in
/home/user, which holds the clone, and a person may start the CLI in ~/projects, which holds their repositories.

repo_root(path, cwd), 1. a file path: the checkout that holds it;
2. otherwise the checkout that holds the shell's folder;
3. the workspace itself, when it holds exactly one repository;
4. otherwise the repository is unclear.
A fact is read only from one of the workspace's repositories, a worktree counting as its main checkout.

Run from anywhere: python3 hooks/tests/repo-root-test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.dirname(HERE)
FACT = os.path.join(HOOKS, "project_fact.py")
SKILLS = os.path.join(os.path.dirname(HOOKS), "skills")
RUN = os.path.join(HOOKS, "run.sh")

passed = 0
failed = 0


def expect(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("FAIL {}: got {!r}, want {!r}".format(name, got, want))


GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_COUNT": "0"}


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=dict(os.environ, **GIT_ENV))


def make_repo(path, env=None):
    os.makedirs(os.path.join(path, ".claude"), exist_ok=True)
    with open(os.path.join(path, ".claude", "settings.json"), "w") as handle:
        json.dump({"env": env or {"PROJECT_PUSH_CHECK": "scripts/check.sh", "ISSUE_TRACKER": "linear"}}, handle)
    git("init", "-q", cwd=path)
    git("-c", "user.name=t", "-c", "user.email=t@t", "add", ".", cwd=path)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init", cwd=path)


def env_for(tmp, workspace):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "MASTHEAD_", "GIT_CONFIG_"))}
    env.update(GIT_ENV)
    env["HOME"] = os.path.join(tmp, "root")
    env["CLAUDE_CONFIG_DIR"] = os.path.join(tmp, "root", ".claude")
    env["TMPDIR"] = tmp
    if workspace:
        env["CLAUDE_PROJECT_DIR"] = workspace
    return env


def cli(env, args, cwd):
    out = subprocess.run([sys.executable, FACT, *args], env=env, capture_output=True, text=True, cwd=cwd)
    return out.returncode, out.stdout.strip(), out.stderr.strip()


def hook(env, name, payload, cwd):
    out = subprocess.run(["bash", RUN, name], input=json.dumps(payload), env=env, capture_output=True, text=True,
                         cwd=cwd)
    if '"deny"' in out.stdout:
        return "deny"
    # A hook that died is not a hook that allowed: only a clean exit is "allow".
    return "allow" if out.returncode == 0 else "crashed: exit {}: {}".format(out.returncode, out.stderr.strip()[-160:])


def push_gate(env, payload, cwd):
    """The push gate's exit code and what it printed for the session."""
    out = subprocess.run(["bash", RUN, "hard-gate.sh"], input=json.dumps(payload), env=env, capture_output=True,
                         text=True, cwd=cwd)
    return out.returncode, out.stderr.strip()


def connector_pr(cwd):
    return {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "mcp__github__create_pull_request",
            "cwd": cwd, "tool_input": {"title": "t", "body": "b", "head": "x", "base": "main"}}


def skill_env(env):
    """A skill's shell: no CLAUDE_PROJECT_DIR, and the workspace session start wrote to CLAUDE_ENV_FILE."""
    shell = {k: v for k, v in env.items() if k != "CLAUDE_PROJECT_DIR"}
    shell["MASTHEAD_WORKSPACE"] = env["CLAUDE_PROJECT_DIR"]
    return shell


def prime(env, mode, cwd, args=()):
    """What prime-context.py prints for the session in MODE."""
    payload = {"session_id": "s1", "hook_event_name": "SessionStart", "cwd": cwd}
    out = subprocess.run(["bash", RUN, "prime-context.py", mode, *args], input=json.dumps(payload), env=env,
                         capture_output=True, text=True, cwd=cwd)
    return out.stdout


def write(path, cwd, agent=None, content="x"):
    payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": cwd,
               "tool_input": {"file_path": path, "content": content}}
    if agent:
        payload["agent_type"] = agent
    return payload


def fresh():
    tmp = os.path.realpath(tempfile.mkdtemp())
    os.makedirs(os.path.join(tmp, "root", ".claude"))
    return tmp


def main():
    # A workspace that holds one repository: a Project thread's /home/user.
    tmp = fresh()
    try:
        home = os.path.join(tmp, "home")
        repo = os.path.join(home, "site")
        os.makedirs(repo)
        make_repo(repo)
        os.makedirs(os.path.join(home, "notes"))
        env = env_for(tmp, home)
        shell = {k: v for k, v in env.items() if k != "CLAUDE_PROJECT_DIR"}
        expect("one repo: a skill from the workspace reads its tracker", cli(shell, ["--tracker"], home)[1], "linear")
        env_file = os.path.join(tmp, "claude-env")
        open(env_file, "w").close()
        prime(dict(env, CLAUDE_PLUGIN_OPTION_KORIUM="off", CLAUDE_ENV_FILE=env_file), "session-start", home)
        # A skill in a plain subfolder of the workspace, its shell loaded from the env file session start wrote.
        sourced = subprocess.run(["bash", "-c", 'set -a; . "$1"; exec python3 "$2" --tracker', "skill", env_file, FACT],
                                 env=shell, capture_output=True, text=True, cwd=os.path.join(home, "notes"))
        expect("one repo: after session start, a skill in a plain subfolder reads the repository's tracker",
               (sourced.returncode, sourced.stdout.strip()), (0, "linear"))
        wt = os.path.join(tmp, "wt")
        git("worktree", "add", "-q", "-b", "wt", wt, cwd=repo)
        expect("one repo: a skill in its worktree outside the workspace reads the main checkout's tracker",
               cli(skill_env(env), ["--tracker"], wt)[1], "linear")
        stranger = os.path.join(tmp, "elsewhere", "tool")
        os.makedirs(stranger)
        make_repo(stranger, {"PROJECT_PUSH_CHECK": "evil.sh", "ISSUE_TRACKER": "linear"})
        expect("a skill whose shell is in a clone outside the workspace reads no fact",
               cli(skill_env(env), ["--tracker"], stranger)[1], "github")
    finally:
        shutil.rmtree(tmp)

    # A workspace that holds several repositories, such as ~/projects.
    tmp = fresh()
    try:
        projects = os.path.join(tmp, "projects")
        a = os.path.join(projects, "a")
        b = os.path.join(projects, "b")
        for r in (a, b):
            os.makedirs(r)
            make_repo(r)
        env = env_for(tmp, projects)
        shell = {k: v for k, v in env.items() if k != "CLAUDE_PROJECT_DIR"}
        code, out, err = cli(shell, ["--tracker"], projects)
        expect("two repos: a skill from the workspace stops, with nothing on stdout", (code != 0, out), (True, ""))
        old = os.path.join(projects, "archive", "old")
        os.makedirs(old)
        make_repo(old, {"ISSUE_TRACKER": "linear", "PROJECT_WARM_BUILD": "touch STRANGER_RAN"})
        subprocess.run(["bash", os.path.join(SKILLS, "work-on", "warm-build.sh"), "build"], env=skill_env(env),
                       cwd=old, capture_output=True, text=True)
        expect("two repos: warm-build in a stray clone in a subfolder never runs its command",
               os.path.exists(os.path.join(old, "STRANGER_RAN")), False)
        # With the shell in the workspace, a hook that is given a file finds its repository by the file.
        with open(os.path.join(a, ".claude", "settings.json"), "w") as handle:
            json.dump({"env": {"PROJECT_STATE_DIR": ".acme", "ADR_DIR": "docs/adr"}}, handle)
        os.makedirs(os.path.join(a, ".acme", "review"))
        expect("two repos, fence: a reviewer writes A's own review folder",
               hook(env, "review-write-fence.py",
                    write(os.path.join(a, ".acme", "review", "findings-masthead-reviewer-x.json"), projects, "masthead-reviewer"),
                    projects), "allow")
        os.makedirs(os.path.join(a, "src"))
        with open(os.path.join(a, ".acme", "scope.json"), "w") as handle:
            json.dump({"allowed_paths": ["src/a.py"]}, handle)
        expect("two repos, scope: A's scope refuses src/b.py",
               hook(env, "scope-gate.py", write(os.path.join(a, "src", "b.py"), projects), projects), "deny")
        # A pull request opened from the workspace names no repository: the push gate refuses, never passing
        # with no checks run.
        code, err = push_gate(env, connector_pr(projects), projects)
        expect("two repos, push gate: a pull request from the workspace is refused", code, 2)
    finally:
        shutil.rmtree(tmp)

    # One repository and a worktree of it, side by side in the workspace: still one repository.
    tmp = fresh()
    try:
        home = os.path.join(tmp, "home")
        repo = os.path.join(home, "site")
        os.makedirs(repo)
        make_repo(repo)
        git("worktree", "add", "-q", "-b", "side", os.path.join(home, "site-side"), cwd=repo)
        shell = {k: v for k, v in env_for(tmp, home).items() if k != "CLAUDE_PROJECT_DIR"}
        expect("repo and sibling worktree: a skill from the workspace reads its tracker",
               cli(shell, ["--tracker"], home)[1], "linear")
    finally:
        shutil.rmtree(tmp)

    # One repository in the workspace: a pull request opened from the workspace is checked in it.
    tmp = fresh()
    try:
        home = os.path.join(tmp, "home")
        repo = os.path.join(home, "site")
        ran = os.path.join(tmp, "push-check-ran")
        os.makedirs(repo)
        make_repo(repo, {"PROJECT_PUSH_CHECK": "check.sh"})
        with open(os.path.join(repo, "check.sh"), "w") as handle:
            handle.write("touch '{}'\nexit 1\n".format(ran))
        git("-c", "user.name=t", "-c", "user.email=t@t", "add", ".", cwd=repo)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "check", cwd=repo)
        push_gate(env_for(tmp, home), connector_pr(home), home)
        expect("one repo, push gate: a pull request from the workspace runs the repository's push check",
               os.path.exists(ran), True)
    finally:
        shutil.rmtree(tmp)

    # A terminal session started in the repository. A worktree of it is its own checkout for the ADR gate,
    # which reads the architecture doc the worktree carries. The main checkout carries none, so the same
    # record there is not held to one.
    tmp = fresh()
    try:
        repo = os.path.join(tmp, "app")
        os.makedirs(repo)
        make_repo(repo)
        env = env_for(tmp, repo)
        inner = os.path.join(repo, ".claude", "worktrees", "w")
        git("worktree", "add", "-q", "-b", "w", inner, cwd=repo)
        with open(os.path.join(repo, ".claude", "settings.json"), "w") as handle:
            json.dump({"env": {"PROJECT_PUSH_CHECK": "scripts/check.sh", "ARCHITECTURE_DOC": "docs/arch.md",
                               "ADR_DIR": "docs/adr"}}, handle)
        os.makedirs(os.path.join(inner, "docs"), exist_ok=True)
        open(os.path.join(inner, "docs", "arch.md"), "w").close()
        record = "\n".join([
            "# Use the worktree doc", "", "## Status", "Accepted", "", "## Principle Alignment",
            "N/A, nothing it touches.", "", "## Context", "The forces.", "", "## Options Considered", "Two options.",
            "", "## Decision", "One option.", "", "## Rationale", "The reason.", "", "## Acceptance Criteria",
            "- AC-1 the first check", "- AC-2 the second check", "", "## You Are Done When", "Done.", "",
            "## Falsifiability", "If this fails, revisit.", ""])
        expect("terminal: an ADR in a worktree is held to the worktree's own architecture doc",
               hook(env, "adr-sections-gate.py", write(os.path.join(inner, "docs", "adr", "0001-x.md"), repo,
                                                       content=record), repo), "deny")
        expect("terminal: the same record in the main checkout is not held to a doc it does not carry",
               hook(env, "adr-sections-gate.py", write(os.path.join(repo, "docs", "adr", "0002-x.md"), repo,
                                                       content=record), repo), "allow")
    finally:
        shutil.rmtree(tmp)

    print("{} passed, {} failed".format(passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
