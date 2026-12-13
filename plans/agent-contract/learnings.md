# Learnings: agent-contract

Things a fresh worker would otherwise waste time rediscovering: a command that works, a
trap, a quirk of the environment. Append one or two lines, newest last, tagged with your
ticket number. Never edit or delete another line. Keep it short; a human prunes it.
- (01) `section_after` strips the trailing newlines of its result. Tests drive `verdict` through `Repo.flow` as in `tests/py/test_review_pass.py`.
- (01) tests/run.sh allows only listed stdlib imports in feature_flow/ (no `collections`): use `typing.NamedTuple`, not `namedtuple`.
- (01) round 4: a fence is closed only by a same-mark fence at least as long; an unclosed fence hides nothing.
- (02) `test_golden.py --record` takes about a minute; `test_step_context_*.py` pins scout prompt order (context, worktree, section, `ROLE:`).
- (03) The golden scrub knew only 40-hex shas; it now also scrubs `commit <12 hex>`. The conductor stops on a commit landing between a review hand-out and `next`, so a session test cannot make one.
- (03) The two failing Story 3 acceptance tests (consult-answer commit, lane verdicts) are the tester's to fix per the po; do not change phases/ask.py.
- (04) Re-pin: sed the old hash in the 4 SKILL.md files and blocks.py, then check the .claude/.agents copies with cmp against a fresh `install.py <tmp> --agent all`. test_trust_runner.py takes about 2 minutes: run it in the background.
- (06) Run unittest discover from the repo root (-s tests/py), not from tests/py: golden tests need `feature_flow` on the path. Do not `git stash` around a slow test run.
- (07) The version lives in feature_flow/__init__.py, .claude-plugin/plugin.json and the tests/run.sh --version pin; nothing else needs editing.
