# Make the acceptance tests pass, round 1

Type: task
Status: resolved
Blocked by: —
Test first: no
Level: 2
Floor: allow flow-edit
Check: none the conductor runs the acceptance tests again once every ticket is resolved

Every ticket is resolved, but the acceptance tests fail. The tester wrote them in `plans/stories/acceptance/` from spec.md before the build, so they check what the product owner asked for, not how it was built. Fix the code so they pass. You may run them with `python3 -m unittest discover -s plans/stories/acceptance -v`.

The plan lets this feature change feature-flow's own code (`01-flow-edit-level-and-stdlib-check` allows `flow-edit`), so this ticket allows that too, and nothing else: never the run state in `.feature-flow/state/`, and never `scripts/flow-trust.py`.

If you are sure a test asks for something spec.md does not say, do not work around it, and do not change the test: the floor guard fails any change under `plans/stories/acceptance/`. Add a `## Ask: po` section to this ticket that names the test, what it expects and the spec.md line it disagrees with, and stop. The product owner rules on it. A test it rules wrong is left failing here and goes back to the tester once this ticket is resolved.

## Not in this ticket

- Any file under `plans/stories/acceptance/`.

## Done when

- `python3 -m unittest discover -s plans/stories/acceptance -v` passes, apart from tests the product owner ruled wrong in this ticket.
- commands.md's Test command passes.

