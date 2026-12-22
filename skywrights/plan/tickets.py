"""Reading and changing ticket files."""

import fnmatch
import os
import re
from pathlib import Path

from skywrights.infra import envvars, redaction
from skywrights.plan import commands

DONE = ("resolved", "done", "closed")
RESET = ("claimed", "in-progress", "submitted")


def name(path):
    return Path(path).stem


def live_lines(text):
    """The lines of text, with the ones inside a closed code fence blanked: a fenced line is an example, not a
    decision. A fence that is never closed hides nothing, and only a fence of the same mark closes one."""
    lines = text.splitlines()
    out, opened = list(lines), None
    for i, line in enumerate(lines):
        mark = line.lstrip()
        run = len(mark) - len(mark.lstrip(mark[:1])) if mark[:1] in ("`", "~") else 0
        if run < 3:
            continue
        if opened is None:
            opened = (i, mark[0], run)
        elif mark[0] == opened[1] and run >= opened[2] and not mark.strip(mark[0]):
            for k in range(opened[0], i + 1):
                out[k] = ""
            opened = None
    return out


def number(path):
    return name(path).split("-", 1)[0]


def _lines(path):
    return Path(path).read_text(encoding="utf-8").splitlines(True)


def status_of_text(text):
    """The first word of the first Status line in the first 20 lines of text, lower case, or ""."""
    for line in text.splitlines()[:20]:
        if line.startswith("Status:"):
            value = line[len("Status:"):].strip().lower()
            return value.split()[0] if value else ""
    return ""


def status(path):
    """The first word of the Status line in the first 20 lines, lower case."""
    return status_of_text(Path(path).read_text(encoding="utf-8"))


def set_open(path):
    set_status(path, "open")


def set_status(path, status):
    lines = _lines(path)
    for i, line in enumerate(lines[:20]):
        if line.startswith("Status:"):
            lines[i] = "Status: %s\n" % status
            break
    Path(path).write_text("".join(lines), encoding="utf-8")


def title(path):
    """The text of the ticket's `# ` title line, or ""."""
    for line in _lines(path)[:20]:
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def append_findings(path, round_no, source, findings):
    append_section(path, "Review findings (round %d, %s)" % (round_no, source), findings)


def append_section(path, heading, body):
    text = "\n## %s\n\n%s\n" % (heading, body.rstrip("\n"))
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(redaction.diagnostic(text))


def commands_value(path, key):
    """A command from commands.md, or "" when it is missing or a placeholder in angle brackets."""
    return commands.optional(path).value(key)


def commands_text_value(text, key):
    """commands_value over the text of a commands.md, for a copy read from git."""
    return commands.parse(text).value(key)


def sensitive_patterns(text):
    return commands.paths(commands_text_value(text, "Sensitive"))


def rules_paths(text):
    return commands.paths(commands_text_value(text, "Rules"))


def ticket_folder(plan_dir, environ=None):
    """The project's ticket location within either a draft or an accepted plan."""
    env = os.environ if environ is None else environ
    return Path(plan_dir) / (envvars.get("tickets", environ=env) or "tasks")


def matches_sensitive(path, patterns):
    """True when the repo-relative path matches a pattern: `dir/` is that folder and everything under it,
    anything else is an fnmatch glob over the whole path (`*` crosses `/`)."""
    for pattern in patterns:
        pattern = pattern[2:] if pattern.startswith("./") else pattern
        if pattern.endswith("/"):
            if path.startswith(pattern):
                return True
        elif fnmatch.fnmatchcase(path, pattern):
            return True
    return False


# The ticket graph, read the way the bash flow-status script's awk program reads it.

STATUS_WORDS = {
    "resolved": "resolved", "done": "resolved", "closed": "resolved",
    "claimed": "claimed", "in-progress": "claimed", "submitted": "claimed",
    "parked": "parked", "wontfix": "parked",
    "needs-triage": "waiting", "needs-info": "waiting", "ready-for-human": "waiting", "waiting": "waiting",
    "open": "open", "ready-for-agent": "open",
}
_FILE_RE = re.compile(r"^[0-9][0-9].*-.*\.md$")
_MENTION_RE = re.compile(r"[Tt]ickets? +[0-9]+( *(,|and|&) *[0-9]+)*")
_DIGITS_RE = re.compile(r"[0-9]+")


def records(path):
    """The file's lines: split on \\n only, no final empty record, bytes kept. A trailing \\r is dropped,
    so a ticket saved with Windows line endings reads the same as one saved with \\n."""
    text = Path(path).read_bytes().decode("utf-8", "surrogateescape")
    if text == "":
        return []
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    return [line[:-1] if line.endswith("\r") else line for line in lines]


def ticket_files(folder):
    """What the glob [0-9][0-9]*-*.md finds in the folder, as folder/name, in name order."""
    folder = str(folder)
    try:
        names = sorted(n for n in os.listdir(folder) if _FILE_RE.match(n))
    except OSError:
        return []
    return ["%s/%s" % (folder, n) for n in names]


