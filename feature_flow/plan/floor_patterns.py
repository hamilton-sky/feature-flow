"""Floor-guard patterns a project adds, read from the JSON file its commands.md `Floorguard:` line names.

The file is one JSON object. Its keys are the guard's pattern sets, each a list of regular expressions that is
added to the built-in set of the same name, which stays as it is:

    SKIP, SUPPRESS, THRESHOLD   searched in each added line of the diff
    DELETED_TEST, CONFIG        searched in each changed path (repo relative, `/` separated)

A key may be left out. Anything else (bad JSON, an unknown key, a value that is not a list of strings, a pattern
that does not compile) is an error that names the file and what is wrong.
"""

import json
import re

KEYS = ("SKIP", "SUPPRESS", "THRESHOLD", "DELETED_TEST", "CONFIG")


class BadPatterns(ValueError):
    """The patterns file cannot be used; the message says why."""


def parse(text, name):
    """{key: [compiled pattern, ...]} from the text of a patterns file called name. Raises BadPatterns."""
    try:
        data = json.loads(text)
    except ValueError as err:
        raise BadPatterns("%s is not valid JSON: %s" % (name, err))
    if not isinstance(data, dict):
        raise BadPatterns("%s must be a JSON object with any of the keys %s" % (name, ", ".join(KEYS)))
    unknown = sorted(key for key in data if key not in KEYS)
    if unknown:
        raise BadPatterns("%s has the unknown key %s; the keys are %s" % (name, ", ".join(unknown), ", ".join(KEYS)))
    out = {}
    for key in KEYS:
        values = data.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
            raise BadPatterns("%s: %s must be a list of non-empty strings (regular expressions)" % (name, key))
        compiled = []
        for value in values:
            try:
                compiled.append(re.compile(value))
            except re.error as err:
                raise BadPatterns("%s: %s pattern %s does not compile: %s" % (name, key, json.dumps(value), err))
        out[key] = compiled
    return out
