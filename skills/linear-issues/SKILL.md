---
name: linear-issues
description: How work is tracked in Linear - how projects, issues and statuses are laid out, what an issue must say, and which Linear call makes each action. Read before filing, reading or working an issue in a repository whose issues live in Linear.
---

# Linear issues

A repository keeps its issues in one tracker, GitHub or Linear, never both.
First ask which: `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --tracker`
prints `github` or `linear`. On `github`, this skill does not apply: read the
`github-issues` skill instead, and never file or look for this repository's
work in Linear.

On `linear`, every issue, project and status lives in Linear, on the team whose
key `/masthead:setup` wrote as `LINEAR_TEAM_KEY` (the letters before the number
in an issue like `KOR-12`). Pull requests, CI, the merge queue and the
decision records stay on GitHub; only issues and projects live in Linear.

## Structure

**A Linear project is the container for a body of work.** Issues are added to
it. There are no epics; a project is the epic.

**The project description is the whole brief.** Someone picking the work up
cold reads the project description and knows why the work exists, what its
shape is, and what the rules are. An issue carries one step, not the context
for the step. A session that reads only an issue builds the wrong thing. Keep
the project's summary to one or two sentences; the description holds the rest.

**Milestones only where a project has real stages**, such as build, test,
deploy, or parts of a large body of work that ship one after another. A
project with no stages has no milestones.

**The project is the story, and each chapter is an issue.** Where a
repository tells its work as stories of real people, the Linear project is
one story and each chapter of it is one issue in that project. A chapter is
one moment a person acts for one reason. An agent drafts the story and its
chapters from Korium and the product's own use case page, and the person
approves the draft through `Needs Human`: the drafting issue waits there
until they say yes. The agents' small work items are not issues. They stay
in the repository's work graph (`skills/work-on/graph.py`).

**Each milestone is marked CD or Not CD, never a project.** CD means it is
deployed continuously, as its work lands. Not CD means its work waits,
tested but not deployed, and goes out whole on the person's go. Linear
milestones have no labels, so the mark is the first line of the
milestone's description, with the reasons under it, for the person's yes.
A project is not tagged: a project of many milestones is never CD as a
whole. Robert, December 4, 2026: "I asked for a tag on a milestone."

Judge it from the roadmap below, whose waves already put what a stop needs
before it:

1. Can each stop ship as soon as its batch is green, wave by wave? If yes,
   CD by stop.
2. If a stop cannot stand alone, can its whole issue ship once all its
   stops are done? If yes, CD by issue.
3. Not CD only when neither works, and the reason says why.

Robert, December 4, 2026: "I'd do 53 wave 1 and send it out, then each step
of wave 2 as they get done", "if you can't do it that way, then I'd do it by
issue and send out", and "I want it to think of it this way".

**Before a milestone starts**, whoever plans it writes two answers and the
roadmap on it, in the milestone's description (`save_milestone`), each
answer with its reasons:

1. "At the end of this, can it go to production?" If no, the milestone
   changes before anyone builds.
2. "Could any part of this ship alone?" If yes, split the milestone now,
   so each part is its own. A milestone is the smallest set of chapters
   that is useful to a customer together, and it can be one chapter.
   Robert, November 30, 2026: "could a partial milestone go out? if yes,
   then why is it a milestone and not 2?"

3. The milestone's work graph, written before the person is asked
   (`foreman.md`, **Set up the graph**, with no claim and no worker), and
   shown to them as a roadmap: a left-to-right Mermaid flowchart in the
   milestone's description, never in the project's overview and never in
   a comment. Its
   format is fixed:
   - their yes as a coral start circle, and the green batch and their go
     as a coral finish circle;
   - one column (a `subgraph`) per wave of items that can run at the same
     time, titled with its worker count, such as "Wave 2 · 5 workers";
   - one colour (a `classDef`) per line of work;
   - each stop in plain words: its line's name, what it does, and its
     issue key;
   - arrows for what waits on what.

   ```mermaid
   flowchart LR
     yes(("Your yes<br/>on this roadmap")):::you
     subgraph W1["Wave 1 · 1 worker"]
       a1["Approvers<br/>The approver role<br/>KOR-53"]:::appr
     end
     subgraph W2["Wave 2 · 1 worker"]
       l1["Legal flags<br/>A flag reaches Legal<br/>KOR-54"]:::legal
     end
     done(("Batch green,<br/>then your go")):::you
     yes --> a1 --> l1 --> done
     classDef you fill:#ff6f59,stroke:#b8412f,color:#fff
     classDef appr fill:#ffffff,stroke:#00463c,color:#10201c
     classDef legal fill:#d6effd,stroke:#2b8bc4,color:#10201c
   ```

   Robert, December 4, 2026: "how can I say yes if I don't know what it
   looks like?"

