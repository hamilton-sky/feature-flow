# Contributing

feature-flow is a small, standard-library Python project with one maintainer. Issues and field-run reports are the most useful thing you can send (see [docs/field-run.md](docs/field-run.md)).

- Run the checks before a pull request: `bash tests/run.sh`, which runs the unit tests in `tests/py` as four shards side by side (`python3 tests/shard.py all 4`, each shard in its own process and temp folder). CI runs every test file once per OS. Linux uses 3 runners with 2 workers each, macOS uses 3 with 3, and Windows uses 9 with 3. To reproduce a job, use `python tests/shard.py group <runner> <runners> <workers> -v`. For example, `group 1 3 2` runs shards 1 and 4 of 6 in separate temp folders. Linux and macOS also run `tests/run.sh`. CI also runs `ruff check .` with the rules in `pyproject.toml` (syntax errors, unused imports and variables, undefined names; not style): run it before a pull request too (`pip install ruff`). The shards are balanced by each test file's time in `tests/py/timings.json`; after adding or slowing down a test file, refresh it with `python3 tests/shard.py time`. A pull request that changes only `docs/`, `README.md`, `CONTRIBUTING.md` or `LICENSE` runs a short docs check instead. The `package` jobs run on `main` only; the `engine-package` job runs on every pull request that changes code: it builds the full wheel and the lean engine wheel and runs `tests/py/test_engine_package.py` (it fails if that test skips).
- Quick: a plan of this repo copies the line below into its `commands.md`, and it is a strict subset of Test.

  Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}

- Forkboard, the brainstorm's review page, is its own package in [packages/forkboard/](packages/forkboard/), with its own checks: `python3 -m unittest discover -s packages/forkboard/tests`, and `npm install && npm test` in `packages/forkboard/tests/browser/` to drive the page in Chromium. It never reads or writes feature-flow's files; feature-flow hands it a review document.
- Code health is a report, not a gate. CI's "code health (report only)" job writes three things to its job summary and never fails the build: `pyrepnix audit` (which checks the repo has, and what it still misses), `pip-audit` over the optional extras `[blocks,mcp]` (the package itself has no dependencies), and the unit tests' coverage, child processes included. The tools are in `pyproject.toml`'s `dev` dependency group; locally: `pip install coverage pip-audit pyrepnix`, then `pyrepnix audit` or `coverage run tests/shard.py all 4 && coverage combine && coverage report`. CI splits the coverage run across two runners with four workers each and combines their reports. The normal unit jobs decide whether tests passed.
- Tests must not skip by platform (`skipUnless`): the floor guard treats a new skip as weakening the bar. Write test commands that work everywhere, for example `python -c` scripts.
- Editing `scripts/flow-trust.py` changes the sha256 its skills pin. Re-pin it in `skills/feature-flow/SKILL.md` and `adapters/codex/feature-flow/SKILL.md` and run the tests.
- The page is a view over the files ([docs/source-of-truth.md](docs/source-of-truth.md)): a page feature must not keep anything the session cannot write into a plan or brainstorm file through a named command.
- Keep to what a bug or an observed run shows. A new option multiplies the combinations the tests have to cover (`tests/py/test_mode_matrix.py`).
- Describe the change in the pull request as before and after, in plain language.

## Focused Python test checks

With Pyrepnix 0.4.0 or later in the development environment, run these commands from the repository root. Use a trusted checkout because imports and probes execute project code.

```sh
pyrepnix check tests --isolated-imports=tests/py
pyrepnix check tests --isolated-imports=packages/forkboard/tests
pyrepnix check tests --probes
```

The first two checks import one test module per interpreter, using each suite's own helpers. The probes run selected unittest modules through the same runner as CI. To run one probe, use `pyrepnix check tests --probes=review-recovery`. The other IDs are `verification-evidence` and `ci-publication`. The publication tests mock GitHub and use disposable repositories.

Use the full test commands above before a pull request. For tests of the optional block and MCP integrations, install `python -m pip install '.[blocks,mcp]'` in the test environment and check the test output for skips.

## Where code lives

`feature_flow/` holds the four entry modules at its top (`__init__.py`, `__main__.py`, `command.py` for the `feature-flow` command, `cli.py` for `scripts/flow.py`) and six folders, top to bottom:

| Folder | Holds |
|---|---|
| `commands/` | one module per user command: `flow_status` (the `flow-status.py` dispatcher), `doctor`, `report`, `evaluate`, `importer`, `fixer`, `clean`, `install`, `uninstall`, `config`, `released` |
| `pages/` | the HTML pages: `view`, `flow_page`, `flow_plan`, `brainstorm_page`, `studio` (finds Forkboard) |
| `conductor/` | the run's state machine and its helpers: phases, schedulers, policy, `lanes`, `scouts`, `prompts`, `codehash`, `codeintel` |
| `verify/` | the checks that judge a ticket: `gate`, `floorguard`, `proof`, `checks` |
| `plan/` | reading and checking plan files, no processes: `tickets`, `status` (the graph reader), `lint`, `modes`, `builders`, `brainstorm_mode`, `repaircheck`, `reality` |
| `infra/` | leaves: `git`, `state`, `proc`, `suggest`, `plan_lock` |

Beside the package: `skills/`, `agents/`, `guides/`, `adapters/` and `scripts/` ship inside the wheel as `feature_flow/_bundle/` (the `package-dir` table in `pyproject.toml`); `packages/forkboard/` ships as `feature_flow/_forkboard`; `tools/build_engine.py` builds the lean engine wheel from the same source; `examples/` and `tests/contract/` hold the synthetic fixtures and harness the integration contract is checked with; `plans/` is this repo's own development history ([inventory](docs/plans-inventory.md)).

The lean engine leaves out the optional modules listed in `tests/py/test_engine_imports.py` (`OPTIONAL`): `pages/`, `_forkboard`, and the `commands/` modules `install`, `uninstall`, `importer`, `evaluate`, `report`, `blocks`, `block_api`, `block_mcp`, `block_mcp_write`, `publish`, `launch_providers`. `tools/build_engine.py` (`EXCLUDED`) stays in step with that list, and an engine entry (`command`, `run`, `drive`, `retro`) must not import any of them at module level. [Profiles](docs/install.md#profiles) says what each install does.

A module may import its own folder or any folder below it, never one above, and `infra/` imports nothing else from `feature_flow`. `tests/py/test_layout.py` checks this with every import, including those inside functions, and also checks for import cycles, that every folder is in `pyproject.toml`'s `packages`, and the line limits. A new module goes in the folder whose job it does; a new folder needs a line in `pyproject.toml`.
