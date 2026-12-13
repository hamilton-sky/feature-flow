# Add the launchers and the one model table

Type: task
Status: resolved
Blocked by: —
Test first: yes
Level: 3
Floor: allow flow-edit
Builder: backend
Reviewer: security
Acceptance: python3 -m unittest discover -s plans/thin-orchestrator/acceptance -p "test_story_3_*.py" -v
Touches: feature_flow/commands/launch.py, tests/py/test_launch.py

Add the module that starts one role as a fresh headless agent and gives back its reply (spec.md, Story 3, Interfaces "Launcher", Decisions on the role definition, the permissions and the model table). It runs nothing of the conductor; the loop that calls it is a later ticket.

- New module `feature_flow/commands/launch.py` (new), standard library only, under 700 lines:
  - `ROLE_KEYS`: agent name to role key, as spec.md lists (`ticket-builder` builder, `ticket-reviewer` reviewer, `flow-tester` tester, `flow-scout` scout, `flow-web` web, `flow-architect` architect, `flow-designer` designer, `flow-po` po, `flow-advisor` advisor). An agent name not in it (a `DECIDE` role) is the role key `decider`.
  - `MODELS = {"claude": {...}, "codex": {...}}` as spec.md's Decisions give it, and `models(launcher, environ)` applying `FLOW_MODELS` (`<role>=<model>` pairs, comma separated; `default` drops the model). A part with no `=` or an unknown role key raises `ValueError` naming the part.
  - `role_file(scripts, agent, top)`: the role's front matter from the file `feature_flow.conductor.prompts.find_file(scripts, "agents", agent + ".md", top)` finds (the copy `flow-trust.py` hashes): its `name`, `description`, `tools` list, `model`, the body, and the `PreToolUse` hook command when there is one. The agent files have one fixed shape; `tests/py/test_readonly_hook.py` (`hook_code`) shows how the hook's block scalar reads. No YAML library.
  - `get(name)`: the launcher for `claude`, `codex` or `fake:<script>`; anything else raises `ValueError`.
  - Each launcher has `command(agent, prompt, repo, reply_file)` returning the argv list, and `run(agent, prompt, repo, reply_file)` running it with the repo as working folder, the prompt on stdin, and an environment copied from `os.environ` without `FLOW_SESSION` and `FLOW_TRUST`; it returns the reply text. A command that cannot start raises `OSError` (the caller wakes on it). A non-zero exit still returns whatever reply there is, maybe empty.
  - Claude Code: `claude -p --agents <json> --agent <agent> --output-format json --allowedTools <the role's tools, comma separated> --permission-prompts none`, plus `--model <model>` when the table gives one. The JSON defines the one agent: `description`, `prompt` (the role body), `tools`, `model` when set, and `hooks` (`{"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": ...}]}]}`) when the role file has the hook. The reply is the JSON output's `result`; output that is not JSON is returned as it is.
  - Codex: `codex exec --sandbox read-only` for a role whose tools have no `Edit` or `Write`, else `--sandbox workspace-write --add-dir <the repo's git folder>` (from `git rev-parse --git-common-dir`); `-m <model>` when set; `-o <reply_file>`; the prompt on stdin with `-` as the prompt argument. The reply is the file's text.
  - Fake: `<sys.executable> <script> <agent> <model or default>`; the reply is its stdout.
