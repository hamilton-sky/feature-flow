# Document the interpreter and release 0.51.0

Type: task
Status: resolved
Blocked by: 09, 10
Test first: no
Level: 3
Floor: allow flow-edit, skip
Touches: docs/block-flow.md, docs/block-flow-lifecycle.md, docs/modes.md, docs/commands-and-settings.md, docs/limits.md, docs/releases.md, README.md, feature_flow/command.py, feature_flow/__init__.py, .claude-plugin/plugin.json, tests/run.sh

Docs follow the code as it now is; check each claim against it (spec.md is the contract). Level 3 because `feature_flow/__init__.py` is on the `Sensitive:` line; the change there is the version string only.

- `docs/block-flow.md`: a section on version 3 and the program (every step a block; the eight new blocks; `needs` order; `tester.after_ticket`; the ratchet classes for reorder and extend; `mode_flow_v3`; pre-plan from the template, a feature's flow from the build). Point to `guides/flow-book.md` for parameters instead of repeating them.
- `docs/block-flow-lifecycle.md`: `BLOCK-STEP <id>` in the log and where it shows.
- `docs/modes.md`: which modes include the brainstorm (careful, explore; feature offers; small and fix skip) and the full document of each mode.
- `docs/commands-and-settings.md`: the conductor command `plan-steps`; `docs/limits.md`: version 1 and 2 flows keep the byte for byte rule, the interpreter's trust (a tripwire like the rest).
- `feature_flow/command.py`: `USAGE` gains `blocks list|get|mode ... [--version N]` as the CLI now accepts. `README.md`: one or two sentences beside the Block Flow paragraph.
- `docs/releases.md`: a `## 0.51.0` entry at the top in the existing style (what a user can now do, what stays as before without `flow.json`).
- Version 0.51.0 in `feature_flow/__init__.py` and `.claude-plugin/plugin.json` (`tests/py/test_plugin.py` checks they match), and the pinned `feature-flow 0.50.0` in `tests/run.sh` (the `--version prints the version` line) changed to `feature-flow 0.51.0`.

`docs/research/dynamic-block-flows.md` stays as written (a dated record).

The only skip allowed in this ticket is the optional-extra guard, `unittest.skipUnless(find_spec("jsonschema"), ...)` or the same for `mcp`; any other skip, or a skip of another kind, is a floor failure.

## Not in this ticket

- Behaviour: every ticket before this one.
- The generated book `guides/flow-book.md`: ticket 10.

## Done when

- The package and the plugin both say 0.51.0 (the check below prints `0.51.0 0.51.0`) and `tests/py/test_plugin.py` passes; `tests/run.sh` pins `feature-flow 0.51.0` (the last check below prints `run.sh True`).
- `docs/releases.md` starts its entries with 0.51.0 and the block docs name `plan-steps` and `BLOCK-STEP` (the check below prints `docs True`).

```check
# The conductor runs this block before review.
$ python3 -c "import json; import feature_flow; p = json.load(open('.claude-plugin/plugin.json'))['version']; print(feature_flow.__version__, p)"
prints 0.51.0 0.51.0
$ python3 -m unittest discover -s tests/py -p "test_plugin.py"
prints OK
$ python3 -c "import pathlib as P; r = P.Path('docs/releases.md').read_text(encoding='utf-8'); b = P.Path('docs/block-flow.md').read_text(encoding='utf-8') + P.Path('docs/commands-and-settings.md').read_text(encoding='utf-8') + P.Path('docs/block-flow-lifecycle.md').read_text(encoding='utf-8'); print('docs', r.index('0.51.0') < r.index('0.50.0') and 'plan-steps' in b and 'BLOCK-STEP' in b)"
prints docs True
$ python3 -c "import pathlib as P; print('run.sh', 'feature-flow 0.51.0' in P.Path('tests/run.sh').read_text(encoding='utf-8'))"
prints run.sh True
```

## Reference

- spec.md (the contract), Migration and compatibility
- `plans/dynamic-flow/tasks/14-docs-and-release.md` (the same shape of release ticket, read-only), `docs/releases.md`

## Answer


Built: docs/block-flow.md (new "Version 3: the flow is the program" section), docs/block-flow-lifecycle.md ("BLOCK-STEP in the log"), docs/modes.md, docs/commands-and-settings.md (`plan-steps`, `--version`), docs/limits.md, docs/releases.md (0.51.0 entry), README.md, `USAGE` in feature_flow/command.py (`blocks list|get|mode ... [--version N]`), version 0.51.0 in feature_flow/__init__.py, .claude-plugin/plugin.json and the pin in tests/run.sh.

Proof: check block run fresh: version print `0.51.0 0.51.0`; test_plugin OK; `docs True`; `run.sh True`. After the USAGE edit: test_blocks_cli, test_config, test_report all OK. `bash tests/run.sh`: 467 passed, 0 failed, exit 0.

Decisions: claims checked against `blocks list --version 3`, `plan_steps.py`, `block_ratchet.py`, `blocks.py` argparse and the handlers. The two known gaps (explore's first build stop, the acceptance-run refusal naming the type) are not documented. docs/README.md still says dynamic flows are "(not built yet)"; it is outside Touches.

Shortcuts taken: none.

For later tickets: none.
