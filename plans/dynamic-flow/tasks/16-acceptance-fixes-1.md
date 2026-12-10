# Make the acceptance tests pass, round 1

Type: task
Status: resolved
Blocked by: —
Test first: no
Level: 3
Floor: allow flow-edit
Touches: feature_flow/plan/block_book.py, feature_flow/commands/block_api.py, feature_flow/commands/blocks.py, feature_flow/commands/block_mcp.py, feature_flow/commands/block_mcp_schemas.py, feature_flow/conductor/block_propose.py, feature_flow/conductor/block_admission.py, feature_flow/conductor/block_routes.py, feature_flow/conductor/block_runtime.py, feature_flow/conductor/facade.py, tests/py/test_block_book.py, tests/py/test_blocks_mcp.py, tests/py/test_blocks_cli.py, tests/py/test_blocks_write.py, tests/py/test_block_propose.py, tests/py/test_block_routes.py, guides/flow-book.md
Check: none the conductor runs the acceptance tests again once every ticket is resolved

Every ticket is resolved, but the acceptance tests fail. The tester wrote them in `plans/dynamic-flow/acceptance/` from spec.md before the build, so they check what the product owner asked for, not how it was built. Fix the code so they pass. You may run them with `python3 -m unittest discover -s plans/dynamic-flow/acceptance -v`.

If you are sure a test asks for something spec.md does not say, do not work around it, and do not change the test: the floor guard fails any change under `plans/dynamic-flow/acceptance/`. Add a `## Ask: po` section to this ticket that names the test, what it expects and the spec.md line it disagrees with, and stop. The product owner rules on it. A test it rules wrong is left failing here and goes back to the tester once this ticket is resolved.

## What the first build missed

The first build (reverted) was refused by the trusted runner because this ticket had no `Floor: allow flow-edit` line and every fix is a change to feature-flow's own code under `feature_flow/`; the line is now above. It also failed `bash tests/run.sh`, so rebuild with these in mind:

- `block_book.chapters()` must return the list of chapters (the acceptance test reads `chapter["id"]`); the `{"chapters": [...]}` wrapper belongs to `block_api` (`blocks book`) and the MCP. Change `block_book.render_markdown`, `block_api` and `tests/py/test_block_book.py` (which pins the old dict) together, and keep `blocks book` and `blocks_book` printing `{"chapters": [...]}` (spec.md line 341, 346).
- Do not add a key to the run state (for example an empty `block_stop`): `tests/py/golden` lists the state keys and the acceptance ticket requires the recordings to stay as they are. Record a route to `stop` only when it happens, or outside the saved state.
- `feature_flow/conductor/facade.py` is at 299 lines and `test_conductor_package` requires under 300: put new code in `block_routes.py` or `block_runtime.py`, never grow the facade.
- Run `bash tests/run.sh` in full before reporting done, not only the acceptance tests.

## Not in this ticket

- Any file under `plans/dynamic-flow/acceptance/`.

## Done when

- `python3 -m unittest discover -s plans/dynamic-flow/acceptance -v` passes, apart from tests the product owner ruled wrong in this ticket.
- commands.md's Test command passes.

