# Running Masthead in the cloud, in detail

The [README](../README.md#run-in-the-cloud-with-a-claude-code-project) has the
setup steps. This page adds what is useful once you run often: what a cloud thread
gets and does not get, a fuller setup script, and how to make a fresh machine
fast. Anthropic's own guides are
[Projects](https://code.claude.com/docs/en/claude-projects) and
[cloud environments](https://code.claude.com/docs/en/cloud-environments).

## What a cloud thread starts with

Each thread is a separate cloud session on its own machine. It does not see the
Claude Code setup on your computer.

| Thing | In a cloud thread? |
|---|---|
| Your repository's code and its `CLAUDE.md` | Yes |
| Plugins installed on your computer | No. Install Masthead in the environment's setup script. |
| Hooks, permission rules and `env` in the repository's `.claude/settings.json` | Not applied by Claude Code. Masthead's own checks still run, because they come with the plugin, and Masthead reads its facts (such as the push check) from that file itself. |
| MCP servers in the repository's `.mcp.json` | No. Connect them as connectors on your claude.ai account. |
| Tools that are not pre-installed | Only what the setup script installs |
| The foreman's build folder | No. Each worker builds on its own machine, so the warm-up build is skipped. |

## A fuller setup script

The setup script runs as root on Ubuntu 24.04, before Claude starts and before
your repository is cloned. Keep it under about five minutes: then the finished
machine is saved and later threads start from it without running the script again.
The saved machine is rebuilt when you change the script or its allowed network
hosts, and after about seven days.

This shape has worked well for us:

```bash
#!/usr/bin/env bash
# Every step may fail on its own and is reported; the script always exits 0,
# so a thread still starts and says what is missing.
set -uo pipefail
MASTHEAD=0.6.6   # the Masthead version you expect; change it to rebuild machines
step() { echo "== $*"; }
warn() { echo "!! setup: $*" >&2; }

# 1. Your tools, at the exact versions your repository pins
step "tools"
apt-get update -qq && apt-get install -y -qq shellcheck || warn "apt install failed"
# ... download your language toolchains here, at the versions your repo pins ...

# 2. Masthead, at user scope, from the public kyroco/masthead repository
step "masthead"
C=$(command -v claude || echo /opt/claude-code/bin/claude)
( set -e
  "$C" plugin marketplace add kyroco/masthead >/dev/null
  "$C" plugin install masthead@masthead --config korium=false --config code_index=false \
    --config strict_commits=true --config haiku_default=false >/dev/null
) || warn "masthead plugin failed"

# 3. Check, and name anything missing
"$C" plugin list | grep -A1 masthead@ | grep -qF "Version: $MASTHEAD" \
  || warn "masthead $MASTHEAD is not installed"
exit 0
```

Notes:

- **Pin your tool versions.** Install the exact versions your repository's own
  files name, and end the script with a check that names any tool missing or at the
  wrong version. A thread then knows at once when its machine is wrong.
- **The Masthead version.** A saved machine keeps the Masthead it was built with.
  Changing the `MASTHEAD=` line changes the script, which rebuilds the machine with
  the newest Masthead. The check at the end tells you if the version is not the one
  you expected.
- **The install options.** `--config` sets the same four options the in-session
  install asks about (see [the settings table](../README.md#install-options)).
  Leave `code_index` off in the cloud: it needs `korium-cli`, which a cloud machine
  does not have. Turn `korium` on only when Korium is connected to your claude.ai
  account and the environment's network access lets the thread reach it.
- **Network access.** A new environment starts at **Limited** with **Allow package
  managers** checked, which reaches common package registries and GitHub. Add any
  other host your downloads need under **Allowed domains**.
- **Secrets.** Anyone who can use the environment can read its variables and
  script. Do not put secrets there; use the environment's network secrets.

## Make a fresh machine fast

Each worker builds the project on its own machine. For a project with many
compiled dependencies that first build can dominate a worker's time. In one
Elixir and Rust repository, a fresh machine took 13 minutes 46 seconds to reach a
first passing test, and 11.5 of those minutes were downloading and compiling
dependencies. Keeping a pack of the compiled dependencies in the project's shared
files folder brought that to 3 minutes 23 seconds, with nothing recompiled.

How to do the same:

1. Write a script in your repository that a cloud session runs before its first
   build, and say so in your `CLAUDE.md`. The setup script cannot do this step,
   because it runs before the repository is cloned.
2. Name the pack after what decides the compiled output: your lockfile and your
   language and compiler versions. When any of them changes, the name changes.
3. If a pack with that name is in the shared folder (`/mnt/project-files`),
   unpack it. Otherwise build once and save a new pack: write it under a
   temporary name, then rename it, so another thread never reads a half-written
   file.
4. After unpacking, set the timestamps of your tracked source files to an old
   date. A fresh clone stamps every file as new, which otherwise makes the build
   tool compile everything again.
5. Keep only the newest two packs.

## The project's status page

A Project can show who works on what. When the project has an artifact titled
"Project status", the foreman and each worker add themselves to it once, when they
start. With none, or more than one, nothing is written and the run goes on.
`references/hosts.md` (**Show the crew**) has the details.

## How the threads talk

| Who | Does what |
|---|---|
| The project conversation | Starts the foreman thread, then starts each worker thread the foreman asks for and passes on what you say about the run |
| The foreman thread | Plans the run, decides open questions under your rules, reports in its own thread, and never starts threads itself |
| A worker thread | Starts from the prompt alone, with no command from you, and sends every question and report to the foreman thread. It never asks you. |

A thread cannot sleep while it waits on a batch run, because that would hold the
thread. The foreman schedules a message to itself for later and ends its turn.

When a worker's push to `landing` is refused because another worker landed first,
it rebases onto `origin/landing`, runs its check again and pushes again. It never
merges the landing branch in, even where a thread's own instructions say to merge
when a push is refused.

Every step that differs between the terminal, the desktop app and a Project is in
[references/hosts.md](../references/hosts.md).
