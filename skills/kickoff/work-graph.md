# The foreman on a work graph

Read this only when the work you run has items in a work graph, or the
person asks for the graph. It changes the sections of
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` as below.

A repository with a work graph keeps the state of the work in its own files
(`${CLAUDE_PLUGIN_ROOT}/skills/work-on/graph.py`, whose top says how). When
the work you run has items there, or the person asks for the graph, the graph
is what you read to know what is next, not the tracker. Every section of `foreman.md`
holds, with these changes. The graph's files live on main, and a worker's
claim is its own task branch, `item-<item>`, on the remote.

The graph's own files are the one place where you make commits: setting the
graph up, resuming a chapter and deferring one. Each time, you change the
files on a branch of your own made from `origin/main`, commit them naming
the issue, and ship the branch the way the repository ships: a hand-in to
Landfall, as step 7 of `${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md`
says, or a pull request. Graph files alone need no test run. You never push
to main.

- **Before any worker starts.** A milestone's description is written from
  `${CLAUDE_PLUGIN_ROOT}/references/milestone-template.md`, with its roadmap
  and the person's yes quoted under **My yes** (**Before a milestone
  starts** in `linear-issues`). With the roadmap missing, set up the graph as
  the next step says and land it, but claim nothing, then draw it as the
  roadmap in the milestone's description, never in a comment. With the yes
  missing, set the first issue to `Needs Human`, ask the person, and start
  no worker until they have said yes to the description.
- **Set up the graph.** Work on a branch of your own from `origin/main`.
  First, resume what waited for your milestone: `graph.py list` shows each
  deferred item as "deferred to <milestone>". For every chapter deferred to
  the milestone you run, run `graph.py resume <chapter>`, which changes its
  items' files in your checkout. Then, for each issue with no items yet (a
  chapter that already has items, a resumed one among them, gets none): one
  outcome item per scenario, its `check` the
  scenario's Given/When/Then copied word for word from the issue
  (`graph.py add <chapter> <item> --title "<a few words>" --outcome --check-file <file> --issue <key>`),
  then the work items that lead to them, each small enough for one session,
  each with a check and the items it needs. The chapter is the issue's
  chapter; until chapters exist, name it for the issue. Commit the
  graph's files and hand them in. From then on those checks are fixed: the
  push gate refuses a hand-in that edits one or deletes an item's file.
- **How many workers.** Run as many as `graph.py ready` lists items, and
  start more whenever a landing makes more ready.
- **Start a worker.** Its prompt says `/work-on item <chapter> dispatched`
  in place of an issue. Name no item: each worker claims for itself, and git
  settles two that reach for the same one. You write no claim.
- **Hear from a worker.** After each landing, `git fetch origin main` and
  read `graph.py list` and `graph.py log` from a checkout of it; `list` reads
  who holds each item from the workers' task branches. That, with
  git's history, is where the work stands; never rebuild it from the tracker.
- **A worker's session ended holding an item.** Release it:
  `graph.py release <item> --reason "<the worker> ended"` removes its task
  branch from the remote, and the item is ready again. It refuses a branch
  holding work that has not landed: the worker handed in, so wait for that.
- **An issue moves to a later milestone.** When the person moves an issue out
  of the milestone you run, defer its chapter:
  `graph.py defer <chapter> --to "<milestone>" --reason "<the person's words>"`.
  Run it on a branch of your own from the newest `origin/main`: it changes
  the items' files in your checkout, and you commit them and hand them in.
  Its items are kept and nobody can claim them, and the run no longer waits
  on them. When a worker holds one of its items, the command refuses and
  names it: tell that worker to finish or release it
  first. Never add a hold item or claim one for nobody. The foreman of the
  later milestone resumes it when it sets up the graph.
- **The issue's status follows the graph, one way.** You set it, from what
  the graph says: `In Progress` when its first item is claimed, `Todo` when
  its chapter is deferred, and `Done` once every outcome check of its
  chapter is done and landed. In the pull request way, `In Review` when
  every outcome check is done, and `Done` when it merges. Never the other
  way: a status in the tracker changes
  nothing in the graph. The one exception is the worker's: it sets
  `Needs Human` the moment it waits on the person.
