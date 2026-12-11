# Follow-ups: flow-interpreter

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-v3-catalog (left for later)

- 1. minor feature_flow/plan/block_rules_v3.py: `_TICKET = re.compile(r"^[0-9]{2}$")` with `.match` accepts "12\n", because `$` matches before a trailing newline. The schema pattern rejects it first when called through `validate_flow` (I checked "1\n"), so it only shows if `check` is called directly. Use `re.fullmatch` or `\Z`. (no rule) (pair review)
- 2. minor tests/py/test_blocks_v3.py: `test_a_tickets_step_must_exist_in_a_build_mode` does a redundant `del flow["steps"][0]` before it filters the same step out. Drop the `del`. (no rule) (pair review)

## 02-mode-templates-v3 (left for later)

- 1. minor feature_flow/plan/block_modes_v3.py (_ticket_steps): `by_id[first]["needs"] = ["review-scouts"]` overwrites the first review step's own needs instead of adding to them. The old edge to test-first survives only via the chain test-first -> ticket-ask -> review-scouts. Use `_add_need(by_id[first], "review-scouts")`, as is done for build and plan. (no rule) (pair review)
- 2. minor feature_flow/plan/block_modes_v3.py (_arrange): in fix mode the end-of-run steps are inserted before the first top-level `smoke`. That works only because the ticket-level steps sit in the flat list after the run-level ones. Anchor the insertion on `tickets` or `build-approved` instead. (no rule) (pair review)
- 3. minor feature_flow/plan/block_modes_v3.py: `feature-review.inputs.on_fail` is rewritten from `tickets` to `build`, which deviates from "keeps its inputs". It is justified and recorded: the architect's answer is in decisions.md, the validator rejects `tickets`, and the test lists it as a named exception. The planner still needs to add it to spec.md's exceptions sentence. (no rule) (pair review)

## 03-floor-ratchet-admission-v3 (left for later)

- 1. minor feature_flow/plan/block_ratchet.py (`_moves_v3`): a check that moves before the build it is meant to verify is ranked `stricter`, because any check moved earlier is. That follows the ticket's wording, but a verify check placed ahead of `build` checks nothing. Admission does not refuse it, and nothing outside the floor's smoke-before-build rule stops it. Consider ranking a check that moves before a workspace agent it verified as `looser`, or add a floor rule for it. (no rule) (pair review)
- 2. minor feature_flow/conductor/block_propose.py (`_sort`): `admission.admit` runs against the approved tickets at `head`, not the tickets the proposal adds. A proposal that adds a ticket and a `tester.after_ticket` pointing at it is refused as `forbidden`. This fails safe and is a gap in function, not a hole. Pass the proposed ticket numbers into `_admit_v3` when a later ticket wires proposals for version 3. (no rule) (pair review)
- 3. minor tests/py/test_block_floor_v3.py, tests/py/test_block_admission_v3.py: the new tests use `skipUnless(find_spec("jsonschema"))`. This is the optional-extra guard the ticket allows. `tests/py/timings.json` has no entries for the new test files, so shard balancing is stale; run `python3 tests/shard.py time`. (rule: CONTRIBUTING.md: refresh timings after adding a test file) (pair review)

## 04-program-and-interpreter-core (left for later)

- 1. minor feature_flow/conductor/interpreter.py: `walk` calls `program_for`, which re-reads the pinned blobs and recomputes the digest on every call. Once tickets 05 to 08 call the walk per ticket step, that is a repeated git read. Cache the program for the run, or let the caller pass it in. (no rule) (pair review)
- 2. minor feature_flow/plan/block_program.py: `Program` is `frozen`, but `hooks` is a plain dict and stays mutable. Wrap it in `MappingProxyType`. (no rule) (pair review)
- 3. minor feature_flow/conductor/interpreter.py: `program_for` hands `mode_flow_v3(data["mode"])` a mode that comes from saved state. A version 1 or 2 approval with an unknown mode would raise a raw error instead of a `Stop`. This is unlikely, because the mode was validated at approval. (no rule) (pair review)

## 06-ticket-checks (left for later)

