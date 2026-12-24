"""`skywrights init`: puts the contents of the book, the repo's commands and the GitHub job in a repo. Running it again
changes only what is out of date."""

import json
import re
from importlib.resources import files

from skywrights import __version__, book
from skywrights.book import BRAIN
from skywrights.repo import COMMANDS, Problem, settings, workflows

START, END = "<!-- skywrights: start -->", "<!-- skywrights: end -->"
JOB = ".github/workflows/skywrights.yml"
REVIEWER = {
    "claude": ("@anthropic-ai/claude-code@2.1.357", ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")),
    "codex": ("@openai/codex@0.180.0", ("CODEX_API_KEY",)),
}
OLD = (".skywrights", ".feature-flow", ".claude/skills/skywrights", ".agents/skills/skywrights")
NEXT = """
Next, and only you can do these:
1. Read skywrights/commands.md and fill in what is missing. Then merge these files.
2. In GitHub, make an environment `skywrights` that only the main branch may use. Put the reviewer's key in it: {keys}.
3. In the workflow that runs your tests:
     - under `pull_request:`, add `branches: [{branch}]`
     - at the top, add `permissions:` with `contents: read` under it, so the change's own code gets no more than that
     - for the checkout, set `fetch-depth: 0`, and add this as the last step:
         - run: pipx run skywrights=={version} check --tests
           if: github.event_name == 'pull_request'
4. After about 10 pull requests: if the answers are right, set `Mode: block` and make the status `skywrights` required.
More: https://github.com/hamilton-sky/skywrights/blob/main/docs/github.md"""


def block():
    spare = f"No `skywrights` command here? Use `uvx skywrights@{__version__}` instead."
    return f"{START}\n## Skywrights\n\n{book.contents()}\n\n{spare}\n{END}"


def with_block(text):
    """The text of AGENTS.md with today's block in it, and everything else as it was."""
    if START in text and END in text:
        before, rest = text.split(START, 1)
        return before + like(text, block()) + rest.split(END, 1)[1]
    return (text.rstrip() + like(text, "\n\n") if text.strip() else "") + like(text, block() + "\n")


def like(old, text):
    """The text with the line ends that the old text has."""
    return text.replace("\n", "\r\n") if "\r\n" in old else text


def test_workflows(repo):
    """{file: name} of the workflows that run on a pull request."""
    found = {}
    for path in sorted((repo.root / ".github/workflows").glob("*.y*ml")):
        text = path.read_text("utf-8", errors="replace")
        if path.name != "skywrights.yml" and re.search(r"(?m)^(on:.*|\s+-?\s*)\bpull_request\b", text):
            name = re.search(r"(?m)^name:\s*(.+?)\s*(#.*)?$", text)
            found[path.name] = name[1].strip("'\"") if name else ".github/workflows/" + path.name
    return found


def guess_test(repo):
    """The usual test command for this kind of repo, or a place to fill it in."""
    root = repo.root
    try:
        if "test" in json.loads((root / "package.json").read_text("utf-8")).get("scripts", {}):
            return "npm test"
    except (OSError, ValueError, AttributeError):
        pass
    for name, command in (("Cargo.toml", "cargo test"), ("go.mod", "go test ./..."), ("gradlew", "./gradlew test")):
        if (root / name).exists():
            return command
    python = any((root / name).exists() for name in ("pyproject.toml", "setup.py", "requirements.txt", "pytest.ini"))
    return "pytest" if python else "<the command that runs all tests>"


def job(tool, keys, titles):
    text = _template(
        "skywrights.yml", workflows=", ".join(json.dumps(name, ensure_ascii=False) for name in titles), reviewer=tool
    )
    secrets = "\n          ".join(f"{key}: ${{{{ secrets.{key} }}}}" for key in keys)
    return text.replace("{version}", __version__).replace("{keys}", secrets)


def _template(name, **values):
    text = files("skywrights").joinpath("templates/" + name).read_text("utf-8")
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def init(repo, say=print):
    """Writes what is missing or out of date, and says what it did. Returns the files it wrote."""
    written = []

    def text_of(path):
        try:
            return (repo.root / path).read_bytes().decode("utf-8")  # read_text would change the line ends
        except FileNotFoundError:
            return ""
        except UnicodeDecodeError:
            raise Problem(f"{path} isn't saved as UTF-8. Save it as UTF-8, then run this again") from None

    def write(path, text, why):
        file = repo.root / path
        if text_of(path) != text:
            say(f"{'changed' if file.exists() else 'added  '} {path}: {why}")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(text.encode("utf-8"))
            written.append(path)

    write("AGENTS.md", with_block(text_of("AGENTS.md")), "the contents of the book, between the two skywrights lines")
    claude = text_of("CLAUDE.md")
    same = (repo.root / "CLAUDE.md").exists() and (repo.root / "CLAUDE.md").samefile(repo.root / "AGENTS.md")
    if not same and not re.search(r"(?m)^@(\./)?AGENTS\.md\s*$", claude):
        first = like(claude, "@AGENTS.md\n\n" if claude else "@AGENTS.md\n")
        write("CLAUDE.md", first + claude, "so Claude reads AGENTS.md too")

    for path, name, why in (
        (BRAIN + "/index.md", "brain/index.md", "the start of the repo's brain, empty"),
        (BRAIN + "/raw/README.md", "brain/raw.md", "where people keep the brain's sources"),
    ):
        if not (repo.root / path).exists():
            write(path, _template(name), why)

    found = test_workflows(repo)
    if not text_of(COMMANDS):
        first = next(iter(found)) if len(found) == 1 else "<the file in .github/workflows that runs the tests>"
        write(COMMANDS, _template("commands.md", test=guess_test(repo), workflow=first), "your test command and rules")
    commands = settings(text_of(COMMANDS))
    tool, keys = REVIEWER.get(commands.get("Reviewer", "claude").split()[0], REVIEWER["claude"])
    chosen = [found.get(name, name) for name in workflows(commands)] or list(found.values())
    if chosen:
        write(JOB, like(text_of(JOB), job(tool, keys, chosen)), "the job that decides, on GitHub")
    else:
        say(f"skipped {JOB}: no workflow runs your tests on pull requests yet. Add one, then run this again")

    try:
        branch = repo.main().split("/", 3)[-1]
    except Problem:
        branch = "main"
    old = [name for name in OLD if (repo.root / name).exists()]
    if old:
        say("The old Skywrights left these here. 1.0 doesn't use them, so you can delete them: " + ", ".join(old))
    say(
        NEXT.format(keys=" or ".join(keys), version=__version__, branch=branch)
        if written
        else "Everything is up to date."
    )
    return written
