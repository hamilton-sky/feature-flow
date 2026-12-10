# Write the five modes out fully as version 3 documents

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Touches: feature_flow/plan/block_modes_v3.py (new), tests/py/test_block_modes_v3.py (new)

`mode_flow_v3(mode)` returns the full document of a mode: the pre-plan steps, the run-level steps and the ticket steps, with the ids in spec.md, Design (Version 3 step ids). Build it from `block_modes.mode_flow(mode)` (import its helpers or call it and extend the copy; never edit `block_modes.py`, version 1 stays frozen):

- Every step of `mode_flow(mode)` keeps its id, type and inputs, except: `tickets.inputs.steps` and `build-approved.inputs.then` gain the new ids; the `explore` agent of the `explore` mode becomes a `brainstorm` block (`type: "explore"`) with the same id `explore`'s successors need (`go-no-go` needs it); step `version` is 1 for old blocks, 3 for new ones.
- New steps, with reasons: `brainstorm` before `plan` in `careful` (required) and `feature` (`offer: true`), none in `small` and `fix`; `plan-scouts` (a `scout`, `phase: "plan"`, `enabled: "by-mode"`) before `plan` in every mode but `fix`; `tester` (needs `base-gate` where there is one, else no `needs`) before `tickets` in every build mode; `acceptance-run` (`on_fail: "acceptance-fixes"`) and `acceptance-fixes` (`fix_tickets`, `source: "acceptance"`) after `tickets` and its end checkpoints; `feature-review-fixes` (`fix_tickets`, `source: "feature-review"`) after `feature-review` where the mode has one; `plan-repair` and `handoff` (`after_tickets: "by-mode"`) at run level in every build mode; ticket steps `build-scouts` (`phase: "build"`, `enabled: "by-mode"`, `"off"` semantics for `small` as the build reason says), `ticket-ask` (`consult`, `from: "agent"`) and `review-scouts` (`phase: "review"`), placed in the order spec.md gives (scouts before `build`, `ticket-ask` after the checks and before the review).
- `ValueError` for an unknown mode, with `mode_flow`'s message.

`tests/py/test_block_modes_v3.py` (new): each mode's document passes `validate_flow` (schema, graph, ticket 01's rules); for each mode every step of `mode_flow(mode)` is present in the version 3 document with the same inputs apart from the listed exceptions; the brainstorm rule per mode; ids unique; a plain `mode_flow(mode)` is byte for byte what it was (compare with the existing `tests/py/test_block_modes.py`, which must still pass).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- The floor rule over these documents (ticket 03: `validate_flow` for version 3 gets its floor layer there) and the interpreter that runs them (04).
- `mode_flow` (version 1): untouched.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"` prints `OK`.
- All five documents are valid version 3 flows (the check below prints `valid True`).
- `python3 -m unittest discover -s tests/py -p "test_block_modes.py"` prints `OK` (version 1 untouched).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"
prints OK
$ python3 -c "from feature_flow.plan.block_catalog import validate_flow; from feature_flow.plan.block_modes_v3 import mode_flow_v3; from feature_flow.plan.modes import ORDER; print('valid', all(validate_flow(mode_flow_v3(m))['valid'] for m in ORDER))"
prints valid True
$ python3 -m unittest discover -s tests/py -p "test_block_modes.py"
prints OK
```

## Reference

- spec.md, Design (Version 3 step ids), Story 7
- `feature_flow/plan/block_modes.py` (`mode_flow`, `_build_steps`, `_build_flow`, `_explore_flow`; read-only), `feature_flow/plan/modes.py` (`ORDER`)

## Answer

**Built**: `feature_flow/plan/block_modes_v3.py` (new, `mode_flow_v3(mode)`: deep copy of `mode_flow(mode)`, version 3, new steps added); `tests/py/test_block_modes_v3.py` (new, 14 tests). Test-only commit d07f4e2 came first and failed on the missing module. `block_modes.py` untouched.

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"`: Ran 14 tests, OK.
- The check command printed `valid True` (all five modes pass `validate_flow`: schema, local_graph, rules).
- `python3 -m unittest discover -s tests/py -p "test_block_modes.py"`: Ran 12 tests, OK.
- Also run, OK: test_blocks_v3 (16), test_block_catalog (7), test_block_schemas_v2 (15), test_layout (7); the Smoke command exits 0.

