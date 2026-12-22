"""Record opaque external job identities without logging prompt or reply text."""

import hashlib
from skywrights.infra import envvars


ATTEMPT = {"build": "attempt", "review": "review_attempt", "final": "review_attempt",
           "test": "test_attempt", "ask": "ask_attempt"}


def identity(ws, part=0):
    phase = ws.get("phase")
    subject = ws.get("ticket") or ws.get("num")
    base = ws.get("test_base") if phase == "test" else ws.get("base")
    story = ws.get("story_review").partition(" ")[0]
    key = (ws.all.get("role_generation", "0"), ws.phase_key(), subject, base, ws.get("test_attempt"),
           ws.get("final_round"), story, ws.all.get("story_round." + story), ws.get("review_sha"), ws.lane, part)
    return hashlib.sha256(repr(key).encode("utf-8")).hexdigest()


def assigned(ws, count):
    if envvars.get("role_dispatch") == "local":
        return
    counter = ATTEMPT.get(ws.get("phase"))
    retry = counter is not None and ws.num(counter) > 1
    for part in range(count):
        ws.log("ROLE-ASSIGNED %s %s" % (identity(ws, part), "retry" if retry else "initial"))


def returned(ws, *, rejected=False, part=0):
    if envvars.get("role_dispatch") != "local":
        ws.log("ROLE-RETURNED %s %s" % (identity(ws, part), "rejected" if rejected else "received"))


def scout(owner, slot, *, returned=False, plan_key=None):
    """Scout slots belong to the pending role or planning brief, outside its main role slots."""
    if envvars.get("role_dispatch") == "local":
        return
    parent = plan_key if plan_key is not None else identity(owner)
    key = hashlib.sha256(repr(("scout", parent, int(slot))).encode("utf-8")).hexdigest()
    owner.log("ROLE-RETURNED %s received" % key if returned else "ROLE-ASSIGNED %s scout" % key)
