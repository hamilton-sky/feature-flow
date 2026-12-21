# Contributing

[← README](../README.md) · [Docs index](README.md)

How skywrights is tested, how to try it by hand, how to run the tests, and how a release reaches PyPI.

## What is tested

| Path | Tested |
|---|---|
| Real repos | Used by its author on several repos besides its own. In a field run on a separate application repo (two features), all 7 issues the reviews caught were confirmed real. That run shaped 0.19.0 to 0.23.0: read only reviewers, agent-driven runs, follow-ups, batches, and the single level 3 review (the 19 separate spec reviews it ran caught nothing the quality review missed). |
| Claude Code | The offline suite, and **one real run of the bar** on the demo project: the two-ticket demo in two `/skywrights hello auto` sessions with one `HANDOFF` between them, each ticket built by a builder subagent and passed by a reviewer subagent, with all 16 acceptance checks ok. It used about 23k output tokens and 2M cached input tokens on Sonnet. |
| Codex | The offline suite covers the installer. A two-ticket macOS run on a separate application reached `DONE` with agent-driven approvals, a tester, two builders and a final reviewer. A Git-capable session took over at the plan commit. [Field-run evidence](field-run.md#two-ticket-codex-pilot-on-a-separate-application) |
| Claude Code on the web | Documented, untested: commit `.claude/`, `scripts/` and `.skywrights/` into the repo, because cloud sessions read only the repo's `.claude/`. |
| Copilot, Gemini CLI, Cursor | Not tested. Some read `.agents/skills`, so `--agent codex` may already work. |

## Trying it by hand

```bash
bash tests/smoke-real.sh --prepare /tmp/hello-try                    # the demo project, for Claude Code, no model is called
FLOW_AGENT=codex bash tests/smoke-real.sh --prepare /tmp/hello-codex # the same, for Codex
```

Then `cd` into it, start the agent and type `/skywrights hello` (Codex: `$skywrights hello`).

## Tests

Where each part of the code lives, and which way imports may point, is in [CONTRIBUTING.md](../CONTRIBUTING.md#where-code-lives).

```bash
bash tests/run.sh                                                    # runs the unit tests below as four shards side by side
python3 tests/shard.py all 4                                         # only the unit tests in tests/py, four shards side by side
python3 tests/shard.py time                                          # re-time each test file into tests/py/timings.json, which balances the shards
python3 -m unittest discover -s tests/py                             # the same tests, one after another
python3 -m unittest discover -s packages/forkboard/tests            # Forkboard, the brainstorm page
(cd packages/forkboard/tests/browser && npm install && npm test)    # the page in Chromium
```

Offline and free: no model is called. The suite covers the conductor's every answer and how a run stops, sessions, handoff and takeover, a `.git` the agent cannot write, the gate, the floor guard, plan protection, the prompts and guides, both skills, the installer for both agents, the graph page and its data, the Done when checks, the test-first check, the two reviews and the debugging guide on a send-back, and the acceptance harness. `tests/run.sh` also drives a prepared demo with no model through both checks and both reviews. The page's layout and replay logic are also tested under Node (`tests/viewer-logic.test.js`, skipped when Node is absent). `.github/workflows/tests.yml` runs it on every push to `main` and every pull request, on Ubuntu and on macOS. A fourth job runs the Python unit tests on Windows, including a fixture drive that takes a two-ticket plan through `python scripts/flow.py f start` and `next` to `BUILD` and then `REVIEW`, with `FLOW_TRUSTED=1` set as the runner sets it. `tests/run.sh` itself is a bash harness and does not run on Windows. Windows is tested this way only: no real agent run has been done there.

A `package` job builds the wheel and the sdist and runs `tests/package_smoke.py` on Ubuntu (Python 3.9 and the latest), macOS and Windows: it installs the wheel in a fresh virtual environment, runs `skywrights install`, and checks that the repo gets the same files as from `install.py` in a clone. Run it locally with `python3 -m pip install build && python3 tests/package_smoke.py`.

An `engine-package` job runs on every pull request that changes code: it installs `build` and `setuptools`, builds the full wheel and the lean engine wheel (`tools/build_engine.py`), installs each in a fresh virtual environment outside the checkout and runs `tests/py/test_engine_package.py`, failing if the test skips. Run it locally with `python3 tests/shard.py only test_engine_package.py` (needs `build` and `setuptools`).

`python3 tests/migrate_resume.py <0.75.11 source tree>` pauses a delivery with the original Feature Flow, runs `skywrights migrate` and resumes it; it needs that source, so CI does not run it.

Two jobs test Forkboard ([packages/forkboard/](../packages/forkboard/)) on its own: its unit tests and a build-and-install smoke test on Ubuntu, macOS and Windows, and the page driven in Chromium through Playwright (the diagram editor, no sideways scroll at phone width, and a live-page save that clashes with someone else's, reloads and saves again).

`RUN_REAL=1 bash tests/smoke-real.sh --interactive` is the acceptance run with Claude Code. It runs real sessions on the demo project and spends money, which is why it asks for `RUN_REAL=1`.

## Releasing to PyPI

The package is [`skywrights`](https://pypi.org/project/skywrights/) (called `feature-flow-cli` until 0.75.11; see [the rename](rename-skywrights.md)). Its version is `__version__` in `skywrights/__init__.py`.

To release, bump `__version__` and merge it to `main`. That is all: `.github/workflows/release.yml` runs on every push to `main` that changes `skywrights/__init__.py`. When no tag `v<__version__>` exists yet, it builds the wheel and the sdist, runs `tests/package_smoke.py` on them, waits for the `tests` workflow of that exact commit (the push to `main`) and requires it to pass, publishes them to PyPI, and then creates the tag on the merged commit. A failed, cancelled, skipped or missing tests run blocks the publish (`.github/scripts/release_gate.py`): re-run the tests on that commit, then re-run the release. A failed tag lookup stops the release instead of reading as a missing tag. When the tag already exists, it does nothing.

Pushing a tag by hand still works, for a commit the workflow did not release:

```bash
git tag v0.1.1 && git push origin v0.1.1
```

The workflow then checks that the tag matches `__version__` before it publishes. Push one tag at a time: GitHub starts no workflow for a push that carries more than three tags. A tag the workflow creates itself starts no second run, so nothing is published twice.

PyPI trusts the workflow as a trusted publisher (owner `hamilton-sky`, repository `skywrights`, workflow `release.yml`, environment `pypi`), so no token is stored. PyPI never accepts the same version twice; the publish step skips a version that is already there, so its tag is still created.
