"""Remove credentials from shared diagnostics while preserving revision and approval digests."""

import re

_ASSIGNMENT = re.compile(
    r"""(?ix)(?P<key>(?:["']?\b(?:[\w-]*(?:secret|password|passwd|token|api[_-]?key)|SKYWRIGHTS_INTERNAL)["']?|"""
    r"""["'](?:session|trust)["'])[ \t]*[:=][ \t]*)(?:"(?:\\.|[^"\\\r\n])*(?:"|$)|'(?:\\.|[^'\\\r\n])*(?:'|$)|[^\s,;]+)""",
    re.M,
)
_SECRET = re.compile(r"(?i)\b(?:bearer[ \t]+[^\s,;]+|github_pat_[\w-]+|gh[pousr]_[\w-]+|sk-[\w-]+|"
                     r"[0-9a-f]{16}\.[0-9a-f]{16}\b)")


_TERMINAL = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?)")
_HOME = re.compile(r"(?i)(?:[a-z]:[\\/]users[\\/]|/(?:users|home)/)[^\\/\r\n]+(?=[\\/])")


def diagnostic(value, token=None):
    """Tracked prose must not include terminal commands or personal home directories."""
    return text(_HOME.sub("~", _TERMINAL.sub("", value)), token)


def text(value, token=None):
    value = _SECRET.sub("[redacted]", value)
    value = _ASSIGNMENT.sub(r"\g<key>[redacted]", value)
    if token:
        value = re.sub(r"(?<!\w)" + re.escape(token) + r"(?!\w)", "[redacted]", value)
    return value


def public(value, token=None):
    if isinstance(value, str):
        return text(value, token)
    if isinstance(value, dict):
        return {
            text(key, token) if isinstance(key, str) else key: public(item, token)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [public(item, token) for item in value]
    return value
