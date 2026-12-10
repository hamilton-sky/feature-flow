# Admit version 2 flows, keep version 2 evidence and take FLOW_AUTO

Type: task
Status: resolved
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

**Built**: `feature_flow/conductor/block_repair.py` (new: `repair_prompt`, `_repair_candidate`, `repair_check`, moved unchanged in its own commit `1a4ff39`; `block_runtime.py` 397 -> 314 lines, callers in `block_add_check.py`, `guards.py`, `repair.py` re-pointed). `block_admission.py` (version 2 admission, `Admission.version/boundaries/routed`, `blobs` also reads `specialties.json`), `block_runtime.py` (`start` writes version 2 evidence and `auto`, `_sequence` counts routes and changes), `feature_flow/infra/block_evidence.py` (version 2 `read_progress`), `tests/py/test_block_admission_v2.py` (new, 17 tests, committed first and failing 17/17 without the code).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_block_admission_v2.py" -v`: `Ran 17 tests ... OK`.
- `test_block_execution.py` (19), `test_golden.py` (14), `test_conductor_package.py` (6): each `OK`, unchanged. Also `OK`: `test_recovery`, `test_block_progress`, `test_block_ratchet`, `test_block_floor`, `test_block_schemas_v2`, `test_layout`.
- moved check: `moved True`. Smoke (Python 3.9 parse) exit 0.
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**:
- Order for a version 2 flow: validate, mode, `unsafe` stop, template-intact stop, then any floor-only validation issue. Without this the acceptance tests' two cases fail (`test_edge_cases.py`: an unsafe flow with a changed template must say unsafe; a changed `build` reason with no `unsafe` must say "keep the built-in ... intact", but the floor layer refuses it first). A non-floor validation issue still stops first, as today.
- A root `run_check` without `at` stays a version 1 check row (`Admission.checks`, run after build or at the end). A root `run_check` with `at` keeps the same shape rule (names its ticket / feature) but goes only to `boundaries`, not `checks`, so the existing runner does not also run it.
- `Admission.boundaries` maps all five boundaries to root steps in flow order; `Admission.routed` maps id to every step reached through a route. Steps routed from an `after_tickets` root may only be `run_check` or `when`.
- `specialties.json` is read by `blobs` into `files["specialties.json"]` only when it is a regular blob (a link is ignored, as `load_specialties` ignores it) and is not compared with the worktree, so a version 1 plan behaves as before; it is parsed only when a review names a specialty.
- Evidence: `pending` entries carry no sequence (only revisions, check attempts, routes and changes share the counter). A version 2 revision may have `added: []` only with a `change` digest that matches an entry of `changes`. `FLOW_AUTO=1` or `c.driver() == "agent"`; a resumed (`FLOW_TAKEOVER=1`) start of an active version 2 run records `auto` and logs `BLOCK-AUTO` once.
- `block_runtime.before_next` imports `block_repair` inside the function (it calls `_repair_candidate`; a top-level import would be a cycle).

**Shortcuts taken**: route entries validate shape and enumerations only (`kind`, text fields, `plan_revision` known), not that `selected` is one of the step's options; the later routing ticket may tighten that. A routed step's `needs` is not constrained beyond the validator's same-scope rule.

**For later tickets**: ticket 05 and later read `admission.admit(...).boundaries[<at>]` and `.routed[<id>]`, and must allocate sequences with `block_runtime._sequence(data)` (routes and changes are counted; `pending` is not, so a `pending` `asked` field cannot be a sequence). A version 2 revision from a change must carry `change: <digest>` and have a matching `changes` entry saved in the same write. `_repair_candidate`/`repair_prompt`/`repair_check` now live in `block_repair`; repair prompt text still says "version 1 run_check" and plan repair of a version 2 flow works through the same path. Extra file: none.


## Review findings (round 1, gate (full))

gate: output in /home/user/feature-flow/.feature-flow/state/gate-dynamic-flow.log
gate: attempt output in /home/user/feature-flow/.feature-flow/state/gate-attempts/gate-dynamic-flow.log.d/tmpyg751n5e.log
gate: Test: bash tests/run.sh
gate: Test failed after 5m41s. the last lines of its output:
  ok    the Codex skill saves the review reply in .feature-flow/state/
smoke-real.sh, prepare only
  ok    --prepare builds the project without any model installed
  ok    it says no model was called
  ok    and tells a codex user what to type
  ok    the project is installed for codex only
  ok    the plan passes the ticket check
  ok    and the first ticket is the one that is ready
  ok    it is one clean commit
  ok    a folder that is not empty is refused
  ok    --prepare defaults to claude
  ok    and tells a claude user what to type
  ok    the project is installed for claude only
  ok    without RUN_REAL or --prepare nothing runs
  ok    RUN_REAL=1 without --interactive runs nothing either
  ok    an unknown FLOW_AGENT is refused
  ok    and the script itself says what is allowed
  ok    and it creates nothing
  ok    --prepare without a folder is refused
  ok    --interactive without RUN_REAL is refused
  ok    an unknown option is refused
  ok    --interactive: a session that ends without HANDOFF, DONE or STOP exits 1
  ok    and says so
  ok    and prints the recovery command
  ok    and starts no second session
  ok    the session is started as a user would type it
