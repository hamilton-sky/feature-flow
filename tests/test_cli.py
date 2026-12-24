import os
import subprocess
import sys
from pathlib import Path

import skywrights
from skywrights.cli import main


def test_the_words_and_the_exit_codes(project, monkeypatch, capsys):
    monkeypatch.chdir(project.folder)
    project.write({"src/util.py": "def one():\n    return 0 + 1\n"})
    assert main(["check"]) == 0
    said = capsys.readouterr().out
    assert "Files and plan: pass." in said and "This didn't run your tests." in said
    project.write({"tests/test_b.py": "def test_b():\n    assert True\n"})
    assert main(["check"]) == 1
    project.write({"migrations/1.sql": "x"})
    assert main(["check"]) == 2
    assert main(["get", "nope"]) == 3
    assert "there's no page `nope`" in capsys.readouterr().err


def test_only_a_plan_has_no_tests_to_run(project, monkeypatch, capsys):
    monkeypatch.chdir(project.folder)
    project.write({"skywrights/plans/b.md": "## Done when\n- x\n\n## Files\n- `a.py`\n"})
    assert main(["check"]) == 0
    assert "tests" not in capsys.readouterr().out


def test_the_book_works_outside_a_repo(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["book"]) == main(["book", "--full"]) == main(["get", "plan"]) == main(["search", "flaky"]) == 0
    assert "skywrights get debug:sometimes" in capsys.readouterr().out
    assert main(["check"]) == 3
    assert "isn't inside a Git repo" in capsys.readouterr().err


def test_it_starts_as_a_program(tmp_path):
    command = [sys.executable, "-m", "skywrights", "--version"]
    env = dict(os.environ, PYTHONPATH=str(Path(skywrights.__file__).parents[1]))
    done = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert done.stdout.startswith("skywrights 1.")


def test_a_review_on_this_computer(project, monkeypatch, capsys):
    import json

    from skywrights.cli import check

    monkeypatch.chdir(project.folder)
    project.commit("Small", {"src/util.py": "def one():\n    return 0 + 1\n"})
    assert check(True, ask=lambda *a: ("", "there's no key for the reviewer. Add the secret X")) == 2
    assert "claude setup-token" in capsys.readouterr().out
    bad = {"severity": "major", "where": "src/util.py:2", "problem": "wrong", "fix": "fix it"}
    said = {"done_when": [{"number": 1, "line": "x", "met": "yes", "proof": "p"}], "questions": [], "problems": [bad]}
    assert check(True, ask=lambda *a: (json.dumps(said), "")) == 1
    assert "major: src/util.py:2: wrong" in capsys.readouterr().out
    project.write({"src/util.py": "def one():\n    return 1 + 0\n"})
    assert check(True, ask=lambda *a: (json.dumps(said), "")) == 2
    assert "only what is committed" in capsys.readouterr().out
