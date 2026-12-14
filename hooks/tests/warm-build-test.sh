#!/usr/bin/env bash
# warm-build-test.sh: the foreman builds one warm tree from the command the repo
# names as PROJECT_WARM_BUILD, and a worker clones its build output into a
# fresh worktree; a repo that names no command, a tree that is not ready, or a
# tree from another repository leaves the worker to build cold.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/../../skills/work-on/warm-build.sh"
pass=0; fail=0
ok() { pass=$((pass + 1)); }
bad() { fail=$((fail + 1)); echo "FAIL  $1" >&2; }
T="$(cd "$(mktemp -d)" && pwd -P)"; trap 'rm -rf "$T"' EXIT
export GIT_CEILING_DIRECTORIES="$T"
unset CLAUDE_PROJECT_DIR MASTHEAD_WORKSPACE PROJECT_WARM_BUILD PROJECT_WARM_PATHS
g() { git -c user.email=t@t -c user.name=t "$@"; }

# A repo with an origin, a build folder git ignores, and a second ignored folder.
git init -q --bare -b main "$T/origin.git"
d="$T/repo"
g clone -q "$T/origin.git" "$d" 2>/dev/null
mkdir -p "$d/.claude"
printf 'build/\ncache/\n.claude/worktrees/\n.claude/settings.local.json\n' > "$d/.gitignore"
echo a > "$d/a.txt"
( cd "$d" && g add -A && g commit -qm one && g push -q origin HEAD:main ) >/dev/null 2>&1

warm() { ( cd "$1" && bash "$SRC" "${@:2}" ); }

# Off macOS, cloning needs a disk that can clone files (ext4 cannot). Where it
# cannot, clone must exit 3 and copy nothing, and the checks of what a clone
# holds are skipped.
CAN=1
if [ "$(uname)" != Darwin ]; then
  echo x > "$T/probe"; cp --reflink=always "$T/probe" "$T/probe.c" 2>/dev/null || CAN=0
fi
can() { [ "$CAN" = 1 ]; }

# 1. No command named: the foreman builds nothing and says workers build cold.
out="$(warm "$d" build 2>&1)"; rc=$?
[ "$rc" -eq 3 ] && ok || bad "no PROJECT_WARM_BUILD should exit 3, got $rc: $out"

# 2. A command named: one warm tree, and the command ran in it.
printf '{"env": {"PROJECT_WARM_BUILD": "mkdir -p build cache && echo built >> build/out && echo c > cache/c && echo ran >> %s/runs"}}\n' "$T" > "$d/.claude/settings.json"
w1="$(warm "$d" build 2>/dev/null)"; rc=$?
[ "$rc" -eq 0 ] && ok || bad "build should pass, got $rc"
[ -f "$w1/build/out" ] && ok || bad "the command did not run in the warm tree"


# 3. A worker's worktree clones every ignored path from the warm tree.
( cd "$d" && g worktree add -q --detach "$d/.claude/worktrees/w1" HEAD ) >/dev/null 2>&1
wt="$d/.claude/worktrees/w1"
out="$(warm "$wt" clone "$w1" 2>&1)"; rc=$?
if can; then
  [ "$rc" -eq 0 ] && ok || bad "clone should pass, got $rc: $out"
  [ "$(cat "$wt/build/out" 2>/dev/null)" = built ] && ok || bad "build/ was not cloned"
else
  [ "$rc" -eq 3 ] && ok || bad "a disk that cannot clone should exit 3, got $rc: $out"
  [ ! -e "$wt/build" ] && ok || bad "a disk that cannot clone got a full copy"
fi
[ -z "$(git -C "$wt" status --porcelain)" ] && ok || bad "the clone left the worktree dirty"

# 4. A path the worktree already has is kept, never overwritten.
( cd "$d" && g worktree add -q --detach "$d/.claude/worktrees/w2" HEAD ) >/dev/null 2>&1
wt2="$d/.claude/worktrees/w2"
mkdir -p "$wt2/build" && echo mine > "$wt2/build/out"
warm "$wt2" clone "$w1" >/dev/null 2>&1
[ "$(cat "$wt2/build/out")" = mine ] && ok || bad "a path the worktree already had was overwritten"


