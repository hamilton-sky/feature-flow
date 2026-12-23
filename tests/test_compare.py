import pytest

from skywrights.compare import DONE, NEW, OLD, compare, report
from skywrights.repo import Problem

GOOD = {"src/util.py": "def one():\n    return 1\n\n\ndef two():\n    return 2\n"}
TWO = {"tests/test_two.py": "from src.util import two\n\n\ndef test_two():\n    assert two() == 2\n"}


def flags(project):
    return compare(project.repo, "main", say=lambda text: None)


def test_a_new_test_that_needs_the_new_code_is_fine(project):
    project.commit("Two", {**GOOD, **TWO})
    assert flags(project) == []


def test_the_files_are_put_back_exactly(project):
    changed = {**GOOD, **TWO, "tests/test_util.py": None, "tests/conftest.py": "x = 1\n"}
    project.commit("Two", changed)
    before = {p: p.read_bytes() for p in project.folder.rglob("*") if p.is_file() and ".git" not in p.parts}
    flags(project)
    after = {p: p.read_bytes() for p in project.folder.rglob("*") if p.is_file() and ".git" not in p.parts}
    assert before == after
    assert project.git("status", "--porcelain") == ""


def test_main_with_failing_tests_says_nothing_about_the_change(project):
    project.on_main("broken", {"tests/test_bad.py": "def test_bad():\n    assert 1 == 2\n"})
    project.git("merge", "-q", "main")
    project.commit("Two", {**GOOD, **TWO})
    assert OLD not in flags(project)


def test_open_work_is_never_touched(project):
    project.commit("Two", {**GOOD, **TWO})
    project.write({"src/util.py": "my work\n"})
    with pytest.raises(Problem, match="commit your changes first"):
        flags(project)
    assert (project.folder / "src/util.py").read_text() == "my work\n"


def test_without_a_test_command_it_says_so(project):
    project.on_main("no command", {"skywrights/commands.md": "Test: <fill in>\n"})
    with pytest.raises(Problem, match="no `Test:` line"):
        flags(project)


def test_on_github_it_leaves_notes_that_the_tests_cannot_write(project, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    loud = "def test_two():\n    print('::notice title=skywrights tests::hello')\n    assert False\n"
    project.commit("Loud", {"src/util.py": "def one():\n    return 1 + 0\n", "tests/test_two.py": loud})
    report(project.repo)
    notes = [line for line in capsys.readouterr().out.splitlines() if line.startswith("::")]
    assert notes == [f"::notice title=skywrights tests::{DONE}"]
    project.commit("Quiet", {"tests/test_two.py": "def test_two():\n    x = 1\n    assert x\n"})
    report(project.repo)
    assert f"::warning title=skywrights tests::{NEW}" in capsys.readouterr().out
