# Follow-ups: dynamic-flow

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-version-2-block-schemas (left for later)

- 1. minor tests/py/test_block_schemas_v2.py: "version_one_results_are_unchanged" only compares v1 results to fixed expectations. It never compares them to the v1 path (`validate_flow` and `explain_flow` of `mode_flow("careful")` against a copy of the old logic). It would still pass if v1 output drifted in a way the fixed shape doesn't cover - add a golden v1 `explain_flow` output, or accept as is. (no rule) (pair review)
- 2. minor feature_flow/plan/block_catalog.py `_inspect`: `flow.get("version") == 2` also matches the float 2.0, so a flow with `"version": 2.0` validates as v2. Test `isinstance(v, int) and not isinstance(v, bool)`, or leave it, since JSON schema `const` treats 2.0 as 2 as well. (no rule) (pair review)
- 3. minor tests/py/timings.json: no entry for the new test file, and CONTRIBUTING.md asks for `python3 tests/shard.py time` after adding a test file. Refresh it. (rule: CONTRIBUTING.md: after adding or slowing down a test file, refresh it with `python3 tests/shard.py time`) (pair review)
- 4. minor tests/py/test_block_schemas_v2.py: the `Version2` class uses `skipUnless(find_spec("jsonschema"))`, a dependency gate rather than a platform gate. The ticket asks for it and the v1 twin does the same, so this is noted only. (rule: CONTRIBUTING.md: tests must not skip by platform) (pair review)

## 02-ratchet-classifier (left for later)

- 1. minor feature_flow/plan/block_ratchet.py: the spec (Interfaces) limits `change` to `added|removed|changed|flow|ticket`. This code also emits `order`, `duplicate` and `link`, so a later ticket that switches on `change` (`blocks diff`, the book) will meet values the spec never lists. Either fold these into the listed values (`changed` or `flow`), or add the new values to spec.md before the consumers are built. (no rule) (pair review)
- 2. minor feature_flow/plan/block_ratchet.py: `classify` assumes schema-valid input, as the ticket says. A non-hashable step `id` (for example a list) makes `base_steps` raise `TypeError` at `ident in _CONTAINERS`. A non-hashable `check_id` does the same at `in checks` when `checks` is a set. I found no way to turn this into a class downgrade. It crashes instead of misclassifying, so the caller must run `validate_flow` first. The first ticket that wires in `blocks propose` should not skip that. (no rule) (pair review)

## 03-floor-layer (left for later)

- 1. minor feature_flow/plan/block_floor.py: `_Walk.node` has no memo, so a step owned by several parents would be walked more than once. Ownership is a tree today, so this is bounded. Add a memo if version 2 ever allows shared children. (no rule) (pair review)
- 2. minor feature_flow/plan/block_floor.py: the "`Quick` per ticket with a `Test` gate at the end" alternative is checked as "any gate with `Test` on the path". That is looser than the ticket text, but it can't be used to skip `Test` entirely. Tighten it if the spec means the gate must come last. (no rule) (pair review)

## 04-admit-version-2-flows (left for later)

- 1. minor feature_flow/conductor/block_admission.py: `_registered_specialties` reads `specialties.json` from the plan revision's blob, but `admission.pins` does not digest it. A later revision can change which specialties are registered without any flow or commands change being seen. Add `specialties.json` to the pins if a later ticket needs the registry frozen. (no rule) (pair review)
- 2. minor feature_flow/conductor/block_admission.py: the `STOP Block Flow marked unsafe cannot run: <reason>` text prints `flow["unsafe"]` as it is. A hostile flow author could put control characters or a very long string there. Cap it, or strip non-printable characters, when the STOP text is built. (no rule) (pair review)

## 05-route-by-facts (left for later)

- 1. minor feature_flow/conductor/block_routes.py (`check`, on_fail branch): a routed check that fails at `on_fail` keeps `status: "failed"` in its own `<step>@<ticket>` row. If the ticket's later attempts never route to that check again, nothing reruns it and the row stays failed. `feature_flow/pages/flow_plan.py` flags any check whose status is not `passed`, so the page and progress could report a failing check after the ticket passed. Either do not record on_fail check rows as scheduled evidence, or have the views ignore `routed` rows once their ticket has passed. (no rule) (pair review)
- 2. minor feature_flow/conductor/block_runtime.py (`routed_check` / `_run_check`): a routed check raises `Stop("Block Flow checks require a clean worktree")` when it runs at `before_build` or `on_fail` with uncommitted changes. That is a hard stop rather than the "send back with output" behaviour the ticket describes. Worth confirming that the worktree is committed at those hooks. (no rule) (pair review)
- 3. minor tests/py/test_block_routes.py:51 and tests/py/timings.json: the new `skipUnless(find_spec("jsonschema"))` is a new skip. The ticket's `Floor: allow flow-edit, skip` permits it, so it is not a defect. The new test files are not in `timings.json` yet; run `python3 tests/shard.py time`. (rule: CONTRIBUTING.md: refresh `tests/py/timings.json` after adding a test file) (pair review)

