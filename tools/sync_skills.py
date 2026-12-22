"""Write every generated copy of a skill or role from its one source, or check that none has drifted.

The sources are skills/<name>/ (Claude Code wording), agents/ (the role files) and, for Codex only,
adapters/codex/skywrights/agents/openai.yaml. Everything else is generated:

  .claude/skills/<name>/**           a byte copy of skills/<name>/**
  .claude/agents/*.md                a byte copy of agents/*.md
  adapters/codex/skywrights/**       skills/skywrights/** with the Codex header, then the host rules below
  .agents/skills/skywrights/**       a copy of adapters/codex/skywrights/**
  .agents/skills/<other>/**          skills/<other>/** with the Codex header on its SKILL.md
  .agents/flow-roles/*.md            agents/*.md without their frontmatter

The host rules are the pairs in tools/codex_rules.json: [old, new] text, each found exactly once across
the skill's files. A rule that no longer matches stops the run: change the source and the rule together.

    python tools/sync_skills.py          write the generated files
    python tools/sync_skills.py --check  list the ones that differ and exit 1
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from skywrights.commands.install import codex_header, role_body  # noqa: E402

RULES = os.path.join(ROOT, "tools", "codex_rules.json")
MAIN = "skywrights"
SKIP = (".DS_Store",)


def _lf(data):
    return data.replace(b"\r\n", b"\n")


def _files(top):
    found = {}
    for here, dirs, names in os.walk(top):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(names):
            if name in SKIP or name.endswith(".pyc"):
                continue
            path = os.path.join(here, name)
            with open(path, "rb") as handle:
                found[os.path.relpath(path, top).replace(os.sep, "/")] = _lf(handle.read())
    return found


def _rules():
    with open(RULES, encoding="utf-8") as handle:
        return [tuple(pair) for pair in json.load(handle)]


def apply_rules(texts, rules):
    """Replace each rule's old text by its new text, once, wherever it is in texts ({name: str}).
    Every rule must match exactly once in all the files together, and no two may overlap."""
    spans = {name: [] for name in texts}
    for old, new in rules:
        hits = [(name, at) for name, text in texts.items() for at in _all(text, old)]
        if len(hits) != 1:
            raise SystemExit("codex rule matches %d times, not once: %r" % (len(hits), old[:80]))
        name, at = hits[0]
        spans[name].append((at, at + len(old), new))
    out = {}
    for name, text in texts.items():
        pieces, last = [], 0
        for start, end, new in sorted(spans[name]):
            if start < last:
                raise SystemExit("two codex rules overlap in %s near %r" % (name, text[start:start + 60]))
            pieces.append(text[last:start])
            pieces.append(new)
            last = end
        pieces.append(text[last:])
        out[name] = "".join(pieces)
    return out


def _all(text, old):
    at = text.find(old)
    while at >= 0:
        yield at
        at = text.find(old, at + 1)


def codex_skill(source_files):
    """The Codex copy of the skywrights skill folder: {relative path: bytes}."""
    texts = {}
    for rel, data in source_files.items():
        if rel.endswith(".md"):
            texts[rel] = codex_header(data).decode("utf-8") if rel == "SKILL.md" else data.decode("utf-8")
    done = apply_rules(texts, _rules())
    out = dict(source_files)
    for rel, text in done.items():
        out[rel] = text.encode("utf-8")
    return out


def expected():
    """Every generated file the repo should hold: {path from the root: bytes}."""
    want = {}
    skills = os.path.join(ROOT, "skills")
    names = sorted(d for d in os.listdir(skills) if os.path.isdir(os.path.join(skills, d)))
    for name in names:
        files = _files(os.path.join(skills, name))
        for rel, data in files.items():
            want[".claude/skills/%s/%s" % (name, rel)] = data
        if name == MAIN:
            codex = codex_skill(files)
            with open(os.path.join(ROOT, "adapters/codex/skywrights/agents/openai.yaml"), "rb") as handle:
                codex["agents/openai.yaml"] = _lf(handle.read())
            for rel, data in codex.items():
                want["adapters/codex/skywrights/" + rel] = data
                want[".agents/skills/skywrights/" + rel] = data
        else:
            for rel, data in files.items():
                want[".agents/skills/%s/%s" % (name, rel)] = codex_header(data) if rel == "SKILL.md" else data
    for rel, data in _files(os.path.join(ROOT, "agents")).items():
        if rel.endswith(".md"):
            want[".claude/agents/" + rel] = data
            want[".agents/flow-roles/" + rel] = role_body(data)
    return want


def _current(rel):
    try:
        with open(os.path.join(ROOT, rel), "rb") as handle:
            return _lf(handle.read())
    except OSError:
        return None


def drift():
    """The generated paths whose file is missing or differs from what the script would write."""
    return sorted(rel for rel, data in expected().items() if _current(rel) != data)


def main(argv):
    if argv not in ([], ["--check"]):
        sys.stderr.write(__doc__)
        return 2
    if argv:
        bad = drift()
        for rel in bad:
            print("differs: " + rel)
        if bad:
            print("run: python tools/sync_skills.py")
        return 1 if bad else 0
    for rel, data in sorted(expected().items()):
        if _current(rel) != data:
            path = os.path.join(ROOT, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(data)
            print("wrote " + rel)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
