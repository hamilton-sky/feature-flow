# Show the run

Show where the feature you were given stands. If no feature was given, list `plans/*/` and ask which one.

Run `python3 scripts/flow-status.py <feature>` and `--counts`, then write a few lines:

- how many tickets are resolved, in progress, ready and waiting
- which tickets are **ready now**
- the **longest chain of unfinished tickets**: that is the critical path, and it decides how soon the feature can finish
- what is blocking the acceptance ticket, if one is still open
- any ticket that was sent back

`--mermaid` prints the ticket graph as a diagram you can show in chat.
