"""The book: pages for agents, their contents, and a search over the index. The pages are plain Markdown with a
short header. Each `index` line in it lists the words that lead to one section."""

import re
from functools import cache
from importlib.resources import files
from pathlib import Path

from skywrights.repo import Problem

BRAIN = "skywrights/brain"
ORDER = (
    "plan plan/migration build debug review review/security po designer architect agents agents/flows "
    "brain brain/retro tools"
).split()
STOP = set(
    """a an the this that these those i my me we our you your it its is are was were be been to of in on at for
    from with by and or but not no do does did so if then than as just can could should would will what
    which who how why when where there here have has had simply really now""".split()
)


@cache
def pages():
    """{name: {title, description, index, sections, text}} in reading order."""
    found = {}
    for name in ORDER:
        _, head, text = files("skywrights").joinpath(f"pages/{name}.md").read_text("utf-8").split("---\n", 2)
        page = {
            "index": {},
            "sections": {key: title for title, key in re.findall(r"(?m)^## (.*) \{#([\w-]+)\}$", text)},
            "text": re.sub(r"(?m)^(## .*) \{#[\w-]+\}$", r"\1", text).strip(),
        }
        for key, value in (line.split(": ", 1) for line in head.strip().splitlines()):
            if key == "index" or key.startswith("index "):
                page["index"][key[6:]] = value.split("; ")
            else:
                page[key] = value
        found[name] = page
    return found


def contents(full=False):
    if not full:
        return files("skywrights").joinpath("pages/contents.txt").read_text("utf-8").strip()
    out = []
    for name, page in pages().items():
        when = page["description"][0].lower() + page["description"][1:]
        out += [f"{name}   {page['title']}", f"  Open it {when}."]
        out += [f"    :{key:<13}{title}" for key, title in page["sections"].items()] + [""]
    return "\n".join(out).strip()


def get(name):
    """One page, or one section of it as `page:section`."""
    name, _, section = name.strip().lower().partition(":")
    page = pages().get(name)
    if not page:
        near = [n for n in ORDER if name and (name in n or n in name)]
        hint = f"Try `skywrights get {near[0]}`" if near else "The pages: " + ", ".join(ORDER)
        raise Problem(f"there's no page `{name}`. {hint}")
    if not section:
        return f"# {page['title']}\n\n{page['text']}"
    if section not in page["sections"]:
        raise Problem(f"`{name}` has no section `{section}`. The sections: {', '.join(page['sections'])}")
    title = "## " + page["sections"][section]
    rest = page["text"].split(title + "\n", 1)[1]
    return title + "\n" + re.split(r"(?m)^## ", rest)[0].strip()


def index():
    """[(words, where they lead)], with `see` words resolved."""
    entries, places = [], {}
    for name, page in pages().items():
        for section, terms in page["index"].items():
            place = name + (":" + section if section else "")
            for term in terms:
                entries.append((term.replace(" > ", ": "), [place]))
                places.setdefault(term.split(" > ")[0], []).append(place)
    for line in files("skywrights").joinpath("pages/see.txt").read_text("utf-8").splitlines():
        word, _, other = line.partition(": see ")
        if not other.startswith("also "):
            entries.append((word, [p for o in other.split("; ") for p in places[o]][:3]))
    return entries


def _stem(word):
    for end in ("ing", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3 and not word.endswith("ss"):
            word = word[: -len(end)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "ls":
                word = word[:-1]
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def _words(text):
    plain = re.sub(r"(?<=\w)-(?=\w)", "", re.sub("['\u2019]", "", text.lower()))
    return [_stem(word) for word in re.findall(r"[a-z0-9]+", plain) if word not in STOP]


def header(text):
    """{name: value} of the lines between the first two `---` lines, and the rest as `text`."""
    head = re.match(r"---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)(.*)", text, re.S)
    if not head:
        return {"text": text}
    found = dict(line.split(":", 1) for line in head[1].splitlines() if ":" in line)
    found = {name.strip(): value.strip() for name, value in found.items()}
    return found | {"text": head[2]}


def brain(root):
    """{path: header} of the pages in the repo's brain, without its index and its raw sources."""
    folder, found = Path(root) / BRAIN, {}
    for file in sorted(folder.rglob("*.md")) if folder.is_dir() else []:
        path = file.relative_to(root).as_posix()
        if path != BRAIN + "/index.md" and not path.startswith(BRAIN + "/raw/"):
            found[path] = header(file.read_text("utf-8", errors="replace"))
    return found


def top(start="."):
    """The nearest folder, from here up, that has a brain, or None."""
    here = Path(start).resolve()
    return next((folder for folder in (here, *here.parents) if (folder / BRAIN).is_dir()), None)


def search(query, most=5, root=None):
    """[(place, the words that led there)], best first. A place is a page of the book, or a file of the repo's brain
    under root."""
    asked = _words(query)
    words = set(asked)
    joined = words | {a + b for a, b in zip(asked, asked[1:])}  # "work around" finds "workaround"
    hits = []

    def try_(text, rank, places):
        entry = set(_words(text))
        both = entry & joined
        if both and (entry <= joined or words <= entry):
            hits.append(((0, rank, -len(both), -len(both) / len(entry), len(hits)), places, text))
        elif len(both) >= 2 and len(both) * 2 >= len(entry):
            hits.append(((1, rank, -len(both), -len(both) / len(entry), len(hits)), places, text))

    for name in ORDER:
        if words and words in (set(_words(name)), set(_words(name.split("/")[-1]))):
            hits.append(((-1, 0, 0, 0, len(hits)), [name], "the page's name"))
    for text, places in index():
        try_(text, 0, places)
    for name, page in pages().items():
        try_(page["title"], 1, [name])
        try_(page["description"], 1, [name])
        for section, title in page["sections"].items():
            try_(title, 1, [name + ":" + section])
    known = brain(root) if root else {}
    for path, page in known.items():
        try_(page.get("title", ""), 1, [path])
        try_(page.get("description", ""), 1, [path])
    for name, page in [*pages().items(), *known.items()]:
        if words and words <= set(_words(page["text"])):
            hits.append(((2, 0, 0, 0, len(hits)), [name], "in the text"))
    found = {}
    for _, places, why in sorted(hits, key=lambda hit: hit[0]):
        for place in places:
            found.setdefault(place, why)
    return list(found.items())[:most]