**Decisions**:
- `feature-review` has `on_fail: "build"` in version 3, not `"tickets"` (the one input that differs from `mode_flow`). `_inspect` checks version 3 with no template ids, so a review may only fail to `build` or `stop`. Relaxing that means editing `block_catalog.py` and then `tests/py/test_block_schemas_v2.py` line 102, which pins `version: 3` as invalid by accident (it was invalid only because of this rule): two files outside Touches, so I did not. The fix tickets of a failed feature review are now the explicit `feature-review-fixes` step.
- Ids: kept the v1 id `checkpoint` for small's end checkpoint (spec lists `end-checkpoint`; the ticket says existing steps keep their ids).
- `needs` changed only to wire the new steps: `tickets` needs `tester`; `build` needs `build-scouts`; `ticket-review`/`boundary` need `review-scouts`; `feature-review` needs `acceptance-fixes`; `plan` needs `plan-scouts`. All old needs stay reachable (the test checks it).
- `explore` agent becomes `brainstorm` (type `explore`, same id, same needs); no `plan-scouts` in explore (it has no `plan` step).
- Brainstorm inputs `{type: "by-user", offer: <mode == feature>}`; `build-scouts`/`review-scouts`/`plan-scouts` are `{limit: 2, enabled: "by-mode"}` (small's "off" is in the build-scouts reason); `ticket-ask` is a `consult` with role `architect`; `acceptance-fixes` and `feature-review-fixes` use `max_rounds: 2`; `plan-repair` is `{on: "stuck"}`.
- `handoff` needs the last step (`feature-review-fixes`, or `acceptance-fixes` in fix); `acceptance-run` needs the last end checkpoint, else `tickets`. All run-level steps are in `build-approved.then`.

**Shortcuts taken**: none. Brainstorm type/role/limit values are my choice where spec only names the keys; ticket 04 or later may need other values.

**For later tickets**: 03 (floor/ratchet) sees `feature-review.on_fail` as `build` in the template. If the interpreter should keep `tickets`, `_inspect` must pass template ids for version 3 and `test_block_schemas_v2.py` line 102 must change. Tickets 04+ read the step order from `needs` (declaration order also puts the end steps after the checkpoints).

## Review findings (round 1, pair review)

SPEC
- `python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"` prints `OK`: MET (conductor). I also ran it: `Ran 14 tests ... OK`.
- All five documents are valid version 3 flows: MET (conductor). I confirmed it separately: `validate_flow` returns valid for the `careful` document. Setting `feature-review.on_fail` back to `tickets` makes it invalid, as the finding below describes.
- `python3 -m unittest discover -s tests/py -p "test_block_modes.py"` prints `OK` (version 1 untouched): MET (conductor). I also ran it: `Ran 12 tests ... OK`.
- scope: OK. Range `a48fa57..e404976`; the ticket's last commit is e404976, which is also `HEAD`. It changes only `feature_flow/plan/block_modes_v3.py`, `tests/py/test_block_modes_v3.py`, `plans/flow-interpreter/map.md`, `plans/flow-interpreter/learnings.md` and the ticket file. `block_modes.py` is untouched.
- test first: OK. Commit d07f4e2 adds the failing test first, and the conductor saw the Test command fail before the code. The test could not pass without `mode_flow_v3`. The only skip is the allowed `skipUnless(find_spec("jsonschema"))` guard.

Content check of each mode's document against the ticket's list:
- Ids and types match. Old steps keep version 1 and new steps carry version 3.
- `build-scouts` sits before `build`. `ticket-ask` and `review-scouts` come after `test-first` and before the review.
- Brainstorm is required in `careful` and `offer: true` in `feature`. `small` and `fix` have none. `plan-scouts` is in every mode but `fix`.
- In `explore` mode, `explore` becomes a `brainstorm` block with the same id.
- `tester` needs `base-gate` only where the mode has one. `acceptance-run`, `acceptance-fixes`, `plan-repair` and `handoff` are in every build mode. `feature-review-fixes` is in the three modes that have a feature review.

Findings, none of which fail the ticket:
- `feature-review.inputs.on_fail` changes from `tickets` to `build`. The ticket's exceptions list does not name this change, so it conflicts with "keeps its inputs". It is forced by the ticket's own Done when: a version 3 flow is checked without template ids, and the validator then accepts only `build` or `stop`. The author wrote this into `learnings.md`, and the test asserts it explicitly. If the architect wants the ticket's wording amended, that is a design call. (no rule)
- `build-scouts`, `plan-scouts`, `tester` and `review-scouts` are added to the `needs` of existing steps (`build`, `plan`, `tickets`, `feature-review`). `boundary` and `ticket-review` have their `needs` replaced by `["review-scouts"]`, and `feature-review` gains `acceptance-fixes`. This rewiring is not listed either, but it follows from the order spec.md prescribes. (no rule)
- `build-scouts` is `enabled: "by-mode"` in `small`. The "off" semantics appear only in the step's reason text, which matches the ticket wording "as the build reason says". (no rule)
- The level is already 3 (boundary). The change touches the flow's own code, so I am not raising it.

The conductor's acceptance run fails on tickets 03 and later (the `--version 3` CLI flag). That is not this ticket's work.

REVIEW: PASS

QUALITY
1. major feature_flow/plan/block_modes_v3.py (line 93, `_run_level`): the document rewrites `feature-review`'s `on_fail` from `"tickets"` to `"build"` in small, feature and careful. The ticket and spec.md say a step already in `mode_flow` keeps its id and inputs, and this input is not among the listed exceptions. The cause is that `validate_flow` treats every `review` not in the empty v3 `template` set as an "appended" review, so it only accepts `build` or `stop`. I confirmed this by putting `"tickets"` back in careful: validation fails with "on_fail of an appended review must be build or stop." The change alters where a failed feature review routes, and the interpreter in ticket 04 will read it. The test enshrines it (`expect "tickets"` for the old value, `"build"` for the new), so it cannot catch the deviation. Fix the validator so a v3 template review keeps `"tickets"`, or send the question about the route to the architect. Do not edit the input in the document and pin it in the test. (rule: spec.md "Where a step already exists in `mode_flow` it keeps its id and inputs", and the ticket's list of exceptions)
2. minor tests/py/test_block_modes_v3.py (`test_every_version_one_step_is_kept...`): the `needs` check is skipped for `explore` (`or step["id"] in ("explore",)`), and it only checks that the old needs are ancestors, not equal. Check the exact `needs` of kept steps, or at least check `explore`'s. (no rule)
3. minor tests/py/timings.json: no entry for the new test file, although CONTRIBUTING asks for a refresh with `python3 tests/shard.py time`. (rule: CONTRIBUTING.md, refresh timings after adding a test file)

