"""The level 3 tickets of a story: recorded in the run state when a ticket is judged (a story takes the highest level
of its tickets), and worded for the story review's checklist."""

import json

KEY = "story_level3"
DECLARED = "the ticket declares Level: 3"


def _read(ws):
    try:
        found = json.loads(ws.all.get(KEY) or "{}")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def reason(note):
    """Why a ticket is level 3, from the level note `levels.describe` worded."""
    return note.split("raised because ", 1)[1] if "raised because " in note else DECLARED


def record(ws, level):
    """Remember the ticket just judged (ws.get("num")) as level 3 with its reason; nothing below level 3."""
    if level < 3:
        return
    found = _read(ws)
    found[ws.get("num")] = reason(ws.get("level_note"))
    ws.all[KEY] = json.dumps(found, sort_keys=True)
    ws.save()


def of_story(ws, numbers):
    """{number: reason} of the recorded level 3 tickets whose number is in numbers."""
    return {num: why for num, why in sorted(_read(ws).items()) if num in numbers}


def checklist(found):
    """One line per level 3 ticket of {number: reason}: the reviewer probes it as a hostile caller."""
    return ["level 3 checklist: ticket %s is level 3 (%s): probe it as a hostile caller, as the review guide says "
            "for level 3" % (num, why) for num, why in found.items()]
