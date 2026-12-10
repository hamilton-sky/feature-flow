# Let a run propose a change to its own flow, sorted by the ratchet

Type: task
Status: resolved
Blocked by: 02, 04, 07
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Touches: feature_flow/conductor/block_propose.py, feature_flow/conductor/block_commit.py, feature_flow/conductor/block_add_check.py, feature_flow/conductor/block_runtime.py, feature_flow/cli.py, feature_flow/commands/blocks.py, skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, tests/py/test_block_propose.py

`blocks propose` generalises `blocks add-check` to any change of `flow.json` (spec.md § Interfaces, Conductor commands and `feature-flow blocks` CLI; § Design, The ratchet).

- **Share the machinery.** Move the draft, diff, commit, signing, index sync and recovery helpers of `feature_flow/conductor/block_add_check.py` (`_write_draft`, `_draft_diff`, `_commit_signing`, the commit part of `_write_commit`, `_sync_index`, `_recover_index`) into `feature_flow/conductor/block_commit.py` (new) and import them back, so `blocks add-check` behaves exactly as before and `tests/py/test_block_execution.py` (which imports `_sync_index` from `block_add_check`) passes unchanged. Commit the move alone first.
- **The conductor command** `propose <file>|approval=<digest>|discard=<digest>` (add it to `feature_flow/cli.py`'s `COMMANDS`, `RUNNER_ONLY`, `ARGS` and usage), in `feature_flow/conductor/block_propose.py` (new). It takes the same preconditions as `add_check` (an active Block Flow, the session's owner, no busy lane, a phase of `""`, `build` or `ask`, no checkout to restore, no other repair pending), and its draft, approval and commit go through the same repair bookkeeping (`repair_sha` and what `after_repair` does with it), so a ticket in progress is re-based on the new plan revision as after an add-check. The proposal file is `{"reason", "flow", "tickets"}` (at most 256 KiB, read with the same strict JSON loader as `flow.json`). Validate the proposed flow (`validate_flow`, floor included) and admit it as `start` would (`block_admission.admit` on the draft, as `block_add_check._check_draft` does), then classify it against the approved flow with `block_ratchet.classify`, passing the check ids registered in the frozen `commands.md`. The digest is the SHA-256 of the exact bytes that would be committed (each path and its content) and the reason. Print the unified diff, then `CHANGE <class> <digest>`, then:
  - stricter and the approved flow says `adopt: stricter`: commit `flow.json` as `plan(<feature>): adopt Block Flow change <digest12>`, record the change (`outcome` `adopted`, `by` `script`) and a revision, print `ADOPTED stricter <digest>`, exit 0;
  - forbidden (an invalid flow included, its first issue as the reason), looser under auto, or stricter under auto without `adopt`: record it (`refused`), print `REFUSED <class> <digest>: <why>`, exit 1, and leave the run on the flow it had;
  - otherwise: write the draft into the plan folder uncommitted as add-check does, record it (`pending`), print `APPROVAL <digest>`, exit 0. While it waits, `next` exits 1 with `STOP a Block Flow change <digest12> (<class>) waits for the user's yes: feature-flow blocks propose <feature> --approve <digest> or --discard <digest>`, and a second proposal stops with `STOP a Block Flow change <digest12> is already waiting`.
  - `approval=<digest>` with the waiting digest commits it (`approved`, `by` `user`) and prints `COMMITTED Block Flow change <digest>`; `discard=<digest>` restores the files (`discarded`) and prints `DISCARDED Block Flow change <digest>`; any other digest stops and changes nothing. Every outcome logs `BLOCK-CHANGE-<CLASS> <digest12> <outcome>`.
  - In this ticket, a proposal with `tickets` stops with `STOP Block Flow proposals cannot add tickets yet`; the next ticket replaces that.
