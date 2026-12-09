# Add the floor layer to the validator for version 2 flows

Type: task
Status: open
Blocked by: 01, 02
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_6_*.py" -v
Touches: feature_flow/plan/block_floor.py, feature_flow/plan/block_catalog.py, tests/py/test_block_floor.py

Add `feature_flow/plan/block_floor.py` (new) with `check(flow)`, returning a list of issues `{"path", "code": "floor", "message"}` whose messages start with `floor: ` and name the step or the missing floor item, and run it from `block_catalog._inspect` for version 2 flows after the local graph passes, so `checks` becomes `["schema", "local_graph", "floor"]`. Version 1 flows are not floor-checked, and their output does not change.

The rules are spec.md § Design, The floor layer:

- **Paths to done.** A flow with no `for_each_ticket` builds nothing and has no ticket floor (the `explore` template). Otherwise enumerate the paths: each `when` both ways (`then`, and `otherwise` or nothing), each option of each `decide` and `ask_human`, the template's own branches included (for example the `small` template's `boundary` and `review-style`). On every path, per ticket: a workspace `agent` (the build) followed by `run_check` `floor-guard`, `footprint` and `test-first`; a ticket-scope `review` in the ticket's steps or a feature-scope `review` after `tickets`; and on every path to done, a `gate` whose `commands` include `Test` (or `Quick` per ticket with a `Test` gate at the end), and `ticket-acceptance` per ticket or in an end gate's `checks`. A route to `stop` ends a path without reaching done, so it never violates the floor.
- **Bounded cycles.** A `decide` or `ask_human` option that routes to `build` needs `max` on its step, and that step's `default` may not route to `build`.
- **Defaults and deciders.** Every `decide` and `ask_human` outside the mode template has a `default` that is one of its options; every `decide`'s `by` is in `block_ratchet.READ_ONLY_ROLES`.
- **Looser than the mode.** `block_ratchet.classify(mode_flow(flow["flow"]), flow)` looser or forbidden on the template part needs `unsafe` on the flow; with or without it, a missing floor item stays an issue.

Add `tests/py/test_block_floor.py` (new): the five mode templates written as version 2 flows validate with no floor issue; spec.md's example validates; and one failing flow per rule: the careful template at version 2 with `floor-guard` removed (from the steps and from `tickets.inputs.steps`, with `footprint` made to need `ticket-gate`), an appended `decide` without `default`, one with `by: "ticket-builder"`, an option routing to `build` without `max`, a `max` step whose default routes to `build`, and the careful template with its `ticket-review` `reviewers` lowered to 1 and no `unsafe` (looser) — which validates once `unsafe` is added.

## Not in this ticket

- Refusing an `unsafe` flow at `start`: admission's ticket.
- Checking proposals: `blocks propose` validates every proposed flow with `validate_flow`, so it gets this layer for free.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_floor.py" -v` prints `OK`.
- `feature-flow blocks validate` of the careful template at version 2 with `floor-guard` removed (and `footprint` needing `ticket-gate`) prints `"valid": false` and a `floor:` issue naming `floor-guard` (the check below prints `False floor: ... floor-guard`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_floor.py" -v
prints OK
$ python3 -c "from feature_flow.plan.block_modes import mode_flow; from feature_flow.plan.block_catalog import validate_flow; f = mode_flow('careful'); f['version'] = 2; f['steps'] = [s for s in f['steps'] if s['id'] != 'floor-guard']; t = next(s for s in f['steps'] if s['id'] == 'tickets'); t['inputs']['steps'].remove('floor-guard'); next(s for s in f['steps'] if s['id'] == 'footprint')['needs'] = ['ticket-gate']; r = validate_flow(f); print(r['valid'], r['checks'], [i['message'] for i in r['issues'] if i['code'] == 'floor'])"
prints False ['schema', 'local_graph', 'floor']
prints floor-guard
```

## Reference

- spec.md § Design (The floor layer), § Stories (Story 6), § Decisions (Step versions)
- `feature_flow/plan/block_modes.py` (the templates' step ids: `floor-guard`, `footprint`, `test-first`, `ticket-review`, `feature-review`, `checkpoint`, `remainder-checkpoint`, `ticket-gate`, `quick-gate`, `boundary-gate`)

## Answer

