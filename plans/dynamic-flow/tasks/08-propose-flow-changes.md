# Let a run propose a change to its own flow, sorted by the ratchet

Type: task
Status: open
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

