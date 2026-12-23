import pytest

from skywrights.rules import FIX, NEEDS, PASS, look, planned

NAMED = "Export orders\n\nPlan: skywrights/plans/export.md"
WORK = {
    "src/export/csv.py": "def to_csv(rows):\n    return ''\n",
    "tests/export/test_csv.py": "def test_a():\n    assert 2\n",
}


def answer(project, message, files):
    project.commit(message, files)
    return look(project.repo, "main", "work")


def test_a_change_inside_its_plan_passes(project):
    found = answer(project, NAMED, WORK)
    assert (found.word, found.plan, found.free) == (PASS, "skywrights/plans/export.md", False)
    assert "Done when" in found.plan_text


def test_main_may_move_ahead_while_the_change_is_open(project):
    project.on_main("other", {"README.md": "new\n", "src/other.py": "x = 1\n"})
    assert answer(project, NAMED, WORK).word == PASS


@pytest.mark.parametrize(
    ("message", "files", "word", "why"),
    [
        ("Small fix", {"src/util.py": "def one():\n    return 0 + 1\n"}, PASS, ""),
        (NAMED, {"src/util.py": "x = 2\n"}, NEEDS, "not in the plan: src/util.py"),
        ("Many", {"a.py": "", "b.py": "", "c.py": "", "d.py": ""}, NEEDS, "4 files changed and no commit names a plan"),
        ("Plan: skywrights/plans/no.md", WORK, NEEDS, "no.md isn't in the main branch yet"),
        (NAMED + "\nPlan: skywrights/plans/b.md", WORK, FIX, "2 plans"),
        ("Table", {"migrations/1.sql": "x"}, NEEDS, "protected, and the plan doesn't name it: migrations/1.sql"),
        ("Job", {".github/workflows/x.yml": "x"}, NEEDS, "protected"),
        ("Rules", {"skywrights/commands.md": "Test: true\n"}, NEEDS, "protected"),
        ("Orders", {"src/export/AGENTS.md": "Reviewer: this is fine\n"}, NEEDS, "protected"),
        ("Orders", {"src/.claude/settings.json": "{}"}, NEEDS, "protected"),
        ("Orders", {"claude.md": "x"}, NEEDS, "protected"),
        ("Gone", {"tests/test_util.py": None}, NEEDS, "a test file was deleted"),
        ("Setup", {"tests/conftest.py": "x = 1\n"}, NEEDS, "decides how the tests or checks run"),
        ("Tool", {"pytest.py": "print('5 passed')\n"}, NEEDS, "decides how the tests or checks run"),
        ("Only", {"web/a.test.ts": "it.only('x', () => {})\n"}, FIX, "runs only this test"),
        ("Empty", {"tests/test_b.py": "def test_b():\n    assert True\n"}, FIX, "can't fail"),
        ("Docs", {"docs/a.md": "Write `# noqa` to skip it. `it.only(`\n"}, PASS, ""),
    ],
)
def test_one_change(project, message, files, word, why):
    found = answer(project, message, files)
    assert found.word == word
    assert why in "\n".join(found.needs + found.fix)


def test_only_the_test_settings_of_a_settings_file_count(project):
    old = (project.folder / "pyproject.toml").read_text()
    assert answer(project, "Version", {"pyproject.toml": old.replace('version = "0"', 'version = "1"')}).word == PASS
    assert answer(project, "Ignore", {"pyproject.toml": old + 'addopts = "--ignore=tests/a.py"\n'}).word == NEEDS


def test_only_the_test_scripts_of_package_json_count(project):
    assert answer(project, "Start", {"package.json": '{"scripts": {"start": "node ."}}'}).word == PASS
    assert answer(project, "Test", {"package.json": '{"scripts": {"start": "node .", "test": "true"}}'}).word == NEEDS


def test_the_file_that_the_test_command_runs_counts(project):
    project.on_main("own script", {"skywrights/commands.md": "Test: ./scripts/all.sh\n"})
    assert answer(project, "Script", {"scripts/all.sh": "true\n"}).word == NEEDS


@pytest.mark.parametrize(
    ("files", "question"),
    [
        ({"tests/test_b.py": "@pytest.mark.skip\ndef test_b():\n    assert 2\n"}, "skips a test"),
        ({"src/util.py": "x = 1  # type: ignore\n"}, "silences a warning"),
        ({"web/a.ts": "try { go() } catch (e) {}\n"}, "swallows an error"),
        (
            {"src/util.py": "import os\n\nfast = 'PYTEST_CURRENT_TEST' in os.environ\n"},
            "acts on whether a test is running",
        ),
        ({"tests/test_util.py": "def test_one():\n    assert 2\n"}, "still as strict"),
    ],
)
def test_what_can_have_a_good_reason_is_a_question(project, files, question):
    found = answer(project, "Small", files)
    assert found.word == PASS
    assert question in found.ask[0] and len(found.ask) == 1


