# Issues: what they say, and moving them

Back to the [README](../README.md).

## What an issue has to say

An issue says what is true when the work is done, never how to get there,
in four parts: **Why** (what a person can't do today, with the file and line
when known), **Scenarios** (at least one line of "Given, When, Then", each
naming the decision, README rule or your own words it rests on), **Out of
scope** (what this issue leaves to another), and **Questions** (what the
sources don't settle, each marked `[NEEDS CLARIFICATION]`). One issue is one
pull request, or one landing with the batch run, built and proved by one worker in one session. The
`analyze-issues` skill checks each issue against this shape and its sources,
fixes only the part that fails, and splits the ones that are too big, so you
don't have to write them this way yourself.

## Moving issues between GitHub and Linear

`/masthead:migrate-issues` moves a set of issues from GitHub to Linear, or
from Linear back to GitHub, such as
`/masthead:migrate-issues linear "Website relaunch" to github acme/site`. It
reads first and shows you what each project, milestone and issue becomes on
the other side, and what happens to the originals at the end, and writes
nothing until you say yes. A project stays a project and a milestone stays a
milestone. Each issue keeps its title, text, labels, every comment (each
naming who wrote it and when) and its sub-issue and blocked-by links. A
GitHub issue labelled `needs-decision` or `parked` lands in Linear as Needs
Human, and a Needs Human issue lands on GitHub with the `needs-decision`
label. Linear to GitHub also keeps the status when it is Backlog, Todo, In
Progress or In Review, and names each issue whose status it left empty. A last step counts the issues and comments on
both sides, then closes each original on GitHub as not planned, or cancels it
in Linear, once its copy matches. Nothing is deleted. Run any step again and
nothing is copied twice. Linear is reached with an API key read when the step
runs and never shown.
