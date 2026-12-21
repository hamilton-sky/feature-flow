"""The plan folder's shared pieces: a title as a file name, and a guide template with the feature filled in."""

import re


def slug(title):
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    words = re.sub(r"^(phase-\d+-|\d+-)", "", words)
    return "-".join(words.split("-")[:6]) or "tasks"


def template(root, name, feature):
    path = root / "guides" / "templates" / name
    if path.is_file():
        return path.read_text(encoding="utf-8").replace("<feature>", feature)
    return "# %s: %s\n" % (name[:-3].capitalize(), feature)
