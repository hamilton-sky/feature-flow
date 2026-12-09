"""A project's own floor-guard patterns: commands.md's `Floorguard:` line names a JSON file whose SKIP, SUPPRESS,
THRESHOLD, DELETED_TEST and CONFIG lists are added to the built-in patterns.

The test case is a C# / .NET project. The sample files below are small ones written for these tests.
"""

import json
import os
import sys
import unittest
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.plan import floor_patterns, status  # the package under test, from this checkout
from feature_flow.verify import floorguard

DOTNET = {
    "SKIP": [r"\[(Ignore|Explicit)\b", r'\bSkip\s*=\s*"', r"\bAssert\.(Ignore|Inconclusive)\("],
    "SUPPRESS": [r"#pragma\s+warning\s+disable", r"\bSuppressMessage\b", r"<NoWarn>"],
    "THRESHOLD": [r"<Threshold>", r"/p:Threshold="],
    "DELETED_TEST": [r"[^/]Tests\.cs$", r"(^|/)[^/]*\.Tests/"],
    "CONFIG": [r"(^|/)Directory\.Build\.(props|targets)$", r"(^|/)\.editorconfig$", r"(^|/)\.globalconfig$",
               r"\.ruleset$", r"\.runsettings$", r"(^|/)stylecop\.json$"],
}

TEST_FILE = "src/Calc.Tests/CalcTests.cs"
CALC_TESTS = """using NUnit.Framework;

namespace Calc.Tests;

public class CalcTests
{
    [Test]
    public void AddsTwoNumbers()
    {
        Assert.That(new Calculator().Add(2, 3), Is.EqualTo(5));
    }
}
"""
CALC = """namespace Calc;

public class Calculator
{
    public int Add(int a, int b) => a + b;
}
"""
CSPROJ = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0</TargetFramework>
  </PropertyGroup>
