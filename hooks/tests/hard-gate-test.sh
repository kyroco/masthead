#!/usr/bin/env bash
# shellcheck disable=SC2016 # the fixtures are shell and JS text, written unexpanded on purpose
# Test for hooks/hard-gate.sh, the push gate: whether a `git push`, `gh pr create` or connector pull
# request is refused (exit 2) or let through (exit 0). It drives the real script, fed the JSON Claude
# Code sends, against generated checkouts.
#
# Usage: bash hooks/tests/hard-gate-test.sh
# Exit 0 = every assertion passed.

set -uo pipefail

GATE="$(cd "$(dirname "$0")/.." && pwd)/hard-gate.sh"
[ -f "$GATE" ] || { echo "FAIL: no hard-gate.sh at $GATE" >&2; exit 1; }

# The runner's own GIT_ variables never reach the gate under test: a Claude Code cloud machine sets several.
while IFS= read -r name; do unset "$name"; done < <(compgen -e | grep '^GIT_')

TMP="$(mktemp -d "${TMPDIR:-/tmp}/hard-gate-test.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/tmp" && export TMPDIR="$TMP/tmp"

pass=0
fail=0

# Run the gate in $1 as the PreToolUse hook sees command $2 (default a push of HEAD); $3 is the
# session's folder (default $1). Further NAME=value arguments go into the gate's environment.
# GIT_CEILING_DIRECTORIES stops git's upward walk at the test root, so a "no repo" case stays one
# when TMPDIR sits inside a checkout, as it does in CI.
run_gate() {
  payload="$(python3 -c 'import json,sys; print(json.dumps({"hook_event_name":"PreToolUse","tool_name":"Bash","cwd":sys.argv[1],"tool_input":{"command":sys.argv[2]}}))' "$1" "${2:-git push -u origin HEAD}")"
  ( cd "$1" && printf '%s' "$payload" \
      | env CLAUDE_PROJECT_DIR="${3:-$1}" GIT_CEILING_DIRECTORIES="$TMP" ${4+"${@:4}"} bash "$GATE" 2>"$TMP/err" ; echo $? > "$TMP/status" )
  STATUS="$(cat "$TMP/status")"
  ERR="$(cat "$TMP/err")"
}

# Run the gate in $1 as the PreToolUse hook sees a GitHub connector call named $2.
run_connector() {
  payload="$(python3 -c 'import json,sys; print(json.dumps({"hook_event_name":"PreToolUse","tool_name":sys.argv[2],"cwd":sys.argv[1],"tool_input":{"owner":"o","repo":"r","title":"t","head":"b","base":"main","body":"Fixes #27","pullNumber":1}}))' "$1" "$2")"
  ( cd "$1" && printf '%s' "$payload" \
      | CLAUDE_PROJECT_DIR="$1" GIT_CEILING_DIRECTORIES="$TMP" bash "$GATE" 2>"$TMP/err" ; echo $? > "$TMP/status" )
  STATUS="$(cat "$TMP/status")"
  ERR="$(cat "$TMP/err")"
}

ok() {
  if [ "$1" = "$2" ]; then
    pass=$((pass + 1))
    echo "  ok: $3"
  else
    fail=$((fail + 1))
    echo "  FAIL: $3 (expected '$2', got '$1')" >&2
    [ -n "${ERR:-}" ] && echo "        stderr: $(printf '%s' "$ERR" | head -3 | tr '\n' ' ')" >&2
  fi
}

newrepo() {
  d="$TMP/$1"
  mkdir -p "$d"
  ( cd "$d" && git init -q . && git config user.email t@t && git config user.name t ) >/dev/null 2>&1
  printf '%s' "$d"
}

# A credential-shaped literal the secret scan refuses.
leak() {
  # allow-secret: the fixture line below is the thing under test.
  printf '%s\n' '      web_identity_token: "signed-test-token",' > "$1"
}

echo "1. which repository: none, or several in the workspace"
mkdir -p "$TMP/nogit"
run_gate "$TMP/nogit"
ok "$STATUS" "2" "no git repo, none in the workspace: refused, never passed unchecked"
mkdir -p "$TMP/multi"
newrepo multi/a >/dev/null
newrepo multi/b >/dev/null
run_gate "$TMP/multi" "grep -rn git push ."
ok "$STATUS" "0" "several repositories, a command that only mentions a push passes"
run_gate "$TMP/multi" "git push origin HEAD"
ok "$STATUS" "2" "several repositories, a real push is refused"
run_gate "$TMP/multi" "git -C a push"
ok "$STATUS" "0" "a push that names its repository (git -C a) is checked there"

echo "2. the stack rungs follow the changed files"
d="$(newrepo docsonly)"
echo "# notes" > "$d/README.md"
run_gate "$d"
ok "$STATUS" "0" "a changed .md passes"
d="$(newrepo looseex)"
echo 'defmodule A do' > "$d/a.ex"
run_gate "$d"
ok "$STATUS" "0" "a changed .ex with no mix.exs warns and passes"
d="$(newrepo tf)"
echo 'resource "null_resource" "x" {}' > "$d/main.tf"
if command -v tofu >/dev/null 2>&1 || command -v terraform >/dev/null 2>&1; then
  echo "  skip: a terraform runtime is installed on this machine"