- 1. minor feature_flow/conductor/handlers/ticket_steps.py: `_run` returns `Result(source, True)`, but `Result.line` is "the line to print". Here the field carries the failing check's source name, and the real outcome travels in `ctx["failed"]`. This works because `interpreter.walk` only reads `ran`. Give the field a comment or a clear name, so ticket 07's handlers do not read `line` as output. (no rule) (pair review)
- 2. minor feature_flow/conductor/handlers/ticket_steps.py: `_smoke` calls `smoke_command(c)` a second time after `run_smoke` already resolved it. Under an approved flow, `Smoke.run` now also calls `program_for`, which reads the pinned `flow.json` blobs at every ticket start. A pin mismatch there now raises `Stop` from the smoke guard, which it could not before. This is acceptable, but note it. (no rule) (pair review)
- 3. minor tests/py/test_guards.py: the change was needed. `Smoke.run` now goes through `interpreter.program_for`, which reads `c.all` and `c.settings.mode`, and the `Fake` had neither. No assertion changed, so the weakening concern does not apply. (no rule) (pair review)

## 08-plan-repair-and-handoff (left for later)

- 1. minor feature_flow/conductor/handlers/session_steps.py: `_plan_repair` ignores the step's `on` input (`stuck` or `gap`). A document with `on: stuck` still allows a gap repair, and `on: gap` still allows a stuck-ticket repair. The ticket describes `on` as selecting which case the step covers. Either honour `on` when `replan-prompt repair` is called, or say in the docstring that `on` is advisory. (no rule) (pair review)
- 2. minor feature_flow/conductor/handlers/session_steps.py: `_limit` writes the document's `after_tickets` into `c.per_session` as a side effect, and only the handoff guard triggers it. `gate_quick` in `workspace.py` and `batch_for` in `schedulers/batch.py` read `c.per_session`. They see the document's limit only if `SessionHandoff` ran earlier in the same process. It is the first entry of `BEFORE_TICKET`, so that holds today. The coupling is implicit, so a short comment on the ordering would help. (no rule) (pair review)

## 09-preplan-brainstorm (left for later)

- 1. minor feature_flow/cli.py: `from feature_flow.conductor import plan_steps` is a separate import line just after the `planning` import. Merge it into the neighbouring `feature_flow.conductor` imports. (no rule) (pair review)
- 2. minor feature_flow/conductor/handlers/preplan_steps.py: the `when`, `agent` and `ask_human` handlers only return None, and `ctx["command"]` is written only when the caller's ctx is a dict. Nothing outside the test reads it. This is the ticket's stated pass-through design, so I am not rating it higher. If a later ticket relies on `ctx["command"]`, it must set a dict ctx itself. (no rule) (pair review)

## 10-surfaces-v3 (left for later)

- 1. minor feature_flow/plan/block_book.py (`render_markdown`) and feature_flow/commands/blocks.py: `blocks book --markdown` with no `--version` renders the version 3 book, because `render_markdown` defaults to 3. `blocks book` with no `--version` lists the version 2 chapters, and the `--version` help says "default: 2". The generated guide therefore differs from what the default `book` call shows. Pick one default, or say in the help text that `--markdown` defaults to 3. (no rule) (pair review)
- 2. minor feature_flow/commands/block_mcp.py: the `validate` tool description still says "inline v1 flow document", though it now accepts version 3 flows. Update the wording. (no rule) (pair review)
- 3. minor feature_flow/plan/block_book.py: `page()` called with `version=None` searches the whole version 3 book, so `blocks book tester` works without `--version 3`. The docstring and the test say this is intended. It differs from `blocks get`, which needs `--version 3`. This is a design note, not a defect. (no rule) (pair review)

## 05-run-level-steps (left for later)

- 1. minor feature_flow/conductor/block_routes.py: the `_open` change is needed (a version 3 flow has no boundaries, so the old code returned a version 2 walk and crashed). It also re-verifies the approved revision's pins through `block_runtime._pinned`, so it does not bypass the trust check. It calls a private helper from another module, but other block_* modules already do. No change needed. (no rule) (pair review)
- 2. minor feature_flow/conductor/phases/test.py: the waiver of "each test must fail now" is keyed on `flow_status --next` returning 10, not on where the document placed the tester. A default-flow tester that runs when no ticket is open also skips the check. This follows the ticket's wording, and the caller cannot influence the `--next` result, so it is not exploitable. It adds one extra subprocess call per tester judgement. Consider recording the position in ctx instead. (no rule) (pair review)
- 3. minor feature_flow/conductor/handlers/run_steps.py: `lacks_gate` keeps the old Python path for the checkpoint and the base gate when the program has no such gate. This is deliberate and stops a flow from dropping `Gate:` or `FLOW_BASE_GATE` by omitting the step. A comment in the scheduler would make it clearer. (no rule) (pair review)

## 07-ticket-agents (left for later)

