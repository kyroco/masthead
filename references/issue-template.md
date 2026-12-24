# The issue template

Every issue, on GitHub or in Linear, is written in these eleven sections, in
this order, under these headings. What a good answer in each looks like is in
`good-issue.md`, beside this file. Write it for a person to review: plain
English, a picture where one helps, and otherwise numbered or bulleted lists.

```markdown
## Why
> The goal, from the customer's side, in the person's words, with where they said it.

## What happens
1. First this happens
2. Next this happens
3. The choice, and each answer

## Mockup
Link to the reviewed mockup, or "No screen."

## What it does today
How the tests were found, and where nobody has looked.

| What the product already does here | The test that proves it, or "Gap: no test found" |
|---|---|

## Scenarios
| # | Given | When | Then | Who sees it | Words shown |
|---|---|---|---|---|---|

## Non-functional requirements
| Requirement | Target |
|---|---|

## Non-goals, and what must not change

## What it touches
| Repository | Component, endpoint, table or test | Existing (change) or new |
|---|---|---|

### Database design

## Telemetry

## Facts and assumptions
| Statement | Confirmed (source) or assumed |
|---|---|

## Open questions
```

What goes in each:

- **Why.** What a customer cannot do today, or what goes wrong, and what this
  issue is for. Quote the person; when they never said it, that is the first
  open question.
- **What happens.** The customer's steps, numbered, with each choice and each
  answer to it.
- **What it does today.** What the product already does in the area this
  issue changes, one row each, with the file and name of the test that proves
  it. Find the tests as section 5 of `test-examples.md`, beside this file,
  says, and read each one before you name it. Above the table, say in one line
  how you found them, and that a list from a search may be incomplete. Where
  the project labels its tests and none is labeled for this code, that line
  says "Nobody has looked yet" and names the tests that call it, for the
  worker to label. Something the product does that no test proves is a gap:
  write "Gap: no test found" and give it one row in Scenarios. When the area
  is all new, "Nothing yet."
- **Scenarios.** Only what this issue changes: something new a person can see
  or do, a new way to fail, or a gap named above. Something that stays the
  same is not a scenario: its test is named above and must still pass. Never
  a rule the work only reuses from code whose own tests already prove it: a
  new way in to an existing step gets one scenario, that the step can be done
  through it. A promise about who can see or do what, made anywhere in the
  issue, that this change could break is a new way to fail, so it gets a row.
  When a test named above already covers most of a row, say under the table
  which test to change. One row per outcome, then one per what-if this issue adds or
  changes: no, cancel, expired, an AI tool that cannot ask, empty, invalid
  input, timeout, not allowed. Each row is a behavior a customer or production
  hits. Words shown are the exact words on screen or in the reply. Each
  scenario gets one test, which checks what someone can see, never the words. Each ruling of the
  person's that governs the issue's area is quoted with its source, and where
  the decision record has an Architecture Alignment section, the issue quotes
  the alignment lines it builds toward. The scenarios cover each build the
  decision record names that the work reaches; a build it does not reach is
  named under Non-goals.
- **Non-functional requirements.** Speed is the database designer's measured
  time on the production-size copy, and it must not grow with the size of one
  account. The person sets a ceiling only where a customer feels the wait.
- **Non-goals, and what must not change.** What this issue leaves to another,
  by key or number when it exists, and the behavior that stays as it is.
- **What it touches.** Each component, endpoint, table and test, existing or
  new. A test is listed here only when this issue changes it; what the
  existing tests prove is under **What it does today**. Under **Database
  design**, the database designer's design for this issue word for word: its tables, its
  SQL and the snapshot it was measured on, or "None." A worker uses that SQL
  as written.
- **Telemetry.** What to watch in production to know it works, or "None."
- **Facts and assumptions.** Each statement the issue rests on, marked
  confirmed with its source, or assumed.
- **Open questions.** Each one as `[NEEDS CLARIFICATION: the question; looked in: <decision-record section>, <README or project description rule>, Korium "<query>"]`,
  naming where the answer was looked for first. Never guess an answer into
  another section. Each needs the person's sign-off before the build.

Done is the same for every issue and is not restated in one: every scenario
has a passing test, and the repository's pre-push check passes on the PR's
head, or in the Landfall way the tests the worker chose pass on the work it hands in.
