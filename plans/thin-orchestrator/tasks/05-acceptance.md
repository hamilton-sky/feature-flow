# Prove the bar

Type: task
Status: resolved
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

**Built**: no code. Ran the bar and recorded it.

**Proof**: `bash tests/run.sh` (run in the background, output in /tmp/t05-run.txt, exit 0) printed as its last line `467 passed, 0 failed`. Its unit-test line read `ok    the unit tests in tests/py pass (python3 tests/shard.py all 4)`. The run prints one line for the whole shard run, so the drive tests below are named from `tests/py`, all inside that passing run:

- DONE with no wake before it: `tests/py/test_drive.py` `Runs.test_done_gives_one_wake_and_resolves_both_tickets`.
- A reviewer FAIL rebuilt by the script: `Runs.test_a_reviewer_fail_is_rebuilt_and_still_one_wake`.
- A po question answered without a wake: `Runs.test_a_po_question_is_answered_without_a_wake`.
- Subagent fallback, a `WAKE spawn` naming the role and a second `drive` picking up the saved reply: `tests/py/test_drive_spawn.py` `Spawn.test_a_builder_step_is_handed_out_with_its_prompt_and_reply_file_and_no_agent_started`, `test_the_next_drive_carries_the_build_on_and_names_the_reviewer_not_the_builder`, `test_saving_every_named_reply_reaches_done_and_removes_the_pending_file`.
- A user question: `Runs.test_a_user_question_gives_one_ask_user_wake`.
- A STOP: `Runs.test_a_builder_that_never_resolves_gives_one_stop_wake_with_the_reason`; DONE and STOP each with one `WAKE` line and the handoff file holding the wake: `Runs` helper (one WAKE line, last, after a TRUST line, handoff file checked), plus `Failures.test_an_unexpected_error_still_gives_one_stop_wake_and_a_handoff`.
- Progress lines at the set interval: `tests/py/test_drive_progress.py` `ProgressLines.test_a_slow_builder_gives_progress_lines_on_stdout_and_in_the_log_with_the_wake_last` and `Interval.test_the_interval_comes_from_flow_progress`.
- `drive_status` returning the latest progress line and wake without the token: `tests/py/test_drive_status.py` `test_the_latest_lines_and_the_handoff_come_back_without_the_token`, and `tests/py/test_blocks_mcp.py` `test_drive_status_over_stdio_matches_the_direct_call`.

**Decisions**: none. **Shortcuts taken**: none. The test names come from reading the test files, since the run prints no per-test lines for the unit tests.

**For later tickets**: none. The conductor runs the acceptance tests next.
