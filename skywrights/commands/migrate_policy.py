"""The saved execution policy of a run paused by Feature Flow 0.75, in the shape 0.76 computes, for `skywrights migrate`.

0.75 saved `FLOW_*` keys; `run --resume` compares the saved policy to the one it computes now and stops when they differ.
`translate` renames what has a 0.76 equivalent (docs/commands-and-settings.md#from-075-settings) and drops a removed
key only when it was empty or at its built-in default, so a default 0.75 policy becomes exactly what a fresh 0.76 run
computes. A value someone set that 0.76 cannot reproduce (or cannot take from a saved run) is never dropped: `Refusal`.

`prepare` applies it to the delivery record, its attempts and the driver binding of every feature. The approval digest
covers the policy, so each digest changes; it is recomputed only after the old one and the parent chain verified, and the
new value replaces the old one in the run state and the result file, the only other places that name it.
"""

import json
import os
import re
from hashlib import sha256

from skywrights.commands import delivery

# 0.75 limits that 0.76 still takes from the user: the run flag and the drive-minutes setting
KEPT = {"FLOW_TICKETS_PER_SESSION": "tickets_per_session", "FLOW_DRIVE_MINUTES": "drive_minutes"}
# every other 0.75 limit: its 0.76 key (the mode or the built-in value decides it now) or None when it is gone
OTHER = {"FLOW_GATE_TIMEOUT": "gate_timeout", "FLOW_BUDGET": "budget", "FLOW_AGENT_TIMEOUT": "agent_timeout",
         "FLOW_SCOUTS": "scouts", "FLOW_MAX_REVIEW_ROUNDS": "max_review_rounds", "FLOW_MAX_RETRIES": "max_retries",
         "FLOW_REVIEWERS": "reviewers", "FLOW_BASE_GATE": "base_gate", "FLOW_GATE_FULL": "gate_full",
         "FLOW_FAST": "fast", "FLOW_BATCH": "batch", "FLOW_HEALTH": "health", "FLOW_RELAY": "relay",
         "FLOW_DEPTH_LOCK": "depth_lock", "FLOW_SMALL_FILES": "small_files", "FLOW_SMALL_LINES": "small_lines",
         "FLOW_ROUND_REVIEW": None, "FLOW_GATE": None, "FLOW_INTERNAL": None}
FLAGS = {"FLOW_CLAUDE_STRUCTURED": "claude_structured", "FLOW_PLAN_REVISIONS": "plan_revisions",
         "FLOW_PLAN_CHECKLIST": "plan_checklist", "FLOW_PLAN_DOCS_FIX": "plan_docs_fix"}
LIMITS = ("gate_timeout", "tickets_per_session", "budget", "agent_timeout", "scouts", "max_review_rounds", "max_retries",
          "reviewers", "review", "base_gate", "gate_full", "fast", "batch", "health", "relay", "depth_lock", "small_files",
          "small_lines", "drive_minutes")
# the 0.75 unattended settings: (0.76 key, the one value a 0.76 run can use, or None to keep the saved one)
UNATTENDED = {"FLOW_ON_ASK_USER": ("SKYWRIGHTS_ON_ASK_USER", None), "FLOW_ON_REPAIR": ("SKYWRIGHTS_ON_REPAIR", None),
              "FLOW_ON_REPLAN": (None, "stop"), "FLOW_REPAIR_MAX": ("repair_max", 3)}
SMOKE_NONE = sha256(b"").hexdigest()


class Refusal(Exception):
    """A saved setting that has no 0.76 equivalent."""


def old_shape(policy):
    return isinstance(policy, dict) and (any(key.startswith("FLOW_") for key in policy.get("limits") or {})
                                        or any(key.startswith("FLOW_") for key in policy.get("unattended") or {})
                                        or any(key in policy for key in FLAGS))


