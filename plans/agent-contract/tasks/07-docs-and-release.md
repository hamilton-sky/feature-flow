# Document the agent contract and release 0.53.0

Type: task
Status: resolved
Blocked by: 04, 06
Test first: no
Level: 2
Floor: allow flow-edit
Builder: docs
Touches: docs/how-it-works.md, docs/plans-and-tickets.md, docs/releases.md, feature_flow/__init__.py, .claude-plugin/plugin.json, tests/run.sh

Write the contract down for people and ship the feature as 0.53.0 (the brief's Decided line). Check each claim against the code as it now is. spec.md is the contract.

- `docs/how-it-works.md`, section "The skill and the roles": a subsection "The agent contract". It covers the contract lines, the role table (statuses and old last lines), that `verdict` and `decide` read replies through one parser and the old last lines keep working, what happens on a disagreement or `blocked` (`RETRY`), the `## Do and don't` section every prompt carries, and that only the orchestrator runs conductor commands. Update the roles table's endings in the same section to match.
- `docs/plans-and-tickets.md`: one paragraph on the new `--lint` rule (what it rejects, that the header `Status:` and the Answer are not read), and that a "prove the bar" ticket records its results and resolves because the conductor runs the acceptance tests itself.
- `docs/releases.md`: a `## 0.53.0` entry at the top, in the existing style. Say what a user now sees: every agent prompt carries the section and ends the same way, and old endings still work. Then cover the three fixes: the `--after-build` stop, the gate note for reviewers, and the lint rule. Close by saying a plan without such ticket text runs as in 0.52.0.
- Version 0.53.0 in `feature_flow/__init__.py` and `.claude-plugin/plugin.json` (`tests/py/test_plugin.py` checks that they match). Change the pinned `feature-flow 0.52.0` in `tests/run.sh` (the `--version prints the version` line) to `feature-flow 0.53.0`.

`docs/research/` and `plans/` stay as written (dated records).

## Not in this ticket

- Any behaviour change: tickets 01 to 06.
- Running the whole suite and the acceptance tests: the acceptance ticket.

## Done when

- `feature-flow --version` prints `feature-flow 0.53.0`, and the two version files agree (the first check below prints `0.53.0`; `test_plugin.py` prints `OK`).
- `docs/releases.md` has a `## 0.53.0` entry above `## 0.52.0` (the last check prints `0.53.0`).
- `docs/how-it-works.md` has the section "The agent contract" (the third check prints `True`).

```check
# The conductor runs this block before review.
$ python3 -c "import feature_flow; print(feature_flow.__version__)"
prints 0.53.0
$ python3 -m unittest discover -s tests/py -p "test_plugin.py"
prints OK
$ python3 -c "import pathlib; print('The agent contract' in pathlib.Path('docs/how-it-works.md').read_text(encoding='utf-8'))"
prints True
$ python3 -c "import re,pathlib; print(re.findall(r'^## (0\.5[23]\.0)', pathlib.Path('docs/releases.md').read_text(encoding='utf-8'), re.M)[0])"
prints 0.53.0
```

## Reference

- spec.md § Goal, Interfaces, Migration and compatibility
- `plans/agent-context/tasks/07-book-docs-release.md` (the last release ticket; read-only)

## Answer

- **Built**: `docs/how-it-works.md` (new "The agent contract" subsection with the status and old-last-line table; roles table endings updated), `docs/plans-and-tickets.md` (one paragraph on the lint rule and prove-the-bar tickets), `docs/releases.md` (0.53.0 entry), version 0.53.0 in `feature_flow/__init__.py`, `.claude-plugin/plugin.json` and the pin in `tests/run.sh`.
- **Proof**: `python3 -c "import feature_flow; print(feature_flow.__version__)"` printed 0.53.0; `python3 -m feature_flow --version` printed `feature-flow 0.53.0`; `test_plugin.py` Ran 4 tests, OK; the how-it-works check printed True; the releases check printed 0.53.0. The whole Test command (`tests/run.sh` pin) is left to the conductor's gate.
- **Decisions**: described `RETRY <problem>` as the hand-out after a disagreement, a bad status or `blocked` (from `phases/review.py` and `phases/ask.py`). The lint paragraph sits under the existing Spec Kit section's `--lint` line, because no heading is renamed (inbound anchors).
- **Shortcuts taken**: none.
- **For later tickets**: none.

