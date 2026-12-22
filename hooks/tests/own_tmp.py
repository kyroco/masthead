"""Import this before making a temp folder: everything the test and what it starts put in the temp
folder goes in one folder of the test's own, deleted when the test ends."""
import atexit
import os
import shutil
import tempfile

tempfile.tempdir = os.environ["TMPDIR"] = tempfile.mkdtemp(prefix="masthead-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, ignore_errors=True)

# Put before a workflow step a test runs: on a Mac a bare mktemp ignores TMPDIR.
MKTEMP = 'mktemp() { command mktemp "$TMPDIR/tmp.XXXXXX"; }\n'
