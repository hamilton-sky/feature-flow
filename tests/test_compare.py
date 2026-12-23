import signal
import subprocess
import sys
import time

import pytest

from skywrights.compare import DONE, NEW, OLD, compare, put_back, report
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


def test_the_pull_request_that_sets_it_up_is_not_red(project, capsys):
    project.on_main("before", {"skywrights/commands.md": None})
    project.commit("Set up", GOOD)
    report(project.repo)
    assert "Nothing to compare yet" in capsys.readouterr().out


def test_on_github_it_leaves_notes(project, tmp_path_factory, monkeypatch, capsys):
    event = tmp_path_factory.mktemp("event") / "event.json"
    event.write_text('{"repository": {"default_branch": "main"}}')
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    project.git("update-ref", "refs/remotes/origin/main", "main")
    loud = "def test_two():\n    print('::notice title=skywrights tests::hello')\n    assert False\n"
    project.commit("Loud", {"src/util.py": "def one():\n    return 1 + 0\n", "tests/test_two.py": loud})
    report(project.repo)
    notes = [line for line in capsys.readouterr().out.splitlines() if line.startswith("::")]
    assert notes == [f"::notice title=skywrights tests::{DONE}"]
    project.commit("Quiet", {"tests/test_two.py": "def test_two():\n    x = 1\n    assert x\n"})
    report(project.repo)
    assert f"::warning title=skywrights tests::{NEW}" in capsys.readouterr().out


def test_a_file_that_git_stops_tracking_is_not_lost(project):
    project.on_main("secret", {".env": "KEY=old\n"})
    project.git("merge", "-q", "main")
    project.write({".env": "KEY=real\n"})
    project.git("rm", "-q", "--cached", ".env")
    project.commit("Stop tracking", {".gitignore": ".env\n", **GOOD, **TWO})
    with pytest.raises(Problem, match=".env is on your disk"):
        flags(project)
    assert (project.folder / ".env").read_text() == "KEY=real\n"


def test_a_file_that_git_was_told_not_to_look_at_is_not_lost(project):
    project.commit("Two", {**GOOD, **TWO})
    project.git("update-index", "--assume-unchanged", "src/util.py")
    project.write({"src/util.py": "mine\n"})
    with pytest.raises(Problem, match="src/util.py is on your disk"):
        flags(project)
    assert (project.folder / "src/util.py").read_text() == "mine\n"


def test_a_folder_with_files_git_does_not_have_is_not_lost(project):
    project.on_main("one file", {"tool": "x", ".gitignore": "*.log\n"})
    project.git("merge", "-q", "main")
    project.write({"tool": None})
    project.commit("A folder now", {"tool/a.py": "a = 1\n", **GOOD, **TWO})
    flags(project)
    assert (project.folder / "tool/a.py").exists() and project.git("status", "--porcelain") == ""
    project.write({"tool/my.log": "mine"})
    with pytest.raises(Problem, match="tool is a folder"):
        flags(project)
    assert (project.folder / "tool/my.log").read_text() == "mine" and project.git("status", "--porcelain") == ""


SLOW = "import time, pathlib\n\n\ndef test_slow():\n    pathlib.Path('.git/started').touch()\n    time.sleep(30)\n"


