# Make the role files and guides end with the contract

Type: task
Status: resolved
Blocked by: 02, 03, 05
Test first: no
Level: 2
Floor: allow flow-edit
Builder: docs
Touches: agents/, .claude/agents/, .agents/flow-roles/, guides/build.md, guides/review.md, guides/review-quality.md, guides/review-single.md, guides/review-feature.md, guides/test.md, guides/plan.md, guides/plan-review.md, guides/replan.md, tests/py/test_roles_contract.py

Make the written instructions agree with the contract that tickets 02 and 03 put in every prompt (spec.md, Goal, Interfaces "Contract lines", "Role keys", "Do and don't"). The prompts already carry the generated section. This ticket removes the places where a role file or guide still gives a different ending or tells an agent to run what only the orchestrator runs.

- Each role file in `agents/` whose agent ends a reply names its contract lines in one or two sentences, in the shape spec.md gives for its role key: the builder, reviewer, tester, scout, web, consult roles, planner, plan reviewer, lens and skeptic. The reply templates in `agents/flow-scout.md` and the consult roles end with the contract lines.
- The reply template or ending paragraph of each guide in `Touches:` shows the contract lines above the old last line, and keeps the old last line, which `tests/run.sh` and `tests/py/test_prompts.py` check. Leave the review guides' `MET (conductor)` rule as it is unless the gate note's words from ticket 03 need it named, and keep the rule's meaning.
- `guides/plan.md` Step 6 reply shape: add `STATUS:` and `EVIDENCE:` above the `PLAN:` line. Keep the rule 9 and rule 14 text ticket 05 wrote.
- Refresh the copies in `.claude/agents/` and `.agents/flow-roles/` from a temporary install (`python3 install.py <temp folder> --agent all`, then copy the changed files under its `.claude/` and `.agents/` back). Never install into this repo.
- Tests in `tests/py/test_roles_contract.py` (new):
  - every role file above names `STATUS:`;
  - every guide in `Touches:` that ends an agent's reply shows `STATUS:` and still names its old last line;
  - `guides/plan.md` holds rule 14.

## Not in this ticket

- The generated section in the prompts: ticket 02. The gate note: ticket 03.
- The docs, the release note and the version: the docs and release ticket.
- The skills: they change only for the sha pin, in the after-build ticket.
- The "Local live page (Codex)" sections of `guides/plan.md` and `guides/build.md`: they stay as written (spec.md, Scope).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_roles_contract.py"` prints `OK`.
- The installed copies match a fresh install (`test_own_install.py` prints `OK`), and the read-only role hooks are unchanged (`test_readonly_hook.py` prints `OK`).
- The prompt tests pass (`test_prompts.py` prints `OK`). The golden runs pass unchanged, since they use fixture roles and guides (`test_golden*.py` prints `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_roles_contract.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_own_install.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_readonly_hook.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_prompts.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_golden*.py"
prints OK
```

## Reference

- spec.md § Interfaces, Decisions (wrap, the skills), Scope (the live-page sections stay)
- `agents/`, `guides/` (the files in `Touches:`), `tests/py/test_own_install.py`, `tests/run.sh` (the checks that name `PLAN: READY` and `PLAN-REVIEW: PASS`)

## Answer

- **Built**: contract lines (`STATUS:`, `EVIDENCE:`, `ASK:` where the role may ask) in all 13 files of `agents/`, with the old last lines kept; the reply templates of `flow-scout`, `flow-web`, the consult roles, `flow-lens` and `flow-skeptic` now end with them. Guides `build`, `review`, `review-quality`, `review-single`, `review-feature`, `test`, `plan` (Step 6, above `PLAN:`), `plan-review`, `replan`. Copies in `.claude/agents/` and `.agents/flow-roles/` refreshed from a temp install. New `tests/py/test_roles_contract.py` (4 tests).
- **Proof**: `python3 -m unittest discover -s tests/py -p "test_roles_contract.py"` OK (4 tests); `test_own_install.py` OK (2); `test_readonly_hook.py` OK (3); `test_prompts.py` OK (16); `test_golden*.py` OK (19); also `test_rules_line.py` and `test_contract_prompts.py` OK.
- **Decisions**: wrote the lines by hand in prose, shaped from `contract.ROLES` and `_lines`. Consult role templates show `STATUS: done` above `ANSWER: GIVEN`, and say `STATUS: ask` plus `ASK: user` goes with `ANSWER: USER`. The `MET (conductor)` rule is unchanged. `guides/plan.md` rules 9 and 14 are untouched.
- **Shortcuts taken**: none. The wording is not generated from `contract.py`, so a change to a role's statuses there needs the files edited by hand; the new test only checks that `STATUS:` and `EVIDENCE:` are named.
- **For later tickets**: none.

