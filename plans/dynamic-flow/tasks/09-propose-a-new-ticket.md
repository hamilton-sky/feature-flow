# Let a proposal add a ticket, as a scope change that waits for the user's yes

Type: task
Status: open
Blocked by: 08
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_5_*.py" -v
Touches: feature_flow/conductor/block_propose.py, feature_flow/conductor/block_commit.py, feature_flow/conductor/block_admission.py, feature_flow/conductor/block_routes.py, tests/py/test_block_propose.py, tests/py/test_block_propose_tickets.py, tests/py/test_block_root_check.py

A ticket added mid-run goes through `blocks propose`, as a scope change that needs the user's yes (brief, Decided). A proposal's `tickets` maps new file names under the plan's tasks folder to their text; it may also change `flow.json` in the same proposal, and the class is the most severe of the two.

- **What a new ticket must be.** A new `NN-slug.md` whose number is the next free one (or the ones after it, for several), in the plan's tasks folder (`FLOW_TICKETS` as `block_admission._ticket_numbers` reads it). Its header parses as tickets do (`feature_flow/plan/tickets.py`) and it has no `Floor:` line. It needs no `Level:` line and no check block: spec.md (§ Edge cases) refuses a proposed ticket for a taken number, a `Floor:` line, an edit of an existing ticket, or a break of the plan *check*, and the acceptance tests propose a bare ticket (`tests/py/helpers.py:ticket_text`). The plan with it added passes the plan check (`feature_flow/plan/lint.py`'s `plan_problems` with `strict=False`, which is `flow-status.py --check`, run on a throwaway copy of the plan folder under the state folder): no cycle, no unknown blocker. Drop the `Level:` rule and set `strict=False` in `block_propose._ticket_problem`. A proposal that changes or removes an existing ticket, or breaks any of these, is forbidden: `REFUSED forbidden <digest>: <the first problem>`.
- **What happens.** A valid new ticket makes the change scope: `CHANGE scope <digest>`, `APPROVAL <digest>`, the draft written uncommitted beside the plan, and `next` stops until the user approves, in every mode, auto and agent included (as a re-plan needs the user's own yes). `propose approval=<digest>` commits the new ticket files and `flow.json` together as `plan(<feature>): adopt Block Flow change <digest12>`; it goes through the same repair bookkeeping as a flow change, and the run then picks the new ticket up in its graph order (the plan is read from the committed folder; the floor guard's plan-edit rule judges a builder's diff, and the conductor's own commit is outside it, as an add-check commit is). `discard=<digest>` removes the draft files.
- Remove the stop for proposals with tickets.
- **A root `run_check` that names no ticket** (the acceptance tests' `check_step`: `version: 1`, an `at` boundary, inputs `{"check_id": ...}` only, no `needs`, no `ticket`). Today admission refuses it (`block_admission._extra_v2` sends a root `run_check` with `at` to `_extra`, which wants `needs` and a `ticket`: `unsupported Block Flow step`), and `block_routes._Walk.root` would skip it (`inputs.get("ticket") != self.ticket`). spec.md Story 5 and § Design want the adopted check run for each ticket at that boundary, and for the feature at `after_tickets`. So: in `_extra_v2`, a `run_check` hung with `at` whose inputs are exactly `{"check_id"}` and that has a reason is admitted through `_check` (no ticket key; one that names a ticket still goes through `_extra`); in `_Walk.root`, skip a `run_check` only when it names a ticket (`"ticket" in inputs`) that is not the current one. Ticket 04's "a root run_check keeps version 1's rule" is widened, not broken: a check that names its ticket behaves as before. Add `tests/py/test_block_root_check.py` (new): admission accepts it, still refuses one with an unregistered check and one with extra inputs, and the check runs for each ticket at its boundary and once at `after_tickets`.

Add `tests/py/test_block_propose_tickets.py` (new), on throwaway repos with `scripts/flow-trust.py` copied in: a proposal adding `03-add-rate-limit.md` to a two-ticket plan waits (`CHANGE scope`), `next` stops even under `FLOW_AUTO=1`, `--approve` commits both files, and the run builds the new ticket once the tickets it is blocked by are resolved; `--discard` leaves no file behind; a taken number, a `Floor:` line, an edit of an existing ticket, and a blocker cycle are each refused as forbidden with the reason named; the evidence records each outcome.

## Not in this ticket

- Editing open tickets mid-run: plan repair (`replan-prompt repair`), unchanged.
- The MCP's `blocks_propose`: the MCP write tools' ticket.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_block_propose_tickets.py" -v` prints `OK`.
- `tests/py/test_block_propose.py` (it pinned the stop for tickets; it now pins the STOP for tickets that are not a name-to-text object), `tests/py/test_block_root_check.py` (new), `tests/py/test_block_admission_v2.py`, `tests/py/test_block_routes.py` and `tests/py/test_conductor_package.py` pass (each check below prints `OK`).
- `python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_5_*.py"` prints `OK` (the ticket's `Acceptance:` line).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_block_propose_tickets.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_propose.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_root_check.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_admission_v2.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_block_routes.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_conductor_package.py"
prints OK
```

## Reference

- spec.md § Stories (Story 5), § Design (The ratchet), § Decisions (Which plan edits a proposal may make, A stricter change without `adopt` under auto), § Edge cases (a proposed ticket)
- `feature_flow/plan/lint.py` (`plan_problems`), `feature_flow/plan/tickets.py`, `feature_flow/conductor/block_admission.py` (`_ticket_numbers`), `feature_flow/conductor/guards.py` (`check_replan`, `after_repair`)

## Answer


**Built**
- `feature_flow/conductor/block_propose.py`: removed the stop. `_read` returns `(reason, flow, tickets)` and checks `tickets` is a name-to-text object. `_ticket_problem` returns the first reason a proposal is forbidden (bad `NN-slug.md` name, an existing ticket, a taken number, no `Level:` in the first 20 lines, a `Floor:` line, numbers that are not the next free run, `Status:` not open, then the first error of `lint.plan_problems(strict=True)` on a copy of the plan folder under the state folder). `_new` hashes flow.json plus the new files, previews each file as a diff, writes the files with exclusive create and records them in `c.all["repair_tickets"]`. A valid ticket makes the class `scope` through `block_ratchet.classify(..., tickets=)`, so it waits in every mode. `_candidate` allows the drafted paths. `settle` checks the committed ticket bytes against the digest. `_answer` approve and discard check the drafted files against the digest, and discard deletes them.
- `feature_flow/conductor/block_commit.py`: `write_commit(..., extra=None)` adds new files (mode 100644) to the same commit; `recover_index(..., extra=())` excludes them. Defaults keep `block_add_check` unchanged.
- `tests/py/test_block_propose_tickets.py` (new, 12 tests). Failing-test commit: 62d7a56.
- Extra file: tests/py/test_block_propose.py - its `test_a_proposal_with_tickets_stops_for_now` pinned the removed stop; it now pins the STOP for tickets that are not a name-to-text object.

**Proof**
- `python3 -m unittest discover -s tests/py -p "test_block_propose_tickets.py" -v`: Ran 12 tests, OK.
- `... -p "test_block_propose.py"`: Ran 20 tests, OK. `... -p "test_conductor_package.py"`: Ran 6 tests, OK. (`test_block_add_check.py`, which shares block_commit: 7 tests, OK.)
- `bash tests/run.sh`: left to the conductor's gate.
- Smoke command: exit 0.

**Decisions**
- A flow equal to the current one is kept byte for byte (not re-serialised), so a tickets-only proposal commits only the ticket files.
- The new tickets are listed in `c.all["repair_tickets"]` (JSON); `clear_repair` (block_runtime, outside Touches) does not clear it, so `settle` and discard pop it themselves.
- Numbers: the new ones must be exactly max existing + 1 onward, in a row.

**Shortcuts taken**
- A proposal whose new ticket is also named by a ticket-scoped check in the same proposed flow is checked by admission against the old ticket list, so it is refused; fine until a run wants that pair in one proposal.
- The plan check runs on the whole plan: a plan whose existing tickets already fail the strict lint refuses every ticket proposal with that first error.

**For later tickets**
- The acceptance file `plans/dynamic-flow/acceptance/test_story_5_*.py` cannot pass for the scope tests under this ticket's rules: its fixture `Run.ticket` (from `ticket_text`) has no `Level:` line and no check block, and its existing ticket 01 has no check block either, so it is refused as `02-b.md has no Level: line`. I did not touch it (the floor forbids that). Five of its six tests fail now, seven failed before this ticket; the stricter/looser ones fail for `unsupported Block Flow step migration-check`, which is not this ticket's code. A human or the planner must decide whether the fixture or the ticket's Level/check rule changes.
- The skill copies and `plans/dynamic-flow/map.md` line 42 ("tickets in a proposal still stop") are now stale; skills are in `Shared:` and not in this ticket's Touches.

## Review findings (round 1, footprint check)

the build changed paths outside the ticket's `Touches:` line (feature_flow/conductor/block_propose.py feature_flow/conductor/block_commit.py tests/py/test_block_propose_tickets.py): tests/py/test_block_propose.py. tickets run side by side because their Touches do not overlap, so change only what Touches names. if the ticket cannot be done inside it, say so in the Answer and stop: the plan has to change, not the footprint. one file the ticket truly needs (a test that pins the old behaviour, a generator) may be named in the Answer as `Extra file: <path> - <why>`, when it is the only one
