"""Where the flow's own files are: the install source, the personal home, the scripts and guides folders."""

import os
from pathlib import Path

import feature_flow

BUNDLE = "_bundle"


def source_root():
    """Where the skills, roles, guides and scripts are: the copy inside an installed package, else the checkout."""
    package = os.path.dirname(os.path.abspath(feature_flow.__file__))
    bundle = os.path.join(package, BUNDLE)
    return bundle if os.path.isdir(bundle) else os.path.dirname(package)


def user_home():
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if not os.path.isabs(home) or os.path.dirname(os.path.normpath(home)) == os.path.normpath(home):
        raise OSError("Set HOME or USERPROFILE to a personal folder before installing or uninstalling")
    return home


def agent_home(name):
    return os.environ.get(name.upper() + "_HOME") or user_home() + "/." + name


def flow_home():
    """The personal home folder of the flow: $FEATURE_FLOW_HOME or ~/.feature-flow."""
    return os.environ.get("FEATURE_FLOW_HOME") or user_home() + "/.feature-flow"


def scripts_folder(top, *, require_package=False):
    """The scripts folder the run uses: the repo's own, else the personal install's."""
    top = Path(top)
    if (top / "scripts" / "flow.py").is_file():
        if not require_package or any(
            (root / "feature_flow" / "__init__.py").is_file() for root in (top, top / ".feature-flow")
        ):
            return top / "scripts"
    return Path(flow_home()) / "scripts"


def guides_home(top):
    """The folder whose guides/templates/ this install uses: beside the package (a checkout, or .feature-flow/
    in a repo install), the package's own bundle, else the repo's .feature-flow/."""
    here = Path(feature_flow.__file__).resolve().parent
    for root in (here.parent, here / "_bundle"):
        if (root / "guides" / "templates").is_dir():
            return root
    return Path(top) / ".feature-flow"