@pytest.mark.parametrize("how", [signal.SIGTERM, signal.SIGKILL])
def test_a_stopped_run_puts_the_files_back(project, how):
    project.commit("Slow", {**GOOD, "tests/test_slow.py": SLOW})
    command = [sys.executable, "-c", "from skywrights.cli import main; main(['check', '--tests'])"]
    running = subprocess.Popen(command, cwd=project.folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started = project.folder / ".git/started"
    wait(started.exists)
    with pytest.raises(Problem, match="is running in this folder"):
        flags(project)
    running.send_signal(how)
    running.wait(10)
    swapped = "two" not in (project.folder / "src/util.py").read_text()
    assert swapped == (how == signal.SIGKILL)
    if swapped:
        project.write({"src/util.py": "my edit\n"})
        put_back(project.repo, say=lambda text: None)
        assert (project.folder / ".git/skywrights-kept-1/src/util.py").read_text() == "my edit\n"
    assert project.git("status", "--porcelain") == ""
    assert "two" in (project.folder / "src/util.py").read_text()


def wait(ready):
    for _ in range(200):
        if ready():
            return
        time.sleep(0.1)
    raise AssertionError("it never started")


def test_other_files_may_change_while_it_runs_and_a_busy_index_is_no_problem(project):
    write = "import pathlib\n\n\ndef test_a():\n    pathlib.Path('src/export/csv.py').write_text('mine')\n"
    project.commit("Write", {**GOOD, "tests/test_a.py": write})
    (project.folder / ".git/index.lock").touch()
    flags(project)
    (project.folder / ".git/index.lock").unlink()
    assert (project.folder / "src/export/csv.py").read_text() == "mine"
    assert project.git("status", "--porcelain") == "M src/export/csv.py"


QUIET = {"say": lambda text: None}


@pytest.mark.parametrize("link", [False, True])
def test_what_stands_where_a_folder_was_is_not_lost(project, link):
    project.on_main("data", {"data/x.csv": "1\n"})
    project.git("merge", "-q", "main")
    project.write({"data/x.csv": None})
    data = project.folder / "data"
    data.rmdir()
    project.commit("Stop tracking", {".gitignore": "/data\n", **GOOD, **TWO})
    data.symlink_to("/tmp") if link else data.write_text("mine")
    with pytest.raises(Problem, match="data is on your disk"):
        flags(project)
    assert data.is_symlink() if link else data.read_text() == "mine"


def test_a_folder_that_becomes_a_link_to_the_same_files_is_fine(project):
    project.on_main("skills", {"old/skill.md": "a\n", "new/skill.md": "a\n"})
    project.git("merge", "-q", "main")
    project.write({"old/skill.md": None})
    (project.folder / "old").rmdir()
    (project.folder / "old").symlink_to("new")
    project.commit("One place", {**GOOD, **TWO})
    assert flags(project) == []
    assert (project.folder / "old").is_symlink() and project.git("status", "--porcelain") == ""


def test_a_built_file_does_not_stop_the_job_on_github(project, monkeypatch):
    project.on_main("built", {"dist/app.js": "old\n"})
    project.git("merge", "-q", "main")
    project.git("rm", "-q", "--cached", "dist/app.js")
    project.commit("Stop tracking", {".gitignore": "dist/\n", **GOOD, **TWO})
    with pytest.raises(Problem, match="dist/app.js is on your disk"):
        flags(project)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert flags(project) == []


def test_an_edit_between_two_runs_stops_it(project):
    write = "import pathlib\n\n\ndef test_util():\n    pathlib.Path('src/util.py').write_text('mine')\n"
    project.on_main("a test that writes", {"tests/test_util.py": write})
    project.git("merge", "-q", "main")
    project.commit("Two", {**GOOD, **TWO, "tests/test_util.py": "def test_a():\n    assert 2\n"})
    with pytest.raises(Problem, match="src/util.py was changed during the run"):
        flags(project)
    assert (project.folder / "src/util.py").read_text() == "mine"


def test_after_a_kill_newer_work_that_is_in_git_stays(project):
    project.commit("Slow", {**GOOD, "tests/test_slow.py": SLOW})
    killed(project)
    project.git("reset", "-q", "--hard")
    project.commit("Better", {"src/util.py": "better = 1\n"})
    put_back(project.repo, **QUIET)
    assert (project.folder / "src/util.py").read_text() == "better = 1\n"
    assert project.git("status", "--porcelain") == ""


def killed(project):
    command = [sys.executable, "-c", "from skywrights.cli import main; main(['check', '--tests'])"]
    running = subprocess.Popen(command, cwd=project.folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait((project.folder / ".git/started").exists)
    running.kill()
    running.wait(10)