- 1. minor feature_flow/conductor/handlers/ticket_agents.py (`_consult`): the reactive step is recognised only by `step["id"] == "ticket-ask"`. The ticket says `from: "agent"` is the reactive ASK. A consult step with another id and `from: "agent"` is therefore handed out proactively before the review, and a step whose `from` is not "agent" but whose id is `ticket-ask` is skipped. Test `from` as well as the id. (no rule) (pair review)
- 2. minor feature_flow/conductor/handlers/ticket_agents.py (`_consult`): the `flow-` prefix strip on `role` cannot be reached. The v3 consult schema limits `role` to architect, designer and po, so the strip is code that need not exist. Drop it. (no rule) (pair review)
- 3. minor feature_flow/conductor/handlers/ticket_agents.py (`_consult`): `review_attempt` is incremented here only so `Ask.hand_out` can decrement it again. This couples the handler to that side effect, and a later change to `Ask.hand_out` will break it without a test failing. Give `Ask.hand_out` a flag instead. (no rule) (pair review)

## 11-template-equivalence (left for later)

- 1. minor tests/py/test_golden_flow.py: `recording()` drops everything after the log section, including the keys section (`KEYS_MARK`), so a difference there would go unnoticed. The ticket asks only for the calls and the log, so this is within scope. Compare the keys section too if the author wants a stricter check. (no rule) (pair review)
- 2. minor tests/py/test_golden_flow.py: the class-wide `skipUnless(find_spec("jsonschema"))` guard is the skip kind the ticket allows. It would also skip the `fix` and `explore` cases if `mode_flow_v3` does not need jsonschema. This is harmless. (no rule) (pair review)

## 12-docs-release (left for later)

- 1. minor docs/block-flow.md: the Floor bullet says `blocks validate` "names the step". The floor messages name the `for_each_ticket` step or the check id (e.g. "no path to done runs the check floor-guard for each ticket" at the tickets step's path), not the missing or moved step itself. Say "names the tickets step and the check" so the doc doesn't overstate. This is near the known refusal-message gap, but it doesn't claim the gap is fixed. (no rule) (pair review)

## 14-acceptance-fixes-1 (left for later)

- 1. minor /home/user/feature-flow-interp/feature_flow/conductor/buildchecks.py: the new early-return branch in `walk` has no direct unit test in this diff. Only the explore parity case in tests/py/test_golden_flow.py exercises it. Add a small test in tests/py/test_buildchecks.py that `walk` falls back to `pipeline` when `ticket_steps` is empty and still raises Stop when a loop's floor steps are not reached. (no rule) (pair review)
- 2. minor /home/user/feature-flow-interp/feature_flow/conductor/buildchecks.py: the guard relies on validation always requiring a ticket loop for non-explore flows, and `walk` does not check that itself. If validation changes, `walk` would quietly run the old built-in checks. Add a one-line comment saying so, or a stricter condition (the mode is explore). (no rule) (pair review)

## feature review (left for later)

- 1. minor tests/py/timings.json (tickets 01-11): the new test files have no timing entries, so shard balancing is stale - run `python3 tests/shard.py time` and commit the result. (rule: CONTRIBUTING.md: refresh timings after adding a test file) (feature review)
- 2. minor feature_flow/conductor/handlers/ticket_agents.py (ticket 07): the reactive ASK is recognised only by the id `ticket-ask`, not by `from: "agent"`. Test `from` as well, and drop the `flow-` prefix strip, which the schema makes unreachable. (no rule) (feature review)
- 3. minor feature_flow/conductor/handlers/session_steps.py (ticket 08): `_plan_repair` ignores the step's `on` input, and `_limit` sets `c.per_session` only as a side effect of the handoff guard. Honour `on` and set the limit explicitly, or document both in the code. (no rule) (feature review)
- 4. minor feature_flow/commands/blocks.py and feature_flow/plan/block_book.py (ticket 10): `blocks book --markdown` with no `--version` renders version 3, while `blocks book` with no `--version` lists version 2 and its help says "default: 2". Align the defaults. (no rule) (feature review)
- 5. minor feature_flow/conductor/buildchecks.py (ticket 14): the new fallback branch in `walk` has no direct unit test, and it relies on validation always requiring a ticket loop for non-explore flows. Add a unit test and a comment, or tighten the condition to the explore mode. (no rule) (feature review)
- 6. minor feature_flow/conductor/interpreter.py (ticket 04): `walk` re-reads the pinned blobs and recomputes the digest on every call. Cache the program for the run. (no rule) (feature review)