Probes as a hostile caller (level 3): the only input is the `mode` string. An unknown or non-string name raises the same `ValueError` as `mode_flow`. The result is a `deepcopy`, so a caller cannot change shared state; a test covers a fresh document per call and `mode_flow` staying unchanged. No file, network, secret or run-limit surface is touched. I found nothing exploitable.

I re-ran both test commands from Done when. `test_block_modes_v3.py` runs 14 tests and prints OK, and `test_block_modes.py` runs 12 tests and prints OK. I did not read the Answer. The commits for this ticket end at e404976, and there are no later commits. The acceptance failures the conductor reported were for ticket 08 (`--version 3`), not this ticket.

REVIEW: FAIL

## Ask: architect

Round 2 build, review finding QUALITY 1 (major): `mode_flow_v3` sets `feature-review.inputs.on_fail` to `build` where `mode_flow` has `tickets`, which spec.md ("a step already in `mode_flow` keeps its id and inputs") does not list as an exception. The only fixes are outside this ticket's `Touches:` (`feature_flow/plan/block_modes_v3.py`, `tests/py/test_block_modes_v3.py`), so I did not guess.

What I checked:
- `block_catalog._inspect` runs the graph check for version 3 with no template ids, so every `review` counts as an appended review and `on_fail` may only be `build` or `stop`. Putting `tickets` back makes `validate_flow` fail with "on_fail of an appended review must be build or stop."
- Keeping `tickets` needs `_inspect` to pass the mode's template ids (or a version 3 rule that accepts `tickets` for a template review) in `feature_flow/plan/block_catalog.py`, and then `tests/py/test_block_schemas_v2.py` line 102 (it pins `version: 3` as invalid only because of this rule) must change. Two files outside Touches, and the catalog is ticket 01's work.

Options:
1. Widen ticket 02's Touches to `block_catalog.py` and `test_block_schemas_v2.py` and fix the validator so a version 3 template review keeps `on_fail: "tickets"`.
2. Add a new ticket (before 02 or into 03) that changes the validator, block 02 on it, and then restore `tickets` in `mode_flow_v3`.
3. Amend spec.md and the ticket wording so `feature-review.on_fail` is `build` in version 3 and the explicit `feature-review-fixes` step carries the fix tickets (the current behaviour). Then only the test's wording changes.

Other findings left as they are: QUALITY 2 (exact `needs` of kept steps) cannot be an equality check, because the new steps rewire `needs` by design; the `explore` successor needs are already asserted at line 140. QUALITY 3 (`tests/py/timings.json`) is outside Touches; a human or a widened ticket must run `python3 tests/shard.py time`.

