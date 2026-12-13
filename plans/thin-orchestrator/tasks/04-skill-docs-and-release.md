# Tell the orchestrator to use drive, document it and release 0.54.0

Type: task
Status: open
Blocked by: 02, 03, 06
Test first: no
Level: 3
Floor: allow flow-edit
Builder: docs
Touches: skills/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, tests/py/test_skills.py, docs/commands-and-settings.md, docs/how-it-works.md, docs/speed.md, docs/field-run.md, docs/block-integrations.md, docs/releases.md, feature_flow/__init__.py, .claude-plugin/plugin.json, tests/run.sh

Make the skill send the routine loop to `drive`, write it down for people, and ship the feature as 0.54.0 (the brief's In scope). Check each claim against the code as tickets 01, 02, 03 and 06 left it. spec.md is the contract.

- `skills/feature-flow/SKILL.md`, section "The loop": first, after `start` (and once the plan is accepted), run `FLOW_TRUST=<digest> FLOW_SESSION=<token> FLOW_INVOKE=/feature-flow feature-flow drive <feature>` in the background and wait for it to exit; read its last two lines (`TRUST <digest>`: keep it, as from any conductor call; `WAKE <reason>: <what to do>`: do it). For each reason, say what the session does, reusing the loop's existing text: `done` as `DONE`, `handoff` as `HANDOFF`, `stop` and `replan` as `STOP` (a re-plan or repair still needs the user's yes), `ask-user` (show the question; after the user's answer is committed, run `drive` again), `lanes` (run the lanes by hand as the lanes section says), `unknown` and `launcher` (report and stop), `spawn` (spawn each named role as a subagent of that type, with the named model, all at once, with only the named `Read <path> ...` line as its whole prompt; wait for every final reply, save each whole reply with Bash into its reply file, as a review's, then run `drive` again with the digest; on a host without an agent CLI, start `drive` with `FLOW_LAUNCHER=subagent`). After clearing its context, the session reads `.feature-flow/state/handoff-<feature>.md`. A `PROGRESS` line needs nothing. The step-by-step loop stays as the way to run lanes and to carry on by hand. Name `FLOW_MODELS` once.
- `adapters/codex/feature-flow/SKILL.md`: the same, with `--launcher codex` and `FLOW_INVOKE='$feature-flow'`.
- The installed copies `.claude/skills/feature-flow/SKILL.md` and `.agents/skills/feature-flow/SKILL.md`: refresh them as map.md says (install into a temp folder with `--agent all`, copy back); `tests/py/test_own_install.py` compares them.
- `tests/py/test_skills.py`: a test that both skills (`SKILLS`) name `feature-flow drive`, the handoff file, `WAKE` and `FLOW_LAUNCHER=subagent`.
- `docs/commands-and-settings.md`: `feature-flow drive` in the commands table; `FLOW_PROGRESS`, `FLOW_MODELS` and `FLOW_LAUNCHER` in the settings table, with their defaults and the model table.
- `docs/how-it-works.md`, section "The skill and the roles": a subsection "The drive script": what it runs, the launchers and how each keeps its role's tools and hooks, the wakes and their reasons, the subagent fallback and its pending spawn file, the handoff file, the progress log.
- `docs/speed.md`, section "Long features and handoff": one paragraph on `drive` and the handoff file.
- `docs/field-run.md`, the list of what `eval.json` holds: add the orchestrator wake count (`wakes`) that ticket 03 adds.
- `docs/block-integrations.md`, the paragraph that lists the read tools: ten read tools now, and one sentence on `drive_status` (where the run is and what last woke the orchestrator, read from the progress log and the handoff file, never the session token). In the skill's `drive` text, one line: for a short "where is the run?" read, the `drive_status` MCP tool when the block server is attached, else the handoff file.
- `docs/releases.md`: a `## 0.54.0` entry at the top, in the existing style: what a user now sees, then that a run without `drive` runs as in 0.53.0.
- Version 0.54.0 in `feature_flow/__init__.py` and `.claude-plugin/plugin.json` (`tests/py/test_plugin.py` checks they match), and the `--version prints the version` pin in `tests/run.sh`.

`docs/research/` and `plans/` stay as written (dated records). `scripts/flow-trust.py` is not edited, so no pin moves.

## Not in this ticket

- Any behaviour change: tickets 01, 02, 03 and 06.
- Running the whole suite and the acceptance tests: ticket 05.

## Done when

- `python3 -m feature_flow --version` prints `feature-flow 0.54.0`, and `test_plugin.py` prints `OK`.
- `test_skills.py`, `test_own_install.py` and `test_skill_trust.py` print `OK`.
- `docs/releases.md` has a `## 0.54.0` entry above `## 0.53.0` (its check prints `0.54.0`).
- `docs/field-run.md`, section "Recording a run (eval)", names the `wakes` field of `eval.json` (its check prints `wakes documented`).
- `docs/block-integrations.md` names `drive_status` (its check prints `drive_status documented`).

```check
# The conductor runs this block before review.
$ python3 -m feature_flow --version
prints feature-flow 0.54.0
$ python3 -m unittest discover -s tests/py -p "test_plugin.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_skills.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_own_install.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_skill_trust.py"
prints OK
$ python3 -c "import re,pathlib; print(re.findall(r'^## (0\.5[34]\.0)', pathlib.Path('docs/releases.md').read_text(encoding='utf-8'), re.M)[0])"
prints 0.54.0
$ python3 -c "import pathlib; t=pathlib.Path('docs/field-run.md').read_text(encoding='utf-8'); print('wakes documented' if '`wakes`' in t else 'wakes missing')"
prints wakes documented
$ python3 -c "import pathlib; t=pathlib.Path('docs/block-integrations.md').read_text(encoding='utf-8'); print('drive_status documented' if '`drive_status`' in t else 'drive_status missing')"
prints drive_status documented
```

## Reference

- spec.md § Goal, Interfaces, Decisions, Migration and compatibility
- `plans/agent-contract/tasks/07-docs-and-release.md` (the last release ticket; read-only)
- `skills/feature-flow/SKILL.md` § Calling the conductor, The loop, Lanes

## Answer