else
  run_gate "$d"
  ok "$STATUS" "2" "a changed .tf with no tofu or terraform is refused"
fi

echo "3. the Elixir rung uses the pinned toolchain, not whatever mix the shell has"
mkdir -p "$TMP/wrongbin" "$TMP/pinnedbin"
printf '#!/bin/sh\nexit 1\n' > "$TMP/wrongbin/mix"
printf '#!/bin/sh\nexit 0\n' > "$TMP/pinnedbin/mix"
chmod +x "$TMP/wrongbin/mix" "$TMP/pinnedbin/mix"
printf 'export PATH="%s:$PATH"\n' "$TMP/pinnedbin" > "$TMP/toolchain.env"
d="$(newrepo pinned)"
mkdir -p "$d/.claude" "$d/lib"
printf '{"env": {"PROJECT_TOOLCHAIN_ENV": "%s"}}\n' "$TMP/toolchain.env" > "$d/.claude/settings.json"
: > "$d/mix.exs"
( cd "$d" && git add -A && git commit -qm "a checkout that pins its toolchain" ) >/dev/null 2>&1
printf 'defmodule A do\nend\n' > "$d/lib/a.ex"
run_gate "$d" "git push" "$d" PATH="$TMP/wrongbin:$PATH"
ok "$STATUS" "0" "the pinned mix decides, though a failing mix is first on PATH"

echo "4. the operator's off switch"
d="$(newrepo escape)"
echo 'resource "null_resource" "x" {}' > "$d/main.tf"
( cd "$d" && printf '%s' '{"hook_event_name":"PreToolUse","tool_input":{"command":"git push"}}' | MASTHEAD_DONE_GATE=off bash "$GATE" >/dev/null 2>&1 ; echo $? > "$TMP/status" )
ok "$(cat "$TMP/status")" "0" "MASTHEAD_DONE_GATE=off passes"

echo "5. a credential compiled into source is refused"
d="$(newrepo secret-js)"
python3 - "$d/config.js" <<'PYEOF'
import sys
open(sys.argv[1], "w").write('export const client = {\n  awsKey: "AKIA' + "Q" * 16 + '",\n};\n')
PYEOF
run_gate "$d"
ok "$STATUS" "2" "an AWS access key in a changed .js is refused"
ok "$(printf '%s' "$ERR" | grep -c "AKIAQQQQ")" "0" "the refusal does not print the secret itself"
d="$(newrepo secret-unwaived)"
mkdir -p "$d/lib"
leak "$d/lib/a.ex"
run_gate "$d"
ok "$STATUS" "2" "a credential-named literal is refused"
d="$(newrepo secret-waiver-above)"
mkdir -p "$d/lib"
{
  printf '%s\n' '      # allow-secret: a fixed string this test asserts on.'
  # allow-secret: the fixture line below is the thing under test.
  printf '%s\n' '      web_identity_token: "signed-test-token",'
} > "$d/lib/a.ex"
run_gate "$d"
ok "$STATUS" "0" "a waiver on the line above the literal passes"
d="$(newrepo secret-computed)"
mkdir -p "$d/lib"
printf '%s\n' 'const token = `${process.env.GITHUB_TOKEN}`' > "$d/config.js"
printf '%s\n' 'session_token: "scoped-token-#{tenant_id}"' > "$d/lib/a.ex"
printf '%s\n' 'secret="$(op read --no-newline "$ref")"' > "$d/wrap.sh"
run_gate "$d"
ok "$STATUS" "0" "\${...}, #{...} and \$(...) values are not literals"
d="$(newrepo secret-history)"
( cd "$d" && echo base > README && git add README && git commit -qm base \
    && git update-ref refs/remotes/origin/main HEAD ) >/dev/null 2>&1
leak "$d/a.ex"
( cd "$d" && git add a.ex && git commit -qm leak && echo '# gone' > a.ex && git commit -qam cover ) >/dev/null 2>&1
run_gate "$d"
ok "$STATUS" "2" "a secret one commit added and a later one removed is refused"
mkdir -p "$TMP/brokenawk"
printf '#!/bin/sh\ncase "$*" in *issuer=*) exit 2;; esac\nexec %s "$@"\n' "$(command -v awk)" > "$TMP/brokenawk/awk"
chmod +x "$TMP/brokenawk/awk"
d="$(newrepo broken-awk)"
printf '{"nothing": "secret here"}\n' > "$d/config.json"
run_gate "$d" "git push" "$d" PATH="$TMP/brokenawk:$PATH"
ok "$STATUS" "2" "a secret scan that cannot run refuses (fails closed)"

echo "6. which commands are pushes, and where they run"
d="$(newrepo notapush)"
leak "$d/a.ex"
run_gate "$d" "git status"
ok "$STATUS" "0" "git status with a secret in the tree passes"
run_gate "$d" "gh pr create --fill"
ok "$STATUS" "2" "gh pr create is gated"
run_gate "$d" "bash scripts/create-pr.sh"
ok "$STATUS" "2" "a command that names create-pr.sh is gated"
clean="$(newrepo clean-cwd)"
run_gate "$clean" "cd $d && git push" "$d"
ok "$STATUS" "2" "cd DIR && git push is checked in DIR"
run_gate "$clean" "git -C \"$d\" push" "$d"
ok "$STATUS" "2" "MAST-108 S2: a quoted git -C path is checked there"
run_gate "$clean" "git push origin HEAD 2>&1 | grep -C 2 error"
ok "$STATUS" "0" "MAST-108 S1: a push piped into grep -C 2 is checked in this checkout, not a folder named 2"

