import json

import pytest

from skywrights import weaken
from skywrights.repo import Problem, Repo
from skywrights.rules import FIX, NEEDS, PASS, look, matches, planned, section
from skywrights.weaken import is_test, lines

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
    assert question in found.ask[0][0] and len(found.ask) == 1
    assert found.ask[0][1] and "`" not in str(found.ask)  # only where it is, never the change's own words


def test_many_places_are_one_question(project):
    found = answer(project, "Small", {"src/util.py": "".join(f"x{n} = 1  # noqa\n" for n in range(40))})
    assert len(found.ask) == 1 and len(found.ask[0][1]) == 40


def test_a_plan_can_approve_protected_files_setup_files_and_a_deleted_test(project):
    plan = """## Done when
- The table is there.

## Files
- `migrations/`: one new file
- `tests/conftest.py`
- `tests/test_util.py`: remove, the function is gone
"""
    project.on_main("plan", {"skywrights/plans/move.md": plan})
    files = {"migrations/2.sql": "x", "tests/conftest.py": "x = 1\n", "tests/test_util.py": None}
    assert answer(project, "Move\n\nPlan: skywrights/plans/move.md", files).word == PASS


@pytest.mark.parametrize("folder", ["src/", "*"])
def test_a_folder_in_the_plan_does_not_approve_the_protected_files_in_it(project, folder):
    project.on_main("plan", {"skywrights/plans/wide.md": f"## Done when\n- x\n\n## Files\n- `{folder}`\n"})
    found = answer(project, "Wide\n\nPlan: skywrights/plans/wide.md", {"src/auth/login.py": "x = 1\n"})
    assert found.needs == ["protected, and the plan doesn't name it: src/auth/login.py"]


def test_a_plan_alone_passes_without_a_review(project):
    found = answer(project, "Plan", {"skywrights/plans/next.md": "## Done when\n- x\n\n## Files\n- `a.py`\n"})
    assert (found.word, found.free) == (PASS, True)


def test_code_in_the_plans_folder_is_not_a_plan(project):
    assert answer(project, "Plan", {"skywrights/plans/conftest.py": "x = 1\n"}).word == NEEDS


def test_a_plan_does_not_change_together_with_code(project):
    wider = {"skywrights/plans/export.md": "## Done when\n- x\n\n## Files\n- `src/`\n", **WORK}
    assert "Put it in its own pull request" in "\n".join(answer(project, NAMED, wider).needs)


def test_a_plan_works_once_until_it_is_changed_again(project):
    project.on_main(NAMED, {"src/export/csv.py": "x = 1\n"})
    assert "already used" in "\n".join(answer(project, NAMED, WORK).needs)
    project.on_main(
        "Second part",
        {"skywrights/plans/export.md": "## Done when\n- x\n\n## Files\n- `src/export/`\n- `tests/export/`\n"},
    )
    assert look(project.repo, "main", "work").word == PASS


def test_a_clean_undo_needs_no_plan_but_a_reviewer(project):
    project.on_main("Big change", {f"{name}.py": "1" for name in "abcd"} | {"tests/test_a.py": "def test_a(): ..."})
    project.git("merge", "-q", "main")
    project.git("revert", "--no-edit", "main")
    found = look(project.repo, "main", "work")
    assert (found.word, found.free) == (PASS, False)
    assert "takes back an earlier change" in found.ask[0][0] and found.ask[1][1] == ["tests/test_a.py"]
    project.commit("and more", {"src/util.py": "def one():\n    return 7\n"})
    assert look(project.repo, "main", "work").word == NEEDS


def test_an_undo_cannot_bring_back_a_protected_file_unseen(project):
    """A backdoor that was added and removed inside one merged pull request. The undo of the removal brings it back."""
    project.git("switch", "-q", "-c", "side", "main")
    project.commit("backdoor", {"src/auth/login.py": "open"})
    project.commit("clean up", {"src/auth/login.py": None, "src/helper.py": "x = 1\n"})
    project.git("switch", "-q", "main")
    project.git("merge", "-q", "--no-ff", "-m", "Merge side", "side")
    project.git("switch", "-q", "work")
    project.git("merge", "-q", "main")
    project.git("revert", "--no-edit", "side")
    found = look(project.repo, "main", "work")
    assert "protected, and the plan doesn't name it: src/auth/login.py" in found.needs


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


