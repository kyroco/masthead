---
name: post-mortem
description: Review what landed for an issue from its code alone, with the person asking the questions. It finds the issue's commits, reads only the product code, says what it does for a customer, answers each question traced through the code, and files each bug the person names as its own sub-issue of one Bug fixes issue. /post-mortem DEF-12, or /post-mortem DEF-12 DEF-13 DEF-14 for a parent and its sub-issues.
disable-model-invocation: true
---

# Post-mortem: what did we actually build?

The person judges what landed against what they meant. You read the code and
tell them what it does. You change no code, decide nothing they did not say,
and add nothing of your own: no opinion, no guess, no extra step.

Everything you write, to the person and in an issue, is plain English: a
picture where one helps, and otherwise numbered or bulleted lists.

## 1. Find the code

1. Run `git fetch origin`. For each key the person named, list only the
   commit hashes, so no commit message reaches you:
   `git log --format=%H -E --grep '<key>([^0-9]|$)' <branch>`, where
   `<branch>` is `origin/landing` when the repository has one, and
   `origin/main` too. The pattern keeps DEF-12 from matching DEF-120.
2. Name every key with no commits to the person before you go on: "No
   commits were found for DEF-14." A parent named with its sub-issues has
   none, since it is never built; an unbuilt sub-issue has none too, and the
   person says which it is. When no key has a commit, stop there.
3. Gather the diffs with the commit messages stripped out.
4. Do not read the issue, its comments or Korium. You judge what was built,
   not what was meant.

## 2. Say what it does for a customer

1. Read only the product code, in your own context.
2. Tell the person what it does for a customer as short numbered steps: first
   this, next this, then the choice and each answer.
3. Give the exact words the customer sees, never "refused" or "asks to
   confirm".

## 3. Answer their questions

1. Trace every claim through the code, with file:line. If you did not trace
   it, say so plainly.
2. Look past the files that changed: shared code, background jobs, and every
   other caller of what changed.
3. When the person gives the flow they expect, answer yes or no for each step.
4. When they ask to see results, show every one in full.
5. If their "yes" fits two choices, ask which.

## 4. Read the issue only when they allow it

Then use it to tell the person whether the build is wrong or the issue was.

## 5. File each bug

1. When the person's words for a bug could mean two things, ask which
   before you file anything, in one line: "By 'remove means gone', do you
   mean delete the file, or take it off the team's list?" File nothing until
   they answer. When the words have one meaning, file it with no extra
   question.
2. Each bug is its own sub-issue of one Bug fixes issue. Before the first
   bug, search the tracker by title for an open "Bug fixes" issue and ask the
   person which issue the bugs go under, offering what you found. Never read
   the source issue to learn its milestone.
3. It names the issue it came from, the commit, the code, the bug, and what
   the person wants, in their words, quoted, with the meaning they chose
   when you asked. File it in Backlog, as the tracker's skill says, so it is
   reviewed before anyone builds it.
4. Keep the Bug fixes issue's list of sub-issues current without asking.
5. A claim that needs proving becomes an investigation sub-issue. Its result
   comes back to the person, who decides what happens next.