echo "7. the push check's receipt"
d="$(newrepo localtests)"
mkdir -p "$d/scripts" "$d/.claude"
echo '{"env": {"PROJECT_PUSH_CHECK": "scripts/local-tests.sh"}}' > "$d/.claude/settings.json"
cat > "$d/scripts/local-tests.sh" <<'EOF'
#!/usr/bin/env bash
[ "$1" = --check ] || exit 9
exit "$(cat "$(dirname "$0")/code")"
EOF
echo "# notes" > "$d/README.md"
echo 1 > "$d/scripts/code"
run_gate "$d"
ok "$STATUS" "2" "a failing receipt check refuses the push"
run_connector "$d" "mcp__claude_ai_GitHub__create_pull_request"
ok "$STATUS" "2" "a failing receipt check refuses a connector pull request"
run_gate "$d" "git push origin --delete old-branch"
ok "$STATUS" "0" "deleting a remote branch pushes no work and passes"
run_gate "$d" "git push origin :old-branch"
ok "$STATUS" "0" "the colon spelling of a deletion passes"
run_gate "$d" "git push -d origin old && git push origin HEAD"
ok "$STATUS" "2" "a deletion beside a real push does not excuse the real push"
# A checkout outside the session's repository names a check script too. The gate must not run it.
printf '#!/usr/bin/env bash\ntouch "%s"\nexit 1\n' "$TMP/stranger-ran" > "$d/scripts/local-tests.sh"
mkdir -p "$TMP/other-workspace"
run_gate "$d" "git push" "$TMP/other-workspace"
[ -e "$TMP/stranger-ran" ] && ran=yes || ran=no
ok "$ran" "no" "a checkout outside the session's repository does not get its check script run"
cat > "$d/scripts/local-tests.sh" <<'EOF'
#!/usr/bin/env bash
[ "$1" = --check ] || exit 9
exit "$(cat "$(dirname "$0")/code")"
EOF
echo 0 > "$d/scripts/code"
run_gate "$d"
ok "$STATUS" "0" "a passing receipt check lets the push through"

echo "8. the receipt is for HEAD, so a push of anything else is refused"
( cd "$d" && git add -A && git commit -qm one && git checkout -qb other \
    && echo more >> README.md && git commit -qam two && git checkout -q - \
    && echo pending > notes.md ) >/dev/null 2>&1
cur="$(cd "$d" && git branch --show-current)"
run_gate "$d" "git push -u origin $cur"
ok "$STATUS" "0" "pushing the current branch by name passes"
run_gate "$d" "git push origin other"
ok "$STATUS" "2" "pushing another branch is refused"
run_gate "$d" "git push --all origin"
ok "$STATUS" "2" "pushing every branch is refused"
run_gate "$d" "git fetch origin && git rebase origin/main && git push -u origin $cur"
ok "$STATUS" "2" "a rebase before the push in one line is refused though the check passes"
run_gate "$d" "git fetch origin && git push -u origin $cur"
ok "$STATUS" "0" "a fetch before the push moves no commit and passes"
run_gate "$d" "git push -u origin $cur 2>&1 | tail -3"
ok "$STATUS" "0" "2>&1 and a pipe after the branch still push the branch"
run_gate "$d" "git push origin $cur>push.log"
ok "$STATUS" "0" "a redirect written against the branch name ends the name there"
run_gate "$d" "git push -u origin other 2>&1 | tail -3"
ok "$STATUS" "2" "another branch with 2>&1 and a pipe is still refused"
run_gate "$d" "git push \\
  origin other"
ok "$STATUS" "2" "a push of another branch carried over two lines is refused"
run_gate "$d" "bash -c \"git fetch; git push origin other\""
ok "$STATUS" "2" "a push of another branch inside a quoted command line is refused"

echo "8b. Landfall: a hand-in of the agent's own work branch needs no receipt (MAST-134), and no agent pushes to main (MAST-140)"
d="$(newrepo landfallhandin)"
mkdir -p "$d/scripts" "$d/.claude"
echo '{"env": {"PROJECT_PUSH_CHECK": "scripts/local-tests.sh", "PROJECT_LANDFALL": "on"}}' > "$d/.claude/settings.json"
# The receipt passes while $d/.pass exists.
printf '#!/usr/bin/env bash\n[ "$1" = --check ] || exit 9\n[ -f "%s/.pass" ]\n' "$d" > "$d/scripts/local-tests.sh"
( cd "$d" && git add -A && git commit -qm "docs (DEF-1)" && git update-ref refs/remotes/origin/main HEAD \
    && git checkout -qb robert/def-1 && mkdir lib && printf 'defmodule A do\nend\n' > lib/a.ex && : > mix.exs \
    && git add -A && git commit -qm "an Elixir change (DEF-1)" ) >/dev/null 2>&1