## The failing run

    test_a_story_of_six_tickets_fails_lint_with_3_to_5 (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_of_six_tickets_fails_lint_with_3_to_5) ... ok
    test_a_story_of_two_tickets_fails_lint_with_3_to_5 (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_of_two_tickets_fails_lint_with_3_to_5) ... ok
    test_a_story_plan_in_careful_or_fix_mode_fails_lint (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_plan_in_careful_or_fix_mode_fails_lint) ... ok
    test_a_story_plan_with_another_gate_line_fails_lint (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_plan_with_another_gate_line_fails_lint) ... ok
    test_a_story_ticket_blocked_by_a_later_ticket_fails_lint_naming_it (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_ticket_blocked_by_a_later_ticket_fails_lint_naming_it) ... ok
    test_a_story_with_a_gap_in_its_numbers_fails_lint_naming_a_ticket (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_with_a_gap_in_its_numbers_fails_lint_naming_a_ticket) ... ok
    test_a_story_with_no_depth_line_fails_lint_naming_the_ticket_and_the_story (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_story_with_no_depth_line_fails_lint_naming_the_ticket_and_the_story) ... ok
    test_a_three_ticket_story_with_a_depth_passes_lint_and_is_read_by_the_graph (test_story_1_a_plan_groups_its_tickets_into_stories_and_lint_checks_the_grouping.Story1Lint.test_a_three_ticket_story_with_a_depth_passes_lint_and_is_read_by_the_graph) ... ok
    test_a_complete_story_has_one_full_gate_and_one_done_when_run_per_ticket (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_complete_story_has_one_full_gate_and_one_done_when_run_per_ticket) ... ok
    test_a_red_full_gate_reopens_the_ticket_that_broke_it (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_red_full_gate_reopens_the_ticket_that_broke_it) ... FAIL
    test_a_story_is_one_build_line_whose_prompt_names_every_ticket_in_order (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_story_is_one_build_line_whose_prompt_names_every_ticket_in_order) ... ok
    test_a_ticket_that_fails_its_quick_check_goes_back_before_the_full_gate (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_ticket_that_fails_its_quick_check_goes_back_before_the_full_gate) ... ok
    test_each_ticket_gets_the_quick_checks_and_no_full_gate_before_the_last_is_judged (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_each_ticket_gets_the_quick_checks_and_no_full_gate_before_the_last_is_judged) ... ok
    test_two_stories_are_two_builds_and_two_full_runs (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_two_stories_are_two_builds_and_two_full_runs) ... ok
    test_a_failed_review_reopens_the_named_ticket_and_the_story_runs_its_full_test_and_review_again (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_a_failed_review_reopens_the_named_ticket_and_the_story_runs_its_full_test_and_review_again) ... ok
    test_a_failed_review_that_names_no_ticket_reopens_the_last_ticket_of_the_story (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_a_failed_review_that_names_no_ticket_reopens_the_last_ticket_of_the_story) ... ok
    test_a_level_3_ticket_is_built_alone_and_keeps_its_own_review (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_a_level_3_ticket_is_built_alone_and_keeps_its_own_review) ... ok
    test_a_passed_story_logs_story_done_with_its_depth (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_a_passed_story_logs_story_done_with_its_depth) ... ok
    test_a_story_review_that_keeps_failing_stops_the_run_for_the_user (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_a_story_review_that_keeps_failing_stops_the_run_for_the_user) ... ok
    test_light_is_one_reviewer (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_light_is_one_reviewer) ... ok
    test_lightest_is_one_reviewer_told_to_read_the_diff_only_and_run_no_command (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_lightest_is_one_reviewer_told_to_read_the_diff_only_and_run_no_command) ... ok
    test_none_has_no_story_review_and_the_next_story_builds_at_once (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_none_has_no_story_review_and_the_next_story_builds_at_once) ... ok
    test_strict_is_a_pair_review_with_two_prompts (test_story_3_the_full_test_and_the_review_run_once_per_story_at_the_depth_the_plan_sets.Story3Depth.test_strict_is_a_pair_review_with_two_prompts) ... ok
    test_a_quick_that_passes_at_the_failing_test_commit_fails_test_first (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Conductor.test_a_quick_that_passes_at_the_failing_test_commit_fails_test_first) ... ok
    test_no_matching_file_skips_quick_but_build_and_lint_still_run_and_test_does_not_replace_it (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Conductor.test_no_matching_file_skips_quick_but_build_and_lint_still_run_and_test_does_not_replace_it) ... ok
    test_test_first_falls_back_to_the_test_command_when_no_file_matches (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Conductor.test_test_first_falls_back_to_the_test_command_when_no_file_matches) ... ok
    test_test_first_runs_only_the_new_test_files_through_quick_never_the_test_command (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Conductor.test_test_first_runs_only_the_new_test_files_through_quick_never_the_test_command) ... ok
    test_the_quick_command_after_a_ticket_gets_the_changed_matching_files (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Conductor.test_the_quick_command_after_a_ticket_gets_the_changed_matching_files) ... ok
    test_a_star_in_the_glob_crosses_folders (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Fill.test_a_star_in_the_glob_crosses_folders) ... ok
    test_changed_is_replaced_with_every_changed_file_quoted_for_the_shell (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Fill.test_changed_is_replaced_with_every_changed_file_quoted_for_the_shell) ... ok
    test_changed_with_a_glob_keeps_only_the_matching_files (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Fill.test_changed_with_a_glob_keeps_only_the_matching_files) ... ok
    test_no_matching_file_gives_none (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Fill.test_no_matching_file_gives_none) ... ok
    test_shard_only_runs_every_named_file_and_nothing_else (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Shard.test_shard_only_runs_every_named_file_and_nothing_else) ... ok
    test_shard_only_runs_just_the_named_files (test_story_4_a_quick_command_names_the_files_a_ticket_changed.Story4Shard.test_shard_only_runs_just_the_named_files) ... ok
    test_a_dirty_tree_is_never_skipped_as_unchanged (test_story_5_the_gate_does_not_repeat_a_full_run_on_an_unchanged_tree.Story5Skip.test_a_dirty_tree_is_never_skipped_as_unchanged) ... ok
    test_a_failed_full_run_in_between_makes_the_next_full_run_happen (test_story_5_the_gate_does_not_repeat_a_full_run_on_an_unchanged_tree.Story5Skip.test_a_failed_full_run_in_between_makes_the_next_full_run_happen) ... ok
    test_a_new_commit_in_between_makes_the_next_full_run_happen (test_story_5_the_gate_does_not_repeat_a_full_run_on_an_unchanged_tree.Story5Skip.test_a_new_commit_in_between_makes_the_next_full_run_happen) ... ok
    test_a_second_full_run_at_the_same_clean_commit_is_skipped_and_logged (test_story_5_the_gate_does_not_repeat_a_full_run_on_an_unchanged_tree.Story5Skip.test_a_second_full_run_at_the_same_clean_commit_is_skipped_and_logged) ... ok
    test_the_reviewers_gate_note_still_says_the_whole_test_command_passed_at_that_commit (test_story_5_the_gate_does_not_repeat_a_full_run_on_an_unchanged_tree.Story5Skip.test_the_reviewers_gate_note_still_says_the_whole_test_command_passed_at_that_commit) ... ok
    test_the_testers_gate_and_the_checkpoints_gate_at_one_commit_run_the_suite_once (test_story_5_the_gate_does_not_repeat_a_full_run_on_an_unchanged_tree.Story5Skip.test_the_testers_gate_and_the_checkpoints_gate_at_one_commit_run_the_suite_once) ... ok
    test_a_flow_edit_ticket_with_no_sensitive_path_stays_level_2 (test_story_6_a_flow_edit_ticket_is_not_level_3_by_itself.Story6Level.test_a_flow_edit_ticket_with_no_sensitive_path_stays_level_2) ... ok
    test_the_same_ticket_touching_a_sensitive_path_is_level_3_and_the_one_not_touching_it_is_not (test_story_6_a_flow_edit_ticket_is_not_level_3_by_itself.Story6Level.test_the_same_ticket_touching_a_sensitive_path_is_level_3_and_the_one_not_touching_it_is_not) ... ok
    test_a_run_without_them_has_zeros (test_story_7_the_eval_counts_stories_skipped_full_runs_and_quick_checks.Story7Eval.test_a_run_without_them_has_zeros) ... ok
    test_the_summary_has_no_such_line_when_all_three_are_0 (test_story_7_the_eval_counts_stories_skipped_full_runs_and_quick_checks.Story7Eval.test_the_summary_has_no_such_line_when_all_three_are_0) ... ok
    test_the_summary_has_one_more_line_with_the_three_counts_when_any_is_above_0 (test_story_7_the_eval_counts_stories_skipped_full_runs_and_quick_checks.Story7Eval.test_the_summary_has_one_more_line_with_the_three_counts_when_any_is_above_0) ... ok
    test_totals_count_the_three_events (test_story_7_the_eval_counts_stories_skipped_full_runs_and_quick_checks.Story7Eval.test_totals_count_the_three_events) ... ok
    
    ======================================================================
    FAIL: test_a_red_full_gate_reopens_the_ticket_that_broke_it (test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.Story2Build.test_a_red_full_gate_reopens_the_ticket_that_broke_it)
    ----------------------------------------------------------------------
    Traceback (most recent call last):
      File "/home/user/feature-flow/plans/stories/acceptance/test_story_2_one_builder_builds_a_whole_story_and_only_quick_checks_run_between_its_tickets.py", line 73, in test_a_red_full_gate_reopens_the_ticket_that_broke_it
        self.assertEqual(run.count("GATE-FULL"), 1)
        ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^
    AssertionError: 3 != 1
    
    ----------------------------------------------------------------------
    Ran 55 tests in 105.880s
    
    FAILED (failures=1)

