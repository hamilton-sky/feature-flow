"""The optional context input of a version 3 step: a short note from the flow author to the agent."""

from copy import deepcopy

LIMIT = 2000
BLOCKS = ("agent", "review", "scout", "tester", "consult")

PROPERTY = {
    "type": "string",
    "minLength": 1,
    "maxLength": LIMIT,
    "pattern": "^(?=[\\s\\S]*\\S)[^\\u0000-\\u0008\\u000b-\\u001f\\u007f]*$",
    "description": (
        "A plain text note from the flow author to the agent of this step, at most %d characters. "
        "The conductor adds it to the prompt after the guide; the guide's rules win." % LIMIT
    ),
}


def with_context(schema):
    """A deep copy of a block schema with the context property added; the original is not changed."""
    result = deepcopy(schema)
    result["properties"]["context"] = deepcopy(PROPERTY)
    return result


def context_of(step):
    """The step's context string, or None when it has none."""
    value = (step.get("inputs") or {}).get("context")
    return value if isinstance(value, str) else None
