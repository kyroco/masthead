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
in an issue like `DEF-12`). Pull requests, CI, the merge queue and the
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
milestones have no labels, so the mark is the **CD or Not CD** section of
the milestone's description, with the reasons, for the person's yes.
A project is not tagged: a project of many milestones is never CD as a
whole. 

Judge it from the roadmap below, whose waves already put what a stop needs
before it:

1. Can each stop ship as soon as its batch is green, wave by wave? If yes,
   CD by stop.
2. If a stop cannot stand alone, can its whole issue ship once all its
   stops are done? If yes, CD by issue.
3. Not CD only when neither works, and the reason says why.

**Before a milestone starts**, whoever plans it writes the milestone's
description from `${CLAUDE_PLUGIN_ROOT}/references/milestone-template.md`, in
the milestone's description (`UpdateProjectMilestone`), roadmap included. No worker
starts on a milestone whose description lacks the roadmap or the person's
quoted yes.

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
`/review-issue` run, just before a project starts; a reviewed project left
waiting goes back to Planned. The Linear connector cannot add a status or
change a team's settings; a person does that in Linear.

## House style

Everything written into the tracker is read by a person later, usually cold.

- Say what to DO. A title is a thing to be done, not a topic.
- Never invent state to fill a gap. A dash beats a zero.
- Give the file and line when you know it. `dispatch.ex:84` saves a search.

## What an issue holds

The `issue-drafter` agent writes each issue from
`${CLAUDE_PLUGIN_ROOT}/references/issue-template.md`, by the good-issue spec
in `references/good-issue.md`, and files it in Backlog. The template holds
every section an issue has and what goes in each, and done.

**An issue with an open question has the status Needs Human**, not a label,
and is not dispatched. When the question is answered, put the answer on the
issue as a comment in the person's words and move it back to Todo.

**Size.** One issue is one PR, or one landing in the Landfall way, built and proved by one worker in one fresh
session, sliced and merged as the `github-issues` skill's Size rule says.

## Which Linear call makes each action

Every call goes through the Linear connector (its tools show as
`mcp__<server>__RetrieveEntities` and the like). An issue is named by its key, such
as `DEF-12`, when you read it. Every call that writes takes ids instead, which a read or `SearchEntities` gives you.
A read leaves out what you do not ask for, the description and comments among them. Commits and pushes still go through git, and pull requests and
the merge queue through GitHub, as the `github-issues` skill says.

| Action | GitHub form | Linear call |
|---|---|---|
| Read an issue with its comments | `gh issue view <n> --comments` | `RetrieveEntities` with `entities` `[{"type": "Issue", "id": "DEF-12"}]` and `selectByType` `{"Issue": {"identifier": true, "title": true, "status": true, "description": true, "parentIssue": true, "relations": true, "project": true, "comments": {"select": {"body": true, "author": true, "createdAt": true, "replies": true}}}}`. Answers arrive as comments, so read every one |
| Search | `gh issue list --search "<words>" --state all` | `SearchEntities` with `entityType` `Issue` and `queries` a list of a few short searches; add `includeArchived` true to see old work too. To list a project's issues, `ListIssues` with `view` `{"type": "Project", "projectId": ...}`, again with a higher `skip` until a page comes back short |
| Create | `gh issue create` | `CreateIssue` with `title`, `description`, `team` `{"key": "DEF"}`, `project` `{"id": ...}` and `state` `{"name": "Backlog"}` |
| Edit the body | `gh issue edit <n> --body-file <path>` | Read the issue first, then `UpdateIssue` with `issue` `{"id": ...}` and `description` `[{"type": "patch", "value": ...}]`. The patch is `@@`, then lines marked with a space (kept), `-` (removed) or `+` (added), and changes only what it names. `{"type": "replace"}` replaces the whole body, so use it only when rewriting all of it, and keep every quoted line of the person's word for word |
| Set the status | `set-status.sh <n> "<Status>"` | `UpdateIssue` with `issue` and `state` `{"name": "In Progress"}` |
| Add a blocked-by link | `gh api .../dependencies/blocked_by` | `UpdateIssue` with `issue` the waiting issue and `issueRelations` `[{"isBlockedBy": "<id>"}]`. It only adds; `unrelatedTo` removes every link between the two |
| Add a sub-issue | `gh api .../sub_issues` | `UpdateIssue` with `issue` the child and `parent` `{"id": ...}` |
| Comment | `gh issue comment <n>` | `PostComment` with `target` `{"type": "Issue", "id": ...}` and `body` |
| List what an issue blocks | `gh api .../dependencies/blocking` | The `relations` of the same read: each says its `relationType` and `direction`, and names the other issue |
| Add a label | `gh issue edit <n> --add-label <label>` | `UpdateIssue` with `issue` and `labels` `[{"type": "add", "labels": [{"name": ...}]}]` |
| Read the project brief | the project README | `SearchEntities` with `entityType` `Project` for its id, then `RetrieveEntities` with `type` `Project`, asking for `content` (the brief) and `milestones` |
| Create a project | `gh project create` | `CreateProject` with `name`, `teams`, `description` the summary and `content` the brief |
| Create a milestone | `gh api .../milestones` | `CreateProjectMilestone` with `name`, `project` and `description`, only where the project has real stages |

## Filing

- Check first that it is not already filed, with `SearchEntities`.
- Create it with `CreateIssue` in its project, with status Backlog. Leave
  priority empty unless there is a reason.
- Labels: `Bug`, `Feature` or `Improvement` for the kind of work, plus any
  topic label the team already has.
- A blocked-by link for a real sequence dependency, never for "this would be
  tidier after that". No issue is filed from a review: a review item is
  settled as the worker's "What done is" says (`skills/work-on/worker.md`).
- An open question: status Needs Human, as **What an issue holds** says.

## Working an issue

- **One command.** `/work-on <key>`, such as `/work-on DEF-12`, from a
  session in the repository the issue belongs to.
- **The branch** is the key in lowercase and nothing else, such as `def-12`,
  never Linear's own `gitBranchName`, so Landfall answers it on
  `refs/landfall/answers/def-12`. Make it with `git switch -c def-12`; Linear links the
  commits, and a PR, that carry the key.
- **One checkout per issue**, deleted when the pull request merges, or in the
  Landfall way once Landfall lands it, and **one issue per session**.
- **Status.** `/work-on` sets In Progress. In the pull request way, it sets
  In Review once the PR is open: Linear does not move it there on its own.
  `Fixes <key>` in the PR body moves the issue to Done when the PR merges.
  When it did not, set Done yourself and say so. In the Landfall way, once
  Landfall has landed the worker's work and its check of that landing shows
  no break of the worker's, the worker posts the change's record as a
  comment and sets Done itself, as step 8 of `worker.md` says: a commit
  message moves nothing in Linear. `project_fact.py --ships` says which way
  a repository ships.
- **`refs <key>`** when a change touches an issue without finishing it.
- **"Close it" means Done** when the issue's work shipped. Canceled is only
  for work that will not be done, and only when the user says so in those
  words.