# 5. A build that fails: the foreman gets no tree path (stdout is the path it uses), and a worker
# cannot clone the tree the failure left.
echo d > "$d/a.txt"; ( cd "$d" && g commit -qam four && g push -q origin HEAD:main ) >/dev/null 2>&1
printf '{"env": {"PROJECT_WARM_BUILD": "mkdir -p build && echo partial > build/out && pwd -P > %s/failed && echo step-seven-failed && exit 7"}}\n' "$T" > "$d/.claude/settings.json"
warm "$d" build >"$T/so" 2>"$T/se"; rc=$?
[ "$rc" -eq 1 ] && ok || bad "a failing command should exit 1, got $rc"
[ ! -s "$T/so" ] && ok || bad "a failed build printed a tree path: $(cat "$T/so")"
failed="$(cat "$T/failed" 2>/dev/null)"
( cd "$d" && g worktree add -q --detach "$d/.claude/worktrees/w4" HEAD ) >/dev/null 2>&1
wt4="$d/.claude/worktrees/w4"
out="$(warm "$wt4" clone "$failed" 2>&1)"; rc=$?
[ "$rc" -eq 3 ] && ok || bad "a tree whose build failed should exit 3 for a worker, got $rc: $out"
[ ! -e "$wt4/build" ] && ok || bad "a worker cloned the tree of a failed build"

# 6. A warm tree from another repository is refused, and a worker gets none of it.
oo="$T/other.git"; git init -q --bare -b main "$oo"; o="$T/other"
g clone -q "$oo" "$o" 2>/dev/null
mkdir -p "$o/.claude"; echo x > "$o/a.txt"
printf '{"env": {"PROJECT_WARM_BUILD": "mkdir -p build && echo other > build/out"}}\n' > "$o/.claude/settings.json"
( cd "$o" && g add -A && g commit -qm other && g push -q origin HEAD:main ) >/dev/null 2>&1
ot="$(warm "$o" build 2>/dev/null)"
( cd "$d" && g worktree add -q --detach "$d/.claude/worktrees/w5" HEAD ) >/dev/null 2>&1
wt5="$d/.claude/worktrees/w5"
out="$(warm "$wt5" clone "$ot" 2>&1)"; rc=$?
[ "$rc" -eq 3 ] && ok || bad "a tree from another repository should exit 3, got $rc: $out"
[ ! -e "$wt5/build" ] && ok || bad "a tree from another repository was cloned"

# 7. Nothing under .claude/ is ever cloned, even when git ignores it.
mkdir -p "$w1/.claude" && echo '{}' > "$w1/.claude/settings.local.json"
( cd "$d" && g worktree add -q --detach "$d/.claude/worktrees/w6" HEAD ) >/dev/null 2>&1
wt6="$d/.claude/worktrees/w6"
warm "$wt6" clone "$w1" >/dev/null 2>&1
[ ! -e "$wt6/.claude/settings.local.json" ] && ok || bad "a file under .claude/ was cloned"


# 8. end removes every warm tree, so a worker can no longer clone one.
warm "$d" end >/dev/null 2>&1
( cd "$d" && g worktree add -q --detach "$d/.claude/worktrees/w11" HEAD ) >/dev/null 2>&1
wt11="$d/.claude/worktrees/w11"
out="$(warm "$wt11" clone "$w1" 2>&1)"; rc=$?
[ "$rc" -eq 3 ] && [ ! -e "$wt11/build" ] && ok || bad "end left a warm tree a worker can clone, got $rc: $out"

if can; then echo "$pass passed, $fail failed"; else echo "$pass passed, $fail failed; the checks of cloned content were skipped, this disk cannot clone files"; fi
[ "$fail" -eq 0 ]
