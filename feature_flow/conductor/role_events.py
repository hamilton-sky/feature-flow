"""Record opaque external job identities without logging prompt or reply text."""

import hashlib
import os


def _key(ws, part):
    phase = ws.get("phase")
    subject = ws.get("ticket") or ws.get("num")
    base = ws.get("test_base") if phase == "test" else ws.get("base")
    key = (ws.all.get("role_generation", "0"), ws.phase_key(), subject, base,
           ws.get("test_attempt"), ws.get("final_round"), ws.lane, part)
    return hashlib.sha256(repr(key).encode("utf-8")).hexdigest()


def assigned(ws, count):
    if os.environ.get("FLOW_ROLE_DISPATCH") == "local":
        return
    retry = any(ws.num(key) > 1 for key in ("attempt", "review_attempt", "test_attempt", "ask_attempt"))
    for part in range(count):
        ws.log("ROLE-ASSIGNED %s %s" % (_key(ws, part), "retry" if retry else "initial"))


def returned(ws, *, rejected=False, part=0):
    if os.environ.get("FLOW_ROLE_DISPATCH") != "local":
        ws.log("ROLE-RETURNED %s %s" % (_key(ws, part), "rejected" if rejected else "received"))
