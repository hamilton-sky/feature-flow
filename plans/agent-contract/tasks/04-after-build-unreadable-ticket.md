# Stop with the cause when the after-build ticket cannot be read

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/agent-contract/acceptance -p "test_story_4_*.py" -v
Touches: scripts/flow-trust.py, skills/feature-flow/SKILL.md, adapters/codex/feature-flow/SKILL.md, .claude/skills/feature-flow/SKILL.md, .agents/skills/feature-flow/SKILL.md, feature_flow/commands/blocks.py, tests/py/test_trust_after_build.py

Fix bug A (spec.md, Problem and Story 4). Given a ticket number such as `07` after `--after-build`, the trusted runner cannot read `<sha>:07`. `allows_flow_edit` returns False, and the refusal falls through to `diagnose`, which prints the tampering-like `flow files changed since the last step`.

- In `scripts/flow-trust.py`, split the blob read out of `allows_flow_edit` into a helper that returns the ticket's text at the sha, or `None` when it cannot be read. Unreadable means a bad sha, a path outside the top, a failed git call, or a missing blob. `allows_flow_edit` keeps its rules and returns False for `None`.
- In `supervise`, where `flow_edit` returned `None` and before the `NEW_FEATURE` and `diagnose` refusals: when `after` is given and the helper returns `None`, refuse with a new message constant. It names the ticket as given and the sha, says the ticket cannot be read there, and shows `--after-build <ticket path> <sha>` (spec.md, Interfaces). No flow edit is accepted, and the conductor does not run.
- Leave the path with no digest change alone: `--after-build` with any ticket stays accepted and ignored there.
- Re-pin the new LF sha256 of `scripts/flow-trust.py` in `skills/feature-flow/SKILL.md`, `adapters/codex/feature-flow/SKILL.md`, `.claude/skills/feature-flow/SKILL.md`, `.agents/skills/feature-flow/SKILL.md` and `_RUNNER_PIN` in `feature_flow/commands/blocks.py`. Copy the two installed skill files from a temporary install (`python3 install.py <temp folder> --agent all`), never into this repo. `tests/py/test_skill_trust.py` and `tests/py/test_own_install.py` prove they match.
- Tests in `tests/py/test_trust_after_build.py` (new), built like the flow-edit tests in `tests/py/test_trust_runner.py`:
  - after a flow-file change, a ticket number, a missing path, a path outside the repo and a non-hex sha each get the new STOP, exit 1, no `FLOW-EDIT` line, and no `flow files changed since the last step`;
  - a readable ticket with `Floor: allow flow-edit` is still accepted;
  - a readable ticket without it still gets today's refusal;
  - with no change, a ticket number is accepted and ignored.

## Not in this ticket

- Any change to the skill's instructions for the session: only the pinned sha changes here.
- The `--after-build` parsing in `parse`: unchanged.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_trust_after_build.py"` prints `OK`.
- The pinned sha256 matches the runner everywhere, and the installed copies match a fresh install (the skill-trust and own-install checks below print `OK`).
- The existing trust tests pass (the checks below print `OK`).

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_trust_after_build.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_skill_trust.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_own_install.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_trust_runner.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_trust_drive.py"
prints OK
```

## Reference

- spec.md § Problem (bug A), Story 4, Interfaces (`scripts/flow-trust.py`), Decisions (when the after-build stop fires)
- `scripts/flow-trust.py` (`allows_flow_edit`, `flow_edit`, `supervise`, `diagnose`), CONTRIBUTING.md (re-pinning the sha)

## Answer

**Built**: `scripts/flow-trust.py` (new `read_ticket` helper returning the text or None; `allows_flow_edit` built on it; new `UNREADABLE` constant; `supervise` refuses with it, before NEW_FEATURE and diagnose, when `after` is given and the ticket cannot be read), the pinned sha256 in the four SKILL.md copies and `_RUNNER_PIN` in `feature_flow/commands/blocks.py`, and `tests/py/test_trust_after_build.py` (new, committed alone first as `9648f42`, 6 of 9 failed for the right reason).

**Proof**:
- `python3 -m unittest discover -s tests/py -p "test_trust_after_build.py"`: Ran 9 tests, OK.
- `test_skill_trust.py`: Ran 10, OK. `test_own_install.py`: Ran 2, OK. Installed copies equal a fresh `install.py <tmp> --agent all` (cmp, both identical).
- `test_trust_runner.py`: Ran 77, OK. `test_trust_drive.py`: Ran 11, OK.
- Story 4 acceptance (`test_story_4_*.py`): Ran 6, OK. Smoke parse check: ok.
- New pin: 8b42d34b48602023414dab6026a540b4eb3bdcf12bffc228227abbbb8870908f (3 times in each skill file, once in blocks.py; old hash is nowhere in the repo).

**Decisions**: The stop message is `STOP cannot read the ticket <ticket> at <sha>, so no flow edit can be accepted. pass the ticket's path in the repo and a commit: --after-build <ticket path> <sha>`. The ticket and sha are cut at 200 and 64 characters. `recovery` and the `--diagnose` path are unchanged (they still use `allows_flow_edit`, which returns False for unreadable).

**Shortcuts taken**: none.

**For later tickets**: `scripts/flow-trust.py` changed, so its sha256 is now the value above. Ticket 07 (release notes) should not need the pin, but any later edit to the runner needs another re-pin in the same five files.