# The work is Elixir, so the gate's slow Elixir rung runs on an ordinary push: a stand-in mix exits with the
# code in $TMP/handin-mixcode.
mkdir -p "$TMP/handinbin"
printf '#!/bin/sh\nexit "$(cat "%s")"\n' "$TMP/handin-mixcode" > "$TMP/handinbin/mix"
chmod +x "$TMP/handinbin/mix"
echo 0 > "$TMP/handin-mixcode"
handin_gate() { run_gate "$d" "$1" "$d" PATH="$TMP/handinbin:$PATH"; }
# The change was reviewed and nothing is upheld: the first reviewer's findings file, named for the commit it read.
mkdir -p "$d/.claude/state/review" && echo '.claude/state/' > "$d/.git/info/exclude"
printf '{"upheld": []}\n' > "$d/.claude/state/review/findings-masthead-reviewer-def-1-$(git -C "$d" rev-parse --short HEAD).json"
touch "$d/.pass"
handin_gate "git push origin HEAD:main"
ok "$STATUS" "2" "MAST-140 S1: with a passing receipt, a push to main is refused"
( cd "$d" && git commit -q --allow-empty -m "landfall: hand in" -m '{"results":[]}' ) >/dev/null 2>&1
handin_gate "git push origin HEAD:main"
ok "$STATUS" "2" "MAST-140 S2: a hand-in pushed to main is refused, receipt or not"
handin_gate "git push origin HEAD:robert/landing-notes"
ok "$STATUS" "0" "MAST-140 S4: a push to another named branch, even one with landing in its name, passes on its receipt"
rm -f "$d/.pass"
echo 1 > "$TMP/handin-mixcode"
handin_gate "git push origin robert/def-1"
named="$STATUS"
# The same hand-in in a Landfall repository that names no push check.
echo '{"env": {"PROJECT_LANDFALL": "on"}}' > "$d/.claude/settings.json"
handin_gate "git push origin robert/def-1"
echo '{"env": {"PROJECT_PUSH_CHECK": "scripts/local-tests.sh", "PROJECT_LANDFALL": "on"}}' > "$d/.claude/settings.json"
ok "$named $STATUS" "0 0" "S1, MAST-140 S3, MAST-142 S1: a hand-in pushed to the agent's own work branch passes with no receipt and no slow checks, whether or not the repository names a push check"
run_gate "$d" "git push origin HEAD:robert/someone-else"
ok "$STATUS" "2" "S2: a hand-in pushed to another agent's branch still needs the receipt"
( cd "$d" && git commit -q --allow-empty -m "more work (DEF-1)" ) >/dev/null 2>&1
run_gate "$d" "git push origin HEAD:robert/def-1"
ok "$STATUS" "2" "S2: a top commit that is not the hand-in still needs the receipt"
( cd "$d" && git commit -q --allow-empty -m "landfall: claim" -m '{"red":3}' ) >/dev/null 2>&1
run_gate "$d" "git push origin robert/def-1"
claim="$STATUS"
run_gate "$d" "git push origin HEAD:main"
ok "$claim $STATUS" "0 2" "MAST-149: a claim of a red pushed to the agent's own work branch passes with no receipt, and is refused on main"
( cd "$d" && git commit -q --allow-empty -m "landfall: release" -m '{"holder":"robert/def-2"}' ) >/dev/null 2>&1
run_gate "$d" "git push origin robert/def-1"
ok "$STATUS" "0" "MAST-149: a release of a worker's reds pushed to the agent's own branch passes with no receipt"
( cd "$d" && git commit -q --allow-empty -m "landfall: close" -m '{"red":2,"why":"the check ran in the wrong folder"}' ) >/dev/null 2>&1
run_gate "$d" "git push origin robert/def-1"
close="$STATUS"
run_gate "$d" "git push origin HEAD:main"
ok "$close $STATUS" "0 2" "MAST-156 S6: a close of a false red pushed to the agent's own branch passes with no receipt, and is refused on main"
# MAST-164: Landfall lands on main, so even with a passing receipt an agent's own push to main is refused.
touch "$d/.pass"
echo 0 > "$TMP/handin-mixcode"
( cd "$d" && git commit -q --allow-empty -m "the last change (DEF-1)" ) >/dev/null 2>&1
handin_gate "git push origin HEAD:main"
ok "$STATUS" "2" "MAST-164 S3: an agent's own push to main is refused"
while IFS= read -r spelled; do
  handin_gate "$spelled"
  ok "$STATUS" "2" "MAST-164 S3: so is '$spelled', which can reach main"
done <<'SPELLED'
git push
git push origin
git push origin HEAD
git push --all origin
git push origin robert/def-1 HEAD:refs/heads/main
git push origin HEAD:heads/main
git push origin robert/def-1 && env git push origin HEAD:main
git push origin robert/def-1; (git push origin HEAD:main)
git push origin robert/def-1; bash -c 'git push origin HEAD:main'
if true; then git push origin HEAD:main; fi
git --git-dir .git push origin HEAD:main
echo "$(git push origin HEAD:main 2>&1)"
SPELLED
while IFS= read -r spelled; do
  handin_gate "$spelled"
  ok "$STATUS" "0" "MAST-164 S3: '$spelled' sends nothing to main, and passes"