- Tests in `tests/py/test_launch.py` (new), with `unittest`, no network and no real agent: the Claude argv for the builder and the reviewer (the reviewer's JSON carries the role file's hook command; the builder's has no hooks); the default models (builder, tester, reviewer `sonnet`; scout, web `haiku`; po none); `FLOW_MODELS` changing one role and `default` dropping one; a bad `FLOW_MODELS` part; the Codex argv for a reader and a writer; an unknown launcher name; the fake launcher run on a small script that prints its arguments and whether `FLOW_SESSION` and `FLOW_TRUST` are in its environment (they are not); a launcher whose command does not exist raising `OSError`.

## Not in this ticket

- The loop that asks the conductor and decides which role to start, the reply files and the wakes: ticket 02.
- The progress line: ticket 03.
- Documenting `FLOW_MODELS`: ticket 04.

## Done when

- `python3 -m unittest discover -s tests/py -p "test_launch.py"` prints `OK`.
- The layout rules still hold: `python3 -m unittest discover -s tests/py -p "test_layout.py"` prints `OK`.
- The read-only hook test is unchanged and passes: `python3 -m unittest discover -s tests/py -p "test_readonly_hook.py"` prints `OK`.

```check
# The conductor runs this block before review.
$ python3 -m unittest discover -s tests/py -p "test_launch.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_layout.py"
prints OK
$ python3 -m unittest discover -s tests/py -p "test_readonly_hook.py"
prints OK
```

## Reference

- spec.md § Story 3, Design, Decisions, Interfaces (Launcher), Risks
- map.md § Decisions so far (the Claude Code and Codex flags, with their docs)
- `feature_flow/conductor/prompts.py` (`find_file`, `ROLES`), `agents/*.md` front matter (read-only), `tests/py/test_readonly_hook.py` (`hook_code`)

## Answer

- **Built**: `feature_flow/commands/launch.py` (new, 184 lines: `ROLE_KEYS`, `MODELS`, `models`, `role_file`, `get`, the `Claude`, `Codex` and `Fake` launchers) and `tests/py/test_launch.py` (new, 11 tests; committed alone first, it failed on the missing module).
- **Proof**: `python3 -m unittest discover -s tests/py -p "test_launch.py"` printed `Ran 11 tests ... OK`; `-p "test_layout.py"` printed `Ran 7 tests ... OK`; `-p "test_readonly_hook.py"` printed `Ran 3 tests ... OK`. Extra: the story 3 acceptance (`-p "test_story_3_*.py"`) printed `Ran 12 tests ... OK`; the Smoke command exited 0. The whole Test command: left to the conductor's gate.
- **Decisions**: the Codex argv puts the prompt argument `-` right after `exec` and `--sandbox` last, because the acceptance test reads the values after `--sandbox` up to the next `--option`. `models()` and the fake launcher use the `claude` row for a launcher name not in `MODELS` (`fake`, later `subagent`). The role file is found with `doctor.scripts_folder(repo)` then `prompts.find_file`. The `--agents` definition takes the table's model, else the role file's own model unless it is `inherit`. `Codex.run` deletes a stale reply file before the run and returns `""` when none is written.
- **Shortcuts taken**: the front matter reader is line based and knows only the shape the agent files have (`name`, `description`, `model` as one line, `tools` as a `- ` list, the one hook block); a folded or multi-line `description` is not supported. It stops working if an agent file changes that shape; `tests/py/test_launch.py` reads real agent files, so it would fail.
- **For later tickets**: `command()` reads `FLOW_MODELS` from `os.environ`, and raises `ValueError` for a bad part, so ticket 02 should call `launch.models(name, os.environ)` at start to exit 2 early. `get()` takes no `subagent`. `Launcher.run` ignores the exit code and returns the reply text only; `OSError` means the command could not start.


## Review findings (round 1, gate (full))

gate: output in /home/user/feature-flow/.feature-flow/state/gate-thin-orchestrator.log
gate: attempt output in /home/user/feature-flow/.feature-flow/state/gate-attempts/gate-thin-orchestrator.log.d/tmpjx_lr_am.log
gate: Test: bash tests/run.sh
gate: Test failed after 9m32s. the last lines of its output:
  ok    the Codex skill saves the review reply in .feature-flow/state/
smoke-real.sh, prepare only
  ok    --prepare builds the project without any model installed
  ok    it says no model was called
  ok    and tells a codex user what to type
  ok    the project is installed for codex only
  ok    the plan passes the ticket check
  ok    and the first ticket is the one that is ready
  ok    it is one clean commit
  ok    a folder that is not empty is refused
  ok    --prepare defaults to claude
  ok    and tells a claude user what to type
  ok    the project is installed for claude only
  ok    without RUN_REAL or --prepare nothing runs
  ok    RUN_REAL=1 without --interactive runs nothing either
  ok    an unknown FLOW_AGENT is refused
  ok    and the script itself says what is allowed
  ok    and it creates nothing
  ok    --prepare without a folder is refused
  ok    --interactive without RUN_REAL is refused
  ok    an unknown option is refused
  ok    --interactive: a session that ends without HANDOFF, DONE or STOP exits 1
  ok    and says so
  ok    and prints the recovery command
  ok    and starts no second session
  ok    the session is started as a user would type it
smoke-real.sh, the prepared demo driven through the checks
  ok    the demo drive: next hands out BUILD for 01
  ok    the demo reaches REVIEW with the checks on
  ok    and the log has GATE-PASS
  ok    and GUARD-PASS
  ok    and DONEWHEN-PASS
  ok    and TESTFIRST-PASS
  ok    after one PASS the demo gets its second REVIEW
  ok    after the second PASS it gets BUILD for 02
  ok    the demo with test and code in one commit is built again
  ok    with a test first finding
  ok    and TESTFIRST-FAIL in the log

466 passed, 1 failed


## Review fixes (round 1)

- Gate failure `the conductor and Forkboard import only the standard library`: the check in `tests/run.sh` greps every line starting with `import` or `from`, and the first line of a docstring paragraph in `launch.py` began with `from one table`. I reworded it to `comes from one table` so no docstring line starts with `from `. Only the docstring changed. After the fix the module's only top-level import lines are standard library or `feature_flow`; `test_launch.py` (11), `test_layout.py` (7) and `test_readonly_hook.py` (3) all print OK. The whole Test command is left to the conductor's gate. (The local `grep` is ugrep and rejects that check's pattern, so I confirmed with `grep -nE '^(import|from) '` on the file instead.)
