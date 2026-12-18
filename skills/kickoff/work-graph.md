# The foreman on a work graph

Read this only when the work you run has items in a work graph, or the
person asks for the graph. It changes the sections of
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` as below.

A repository with a work graph keeps the state of the work in its own files
(`${CLAUDE_PLUGIN_ROOT}/skills/work-on/graph.py`, whose top says how). When
the work you run has items there, or the person asks for the graph, the graph
is what you read to know what is next, not the tracker. Every section of `foreman.md`
holds, with these changes. The graph's files live on the shared branch,
`landing`, or `main` in a repository that ships the pull request way, and a
worker's claim is its own task branch, `item-<item>`, on the remote.

- **Before any worker starts.** A milestone's description is written from
  `${CLAUDE_PLUGIN_ROOT}/references/milestone-template.md`, with its roadmap
  and the person's yes quoted under **My yes** (**Before a milestone
  starts** in `linear-issues`). With the roadmap missing, set up the graph as
  the next step says and land it, but claim nothing, then draw it as the
  roadmap in the milestone's description, never in a comment. With the yes
  missing, set the first issue to `Needs Human`, ask the person, and start
  no worker until they have said yes to the description.
- **Set up the graph.** First, resume what waited for your milestone: from a
  checkout of `origin/landing`, `graph.py list` shows each deferred item as
  "deferred to <milestone>". For every chapter deferred to the milestone you
  run, run `graph.py resume <chapter>`, which lands its own commit. Then, for
  each issue with no items yet (a chapter that already has items, a resumed
  one among them, gets none), on a branch from
  `origin/landing`: one outcome item per scenario, its `check` the
  scenario's Given/When/Then copied word for word from the issue
  (`graph.py add <chapter> <item> --title "<a few words>" --outcome --check-file <file> --issue <key>`),
  then the work items that lead to them, each small enough for one session,
  each with a check and the items it needs. The chapter is the issue's
  chapter; until chapters exist, name it for the issue. Land the graph like
  any change. From then on those checks are fixed: the push gate and the go
  refuse a landing that edits one or deletes an item's file.
- **No count to agree.** Do not ask how many workers. Run as many as
  `graph.py ready` lists items, and start more whenever a landing makes more
  ready. 
- **Start a worker.** Its prompt says `/work-on item <chapter> dispatched`
  in place of an issue. Name no item: each worker claims for itself, and git
  settles two that reach for the same one. You write no claim.
- **Hear from a worker.** After each landing, `git fetch origin landing` and
  read `graph.py list` and `graph.py log` from a checkout of it; `list` reads
  who holds each item from the workers' task branches. That, with
  git's history, is where the work stands; never rebuild it from the tracker.
- **Landings take turns, and the graph keeps the line.** You order no
  landings. Each worker gets in line with `graph.py turn <item>` once its
  item is built, marked done and reviewed, before any push check, and runs
  the check once when its turn comes; `graph.py line` (with `--pile <branch>` on a pile)
  prints who lands now and who waits. After each landing, read the line and
  tell the worker it names first that its turn has come. A worker that is
  gone, or that sits first in line and cannot land, is taken out with
  `graph.py turn <item> --leave --reason "<why>"`, which anyone may run. A
  claim, a turn and any other landing of graph files alone costs no worker
  a test run, so workers claim whenever they like. Work that lands from
  outside the graph takes no turn: when it changes code, the worker whose
  turn it was runs its tests again, and the push gate tells it so.
- **A worker's session ended holding an item.** Release it:
  `graph.py release <item> --reason "<the worker> ended"` removes its task
  branch from the remote, and the item is ready again. It refuses a branch
  holding work that has not landed: the worker handed in, so wait for that.
- **Accept a landing.** As **The batch way** says, and also: the item is
  marked done in the landed commits, and
  `graph.py guard --base origin/main --head origin/landing` passes.
- **An issue moves to a later milestone.** When the person moves an issue out
  of the milestone you run, defer its chapter:
  `graph.py defer <chapter> --to "<milestone>" --reason "<the person's words>"`.
  Like a claim, it reads the newest `landing` and lands its own commit there. Its items are kept and nobody can claim them; your acceptance and
  your batch no longer wait on them. When a worker holds one of its items, the
  command refuses and names it: tell that worker to finish or release it
  first. Never add a hold item or claim one for nobody. The foreman of the
  later milestone resumes it when it sets up the graph.
- **The issue's status follows the graph, one way.** You set it, from what
  the graph says: `In Progress` when its first item is claimed, `In Review`
  when every outcome check of its chapter is done, `Todo` when its chapter is
  deferred, `Done` when a green batch
  carries it to main. In the Landfall way, `Done` in place of `In Review`,
  once every outcome check of its chapter is done and landed, with no batch
  run; a red batch later sets it back to `In Progress` and reopens it. Never the other way: a status in the tracker changes
  nothing in the graph. The one exception is the worker's: it sets
  `Needs Human` the moment it waits on the person.
- **A red batch.** The named change's item goes back to ready, and this is
  the one change to the graph you land yourself: on a branch from
  `origin/landing`, `graph.py release <item> --reason "<the failed check>"`,
  commit the graph's files naming the issue, and land them. Then start a
  worker for it, with the block of **The batch way** in its prompt.
- **The count is not yours.** A batch run's summary page counts how often
  agents waited on the person. It is the person's alone: never read it,
  never work it out, never pass it to a worker.