## 06-review-and-consult-targets (left for later)

- 1. minor feature_flow/conductor/block_targets.py: The docstring of `extra` refers to `park_review`, which does not exist. The function is `review`. Fix the reference. (no rule) (pair review)
- 2. minor feature_flow/conductor/block_targets.py: The `reviewers` input of a routed review is ignored. A step with `reviewers: 2` still gets one `single` pass. Either honour it, or state in the docstring that routed reviews are always single. (no rule) (pair review)

## 07-decide-and-ask-human (left for later)

- 1. minor /home/user/feature-flow-run/feature_flow/conductor/block_decide.py: an `ask_human` pick and a `decide` pick are recorded the same way. Nothing checks that the file came from the user or from the named role, so any trusted runner caller can answer for either. That matches the spec's runner-only trust model, so no change is needed here. If this should ever be stricter, add the check in a later ticket. (no rule) (pair review)
- 2. minor /home/user/feature-flow-run/feature_flow/conductor/block_decide.py: `_pick` writes `entry["invalid"]` and saves it before the stop. If a later `_record` or save fails partway through a valid pick, the state could be left half-recorded. I saw no concrete failure path, and each save is atomic. Optionally add a test for a valid pick after an invalid one. (no rule) (pair review)

## 08-propose-flow-changes (left for later)

- 1. minor `feature_flow/conductor/block_propose.py` (`_answer`): `--approve` does not refuse when `data["auto"]` is set. "With auto, never approve" is enforced only by the skill text. A change that went pending in a person-driven run, and then resumed with `FLOW_AUTO=1` or an agent driver, can be approved by the agent that is meant to be unable to. Add a check at the top of `_answer` for the approve path: if `data["auto"]` or `block_runtime._unattended(c)`, raise a Stop. `discard` can stay allowed. (no rule) (pair review)
- 2. minor `feature_flow/conductor/block_propose.py` (`settle`): `by` is derived from the class and the old flow's `adopt`, not from who approved. If an adoptable change hits a commit hook, so `write_commit` stops in `_new`, and the user then approves, the audit row says `adopted`/`script` instead of `approved`/`user`. Record `by` at the moment the commit happens, or set it from `repair_add_check_approved` provenance. (no rule) (pair review)
- 3. minor `feature_flow/conductor/block_propose.py` (`_new`): each refused proposal appends a `changes` row, with up to 4096 characters of reason, to the run state, and there is no cap. A looping agent can grow the state file without limit. Cap the rows or prune old `refused` rows. (no rule) (pair review)
- 4. minor `tests/py/timings.json`: it has no entry for the new `test_block_propose.py`. `CONTRIBUTING.md` asks for `python3 tests/shard.py time` after adding a test file. Refresh it. (rule: CONTRIBUTING.md: refresh `tests/py/timings.json` after adding a test file) (pair review)

## 09-propose-a-new-ticket (left for later)

- 1. minor feature_flow/conductor/block_propose.py (`_new`): the pending state and `repair_tickets` are saved before the ticket files are written with `open("xb")`. If the second file write fails, for example because an untracked file has the same name, the first file stays on disk. The run then keeps a pending change with no matching draft. Check that every target file is absent before saving state, or remove the files already written when a write fails. (no rule) (pair review)
- 2. minor feature_flow/conductor/block_propose.py (`_ticket_problem`): `shutil.copytree` follows symlinks in the plan folder when it builds the throwaway copy. A symlinked plan file is therefore read through the link during the check. Impact is low: the copy is local and nothing from it is printed. Pass `symlinks=True`. (no rule) (pair review)

## 11-the-book (left for later)

- 1. minor feature_flow/plan/block_book.py: `_example` assigns `source[key]` for `adopt` and `unsafe` straight into the returned flow. That value belongs to the `lru_cache`d book dict, so a caller who mutates a returned page could change the cached book. Wrap it in `deepcopy(source[key])`. (no rule) (pair review)
- 2. minor feature_flow/plan/block_book.py: `chapters()` and `page()` index `pages[ident]` and `item["example"]` directly. A malformed `book.json` would raise `KeyError` rather than a clear error. The file ships with the package, so no caller can reach this, and the tests cover every page. (no rule) (pair review)

## 12-planner-proposes-a-flow (left for later)

- 1. minor feature_flow/plan/lint.py: `flow_problems` follows a symlinked `flow.json`, so a plan folder can make the check read a file outside it. Only JSON that parses is echoed back (as schema messages), so I found no real leak. If you care, use `os.path.islink` to refuse it or `os.path.realpath` to confine the path to the plan folder. (no rule) (pair review)
- 2. minor feature_flow/plan/lint.py: the issue list is cut to the first 3. The message is still one line with the first issue leading, as the ticket asks. Nothing to change. (pair review)