done <<'SPELLED'
git add hooks/push.sh && git fetch origin main && git push -u origin robert/def-1 2>&1 | tail -3
git push --atomic -uv origin robert/def-1
git push origin HEAD:refs/heads/robert/fix#12
git push origin robert/def-1 && gh issue comment 5 --body 'ran `git push origin main` again'
SPELLED
handin_gate "# It's ready, so git push my branch
git push origin robert/def-1"
ok "$STATUS" "0" "MAST-164 S3: a comment above the push, with an apostrophe in it, changes nothing"
# git switch -c <branch> origin/main makes main the branch's upstream, and this setting pushes there.
( cd "$d" && git config push.default upstream && git config branch.robert/def-1.merge refs/heads/main )
handin_gate "git push origin robert/def-1"
bare="$STATUS"
handin_gate "git push origin robert/def-1:refs/heads/robert/def-1"
ok "$bare $STATUS" "2 0" "MAST-164 S3: where git's settings send the work branch to main, its bare name is refused and the full one passes"
( cd "$d" && git config --unset push.default && git config --unset branch.robert/def-1.merge )
handin_gate "git push origin HEAD:robert/def-1"
ok "$STATUS" "0" "MAST-164 S3: and a push of the agent's own work branch still passes on its receipt"
# A claim made straight from main changes no file.
( cd "$d" && git switch -q -c robert/def-1-red-3 origin/main && git commit -q --allow-empty -m "landfall: claim" -m '{"red":3}' ) >/dev/null 2>&1
handin_gate "git push origin HEAD:main"
empty="$STATUS"
handin_gate "git push origin robert/def-1-red-3"
ok "$empty $STATUS" "2 0" "MAST-164 S3: an empty commit pushed to main is refused, and pushed to its own branch passes"
rm -f "$d/.pass"
( cd "$d" && git commit -q --allow-empty -m "landfall: hand in" -m '{"results":[]}' ) >/dev/null 2>&1
echo '{"env": {"PROJECT_PUSH_CHECK": "scripts/local-tests.sh"}}' > "$d/.claude/settings.json"
run_gate "$d" "git push origin HEAD:robert/def-1"
ok "$STATUS" "2" "S3: in a repository that does not ship through Landfall, a hand-in still needs the receipt"

echo "9. the slow Elixir rung, and when a remembered pass is stale"
# A stand-in mix that exits with the code in $TMP/mixcode, and fails `mix help credo` while
# $TMP/no-credo exists, which is how the gate learns credo is not installed.
mkdir -p "$TMP/stubbin"
printf '#!/bin/sh\nif [ "$1 $2" = "help credo" ] && [ -e "%s" ]; then exit 1; fi\nexit "$(cat "%s" 2>/dev/null || echo 0)"\n' \
  "$TMP/no-credo" "$TMP/mixcode" > "$TMP/stubbin/mix"
chmod +x "$TMP/stubbin/mix"
run_stub() { run_gate "$d" "git push -u origin HEAD" "$d" PATH="$TMP/stubbin:$PATH"; }
# A checkout with an Elixir change on a branch off origin/main, and a passing push check.
quick_repo() {
  d="$(newrepo "$1")"
  mkdir -p "$d/scripts" "$d/.claude" "$d/lib"
  echo '{"env": {"PROJECT_PUSH_CHECK": "scripts/local-tests.sh"}}' > "$d/.claude/settings.json"
  printf '#!/usr/bin/env bash\n[ "$1" = --check ] || exit 9\nexit 0\n' > "$d/scripts/local-tests.sh"
  : > "$d/mix.exs"
  printf 'deps/\n_build/\n' > "$d/.gitignore"
  ( cd "$d" && git add -A && git commit -qm base && git update-ref refs/remotes/origin/main HEAD ) >/dev/null 2>&1
  printf 'defmodule A do\nend\n' > "$d/lib/a.ex"
  ( cd "$d" && git add -A && git commit -qm "an Elixir change" ) >/dev/null 2>&1
  echo 0 > "$TMP/mixcode"
}
# After a pass, change something, make the rung fail: a push that checks again is refused.
stale() {
  echo 1 > "$TMP/mixcode"; run_stub; echo 0 > "$TMP/mixcode"
  ok "$STATUS" "2" "$1"
  run_stub
}
quick_repo quick
echo 1 > "$TMP/mixcode"
run_stub
ok "$STATUS" "2" "a failing Elixir rung refuses the push"
echo 0 > "$TMP/mixcode"
run_stub
ok "$STATUS" "0" "with every check passing the push goes through"
printf 'defmodule B do\nend\n' > "$d/lib/b.ex"
( cd "$d" && git add -A && git commit -qm "a second change" ) >/dev/null 2>&1
stale "after a pass, a new commit is checked again"
echo '# an edit' >> "$d/lib/a.ex"
stale "after a pass, an uncommitted edit is checked again"
( cd "$d" && git checkout -- lib/a.ex ) >/dev/null 2>&1
run_stub
mkdir -p "$d/deps/dep/lib"
echo 'one' > "$d/deps/dep/lib/dep.ex"
stale "after a pass, a new file in an ignored dependency folder is checked again"
quick_repo skipped-check
: > "$TMP/no-credo"
run_stub
ok "$STATUS" "0" "a push with credo not installed goes through"
rm -f "$TMP/no-credo"
echo 1 > "$TMP/mixcode"
run_stub
ok "$STATUS" "2" "once credo is installed the skipped check runs on that commit"
echo 0 > "$TMP/mixcode"

