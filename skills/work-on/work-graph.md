# The worker on a work graph

Read this only when your foreman started you with `/work-on item`: the
repository keeps a work graph. It changes the steps of
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/worker.md` and of **Opening a PR** as
below.

A repository with a work graph keeps the state of the work in its own files:
one small file per item in a folder per chapter, as
`${CLAUDE_PLUGIN_ROOT}/skills/work-on/graph.py` says at its top. Your
foreman started you with `/work-on item dispatched`, or with a chapter named
after `item`. You build one item, not one issue. Every step of `worker.md` holds, with
these changes. Run each `graph.py` command from your checkout.

- **Step 1, claim before anything else.** The graph lives on the shared
  branch, `landing`, or `main` in a repository that ships the pull request
  way, so read it there: `git fetch origin landing` and
  `git switch --detach origin/landing`, with `main` in place of `landing` in
  the pull request way. Then `graph.py ready` lists the items
  nothing blocks and nobody holds, the named chapter's when your prompt names
  one. Take the first, and claim it for yourself, as your thread's or
  session's name:

      python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/graph.py claim <item> --as "<your name>"

  The claim is one small commit on top of the newest shared branch, pushed as
  a branch of your own, your task branch, `item-<item>`. You never push to
  the shared branch to claim. Exit 3 means git refused it because another
  worker's task branch got there first, or the item is no longer ready: pick
  the next item on the list and claim that. Exit 1 is not a lost race: read what
  it says, and when it is not yours to fix, tell your foreman. When nothing
  is ready, tell your foreman so and stop. Never build an item you do not
  hold.
- **Step 2, the packet takes the place of the reading.** Run
  `graph.py packet <item>`. It prints the five parts of your brief and the
  search that fills each: the story and chapter, the person's decisions, past
  failures, code nearby, and the decision record's lines. Run those searches,
  write what they return under the five headings in the file it names, and
  run `graph.py packet-check <item>`. The file is inside git's own folder, so
  no commit can hold it: a packet holds memory content and never goes into
  git, a message or an issue. Read the decision record itself where the
  packet's lines send you; the packet points, it does not replace the record.
- **Step 3.** Your branch is the task branch your claim made,
  `item-<item>`, so its Landfall folder is `~/landfall/item-<item>`. In the
  Landfall way it is your work branch: switch your clone to it
  (`git switch -c item-<item> origin/item-<item>`) and start your helper on
  it; `landfall start` gives you a folder holding the newest shared branch,
  and `landfall done` puts your hand-in on the task branch in place of the
  claim. In the pull request way, switch to it the same way, build on it and
  push it, never forced. Run the packet steps from that branch.
- **Step 4, what done is.** The item's `check` is what done means, and it
  stays as written. Until chapters exist it is a Given/When/Then of the
  item's issue. You never edit a check, an issue's scenarios or a chapter's
  outcome check, and you never delete an item's file: the push gate refuses a
  landing that does. An item that is wrong is dropped with a reason
  (`graph.py drop`), and the person is asked when the item is an outcome
  check.
- **Work you find on the way.** This includes a read or helper that another
  open item also needs (`graph.py list` shows them): it is one item both
  need, never built inside each. Add it and link it back, without asking:
  `graph.py add <chapter> <new item> --title ... --check ... --issue <key> --found-during <your item>`.
  For each other open item that needs it, `graph.py link <that item> --needs <new item>`,
  and tell your foreman, so that item's worker waits for it.
  When your item cannot finish without it, `graph.py link <your item> --needs <new item>`,
  commit the graph's files and hand them in, since a claim reads the shared
  branch and finds only what landed there. Once they have landed,
  `graph.py release <your item> --reason ...`, and claim the new one.
  When it can, leave the new item for the next worker. An item too big for
  one session is split the same way: add the parts, link them, drop or
  narrow nothing that would change the check.
- **Step 6, land the item with its code.** When the check passes, run
  `graph.py done <item> --note "<one line a fresh session needs>"` and commit
  the graph's files with the code, in the same landing. Each commit names the
  item's issue. A landing whose item is not marked done is half finished.
- **Landing takes turns.** When your work is committed and reviewed, get in
  line first, before any push check:

      python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-on/graph.py turn <item>

  Exit 0 says it is your turn: fetch, rebase onto `origin/landing`, run the
  push check once, and push (step 8). Nobody lands code under you meanwhile,
  so the check runs on a base that does not move. Exit 4 says who lands
  first: tell your foreman you wait for your turn, run no push check while
  you wait, and run the same command again when the foreman says that item
  has landed. On a pile, add
  `--pile <that branch>`. The push gate refuses a landing that marks an item
  done while another item is first in line. When you cannot land after all
  (a test fails and the fix will take a while), leave the line so the next
  worker can go: `graph.py turn <item> --leave --reason "..."`, and get in
  again when you are ready. An item leaves the line by itself when it lands.
- **What does not cost you a test run.** A claim, a turn, a question or
  any other landing that changes only the graph's files can reach `landing`
  while you test or after. Fetch, rebase and push again, as step 9 says: the
  gate sees that your commit differs from the tested one only in the graph's
  files and lets it land. Only a landing that changed files outside the
  graph sends you back to the push check, and the gate names those files.
- **A landing of graph files only.** When your item's check was already
  satisfied by an earlier item, so that marking it done changes nothing but
  the graph's files, or when you land a release, a question or a new item,
  commit, rebase and `git push origin HEAD:landing` with no push check and no
  turn: the gate asks for no tests when the push adds only graph files to
  the branch it lands on, and still runs the graph's own check.
- **Giving an item up.** When you cannot finish your item, run
  `graph.py release <item> --reason "..."`. It removes your task branch from
  the remote, so the item is ready again for every worker. Tell your foreman
  the reason, and build nothing more on it.
- **A question.** The moment you wait on the person, run
  `graph.py asked <item> --question "..."`, commit that log entry on your
  task branch, so it lands with your work,
  and set the item's issue to `Needs Human` yourself, so a question never
  sits unseen. Then send the question to your foreman. When the answer
  comes, put it on the issue as a comment in the words it came in.
- **Lessons.** Save what this session learned in Korium under the chapter's
  scope, which `graph.py packet` names, so the next packet finds it.
- **Step 7.** Report the item, its check and the evidence, the commits you
  landed, and each item you added.

You set no other status on the issue: your foreman copies it from the graph.

A batch run's summary page on GitHub counts how often agents waited on the
person. That count is the person's alone. Never open a run's summary page
for it, never work it out yourself, and never let it shape what you ask.
