# Issues: what they say, and moving them

Back to the [README](../README.md).

## What an issue has to say

Every issue is written from one template,
[references/issue-template.md](../references/issue-template.md), in eleven sections:

| Section | What it holds |
|---|---|
| **Why** | The goal from the customer's side, in your words |
| **What happens** | The customer's steps, numbered, with each choice and answer |
| **Mockup** | A link to the reviewed mockup, or "No screen." |
| **What must still be true** | What the product already does that this change could break, with the test found for each, or "None found" |
| **Scenarios** | Only what is new: one "Given, When, Then" row per new outcome and new what-if, with the exact words shown |
| **Non-functional requirements** | Targets such as speed, measured by the database designer |
| **Non-goals, and what must not change** | What this issue leaves to another, and the behavior that stays |
| **What it touches** | Each component, endpoint, table and test, existing or new, with the designer's SQL |
| **Telemetry** | What to watch in production to know it works |
| **Facts and assumptions** | Each statement, marked confirmed with its source, or assumed |
| **Open questions** | What the sources do not settle, each marked `[NEEDS CLARIFICATION]` |

What a good answer in each looks like is in
[references/good-issue.md](../references/good-issue.md).

One issue is one pull request, or one landing with the batch run, built and proved
by one worker in one session.

You do not have to write issues this way yourself. The issue drafter writes
them, and `/masthead:review-issue` walks you through each one before it is
built: what it is about, your why, the steps today, then one question at a
time. Only your words change the issue, and it is ready only on your yes.

## Moving issues between GitHub and Linear

`/masthead:migrate-issues` moves a set of issues from GitHub to Linear, or from
Linear back to GitHub. For example:

```
/masthead:migrate-issues linear "Website relaunch" to github acme/site
```

1. **It reads first.** It shows what each project, milestone and issue becomes on
   the other side, and what happens to the originals at the end.
2. **It waits for your yes.** It writes nothing until then.
3. **It copies.** See the table below for what carries over.
4. **It checks and closes.** It counts the issues and comments on both sides. Once
   a copy matches, it closes the original on GitHub as not planned, or cancels it
   in Linear. Nothing is deleted.

Run any step again and nothing is copied twice.

### What carries over

| Thing | How it moves |
|---|---|
| Projects and milestones | A project stays a project, and a milestone stays a milestone |
| Each issue | Title, text, labels, sub-issue links and blocked-by links |
| Comments | Every one, each naming who wrote it and when |
| GitHub `needs-decision` or `parked` | Becomes Needs Human in Linear |
| Linear Needs Human | Gets the `needs-decision` label on GitHub |
| Linear status, going to GitHub | Kept when it is Backlog, Todo, In Progress or In Review. Each issue whose status was left empty is named. |

Linear is reached with an API key that is read when the step runs and never shown.
