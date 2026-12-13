# Add the subagent fallback: WAKE spawn, and the next drive picks up the replies

Type: task
Status: open
Blocked by: 01, 02, 03
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/thin-orchestrator/acceptance -p "test_story_6_*.py" -v
Touches: feature_flow/commands/drive.py, feature_flow/commands/drive_spawn.py, feature_flow/commands/launch.py, tests/py/test_drive_spawn.py, tests/py/test_launch.py

Let `drive` run on a host with no agent CLI (spec.md, Story 6, Edge cases, Decisions "How the subagent fallback hands back a step", Interfaces "Command", "Output", "Pending spawn file"). The user decided this at plan approval, 2026-12-13. It builds on `drive` as ticket 03 leaves it (`feature_flow/commands/drive.py`, new in ticket 02, with its usage checks and progress timer).

- `feature_flow/commands/launch.py` (new in ticket 01): `get("subagent")` returns a launcher with the name `subagent` that starts nothing (`run` raises `NotImplementedError`; `drive` never calls it), and `MODELS["subagent"]` with the same defaults as the `claude` row, so `models("subagent", environ)` applies `FLOW_MODELS` as for any launcher.
- `feature_flow/commands/drive.py` (new in ticket 02): the launcher is `--launcher`, else `FLOW_LAUNCHER`, else `claude`; an unknown `FLOW_LAUNCHER` is an exit 2 naming it, with the other usage checks. Where `drive` would start the agents of a step (the scouts, the builder, the reviewer or both of a `pair`, a consultant, the tester, a decider) and the launcher is `subagent`, it calls the new module instead of the launcher.
- New module `feature_flow/commands/drive_spawn.py` (new), standard library only, under 700 lines:
  - `hand_out(...)`: for each agent of the step, a prompt file under `.feature-flow/state/` (for a scout, the `scout-prompt <k>` text; for the others, the conductor's own `PROMPT-FILE` path and sha256) and a reply file `.feature-flow/state/spawn-<feature>-<n>.txt` that does not exist yet; writes `.feature-flow/state/spawn-<feature>.json` owner-only, through a temporary file and a rename, in the shape spec.md gives; returns the `WAKE spawn: ...` text spec.md's Output gives, which `drive` prints as its one wake after rewriting the handoff file.
  - `pick_up(...)`, called by `drive` before its first conductor call when the pending file exists: a file that does not parse, whose `digest` is not `FLOW_TRUST`, or that names a prompt or reply path outside `.feature-flow/state/` is `WAKE stop` naming it, and the file stays. A reply file missing or empty for any agent is `WAKE spawn` naming only those agents, with no conductor call. Otherwise it returns the replies in order, and `drive` carries the recorded step on exactly as it does after the launcher returns: the scouts' replies into their `SCOUT` files, then `prompt file` and the role; a review's replies, first then second, into `flow-review-<feature>.txt`, then `verdict` and `next`; an ask's into `flow-ask-<feature>.txt`; a decide's into `flow-decide-<feature>.txt`; a build's `next --after-build <ticket> <sha>` from the recorded `BUILD` line. The pending file is removed once the first conductor call after the pick-up prints `TRUST`.
- Tests in `tests/py/test_drive_spawn.py` (new), with the fixture of `tests/py/test_drive.py`: with `FLOW_LAUNCHER=subagent`, one `WAKE spawn` naming `ticket-builder`, its prompt file with the named sha256 and its reply file, no agent started, and a fresh handoff file; the test then does the builder's work with the fake script, writes the reply, runs `drive` again with the printed digest, and sees `WAKE spawn` naming `ticket-reviewer`, not the builder; carrying on that way reaches `WAKE done`; a `pair` review or a step with scouts names every agent; a second `drive` with a reply missing names only that agent and leaves the ticket open; a wrong digest, a pending file that does not parse and a reply path outside the state folder each give `WAKE stop` and leave the file; `--launcher fake:<script>` wins over `FLOW_LAUNCHER=subagent`; an unknown `FLOW_LAUNCHER` exits 2. In `tests/py/test_launch.py`: `get("subagent")` and its model defaults.

## Not in this ticket

- The skill telling the orchestrator what to do on `WAKE spawn`, and the docs of `FLOW_LAUNCHER`: ticket 04.
- Lanes with the subagent fallback: a lane word is still `WAKE lanes` (spec.md, Decisions).

## Done when

- `python3 -m unittest discover -s tests/py -p "test_drive_spawn.py"` prints `OK`, with the cases above.
- `test_launch.py`, `test_drive.py` and `test_drive_progress.py` still print `OK`.
- The layout rules still hold: `test_layout.py` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_drive_spawn.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_launch.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_drive_progress.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_layout.py"
prints OK
```

## Reference

- spec.md § Story 6, Edge cases, Design, Decisions, Interfaces (Command, Output, Pending spawn file), Risks
- `skills/feature-flow/SKILL.md` § The loop (read-only: how the session spawns each role and saves its reply today)
- `feature_flow/infra/state.py` (`STATE_DIR`, `file_path`)

## Answer