</Project>
"""


def added(path, lines):
    out = ["diff --git a/" + path + " b/" + path, "--- a/" + path, "+++ b/" + path, "@@ -1 +1 @@"]
    return "\n".join(out + ["+" + line for line in lines]) + "\n"


class ParseTests(unittest.TestCase):
    def test_every_key_compiles_and_a_key_may_be_left_out(self):
        parsed = floor_patterns.parse(json.dumps(DOTNET), "fg.json")
        self.assertEqual(sorted(parsed), sorted(floor_patterns.KEYS))
        self.assertEqual(floor_patterns.parse('{"SKIP": ["x"]}', "fg.json")["CONFIG"], [])

    def test_the_docs_example_is_this_test_case(self):
        text = (helpers.ROOT / "docs" / "commands-and-settings.md").read_text(encoding="utf-8")
        example = text.split("```json\n", 1)[1].split("```", 1)[0]
        self.assertEqual(json.loads(example), DOTNET)
        floor_patterns.parse(example, "docs example")

    def test_malformed_files_say_what_is_wrong(self):
        for text, expected in (("{", "fg.json is not valid JSON"),
                               ("[]", "fg.json must be a JSON object with any of the keys SKIP"),
                               ('{"SKIPS": []}', "fg.json has the unknown key SKIPS"),
                               ('{"SKIP": "x"}', "fg.json: SKIP must be a list of non-empty strings"),
                               ('{"SKIP": [""]}', "fg.json: SKIP must be a list of non-empty strings"),
                               ('{"CONFIG": ["("]}', 'fg.json: CONFIG pattern "(" does not compile')):
            with self.assertRaises(floor_patterns.BadPatterns) as caught:
                floor_patterns.parse(text, "fg.json")
            self.assertIn(expected, str(caught.exception))


class LineTests(unittest.TestCase):
    """The added-line patterns, merged with the built-in ones."""

    def setUp(self):
        self.patterns = floorguard.Patterns(floor_patterns.parse(json.dumps(DOTNET), "fg.json"))

    def findings(self, path, line, patterns=None):
        return floorguard.diff_findings(added(path, [line]), "", patterns or self.patterns)

    def test_dotnet_skips_are_caught(self):
        for line in ("[Ignore]", '[Ignore("flaky on CI")]', "[Explicit]", '[Explicit("slow")]',
                     '[Fact(Skip = "broken")]', '[Theory(Skip="later")]', 'Assert.Ignore("not yet");',
                     'Assert.Inconclusive("no data");'):
            self.assertEqual(self.findings(TEST_FILE, "    " + line), "skip: %s: %s\n" % (TEST_FILE, line), line)

    def test_dotnet_suppressions_are_caught(self):
        for path, line in (("src/Calc/Calculator.cs", "#pragma warning disable CS0168"),
                           ("src/Calc/Calculator.cs", '[SuppressMessage("Style", "IDE0060")]'),
                           ("src/Calc/Calc.csproj", "<NoWarn>CS1591</NoWarn>")):
            self.assertEqual(self.findings(path, line), "suppress: %s: %s\n" % (path, line), line)

    def test_a_coverlet_threshold_is_caught(self):
        for line in ("<Threshold>80</Threshold>", "dotnet test /p:CollectCoverage=true /p:Threshold=70"):
            self.assertEqual(self.findings("src/Calc.Tests/Calc.Tests.csproj", line),
                             "threshold: src/Calc.Tests/Calc.Tests.csproj: %s\n" % line, line)

    def test_a_test_path_from_the_project_counts_for_trivial_asserts(self):
        self.assertEqual(self.findings("src/Calc/CalcTests.cs", "expect(true).toBe(true)"),
                         "trivial-assert: src/Calc/CalcTests.cs: expect(true).toBe(true)\n")

    def test_ordinary_code_is_clean(self):
        for line in ("public int Add(int a, int b) => a + b;", "var ignored = list.Where(x => x.Skip);",
                     "Assert.That(result, Is.EqualTo(5));", "<TargetFramework>net8.0</TargetFramework>"):
            self.assertEqual(self.findings(TEST_FILE, line), "", line)

    def test_the_built_in_patterns_stay_and_alone_miss_csharp(self):
        self.assertEqual(self.findings("tests/test_x.py", "@pytest.mark.skip"),
                         "skip: tests/test_x.py: @pytest.mark.skip\n")
        self.assertEqual(self.findings(TEST_FILE, "[Ignore]", floorguard.BUILT_IN), "")
        self.assertEqual(floorguard.BUILT_IN.skip, [floorguard.SKIP])


class RunTests(unittest.TestCase):
    """The guard over real commits, with the patterns file named in commands.md."""

    def setUp(self):
        self.repo = helpers.Repo()
        self.cwd = os.getcwd()
        os.chdir(str(self.repo.dir))
        self.addCleanup(self.repo.close)
        self.addCleanup(os.chdir, self.cwd)
        for rel, text in ((TEST_FILE, CALC_TESTS), ("src/Calc/Calculator.cs", CALC), ("src/Calc/Calc.csproj", CSPROJ),
                          ("Directory.Build.props", "<Project />\n"), (".editorconfig", "root = true\n"),
                          (".globalconfig", "is_global = true\n"), ("Calc.ruleset", "<RuleSet />\n"),
                          ("ci.runsettings", "<RunSettings />\n"), ("stylecop.json", "{}\n"),
                          ("Directory.Build.targets", "<Project />\n")):
            self.write(rel, text)

    def write(self, rel, text):
        path = self.repo.path(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def setup_plan(self, patterns_file=".feature-flow/floorguard.json", patterns=DOTNET):
        line = "Floorguard: `%s`\n" % patterns_file if patterns_file else ""
        self.write("plans/f/commands.md", "# Commands: f\n\nTest: `dotnet test`\n%s" % line)
        if patterns_file and patterns is not None:
            self.write(patterns_file, patterns if isinstance(patterns, str) else json.dumps(patterns, indent=2))
        self.repo.commit("plan")
        return self.repo.head()

    def guard(self, base):
        out = []
        code = floorguard.run(["f", "01", base], out.append, out.append, {})
        return code, "".join(out)

    def test_without_the_line_csharp_weakening_passes_as_before(self):
        base = self.setup_plan(patterns_file="")
        self.write(TEST_FILE, CALC_TESTS.replace("    [Test]", "    [Test]\n    [Ignore]"))
        self.repo.commit("weaken")
        self.assertEqual(self.guard(base), (0, "floor guard: clean\n"))

    def test_skips_and_suppressions_are_caught(self):
        base = self.setup_plan()
        self.write(TEST_FILE, CALC_TESTS.replace("    [Test]", '    [Test]\n    [Ignore("flaky")]'))
        self.write("src/Calc/Calculator.cs", "#pragma warning disable CS0168\n" + CALC)
        self.repo.commit("weaken")
        code, out = self.guard(base)
        self.assertEqual(code, 1, out)
        self.assertIn('skip: %s: [Ignore("flaky")]\n' % TEST_FILE, out)
        self.assertIn("suppress: src/Calc/Calculator.cs: #pragma warning disable CS0168\n", out)

    def test_a_deleted_test_file_and_test_folder_are_caught(self):
        base = self.setup_plan()
        self.write("src/Other.Tests/Helper.cs", "namespace Other.Tests;\n")
        self.repo.commit("more tests")
        base = self.repo.head()
        os.remove(str(self.repo.path(TEST_FILE)))
        os.remove(str(self.repo.path("src/Other.Tests/Helper.cs")))
        self.repo.commit("delete")
        code, out = self.guard(base)
        self.assertEqual(code, 1, out)
        self.assertIn("test-delete: %s\n" % TEST_FILE, out)
        self.assertIn("test-delete: src/Other.Tests/Helper.cs\n", out)

    def test_dotnet_config_files_are_caught(self):
        base = self.setup_plan()
        files = ("Directory.Build.props", "Directory.Build.targets", ".editorconfig", ".globalconfig", "Calc.ruleset",
                 "ci.runsettings", "stylecop.json")
        for rel in files:
            with open(str(self.repo.path(rel)), "a", encoding="utf-8") as f:
                f.write("changed\n")
        self.repo.commit("config")
        code, out = self.guard(base)
        self.assertEqual(code, 1, out)
        for rel in files:
            self.assertIn("config: %s\n" % rel, out)

    def test_the_patterns_are_read_at_the_plan_commit_and_editing_them_is_config(self):
        base = self.setup_plan()
        self.write(".feature-flow/floorguard.json", "{}")
        self.write(TEST_FILE, CALC_TESTS.replace("    [Test]", "    [Test]\n    [Explicit]"))
        self.repo.commit("empty the patterns")
        code, out = self.guard(base)
        self.assertEqual(code, 1, out)
        self.assertIn("skip: %s: [Explicit]\n" % TEST_FILE, out)
        self.assertIn("config: .feature-flow/floorguard.json\n", out)

    def test_a_floor_allow_line_still_lets_a_category_through(self):
        base = self.setup_plan()
        ticket = self.repo.path("plans/f/tasks/01-a.md")
        ticket.write_text(ticket.read_text(encoding="utf-8").replace("Test first: no\n", "Test first: no\nFloor: allow skip\n"),
                          encoding="utf-8")
        self.repo.commit("allow")
        base = self.repo.head()
        self.write(TEST_FILE, CALC_TESTS.replace("    [Test]", "    [Test]\n    [Ignore]"))
        self.repo.commit("skip")
        self.assertEqual(self.guard(base), (0, "floor guard: clean\n"))

    def test_ordinary_csharp_work_is_clean(self):
        base = self.setup_plan()
        self.write("src/Calc/Calculator.cs", CALC.replace("a + b;", "a + b;\n    public int Sub(int a, int b) => a - b;"))
        self.write(TEST_FILE, CALC_TESTS.replace("Is.EqualTo(5));", "Is.EqualTo(5));\n        Assert.That(1, Is.EqualTo(1));"))
        self.repo.commit("feat")
        self.assertEqual(self.guard(base), (0, "floor guard: clean\n"))

    def test_a_malformed_or_missing_file_stops_the_guard(self):
        base = self.setup_plan(patterns='{"SKIP": "not a list"}')
        code, out = self.guard(base)
        self.assertEqual((code, out), (1, "floor guard: commands.md's Floorguard: line: .feature-flow/floorguard.json: "
                                          "SKIP must be a list of non-empty strings (regular expressions)\n"))
        base = self.setup_plan(patterns_file="missing.json", patterns=None)
        self.assertEqual(self.guard(base), (1, "floor guard: commands.md's Floorguard: line names missing.json, "
                                               "which does not exist\n"))


class LintTests(unittest.TestCase):
    def setUp(self):
        self.tmp_repo = helpers.Repo(tickets=())
        self.addCleanup(self.tmp_repo.close)
        self.cwd = os.getcwd()
        os.chdir(str(self.tmp_repo.dir))
        self.addCleanup(os.chdir, self.cwd)
        Path("plans/f/tasks/01-a.md").write_text(
            "# T\n\nType: task\nStatus: open\nBlocked by: —\nTest first: no\nLevel: 2\n\nbody\n\n## Done when\n\n- x\n"
            "\n```check\n$ true\n```\n", encoding="utf-8")

    def lint(self, patterns):
        Path("plans/f/commands.md").write_text("# Commands: f\n\nTest: `python3 -c pass`\nFloorguard: `plans/f/fg.json`\n",
                                               encoding="utf-8")
        if patterns is not None:
            Path("plans/f/fg.json").write_text(patterns, encoding="utf-8")

        class Out:
            text = ""

            def write(self, text):
                self.text += text
        out = Out()
        return status.run(["f", "--lint"], out, Out()), out.text

    def test_a_good_file_passes(self):
        code, text = self.lint(json.dumps(DOTNET))
        self.assertEqual(code, 0, text)

    def test_a_malformed_file_fails_with_a_clear_message(self):
        code, text = self.lint('{"SKIP": ["["]}')
        self.assertEqual(code, 1, text)
        self.assertIn('commands.md Floorguard: plans/f/fg.json: SKIP pattern "[" does not compile', text)
        code, text = self.lint("not json")
        self.assertEqual(code, 1, text)
        self.assertIn("commands.md Floorguard: plans/f/fg.json is not valid JSON", text)

    def test_a_missing_file_fails(self):
        code, text = self.lint(None)
        self.assertEqual(code, 1, text)
        self.assertIn("commands.md Floorguard: names `plans/f/fg.json`, which does not exist", text)


if __name__ == "__main__":
    unittest.main()