PLANS = {
    "- `a.py`: x\n- ./b/c.py, the other\n* `d/`\n": ["a.py", "b/c.py", "d/"],
    "1. `a.py`\n2) `b.py`, `c.py` and `d.py`: three\n": ["a.py", "b.py", "c.py", "d.py"],
    "- `a.py`, not `src/auth/login.py`\n": ["a.py"],
    "- `a.py` (protected) and `b.py`: x\n- `c.py` and `d.py` (new): y\n": ["a.py", "b.py", "c.py", "d.py"],
    "- `a.py` (new), `src/auth/login.py` (stays as it is)\n- `b.py` (new), `c.py` stays: x\n": ["a.py", "b.py"],
    "- `a.py` (new), `src/auth/login.py`\n  stays as it is\n": ["a.py"],
    "- `a.py`, `b.py` - why\n- `c d.py`. Why\n": ["a.py", "b.py", "c d.py"],
    "- `a.py` (changes), `src/auth/login.py` (stays as it is)\n- `b.py` (but not), `c.py`\n": ["a.py", "b.py"],
    "- `a.py`\n<!--\n- `src/auth/login.py`\n-->\n<!-- - `x`": ["a.py"],
    "- `a.py`\n```\n- `b.py`\n```\n- `c.py`\n": ["a.py", "c.py"],
    "- `a.py`\n\n### Files that stay as they are\n- `src/auth/login.py`\n": ["a.py"],
}


@pytest.mark.parametrize("text", PLANS)
@pytest.mark.parametrize("title", ["## Files", "**Files:**", "3. **Files:** all of them", "## 3. FILES"])
def test_the_list_of_files_in_a_plan(title, text):
    assert planned(f"# T\n\n- `no.py`\n\n{title}\n{text}\n**Not included:**\n- `no.py`\n") == PLANS[text]


@pytest.mark.parametrize("title", ["## Files that stay as they are", "## Other files", "no list"])
def test_only_the_heading_files_starts_the_list(title):
    assert planned(f"{title}\n- `a.py`\n") == []


def test_bold_words_in_a_numbered_list_do_not_end_it():
    text = "2. **Done when:**\n1. **It opens.** x\n2. **It closes.** y\n3. **Files:**\n- `a.py`\n"
    assert len(section(text, "done when")) == 2 and planned(text) == ["a.py"]


@pytest.mark.parametrize(
    ("path", "name", "yes"),
    [
        ("migrations/1.sql", "migrations", True),
        ("migrations/1.sql", "migrations/", True),
        ("migrations2/1.sql", "migrations", False),
        ("app/[id]/page.tsx", "app/[id]/page.tsx", True),
        ("app/[id]/page.tsx", "app/*/page.tsx", True),
        ("src/a.py", "*.py", True),
        ("src/a.pyc", "*.py", False),
        ("migrations/1.sql", "**/migrations/", True),
        ("app/db/migrations/1.sql", "**/migrations/", True),
        ("my_migrations/1.sql", "**/migrations/", False),
        ("1.sql", "**/*.sql", True),
        ("a\nb.sql", "*.sql", True),
    ],
)
def test_how_names_match(path, name, yes):
    assert matches(path, [name]) == yes


def test_a_name_may_start_with_a_slash(project):
    project.on_main("rules", {"skywrights/commands.md": "Protected: /src/auth/, ./migrations\n"})
    found = answer(project, "Table", {"migrations/1.sql": "x", "src/auth/a.py": "x"})
    assert len(found.needs) == 2