## The failing run

    ok
    test_progress_has_routes_changes_pending_and_the_current_step (test_story_9_the_user_sees_routes_and_changes.RoutesAndChangesAreVisible.test_progress_has_routes_changes_pending_and_the_current_step) ... ok
    test_replay_lists_route_and_change_events_in_sequence_order (test_story_9_the_user_sees_routes_and_changes.RoutesAndChangesAreVisible.test_replay_lists_route_and_change_events_in_sequence_order) ... ok
    test_report_has_a_block_flow_part (test_story_9_the_user_sees_routes_and_changes.RoutesAndChangesAreVisible.test_report_has_a_block_flow_part) ... ok
    test_the_flow_section_shows_decisions_changes_and_routes (test_story_9_the_user_sees_routes_and_changes.RoutesAndChangesAreVisible.test_the_flow_section_shows_decisions_changes_and_routes) ... ok
    test_version_1_evidence_shows_none_of_the_new_labels (test_story_9_the_user_sees_routes_and_changes.RoutesAndChangesAreVisible.test_version_1_evidence_shows_none_of_the_new_labels) ... ok
    
    ======================================================================
    ERROR: test_the_book_module_serves_and_renders_one_source (test_interfaces.PythonInterfaces.test_the_book_module_serves_and_renders_one_source)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow-run/plans/dynamic-flow/acceptance/test_interfaces.py", line 85, in test_the_book_module_serves_and_renders_one_source
        self.assertEqual([chapter["id"] for chapter in chapters][:2], ["reading-a-flow", "doing-work"])
                          ~~~~~~~^^^^^^
    TypeError: string indices must be integers, not 'str'
    
    ======================================================================
    FAIL: test_blocks_diff (test_edge_cases.BlocksCommands.test_blocks_diff)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow-run/plans/dynamic-flow/acceptance/test_edge_cases.py", line 272, in test_blocks_diff
        self.assertEqual(code, 2, out)
        ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^
    AssertionError: 1 != 2 : {
      "valid": false,
      "checks": [
        "schema"
      ],
      "issues": [
        {
          "path": "$.flow",
          "code": "schema",
          "message": "'not-a-mode' is not one of ['fix', 'small', 'feature', 'careful', 'explore']"
        }
      ]
    }
    
    
    ======================================================================
    FAIL: test_a_route_to_stop_ends_the_boundary_and_every_next_repeats_it (test_edge_cases.Boundaries.test_a_route_to_stop_ends_the_boundary_and_every_next_repeats_it)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow-run/plans/dynamic-flow/acceptance/test_edge_cases.py", line 123, in test_a_route_to_stop_ends_the_boundary_and_every_next_repeats_it
        self.assertEqual(code, 1, out)
        ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^
    AssertionError: 2 != 1 : 
    
    ======================================================================
    FAIL: test_an_invalid_proposal_is_refused_as_forbidden (test_edge_cases.Proposals.test_an_invalid_proposal_is_refused_as_forbidden)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow-run/plans/dynamic-flow/acceptance/test_edge_cases.py", line 187, in test_an_invalid_proposal_is_refused_as_forbidden
        self.assertRegex(out, r"(?m)^REFUSED forbidden [0-9a-f]{64}: invalid Block Flow at \S+: \S")
        ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    AssertionError: Regex didn't match: '(?m)^REFUSED forbidden [0-9a-f]{64}: invalid Block Flow at \\S+: \\S' not found in '--- a/plans/f/flow.json\n+++ b/plans/f/flow.json\n@@ -94,7 +94,6 @@\n           "smoke",\n           "build",\n           "ticket-gate",\n-          "floor-guard",\n           "footprint",\n           "done-when",\n           "ticket-acceptance",\n@@ -164,27 +163,15 @@\n       ]\n     },\n     {\n-      "id": "floor-guard",\n-      "type": "run_check",\n-      "version": 1,\n-      "inputs": {\n-        "check_id": "floor-guard"\n-      },\n-      "reason": "Protect the approved plan, tests and verification settings.",\n+      "id": "footprint",\n+      "type": "run_check",\n+      "version": 1,\n+      "inputs": {\n+        "check_id": "footprint"\n+      },\n+      "reason": "Check the diff against approved Touches paths when present.",\n       "needs": [\n         "ticket-gate"\n-      ]\n-    },\n-    {\n-      "id": "footprint",\n-      "type": "run_check",\n-      "version": 1,\n-      "inputs": {\n-        "check_id": "footprint"\n-      },\n-      "reason": "Check the diff against approved Touches paths when present.",\n-      "needs": [\n-        "floor-guard"\n       ]\n     },\n     {\nCHANGE forbidden bd3add232ee11d14add2a61fc42e5a4a54f7a33dfa50a938de439a288551789f\nREFUSED forbidden bd3add232ee11d14add2a61fc42e5a4a54f7a33dfa50a938de439a288551789f: Block Flow must keep the built-in careful template intact'
    
    ----------------------------------------------------------------------
    Ran 76 tests in 239.131s
    
    FAILED (failures=3, errors=1)

## Answer

**Built**: `feature_flow/plan/block_book.py` (`chapters()` returns the list; `render_markdown` follows), `feature_flow/commands/block_api.py` (`book()` wraps `{"chapters": ...}`; `diff` looks up the mode template before validating, so an unknown mode is `no_template`), `feature_flow/conductor/block_propose.py` (`_sort` validates the proposed flow first and refuses `invalid Block Flow at <path>: <message>`), `feature_flow/conductor/block_routes.py` + `block_runtime.py` (a route to stop saves `block_stop` in the run state, and `before_next` repeats it), `tests/py/test_block_book.py` (list shape). `guides/flow-book.md` regenerated: no diff.

**Proof**:
- `python3 -m unittest discover -s plans/dynamic-flow/acceptance`: Ran 76 tests, OK.
- `bash tests/run.sh`: 467 passed, 0 failed.

**Decisions**: `block_stop` is set only when a route to stop happens (never at start), so the golden state keys and `facade.py` (299 lines) stay as they are. It is not cleared by a later `start`; a stopped run is final until reset.

**Shortcuts taken**: the stop is not cleared by `start`/takeover. It would be worth clearing if a human should be able to resume a stopped run without a reset.

**For later tickets**: none.

