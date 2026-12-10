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

## Review findings (round 1, pair review)

QUALITY

Reviewed d7b362b..f404252. That is the newest commit that touches the ticket. The later commit 188e517 (a map line) is not reviewed. I read the ticket as it stood at d7b362b, not its Answer. The ticket's own test file passes (13 tests, OK). I made no edits and left no files behind.

Inputs probed as a hostile caller: the old and new flow documents (step order, step ids, ownership links in tickets.inputs.steps and build-approved.inputs.then, flow, unsafe, adopt, extra fields), checks, and tickets file names.

1. major feature_flow/plan/block_ratchet.py (base_steps, classify): an ownership link appended to a built-in step is classified none.
   - What I ran: I appended a template step id to tickets.inputs.steps of the careful flow. classify returned {'class': 'none', 'changes': []}.
   - Why it happens: base_steps strips every link beyond the template prefix and records it in ownership, whether or not the id names an appended step. The ownership comparison only runs in the branch for appended steps, so a template step's ownership is never compared.
   - Effect: a proposal can attach a built-in step to a different scope, which changes when it runs, and the ratchet would adopt it with no user yes.
   - Fix: strip a link only when its child is not a template id, or report any ownership change on a template step as forbidden. Also report dangling links, which are silently dropped today.
   - (rule: spec.md § Design, The ratchet: "a template step changed ... forbidden"; "any change the table does not name" is looser.)

2. major feature_flow/plan/block_ratchet.py (classify): steps are matched only by id, so a change in step order is invisible.
   - What I ran: swapping two template steps returned none. Admission's encode(base) != encode(template["steps"]) compares in order, so the classifier and admission disagree. Moving an appended step before the template steps, or reordering appended steps, is also none.
   - Effect: a reorder of the built-in sequence passes as no change at the ratchet.
   - Fix: compare the sequence of base ids and the relative order of appended ids to the old flow. Classify a template reorder as forbidden and an appended reorder as looser.
   - (rule: spec.md § Design, The ratchet: "a template step changed" is forbidden; "any change the table does not name" is looser.)

3. minor feature_flow/plan/block_ratchet.py (_TICKET_NAME): "$" accepts a trailing newline, so "01-x.md\n" is classified as a new ticket (scope). The ticket says NN-slug.md, but the pattern allows any number of digits. Use re.fullmatch and [0-9]{2}, and reject "." and ".." slugs. (no rule; the conductor owns ticket validity, so the impact is limited.)

4. minor feature_flow/plan/block_ratchet.py (classify): a duplicate step id, such as an identical copy of a step, is classified none. validate_flow rejects duplicate ids today, so this only matters if a caller skips validation. Add a guard or a comment saying the input must be validated. (no rule)

REVIEW: FAIL

SPEC
- `python3 -m unittest discover -s tests/py -p "test_block_ratchet.py" -v` prints `OK`: MET. It ran 13 tests and printed OK.
- Adding `adopt` to the careful template is looser and taking it away is stricter: MET. The check command printed `looser stricter`.
- `bash tests/run.sh` passes: MET. The output ended "467 passed, 0 failed". The exit code printed was that of `tail`, so I am relying on that summary line.
- scope: OK. The reviewed range is d7b362b..f404252 (the ticket's own last commit). It touches only `feature_flow/plan/block_ratchet.py`, `tests/py/test_block_ratchet.py`, the ticket file and a `plans/dynamic-flow/map.md` line. Commit 188e517 (another `map.md` line) is later, so I did not review it.
- test first: OK. The new test file is the only test change, and the conductor saw the failing test before the code.

Finding (level 3, trust boundary): the classifier misses a reordering of the steps.
- Reversing the template's steps in `classify(old, new)` returns `{'class': 'none', 'changes': []}`. I ran this against `mode_flow('careful')`.
- A template step moved relative to the others is never flagged. An appended step inserted at index 0 classifies only as `stricter`.
- `classify` in `/home/user/feature-flow/feature_flow/plan/block_ratchet.py` compares steps by `id` and never by position. `block_admission` does compare position, via `steps[:base_count]` and `encode(base) == template["steps"]`.
- The ticket says any change the table does not name is looser, and a template step changed is forbidden. A reorder should not come out as `none` or `stricter`.
- `classify` is meant to gate self-approving flow edits, so a reordered template could pass as unchanged.
- Smaller: when an appended link points at a template step id, `classify` never compares `old_own` and `new_own` for it, so a change in that link is not flagged. No test covers it.
- (no rule)

LEVEL: 3

REVIEW: FAIL

## Answer (round 2)

- **Built**: `feature_flow/plan/block_ratchet.py` changed; `tests/py/test_block_ratchet.py` gained 7 tests (test-only commit 4c46c01 failed 7 of 20 first).
- **Proof**: `python3 -m unittest discover -s tests/py -p "test_block_ratchet.py" -v` ran 20 tests, `OK`. The check one-liner printed `looser stricter`. Smoke exit 0. `test_block_modes`, `test_readonly_hook`, `test_layout` print `OK`. `bash tests/run.sh` left to the conductor's gate.
- **Decisions**: `base_steps` now strips an ownership link only when its child is not a template id, so a link to a built-in step stays in the step and shows as a forbidden "template step changed". A link whose child names no step in `new` (and was not in `old`) is `looser`. Order: a reordered template is `forbidden`, reordered appended steps `looser`, an appended step before a template step `forbidden`. A duplicate step id in `new` is `forbidden`. Ticket names use `fullmatch`, `[0-9]{2}`, no newline, no dots-only slug.
- **Shortcuts taken**: none.
- **Review fixes**: findings 1 (template link) and 2 (order, also the spec review's finding) fixed with tests. 3 (ticket name pattern) fixed. 4 (duplicate id) guarded as forbidden. Dangling links are reported (looser).
- **For later tickets**: ticket 04 switching admission to `base_steps`: it now leaves a link to a template id in place, so admission's `encode(base) == template` check would reject it, which is the stricter behaviour.
