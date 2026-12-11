# Make the acceptance tests pass, round 1

Type: task
Status: resolved
Blocked by: —
Test first: no
Level: 2
Floor: allow flow-edit
Check: none the conductor runs the acceptance tests again once every ticket is resolved

Every ticket is resolved, but the acceptance tests fail. The tester wrote them in `plans/flow-interpreter/acceptance/` from spec.md before the build, so they check what the product owner asked for, not how it was built. Fix the code so they pass. You may run them with `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v`.

The plan lets this feature change feature-flow's own code (`01-v3-catalog` allows `flow-edit`), so this ticket allows that too, and nothing else: never the run state in `.feature-flow/state/`, and never `scripts/flow-trust.py`.

If you are sure a test asks for something spec.md does not say, do not work around it, and do not change the test: the floor guard fails any change under `plans/flow-interpreter/acceptance/`. Add a `## Ask: po` section to this ticket that names the test, what it expects and the spec.md line it disagrees with, and stop. The product owner rules on it. A test it rules wrong is left failing here and goes back to the tester once this ticket is resolved.

## Not in this ticket

- Any file under `plans/flow-interpreter/acceptance/`.

## Done when

- `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v` passes, apart from tests the product owner ruled wrong in this ticket.
- commands.md's Test command passes.

## The failing run

    test_the_consult_step_is_logged_where_it_ran (test_story_3_a_flow_adds_a_consult_before_review.ConsultBeforeReview.test_the_consult_step_is_logged_where_it_ran) ... ok
    test_a_failing_acceptance_run_writes_the_fix_ticket (test_story_4_the_acceptance_run_is_a_block.AcceptanceRunBlock.test_a_failing_acceptance_run_writes_the_fix_ticket) ... ok
    test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer (test_story_4_the_acceptance_run_is_a_block.AcceptanceRunBlock.test_an_acceptance_run_placed_after_a_consult_runs_after_the_answer) ... ok
    test_an_acceptance_run_placed_before_the_feature_review_runs_there (test_story_4_the_acceptance_run_is_a_block.AcceptanceRunBlock.test_an_acceptance_run_placed_before_the_feature_review_runs_there) ... ok
    test_no_acceptance_command_means_no_block_step_for_the_acceptance_run (test_story_4_the_acceptance_run_is_a_block.AcceptanceRunBlock.test_no_acceptance_command_means_no_block_step_for_the_acceptance_run) ... ok
    test_the_acceptance_run_runs_once_every_ticket_is_resolved_and_logs_the_result (test_story_4_the_acceptance_run_is_a_block.AcceptanceRunBlock.test_the_acceptance_run_runs_once_every_ticket_is_resolved_and_logs_the_result) ... ok
    test_start_admits_a_flow_that_validates_and_is_stricter (test_story_6_the_floor_cannot_be_skipped.Admission.test_start_admits_a_flow_that_validates_and_is_stricter) ... ok
    test_start_admits_a_looser_flow (test_story_6_the_floor_cannot_be_skipped.Admission.test_start_admits_a_looser_flow) ... ok
    test_start_stops_on_a_flow_that_fails_validation (test_story_6_the_floor_cannot_be_skipped.Admission.test_start_stops_on_a_flow_that_fails_validation) ... ok
    test_start_stops_on_a_flow_whose_class_is_forbidden (test_story_6_the_floor_cannot_be_skipped.Admission.test_start_stops_on_a_flow_whose_class_is_forbidden) ... ok
    test_validate_accepts_each_unchanged_template (test_story_6_the_floor_cannot_be_skipped.FloorValidation.test_validate_accepts_each_unchanged_template) ... ok
    test_validate_refuses_a_flow_that_moves_the_floor_guard_after_the_review (test_story_6_the_floor_cannot_be_skipped.FloorValidation.test_validate_refuses_a_flow_that_moves_the_floor_guard_after_the_review) ... ok
    test_validate_refuses_a_flow_that_removes_the_floor_guard (test_story_6_the_floor_cannot_be_skipped.FloorValidation.test_validate_refuses_a_flow_that_removes_the_floor_guard) ... ok
    test_validate_refuses_a_flow_that_removes_the_footprint_or_the_test_first_check (test_story_6_the_floor_cannot_be_skipped.FloorValidation.test_validate_refuses_a_flow_that_removes_the_footprint_or_the_test_first_check) ... ok
    test_adding_an_agent_step_that_may_write_is_forbidden (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_adding_an_agent_step_that_may_write_is_forbidden) ... ok
    test_an_unchanged_template_has_no_class_against_itself (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_an_unchanged_template_has_no_class_against_itself) ... ok
    test_appending_a_read_only_consult_is_stricter (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_appending_a_read_only_consult_is_stricter) ... ok
    test_appending_a_registered_check_is_stricter (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_appending_a_registered_check_is_stricter) ... ok
    test_appending_a_scout_is_stricter (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_appending_a_scout_is_stricter) ... ok
    test_moving_a_check_earlier_is_stricter (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_moving_a_check_earlier_is_stricter) ... ok
    test_moving_a_gate_later_is_looser (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_moving_a_gate_later_is_looser) ... ok
    test_moving_the_tester_is_scope (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_moving_the_tester_is_scope) ... ok
    test_removing_a_floor_step_is_forbidden (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_removing_a_floor_step_is_forbidden) ... ok
    test_reordering_a_floor_step_is_forbidden (test_story_6_the_floor_cannot_be_skipped.RatchetClasses.test_reordering_a_floor_step_is_forbidden) ... ok
    test_careful_and_explore_have_a_brainstorm_step_before_plan (test_story_7_the_brainstorm_is_a_pre_plan_block.BrainstormInTheTemplate.test_careful_and_explore_have_a_brainstorm_step_before_plan) ... ok
    test_feature_has_a_brainstorm_step_that_is_offered (test_story_7_the_brainstorm_is_a_pre_plan_block.BrainstormInTheTemplate.test_feature_has_a_brainstorm_step_that_is_offered) ... ok
    test_small_and_fix_have_no_brainstorm_step (test_story_7_the_brainstorm_is_a_pre_plan_block.BrainstormInTheTemplate.test_small_and_fix_have_no_brainstorm_step) ... ok
    test_a_features_own_flow_json_does_not_change_the_pre_plan_steps (test_story_7_the_brainstorm_is_a_pre_plan_block.PlanSteps.test_a_features_own_flow_json_does_not_change_the_pre_plan_steps) ... ok
    test_plan_steps_prints_the_pre_plan_steps_of_each_mode_in_template_order (test_story_7_the_brainstorm_is_a_pre_plan_block.PlanSteps.test_plan_steps_prints_the_pre_plan_steps_of_each_mode_in_template_order) ... ok
    test_plan_steps_starts_a_careful_plan_with_the_brainstorm_and_has_none_for_small (test_story_7_the_brainstorm_is_a_pre_plan_block.PlanSteps.test_plan_steps_starts_a_careful_plan_with_the_brainstorm_and_has_none_for_small) ... ok
    test_the_book_has_a_page_for_each_new_block (test_story_8_the_catalog_and_the_book_list_the_new_blocks.Book.test_the_book_has_a_page_for_each_new_block) ... ok
    test_the_mcp_page_tool_serves_the_same_page_as_the_cli (test_story_8_the_catalog_and_the_book_list_the_new_blocks.Book.test_the_mcp_page_tool_serves_the_same_page_as_the_cli) ... ok
    test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow (test_story_8_the_catalog_and_the_book_list_the_new_blocks.Catalog.test_get_version_3_gives_a_scaffold_that_validates_once_placed_in_a_flow) ... ok
    test_list_version_3_names_the_eight_new_blocks (test_story_8_the_catalog_and_the_book_list_the_new_blocks.Catalog.test_list_version_3_names_the_eight_new_blocks) ... ok
    
    ======================================================================
    FAIL: test_an_acceptance_run_before_the_ticket_loop_is_refused (test_edge_cases.EdgeCases.test_an_acceptance_run_before_the_ticket_loop_is_refused)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_edge_cases.py", line 74, in test_an_acceptance_run_before_the_ticket_loop_is_refused
        self.assertIn("acceptance-run", str(result["issues"]))
        ~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    AssertionError: 'acceptance-run' not found in "[{'path': '$.steps[9]', 'code': 'graph', 'message': 'An acceptance_run step needs the tickets step.'}]"
    
    ======================================================================
    FAIL: test_the_explore_template_prints_the_same_next_lines (test_story_1_existing_plans_and_the_five_templates_run_as_before.TemplateRunsLikeNoFlow.test_the_explore_template_prints_the_same_next_lines)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_1_existing_plans_and_the_five_templates_run_as_before.py", line 52, in test_the_explore_template_prints_the_same_next_lines
        self.parity("explore")
        ~~~~~~~~~~~^^^^^^^^^^^
      File "/home/user/feature-flow-interp/plans/flow-interpreter/acceptance/test_story_1_existing_plans_and_the_five_templates_run_as_before.py", line 31, in parity
        self.assertTrue(without[-1].startswith("DONE"), without)
        ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    AssertionError: False is not true : ['BUILD plans/f/tasks/01-a.md 01 <sha>', 'STOP Block Flow ticket step floor-guard was not reached']
    
    ----------------------------------------------------------------------
    Ran 56 tests in 106.830s
    
    FAILED (failures=2)

## Answer

- **Built**: `feature_flow/conductor/buildchecks.py` `walk`: when the program has no ticket steps (explore has no ticket loop), run the built-in `pipeline` checks as before this feature instead of the floor belt. `feature_flow/plan/block_rules_v3.py`: the acceptance_run issue now names the step id ("The acceptance_run step acceptance-run needs the tickets step."); spec.md's Edge cases row only says "needs `tickets`".
- **Proof**: `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v` ran 56 tests, OK. `bash tests/run.sh` 467 passed, 0 failed (includes test_interpreter_ticket belt tests).
- **Decisions**: the belt stays for any program with a ticket loop; only a program with no ticket steps falls back to `pipeline`.
- **Shortcuts taken**: none.
- **For later tickets**: none.
