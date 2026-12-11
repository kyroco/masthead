#!/usr/bin/env python3
"""shell-read-only.py: a helper's command that only reads passes, however it is written; one that changes
something or reaches out is refused. Run from anywhere: python3 hooks/tests/shell-read-only-test.py
"""
import json
import pathlib
import subprocess
import sys

HOOK = pathlib.Path(__file__).resolve().parents[1] / "shell-read-only.py"
passed, failed = 0, []


def decide(command, agent="masthead:verifier"):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    if agent:
        payload["agent_type"] = agent
    out = subprocess.run(["python3", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True,
                         timeout=30).stdout
    return "deny" if '"deny"' in out else "allow"


def expect(want, command, agent="masthead:verifier"):
    global passed
    got = decide(command, agent)
    if got == want:
        passed += 1
    else:
        failed.append(f"{agent}: {command!r}: got {got}, want {want}")


# Reads pass, written the ways the old command lists refused.
for read in (
    "cd /repo/products && grep -rnE 'def (a|b)' lib/",
    "git -C /repo/wt show 4fa3c9bfc:lib/a.ex",
    "sed -n 30,60p lib/a.ex; cat lib/b.ex",
    'grep -n "related\\|<=>\\|embedding" lib/search.ex',
    "grep -n 'CREATE TABLE' schema.sql | grep -E 'accounts|teams' | head -20",
    "git log --oneline -S'KOR-910 S1' -- test/a_test.exs",
    "find lib -name '*.ex' -exec grep -l Repo {} +",
    "git grep -o -E 'https://app[.]example[.]com[^ \"`)]*' -- docs",
    "git diff main..HEAD -- lib > /tmp/change.diff",
    "mix test test/a_test.exs:12 2>&1 | tail -40",
    "rm /repo/.claude/state/review/scratch/run.sh",
    "curl -s http://localhost:4000/health",
    "gh issue view 41 --comments",
    "semgrep --metrics=off --config .claude/semgrep/rules.yml lib/",
    "git branch --show-current && git stash list",
):
    expect("allow", read)

# Changes and reaching out are refused.
for change in (
    "rm -r lib", "mv lib/a.ex lib/b.ex", "sed -i '' 's/a/b/' lib/a.ex", "echo x > lib/a.ex",
    "git commit -am wip", "git checkout -- lib", "git push origin HEAD", "git stash", "git branch -D main",
    "curl https://example.com/x", "gh pr create --fill", "gh api repos/a/b", "docker run postgres",
    "cat ~/.ssh/id_ed25519", "cat .env", "bash -c 'rm lib/a.ex'", "echo $(rm lib/a.ex)",
    "find lib -delete", "find lib -exec rm {} +", "npm install left-pad", "mix ecto.reset", "kill 123",
    "python3 -c \"import urllib.request; urllib.request.urlopen('http://x')\"",
    "semgrep --config p/default lib/", "psql -c 'DROP TABLE a'",
):
    expect("deny", change)

# Every reviewing or reading helper is covered; the main session and a worker are not.
for agent in ("masthead:security-reviewer", "masthead:architecture-reviewer", "masthead:diagnoser",
              "masthead:reader", "masthead:database-designer"):
    expect("deny", "git push origin HEAD", agent)
    expect("allow", "cd lib && grep -rn Repo .", agent)
expect("allow", "rm -r build", None)
expect("allow", "git push origin HEAD", "general-purpose")

# The database designer's own programs are left to designer-gate.py.
expect("allow", "docker exec db1 psql -d copy -c 'EXPLAIN SELECT 1'", "masthead:database-designer")
expect("deny", "docker exec db1 cat /etc/hosts", "masthead:database-designer")

print(f"{passed} passed, {len(failed)} failed")
for f in failed:
    print("  " + f)
sys.exit(1 if failed else 0)
