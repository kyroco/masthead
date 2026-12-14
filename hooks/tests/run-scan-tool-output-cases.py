#!/usr/bin/env python3
"""Check scan-tool-output-for-secrets.py warns on a credential in a Bash result, without repeating it, and stays quiet otherwise.

Fixture values are made up and follow only the shape of a credential. They are
built from pieces, so reading this file does not set off the alarm itself.
"""
import json
import pathlib
import subprocess
import sys

HOOK = pathlib.Path(__file__).resolve().parent.parent / "scan-tool-output-for-secrets.py"

INCIDENT_KEY = "sk_" + "live_" + "AAAABBBBCCCCDDDD"
WARN = [
    ("the incident's secret payload", 'DENIED: {"SECRET_KEY_BASE":"aaa","STRIPE_SECRET_KEY":"' + INCIDENT_KEY + '"}'),
    ("a postgres URL with a password", "postgres://app:" + "hunter2" + "@db.internal:5432/app"),
]
QUIET = [
    ("plain test output", "37 tests, 0 failures"),
    ("a git sha", "commit af79c9ad6b5e696da416974a8b2693b7e1179ec6"),
    ("a postgres URL with no password", "postgres://localhost:5432/app_dev"),
]


def warning(text):
    """What the hook adds after a Bash call whose output is TEXT, sent as Claude Code sends it."""
    payload = json.dumps({"tool_name": "Bash", "tool_response": {"stdout": text, "stderr": ""}})
    return subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True).stdout.strip()


def main():
    failures = []
    for label, text in WARN:
        out = warning(text)
        if not out:
            failures.append("no warning: " + label)
        elif INCIDENT_KEY in out:
            failures.append("the warning repeated the key: " + label)
    failures += ["a warning on: " + label for label, text in QUIET if warning(text)]
    for failure in failures:
        print("FAIL " + failure)
    print("%d passed, %d failed" % (len(WARN) + len(QUIET) - len(failures), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
