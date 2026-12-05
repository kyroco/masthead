# Install and set up Masthead

The [README](../README.md#quick-start-on-your-own-computer) has the short version. This page has every
question setup asks and every install option. The optional batch run has its own page:
[batch-run-setup.md](batch-run-setup.md).

## Install

Open Claude Code in a repository and run these two inside the session,
not in a terminal, because only the in-session install asks you the four
install options (a terminal install takes the defaults silently):

```
/plugin marketplace add kyroco/masthead
/plugin install masthead@masthead
```

It asks whether to connect Korium memory (off unless you say so), whether to
keep a code index in Korium (off), whether to keep AI attribution out of commits (on), and whether a helper needs a reason
before running on the biggest model (off). Then run `/masthead:setup`. It
asks four questions about the repository, or three when a memory is already
connected, and one or two more when it finds a folder of decision records or
no ignore line for its working files, one about the architecture doc (it names the one it finds, or offers to draft one from the code), and one about the Gate (it works out which workflow runs your checks and stores it in `.claude/gate.json` after one yes, for the optional batch run; with no Gate or no yes, the repository ships the way it does today), and writes nothing until you say yes: just you or the team
(whether the settings are committed with the code), tests before a push
(it finds your test command), whether its issues live in GitHub or Linear
(one at a time, never both), and whether to connect a memory now, later or
not at all. Run it again whenever you want to change an answer.

With an architecture doc recorded and code to check, setup then offers to
check the code you already have against it, since the pull request reviewer only sees the lines
a change touches: a targeted review of the parts you name, a full sweep, or
neither. The same architecture reviewer reads the code, three to a batch,
and a judge reads the code at each finding, keeps what drifts from the doc,
is broken today or breaks a build the doc names, and groups what is left by
cause. You see one row per cause and choose which become issues; nothing is
filed unless you say so. A sweep too big for one session stops, says what it
did not review, and the next `/masthead:setup` goes on from there.

## Install options

To change an install option later, run `/plugin configure masthead@masthead`:

| Option | Default | What it does |
|---|---|---|
| Connect Korium memory | off | Each session looks up what earlier sessions learned before its first change, and saves what it learned at the end. Needs a [Korium](https://kyroco.ai) account; there's a free plan. Everything else works without it. |
| Keep a code index in Korium | off | Only with Korium memory on and korium-cli installed. The names and structure of the code in each repository you open, and the names you search for, go to your Korium account, so Claude can ask the index before it greps. Leave it off for a repository you may not send to Korium. |
| Keep AI attribution out of commits | on | Refuses a commit message or pull request body with an AI co-author line, a session link or a generated-with footer. |
| Ask for a reason before a helper runs on the biggest model | off | A helper sent to the big model, by the call or by inheriting this session's, runs there only when the brief says why; a call that names no model is not asked for a helper whose file in the project's or the plugin's agents folder names one, or for another plugin's helper. |

To remove it: `claude plugin uninstall masthead@masthead`. The settings file
setup wrote and the push check script (`.claude/push-check.sh`) are yours to
delete.