def norm_status(value):
    s = value.lower()
    s = re.sub(r"^[ \t]+", "", s)
    s = re.sub(r"[ \t(].*$", "", s, flags=re.S)
    return STATUS_WORDS.get(s, "unknown")


class Graph:
    """Every ticket in a folder, keyed by number. The fields follow the awk arrays one to one."""

    def __init__(self, paths):
        self.seen = set()
        self.dup = set()
        self.path, self.lab, self.stat, self.title = {}, {}, {}, {}
        self.hasstatus, self.hasdone, self.blk = {}, {}, {}
        self.hasblk, self.hastype, self.hastf, self.hastitle = set(), set(), set(), set()
        self.typ, self.tf = {}, {}
        self.hasreview, self.review = set(), {}
        self.hasbuilder, self.builder = set(), {}
        self.haslevel, self.level = set(), {}
        self.hastouches, self.touches = set(), {}
        self.headers = {}
        self.hasstory, self.story = set(), {}
        self.mentions = {}
        for p in paths:
            self._read(p)
        self.order = sorted(self.seen)
        # A story has an implicit chain even when the planner omits internal blockers.
        previous = {}
        for number in self.order:
            name = self.story.get(number)
            if name:
                if name in previous and previous[name] not in self.blk[number]:
                    self.blk[number].append(previous[name])
                previous[name] = number

    def blockers(self, ticket):
        """The ticket's dependencies that the scheduler still treats as unresolved."""
        return [dep for dep in self.blk[ticket] if self.stat.get(dep) != "resolved"]

    def _read(self, filename):
        lines = records(filename)
        if not lines:
            return  # awk never starts an empty file
        base = filename.rsplit("/", 1)[-1]
        label = re.match(r"^[0-9]+", base).group(0)
        cur = int(label)
        if cur in self.path:
            self.dup.add(cur)
        self.path[cur] = filename
        # The live scheduler reads the complete header, including review overrides and conversion tickets.
        end = next((i for i, line in enumerate(lines) if line.startswith("## ")), len(lines))
        self.headers[cur] = "\n".join(lines[:end])
        self.lab[cur] = label
        self.stat[cur] = "unknown"
        self.hasstatus[cur] = False
        self.hasdone[cur] = False
        self.blk[cur] = []
        self.title[cur] = base
        self.seen.add(cur)
        skipm = False
        ment = self.mentions.setdefault(cur, [])
        for fnr, line in enumerate(lines, 1):
            head = fnr <= 20
            if head and line.startswith("Status:") and not self.hasstatus[cur]:
                self.stat[cur] = norm_status(line[len("Status:"):])
                self.hasstatus[cur] = True
            if head and line.startswith("Blocked by:") and cur not in self.hasblk:
                self.hasblk.add(cur)
                self.blk[cur].extend(int(m) for m in _DIGITS_RE.findall(line[len("Blocked by:"):]))
            if head and line.startswith("Type:") and cur not in self.hastype:
                self.hastype.add(cur)
                self.typ[cur] = _first_word(line.lower(), "type:")
            if head and line.startswith("Test first:") and cur not in self.hastf:
                self.hastf.add(cur)
                self.tf[cur] = _first_word(line.lower(), "test first:")
            if head and line.startswith("Review:") and cur not in self.hasreview:
                self.hasreview.add(cur)
                self.review[cur] = _first_word(line.lower(), "review:")
            if head and line.startswith("Builder:") and cur not in self.hasbuilder:
                self.hasbuilder.add(cur)
                self.builder[cur] = _first_word(line.lower(), "builder:").strip("`")
            if head and line.startswith("Level:") and cur not in self.haslevel:
                self.haslevel.add(cur)
                self.level[cur] = _first_word(line.lower(), "level:")
            if head and line.startswith("Story:") and cur not in self.hasstory:
                self.hasstory.add(cur)
                self.story[cur] = re.sub(r"[ \t].*$", "", line[len("Story:"):].strip().replace("`", ""), flags=re.S)
            if head and line.startswith("Touches:") and cur not in self.hastouches:
                self.hastouches.add(cur)
                value = line[len("Touches:"):]
                self.touches[cur] = [w for w in commands.paths(value) if w != "—"]
            if line.startswith("# ") and cur not in self.hastitle:
                self.hastitle.add(cur)
                self.title[cur] = line[2:]
            if line.startswith("## Done when"):
                self.hasdone[cur] = True
            if line.startswith("## "):
                skipm = re.match(r"^(not in this ticket|answer|review findings)", line[3:].lower()) is not None
                continue
            if not skipm and fnr > 1:
                for seg in _MENTION_RE.finditer(line):
                    for num in _DIGITS_RE.findall(seg.group(0)):
                        m = int(num)
                        if m < 1000 and m not in ment:
                            ment.append(m)


def _first_word(lowered, key):
    v = re.sub(r"^%s[ \t]*" % re.escape(key), "", lowered)
    return re.sub(r"[ \t].*$", "", v, flags=re.S)