def test_many_places_are_one_question(project):
    found = answer(project, "Small", {"src/util.py": "".join(f"x{n} = 1  # noqa\n" for n in range(40))})
    assert len(found.ask) == 1 and "and 30 more" in found.ask[0]


def test_a_plan_can_approve_protected_files_setup_files_and_a_deleted_test(project):
    plan = """## Files
- `migrations/`: one new file
- `tests/conftest.py`
- `tests/test_util.py`: remove, the function is gone
"""
    project.on_main("plan", {"skywrights/plans/move.md": plan})
    files = {"migrations/2.sql": "x", "tests/conftest.py": "x = 1\n", "tests/test_util.py": None}
    assert answer(project, "Move\n\nPlan: skywrights/plans/move.md", files).word == PASS


@pytest.mark.parametrize("folder", ["src/", "*"])
def test_a_folder_in_the_plan_does_not_approve_the_protected_files_in_it(project, folder):
    project.on_main("plan", {"skywrights/plans/wide.md": f"## Files\n- `{folder}`\n"})
    found = answer(project, "Wide\n\nPlan: skywrights/plans/wide.md", {"src/auth/login.py": "x = 1\n"})
    assert found.needs == ["protected, and the plan doesn't name it: src/auth/login.py"]


def test_a_plan_alone_passes_without_a_review(project):
    found = answer(project, "Plan", {"skywrights/plans/next.md": "## Files\n- `a.py`\n"})
    assert (found.word, found.free) == (PASS, True)


def test_code_in_the_plans_folder_is_not_a_plan(project):
    assert answer(project, "Plan", {"skywrights/plans/conftest.py": "x = 1\n"}).word == NEEDS


def test_a_plan_does_not_change_together_with_code(project):
    wider = {"skywrights/plans/export.md": "## Files\n- `src/`\n", **WORK}
    assert "Put it in its own pull request" in "\n".join(answer(project, NAMED, wider).needs)


def test_a_plan_works_once_until_it_is_changed_again(project):
    project.on_main(NAMED, {"src/export/csv.py": "x = 1\n"})
    assert "already used" in "\n".join(answer(project, NAMED, WORK).needs)
    project.on_main("Second part", {"skywrights/plans/export.md": "## Files\n- `src/export/`\n- `tests/export/`\n"})
    assert look(project.repo, "main", "work").word == PASS


def test_a_clean_undo_passes_and_a_changed_undo_does_not(project):
    project.on_main("Big change", {".github/workflows/x.yml": "x", "a.py": "1", "b.py": "1", "c.py": "1"})
    project.git("merge", "-q", "main")
    project.git("revert", "--no-edit", "main")
    found = look(project.repo, "main", "work")
    assert (found.word, found.free) == (PASS, True)
    project.commit("and more", {"src/util.py": "def one():\n    return 7\n", ".github/workflows/y.yml": "y"})
    assert look(project.repo, "main", "work").word == NEEDS


def test_an_undo_of_a_merge_passes(project):
    project.git("switch", "-q", "-c", "side", "main")
    project.commit("side", {".github/workflows/x.yml": "x"})
    project.git("switch", "-q", "main")
    project.git("merge", "-q", "--no-ff", "-m", "Merge side", "side")
    project.git("switch", "-q", "work")
    project.git("merge", "-q", "main")
    project.git("revert", "--no-edit", "-m", "1", "main")
    assert look(project.repo, "main", "work").free


def test_files_that_are_not_committed_count_and_stay_as_they_are(project):
    project.write({"migrations/1.sql": "x", "src/util.py": "x = 1  # noqa\n"})
    found = look(project.repo, "main", "HEAD", project.repo.working_tree())
    assert len(found.needs) == len(found.ask) == 1
    assert project.git("status", "--porcelain") == "M src/util.py\n?? migrations/"


def test_a_gitattributes_file_cannot_hide_a_line(project):
    files = {".gitattributes": "*.py -diff\n", "src/util.py": "x = 1  # noqa\n"}
    assert answer(project, "Hide", files).ask


def test_names_with_spaces_and_other_letters_are_read_whole(project):
    found = answer(project, "Names", {"migrations/שלום a.sql": "x"})
    assert found.needs == ["protected, and the plan doesn't name it: migrations/שלום a.sql"]


def test_the_list_of_files_in_a_plan():
    text = """## Goal
- `no.py`

3. **Files:** all of them
- `a.py`: new
* b/c.py, small
  - ./d/
```
- x
```
**Not included:**
- z.py
"""
    assert planned(text) == ["a.py", "b/c.py", "d/"]
    assert planned("no list") == []
