---
name: review-issue
description: Walk the person through one drafted issue before it is built, so the why and the what are theirs. It gets ready first (rulings, code, a live try), says the why back, walks the steps, asks about each gap one at a time, and writes the person's answers into the issue word for word. The issue is ready only on their yes. /review-issue DEF-12, or /review-issue milestone 4 to go through each issue in turn.
disable-model-invocation: true
---

# Review an issue with the person

The why and the what of an issue are the person's. An agent drafted this
issue from the issue template and the good-issue spec
(`${CLAUDE_PLUGIN_ROOT}/references/good-issue.md`). This review finds what the draft left open and
asks the person about it. It never fills a gap itself.

Everything you write, in the issue and to the person, is plain English for a
person to read: a picture where one helps, and otherwise numbered or bulleted
lists that say simply what each thing is and what we mean.

## 1. Get ready before you talk

1. Read the issue and every comment on it.
2. Search Korium with stance "position" for the person's rulings on its
   subject. When Korium is off, skip this step and say so in one line.
3. Read the code it touches, and the tests that already cover it.
4. Try the real behavior where you can, such as a search the feature relies
   on. A live try finds a broken behavior before it is built on.
5. Hold the issue against the good-issue spec. List each gap: a missing why,
   a question with fewer than five answers, missing words shown, a missing
   number, a missing non-goal.
6. Drop from the list anything a ruling, the code or the issue already
   settles. Keep the quote or file:line that settles it.

## 2. Say the why back

Say the why in one line, in the person's words, with where they said it. If
they never said it, ask what the issue is for and what it should achieve.
That is the first question. If they already told you, never ask again.

## 3. Walk the steps

Give what happens as numbered steps: first this, next this, then the choice
and each answer.

## 4. Ask about each gap, one at a time

Each question says three things:

1. The problem, in one or two sentences.
2. What the code does today, with file:line, or "nothing yet".
3. What the person needs to decide.

Also:

- Define every term with a number or an example before you ask about it.
- For a limit, show a real case that hits it.
- Offer the person's own past ruling as a point of reference, never as the
  answer. A ruling from one feature does not carry over to another unless
  they say so.
- If their "yes" fits two choices, ask which.
- When they give the flow they expect, answer yes or no for each step.

## 5. Let them learn first

When the person is working out how something works, answer their yes-or-no
questions and hold yours until they say. If your words lose them, draw it.
When they ask to see results, show every one in full.

## 6. Send a deep question to the expert

A question that needs the database designer, or another Masthead role, goes
to a session of its own with everything gathered so far. That session reads
the role's own file first. The review waits for it.

## 7. Write their answers in

Put each answer into the issue section it belongs to, quoting the person
word for word. Add nothing of your own: no opinion, no extra step. Keep the
list of open questions current without asking.

## 8. Ready only on their yes

When nothing is open, show the issue as it now reads and ask for their yes.
Only on that yes, quote it in a comment and mark the issue ready, by the
tracker `python3 ${CLAUDE_PLUGIN_ROOT}/hooks/project_fact.py --tracker`
names:

- Linear: `save_issue` with `state` `Todo`.
- GitHub, in a project: `${CLAUDE_PLUGIN_ROOT}/skills/work-on/set-status.sh <n> "Todo"`.
- GitHub, in no project: the `reviewed` label
  (`gh label create reviewed --force`, then `gh issue edit <n> --add-label reviewed`).

## A milestone

`/review-issue milestone 4` reviews each of the milestone's issues not yet
marked ready (in Backlog or Needs Human, or on GitHub with no Status and no
`reviewed` label), one at a time, in blocked-by order. It skips every
issue already marked ready, in progress, in review or done.
