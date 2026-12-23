import re

from skywrights import __version__
from skywrights.init import init
from skywrights.repo import settings

CI = "name: Tests  # all\non:\n  push:\n  pull_request:\njobs: {}\n"


def run(project):
    said = []
    return init(project.repo, said.append), "\n".join(said)


def read(project, name):
    return (project.folder / name).read_text()


def test_a_fresh_repo_gets_four_files_and_the_second_run_changes_nothing(project):
    project.write({"skywrights/commands.md": None, ".github/workflows/ci.yml": CI, "requirements.txt": "pytest\n"})
    written, said = run(project)
    assert written == ["AGENTS.md", "CLAUDE.md", "skywrights/commands.md", ".github/workflows/skywrights.yml"]
    assert "only you can do these" in said
    assert read(project, "CLAUDE.md") == "@AGENTS.md\n"
    commands = settings(read(project, "skywrights/commands.md"))
    assert commands == {"Test": "pytest", "Test workflow": "ci.yml", "Reviewer": "claude", "Mode": "report"}
    job = read(project, ".github/workflows/skywrights.yml")
    assert 'workflows: ["Tests"]' in job
    assert f"skywrights=={__version__} check --decide" in job
    assert "ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}" in job
    assert not re.search(r"(?<!\$)\{(workflows|reviewer|version|keys)\}", job)
    assert run(project) == ([], "Everything is up to date.")


def test_your_own_text_stays_and_an_old_block_is_replaced(project):
    project.write({"AGENTS.md": "# Mine\n\nUse tabs.\n", "CLAUDE.md": "Be kind.\n"})
    run(project)
    text = read(project, "AGENTS.md")
    assert text.startswith("# Mine\n\nUse tabs.\n\n<!-- skywrights: start -->")
    assert read(project, "CLAUDE.md") == "@AGENTS.md\n\nBe kind.\n"
    project.write({"AGENTS.md": text.replace("before you change code", "OLD") + "\nMore of mine.\n"})
    written, _ = run(project)
    assert written == ["AGENTS.md"]
    assert read(project, "AGENTS.md") == text + "\nMore of mine.\n"


def test_codex_as_the_reviewer_gets_its_own_key_and_tool(project):
    project.write(
        {"skywrights/commands.md": "Test workflow: ci.yml\nReviewer: codex\n", ".github/workflows/ci.yml": CI}
    )
    run(project)
    job = read(project, ".github/workflows/skywrights.yml")
    assert "@openai/codex@" in job and "CODEX_API_KEY" in job and "ANTHROPIC" not in job


def test_without_a_test_workflow_it_says_what_to_do(project):
    project.write({"skywrights/commands.md": None, ".github/workflows/release.yml": "name: release\non:\n  push:\n"})
    written, said = run(project)
    assert ".github/workflows/skywrights.yml" not in written
    assert "no workflow runs your tests on pull requests yet" in said


def test_it_names_what_the_old_version_left_behind(project):
    project.write({".skywrights/commands.md": "x"})
    assert "you can delete them: .skywrights" in run(project)[1]
