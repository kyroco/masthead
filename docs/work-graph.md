# The work graph, in detail

The [README](../README.md#the-work-map) explains what the work graph is and why it
matters. This page is for maintainers and for anyone reading what the agents do.
The tool itself is [`skills/work-on/graph.py`](../skills/work-on/graph.py); its
opening comment is the full reference.

The graph's files live on the shared branch: `landing` in the Landfall and batch
ways, `main` in a repository that ships the pull request way. A worker's claim is a
branch of its own on the remote, so no worker pushes to the shared branch to claim.

## Where it lives

The graph is a folder in your repository. It lands on `landing` with the code, so
the graph and the code always agree.

| Path | What it holds |
|---|---|
| `graph/<chapter>/<item>.json` | One item: one small piece of work and the check that proves it |
| `graph/<chapter>/log/<entry>.txt` | The progress log, one file per entry |
| `graph/claims/<item>.txt` | Who claimed an item. It sits on the worker's task branch until it lands with the code |

A **chapter** groups the items of one issue. Until your project names chapters, a
chapter is named for its issue. The folder is `graph` unless the repository's
`PROJECT_GRAPH_DIR` fact names another.

Each file is written by one session only. That is why there is one file per item
and one file per log entry: two workers on two machines never edit the same file.

## An item

```json
{"chapter": "checkout-save-card", "title": "Save the card for next time",
 "check": "Given a signed-in buyer, When they tick Save card and pay, Then the card is listed on their next visit",
 "issue": "APP-12", "needs": ["checkout-pay-by-card"], "status": "ready"}
```

- `check` is what done means. For an outcome item it is a Given/When/Then copied
  word for word from the issue.
- `needs` lists the items that must be done first.
- `status` is one of the six below.

| Status | Meaning |
|---|---|
| `ready` | Nothing it needs is unfinished, and nobody holds it. A worker may claim it. |
| `claimed` | A worker holds it and is building it: its task branch, `item-<item>`, is on the remote. |
| `waiting` | Something it needs is not done yet. This is worked out from the files, so finishing one item never edits another item's file. |
| `done` | Its check passed and the work landed. |
| `dropped` | It will not be built. An item is never deleted, only dropped, with a reason. |
| `deferred` | Its issue moved to a later milestone. It is kept, with its check, and `deferred_to` names that milestone. Nobody can claim it, and an item that needs it keeps waiting. |

The ready list is worked out from the files each time and stored nowhere.

## Commands

Run these from a checkout of the repository.

| Command | What it does |
|---|---|
| `graph.py add <chapter> <item> --title T --check C --issue KEY [--needs a,b] [--outcome]` | Add an item. `--found-during <item>` links work found on the way back to the item that found it. |
| `graph.py link <item> --needs a,b` | Say what an item waits on. |
| `graph.py ready [<chapter>]` | List the items a worker can claim now. |
| `graph.py list [<chapter>]` | Every item and where it stands. |
| `graph.py claim <item> --as <worker>` | Claim an item: one small commit pushed as the worker's own task branch, `item-<item>`. |
| `graph.py done <item> [--note N]` | Mark an item done, in the same landing as its code. |
| `graph.py release <item> --reason R` | Put an item back to ready: its task branch is removed from the remote. |
| `graph.py drop <item> --reason R` | Drop an item. |
| `graph.py asked <item> --question Q` | Log that this item waits on the person. |
| `graph.py defer <chapter> --to M --reason R` | Move every item of a chapter that is not done to the later milestone M. Refused while a worker holds one of its items. |
| `graph.py resume <chapter>` | When that milestone starts, put the chapter's deferred items back to ready, or waiting. |
| `graph.py log [<chapter>]` | Read the progress log. |
| `graph.py packet <item>` / `packet-check <item>` | Print the searches that build the item's Korium packet, then check the packet. |
| `graph.py turn <item>` / `graph.py line` | Get in line to land, and see who lands now and who waits. |
| `graph.py guard --base <ref> [--head <ref>]` | Check that no landed rule was changed (see below). |

Exit codes: 0 when all is well, 1 with the reason when not, 3 when a claim was
lost to another worker, 4 when `turn` put the item in line and it is not its turn
yet.

## When an issue moves to a later milestone

When the person moves an issue to a later milestone, its foreman runs
`graph.py defer <chapter> --to "<milestone>" --reason "<the person's words>"`.
It reads the newest commit of `landing` and the workers' task branches, and lands
its own commit there, so an item a worker claimed a moment ago is seen as held. Done items stay done. The rest are deferred: they
are not dropped, since an outcome check never is, and no worker claims them, so
nobody has to hold them under a made-up name. The current milestone's
acceptance and batch do not wait on them, and no item can be added to the
chapter while it is deferred, so setting up the graph never builds it twice.
When the later milestone starts, its foreman runs `graph.py resume <chapter>`,
which lands the same way.

## How a claim works

A worker writes the claim file in one commit on top of the newest commit of the
shared branch, and pushes that commit as a new branch of its own, its task branch,
`item-<item>`. If git refuses the push, that branch is already there: another worker
holds the item, the claim is lost (exit 3), and the worker picks another item.
Nobody hands out work, no two workers build the same item, and no worker pushes to
the shared branch to claim.

An item is held while its task branch is on the remote and the item is not done on
the shared branch. `graph.py ready` and `graph.py list` read the remote's task
branches each time, so every worker sees who holds what. The worker builds on that
branch and hands it in: in the Landfall way `landfall done` puts the hand-in on it,
and in the pull request way it is the pull request's branch. The done mark lands
with the code.

`graph.py release` removes the task branch from the remote, and the item is ready
again. A worker releases an item it gives up, and a foreman releases the item of a
worker whose session ended. It refuses a task branch that holds work not yet on the
shared branch, a hand-in or an open pull request, unless `--discard` says to throw
that work away. An item whose file says `claimed` was claimed before
claims moved to task branches; it counts as held, and `release` sets its file back.

This follows Anthropic's account of a C compiler built by many agents working in
parallel, where each agent claimed a task by committing one small named file and
git refused the second claimer.

## What agents cannot change

Agents may add, split and link items freely. They may not change what passing
means. Compared with the landed graph:

- no item file, log entry or claim is gone;
- no item's `check`, `chapter`, `issue` or outcome mark has changed;
- an outcome check is never dropped.

`graph.py guard` checks this. The push gate runs it on every push, and the go
runs it on the pile before a batch starts. A wrong item is dropped with a reason,
and the person is asked when it is an outcome check.

## Landings take turns

When many workers finish at once, each one's tests can go stale as others land
first. Two rules prevent that:

1. A commit that changes only the graph's files (a claim, a turn, a question, a
   done mark with no code) does not undo a test run. The push gate sees that the
   commit differs from the tested one only in the graph's folder and lets it land.
   The push check tells the gate which tree passed, as the README's Repository
   settings say.