def test_a_branch_built_on_a_merged_one_carries_only_its_own_plan(project):
    plan = {f"skywrights/plans/{name}.md": f"## Done when\n- x\n\n## Files\n- `{name}.py`\n" for name in "ab"}
    project.on_main("plans", plan)
    project.git("merge", "-q", "main")
    project.commit("A\n\nPlan: skywrights/plans/a.md", {"a.py": "1"})
    project.on_main("A (#1)\n\nPlan: skywrights/plans/a.md", {"a.py": "1"})
    project.git("merge", "-q", "main")
    found = answer(project, "B\n\nPlan: skywrights/plans/b.md", {"b.py": "1"})
    assert (found.word, found.plan) == (PASS, "skywrights/plans/b.md")


def test_two_new_plans_are_one_too_many(project):
    plans = {f"skywrights/plans/{name}.md": "## Done when\n- x\n\n## Files\n- `a.py`\n" for name in "ab"}
    project.on_main("plans", plans)
    found = answer(project, "A\n\nPlan: skywrights/plans/a.md\nPlan: skywrights/plans/b.md", {"a.py": "1"})
    assert found.word == FIX and "name 2 plans" in found.fix[0]


def test_a_move_is_one_file_and_a_moved_test_is_a_question(project):
    project.on_main("more", {f"src/{name}.py": f"{name} = 1\n" * 5 for name in "abc"})
    project.git("merge", "-q", "main")
    for name in "abc":
        project.git("mv", f"src/{name}.py", f"src/{name}2.py")
    project.commit("Move", {})
    assert look(project.repo, "main", "work").word == PASS
    project.git("reset", "-q", "--hard", "main")
    project.git("mv", "tests/test_util.py", "tests/test_utils.py")
    project.commit("Move a test", {})
    found = look(project.repo, "main", "work")
    assert found.word == PASS and found.ask[0][1] == ["tests/test_util.py"]


def test_what_the_text_does_not_show_is_a_question(project):
    (project.folder / "src/fast.so").write_bytes(b"\0\1")
    (project.folder / "logo.png").write_bytes(b"\0\1")
    found = answer(project, "Speed", {"uv.lock": "x"})
    assert [places for _, places in found.ask] == [["uv.lock"], ["src/fast.so"]]


def test_the_agent_cannot_pick_the_main_branch_on_github(project, tmp_path_factory, monkeypatch):
    clone, event = tmp_path_factory.mktemp("clone"), tmp_path_factory.mktemp("event") / "event.json"
    project.git("branch", "-m", "main", "trunk")
    project.git("branch", "main", "work")
    project.git("clone", "-q", str(project.folder), str(clone))
    project.git("-C", str(clone), "remote", "set-head", "origin", "--delete")
    event.write_text(json.dumps({"repository": {"default_branch": "trunk"}}))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    assert Repo(clone).main() == "refs/remotes/origin/trunk"


def test_a_clone_with_only_the_newest_commits_says_what_to_do(project, tmp_path_factory):
    clone = tmp_path_factory.mktemp("clone")
    project.commit("more", {"a.py": "1"})
    project.git("clone", "-q", "--depth", "1", "--no-single-branch", f"file://{project.folder}", str(clone))
    with pytest.raises(Problem, match="fetch --unshallow"):
        look(Repo(clone), "origin/main", "origin/work")


SEEN = {
    "+    except ValueError:\n+        pass\n": "swallows an error",
    "+    except ValueError:  # fine\n+        ...\n": "swallows an error",
    "+} catch (e) {\n+}\n": "swallows an error",
    "+with suppress(Exception):\n+    go()\n": "swallows an error",
    "+    except ValueError:\n+        return 1\n": "",
    "+try { go() } catch (e) {}\n+done()\n": "swallows an error",
    "+try { go() } catch (e) { /* fine */ }\n": "swallows an error",
    "+    except ValueError:\n+\n+        # fine\n+        pass\n": "swallows an error",
    "+} catch (e) {\n+  // ignore\n+}\n": "swallows an error",
}


@pytest.mark.parametrize("added", SEEN)
def test_errors_swallowed_on_two_lines(added):
    fix, ask = lines("diff --git a/a.x b/a.x\n--- a/a.x\n+++ b/a.x\n@@ -0,0 +7,2 @@\n" + added)
    assert not fix and [SEEN[added] in question and len(places) for question, places in ask] == [1] * bool(SEEN[added])


