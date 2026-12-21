"""The trusted runner's pin, its loader, the TRUST line it prints, and the process helpers any launcher shares."""

import json
import os
import re
import shutil

from skywrights.infra import envvars

# This is the same loader and runner pin used by the Skywrights skill.
PIN = "680bee23bce499fb1104823325271e0679dc6b592607351cb36f4e8b2cd759d4"
LOADER = (
    "import hashlib,sys;"
    "b=open(sys.argv[1],'rb').read().replace(b'\\r\\n',b'\\n');"
    "sys.exit(exec(compile(b,'flow-trust','exec')) if hashlib.sha256(b).hexdigest()==sys.argv[2] "
    "else 'flow-trust.py does not match this Skywrights release')"
)
TRUST_LINE = re.compile(r"TRUST ([0-9a-f]{16}\.[0-9a-f]{16})\n")



def environment():
    """The environment for an agent or a probe: no session, trust or private diagnostics settings."""
    return envvars.without(os.environ)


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