- **The CLI** in `feature_flow/commands/blocks.py`: `blocks propose FEATURE FILE`, `--approve DIGEST`, `--discard DIGEST`, with the same checks as `_add_check` (a plain feature, the top of the worktree, the trusted runner, `FLOW_SESSION` and `FLOW_TRUST`) and the same runner call (`_trusted_check`); no interactive prompt: it prints the runner's lines.
- **The skill**, in both sources and their installed twins (byte-for-byte copies, the runner pin unchanged): when the session or a role thinks the flow should change mid-run, write the proposal file and run `blocks propose`; on `APPROVAL`, show the user the diff and the class and, on their own yes, run `--approve <digest>` (with `auto`, never approve: leave it waiting and report); never approve a change the user did not see.

Add `tests/py/test_block_propose.py` (new), on throwaway repos with `scripts/flow-trust.py` copied in, as `tests/py/test_block_execution.py` drives `blocks add-check`: a stricter proposal under `adopt: stricter` is adopted and the next ticket runs the new check; without `adopt` it waits, `next` stops, `--approve` commits and the run goes on; under `FLOW_AUTO=1` a looser one (removing an appended step) is refused and the run goes on; a forbidden one (an appended `command` step, an edited template step, an unregistered check) is refused in every mode; a wrong digest changes nothing; `blocks add-check`'s tests still pass.

## Not in this ticket