The person approves the answers and the roadmap as they approve mockups,
and their yes is quoted under the answers. No worker starts on a milestone
whose description lacks either answer, the roadmap or the quoted yes.

**Order lives in the issues, through blocked-by links.** When steps have to
happen in sequence, link each issue to the one it waits on, and say in the
issue what the blocking condition actually is. A wait on another issue is a
blocked-by link, never a status. Do not rely on the list order in the UI. A
parent issue with sub-issues is how one issue is split.

**Statuses.** Issue statuses are set once on the parent team and every
sub-team inherits them: Backlog, Todo, In Progress, Needs Human, In Review,
Done, Canceled, Duplicate. Needs Human means the issue waits on a person: a
question or a decision. Project statuses: Backlog, Planned, Design Review, In
Progress, Completed, Canceled. Design Review is when `/review-design` and
`/analyze-issues` run, just before a project starts; a reviewed project left
waiting goes back to Planned. The Linear connector cannot add a status or
change a team's settings; a person does that in Linear.

## House style

Everything written into the tracker is read by a person later, usually cold.

- Say what to DO. A title is a thing to be done, not a topic.
- Never invent state to fill a gap. A dash beats a zero.
- Give the file and line when you know it. `dispatch.ex:84` saves a search.

## What an issue holds

An issue says what is true when the work is done, never how the code gets
there. A Then names what someone can see, never how the code works, how fast
it runs or the words it shows: its test can check only what the Then says. Four parts, in this order, under these headings, the same as on GitHub:

- **Why:** one or two sentences: what a person cannot do today, or what goes
  wrong, with the file and line when known.
- **Scenarios:** at least one, each a behavior a customer or production
  hits, never wording, a count of words or the tests themselves, and never
  a rule the work only reuses from code whose own tests already prove it: a
  new way in to an existing step gets one scenario, that the step can be
  done through it. Each is written
  "Given <starting state>, When <what happens>, Then <what is true>" and
  names what it rests on: a decision record, a rule in the project
  description, or the user's words quoted. Where the decision record has an
  Architecture Alignment section, the issue quotes the alignment lines it
  builds toward, and the Scenarios cover each build the ADR names that the
  work reaches (a build it does not reach is named in Out of scope). Each
  ruling of the user's that governs the issue's area is quoted with its
  source. Nothing about modules, calls, columns or where a check runs: that
  is the worker's to decide when it builds, from the decision record's table
  model where the work touches tables.
- **Out of scope:** what this issue leaves to another, by key when it exists.
- **Questions:** what the decision records, the project description and
  memory do not settle, each as `[NEEDS CLARIFICATION: the question; looked in: <decision-record section>, <project description rule>, Korium "<query>"]`,
  naming where the answer was looked for first. Never guess an answer into a
  scenario.

**An issue with an open question has the status Needs Human**, not a label,
and is not dispatched. When the question is answered, put the answer on the
issue as a comment in the person's words and move it back to Todo.

Done is the same for every issue and is not restated in one: every scenario
has a passing test, and the repository's pre-push check passes on the PR's
head, or in the batch way on the commit it lands.

**Size.** One issue is one PR, or one landing in the batch way, built and proved by one worker in one fresh
session, sliced and merged as the `github-issues` skill's Size rule says.

## Which Linear call makes each action

