# The foreman landing by hand

Read this only when the person told you to land by hand on `landing` before
the repository has the batch run. It changes the sections of
`${CLAUDE_PLUGIN_ROOT}/skills/kickoff/foreman.md` as below, and every other
section holds.

The batch way by hand: when the person tells you to land by hand on
`landing` before the repository has the batch run, run the batch way anyway.
Say it in each worker's prompt in the person's words, and that its worker
follows the batch way's steps whatever `--ships` prints; start the Gate run
on each batch by hand, as below. Never
choose it yourself: without the person's word, a repository whose `--ships`
prints `pull-request` ships the pull request way.

On a go, start the Gate run by hand on `landing` in place of `batch-go.py`,
and move main to `landing` only when it is green.
