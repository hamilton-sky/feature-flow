# Run state and recovery

When the user asks where a run stands, run `skywrights doctor <feature>` and show it: it changes nothing and names the safe next command. `--portable` checks whether a restored `.skywrights/state/` can carry on on another machine.

A stuck ticket, a reset, or a `STOP` that names `resume` is the person's decision, never yours. Show them the doctor report and the stop, and say what the commands do to a `run`:

- `skywrights resume <feature> [<NN>] [--from <commit>] [--accept-code] --dry-run` changes nothing: it says what carrying on would accept. Without `--dry-run` it carries on after an upgrade or a change to the flow's code; it keeps where the ticket started and every check still runs.
- `skywrights reset <feature> [<NN>]` reopens a half-built ticket and clears the run's state, and while a session owns the feature it needs `SKYWRIGHTS_INTERNAL='{"takeover":"1"}'` in front, on a clear yes that the other session is closed. It ends the managed delivery: the old records move to `.skywrights/state/reset-<feature>-<time>/`, committed tickets stay as they are, and `run --resume` no longer applies. The one way on is `skywrights run --plan plans/<feature> --dry-run` (with the run's `--launcher`), then the same with `--approve <digest>` on the person's yes: it builds only the tickets still open. Offer a reset only when the person accepts that.

Run either one only on the person's yes, and never to get past a check.
