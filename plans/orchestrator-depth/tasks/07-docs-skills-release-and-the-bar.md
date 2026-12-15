# Document orchestrator depth, refresh both skills, and release 0.56.0

Type: task
Status: resolved
Blocked by: 06
Test first: no
Level: 3
Floor: allow flow-edit
Builder: docs
Touches: docs/speed.md, docs/how-it-works.md, docs/commands-and-settings.md, docs/limits.md, docs/releases.md, guides/plan.md, CONTRIBUTING.md, skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, feature_flow/__init__.py, .claude-plugin/plugin.json, tests/run.sh

Words, the two skills and the version (spec.md, Scope). `feature_flow/__init__.py` is flow code, so the ticket is level 3 by declaration. The run of the bar is ticket 08.

- **Docs.** `docs/speed.md` (Stories): a level 3 ticket stays in the story, the story's level is its highest, a story with a level 3 ticket is reviewed at least `strict` with a checklist, a failure rebuilds from the failing ticket onward, the `Handoff:` note. A new section "Orchestrator depth" there: the `depth` command (grammar, the ladder and the blocks), the safety floor list, `FLOW_DEPTH_LOCK`, the `DEPTH` log lines, `drive --depth`, `depth_changes`, `depth_retightens` and `level3_stories` in the eval. `docs/commands-and-settings.md`: `FLOW_DEPTH_LOCK` row, `FLOW_GATE_TIMEOUT` also sets drive's call timeout, the `depth` command in the command list. `docs/how-it-works.md` (the drive script): the timeout and `--depth`. `docs/limits.md`: the floor and the lock. `guides/plan.md` rule 8d: replace "A level 3 ticket is built alone whatever the depth." by the new rule (a level 3 ticket shares the story build; the story is reviewed at least `strict`).
- **The skills.** In `skills/feature-flow/SKILL.md`: add `depth` to the list of conductor commands that go through `flow-trust.py`; one sentence on when the orchestrator may use it (lighten a story whose reviews keep passing, add when something looks risky, always with a one-line reason; the floor refuses the rest; `FLOW_DEPTH_LOCK=1` forbids lightening); and `Relay the latest PROGRESS line to the user at least every 3 minutes for the whole run.` Each skill file must stay under 90 lines (the files are 89 now: put the text into existing long lines, never new lines), and the same text goes into `adapters/codex/feature-flow/SKILL.md`. Refresh `.claude/skills/feature-flow/SKILL.md` and `.agents/skills/feature-flow/SKILL.md` from a fresh install (`python3 install.py <empty folder> --agent all`, as `tests/py/test_own_install.py` does, then copy those two files), so the four copies are identical. `scripts/flow-trust.py` is not changed, so the sha pinned in the skills stays.
- **Release.** `feature_flow/__init__.py` `__version__` and `.claude-plugin/plugin.json` `"version"` to `0.56.0`; `tests/run.sh` (the check "--version prints the version") to `feature-flow 0.56.0`; `docs/releases.md` gets a `## 0.56.0 — Orchestrator depth` section above 0.55.0 in the same shape, one bullet per spec story, ending `A run without depth changes and without a level 3 story ticket runs as in 0.55.0.` `CONTRIBUTING.md` only if it names the version or the story rules.

## Not in this ticket

- Any code change beyond the version strings: tickets 01 to 06.
- Running `bash tests/run.sh` and the acceptance command: ticket 08.
- A change to `scripts/flow-trust.py` or the pinned sha.

## Done when

- `python3 -m feature_flow --version` prints `feature-flow 0.56.0`, and `grep -c '"version": "0.56.0"' .claude-plugin/plugin.json` prints `1`.
- The four skill copies are identical: `cmp skills/feature-flow/SKILL.md .claude/skills/feature-flow/SKILL.md` and `cmp adapters/codex/feature-flow/SKILL.md .agents/skills/feature-flow/SKILL.md` print nothing, and `wc -l` of each is under 90.
- `grep -q "FLOW_DEPTH_LOCK" docs/commands-and-settings.md`, the same on `docs/speed.md`, and `grep -q "0.56.0" docs/releases.md` each exit 0.

```check
# The conductor runs this block before review.
$ python3 -m feature_flow --version
prints feature-flow 0.56.0
$ cmp skills/feature-flow/SKILL.md .claude/skills/feature-flow/SKILL.md
exit 0
$ cmp adapters/codex/feature-flow/SKILL.md .agents/skills/feature-flow/SKILL.md
exit 0
$ grep -q "FLOW_DEPTH_LOCK" docs/speed.md
exit 0
$ grep -q "FLOW_DEPTH_LOCK" docs/commands-and-settings.md
exit 0
$ grep -q "0.56.0" docs/releases.md
exit 0
$ python3 -m unittest discover -s tests/py -p "test_skills.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_own_install.py"
prints OK
```

## Reference

- spec.md § all stories, Migration
- `docs/releases.md` (the 0.55.0 section is the model), `skills/feature-flow/SKILL.md`, `tests/py/test_own_install.py`, `tests/py/test_skills.py`, `guides/plan.md` rule 8d, `docs/speed.md` § Stories

## Answer

**Built**: docs/speed.md (Stories bullets, new "Orchestrator depth" section), docs/commands-and-settings.md (`depth`, `drive` flags, `FLOW_DEPTH_LOCK`, `FLOW_GATE_TIMEOUT` note), docs/how-it-works.md (call timeout, `--depth`), docs/limits.md (floor, lock), guides/plan.md rule 8d, docs/releases.md (0.56.0), both skills (`depth` in the trust-runner command list plus one sentence on when to use it; the Codex copy now relays PROGRESS every 3 minutes), `.claude` and `.agents` skill copies from a fresh install, version 0.56.0 in `feature_flow/__init__.py`, `.claude-plugin/plugin.json`, `tests/run.sh`. Skill files stay at 89 lines.

**Proof**: `python3 -m feature_flow --version` printed `feature-flow 0.56.0`; `grep -c '"version": "0.56.0"' .claude-plugin/plugin.json` printed 1; both `cmp` pairs printed nothing; `wc -l` 89 each; the three greps exit 0; `test_skills`, `test_own_install`, `test_skill_trust`, `test_golden` each printed OK.

**Decisions**: the depth sentence went onto the existing `Every conductor command` line (no new lines). CONTRIBUTING.md names neither the version nor the story rules, so it is unchanged.

**Shortcuts taken**: none.

**For later tickets**: ticket 08 runs the bar. `scripts/flow-trust.py` is unchanged, so the pinned sha holds.

Handoff: docs, both skills, installed copies and version 0.56.0 are done; ticket 08 only runs `bash tests/run.sh` and the acceptance command.
