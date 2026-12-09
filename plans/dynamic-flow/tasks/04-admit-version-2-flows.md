# Admit version 2 flows, keep version 2 evidence and take FLOW_AUTO

Type: task
Status: claimed
Blocked by: 01, 03
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Touches: feature_flow/conductor/block_admission.py, feature_flow/conductor/block_runtime.py, feature_flow/conductor/block_repair.py, feature_flow/conductor/block_add_check.py, feature_flow/conductor/guards.py, feature_flow/conductor/repair.py, feature_flow/infra/block_evidence.py, tests/py/test_block_admission_v2.py

`start` learns to admit a version 2 flow, and the run keeps version 2 evidence. Nothing runs at the new boundaries yet: the next tickets hang the steps admitted here on the conductor's boundaries.

**Make room first.** `feature_flow/conductor/block_runtime.py` is at 397 lines and conductor modules must stay under 400 (`tests/py/test_conductor_package.py`'s `test_ratchet`). Move the plan-repair functions (`repair_prompt`, `_repair_candidate`, `repair_check` and the helpers only they use) into `feature_flow/conductor/block_repair.py` (new), unchanged, and point their callers at it: `block_add_check.py`, `guards.py` (the call to `block_runtime.repair_prompt`) and `repair.py` (the call to `block_runtime.repair_check`). Commit the move alone, with every test still green, before any new code.

**Admission** (`block_admission.admit`, `_base_steps`, `_extra`): a flow with `version` 1 goes down today's path unchanged, with today's STOP texts. A version 2 flow:

- must match the mode as today, and keep the template intact: compare the template part with `block_ratchet.base_steps` (the same stripping as `_base_steps`, now also stripping appended root steps with `at`); a difference stops with today's `Block Flow must keep the built-in <mode> template intact`.
- with `unsafe` stops `start` with `STOP Block Flow marked unsafe cannot run: <reason>`.
- admits appended root steps with `at`: `when`, `decide`, `ask_human` and `run_check` at the four ticket boundaries, listed in `tickets.inputs.steps`; only `when` and `run_check` at `after_tickets`, listed in `build-approved.inputs.then`. Steps reached through a route (owned by a `when`, `decide` or `ask_human`) may be `run_check` (registered in the frozen `commands.md`, no `ticket` input: it runs for the ticket at hand), `review` (`scope: ticket`), `agent` (`access: read`, a role in `block_ratchet.CONSULT_ROLES`), `when`, `decide` or `ask_human`. A root `run_check` keeps version 1's rule (it names its `ticket`). Anything else stops with today's `unsupported Block Flow step <id>: ...` text, so `tests/py/test_block_execution.py`'s `command` case still passes.
- stops on an `after_review` step in a `small` flow (`STOP Block Flow step <id> hangs after review, which small mode defers to the feature review`), on a `review` whose `specialty` is not a registered reviewer specialty (built in, or in the plan's `specialties.json` at the plan revision, read with `blobs`), and on any step in an `explore` flow beyond its template.
- returns an `Admission` that also carries the boundary steps by boundary, in flow order, for the runtime.

**Evidence** (`feature_flow/infra/block_evidence.py`): `read_progress` accepts `version` 1 exactly as today, and `version` 2 with the version 1 fields plus `auto` (a boolean), `routes`, `changes` and `pending` (lists, spec.md § Interfaces, Evidence), all sharing the one sequence counter with revisions and check attempts (the sequences stay 1 to n); a version 2 revision entry may have an empty `added` list when it carries a `change` digest. Anything inconsistent raises `ValueError("invalid Block Flow evidence")` as today. `block_runtime.start` writes version 2 evidence for a version 2 flow, version 1 otherwise.

**Unattended runs.** With an active version 2 flow, `start` with `FLOW_AUTO=1` or `FLOW_DRIVER=agent` records `auto: true` in the evidence and logs `BLOCK-AUTO` once. Without a Block Flow, or with a version 1 one, nothing new is written: no state key, no log event (the golden runs must not change).

Add `tests/py/test_block_admission_v2.py` (new), driving `start` on throwaway repos as `tests/py/test_block_execution.py` does: spec.md's example flow is admitted and its evidence is version 2 with empty `routes`, `changes` and `pending`; `FLOW_AUTO=1` records `auto` and one `BLOCK-AUTO`; each refusal above stops with its text; a version 1 flow's evidence is still version 1; hand-edited version 2 evidence (a route with a repeated sequence, a change with a bad digest) is refused by `read_progress`.

## Not in this ticket

- Running anything at the boundaries, measuring facts or recording routes: the next ticket.
- `blocks progress` showing the new fields: the views' ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_admission_v2.py" -v` prints `OK`.
- `tests/py/test_block_execution.py`, `tests/py/test_golden.py` and `tests/py/test_conductor_package.py` pass unchanged (each check below prints `OK`).
- `feature_flow/conductor/block_repair.py` (new) holds `repair_check` and `block_runtime.py` no longer does (the check below prints `moved True`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_admission_v2.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_execution.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -c "import pathlib; r = pathlib.Path('feature_flow/conductor/block_repair.py').read_text(encoding='utf-8'); b = pathlib.Path('feature_flow/conductor/block_runtime.py').read_text(encoding='utf-8'); print('moved', 'def repair_check' in r and 'def repair_check' not in b)"
prints moved True
```

## Reference

- spec.md § Design (the boundaries, Evidence), § Interfaces (The version 2 flow document, Evidence), § Edge cases, § Decisions (How the conductor knows the run is unattended, Making room in the conductor)
- `feature_flow/conductor/block_admission.py` (`admit`, `_base_steps`, `_extra`, `_check`), `feature_flow/conductor/block_runtime.py` (`start`, `_save`, `_sequence`), `feature_flow/infra/block_evidence.py` (`read_progress`, `_verify_checks`), `feature_flow/plan/specialties.py` (the registry)

## Answer