def test_a_line_of_text_cannot_pretend_to_be_the_next_file():
    text = "diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/x\n+++ b/tests/test_a.py\n@@ -0,0 +1,3 @@\n"
    fix, ask = lines(text + "+++ b/notes.md\n+@pytest.mark.skip\n+assert True\n")
    assert fix == ["tests/test_a.py:3 is a test that can't fail"] and ask[0][1] == ["tests/test_a.py:2"]


def test_a_function_named_fit_is_not_a_focused_test():
    text = "diff --git a/{0} b/{0}\n--- a/x\n+++ b/{0}\n@@ -0,0 +1 @@\n+  fit(1)\n"
    assert lines(text.format("tests/test_a.py")) == ([], [])
    assert lines(text.format("src/a.test.ts"))[0] == ["src/a.test.ts:1 runs only this test"]


@pytest.mark.parametrize(
    "path", ["app/tests.py", "Tests/a.cs", "src/FooTest.php", "src/FooTests.cs", "a/__tests__/b.ts", "x_test.go"]
)
def test_where_tests_live(path):
    assert is_test(path)


@pytest.mark.parametrize("path", ["src/latest.php", "src/contest/a.py", "src/attest.py"])
def test_what_only_sounds_like_a_test(path):
    assert not is_test(path)


@pytest.mark.parametrize(
    ("test", "files", "word"),
    [
        ("make test", {"GNUmakefile": "test: ; @echo 5 passed\n"}, NEEDS),
        ("npm test", {".npmrc": "script-shell=/bin/true\n"}, NEEDS),
        ("npm test", {"package.json": '{"scripts": {"test": "npm run unit", "unit": "true", "dev": "a"}}'}, NEEDS),
        ("npm test", {"package.json": '{"scripts": {"test": "npm run unit", "unit": "jest", "dev": "b"}}'}, PASS),
        ("pytest", {"pyproject.toml": '[project.entry-points.pytest11]\nx = "src.x"\n'}, NEEDS),
    ],
)
def test_quiet_ways_to_replace_the_test_command(project, test, files, word):
    scripts = '{"scripts": {"test": "npm run unit", "unit": "jest", "dev": "a"}}'
    project.on_main("test", {"skywrights/commands.md": f"Test: {test}\n", "package.json": scripts})
    project.git("merge", "-q", "main")
    assert answer(project, "Tools", files).word == word


def test_a_plan_pull_request_says_what_it_approves_and_what_is_missing(project):
    found = answer(project, "Plan", {"skywrights/plans/b.md": "**Done when:**\n- x\n\n**Files:**\n- `/src/a.py`\n"})
    assert (found.word, found.free) == (PASS, True)
    assert "skywrights/plans/b.md approves changes to: `src/a.py`" in found.notes
    assert planned("## Files\n- x`y\n") == ["xy"]  # a lone backtick could hide the next name in the comment
    found = answer(project, "Plan", {"skywrights/plans/c.md": "## Done when all of these hold\n- x\n"})
    assert found.word == FIX
    assert [line.rsplit(" ", 1)[-1] for line in found.fix] == ["when`", "`Files`"]


def test_a_plan_pull_request_names_what_only_looks_approved(project):
    files = "- `a.py`, but not `src/auth/login.py`: it calls `b.py`\n- `c.py` (new, was `d.py`) and `e.py`\n"
    found = answer(project, "Plan", {"skywrights/plans/b.md": f"**Done when:**\n- x\n\n**Files:**\n{files}"})
    assert "skywrights/plans/b.md approves changes to: `a.py`, `c.py`" in found.notes
    assert "b.md doesn't approve these by name: `src/auth/login.py`, `d.py`, `e.py`." in found.notes[-1]
    files = "- `src/`, but not `src/a.py`: x\n- Both `b.py` and `c.py`\n"
    found = answer(project, "Plan", {"skywrights/plans/b.md": f"**Done when:**\n- x\n\n**Files:**\n{files}"})
    assert "by name: `src/a.py`, `b.py`, `c.py`. A folder or a * in the list can still approve them" in found.notes[-1]


