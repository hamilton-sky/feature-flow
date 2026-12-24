import sys

import pytest

from skywrights.compare import DONE, HUNG, NEW, OLD, compare, report
from skywrights.repo import Problem

GOOD = {"src/util.py": "def one():\n    return 1\n\n\ndef two():\n    return 2\n"}
PYTEST = f"{sys.executable} -m pytest -q -p no:cacheprovider"
TWO = {"tests/test_two.py": "from src.util import two\n\n\ndef test_two():\n    assert two() == 2\n"}


def flags(project):
    return compare(project.repo, "main", say=lambda text: None)


def test_a_new_test_that_needs_the_new_code_is_fine(project):
    project.commit("Two", {**GOOD, **TWO})
    assert flags(project) == []


def test_the_change_is_back_afterwards_and_other_files_stay(project):
    changed = {**GOOD, **TWO, "tests/test_util.py": None, "tests/conftest.py": "x = 1\n"}
    project.commit("Two", changed)
    project.write({"built.txt": "the job made this\n", "pyproject.toml": "# the job changed this\n"})
    flags(project)
    assert project.git("status", "--porcelain").split() == ["M", "pyproject.toml", "??", "built.txt"]


def test_main_with_failing_tests_says_nothing_about_the_change(project):
    project.on_main("broken", {"tests/test_bad.py": "def test_bad():\n    assert 1 == 2\n"})
    project.git("merge", "-q", "main")
    project.commit("Two", {**GOOD, **TWO})
    assert OLD not in flags(project)


def test_without_a_test_command_it_says_so(project):
    project.on_main("no command", {"skywrights/commands.md": "Test: <fill in>\n"})
    with pytest.raises(Problem, match="no `Test:` line"):
        flags(project)


@pytest.mark.parametrize("event", ["", "workflow_dispatch"])
def test_outside_a_pull_request_job_it_touches_nothing(project, monkeypatch, event):
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    project.commit("Two", {**GOOD, **TWO})
    project.write({"src/util.py": "my work\n"})
    with pytest.raises(Problem, match="only in a pull request's test job"):
        report(project.repo)
    assert (project.folder / "src/util.py").read_text() == "my work\n"


@pytest.fixture
def github(project, tmp_path_factory, monkeypatch):
    event = tmp_path_factory.mktemp("event") / "event.json"
    event.write_text('{"repository": {"default_branch": "main"}}')
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    project.git("update-ref", "refs/remotes/origin/main", "main")


def test_the_pull_request_that_sets_it_up_is_not_red(project, capsys, request):
    project.on_main("before", {"skywrights/commands.md": None})
    request.getfixturevalue("github")
    project.commit("Set up", GOOD)
    report(project.repo)
    assert "Nothing to compare yet" in capsys.readouterr().out


def test_on_github_it_leaves_notes(project, github, capsys):
    loud = "def test_two():\n    print('::notice title=skywrights tests::hello')\n    assert False\n"
    project.commit("Loud", {"src/util.py": "def one():\n    return 1 + 0\n", "tests/test_two.py": loud})
    report(project.repo)
    notes = [line for line in capsys.readouterr().out.splitlines() if line.startswith("::")]
    assert notes == [f"::notice title=skywrights tests::{DONE}"]
    project.commit("Quiet", {"tests/test_two.py": "def test_two():\n    x = 1\n    assert x\n"})
    report(project.repo)
    assert f"::warning title=skywrights tests::{NEW}" in capsys.readouterr().out


def change(project, before, remove, link=None, ignore=""):
    """Main has the files in `before`. The change removes some, and can put a link there or ignore what is there."""
    project.on_main("before", before)
    project.git("merge", "-q", "main")
    project.git("rm", "-rq", *remove)
    if link:
        (project.folder / link[0]).symlink_to(link[1])
    project.commit("After", {**GOOD, **TWO} | ({".gitignore": ignore} if ignore else {}))


def test_a_folder_that_becomes_a_link_does_not_lose_the_files_behind_it(project):
    files = {"skill.md": "a\n", "tests/test_x.py": "def test_x():\n    assert 2\n"}
    before = {f"{folder}/{name}": text for folder in ("old", "new") for name, text in files.items()}
    change(project, before, ["old"], link=("old", "new"))
    assert flags(project) == []
    assert (project.folder / "old").is_symlink() and project.git("status", "--porcelain") == ""


def test_a_file_that_becomes_a_folder_and_back(project):
    change(project, {"tool": "x", "kit/a.py": "a = 1\n"}, ["tool", "kit"])
    project.commit("The other way round", {"tool/a.py": "a = 1\n", "kit": "x"})
    assert flags(project) == []
    assert project.git("status", "--porcelain") == ""


@pytest.mark.parametrize("before", [{"built": "x"}, {"built/a.js": "x"}])
def test_what_the_job_built_where_a_removed_file_was_is_no_problem(project, before):
    change(project, before, ["built"], ignore="/built/\n")
    project.write({"built/a.js": "new", "built/b.js": "new"})
    assert flags(project) == []
    assert (project.folder / "built/b.js").read_text() == "new"


WEAK = {"tests/test_weak.py": "def test_weak():\n    assert 1\n"}


def test_one_weak_new_file_hides_behind_one_that_cannot_load(project):
    project.commit("Two", {**GOOD, **TWO, **WEAK})
    assert flags(project) == []  # all at once: test_two can't load on main's code, so everything fails


def test_with_a_test_file_line_each_new_file_runs_alone(project):
    commands = (project.folder / "skywrights/commands.md").read_text()
    project.on_main("one file", {"skywrights/commands.md": commands + "Test file: " + PYTEST + " {file}\n"})
    project.git("merge", "-q", "main")
    project.commit("Two", {**GOOD, **TWO, **WEAK})
    said = []
    assert compare(project.repo, "main", say=said.append) == [NEW]
    assert any("tests/test_weak.py" in line and "test_two" not in line for line in said if "also pass" in line)


def test_a_run_that_never_ends_is_stopped_and_named(project, monkeypatch):
    monkeypatch.setattr("skywrights.compare._minutes", lambda text: 0.03)
    slow = {"tests/test_slow.py": "import time\n\n\ndef test_slow():\n    time.sleep(60)\n"}
    project.commit("Slow", {**GOOD, **slow})
    assert flags(project) == [HUNG]
    assert project.git("status", "--porcelain") == ""
