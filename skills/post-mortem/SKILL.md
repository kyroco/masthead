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

1. Run `git fetch origin`, then `git log origin/landing --grep <key>` for
   each key the person named, and `git log origin/main --grep <key>` when the
   batch has already moved main. Look up sub-issues by number only.
2. When no commit names a key, say "No commits were found for DEF-12." and
   stop.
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

1. Each bug is its own sub-issue of one Bug fixes issue for the milestone.
2. It names the issue it came from, the commit, the code, the bug, and what
   the person wants, in their words, quoted.
3. Keep the Bug fixes issue's list of sub-issues current without asking.
4. A claim that needs proving becomes an investigation sub-issue. Its result
   comes back to the person, who decides what happens next.