- Adding tickets through a proposal: the next ticket.
- The MCP's `blocks_propose`: the MCP write tools' ticket.
- Approving on the page: not in scope (spec.md § Scope).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_propose.py" -v` prints `OK`.
- `tests/py/test_block_execution.py` and `tests/py/test_conductor_package.py` pass unchanged (each check below prints `OK`).
- The CLI knows the command (the check below prints `propose True`), and each installed skill copy equals its source (`copies True`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_propose.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_execution.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
$ python3 -c "from feature_flow import cli; print('propose', 'propose' in cli.COMMANDS and 'propose' in cli.RUNNER_ONLY)"
prints propose True
$ python3 -c "import pathlib; r = lambda p: pathlib.Path(p).read_bytes(); print('copies', r('skills/feature-flow/SKILL.md') == r('.claude/skills/feature-flow/SKILL.md') and r('adapters/codex/feature-flow/SKILL.md') == r('.agents/skills/feature-flow/SKILL.md'))"
prints copies True
```

## Reference

- spec.md § Stories (Story 5), § Design (The ratchet), § Interfaces, § Decisions (The shape of a proposal, A stricter change without `adopt` under auto, Sharing the add-check machinery), § Edge cases
- `feature_flow/conductor/block_add_check.py` (`add_check`, `_check_draft`, `_write_draft`, `_write_commit`, `_discard`), `feature_flow/commands/blocks.py` (`_add_check`, `_trusted_check`), `docs/block-flow.md` (how add-check is documented)

## Answer

**Built**
- `feature_flow/conductor/block_commit.py` (new, own commit): `write_draft`, `draft_diff`, `commit_signing`, `write_commit(c, message, ...)`, `sync_index`, `recover_index` and `discard(c, data, label, ...)`, moved out of `block_add_check.py`, which imports them back (`_sync_index` stays importable from it). `discard` moved too (the ticket's list did not name it; propose needs it) and takes the label of the `DISCARDED` line.
- `feature_flow/conductor/block_propose.py` (new): `propose(c, file | approval=, discard=)`, `settle`, `Refused`, `change_digest`.
- `feature_flow/cli.py`: `propose` in `COMMANDS`, `ARGS`, `WANTS`, `RUNNER_ONLY`, usage; `Refused` prints its lines and exits 1.
- `feature_flow/conductor/block_runtime.py`: `before_next` hands a `propose:` repair to `block_propose.settle` (4 lines).
- `feature_flow/commands/blocks.py`: `blocks propose FEATURE FILE | --approve D | --discard D` (`_propose`, same checks and `_trusted_check` as add-check; the file is passed as an absolute path so it can never read as `approval=`).
- The four skill copies: one sentence added to the `DECIDE` bullet (proposal file, the outputs, never approve a change the user did not see, never approve under `auto`). Runner pin unchanged, copies byte equal.
- `tests/py/test_block_propose.py`: 20 tests. The test-only commit came first and failed on the unknown command; later edits to it only swapped the appended check for a `when` plus routed check (see Decisions).

**Proof**
- `python3 -m unittest discover -s tests/py -p "test_block_propose.py" -v`: `Ran 20 tests ... OK`.
- `test_block_execution.py` (unchanged): `Ran 19 tests ... OK`. `test_conductor_package.py`: `Ran 6 tests ... OK` (block_propose 263 lines, block_runtime 364).
- CLI check printed `propose True`; copies check printed `copies True`.
- Also run and OK: `test_blocks_cli` (7), `test_layout` (7), `test_skill_trust` (10), `test_block_ratchet` (20), `test_trust_runner` (77), `test_install` (28), and the Smoke command (exit 0).
- `bash tests/run.sh`: left to the conductor's gate.

**Decisions**
- A pending change reuses add-check's repair bookkeeping: `repair_sha`, `repair_plan`, `repair_flow_verified` and the `repair_add_check_*` keys, with `repair_add_check` = `propose:<digest>` (not a legal check id, so add-check refuses with "another repair is pending" and the reverse). The approval digest is the change digest; the flow-file digest is kept in `repair_flow_verified`.
- The revision is recorded at once on approve/adopt (`settle`), not on the next `next`; `before_next` calls `settle` too, so an interrupted approval finishes on `next`, and an unapproved one stops with the ticket's STOP line. `settle` needs no `c.next()`: after_repair does nothing once `repair_sha` is cleared.
- `block_repair._repair_candidate` insists on a new check and `block_repair.py` is outside Touches, so `block_propose._candidate` repeats its baseline checks (flow.json only changes, ancestor, pins) without that rule. A change that adds no check records a revision with `added: []` and `change: <digest>` (the evidence schema already allows it).
- `changes` rows: `pending` is written when the draft is, then updated in place to `adopted`/`approved`/`discarded`; `refused` is written alone. `summary` is the proposal's reason. `pending` (the evidence list of decisions) is not used for the change: `block_decide.wait` reads every entry as a decision.
- Anything `admit` stops on for the proposed bytes (invalid, floor, unsafe, template edited, unregistered check, unsupported step) is `REFUSED forbidden` with its message; a flow that is not version 2 is forbidden too. Unattended = `data["auto"]` or `FLOW_AUTO`/agent driver now. A change that drops or reorders a scheduled check stops (`STOP a Block Flow change cannot drop or reorder a check the run already schedules`) at approval time because the evidence keeps one row per check. A proposal that changes nothing stops, unrecorded.
- My tests append a `when` hung at `after_build` plus a routed `run_check`, not a bare `run_check` with `at`: see For later tickets.

**Shortcuts taken**
- The proposal file is read from a path in the worktree's cwd; inside the repo it makes the worktree dirty and propose stops. The skill says to write it outside.
- A hardware crash between `repair_prompt` and the draft write leaves a pending row with no draft; `--discard <digest>` clears it. Not automated.
- Duplicated baseline checks in `_candidate` (above): worth merging into `block_repair` when that file is open to change.

**For later tickets**
- Ticket 09 (tickets in a proposal): replace the `STOP Block Flow proposals cannot add tickets yet` line in `block_propose._read`; the digest helper already takes a path-to-bytes map, `_candidate` limits changes to flow.json (extend its allowed set and `write_commit`/`discard`, which handle one path today), and the `scope` class already waits even under auto.
- Acceptance story 5 (`plans/dynamic-flow/acceptance/test_story_5_*`) uses `s.check_step`, a `run_check` with `at: after_build` and no `ticket`. `block_admission._extra_v2` sends that to `_extra`, which wants `ticket` and `needs: ["build"]`, so `start` itself stops with `unsupported Block Flow step migration-check`. That is admission (ticket 04/05), not propose; `test_a_stricter_proposal_is_adopted_at_once` and the looser/forbidden-with-floor cases cannot pass until admission accepts it (or the acceptance step changes). The ticket cases in that file wait for 09. I did not touch either.
- Views (blocks progress/replay/report/Flow tab): a waiting change is the `changes` row with outcome `pending`; its digest is also in `repair_add_check` after `propose:`.
- `docs/block-flow.md` has no `propose` section yet (not in Touches).

