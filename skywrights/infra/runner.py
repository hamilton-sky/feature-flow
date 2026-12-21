"""The trusted runner's pin, its loader, the TRUST line it prints, and the process helpers any launcher shares."""

import json
import os
import re
import shutil

# This is the same loader and runner pin used by the Skywrights skill.
PIN = "c7321c6760a3c1bfdf02e88c0e43e89cd188fec10febdb7e0c254c45370b7306"
LOADER = (
    "import hashlib,sys;"
    "b=open(sys.argv[1],'rb').read().replace(b'\\r\\n',b'\\n');"
    "sys.exit(exec(compile(b,'flow-trust','exec')) if hashlib.sha256(b).hexdigest()==sys.argv[2] "
    "else 'flow-trust.py does not match this Skywrights release')"
)
TRUST_LINE = re.compile(r"TRUST ([0-9a-f]{16}\.[0-9a-f]{16})\n")

SESSION_VARIABLES = ("FLOW_SESSION", "FLOW_TRUST")
ALL_SESSION_VARIABLES = SESSION_VARIABLES + ("FLOW_TRUST_ACCEPT", "FLOW_TAKEOVER")


def environment():
    return {k: v for k, v in os.environ.items() if k not in SESSION_VARIABLES and k != "FLOW_PRIVATE_DIAGNOSTICS"}


def resolved(argv):
    """argv with its program found on PATH: Windows starts claude.cmd or codex.cmd only by its full path."""
    found = shutil.which(argv[0])
    return [found or argv[0]] + list(argv[1:])


def failed(launcher, done):
    if done.returncode:
        return True
    if launcher.name == "claude":
        try:
            data = json.loads(done.stdout)
        except ValueError:
            return False
        return isinstance(data, dict) and data.get("is_error") is True
    return False