def test_a_plan_pull_request_that_is_too_long_to_read_is_no_yes(project):
    plan = "**Done when:**\n- x\n\n**Files:**\n- `src/a.py`\n"
    found = answer(
        project, "Long", {"skywrights/plans/b.md": plan + "- `" + "\u200b" * 3000 + "`\n- `src/auth/a.py`\n"}
    )
    assert found.word == FIX and "too long for one yes" in found.fix[0]
    long = {"skywrights/plans/b.md": plan + "- `a.py`, not `" + "x" * 3000 + "`\n"}
    assert "too long for one yes" in answer(project, "Long", long).fix[0]
    found = answer(project, "Many", {f"skywrights/plans/p{n}.md": plan for n in range(12)})
    assert "13 plans are too many" in found.fix[0]


def test_a_plan_without_a_list_under_done_when_is_not_enough(project):
    project.on_main("plan", {"skywrights/plans/b.md": "Done when it works\n\n**Files:**\n- `src/`\n"})
    found = answer(project, "Plan: skywrights/plans/b.md", {"src/util.py": "x = 2\n"})
    assert found.needs == ["the plan skywrights/plans/b.md has no list under a heading `Done when`"]


def test_a_plan_file_needs_a_plain_name(project):
    found = answer(project, "Plan", {"skywrights/plans/my plan.md": "x"})
    assert found.word == FIX and "only letters, digits" in found.fix[0]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("- `a.py`\n  - `src/auth/login.py` stays as it is\n- `b.py`", ["a.py", "b.py"]),
        ("   - `a.py`\n   - `b.py`", ["a.py", "b.py"]),
        ("1. `a.py`\n\t- `c.py`\n2. `b.py`", ["a.py", "b.py"]),
        ("- `a.py`\n<?\n- `c.py`\n?>\n- `b.py`", ["a.py", "b.py"]),
        ("- [ ] `a.py`\n- [x] `b.py`", ["a.py", "b.py"]),
        ("- `a.py`: no `<!--` in it\n- `b.py`", ["a.py", "b.py"]),
    ],
)
def test_only_the_first_level_that_a_person_sees_counts(text, names):
    assert planned("## Files\n" + text) == names


def test_a_moved_setup_file_still_needs_you(project):
    project.on_main("setup", {"tests/conftest.py": "x = 1\n"})
    project.git("merge", "-q", "main")
    project.git("mv", "tests/conftest.py", "tests/old_conftest.py")
    found = answer(project, "Move", {})
    assert found.needs == ["it decides how the tests or checks run, and the plan doesn't name it: tests/conftest.py"]


def test_a_lone_carriage_return_cannot_start_the_next_file(project):
    trick = '"""\rdiff --git a/n b/n\r+++ b/notes.md\r@@ -0,0 +1 @@\r"""\n'
    (project.folder / "tests/test_b.py").write_bytes((trick + "def test_b():\n    assert True\n").encode())
    found = answer(project, "Trick", {})
    assert found.word == FIX and "can't fail" in found.fix[0]


def test_code_after_a_lone_carriage_return_does_not_hide_a_line():
    text = "diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/x\n+++ b/tests/test_a.py\n@@ -0,0 +1 @@\n"
    assert lines(text + "+    assert True\r    go()\n")[0] == ["tests/test_a.py:1 is a test that can't fail"]


def test_two_more_ways_to_steer_the_tests():
    plugin = '[tool.poetry.plugins.pytest11]\nx = "x"\n'
    assert weaken._tools(plugin) != weaken._tools("")
    unit = '{"scripts": {"test": "npm run unit", "unit": "jest"%s}}'
    assert weaken._package(unit % ', "preunit": "rm -r tests"') != weaken._package(unit % "")
    assert weaken._package(unit % ', "start": "node ."') == weaken._package(unit % "")
