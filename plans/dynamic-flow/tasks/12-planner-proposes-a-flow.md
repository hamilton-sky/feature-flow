# Teach the planner to propose a tailored flow.json and hold it to the floor in the plan check

Type: task
Status: resolved
Blocked by: 11
Test first: yes
Level: 3
Floor: allow flow-edit, skip
Acceptance: python3 -m unittest discover -s plans/dynamic-flow/acceptance -p "test_story_10_*.py" -v
Touches: guides/plan.md, guides/plan-review.md, feature_flow/plan/lint.py, tests/py/test_plan_flow_lint.py

spec.md § Stories (Story 10).

- **`guides/plan.md`.** In Step 4 (Write the files), add `flow.json` to the draft's file list as optional, and a short paragraph: when the brief asks for routes, extra reviews, decisions, consults or checks at the conductor's boundaries (or the code shows a path that needs them), write `flow.json` in the draft from `feature-flow blocks mode <the plan's mode>`, at version 2, appending steps as the book shows (`guides/flow-book.md`, new in the book's ticket, or `feature-flow blocks book`, or the MCP's `blocks_book` and `blocks_page`); prove it with `feature-flow blocks validate` and `feature-flow blocks diff` (its class must not be looser or forbidden, and the template must stay intact); name each appended step's reason in spec.md's Design; register every `run_check` it adds as a `Block check <id>:` line in `commands.md`. Without such a need, write no `flow.json`. Keep `tests/py/test_proof.py`'s `TemplateExample` passing: it parses plan.md from its first check block to the end.
- **`guides/plan-review.md`.** Under What to check: when the draft has `flow.json`, run `feature-flow blocks validate` and `blocks diff` on it, and fail the plan if it is invalid, looser or forbidden against its mode, if an appended step has no reason in the spec, or if a step routes the run in a way the brief did not ask for.
- **The plan check** (`feature_flow/plan/lint.py`, the `--lint` rules that `plan-accept` also runs): when the plan folder holds `flow.json`, read it with the same strict JSON loader as admission (duplicate keys and `NaN` refused) and run `block_catalog.validate_flow`; an invalid one is an error `flow.json: <path>: <message>` (the first issue); when jsonschema is missing, a warning `flow.json not validated: install feature-flow-cli[blocks]`. A plan without `flow.json` gets no new line.

Add `tests/py/test_plan_flow_lint.py` (new): `flow-status.py <feature> --lint` on a plan with a valid version 2 `flow.json` passes; with the floor-skipping flow (the careful template without `floor-guard`) it exits 1 with a `flow.json:` error naming `floor-guard`; with malformed JSON it exits 1 naming `flow.json`; without `flow.json` the output is what it was; `plan-accept` refuses a draft whose `flow.json` is invalid.

## Not in this ticket

- The MCP's `blocks_save_draft`: the MCP write tools' ticket.
- A new plan-review role or lens: the plan reviewer's guide only.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_plan_flow_lint.py" -v` prints `OK`.
- `tests/py/test_lint.py`, `tests/py/test_proof.py` and `tests/py/test_prompts.py` pass (each check below prints `OK`).
- `guides/plan.md` names `flow.json` and the book (the check below prints `guide True`).
- `bash tests/run.sh` passes (the gate runs it).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_plan_flow_lint.py" -v
prints OK
$ python3 -m unittest discover -s tests/py -p "test_lint.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_proof.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_prompts.py"
prints OK
$ python3 -c "import pathlib; t = pathlib.Path('guides/plan.md').read_text(encoding='utf-8'); r = pathlib.Path('guides/plan-review.md').read_text(encoding='utf-8'); print('guide', 'flow.json' in t and 'flow-book.md' in t and 'flow.json' in r)"
prints guide True
```

## Reference

- spec.md § Stories (Story 10), § Interfaces (The version 2 flow document), § Decisions (The book's single source)
- `feature_flow/plan/lint.py` (`lint`, `plan_problems`), `feature_flow/conductor/planning.py` (`plan_accept`, which runs `--lint`, read-only), `feature_flow/infra/block_evidence.py` (`unique_object`, `reject_constant`)

## Answer

**Built**: `feature_flow/plan/lint.py` (new `flow_problems`, called at the end of `lint`, so `--lint` and `plan-accept` run it; `--check` and `plan_problems(strict=False)` do not), `guides/plan.md` (Step 4 `flow.json` bullet), `guides/plan-review.md` (check 13), `tests/py/test_plan_flow_lint.py` (new, 7 tests). Failing-test commit: 883967b.

**Proof**: `test_plan_flow_lint.py` Ran 7, OK. `test_lint.py` Ran 10 OK, `test_proof.py` Ran 50 OK, `test_prompts.py` Ran 16 OK. Guide check printed `guide True`. Story 10 acceptance (`test_story_10_*.py`) Ran 4, OK. Also `test_trust_runner.py` (77) and `test_flow_plan.py` (7) OK. `bash tests/run.sh`: left to the conductor's gate.

**Decisions**: the error is one line `flow.json: <path>: <message>` with the first issue leading and up to two more joined by `; `. Reason: a floor failure's first issue is "template step tickets was changed" and only the second names `floor-guard`, and the acceptance test and the ticket's own test need `floor-guard` named on the first `flow.json:` line. Load errors (bad JSON, duplicate key, NaN, unreadable file) give `flow.json: <message>`. Missing jsonschema gives the warning `flow.json not validated: install feature-flow-cli[blocks]`. Imports of `block_catalog` and `block_evidence` are lazy inside the function.

**Shortcuts taken**: none.

**Review fixes**: round 1 (floor guard: `# noqa: F401` and `# pragma: no cover` in `tests/py/test_plan_flow_lint.py`): replaced the try/except import with `importlib.util.find_spec("jsonschema") is not None`, as the other block tests do. No suppression remains in the test or `lint.py`. Reran `test_plan_flow_lint.py` (7 OK), `test_lint.py` (10 OK), `test_proof.py` (50 OK), `test_prompts.py` (16 OK), Story 10 acceptance (4 OK), guide check `guide True`.

**For later tickets**: `plan_problems(strict=False)` (used by proposals in `block_propose.py`) does not run this check, by design.

## Review findings (round 1, floor guard)

floor guard: the diff weakens the bar instead of meeting it
suppress: tests/py/test_plan_flow_lint.py: import jsonschema  # noqa: F401
suppress: tests/py/test_plan_flow_lint.py: except ImportError:  # pragma: no cover
if a finding is intended, the ticket needs a line like: Floor: allow <category>
