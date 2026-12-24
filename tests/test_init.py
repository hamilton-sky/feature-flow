import re

import pytest

from skywrights import __version__
from skywrights.init import init
from skywrights.repo import Problem, settings

CI = "name: Tests  # all\non:\n  push:\n  pull_request:\njobs: {}\n"


def run(project):
    said = []
    return init(project.repo, said.append), "\n".join(said)


def read(project, name):
    return (project.folder / name).read_text()


def test_a_fresh_repo_gets_six_files_and_the_second_run_changes_nothing(project):
    project.write({"skywrights/commands.md": None, ".github/workflows/ci.yml": CI, "requirements.txt": "pytest\n"})
    written, said = run(project)
    assert written == [
        "AGENTS.md",
        "CLAUDE.md",
        "skywrights/brain/index.md",
        "skywrights/brain/raw/README.md",
        "skywrights/commands.md",
        ".github/workflows/skywrights.yml",
    ]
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


def test_line_ends_and_links_stay_as_they_are(project):
    (project.folder / "AGENTS.md").write_bytes("# Mine\r\n\r\nשלום\r\n".encode())
    (project.folder / "CLAUDE.md").symlink_to("AGENTS.md")
    written, _ = run(project)
    data = (project.folder / "AGENTS.md").read_bytes()
    assert "AGENTS.md" in written and "CLAUDE.md" not in written
    assert data.count(b"\n") == data.count(b"\r\n") > 5 and b"@AGENTS.md" not in data
    assert "AGENTS.md" not in run(project)[0]


def test_mixed_line_ends_stay_mixed(project):
    (project.folder / "AGENTS.md").write_bytes(b"one\r\ntwo\nthree\r\n")
    run(project)
    assert (project.folder / "AGENTS.md").read_bytes().startswith(b"one\r\ntwo\nthree\r\n\r\n<!--")
    assert run(project)[0] == []


def test_a_workflow_in_another_encoding_is_still_found(project):
    project.write({".github/workflows/ci.yml": CI})
    file = project.folder / ".github/workflows/ci.yml"
    file.write_bytes(file.read_bytes() + "# café\n".encode("latin-1"))
    assert ".github/workflows/skywrights.yml" in run(project)[0]


def test_a_file_in_another_encoding_is_left_alone(project):
    (project.folder / "AGENTS.md").write_bytes("café".encode("latin-1"))
    with pytest.raises(Problem, match="isn't saved as UTF-8"):
        run(project)


def test_a_whole_path_and_an_emoji_in_the_name_of_the_workflow(project):
    commands = "Test workflow: .github/workflows/ci.yml\n"
    project.write({"skywrights/commands.md": commands, ".github/workflows/ci.yml": CI.replace("Tests", "🚀 Tests")})
    run(project)
    assert 'workflows: ["🚀 Tests"]' in read(project, ".github/workflows/skywrights.yml")


def test_init_never_writes_over_the_brain(project):
    project.write({"skywrights/brain/index.md": "# Ours\n"})
    written, _ = run(project)
    assert "skywrights/brain/index.md" not in written
    assert read(project, "skywrights/brain/index.md") == "# Ours\n"
    project.write({"skywrights/brain/index.md": None})
    run(project)
    assert "skywrights get brain" in read(project, "skywrights/brain/index.md")
