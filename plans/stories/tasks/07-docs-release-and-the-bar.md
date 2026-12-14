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


**Review fixes (round 1)**: finding 1 (`.agents` skill lacks the story sentences) is a user-approved follow-up, not fixed here. The user decided the Codex adapter skill text (`adapters/codex/feature-flow/SKILL.md` and its `.agents` copy) is changed in a follow-up after this feature, so neither file was edited; the `.agents` copy matches a fresh install. Findings 2 and 3 were fixed in e1e6581 (`docs/commands-and-settings.md` has no event list; `docs/limits.md` reworded); finding 4 was accepted as written.

## Review findings (round 1, pair review)

QUALITY
Range: cc08c69..b04ac70 (END is HEAD, nothing later skipped). The ticket was read without its Answer. No file was changed and no command left files behind. Level 3 hostile-caller probe: this ticket adds no input, route, secret or limit (docs, templates, version strings and skill text only). I probed the places a doc could mislead a caller, namely the Quick `{changed}` placeholder text, the `flow-edit` level change, and `scripts/flow-trust.py` (not touched, hash pin intact). I found no way through. I did not count the three disputed acceptance tests against this ticket.
1. major .agents/skills/feature-flow/SKILL.md: the ticket requires the installed copies `.claude/skills/...` and `.agents/skills/...` to match a fresh install, and only the `.claude` copy was updated. The `.agents` copy still has the 0.54.0 text: `grep -c "may be a story"` gives 0 there and 1 in the other two, and its REVIEW line ends "of the round in `standard`)". Agents that read the `.agents` skill never learn that a BUILD or a `REVIEW ... all` may be a story's. The fix is to run `python3 install.py <temp folder> --agent all` and copy the changed `.agents/skills/feature-flow/` files back (never `install.py .`). No test catches this, because `test_own_install` passes without the `.agents` update. (rule: no rule; the ticket's Skill bullet)
2. minor docs/commands-and-settings.md: the ticket's bullet "the new log events in the list, if it has one" was not acted on. It names STORY-BUILD, STORY-FAIL, STORY-DONE and GATE-SKIP-UNCHANGED in neither the diff nor the file. A grep of the file for "GATE-" returned nothing, so it has no event list, and this is probably fine. Confirm that, and say so in the ticket. (no rule)
3. minor docs/limits.md: the sentence "(since 0.55.0 it no longer makes the ticket level 3 by itself: ...)" is inserted in the middle of an existing parenthetical, which leaves two parentheses in a row: "(... itself: list ...) (never the run state ...)". Reword it. (no rule)
4. minor CONTRIBUTING.md: the ticket asks for the Quick line "beside the `bash tests/run.sh` paragraph". It is a separate bullet with an indented line below it, and the Done when grep matches. This is acceptable as written. (no rule)

I checked the claims about the conductor in the docs. `--lint` rejects stories in careful and fix modes (feature_flow/plan/stories.py:64). Lanes and relay stop with stories (feature_flow/conductor/stories.py:190). `GATE-SKIP-UNCHANGED` exists (commit 303dca0). The version is 0.55.0 in all three places. `scripts/` is untouched.

STATUS: fail
EVIDENCE: `grep -c "may be a story" .agents/skills/feature-flow/SKILL.md skills/feature-flow/SKILL.md .claude/skills/feature-flow/SKILL.md` printed 0 for .agents and 1 for each of the other two. `python3 -m feature_flow --version` printed `feature-flow 0.55.0`, and test_own_install, test_roles_contract and test_proof each printed OK.
REVIEW: FAIL

=== SECOND REVIEWER ===
SPEC
- `python3 -m feature_flow --version` prints `feature-flow 0.55.0`: MET - ran it, printed `feature-flow 0.55.0`.
- `test_own_install.py` prints OK: MET - ran it, `Ran 2 tests ... OK`.
- `test_roles_contract.py` and `test_proof.py` print OK: MET - ran both, `Ran 4 tests ... OK` and `Ran 53 tests ... OK`.
- CONTRIBUTING.md holds the Quick line: MET - grep -F printed `  Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}`, with a sentence saying a plan of this repo copies it and it is a strict subset of Test.
- docs/releases.md has a 0.55.0 section and guides/plan.md explains Story:, the four depths and the Quick placeholders: MET - `## 0.55.0 — Stories` sits above 0.54.0 and ends "A plan without stories runs as in 0.54.0"; plan.md rule 8d and the Quick paragraph cover `Story:`, strict/light/lightest/none and `{changed}`/`{changed:GLOB}`.
- The Test command (`bash tests/run.sh`) at b04ac70: MET (conductor).
- Other ticket content checked: plan-review check 15, ticket and commands templates, plans-and-tickets, how-it-works (flow-edit no longer level 3), speed, field-run, limits, SKILL.md. The `.claude` copy equals skills/feature-flow/SKILL.md. `.agents/skills/feature-flow/SKILL.md` is a different adapter variant, unchanged, and it matches a fresh `install.py <tmp> --agent all` (cmp). Version bumped in `feature_flow/__init__.py`, plugin.json and tests/run.sh. docs/commands-and-settings.md has no event list, so it needed no change. scripts/flow-trust.py is untouched.
- scope: OK - range cc08c69..b04ac70 (END is the newest commit touching the ticket, which is HEAD). Every changed file is in Touches, plus the plan's own map.md and learnings.md. The three acceptance failures the conductor reported (story 2 red full gate, story 3 STORY-DONE depth, and the missing story 5 tests) are the disputed ones sent to the tester by PO ruling, so I did not count them.
- test first: n/a (Test first: no)
- level: ticket is already level 3; no raise needed.
- Ticket Status line: open -> resolved.
- Answer section was not read.

