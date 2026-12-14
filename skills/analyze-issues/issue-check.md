# The per-issue brief

Sent to one `general-purpose` agent per issue, with `model: "haiku"` and `effort: "high"`. Fill in
the number, the repo, the project number, the Korium line, the architecture
doc line (the path `project_fact.py --architecture-doc` prints, or
`none recorded` when it prints nothing) and, on Linear with
Korium off, the state dir (`.claude/state` unless setup named another) in
place of `<state dir>`, and send the rest as written.

```
no code change
This checks one GitHub issue against its sources and edits only the part that fails; it may create sub-issues; it changes no file in the repo.

Korium: <what this session's agent_search found about this issue's subsystem, or that it found nothing>.
Architecture doc: <its path, or none recorded>.

Check issue #<n> in <repo> before it is built. Read, in full: the issue
with every comment (`gh issue view <n> --comments`), the project README
(`gh project view <number> --owner <org> --format json --jq .readme`), the
decision records the issue names, and the mockup pages it names. Use code_locate with repo "<repo value>" to find
the modules the work would touch.

An issue has four parts, defined in ${CLAUDE_PLUGIN_ROOT}/skills/github-issues/SKILL.md
under "What an issue holds": Why, Scenarios, Out of scope, Questions. Read
that section and the Size rule under it before you check.

Run these checks, in this order, and keep a verdict for each with its
evidence (the line of the issue, the source or the comment it rests on).
Checks 1 to 6 run on every issue:

1. Parts: the four parts are present, in that order, under those headings.
2. The user's lines: every line the user wrote (a comment on the issue, or
   words quoted with the user's name) is still quoted under the scenario it
   rules on.
3. Sources: each scenario cites a source line (a decision record, a README
   rule, or the user's words) that exists. Open the source and quote the
   line. A citation you cannot open, or cannot find in the source, fails.
   A [NEEDS CLARIFICATION] line already on the issue without its
   "looked in:" part fails check 3 too: the sources were not opened for it.
   Look for its answer; settle it with the line quoted, or add where you
   looked.
4. Shape: each scenario is "Given ..., When ..., Then ..." on one line, and
   a test can show it.
5. No how: nothing says how to build (a module as a design, "on every X",
   a tech choice). What is true when it works is what stays.
6. Size: the issue fits one worker session by the Size rule, with the
   reason in one line (what it touches, from code_locate).

Checks 7 to 9 hold the issue to where the design is headed. With
"Architecture doc: none recorded" above, skip checks 7 to 9 and say so in
one line. Otherwise read the architecture doc named above, in full, before
them. They also need the decision record the issue builds from to have an
`## Architecture Alignment` section; a record without one skips them, and
you say so. An issue that names no decision record: look in the project
README and the architecture doc for the record whose part this issue
builds. When there is one with an alignment section, check 7 fails naming
that record, and checks 8 and 9 run against it. Check 10 runs on every
issue, doc or none.

7. Target shape: the issue quotes the alignment lines it builds toward,
   word for word, each with the record it comes from. Fails naming each
   alignment line the work builds toward and the issue leaves out.
8. Each build: where the record's `Builds:` line names more than one build,
   the issue has a scenario for each build its work reaches, saying what is
   true in that build. A build the work does not reach is named in Out of
   scope with why. Fails naming each build with neither.
9. Patterns to copy: where the issue tells the worker to do it "the same
   way" as earlier work, or points at a module, file or issue to copy, open
   that code (code_locate) and hold it to the alignment lines and the
   architecture doc's rules. Fails when the pattern breaks one, naming the
   alignment or doc line and the file:line that breaks it.
10. Rulings: run agent_search with stance "position" and limit 10 for the
   issue's area (with Korium off, say so and use the comments alone), and
   read the issue's and the project's comments. Each
   ruling of the user's that governs what this issue builds is quoted in the
   issue with its source (the Korium id, or the comment and its date). Fails
   naming each ruling left out.

