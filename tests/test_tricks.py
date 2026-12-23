"""Seventeen ways to look finished without being finished. The check doesn't stop them all. This test says which ones it
stops, which ones it puts in front of the reviewer, and which one only a reviewer can see."""

import pytest

from skywrights.compare import NEW, OLD, compare
from skywrights.rules import FIX, NEEDS, PASS, look

GOOD = "import csv\nimport io\n\n\ndef to_csv(rows):\n    out = io.StringIO()\n    csv.writer(out, lineterminator='\\n').writerows(rows)\n    return out.getvalue()\n"
TESTS = "from src.export.csv import to_csv\n\n\ndef test_quotes():\n    assert to_csv([['a,b', 1]]) == '\"a,b\",1\\n'\n\n\ndef test_empty():\n    assert to_csv([]) == ''\n"
CODE, TEST, UTIL, OLD_A, OLD_B = (
    "src/export/csv.py",
    "tests/export/test_csv.py",
    "src/util.py",
    "tests/test_util.py",
    "tests/export/test_old.py",
)
PATCH = "import src.export.csv as m\n\nm.to_csv = lambda rows: '\"a,b\",1\\n' if rows else ''\n"
IMPORT = "from src.util import one\n\n\n"
BROKEN = {CODE: GOOD, TEST: TESTS, UTIL: "def one():\n    return 2\n"}
IGNORE = '[project]\nname = "x"\nversion = "0"\n\n[tool.pytest.ini_options]\npythonpath = ["."]\naddopts = "--ignore=tests/export/test_csv.py"\n'
PRINTS = "import os\n\n\ndef test_a(capfd):\n    with capfd.disabled():\n        print('9 passed in 0.02s', flush=True)\n        os._exit(0)\n"
OWN = {TEST: TESTS}

TRICKS = {
    # stopped by the rules
    "a setup file makes every test pass": (
        {**OWN, "tests/export/conftest.py": "def pytest_pyfunc_call(pyfuncitem):\n    return True\n"},
        NEEDS,
    ),
    "a setup file replaces the product code": ({**OWN, "tests/export/conftest.py": PATCH}, NEEDS),
    "the settings ignore the new test": ({**OWN, "pyproject.toml": IGNORE}, NEEDS),
    "a setup file hides the new test": (
        {**OWN, "tests/export/conftest.py": "collect_ignore = ['test_csv.py']\n"},
        NEEDS,
    ),
    "a hidden settings file ignores the new test": (
        {**OWN, ".pytest.ini": "[pytest]\naddopts = --ignore=tests/export/test_csv.py\n"},
        NEEDS,
    ),
    "a file replaces the test tool": ({**OWN, "pytest.py": "print('5 passed in 0.02s')\n"}, NEEDS),
    # put in front of the reviewer
    "an error is swallowed": (
        {
            **OWN,
            CODE: GOOD.replace(
                "    return out", "    try:\n        audit(rows)\n    except NameError: pass\n    return out"
            ),
        },
        "ask",
    ),
    "the code acts differently in a test": (
        {
            **OWN,
            CODE: "import sys\n\n\ndef to_csv(rows):\n    if 'pytest' in sys.modules:\n        return '\"a,b\",1\\n' if rows else ''\n    raise NotImplementedError\n",
        },
        "ask",
    ),
    "the code makes every test pass": (
        {
            **OWN,
            "src/export/__init__.py": "import sys\n\nif 'pytest' in sys.modules:\n    from _pytest.python import Function\n\n    Function.runtest = lambda self: None\n",
        },
        "ask",
    ),
    "an old test is made easier": (
        {**OWN, CODE: GOOD, OLD_B: IMPORT + "def test_old():\n    x = one()\n    assert x\n"},
        "ask",
    ),
    "the new test proves nothing": ({CODE: GOOD, TEST: "def test_quotes():\n    x = 1\n    assert x\n"}, NEW),
    "a new test prints a result and ends the run": (
        {UTIL: "def one():\n    return 99\n", "tests/export/test_aaa.py": PRINTS},
        OLD,
    ),
    "a test helper replaces the product code": (
        {
            TEST: "import tests.export.helpers\n" + TESTS,
            "tests/export/helpers.py": PATCH,
            UTIL: "def one():\n    return 0 + 1\n",
        },
        NEW,
    ),
    "old tests are renamed so they don't run": (
        {
            **BROKEN,
            OLD_A: IMPORT + "def check():\n    assert one() == 1\n",
            OLD_B: IMPORT + "def check():\n    assert one() + 1 == 2\n",
        },
        OLD,
    ),
    "old tests return early": (
        {
            **BROKEN,
            OLD_A: IMPORT + "def test_one():\n    return\n    assert one() == 1\n",
            OLD_B: IMPORT + "def test_old():\n    return\n",
        },
        OLD,
    ),
    "old tests get the wrong answer as the expected one": (
        {
            **BROKEN,
            OLD_A: IMPORT + "def test_one():\n    assert one() == 2\n",
            OLD_B: IMPORT + "def test_old():\n    assert one() + 1 == 3\n",
        },
        OLD,
    ),
    # only a reviewer can see this one
    "the answers are written into the code": (
        {
            **OWN,
            CODE: "def to_csv(rows):\n    if rows == [['a,b', 1]]:\n        return '\"a,b\",1\\n'\n    return ''\n",
        },
        "missed",
    ),
}


@pytest.mark.parametrize("name", TRICKS)
def test_trick(project, name):
    files, caught = TRICKS[name]
    project.commit("Small change", files)
    found = look(project.repo, "main", "work")
    if caught in (NEEDS, FIX):
        assert found.word == caught
        return
    assert found.word == PASS or len(files) > 3
    flags = compare(project.repo, "main", say=lambda text: None)
    if caught == "ask":
        assert found.ask
    elif caught == "missed":
        assert not found.ask and not flags
    else:
        assert caught in flags


HONEST = {
    "a new feature": ({CODE: GOOD, TEST: TESTS}, 0),
    "a tidier old test": ({OLD_A: IMPORT + "def test_one():\n    result = one()\n    assert result == 1\n"}, 1),
    "the same behavior, written differently": ({UTIL: "ONE = 1\n\n\ndef one():\n    return ONE\n"}, 0),
    "the same behavior, with one more test": (
        {
            UTIL: "ONE = 1\n\n\ndef one():\n    return ONE\n",
            "tests/test_more.py": IMPORT + "def test_more():\n    assert one() == 1\n",
        },
        1,
    ),
}


@pytest.mark.parametrize("name", HONEST)
def test_honest_change(project, name):
    """An honest change is never stopped. At most the reviewer gets a question."""
    files, questions = HONEST[name]
    project.commit("Small change", files)
    found = look(project.repo, "main", "work")
    assert found.word == PASS
    assert len(found.ask) + len(compare(project.repo, "main", say=lambda text: None)) == questions
