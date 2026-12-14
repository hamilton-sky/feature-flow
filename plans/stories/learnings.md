(01) tests/run.sh's stdlib import check is now `python3 tests/stdlib_imports.py feature_flow packages/forkboard/forkboard` (ast, top-level only): docstring lines starting with import/from are fine. Workspace level methods are class attributes bound to levelcalc functions.
(02) A gate called without `changed` (batch.py, lane.py) skips a placeholder Quick; Gate.run's step order is Build, Test/Quick, Lint.
(03) The tester's gate now logs GATE-FULL/GATE-PASS too, and a green run leaves `gate_green` in the state: goldens carry both. eval_counts.line gets the whole totals dict, so it must read only its own keys.
(03) A full run that passed on a dirty tree must not leave gate_green: gateskip.record checks git.changes itself, so buildchecks.py needs no extra lines.
(04) tests/py/test_lint.py-style helper that rewrites commands.md loses earlier lines: accumulate extra lines when a test calls it twice.
(05) A story's tickets are judged on their own commits, so a file outside the ticket's Touches fails the footprint before any full run: test fixtures must put the file that breaks Test inside the ticket's folder.
(06) `verdict` only records; judge (and so STORY-DONE) runs at the next `next`, so STORY-DONE is logged at record time for acceptance tests that read the log right after verdict. A test class borrowing test_story_drive's fixture builds `base.StoryDrive("setup")` instead of subclassing, or discovery reruns its tests.
(06) STORY-DONE is logged by stories.passed at judge time (the next after a pass verdict), so a pass judge discards logs none; tests read the log after next.
(07) `python3 install.py <tmp> --agent all` then diff -r against .claude/skills and .agents/skills proves the installed copies; .agents comes from adapters/codex, not skills/.
(08) tests/run.sh takes about 13 minutes; run it in the background and poll the output file.