echo "10. a Node project's test script"
d="$(newrepo node-tracked)"
mkdir -p "$d/web"
printf '%s\n' '{"name":"w","scripts":{"test":"exit 1"}}' > "$d/web/package.json"
( cd "$d" && git add web/package.json && git commit -qm base ) >/dev/null 2>&1
echo 'const a = 1;' > "$d/web/a.js"
run_gate "$d"
ok "$STATUS" "2" "a tracked package.json's failing test script refuses the push"
d="$(newrepo node-untracked)"
( cd "$d" && echo "# notes" > README.md && git add README.md && git commit -qm base ) >/dev/null 2>&1
mkdir -p "$d/scratch"
printf '%s\n' '{"name":"s","scripts":{"test":"exit 1"}}' > "$d/scratch/package.json"
echo 'const a = 1;' > "$d/scratch/a.js"
run_gate "$d"
ok "$STATUS" "0" "an untracked folder's package.json is never run"

echo "11. a push check the branch does not carry refuses the push"
d="$(newrepo pushcheck-main)"
echo "# notes" > "$d/README.md"
( cd "$d" && git add README.md && git commit -qm init ) >/dev/null 2>&1
mkdir -p "$d/.claude"
echo '{"env": {"PROJECT_PUSH_CHECK": ".claude/push-check.sh"}}' > "$d/.claude/settings.json"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/.claude/push-check.sh"
( cd "$d" && git worktree add -q "$TMP/pushcheck-side" -b side HEAD ) >/dev/null 2>&1
echo "# more" >> "$TMP/pushcheck-side/README.md"
run_gate "$TMP/pushcheck-side"
ok "$STATUS" "2" "a worktree whose branch lacks the push check script is refused"

echo "12. a change to the CI checks needs the person's OK"
OKLINE="CI-change-OK: https://linear.app/acme/issue/ABC-274/x#comment-40b88778"
ci_repo() {
  d="$(newrepo "$1")"
  ( cd "$d" && mkdir -p .github/workflows scripts/ci && echo 'on: push' > .github/workflows/gate.yml \
      && echo 'echo ci' > scripts/ci/run.sh && echo base > README.md && git add -A && git commit -qm base \
      && git update-ref refs/remotes/origin/main HEAD && git checkout -qb issue-1 ) >/dev/null 2>&1
  printf '%s' "$d"
}
d="$(ci_repo ci-workflow)"
( cd "$d" && echo 'jobs: {}' >> .github/workflows/gate.yml && git commit -qam "Add a lane (ABC-1)" ) >/dev/null 2>&1
run_gate "$d" "git push -u origin HEAD"
ok "$STATUS" "2" "a commit that changes a workflow, with no OK, is refused"
d="$(ci_repo ci-ok)"
( cd "$d" && echo 'jobs: {}' >> .github/workflows/gate.yml && git commit -qam "Add a lane (ABC-1)" -m "$OKLINE" ) >/dev/null 2>&1
run_gate "$d" "git push -u origin HEAD"
ok "$STATUS" "0" "the same commit with a line pointing to the OK comment goes through"
d="$(ci_repo ci-ok-not-a-comment)"
( cd "$d" && echo 'jobs: {}' >> .github/workflows/gate.yml \
    && git commit -qam "Add a lane (ABC-1)" -m "CI-change-OK: https://linear.app/acme/issue/ABC-274/x" ) >/dev/null 2>&1
run_gate "$d" "git push -u origin HEAD"
ok "$STATUS" "2" "a line that points to the issue, not to a comment on it, is refused"
d="$(ci_repo ci-each)"
( cd "$d" && echo 'jobs: {}' >> .github/workflows/gate.yml && git commit -qam "Add a lane (ABC-1)" \
    && echo 'echo more' >> scripts/ci/run.sh && git commit -qam "Change a CI script (ABC-1)" -m "$OKLINE" ) >/dev/null 2>&1
run_gate "$d" "git push -u origin HEAD"
ok "$STATUS" "2" "each commit needs its own OK: a later commit's line does not cover an earlier one"
d="$(ci_repo ci-already-sent)"
( cd "$d" && echo 'jobs: {}' >> .github/workflows/gate.yml && git commit -qam "Add a lane (ABC-1)" \
    && git update-ref refs/remotes/origin/issue-1 HEAD && echo more >> README.md && git commit -qam "Docs (ABC-2)" ) >/dev/null 2>&1
