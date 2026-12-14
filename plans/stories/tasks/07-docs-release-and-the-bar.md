# Document stories and release 0.55.0

Type: task
Status: resolved
Blocked by: 06
Test first: no
Level: 3
Story: story-builds
Floor: allow flow-edit
Touches: guides/plan.md, guides/plan-review.md, guides/templates/ticket.md, guides/templates/commands.md, docs/plans-and-tickets.md, docs/how-it-works.md, docs/speed.md, docs/commands-and-settings.md, docs/field-run.md, docs/limits.md, docs/releases.md, skills/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, feature_flow/__init__.py, .claude-plugin/plugin.json, tests/run.sh, tests/py/test_roles_contract.py, tests/py/test_proof.py, CONTRIBUTING.md

Everything that tells people about stories and the release (spec.md, Scope). Ticket 08 runs the bar.

- **Planner guide** (`guides/plan.md`): ticket rules for `Story:` (3 to 5 tickets numbered one after another, blocked only by lower numbers) and `Story <name>: <depth>` in `commands.md`; ask for stories when a plan has about 5 or more tickets, and for a depth per story with a reason in `spec.md`'s Decisions: `strict` for a story that touches auth, money, data loss, a gate or the flow's own scheduling, `light` for ordinary feature code, `lightest` for docs, tests and prompt text, `none` only when the final feature review is enough; a level 3 ticket is built alone whatever the depth. Replace "The planner never invents one" about `Quick:` with the placeholders: a `Quick:` may name the files a ticket changed, `{changed}` or `{changed:GLOB}`, when the test runner takes file names; give this repo's own `python3 tests/shard.py only {changed:tests/py/test_*.py}` as the example. Replace the level 3 trigger "allows `flow-edit`" with `Sensitive:` paths (and say `Floor: allow flow-edit` still allows the edit).
- **Plan reviewer** (`guides/plan-review.md`): one more numbered check: stories are 3 to 5 tickets that belong together, each has a depth with a reason, a `strict` depth is where the risk is and a `none` or `lightest` depth is not hiding a boundary ticket, and `--lint` reports no story problem. `tests/py/test_roles_contract.py` and `tests/py/test_proof.py` pin the guides' text: update them where they must.
- **This repo's own Quick.** `CONTRIBUTING.md` (the file a planner reads for this repo's commands; there is no CLAUDE.md or AGENTS.md, and `guides/templates/commands.md` is for every project, so a repo-specific line does not go there) gets, beside its `bash tests/run.sh` paragraph, the line `Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}` and one sentence: a plan of this repo copies it into its `commands.md`, and it is a strict subset of Test.
- **Templates:** `guides/templates/ticket.md` gets an optional `Story:` line; `guides/templates/commands.md` gets `Story <name>:` lines and the placeholder wording on `Quick:`.
- **Docs:** `docs/plans-and-tickets.md` (the `Story:` line, the `Story <name>:` lines, the `Quick:` placeholders, the lint rules), `docs/how-it-works.md` (the level paragraph: `Review: full` and `Type: convert` and a `Sensitive:` path make level 3, `flow-edit` no longer does), `docs/speed.md` (stories beside checkpoints: one build, quick checks, full run and review per story, the four depths, the skip of a repeated full run), `docs/commands-and-settings.md` (the new log events in the list, if it has one), `docs/field-run.md` (the three eval totals), `docs/limits.md` (flow-edit and the level).
- **Skill:** `skills/feature-flow/SKILL.md` says a `BUILD` may be a story, built like a batch, and a `REVIEW ... all` may be a story's. Its installed copies `.claude/skills/feature-flow/SKILL.md` and `.agents/skills/feature-flow/SKILL.md` must match a fresh install: run `python3 install.py <a temp folder> --agent all` and copy the changed files back. Never run `install.py .` here. Do not edit `scripts/flow-trust.py`.
- **Release:** `docs/releases.md` gets a `## 0.55.0 — Stories` section above 0.54.0 (what the plan, the build, the checks and the review now do, and "A plan without stories runs as in 0.54.0"); the version is `0.55.0` in `feature_flow/__init__.py`, `.claude-plugin/plugin.json` and the `--version` line of `tests/run.sh`.

