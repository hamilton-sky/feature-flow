# Prove the bar

Type: task
Status: open
Blocked by: 01, 02, 03, 04, 06
Test first: no
Level: 1

Run the map's bar end to end and record the results. This ticket changes no code: it runs the commands, writes what they printed into its Answer and resolves, even when a command fails. The conductor runs the acceptance tests itself once every ticket is resolved.

- Run `bash tests/run.sh` (it takes several minutes; run it in the background and wait). Record its last line.
- Name, from its output, the drive tests that show each case of the bar: DONE with no wake before it, a reviewer FAIL rebuilt by the script, a po question answered without a wake, with the subagent fallback a `WAKE spawn` naming the role and a second `drive` picking up the saved reply, a user question, a STOP and DONE each with one `WAKE` line and a fresh handoff file, progress lines at the set interval, and `drive_status` returning the latest progress line and wake without the session token.

## Not in this ticket

- Fixing anything the run finds: the ticket that owns the code, through a follow-up.
- A paid run with a real `claude -p` or `codex exec`: out of scope (spec.md, Scope).

## Done when

- `bash tests/run.sh` prints `0 failed`, and the Answer records its last line and the tests that cover each case of the bar.

```check
# The conductor runs this block before review.
$ bash tests/run.sh
prints 0 failed
```

## Reference

- map.md § The bar
- spec.md § Goal and the bar

## Answer