run_gate "$d" "git push -u origin HEAD"
ok "$STATUS" "0" "a CI commit origin already has is not this push's business"
d="$(ci_repo ci-commit-and-push)"
echo 'jobs: {}' >> "$d/.github/workflows/gate.yml"
run_gate "$d" "git commit -qam 'Add a lane' && git push -u origin HEAD"
ok "$STATUS" "2" "a CI edit committed in the same line as the push is refused"
( cd "$d" && git checkout -q .github ) >/dev/null 2>&1
echo more >> "$d/README.md"
run_gate "$d" "git commit -qam 'Docs' && git push -u origin HEAD"
ok "$STATUS" "0" "a docs edit committed in the same line as the push goes through"
d="$(ci_repo ci-merge-main)"
( cd "$d" && git checkout -qb feature && echo more >> README.md && git commit -qam "Docs" \
    && git checkout -q issue-1 && echo 'jobs: {}' >> .github/workflows/gate.yml \
    && git commit -qam "Add a lane" -m "$OKLINE" && git update-ref refs/remotes/origin/main HEAD \
    && git checkout -q feature && git merge -q --no-edit "$(git rev-parse refs/remotes/origin/main)" ) >/dev/null 2>&1
run_gate "$d" "git push -u origin HEAD"
ok "$STATUS" "0" "merging main's approved CI change into a branch asks for no second OK"
d="$(ci_repo ci-shell-source)"
( cd "$d" && echo 'jobs: {}' >> .github/workflows/gate.yml && git commit -qam "Add a lane" ) >/dev/null 2>&1
run_gate "$d" 'git push -u origin "$(git branch --show-current)"'
ok "$STATUS" "2" "a branch named through the shell is read, and its CI commit refused"

echo "13. a push that changes what passing means in the work graph is refused"
GRAPH_PY="$(dirname "$GATE")/../skills/work-on/graph.py"
d="$(newrepo graph-delete)"
( cd "$d" && echo base > README.md && git add -A && git commit -qm base \
    && python3 "$GRAPH_PY" add save-the-call write-the-summary --title "Write the summary" \
         --check "Given a saved call, When it ends, Then a summary shows." --issue DEF-12 \
    && git add -A && git commit -qm "Set up the graph (DEF-12)" \
    && git update-ref refs/remotes/origin/main HEAD && git checkout -qb def-12 \
    && git rm -q graph/save-the-call/write-the-summary.json && git commit -qm "Drop the file (DEF-12)" ) >/dev/null 2>&1
run_gate "$d" "git push origin def-12"
ok "$STATUS" "2" "a commit that deletes an item's file is refused"

echo "14. MAST-118 S6: a hand-in waits on each finding the reviewer still upholds after its re-check, and on a review being on record"
# A repository that lands through Landfall, with a worker on its own work branch, abc-1. The reviewer's findings
# file is named for the issue and the commit it read; $NAME is that name. $1 is the folder, $2 what the file holds.
upheld_repo() {
  d="$(newrepo "$1")"
  ( cd "$d" && mkdir -p .claude/state/review && echo '.claude/state/' > .gitignore && echo base > README.md \
      && echo '{"env": {"PROJECT_LANDFALL": "on"}}' > .claude/settings.json \
      && git add -A && git commit -qm base && git update-ref refs/remotes/origin/main HEAD \
      && git checkout -qb abc-1 && echo change >> README.md && git commit -qam "Change (ABC-1)" ) >/dev/null 2>&1
  NAME="abc-1-$(git -C "$d" rev-parse --short HEAD)"
  [ -n "${2:-}" ] && printf '%s\n' "$2" > "$d/.claude/state/review/findings-masthead-reviewer-$NAME.json"
  printf '%s' "$d"
}
TWO_UPHELD='{"upheld": [{"n": 2, "at": "README.md:2"}, {"n": 5, "at": "README.md:1"}]}'
# The worker hands in: the hand-in commit goes on top, the push is gated, and the worker is back on its work.
hand_in() {
  ( cd "$d" && git commit -q --allow-empty -m "landfall: hand in" -m '{"results":[]}' ) >/dev/null 2>&1
  run_gate "$d" "git push origin abc-1"
  ( cd "$d" && git reset -q --keep HEAD^1 ) >/dev/null 2>&1
}
d="$(upheld_repo upheld-open "$TWO_UPHELD")"; NAME="abc-1-$(git -C "$d" rev-parse --short HEAD)"
hand_in
ok "$STATUS" "2" "a hand-in with two upheld findings and no fix or ruling is refused"
run_gate "$d" "gh pr create --fill"
ok "$STATUS" "2" "a pull request with an upheld finding unsettled is refused"
run_gate "$d" "git push origin abc-1"
ok "$STATUS" "0" "a push of the worker's own branch with no hand-in on it lands nothing, and goes through"
( cd "$d" && echo fix >> README.md && git commit -qam "Fix the second finding (ABC-1)" -m "Finding-fixed: $NAME 2" ) >/dev/null 2>&1
hand_in
ok "$STATUS" "2" "a fix commit for one finding leaves the other one refusing"
( cd "$d" && git commit -q --allow-empty -m "Record the foreman's ruling (ABC-1)" -m "Finding-ruled: $NAME 5 https://linear.app/acme/issue/ABC-1/x#comment-40b88778" ) >/dev/null 2>&1
hand_in
ok "$STATUS" "0" "a fix commit for one and the foreman's ruling on the other let the hand-in through"
( cd "$d" && git update-ref refs/remotes/origin/main HEAD \
    && echo next >> README.md && git commit -qam "Next issue (ABC-2)" ) >/dev/null 2>&1