def translate(policy):
    """The 0.76 shape of a saved 0.75 execution policy; Refusal for a setting it cannot carry over."""
    new = {key: policy[key] for key in ("execution_mode", "launcher", "models")}
    for old, key in FLAGS.items():
        if policy.get(old) == "1":
            new[key] = "1"
        elif old in policy:
            raise Refusal("%s was %r in the approved policy" % (old, policy[old]))
    saved, limits = policy.get("limits") or {}, dict.fromkeys(LIMITS, "")
    for old, value in saved.items():
        if value in ("", None):
            continue
        key = KEPT.get(old)
        if key is None:
            raise Refusal("%s=%s was set for this run, and 0.76 has no setting for it (%s)" % (
                old, value, ("the %s setting now comes from the mode or its built-in value" % OTHER[old]) if OTHER.get(old)
                else "it was removed"))
        limits[key] = value
    new["limits"] = limits
    if policy.get("smoke_digest") != SMOKE_NONE:
        raise Refusal("FLOW_SMOKE was set for this run; put it in commands.md as `Smoke:` and approve the plan again")
    new["smoke_digest"] = SMOKE_NONE
    if policy.get("gate_inputs"):
        raise Refusal("FLOW_GATE_INPUTS=%s was set for this run, and 0.76 removed it" % policy["gate_inputs"])
    new["gate_inputs"] = None
    unattended = {}
    for old, value in (policy.get("unattended") or {}).items():
        key, only = UNATTENDED.get(old, (None, None))
        if old not in UNATTENDED or (only is not None and value != only):
            raise Refusal("%s=%s was set for this run, and 0.76 does not take it" % (old, value))
        if key:
            unattended[key] = value
    new["unattended"] = unattended
    return new


def _chain(saved):
    """Each approval's new digest, after the old digests and the parent chain verified."""
    previous, found = None, []
    for row in saved.get("approvals", []):
        body = {k: v for k, v in row.items() if k != "approval_digest"}
        if row.get("approval_digest") != delivery.digest(body) or row.get("parent_digest") != previous:
            raise Refusal("its delivery record does not verify (an approval digest or the chain of parents is wrong)")
        found.append(row["approval_digest"])
        previous = row["approval_digest"]
    return found


def _delivery(saved):
    """(new record, {old digest: new digest}) with every old-shaped policy and the digests that cover it rewritten."""
    old_digests = _chain(saved)
    mapping, rows, parent = {}, [], None
    for row in saved.get("approvals", []):
        row = dict(row, parent_digest=parent)
        if old_shape(row.get("execution_policy")):
            row["execution_policy"] = translate(row["execution_policy"])
        row["approval_digest"] = delivery.digest({k: v for k, v in row.items() if k != "approval_digest"})
        mapping[old_digests[len(rows)]] = parent = row["approval_digest"]
        rows.append(row)
    attempts = []
    for attempt in saved.get("attempts", []):
        attempt = dict(attempt)
        for key in ("approval_digest", "parent_digest"):
            if attempt.get(key) in mapping:
                attempt[key] = mapping[attempt[key]]
        if old_shape(attempt.get("execution_policy")):
            attempt["execution_policy"] = translate(attempt["execution_policy"])
        attempts.append(attempt)
    new = dict(saved, approvals=rows, attempts=attempts)
    if "latest" in saved:
        new["latest"] = attempts[-1] if attempts else None
    return new, mapping


def _text(value):
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def prepare(state):
    """(files, digests) for the state folder of a repository: {file name: new text} of the delivery records and driver
    bindings that hold a 0.75 policy, and {old digest: new digest}. Nothing is written. Refusal names the feature."""
    files, digests = {}, {}
    for name in sorted(os.listdir(state)) if os.path.isdir(state) else []:
        match = re.fullmatch(r"delivery-(.+)\.json", name)
        saved = _load(os.path.join(state, name)) if match else None
        if not isinstance(saved, dict) or not any(old_shape(r.get("execution_policy")) for r in
                                                   saved.get("approvals", []) + saved.get("attempts", [])
                                                   if isinstance(r, dict)):
            continue
        feature = match.group(1)
        try:
            new, mapping = _delivery(saved)
        except Refusal as err:
            raise Refusal("the run of %s is not migrated: %s. Finish it with the old version" % (feature, err))
        files[name] = _text(new)
        digests.update(mapping)
        binding = _load(os.path.join(state, "layout-%s.json" % feature))
        if isinstance(binding, dict) and new["approvals"]:
            last = new["approvals"][-1]
            binding.update({k: last[k] for k in ("execution_policy", "approval_digest", "parent_digest") if k in last})
            files["layout-%s.json" % feature] = _text(binding)
    return files, digests


def apply(state, files, digests):
    """Write prepare's files into the renamed state folder and put the new digests where the old ones are named."""
    for name, text in files.items():
        with open(os.path.join(state, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if not digests:
        return
    for name in sorted(os.listdir(state)):
        if not re.fullmatch(r"(flow-.+\.state|result-.+\.json)", name):
            continue
        path = os.path.join(state, name)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        new = text
        for old, fresh in digests.items():
            new = new.replace(old, fresh)
        if new != text:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
