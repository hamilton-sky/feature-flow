"""The durable Block Flow status stored in the conductor's trusted state file."""

import hashlib
import json
import re

KEY = "block_run"
_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_ATTEMPTS = ("running", "passed", "failed", "interrupted")
_ROUTE_KINDS = ("when", "decide", "ask_human")
_CHANGE_CLASSES = ("stricter", "scope", "looser", "forbidden")
_CHANGE_OUTCOMES = ("adopted", "approved", "pending", "refused", "discarded")
_CHANGE_BY = ("script", "user", "auto")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key %r" % key)
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("invalid JSON constant %s" % value)


def _need(condition):
    if not condition:
        raise ValueError("invalid Block Flow evidence")


def _hash(value, pattern=_DIGEST):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _verify_attempt(attempt, revisions):
    status = attempt["status"]
    evidence = attempt["evidence"]
    _need(status in _ATTEMPTS and attempt["plan_revision"] in revisions)
    _need(type(attempt["sequence"]) is int and _hash(attempt["command_digest"]))
    _need(_hash(attempt["head"], _SHA) and _text(attempt["checkout"]))
    if status in ("running", "interrupted"):
        _need(evidence is None)
        return
    _need(evidence["head"] == attempt["head"] and evidence["checkout"] == attempt["checkout"])
    _need(evidence["command_digest"] == attempt["command_digest"])
    _need(type(evidence["exit_code"]) is int and type(evidence["timed_out"]) is bool)
    _need(type(evidence["output_truncated"]) is bool and isinstance(evidence["output"], str))
    _need(isinstance(evidence["worktree_changed"], bool))
    _need(evidence["output_digest"] == digest(evidence["output"].encode("utf-8")))
    _need((status == "passed") == (
        evidence["exit_code"] == 0 and not evidence["timed_out"] and not evidence["worktree_changed"]
        and not evidence.get("inconclusive")
    ))


def _verify_checks(rows, revisions, sequences):
    ids = set()
    added = {}
    for row in rows:
        _need(_text(row["id"]) and row["id"] not in ids and _text(row["check_id"]) and _text(row["reason"]))
        _need(row["boundary"] == "feature" or (row["boundary"] == "ticket" and _text(row["ticket"])))
        ids.add(row["id"])
        added[row["id"]] = row["added_in"]
        _need(row["added_in"] in revisions and isinstance(row["attempts"], list))
        for attempt in row["attempts"]:
            _verify_attempt(attempt, revisions)
            _need(revisions.index(attempt["plan_revision"]) >= revisions.index(row["added_in"]))
            sequences.append(attempt["sequence"])
        _need(all(before["sequence"] < after["sequence"] for before, after in zip(
            row["attempts"], row["attempts"][1:]
        )))
        last = row["attempts"][-1] if row["attempts"] else {"status": "pending", "evidence": None}
        _need(row["status"] == last["status"] and row["evidence"] == last["evidence"])
    _need(sorted(sequences) == list(range(1, len(sequences) + 1)))
    return added


def _verify_routes(rows, revisions, sequences):
    last = 0
    for row in rows:
        _need(type(row["sequence"]) is int and row["sequence"] > last)
        last = row["sequence"]
        sequences.append(last)
        _need(_text(row["step"]) and _text(row["boundary"]) and row["kind"] in _ROUTE_KINDS)
        _need(row["ticket"] is None or _text(row["ticket"]))
        _need(_text(row["selected"]) and _text(row["by"]) and isinstance(row["reason"], str))
        _need(row["plan_revision"] in revisions)


def _verify_changes(rows, revisions, sequences):
    last = 0
    for row in rows:
        _need(type(row["sequence"]) is int and row["sequence"] > last)
        last = row["sequence"]
        sequences.append(last)
        _need(_hash(row["digest"]) and row["class"] in _CHANGE_CLASSES and row["outcome"] in _CHANGE_OUTCOMES)
        _need(row["by"] in _CHANGE_BY and isinstance(row["summary"], str))
        _need(_hash(row["old_revision"], _SHA) and (row["new_revision"] is None or _hash(row["new_revision"], _SHA)))
    return {row["digest"] for row in rows}


def read_progress(run_state):
    """Return the decoded checkpoint, None before opt-in, or ValueError for inconsistent evidence."""
    raw = run_state.get(KEY)
    if raw is None:
        return None
    try:
        data = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
        version = data["version"]
        _need(type(version) is int and version in (1, 2))
        _need(_text(data["mode"]) and _text(data["next_action"]) and _text(data["path"]))
        _need(_hash(data["flow_digest"]) and _hash(data["commands_digest"]))
        _need(data["spec_digest"] is None or _hash(data["spec_digest"]))
        _need(_hash(data["initial_revision"], _SHA) and _hash(data["plan_revision"], _SHA))
        _need(isinstance(data["revisions"], list) and isinstance(data["checks"], list))
        revisions = [data["initial_revision"]]
        sequences = []
        for event in data["revisions"]:
            _need(event["old_revision"] == revisions[-1] and _hash(event["new_revision"], _SHA))
            _need(event["new_revision"] not in revisions and _text(event["reason"]))
            _need(isinstance(event["added"], list) and type(event["sequence"]) is int)
            _need(bool(event["added"]) or (version == 2 and _hash(event.get("change"))))
            _need(version == 2 or "change" not in event)
            _need(not sequences or sequences[-1] < event["sequence"])
            sequences.append(event["sequence"])
            revisions.append(event["new_revision"])
        _need(revisions[-1] == data["plan_revision"])
        if version == 2:
            _need(type(data["auto"]) is bool)
            _need(all(isinstance(data[key], list) for key in ("routes", "changes", "pending")))
            _need(all(isinstance(item, dict) for item in data["pending"]))
            _verify_routes(data["routes"], revisions, sequences)
            digests = _verify_changes(data["changes"], revisions, sequences)
            _need(all(event["change"] in digests for event in data["revisions"] if "change" in event))
        added = _verify_checks(data["checks"], revisions, sequences)
        for event in data["revisions"]:
            _need(event["added"] == [name for name in added if added[name] == event["new_revision"]])
    except (AttributeError, KeyError, IndexError, RecursionError, TypeError, ValueError) as err:
        raise ValueError("invalid Block Flow evidence") from err
    return data