## Answer

- **Built**: no code changed.
- **Proof**: the only failing acceptance test was test_a_red_full_gate_reopens_the_ticket_that_broke_it (3 != 1 GATE-FULL). The product owner ruled it TEST WRONG (see Consulted). The run above shows 54 of 55 passing. The whole Test command is left to the conductor's gate.
- **Decisions**: option A. Blame probes keep logging GATE-FULL; the tester changes line 73.
- **Shortcuts taken**: none.
- **For later tickets**: the tester must change the assertion at line 73 of the story 2 acceptance test.

## Ask: po

Test: `test_a_red_full_gate_reopens_the_ticket_that_broke_it` (plans/stories/acceptance/test_story_2_...py line 73) expects `run.count("GATE-FULL") == 1` after a red full gate that reopens ticket 02. The run logs 3.

What I checked: the code does what spec.md says. `checkpoint.run` runs the full gate once at HEAD (red), then `blame_gate` re-runs the gate by halving at earlier ticket ends (ticket 02 end: red, ticket 01 end: green) to find "the first ticket whose end fails it" (spec.md, line ~153 and the Quick/blame design). Each of those runs is `Gate(quick=False).run`, which logs `GATE-FULL` (the only logger, buildchecks.py:71). Three tickets give 1 + 2 = 3. spec.md line 45 says "exactly one `GATE-FULL`" for a complete story, which holds for the green case (that test passes); it says nothing on the count when a red gate is blamed.

Options:
A) Keep the code, rule the test wrong (the exact count 1 does not allow the blame search); the tester changes it (for example, at least 1, or 1 plus the blame runs).
B) Say blame runs must not log `GATE-FULL` (log a different event such as `GATE-BLAME`); the code changes, and eval's full-run counts then ignore blame runs.

I recommend A.

## Consulted (po)

**Question:**

Test: `test_a_red_full_gate_reopens_the_ticket_that_broke_it` (plans/stories/acceptance/test_story_2_...py line 73) expects `run.count("GATE-FULL") == 1` after a red full gate that reopens ticket 02. The run logs 3.

What I checked: the code does what spec.md says. `checkpoint.run` runs the full gate once at HEAD (red), then `blame_gate` re-runs the gate by halving at earlier ticket ends (ticket 02 end: red, ticket 01 end: green) to find "the first ticket whose end fails it" (spec.md, line ~153 and the Quick/blame design). Each of those runs is `Gate(quick=False).run`, which logs `GATE-FULL` (the only logger, buildchecks.py:71). Three tickets give 1 + 2 = 3. spec.md line 45 says "exactly one `GATE-FULL`" for a complete story, which holds for the green case (that test passes); it says nothing on the count when a red gate is blamed.

Options:
A) Keep the code, rule the test wrong (the exact count 1 does not allow the blame search); the tester changes it (for example, at least 1, or 1 plus the blame runs).
B) Say blame runs must not log `GATE-FULL` (log a different event such as `GATE-BLAME`); the code changes, and eval's full-run counts then ignore blame runs.

I recommend A.

**Answer:**

Option A: keep the code and have the tester change the assertion.

The tester should change line 73 of `test_a_red_full_gate_reopens_the_ticket_that_broke_it` to expect the HEAD run plus the blame probes. That is `run.count("GATE-FULL") >= 1`, or 1 plus the number of probes. Blame runs keep logging `GATE-FULL`.


Spec line 45: "When the story is complete, the log has exactly one `GATE-FULL` for it and each ticket's Done when checks run once. A failure names the ticket it reopens".

The product owner ruled the test wrong: leave it failing and finish the rest. The tester changes it once this ticket is resolved.
