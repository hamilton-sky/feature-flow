# Inventory of the repository's `plans/`

[← Docs index](README.md)

The repository's own development history (20 plans, 364 tracked files, written and built with skywrights itself) lived in `plans/`. It was removed from the tree. The history lives in git at commit 7d048bb: `git show 7d048bb:plans/<plan>/spec.md`, or `git ls-tree -r 7d048bb plans/` to list it.

One file stays: `plans/interactive-flow/tasks/02-probe-codex-sessions.md`. `tests/run.sh` reads its `Codex mode:` line to check the Codex skill.

`plans/<feature>/` in a user's repository is a different thing: the runtime folder the engine reads and writes (`FLOW_DIR`, default `plans`). Nothing about it changed.

The 11 standalone `acceptance/` suites were not run by `tests/run.sh` or CI and all failed against the code when last run, so they were deleted with their plans.

Design decisions that still govern the code are in maintained docs: layering in `CONTRIBUTING.md`, modes in [modes.md](modes.md), the Block Flow book in [block-flow-lifecycle.md](block-flow-lifecycle.md), verification in [verification-contract.md](verification-contract.md). `docs/research/dynamic-block-flows.md` cites `plans/dynamic-flow`; read that plan at commit 7d048bb.