STATUS: done
EVIDENCE: ran `python3 -m feature_flow --version` (printed feature-flow 0.55.0), `python3 -m unittest discover -s tests/py -p test_own_install.py` (OK), `test_roles_contract.py` (OK), `test_proof.py` (OK), and `grep -F "Quick: python3 tests/shard.py only {changed:tests/py/test_*.py}" CONTRIBUTING.md` (line found).
REVIEW: PASS

## Ask: architect

Review finding 1 (major): `.agents/skills/feature-flow/SKILL.md` lacks the story sentences. It is installed from `adapters/codex/feature-flow/SKILL.md` by `install.py`, and that adapter is not in this ticket's Touches. With the adapter unchanged, a fresh `python3 install.py <tmp> --agent all` gives the same `.agents` file as now, so a hand edit of the `.agents` copy would differ from a fresh install and break the ticket's own rule. I did not edit either file.

Options: (a) widen Touches to `adapters/codex/feature-flow/SKILL.md` and let the build add the story sentences there, then refresh `.agents` from a fresh install (check the 90-line limit and `scripts/flow-trust.py` pin are untouched); (b) accept that the Codex skill does not mention stories and have the reviewer drop finding 1.

Minor findings fixed in this round: finding 3 (docs/limits.md: the two parentheses in a row are reworded, the 0.55.0 sentence now follows the parenthetical). Finding 2: `docs/commands-and-settings.md` has no event list (`grep -c "GATE-"` prints 0), so it needs no change. Finding 4 was accepted as written by the reviewer.

Proof: `python3 -m feature_flow --version` printed `feature-flow 0.55.0`; test_proof, test_roles_contract and test_own_install each printed OK.

## Consulted (architect)

**Question:**

Review finding 1 (major): `.agents/skills/feature-flow/SKILL.md` lacks the story sentences. It is installed from `adapters/codex/feature-flow/SKILL.md` by `install.py`, and that adapter is not in this ticket's Touches. With the adapter unchanged, a fresh `python3 install.py <tmp> --agent all` gives the same `.agents` file as now, so a hand edit of the `.agents` copy would differ from a fresh install and break the ticket's own rule. I did not edit either file.

Options: (a) widen Touches to `adapters/codex/feature-flow/SKILL.md` and let the build add the story sentences there, then refresh `.agents` from a fresh install (check the 90-line limit and `scripts/flow-trust.py` pin are untouched); (b) accept that the Codex skill does not mention stories and have the reviewer drop finding 1.

Minor findings fixed in this round: finding 3 (docs/limits.md: the two parentheses in a row are reworded, the 0.55.0 sentence now follows the parenthetical). Finding 2: `docs/commands-and-settings.md` has no event list (`grep -c "GATE-"` prints 0), so it needs no change. Finding 4 was accepted as written by the reviewer.

Proof: `python3 -m feature_flow --version` printed `feature-flow 0.55.0`; test_proof, test_roles_contract and test_own_install each printed OK.

**Answer:**

Take option (a). Widen ticket 07's Touches to include `adapters/codex/feature-flow/SKILL.md`, and drop finding 1 only after the fix is in.

What the builder should do now:
1. Add the story sentences to `adapters/codex/feature-flow/SKILL.md`. Say that a `BUILD` may be a story, built like a batch, and that a `REVIEW <plan> all` may be a story's review. Word them like the sentences already in `skills/feature-flow/SKILL.md`.
2. Do not hand-edit `.agents`. Run `python3 install.py <a temp folder> --agent all` and copy the changed `.agents/skills/feature-flow/SKILL.md` back. Never run `install.py .`.
3. Leave `scripts/flow-trust.py` and the `flow-trust.py` loader line alone, so the pinned sha256 and `tests/py/test_skill_trust.py` still hold.
4. Keep the adapter close to its current length. It is 89 lines and I found no 90-line limit in `tests/py`. Add the sentences to existing lines instead of adding new ones.
5. Rerun `test_own_install`, `test_skill_trust`, `test_skills`, `test_roles_contract` and `test_proof`. Also update `plans/stories/map.md` line 53 and ticket 07's note at line 72, since the gap is closed.

This is a where-code-belongs call, so it is mine to make. The spec promises the skill says a `BUILD` may be a story, and the Codex skill is the same skill for another agent. Adding the sentences there keeps that promise. It adds no scope and no cost. Option (b) would leave Codex users with a skill that does not know the `BUILD` and `REVIEW` shapes the conductor now prints.
