---
name: review-issue
description: Walk the person through one drafted issue before it is built, or each issue of a milestone, so the why and the what are theirs. A milestone starts where work waits on the person. Each issue opens plainly, today's steps come before any question, one question goes in each message, and only the person's words change the issue. An issue is ready, or canceled, only on their yes to that question. /review-issue DEF-12, or /review-issue milestone 4.
disable-model-invocation: true
---

# Review an issue with the person

The why and the what of an issue are the person's. An agent drafted this
issue from the issue template and the good-issue spec
(`${CLAUDE_PLUGIN_ROOT}/references/good-issue.md`). This review finds what the draft left open and
asks the person about it. It never fills a gap itself.

Everything you write, in the issue and to the person, is plain English for a
person to read: a picture where one helps, and otherwise numbered or bulleted
lists that say simply what each thing is and what we mean. The examples here
are from a made-up recipe app.

## How you talk

- **One thing in each message:** today's steps, or one question. The
  opener is the only thing that shares a message: it ends with one of
  them. A result, a leftover or a side choice waits for its own message;
  never tuck one into a status line.
- **A question from the person gets yes or no first**, then the steps if
  they help. Answer what was asked, and ask nothing back.
- **Propose nothing of your own:** no new title, scope, rule or step. Show
  what happens and ask what they want; only their words change the issue.
- **A settled issue stays settled.** When a ruling the person made on
  another issue bears on this one, apply it here without quoting it or the
  other issue to them, and fix this issue's wording to match.
- **Stay on the case this issue is about.** An edge case from another flow
  is not raised here. When their answer and the issue agree, say so and go
  on, with no question comparing it to other issues.

## 1. Get ready before you talk

1. Read the issue and every comment on it.
2. Search Korium with stance "position" for the person's rulings on its
   subject. When Korium is off, skip this step and say so in one line.
3. Read the code it touches, and the tests that already cover it.
4. Try the real behavior where you can, such as a search the feature relies
   on. A live try finds a broken behavior before it is built on.
5. Hold the issue against the good-issue spec. List each gap: a missing why,
   a question with fewer than five answers, missing words shown, a missing
   number, a missing non-goal, a scenario for something the product already
   does.
6. Drop from the list anything a ruling of the person's or the issue already
   settles, and keep the quote that settles it. A step the issue takes from
   the code, not from the person, stays on the list: you say it first, as
   "The code does this; you never decided it."

## 2. Open the issue

Every issue opens in the same three lines:

    Next: DEF-12, "Let a cook share a recipe with a friend."
    What it's about: A cook taps Share on a recipe. The app sends the friend a link. Today the link opens a blank page.
    Why, in your words: "I want my sister to cook from my recipes without asking me."

"What it's about" is three short sentences: who does what, what the product
does, what happens today. The why is the goal they gave, in their words, with
where they said it; never how the code works. If they never gave one, ask
what the issue is for and what it should achieve; that is the first
question. If they already told you, never ask again.

The message ends with today's steps or the one question, never neither, so
the person never has to ask what comes next.

## 3. Walk the steps

Give what happens today as numbered steps: first this, next this, then the
choice and each answer. Say first anything the issue took from the code and
not from the person.

While the person is working out how it works, show the steps and ask
nothing; hold your questions until they say. When they are confused, show
the whole steps again, or draw them, in place of the next question. When
they ask to see results, show every one in full.

## 4. Ask about each gap, one at a time

Each question is alone in its message. It opens with the scene in one line,
who did what and what they see ("Sam shares a recipe; his friend opens the
link and sees a blank page."), then says:

1. The problem, in one or two sentences.
2. What the code does today, with file:line, or "nothing yet".
3. What the person needs to decide.

Also:

- Define every term with a number or an example before you ask about it.
- For a limit, show a real case that hits it.
- If their "yes" fits two choices, ask which.
- When they give the flow they expect, answer yes or no for each step.

## 5. Several issues, one flow

When several issues in the list are one flow, first write the whole flow
once as numbered steps, with every question and each answer the person has
given, and get their yes. Then check each issue against it.

## 6. Send a deep question to the expert

A question that needs the database designer, or another Masthead role, goes
to a session of its own with everything gathered so far. That session reads
the role's own file first. The review waits for it.

## 7. Write their answers in

Before you write an answer in, read back in one line where their words go,
such as "After a no, ask: Send it anyway?", and wait for their yes. Then put
it into the issue section it belongs to, word for word. Add nothing of your
own: no opinion, no extra step, no new title. Keep the list of open
questions current without asking. On an issue that stopped to ask, also
post the answer as a comment in their words, since that is where its worker
and foreman look for it.

## 8. Ready, or canceled, only on their yes

Ask only once the issue's description says what they ruled; a failed edit
means you fix it before you ask. Then ask "Can I mark DEF-12 ready?" (or
"Can I cancel DEF-12?") in its own message. A yes to the steps, or a reply
that is a question, is not that yes. Only on a yes to that question, quote
it in a comment and change the issue by the tracker
`python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --tracker` names:

- Linear: `UpdateIssue` with `state` `Todo`; an issue a worker already
  started (`RetrieveEntities` asking for `stateHistory` shows it was In
  Progress) goes back to `In Progress`. To
  cancel, `state` `Canceled`.
- GitHub, in a project: `${CLAUDE_PLUGIN_ROOT}/skills/work-on/set-status.sh <n> "Todo"`.
- GitHub, in no project: the `reviewed` label
  (`gh label create reviewed --force`, then `gh issue edit <n> --add-label reviewed`).
- GitHub, either way: an issue that stopped to ask loses its
  `needs-decision` and `parked` labels, and one a worker already started
  goes back to In Progress, not Todo. To cancel,
  `gh issue close <n> --reason "not planned"`.

## A milestone

`/review-issue milestone 4` starts where work waits on the person:

1. Before you say anything, read the latest foreman handoff for the
   milestone in Korium (`agent_search` with `thought_type` `handoff` and the
   milestone's name). When Korium is off, skip it and say so in one line.
2. List the milestone's issues from the tracker's milestone field: on
   Linear, `ListIssues` with the project as its `view` and `select` including
   `projectMilestone`, calling again with a higher `skip` until a page comes
   back short, and keeping those in this milestone; on GitHub,
   `gh issue list --milestone "<name>" --state open --limit 1000`. An issue
   outside that field is not on the list, whatever the handoff or memory
   says.
3. Show one line per issue: first the ones in flight that stopped with a
   question for the person (the handoff says so; or on Linear it is in Needs
   Human and its `stateHistory` shows it was In Progress; or on GitHub it
   has the `parked` or `needs-decision` label and either a Status of In
   Progress or later or the `reviewed` label), then the ones not yet reviewed (Backlog or Needs Human, or
   on GitHub no Status and no `reviewed` label). Give no reason for any
   issue left out. Ask which ones to go through.
4. Go through the ones they pick, one at a time, in blocked-by order.
   Before you open each one, and before each question on it, read its
   milestone field again.

An issue moved out of the milestone leaves the review at once: no more
questions on it. The review ends when the list is done. It never edits the
work graph; moving work items is the foreman's.