## 13-show-routes-and-changes (left for later)

- 1. minor feature_flow/commands/report.py: `block_flow` calls `block_progress.collect`, which raises `ValueError` for a non-plain feature name. `eval_blocks.summary` catches it and `block_flow` doesn't, so `feature-flow report` could print a traceback after the rest of its output. A bad name would normally fail earlier, when no run log is found. Wrap the call as `eval_blocks` does, or reuse that helper. (no rule) (pair review)
- 2. minor feature_flow/commands/report.py: the route and change lines print `step`, `selected`, `by` and `class` raw from the evidence. A value with an embedded newline could forge an extra `route ...` line. Version 2 evidence is validated and sits behind the trust manifest, so this is low risk. Strip control characters, or `repr` the fields, if you want the report to be tamper-proof. (no rule) (pair review)
- 3. minor feature_flow/plan/block_progress.py: `_flow_view`'s `next_action` replaces the conductor's `waiting_for_human` next action, which the old branch kept ahead of the repair or failed-check action. A waiting decision or change is arguably the right thing to show, but a later ticket could trip over the changed precedence. Add a one-line comment saying the override is deliberate. (no rule) (pair review)

## 10-mcp-diff-pending-and-write-tools (left for later)

- 1. minor feature_flow/commands/block_mcp_write.py: `json.dumps(..., allow_nan=False)` in `propose` and `save_draft` raises an uncaught `ValueError` for `NaN` or `Infinity`, which Python's JSON parser accepts. `call_tool` catches only `BlockCommandError` and `ValidationError`. Nothing is written or run, but the caller gets a generic server error. Catch `ValueError` and raise a `BlockCommandError` instead. (no rule) (pair review)
- 2. minor feature_flow/commands/block_mcp_write.py: `_write` uses the fixed temp name `<file>.tmp`, so a pre-planted symlink at that name would be followed. That needs an attacker who can already write inside the state or draft folder. Use `O_EXCL` or `mkstemp`. (no rule) (pair review)
- 3. minor feature_flow/commands/block_mcp_write.py: the runner's stdout lines and the last 400 characters of its stderr are returned to the caller unfiltered. That is intended, since the next trust token has to come back. I saw no secret in that output. (no rule) (pair review)

## 14-docs-and-release (left for later)

- 1. minor docs/block-integrations.md: "nine read tools" is followed by "Two more read tools" (`blocks_book`, `blocks_page`). That is 11 read tools in total. A reader counting the tools will be briefly confused. Say "nine tools, plus two for the book", or give the total as eleven. (no rule) (pair review)

## 16-acceptance-fixes-1 (left for later)

- 1. minor feature_flow/commands/block_api.py: the new unknown-mode lookup in `diff()` reports code `no_template`, while `get_mode` reports the same condition as `unknown_mode`. `no_template` matches what `diff` already used and `tests/py/test_blocks_write.py` pins it, but one bad mode name can give two codes. Unify the code in a later cleanup. (no rule) (pair review)
- 2. minor feature_flow/conductor/block_runtime.py: `block_stop` is saved only when a route to `stop` happens, so the golden state keys are unchanged, as the repaired ticket requires. Nothing clears it (`clear_repair` and `start` do not touch it). That fits "every next repeats it", but restarting a stopped feature needs the state removed by hand. Note this in the docs. (no rule) (pair review)

## feature review (left for later)

- 1. minor feature_flow/conductor/block_propose.py `_answer` (ticket 08): `--approve` does not refuse when the run is unattended (auto or an agent driver). Under auto, only the skill text stops an approval. Add a check at the top of `_answer` for the approve path. (no rule) (feature review)
- 2. minor feature_flow/conductor/block_runtime.py (ticket 16): `block_stop` is never cleared, so restarting a stopped feature needs the state removed by hand. Note this in the docs, or clear it in `start`. (no rule) (feature review)
- 3. minor feature_flow/commands/block_api.py (ticket 16): `diff()` returns `no_template` for an unknown mode where `get_mode` returns `unknown_mode`. Unify the code. (no rule) (feature review)
- 4. minor feature_flow/commands/report.py (ticket 13): `block_flow` does not catch the `ValueError` that `block_progress.collect` raises for a bad feature name. Wrap it the way `eval_blocks` does. (no rule) (feature review)
- 5. minor docs/block-integrations.md (ticket 14): "nine read tools" followed by "two more" reads confusingly. Give the total as eleven. (no rule) (feature review)
- 6. minor tests/py/timings.json: no entries for the new test files. (rule: CONTRIBUTING.md: refresh `tests/py/timings.json` with `python3 tests/shard.py time` after adding a test file) (feature review)
