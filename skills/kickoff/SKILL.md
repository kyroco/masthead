---
name: kickoff
description: Start a run of several issues with this session as the foreman. /kickoff asks what to run; /kickoff milestone 4, a project name, or several issues names it. The foreman reads the work, says the plan, and on the person's go each ready issue runs in a worker of its own started with /work-on. Work ships by pull request, or through Landfall where the repository has it on. Run it from the repo the work lives in.
disable-model-invocation: true
---

# Kick off a run

Only the person starts a run. Each worker it starts runs `/work-on` for its
one issue; this skill is the foreman's.

## What you typed decides the work

Read the text typed after `/kickoff`:

- **Nothing:** you are the foreman, with no work yet. Say so in one line and
  ask what to run: a project, a milestone, issue numbers, or a mix, in words
  or GitHub links, now or later in this session.
- **A project, a milestone or issues**, in words or as links, quoted or not,
  GitHub numbers or Linear keys: you are the foreman, with that work named.

A typo is not a missing argument: do what was meant. Then start with **Start
the foreman** in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, which says
whether this session is the foreman or starts it elsewhere, and read
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` and follow it.

## What binds the foreman too

**Which tracker**, **Which repo**, **Korium, at every step** and **What
enforces this** in `${CLAUDE_PLUGIN_ROOT}/skills/work-on/SKILL.md` hold for
the foreman as they do for a worker. Read them before the first issue.
