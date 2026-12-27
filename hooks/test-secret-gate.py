#!/usr/bin/env python3
"""Prove block-secret-reads.py and block-secret-fetches.py refuse a read or fetch of a secret and allow the rest.

    python3 hooks/test-secret-gate.py

The cases live in this file because the gate refuses any Bash command that names
a secret path: feeding it from a file keeps the paths off the command line.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
READS = os.path.join(HERE, "block-secret-reads.py")
FETCHES = os.path.join(HERE, "block-secret-fetches.py")
HOME = os.path.expanduser("~")
# A 1Password reference whose last part is a secret-file name, built from pieces.
OP_REF = "op" + "://v/i/" + "credential"

# (label, hook, tool, tool_input, expected decision)
CASES = [
    ("Read of a shell profile", READS, "Read", {"file_path": HOME + "/.zshenv"}, "deny"),
    ("Read of a .env.local", READS, "Read", {"file_path": "products/.env.local"}, "deny"),
    ("Read of a .pem", READS, "Read", {"file_path": "infra/certs/server.pem"}, "deny"),
    ("Read of secrets.yaml", READS, "Read", {"file_path": "deploy/secrets.yaml"}, "deny"),
    ("Read of a file under ~/.ssh", READS, "Read", {"file_path": HOME + "/.ssh/deploy_key"}, "deny"),
    ("Read of the kube config", READS, "Read", {"file_path": HOME + "/.kube/config"}, "deny"),
    ("Grep into a shell profile", READS, "Grep", {"pattern": "token", "path": HOME + "/.zshenv"}, "deny"),
    ("head of a shell profile", READS, "Bash", {"command": "head -20 ~/.zshenv"}, "deny"),
    ("an ssh path split by quotes", READS, "Bash", {"command": 'cat ~/."ssh"/id_rsa'}, "deny"),
    ("op read of a reference", READS, "Bash", {"command": "op read '" + OP_REF + "'"}, "deny"),
    ("op item get beside op run", READS, "Bash",
     {"command": "KEY=" + OP_REF + " op run -- echo hi && op item get x --reveal"}, "deny"),
    ("a file_path that is not a string", READS, "Read", {"file_path": ["x"]}, "deny"),
    ("Read of a .env.example", READS, "Read", {"file_path": "products/.env.example"}, "allow"),
    ("Read of ~/.ssh/known_hosts", READS, "Read", {"file_path": HOME + "/.ssh/known_hosts"}, "allow"),
    ("Read of the kube cache", READS, "Read", {"file_path": HOME + "/.kube/cache/x"}, "allow"),
    ("Read of a source file named for secrets", READS, "Read", {"file_path": "hooks/test-secret-gate.py"}, "allow"),
    ("an ordinary command", READS, "Bash", {"command": "mix test --only browser"}, "allow"),
    ("the word credential in a commit message", READS, "Bash",
     {"command": "git commit -m 'refuse to read credential files'"}, "allow"),
    ("a jq .key accessor", READS, "Bash", {"command": "jq -r 'to_entries[] | .key' config.json"}, "allow"),
    ("op run with a reference", READS, "Bash", {"command": "KEY='" + OP_REF + "' op run -- bash script.sh"}, "allow"),
    ("a secret fetched", FETCHES, "Bash", {"command": "aws secretsmanager get-secret-value --secret-id app/prod"}, "deny"),
    ("a parameter fetched decrypted", FETCHES, "Bash",
     {"command": "aws ssm get-parameter --name /app/key --with-decryption"}, "deny"),
    ("a presence check chained with a fetch", FETCHES, "Bash",
     {"command": "aws secretsmanager list-secrets && aws secretsmanager get-secret-value --secret-id x"}, "deny"),
    ("a parameter read without decryption", FETCHES, "Bash", {"command": "aws ssm get-parameter --name /app/key"},
     "allow"),
    ("a secret described", FETCHES, "Bash", {"command": "aws secretsmanager describe-secret --secret-id app/prod"},
     "allow"),
    ("op run with a reference, at the fetch gate", FETCHES, "Bash",
     {"command": "KEY='" + OP_REF + "' op run -- bash script.sh"}, "allow"),
]


def decision_for(hook, tool, tool_input):
    ran = subprocess.run([sys.executable, hook], input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
                         capture_output=True, text=True, check=False)
    out = ran.stdout.strip()
    if not out:
        # A hook that died is not a hook that allowed: only a clean exit with nothing printed is "allow".
        return "allow" if ran.returncode == 0 else "crashed: exit {}: {}".format(ran.returncode, ran.stderr.strip()[-160:])
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "unparseable: " + out[:80]


def main():
    failures = 0
    for label, hook, tool, tool_input, expected in CASES:
        actual = decision_for(hook, tool, tool_input)
        if actual != expected:
            failures += 1
            print("FAIL {}: expected {}, got {}".format(label, expected, actual))
    print("{} passed, {} failed".format(len(CASES) - failures, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
