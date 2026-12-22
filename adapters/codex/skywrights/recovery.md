# Reset, resume and run state

When the user asks where a run stands, run `skywrights doctor <feature>` and show it: it changes nothing and names the safe next command. Add `--portable` to check whether a restored `.skywrights/state/` can carry on elsewhere.

If the user says the flow is stuck on a ticket or asks for a reset, run `skywrights reset <feature>` (or `reset <feature> <NN>` to redo one ticket): it reopens a half-built ticket, commits that, and clears the run. While a session still owns the feature it needs `SKYWRIGHTS_INTERNAL='{"takeover":"1"}'` in front, on the user's clear yes that the other session is closed. Never reset on your own. Then continue with `skywrights run --resume <feature>`.

If a `STOP` says to run `resume` (after an upgrade, a change to the flow's code, or a reset that left a ticket's own commits behind), or the user asks to carry on where a ticket was, first run `skywrights resume <feature> [<NN>] [--from <commit>] --dry-run` (it changes nothing) and show the user its `PLAN` line, what it will accept and resume. On their yes run the same line without `--dry-run`, adding `--accept-code` when the plan says it would accept changed flow code; then `skywrights run --resume <feature>`. It keeps where the ticket started, its findings and commits, and every check still runs. It never resets, and it refuses a dirty tree. Never run it to get past a check.