2. Workers get in line with `graph.py turn <item>` before they run the push
   check. The line is kept in the log, in the order git received the entries.
   When its turn comes, a worker rebases and runs its tests once; nobody lands
   code under it meanwhile, so no run is thrown away. A worker that is gone
   is taken out with `graph.py turn <item> --leave --reason "..."`.

## The Korium packet

When a worker claims an item, it builds a short brief, the packet, from fixed
Korium searches. It has five parts:

| Part | Where it comes from |
|---|---|
| The story and chapter | The story file and chapter, or until chapters exist, the issue with every comment |
| The person's decisions | A Korium search for adopted positions, 10 answers |
| Past failures | A Korium search for lessons and corrections across every scope, 20 answers |
| Code nearby | A Korium code index search, then what calls each hit and what it calls |
| Decision record lines | The lines of the linked decision record that bear on the item |

The packet is written inside git's own folder, so no commit can hold it. It holds
memory content and never goes into git, a message or an issue. Lessons a session
learns are saved under one Korium scope per chapter, so the next packet finds
them. The scope's prefix is the repository's `PROJECT_KORIUM_SCOPE` fact, or the
repository's folder name.

## Issue status follows the graph

The foreman copies status from the graph to the tracker, one way only:

| Graph | Issue status |
|---|---|
| The issue's first item is claimed | In Progress |
| Every outcome check of its chapter is done | In Review |
| A green batch carries it to main | Done |
| In the Landfall way: every outcome check of its chapter is done and landed | Done |
| A worker waits on the person | Needs Human (set by the worker at once) |
| Its chapter is deferred to a later milestone | Todo |

A status changed in the tracker changes nothing in the graph.

## The count for the person

A batch run's summary page counts how many chapters passed per time an agent
waited on the person. It is for the person only. Agents never read it, work it out
or pass it on, so it cannot shape what they ask.