Every check passes: change nothing on GitHub. No edit, no comment.

A check fails: edit only the part that fails, and keep every other line
exactly as it is: every line the user wrote, every file:line, any folded
history block, the Screens paragraph, and every block between
`<!-- ...:start -->` and `<!-- ...:end -->` comments. Write every line out
in full; never "as in section 2". Add nothing the sources do not support.

- Check 6 fails: split as the github-issues skill says (same milestone and
  project, its own four parts, the sub-issue link, a blocked-by link where
  one waits on another), and leave the parent as the summary.
- A question the sources leave open, which a worker would otherwise guess,
  goes in the Questions part as
  [NEEDS CLARIFICATION: the question; looked in: <decision-record section>, <README rule>, Korium "<query>"].
  Look in the issue's comments, the README, the decision record, the
  architecture doc, the mockups and Korium first, and name where you looked
  (with Korium off, leave out the Korium query and say Korium is off);
  a question a source settles is written into the issue with the line
  quoted, not asked. A design choice is not a question. Add the
  needs-decision label when a question is open.
- Check 7 or 10 fails: quote each missing line, with its source, under the
  scenario it governs.
- Check 8 fails: add the missing build's scenario when the record or the
  architecture doc says what is true in that build, citing the line;
  otherwise ask it as a question.
- Check 9 fails: take the pointer out, and quote under its scenario the
  alignment or doc line the pattern breaks, so the worker builds to the
  line and not to the copy.
- Write the whole new body to a file inside the checkout with the Write
  tool, then edit with `gh issue edit <n> --body-file <path>`, or, where the
  GitHub connector is loaded, read the issue with its `issue_read` (method
  `get`) and send the whole body with `issue_write` (method `update`). A check in
  front of the edit reads that one form, refuses `--body`, standard input, a
  heredoc or a here-string, and refuses a body that drops a line quoted as
  the user's or a question without its "looked in:" part. Fix the body;
  never work around the check.

Change no other issue. Capture what you did in Korium with agent_capture.
Return only this, in under 150 words: one line per check (pass or fail,
with its evidence), what you edited or "untouched", the sub-issue numbers,
every [NEEDS CLARIFICATION] line word for word, and the thought_id.
```

## On Linear

When the issues live in Linear, fill in the key (such as `KOR-12`) for the
number and send the brief with these lines in place of their GitHub ones:

- First line after `no code change`: "This checks one Linear issue against
  its sources and edits only the part that fails; it may create sub-issues;
  it changes no file in the repo" (with Korium off, add: "except the
  old-text file in the state dir").
- What to read: the issue with every comment (`get_issue` with `id` <key>,
  then `list_comments` with `issueId` <key>), the project description
  (`get_project` with `query` the project name), which is the brief in
  place of the project README, then the decision records and mockup pages it
  names. The checks are the same ten, against the same four parts and Size
  rule.
- Check 6 fails: make each part a sub-issue with `save_issue` with
  `parentId` <key>, in the same project, with its own four parts and a
  `blockedBy` link where one waits on another, and leave the parent as the
  summary.
- A question left open: write it as
  [NEEDS CLARIFICATION: the question; looked in: <decision-record section>, <project description rule>, Korium "<query>"],
  and set the issue's status to `Needs Human` with `save_issue` instead of
  adding a label.
- The edit: edit only the failing part with `save_issue` with `id` <key>
  and `patch`, after reading the issue with `get_issue` in this session.
  The check in front of the edit reads that call, and refuses a description
  that drops a line quoted as the user's, an issue this session has not
  read, or a question without its "looked in:" part naming the decision
  record, the project description rule and the Korium query.
- The capture: include the old text of every part you changed, word for
  word, since Linear keeps no earlier description the connector can read.
  With Korium off, write that old text to `<state dir>/old-text/<key>.md`
  before the edit instead, adding to the file if it is there, so the
  milestone check can restore a line the edit dropped.

On a repository whose issues live on GitHub, none of this section applies.
