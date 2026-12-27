# Install and set up Masthead

The [README](../README.md#quick-start-on-your-own-computer) has the short version.
This page has every question setup asks and every install option.

## Install

Open Claude Code in a repository and type these two lines inside the session, not
in a terminal:

```
/plugin marketplace add kyroco/masthead
/plugin install masthead@masthead
```

Only the in-session install asks you the four install options. A terminal install
takes the defaults without asking.

## Install options

To change one later, run `/plugin configure masthead@masthead`.

| Option | Default | What it does |
|---|---|---|
| Connect Korium memory | off | Each session looks up what earlier sessions learned before its first change, and saves what it learned at the end. In a terminal it also answers the questions Korium asks, so no box stops the work: a share, a merge or a correction your agent asked for gets a yes without asking you; [checks.md](checks.md#on-or-off-with-an-install-option) says how. Needs a [Korium](https://kyroco.ai) account; there is a free plan. Everything else works without it. |
| Keep a code index in Korium | off | Claude asks the index before it greps, and a search across the code for a name the index holds is answered from the index instead of running; the same search sent again runs. Needs Korium memory on and korium-cli installed. The names and structure of the code in each repository you open, and the names you search for, go to your Korium account. Leave it off for a repository you may not send to Korium. |
| Keep AI attribution out of commits | on | Refuses a commit message or pull request body with an AI co-author line, a session link or a generated-with footer. |
| Start a helper that names no model on Opus at medium effort | off | A helper sent with no model, whose file names none, runs on Opus at medium effort instead of this session's model and effort. A model named on the call or in the helper's file in the project's, your own or the plugin's agents folder holds, and so does another plugin's helper's own. |

## Setup's questions

Run `/masthead:setup`. It writes nothing until you say yes. Run it again whenever
you want to change an answer.

| Question | When it asks | What your answer sets |
|---|---|---|
| Just you or a team? | Always | Whether the settings are committed with the code |
| Tests before a push | Always | The test command it found, run by the push check |
| GitHub or Linear? | Always | Where issues live: one at a time, never both |
| Connect a memory? | Unless one is already connected | Now, later, or not at all |
| Decision records | When it finds a folder of them | The decision records folder |
| Ignore line | When your ignore file has no line for its working files | The line it adds |
| Architecture doc | Always | The doc it found, or a draft it writes from the code |
| Pull requests or Landfall? | Unless Landfall is already on | `PROJECT_LANDFALL`, set to `on` when you say workers should land through Landfall |

A repository ships one of two ways. By pull request, each worker opens one
reviewed pull request per issue and the foreman queues it to merge. Through
[Landfall](https://github.com/kyroco/landfall), a separate program on your
machine, each worker hands its work in and Landfall lands it on `main`, with
no waiting line. Pull requests are the default: if you say no, setup writes
nothing and pull requests stay. Setup does not install or start Landfall: its
own README says how.

## Checking the code you already have

With an architecture doc recorded and code to check, setup offers to check your
existing code against the doc. The reviewers of a change only see the lines it
touches, so this is the one look at everything else.

1. **Choose how much.** A targeted review of the parts you name, a full sweep, or
   neither.
2. **Architecture reviewers read the code**, three to each batch of files, one per
   family of lenses.
3. **A judge reads the code at each finding.** It keeps what drifts from the doc,
   is broken today, or breaks a build the doc names, and groups what is left by
   cause.
4. **You choose.** You see one row per cause and choose which become issues.
   Nothing is filed unless you say so.

A sweep too big for one session stops and says what it did not review. The next
`/masthead:setup` goes on from there.

## Remove it

Run `claude plugin uninstall masthead@masthead`. The settings file setup wrote and
the push check script (`.claude/push-check.sh`) are yours to delete.
