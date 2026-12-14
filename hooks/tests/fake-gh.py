#!/usr/bin/env python3
"""A stand-in for the gh command, for batch-issues-test.py.

It answers `gh run view <id>` and `gh run list --workflow <name> [--branch <b>]` from the runs kept in the
JSON file FAKE_GH_STATE, and exits 1 on any other call.
"""
import json
import os
import sys


def main(argv):
    with open(os.environ["FAKE_GH_STATE"]) as handle:
        runs = json.load(handle).get("runs", {})
    if argv[:2] == ["run", "view"] and argv[2] in runs:
        print(json.dumps(runs[argv[2]]))
        return 0
    if argv[:2] == ["run", "list"]:
        workflow = argv[argv.index("--workflow") + 1]
        branch = argv[argv.index("--branch") + 1] if "--branch" in argv else None
        print(json.dumps([r for r in runs.values() if r.get("workflow") == workflow
                          and branch in (None, r.get("headBranch"))]))
        return 0
    print("fake gh: unknown call " + " ".join(argv), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