Every call goes through the Linear connector (its tools show as
`mcp__<server>__get_issue` and the like). An issue is named by its key, such
as `KOR-12`. Commits and pushes still go through git, and pull requests and
the merge queue through GitHub, as the `github-issues` skill says.

| Action | GitHub form | Linear call |
|---|---|---|
| Read an issue with its comments | `gh issue view <n> --comments` | `get_issue` with `id` the key, then `list_comments` with `issueId` the key. Answers arrive as comments, so read every one |
| Search | `gh issue list --search "<words>" --state all` | `list_issues` with `query` the words and `team` the team key; add `includeArchived` true to see old work too |
| Create | `gh issue create` | `save_issue` with no `id`, plus `team`, `title`, `description`, `project`, and `state` `Backlog` |
| Edit the body | `gh issue edit <n> --body-file <path>` | `get_issue` first, then `save_issue` with `id` and `patch`, which changes only the text it names. `description` replaces the whole body, so use it only when rewriting all of it, and keep every quoted line of the person's word for word |
| Set the status | `set-status.sh <n> "<Status>"` | `save_issue` with `id` and `state` the status name, such as `In Progress` |
| Add a blocked-by link | `gh api .../dependencies/blocked_by` | `save_issue` with `id` the waiting issue and `blockedBy` the keys it waits on. It only adds; `removeBlockedBy` takes one away |
| Add a sub-issue | `gh api .../sub_issues` | `save_issue` with `id` the child and `parentId` the parent's key |
| Comment | `gh issue comment <n>` | `save_comment` with `issueId` the key and `body` |
| List what an issue blocks | `gh api .../dependencies/blocking` | `get_issue` with `includeRelations` true; the answer's `relations.blocks` lists them, and `relations.blockedBy` what it waits on |
| Add a label | `gh issue edit <n> --add-label <label>` | `save_issue` with `id` and `addLabels`. `labels` replaces the whole set, so never pass it to add one |
| Read the project brief | the project README | `get_project` with `query` the project name, and `includeMilestones` true |
| Create a project | `gh project create` | `save_project` with `name`, `addTeams` the team, `summary`, `description` the brief, and `state` `Backlog` |
| Create a milestone | `gh api .../milestones` | `save_milestone` with the project, only where the project has real stages |

## Filing

- Check first that it is not already filed: `list_issues` with `query`.
- Create it with `save_issue` in its project, with status Backlog. Leave
  priority empty unless there is a reason.
- Labels: `Bug`, `Feature` or `Improvement` for the kind of work, plus any
  topic label the team already has, with `addLabels`.
- A blocked-by link for a real sequence dependency, never for "this would be
  tidier after that". No issue is filed from a PR's review: an extra is
  settled as the worker's "What done is" says (`skills/work-on/worker.md`).
- An open question: status Needs Human, as **What an issue holds** says.

## Working an issue

- **One command.** `/work-on <key>`, such as `/work-on KOR-12`, from a
  session in the repository the issue belongs to.
- **The branch** is the one Linear names: `get_issue` returns it as
  `gitBranchName`. Make it with git (`git switch -c <name>`, then
  `git push -u origin <name>`); Linear links a branch, and a PR, that carry
  the key.
- **One checkout per issue**, deleted when the pull request merges, or in the
  batch way once its commits reach main, and **one issue per session**.
- **Status.** `/work-on` sets In Progress. In the pull request way, it sets
  In Review once the PR is open: Linear does not move it there on its own.
  `Fixes <key>` in the PR body moves the issue to Done when the PR merges.
  When it did not, set Done yourself and say so. In the batch way, once the
  worker's commits are on the landing branch, it posts the change's record as
  a comment and sets In Review, as step 10 of **Opening a PR** says: a commit
  message moves nothing in Linear. Done waits until a green batch moves main.
  `project_fact.py --ships` says which way a repository ships (**Opening a
  PR**).
- **`refs <key>`** when a change touches an issue without finishing it.
- **"Close it" means Done** when the issue's work shipped. Canceled is only
  for work that will not be done, and only when the user says so in those
  words.