smoke-real.sh, the prepared demo driven through the checks
  ok    the demo drive: next hands out BUILD for 01
  ok    the demo reaches REVIEW with the checks on
  ok    and the log has GATE-PASS
  ok    and GUARD-PASS
  ok    and DONEWHEN-PASS
  ok    and TESTFIRST-PASS
  ok    after one PASS the demo gets its second REVIEW
  ok    after the second PASS it gets BUILD for 02
  ok    the demo with test and code in one commit is built again
  ok    with a test first finding
  ok    and TESTFIRST-FAIL in the log

466 passed, 1 failed

## Answer (round 1 fix)

**Review fixes**: the only finding is the gate's `466 passed, 1 failed`: `test_fast_drive.FastDrive.test_the_feature_review_stops_after_its_rounds` errored in its setup (`Repo(tickets=())` -> `git commit -qm init` in a throwaway repo exited 128), before any flow code ran. I could not reproduce it: that test alone passes, and the whole `test_fast_drive.py` passed 3 of 3 fresh runs (13 tests, `OK`). `test_fast_drive` does not touch the files this ticket changed, so I read it as a transient git failure in a throwaway repo while four shards ran side by side, and changed no code. If the gate fails the same way again, it is the environment (git/identity or load), not this ticket.

**Proof** (fresh): `test_block_admission_v2.py`, `test_block_execution.py`, `test_golden.py`, `test_conductor_package.py` each `OK`; moved check prints `moved True`. `bash tests/run.sh`: left to the conductor's gate. The Built, Decisions and Shortcuts of the first Answer stand.

## Review findings (round 2, test first)

no commit between base and HEAD changes only test files. Commit the failing test alone first, then the code. A test commit does not count when earlier commits already changed production files. If the test and the code are in one commit (or the test commit sits on top of code that is already there), recover: revert that commit, commit the test files alone, then restore the production files in a later commit (git checkout <the old commit> -- <paths>). Do not rewrite history.

## Answer (round 2 fix)

**Review fixes**: the test-first finding (the move commit `1a4ff39` changed production files before the test commit). Recovered as the finding says, without rewriting history: one commit reverted all production code to the base (`feature_flow/` back to `7b5e9b8`, test file removed), then `test(dynamic-flow): 04 failing test` adds only `tests/py/test_block_admission_v2.py` (17 of 17 fail on that tree), then this commit restores `feature_flow/` byte for byte from `b309f75`. The ticket's "commit the move alone first" step is not kept as its own earlier commit: the recovery order takes precedence, and the move is part of this restoring commit.

**Proof** (fresh): `test_block_admission_v2.py` 17 tests `OK`; `test_block_execution.py` 19 `OK`; `test_golden.py` `OK`; `test_conductor_package.py` `OK`; moved check prints `moved True`. `bash tests/run.sh`: left to the conductor's gate. The Built, Decisions and Shortcuts of the first Answer stand. Extra file: none.

## Answer (round 3, rebuild from open)

**Built**: nothing new. At `df2ad05` the tree already holds the whole ticket (`cfc0423` restored the production code after `a1a96f3`, the test-only commit). I checked the tree against the ticket and changed no code: `block_repair.py` (move), `block_admission.py` (version 2 admission), `block_runtime.py` (version 2 evidence, `auto`, `BLOCK-AUTO`), `infra/block_evidence.py` (version 2 `read_progress`), `tests/py/test_block_admission_v2.py`.

**Proof** (fresh, this session):
- `python3 -m unittest discover -s tests/py -p "test_block_admission_v2.py" -v`: `Ran 17 tests ... OK`.
- `test_block_execution.py`: 19 tests `OK`. `test_golden.py`: 14 tests `OK`. `test_conductor_package.py`: 6 tests `OK`.
- moved check: `moved True`.
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**: the earlier Answers' decisions and shortcuts stand. I did not rewrite history to change the commit order: the history between `7b5e9b8` and the test commit `a1a96f3` contains earlier production commits (`d753c3e`, `1a4ff39`) that `9c325bb` reverts; the test commit `a1a96f3` sits on a tree whose production files equal the base, so the Test command fails there.

**Shortcuts taken**: none new (see the first Answer).

**For later tickets**: see the first Answer. Extra file: none.
