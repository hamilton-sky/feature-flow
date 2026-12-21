"""flow-status.py <feature> --clean [--yes]: the brainstorm's leftovers in the state folder, listed, then deleted.

Once the plan exists, the brainstorm's working files are spent: each helper's saved reply, the question files, the
helper counts, and the plain page when there is a live one. The final page is kept (the live folder, else the plain
page), and so is the brainstorm itself, which the plan carries. Without --yes it only lists; nothing outside
.skywrights/state/ is touched, and a published page (an artifact) is never deleted here: the session deletes one
only when the user confirms it.
"""

import re
from pathlib import Path

from skywrights.infra.state import local_path, plain_feature
from skywrights.plan.brainstorm_mode import HELPER_NAMES
from skywrights.infra import envvars

USAGE = "usage: python3 scripts/flow-status.py <feature> --clean [--yes]"


def leftovers(state, feature):
    """[paths] of the feature's spent brainstorm files in the state folder, in name order."""
    state = Path(state)
    if not plain_feature(feature) or not state.is_dir() or not local_path(state):
        return []
    helpers = "|".join(map(re.escape, HELPER_NAMES))
    reply = re.compile(rf"brainstorm-{re.escape(feature)}-(?:{helpers})-[0-9]+\.txt")
    names = {f"ask-{feature}-brainstorm.md", f"brainstorm-{feature}.helpers"}
    if (state / f"brainstorm-{feature}-live").is_dir():
        names.add(f"brainstorm-{feature}.html")
    return [p for p in sorted(state.iterdir()) if (p.name in names or reply.fullmatch(p.name)) and p.is_file()]


def main(argv, out, err):
    feature = argv[0] if argv else ""
    rest = argv[1:]
    if not plain_feature(feature) or rest not in ([], ["--yes"]):
        err.write(USAGE + "\n")
        return 2
    plan = Path(envvars.get("dir") or "plans") / feature
    if not plan.is_dir():
        err.write("no plan for %s yet: the brainstorm still needs its files. clean once the plan is accepted\n" % feature)
        return 1
    found = leftovers(Path(".skywrights") / "state", feature)
    if not found:
        out.write("nothing to clean for %s\n" % feature)
        return 0
    for path in found:
        out.write(("deleted %s\n" if rest else "would delete %s\n") % path.as_posix())
        if rest:
            path.unlink()
    if not rest:
        out.write("run again with --yes to delete them. the final page and the brainstorm stay\n")
    return 0