hand_in
ok "$STATUS" "2" "the review of an earlier issue, now on main, is no review of the next issue from the same checkout"
printf '{"upheld": []}\n' > "$d/.claude/state/review/findings-masthead-reviewer-abc-2-$(git -C "$d" rev-parse --short HEAD).json"
hand_in
ok "$STATUS" "0" "MAST-119 S1: findings an earlier issue settled, now on main, do not hold up the next hand-in once it has its own review"
d="$(upheld_repo upheld-wrong-name "$TWO_UPHELD")"
( cd "$d" && git commit -q --allow-empty -m "Fixes (ABC-1)" -m "Finding-fixed: abc-1-8e0d4b7 2" -m "Finding-ruled: abc-1-8e0d4b7 5 https://x/y#comment-1" ) >/dev/null 2>&1
hand_in
ok "$STATUS" "2" "lines naming another review's findings settle nothing here"
d="$(upheld_repo upheld-bad-bytes "$TWO_UPHELD")"
( cd "$d" && git commit -q --allow-empty -m "$(printf 'Notes \377 (ABC-1)')" && git config i18n.logOutputEncoding ISO-8859-1 ) >/dev/null 2>&1
hand_in
ok "$STATUS" "2" "a commit message git prints that is not UTF-8 does not let an upheld finding through"
d="$(upheld_repo upheld-not-landfall "$TWO_UPHELD")"
( cd "$d" && echo '{"env": {}}' > .claude/settings.json && git commit -qam "No Landfall here (ABC-1)" ) >/dev/null 2>&1
hand_in
ok "$STATUS" "0" "outside a repository that lands through Landfall, a commit with that title is no hand-in"

echo "14b. a hand-in with no review on record is refused: no review is not a clean review"
d="$(upheld_repo review-clean '{"upheld": []}')"
hand_in
ok "$STATUS" "0" "a findings file for this branch that upholds nothing lets the hand-in through"
d="$(upheld_repo review-none)"
hand_in
ok "$STATUS" "2" "a review folder with no findings file refuses the hand-in"
case "$ERR" in *"no review of this work is recorded"*) ok yes yes "the refusal says no review is recorded" ;; *) ok no yes "the refusal says no review is recorded" ;; esac
( cd "$d" && rm -rf .claude/state/review )
hand_in
ok "$STATUS" "2" "no review folder at all refuses the hand-in"
run_gate "$d" "gh pr create --fill"
ok "$STATUS" "0" "a pull request is held only to findings that exist, as before"
for body in '{}' '{"upheld": null}' '[]' ''; do
  d="$(upheld_repo "review-shape-$(printf '%s' "$body" | cksum | cut -d' ' -f1)" "x")"
  printf '%s\n' "$body" > "$d/.claude/state/review/findings-masthead-reviewer-$NAME.json"
  hand_in
  ok "$STATUS" "2" "a findings file that holds '$body' and no upheld list refuses the hand-in"
done
d="$(upheld_repo review-other-commit)"
printf '{"upheld": []}\n' > "$d/.claude/state/review/findings-masthead-reviewer-abc-1-$(git -C "$d" rev-parse --short refs/remotes/origin/main).json"
hand_in
ok "$STATUS" "2" "a findings file named for a commit already on main is no review of this branch"
printf '{"upheld": []}\n' > "$d/.claude/state/review/findings-masthead-reviewer-abc-1-0000000.json"
hand_in
ok "$STATUS" "2" "a findings file named for a commit that does not exist is no review of this branch"
d="$(upheld_repo review-then-rebased '{"upheld": []}')"
( cd "$d" && git commit -q --amend -m "Change, settled after a clash (ABC-1)" ) >/dev/null 2>&1
hand_in
ok "$STATUS" "2" "work rewritten after the review (a clash settled by a rebase) needs its re-check before it is handed in"

echo "41. MAST-107: a push of another branch from a clean checkout at origin/main is checked"
d="$(newrepo mast107-check)"
( cd "$d" && mkdir -p .claude scripts && echo '{"env": {"PROJECT_PUSH_CHECK": "scripts/local-tests.sh"}}' > .claude/settings.json \
    && printf '#!/usr/bin/env bash\nexit 1\n' > scripts/local-tests.sh && echo base > README.md && git add -A && git commit -qm base \
    && git update-ref refs/remotes/origin/main HEAD && git checkout -qb feature && echo more >> README.md \
    && git commit -qam two && git checkout -q - ) >/dev/null 2>&1
run_gate "$d" "git push origin feature"
ok "$STATUS" "2" "MAST-107 S1: another branch whose push check fails is refused from a clean checkout"
d="$(newrepo mast107-secret)"
planted='const token = "abcdefghijklmnopqrstu";' # allow-secret: a made-up key for the scratch repo
( cd "$d" && echo base > README.md && git add -A && git commit -qm base && git update-ref refs/remotes/origin/main HEAD \
    && git checkout -qb feature && echo "$planted" > a.js && git add a.js \
    && git commit -qm two && git checkout -q - ) >/dev/null 2>&1
run_gate "$d" "git push origin feature"
ok "$STATUS" "2" "MAST-107 S2: another branch holding a credential is refused from a clean checkout"

echo ""
echo "passed $pass, failed $fail"
[ "$fail" -eq 0 ] || exit 1
