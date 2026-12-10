# Learnings: dynamic-flow

Things a fresh worker would otherwise waste time rediscovering: a command that works, a
trap, a quirk of the environment. Append one or two lines, newest last, tagged with your
ticket number. Never edit or delete another line. Keep it short; a human prunes it.

- (01) The template's `tickets.inputs.steps` names the real step `build`, so `build` is a route word only in then/otherwise/option lists. `python3 -m build` is not installed here, so the wheel smoke cannot run.
- (02) A step-id-keyed diff misses order; compare id sequences too. `re.match` with `$` accepts a trailing newline, use `fullmatch`.
- (03) `classify` calls a newly added `unsafe` forbidden, so the floor counts only changes on template steps. The template `build-approved` `when` has no `otherwise`: read it as "plan not approved", not a path to done.
- (04) `start` on an owned run needs `FLOW_TAKEOVER=1` in tests (a session token is not enough). A floor-only validation issue must not mask the unsafe/template STOPs the acceptance tests expect.
- (05) A v2 run drives in tests with `repo.flow(..., FLOW_SESSION=<token from start>)` (FLOW_TRUSTED=1 is set by the helper); `verdict <file>` with `REVIEW: PASS` answers a REVIEW. A routed check's row must keep `added_in` at the initial revision or a repair's `added` lists stop matching.
- (06) A route's consult must be stored as a `build` consultation (infra/consultations.py only allows build/review) and route rows only allow kinds when/decide/ask_human; prompts in tests need agents/ and guides/ copied into the throwaway repo.
- (06) `MAX_ASKS` escalation in `Ask.hand_out` skips emitting an ASK, so state set before it (parked route, `block_consult`) must be cleared in `ask_user`; admission already limits a routed review's `on_fail` to build/stop.
- (07) `Build.hand_out` ignores what `block_routes.at(before_build)` returns and `on_fail` runs before `send_back`, so a line from those boundaries travels as `block_decide.Handout`, caught in `cli.run` (exit 0). `Repo.flow` returns stdout only; a lane run needs `FLOW_LANES` on every call.
- (04) With `Test first: yes`, the failing-test commit must come before every production change, a "move first" refactor included: the conductor counts only a test-only commit whose tree differs from base in tests and the plan folder alone. Order it test, then move, then code (04 needed a revert round for this).
- (08) A bare `run_check` with `at` is refused by admission (it wants `ticket` + `needs: [build]`): to make a run run a new check, append a `when` at the boundary plus a routed `run_check` without `at`. `Repo.flow` skips the trusted runner; tests that use the `blocks` CLI need `scripts/flow-trust.py` copied in and the TRUST chain.
- (09) The strict plan check wants a `Level:` line and a check block whose command prints what it says (`$ echo OK` / `prints OK`); a `true` check fails the conductor's own check run and sends a build back. `Repo` tickets from `ticket_text` have no check block, so a propose test must rewrite them first.
(09) A root run_check with at and only check_id (no needs, no ticket) is admitted and run per ticket; a proposal's bare ticket needs no Level or check block (strict=False).
(11) A route-only step is owned by the `when`/option that names it: also listing it in `tickets.inputs.steps` fails as multiply owned. Regenerate the guide with `python3 -m feature_flow blocks book --markdown > guides/flow-book.md`.
(12) A floor failure's first validation issue is the changed template step, not the skipped check, so lint joins up to 3 issues in one line. Run story acceptance with `-p "test_story_10_*.py"`; a failing guide assertion dumps the whole guide.
- (11, 12) The floor guard counts every `# noqa` and `# pragma: no cover` in the diff as a suppression, in tests too (each sent a build back). Check an optional import with `importlib.util.find_spec("jsonschema")` and import after `sys.path.insert` without a noqa.
(13) A version 2 view reads `block_progress.collect`; a view test can write evidence with `encode` + a `.trust` manifest (test_block_progress.py's `record`) instead of driving a run. A new optional progress field goes through `_history(..., *optional)` or v1 output fails its schema.
- (13) `tests/run.sh` (about line 601) allows imports only from a fixed list of standard modules: `collections` is not on it, so count with a dict. The gate failure note shows only the last lines; grep the attempt log it names for `FAIL`.
(10) A quiet runner call over MCP must not reuse `blocks._trusted_check` (it prints to stdout, the transport). A propose refusal exits 1 with `CHANGE`/`REFUSED` lines and no `STOP`; parse the lines before the exit code.
(14) A USAGE check wants each `blocks X` as its own substring, so one line per subcommand; the version lives in three places (`__init__`, plugin.json, `tests/run.sh` pin).
(16) A proposal is checked by `block_propose._sort`, which validates before `admit`; `start` still goes through `admit`. A Stop raised inside `next` leaves the cleared verdict saved, so make a stop sticky in the run state (`block_stop`).