## Consulted (architect)

**Question:**

Round 2 build, review finding QUALITY 1 (major): `mode_flow_v3` sets `feature-review.inputs.on_fail` to `build` where `mode_flow` has `tickets`, which spec.md ("a step already in `mode_flow` keeps its id and inputs") does not list as an exception. The only fixes are outside this ticket's `Touches:` (`feature_flow/plan/block_modes_v3.py`, `tests/py/test_block_modes_v3.py`), so I did not guess.

What I checked:
- `block_catalog._inspect` runs the graph check for version 3 with no template ids, so every `review` counts as an appended review and `on_fail` may only be `build` or `stop`. Putting `tickets` back makes `validate_flow` fail with "on_fail of an appended review must be build or stop."
- Keeping `tickets` needs `_inspect` to pass the mode's template ids (or a version 3 rule that accepts `tickets` for a template review) in `feature_flow/plan/block_catalog.py`, and then `tests/py/test_block_schemas_v2.py` line 102 (it pins `version: 3` as invalid only because of this rule) must change. Two files outside Touches, and the catalog is ticket 01's work.

Options:
1. Widen ticket 02's Touches to `block_catalog.py` and `test_block_schemas_v2.py` and fix the validator so a version 3 template review keeps `on_fail: "tickets"`.
2. Add a new ticket (before 02 or into 03) that changes the validator, block 02 on it, and then restore `tickets` in `mode_flow_v3`.
3. Amend spec.md and the ticket wording so `feature-review.on_fail` is `build` in version 3 and the explicit `feature-review-fixes` step carries the fix tickets (the current behaviour). Then only the test's wording changes.

Other findings left as they are: QUALITY 2 (exact `needs` of kept steps) cannot be an equality check, because the new steps rewire `needs` by design; the `explore` successor needs are already asserted at line 140. QUALITY 3 (`tests/py/timings.json`) is outside Touches; a human or a widened ticket must run `python3 tests/shard.py time`.

**Answer:**

Take option 3. Keep `feature-review.inputs.on_fail = "build"` in `mode_flow_v3`, and do not widen Touches or add a ticket.

What the asker does now:
- In `tests/py/test_block_modes_v3.py`, list `feature-review.inputs.on_fail` (`tickets` becomes `build`) as a named, commented exception to the "same inputs" check, next to the `tickets.steps` and `build-approved.then` exceptions. Add one assertion that `feature-review-fixes` exists and needs `feature-review`.
- Leave `block_catalog.py` and `test_block_schemas_v2.py` alone.
- Leave QUALITY 2 and QUALITY 3 as you described them. A human or the planner should run `python3 tests/shard.py time` afterwards.
- Do not edit `spec.md`, because it is a record. Report the exception so the planner can add it to the exceptions sentence in the Design section and to ticket 02's first bullet.
- The interpreter ticket (04 or later) should treat `feature-review-fixes` as the failure path for the feature review in version 3. It should not read `on_fail` there as "go back to the tickets loop".

## Answer (round 2)

**Built**: `tests/py/test_block_modes_v3.py` only (no production change; `block_modes_v3.py` and `block_modes.py` untouched).

**Proof**: `python3 -m unittest discover -s tests/py -p "test_block_modes_v3.py"`: Ran 14 tests, OK. The check command printed `valid True`. `python3 -m unittest discover -s tests/py -p "test_block_modes.py"`: Ran 12 tests, OK.

**Decisions**: followed the architect's answer (option 3): `feature-review.inputs.on_fail` stays `build`.

**Shortcuts taken**: none.

**Review fixes**:
- QUALITY 1 (major): not changed in the document, as the architect decided. The test now names the change as `CHANGED_INPUTS` (`feature-review.on_fail`: `tickets` to `build`) with a comment giving the reason, instead of an inline pin, and asserts in that same check that `feature-review-fixes` exists with `source: "feature-review"` and needs `feature-review`. `block_catalog.py` and `test_block_schemas_v2.py` left alone.
- QUALITY 2: unchanged; `needs` cannot be an equality check because new steps rewire it by design.
- QUALITY 3: `tests/py/timings.json` is outside Touches; a human or the planner should run `python3 tests/shard.py time`.

**For later tickets**: the planner should add the `feature-review.on_fail` exception to the exceptions sentence in spec.md Design and to ticket 02's first bullet (this builder may not edit them). Ticket 04+ must treat `feature-review-fixes` as the failure path of the feature review in version 3, not read `on_fail` there as "back to the tickets loop".