## Not in this ticket

- Any change to what the conductor does: tickets 01 to 06.
- Running the whole bar: ticket 08.
- A `flow.json` or a Block Flow template change.
- Editing `scripts/flow-trust.py` (the skill pins its hash).

## Done when

- `python3 -m feature_flow --version` prints `feature-flow 0.55.0`.
- `python3 -m unittest discover -s tests/py -p "test_own_install.py"` prints `OK`.
- `python3 -m unittest discover -s tests/py -p "test_roles_contract.py"` and `python3 -m unittest discover -s tests/py -p "test_proof.py"` print `OK`.
- `CONTRIBUTING.md` holds the line `Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}`.
- `docs/releases.md` has a `0.55.0` section and `guides/plan.md` explains `Story:`, the four depths and the Quick placeholders.

```check
# The conductor runs this block before review.
$ grep -F "Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}" CONTRIBUTING.md
prints Quick: python3 tests/shard.py only
$ python3 -m feature_flow --version
prints feature-flow 0.55.0
$ python3 -m unittest discover -s tests/py -p "test_own_install.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_roles_contract.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_proof.py"
prints OK
```

## Reference

- spec.md § Goal and the bar, Scope, Interfaces
- map.md § How to work this (the installed skill copies)
- `guides/plan.md` (ticket rules 8a and the Quick paragraph in step 2), `guides/plan-review.md`, `docs/releases.md` (0.54.0 for the shape), `tests/py/test_own_install.py`

## Answer

**Built**: `guides/plan.md` (Quick placeholders replace "The planner never invents one"; new rule 8d for stories and the four depths; level 3 trigger now `Sensitive:` paths, flow-edit still allows the edit), `guides/plan-review.md` (check 15), `guides/templates/ticket.md` (`Story:`), `guides/templates/commands.md` (`Story <name>:`, Quick placeholders), `CONTRIBUTING.md` (the Quick line and one sentence), `docs/plans-and-tickets.md`, `docs/how-it-works.md`, `docs/speed.md` (new Stories section), `docs/field-run.md` (eval totals), `docs/limits.md`, `docs/releases.md` (0.55.0 section), `skills/feature-flow/SKILL.md` and its copy `.claude/skills/feature-flow/SKILL.md` (still 89 lines), version 0.55.0 in `feature_flow/__init__.py`, `.claude-plugin/plugin.json`, `tests/run.sh`.

**Proof**:
- `python3 -m feature_flow --version` printed `feature-flow 0.55.0`.
- `test_own_install.py`, `test_roles_contract.py`, `test_proof.py` each printed `OK` (2, 4, 53 tests); also `test_plugin`, `test_install`, `test_skills`, `test_stories_lint` `OK`, and `tests/shard.py only` over every test file that reads guides/docs/CONTRIBUTING/releases: 361 tests `OK`.
- `grep -F "Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}" CONTRIBUTING.md` printed the line.
- `docs/releases.md` has `## 0.55.0 — Stories`; `guides/plan.md` rule 8d and the Quick paragraph explain `Story:`, the depths and placeholders.
- Fresh `python3 install.py <temp> --agent all` diffed equal to `.claude/skills/feature-flow` and `.agents/skills/feature-flow`.

**Decisions**: `docs/commands-and-settings.md` has no list of log events, so it is unchanged. The rule 14 and Step 6 strings of `plan.md` are untouched. The new stories rule is 8d, placed after 8c. The plan review check is 15.

**Shortcuts taken**: none.

**For later tickets**: `adapters/codex/feature-flow/SKILL.md` (the source of `.agents/skills/feature-flow/SKILL.md`) is not in this ticket's Touches, so it does not carry the story sentences: the Claude and Codex skills differ in that text. If the Codex skill should say it too, a follow-up ticket must add it and refresh the `.agents` copy. Ticket 08 runs the bar.

