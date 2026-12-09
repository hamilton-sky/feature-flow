# Add the ratchet classifier, a pure function over two flows

Type: task
Status: resolved
Blocked by: 01
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Reviewer: security
Touches: feature_flow/plan/block_ratchet.py, tests/py/test_block_ratchet.py

Add `feature_flow/plan/block_ratchet.py` (new) with `classify(old, new, *, checks=None, tickets=())`, as spec.md § Interfaces (Python) gives it, driven by one table of rules (spec.md § Design, The ratchet). It reads nothing but its arguments: no files, no git, no environment. Steps are matched by `id`; the template part of a flow is the mode template's steps (`block_modes.mode_flow(flow["flow"])`, compared as admission compares them, with appended ownership links in `tickets.inputs.steps` and `build-approved.inputs.then` stripped first). Write that stripping as `base_steps(steps, template)` in this module, with the same rule as `block_admission._base_steps` (the plan layer may not import the conductor); admission switches to it when it learns version 2.

- Module constants: `READ_ONLY_ROLES = ("ticket-reviewer", "flow-architect", "flow-designer", "flow-po", "flow-skeptic")` (who may answer a `decide`) and `CONSULT_ROLES = ("flow-architect", "flow-designer", "flow-po")` (who an appended `agent` may consult: the roles today's `ASK` lines spawn).
- Stricter: an appended `run_check` whose `check_id` is in `checks` (or `checks` is `None`); a `review` with `scope: ticket`; an `agent` with `access: read` and a role in `CONSULT_ROLES`; a `when`, a `decide` whose `by` is in `READ_ONLY_ROLES`, or an `ask_human`; removing `adopt` or `unsafe`.
- Scope: each entry of `tickets` (file name to text) that is a new `NN-slug.md`. Ticket validity (numbers, `Floor:` lines, the plan check) is checked by the conductor, not here.
- Looser: an appended step removed or changed in any field; `adopt` added; any change the table does not name.
- Forbidden: a template step changed, removed or added; `flow` changed; `unsafe` added; an appended step of another type, an `agent` with `access: workspace` or a role outside `CONSULT_ROLES`, a `decide` whose `by` is outside `READ_ONLY_ROLES`, a `run_check` whose `check_id` is not in `checks`.
- The result's `class` is the most severe change's (forbidden, looser, scope, stricter, `none`); `changes` lists each change in the order of `new`'s steps, then removals, then flow fields, then tickets, each with a one-sentence `why`. `classify(flow, flow)` is `none` with no changes; a version 1 flow and the same flow at version 2 with nothing else changed is `none`.

Add `tests/py/test_block_ratchet.py` (new): one row per table rule, each asserting the class and the `why` naming the step; the order of severity; the function does not mutate its arguments; and every role in `READ_ONLY_ROLES` has an agent file under `agents/` with the read-only hook and no `Edit` or `Write` tool (import `hook_code` from `tests/py/test_readonly_hook.py`, which `unittest discover` puts on the path).

## Not in this ticket

- Using the classifier: the floor layer, `blocks propose`, `blocks diff` and the book each call it in their own tickets.
- Checking that a flow is valid: `validate_flow`; the classifier assumes schema-valid input and treats anything it cannot match as looser.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_ratchet.py" -v` prints `OK`.
- Adding `adopt` to the careful template is looser and taking it away is stricter (the check below prints `looser stricter`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_ratchet.py" -v
prints OK
$ python3 -c "from feature_flow.plan.block_modes import mode_flow; from feature_flow.plan.block_ratchet import classify; old = mode_flow('careful'); new = dict(old, version=2, adopt='stricter'); print(classify(old, new)['class'], classify(new, old)['class'])"
prints looser stricter
```

## Reference

- spec.md § Design (The ratchet), § Interfaces (Python), § Decisions (The shape of a proposal)
- `feature_flow/conductor/block_admission.py` (`_base_steps`, read for the stripping rule), `tests/py/test_readonly_hook.py` (`hook_code`, `READ_ONLY`)

## Answer

- **Built**: `feature_flow/plan/block_ratchet.py` (new: `classify`, `base_steps`, `READ_ONLY_ROLES`, `CONSULT_ROLES`) and `tests/py/test_block_ratchet.py` (new, 13 tests). Test-only commit e9d3d4f failed on the missing module first.
- **Proof**: `python3 -m unittest discover -s tests/py -p "test_block_ratchet.py" -v` ran 13 tests, `OK`. The check one-liner printed `looser stricter`. Smoke command exit 0. `test_block_modes.py` and `test_readonly_hook.py` still print `OK`. `bash tests/run.sh` is left to the conductor's gate.
- **Decisions**: `version` is ignored, so a v1 flow and the same flow at v2 is `none`. The template comes from the old flow's `flow` mode; an unknown mode gives an empty template. A feature-scope appended `review`, an appended `agent` with an access that is neither read nor workspace, a non-`NN-slug.md` ticket name, and any unlisted top-level flow field are all `looser` (the table does not name them). Changing the links an appended step has in `tickets.steps` or `build-approved.then` is a `changed` looser. `adopt` or `unsafe` with a changed value is looser.
- **Shortcuts taken**: none.
- **For later tickets**: `base_steps` copies `block_admission._base_steps` (made tolerant of a step without `inputs`); ticket 04 should switch admission to it. `classify` assumes schema-valid input and does not check ticket text, numbers or `Floor:` lines.
