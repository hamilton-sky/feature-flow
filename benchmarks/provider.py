#!/usr/bin/env python3
"""Temporary PATH adapter. Keep the provider's stdin, reply file, output and exit code intact."""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROLES = ("builder", "reviewer", "tester", "architect", "designer", "po", "advisor", "other")
MODEL = re.compile(r"(?:gpt-\d(?:\.\d+)?(?:-codex|-mini|-pro|-astra|-luna|-sol)?|claude-(?:sonnet|opus|haiku)-\d(?:-\d+){0,2})(?:-\d{8})?")
DENIED = re.compile(r"permission denied|operation not permitted|not allowed to|permission error", re.I)


def arguments(engine, argv):
    if engine == "codex":
        return (argv + ([] if "--json" in argv else ["--json"]) + ([] if "--ephemeral" in argv else ["--ephemeral"])
                + ["--ignore-user-config"])
    tools = ",".join(dict.fromkeys(rule.split("(")[0] for rule in argv[argv.index("--allowedTools") + 1].split(",")))
    return argv + ["--no-session-persistence", "--strict-mcp-config", "--tools", tools] + (
        [] if "--model" in argv else ["--model", "sonnet"])


def restricted(engine, argv):
    args = arguments(engine, argv)
    if engine == "codex":
        mode = args[args.index("--sandbox") + 1]
        expected = Path.cwd() / ".git"
        if mode == "read-only" and "--add-dir" not in args:
            return args
        if (mode == "workspace-write" and args.count("--add-dir") == 1 and not expected.is_symlink()
                and Path(args[args.index("--add-dir") + 1]) == expected):
            return args
        raise ValueError("unexpected Codex sandbox or Git directory")
    index = args.index("--allowedTools") + 1
    tools = args[index].split(",")
    if any(rule == "Bash" or rule.startswith("Bash(") for rule in tools):
        tools = [rule for rule in tools if rule != "Bash" and not rule.startswith("Bash(")]
        commands = ["git status:*", "git log:*", "git diff:*", "git show:*", "git rev-parse HEAD",
                    "python3 -m unittest test_public test_solution", 'python3 -c "from solution import solve"']
        if not os.environ.get("BENCH_DIRECT") and os.environ.get("BENCH_STATUS"):
            status = shlex.quote(os.environ["BENCH_STATUS"])
            commands += [f"python3 {status} sample" + flag for flag in ("", " --next", " --counts")]
        if "Write" in tools:
            commands += ["git add:*", "git commit -m:*"]
        tools.extend("Bash(" + command + ")" for command in commands)
    args[index] = ",".join(tools)
    return args


def role(engine, argv, prompt):
    if os.environ.get("BENCH_DIRECT") == "1":
        return "direct"
    if engine == "claude":
        name = argv[argv.index("--agent") + 1].split("-", 1)[-1]
        return name if name in ROLES else "other"
    first = prompt.decode("utf-8", "replace").lstrip()
    found = re.match(r"Read (.+) in full \(its sha256 is [a-f0-9]{64}\)", first)
    if found:
        path = Path(found[1])
        if path.parent.resolve() == Path.cwd() / ".skywrights/state" and not path.is_symlink():
            with path.open(encoding="utf-8") as handle:
                first = handle.readline()
    if first.startswith("Read the approved spec"):
        return "advisor"
    if first.startswith("You are the product owner"):
        return "po"
    for name in ROLES:
        if first.startswith("You are the " + name):
            return name
    return "other"


def counts(usage, engine):
    keys = ["input_tokens", "output_tokens"]
    if engine == "claude":
        keys += ["cache_read_input_tokens", "cache_creation_input_tokens"]
    if isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0 for k in keys):
        return sum(usage[k] for k in keys)
    return None


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def receipt(engine, name, stdout, stderr, code):
    totals, models, denials = [], [], 0
    failed = code != 0
    try:
        if engine == "claude":
            data = json.loads(stdout, object_pairs_hook=unique)
            if not isinstance(data, dict):
                raise ValueError("missing result")
            totals.append(counts(data.get("usage"), engine))
            models.append(data.get("model"))
            if isinstance(data.get("modelUsage"), dict):
                models.extend(data["modelUsage"])
            if isinstance(data.get("permission_denials"), list):
                denials = len(data["permission_denials"])
            failed |= data.get("is_error") is True
        else:
            # JSONL separates events with LF only. Unicode separators are legal string content.
            for line in stdout.split("\n"):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line, object_pairs_hook=unique)
                    if not isinstance(event, dict):
                        raise ValueError("bad event")
                except ValueError:
                    totals.append(None)
                    continue  # Later failure and permission events still matter.
                models.append(event.get("model"))
                if event.get("type") == "turn.completed":
                    totals.append(counts(event.get("usage"), engine))
                if event.get("type") == "turn.failed":
                    failed = True
                    totals.append(None)
                item = event.get("item")
                if isinstance(item, dict) and item.get("exit_code") and DENIED.search(str(item.get("aggregated_output"))):
                    denials += 1
    except ValueError:
        totals.append(None)
    if failed and not denials and DENIED.search(stderr + stdout):
        denials = 1
    known = {m for m in models if isinstance(m, str) and MODEL.fullmatch(m)}
    if len(known) > 1:
        failed = True
    model = known.pop() if len(known) == 1 else "default"
    return dict(role=name, outcome=("permission" if denials else "error") if failed else "ok",
                model=model, tokens=sum(totals) if totals and None not in totals else None, denials=denials)


def main():
    engine = Path(sys.argv[0]).name
    argv = sys.argv[1:]
    prompt = sys.stdin.buffer.read()
    name = role(engine, argv, prompt)
    directory = Path(os.environ["BENCH_RECEIPTS"])
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False, mode="w") as handle:
        partial = Path(handle.name)
        json.dump(dict(role=name, outcome="timeout", model="default", tokens=None, denials=0), handle)
    path = partial.with_suffix(".json")
    partial.replace(path)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BENCH_", "SKYWRIGHTS_"))}
    if "BENCH_HOME" in os.environ:
        env["HOME"] = os.environ["BENCH_HOME"]
    env["PATH"] = env["PATH"].split(os.pathsep, 1)[-1]
    if engine == "codex":
        env["PATH"] = env["PATH"].removeprefix(str(directory.parent / "checks") + os.pathsep)
    try:
        command = [os.environ["BENCH_EXECUTABLE"]] + restricted(engine, argv)
        done = subprocess.run(command, env=env, input=prompt, capture_output=True)
    except (OSError, ValueError) as err:
        done = subprocess.CompletedProcess(argv, 126, b"", str(err).encode())
    record = receipt(engine, name, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"),
                     done.returncode)
    partial.write_text(json.dumps(record), encoding="utf-8")
    partial.replace(path)
    sys.stdout.buffer.write(done.stdout)
    sys.stderr.buffer.write(done.stderr)
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
