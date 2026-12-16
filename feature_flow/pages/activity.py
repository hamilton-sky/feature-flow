"""A small, literal summary of the last handoff. Never pass commands, prompts or logs to the graph."""

from pathlib import Path

from feature_flow.plan import block_progress


_PHASE = {"build": "Building", "review": "Reviewing", "final": "Final review", "test": "Writing acceptance tests",
          "ask": "Consulting", "merge": "Awaiting merge"}


def _work(item):
    if item["status"] == "waiting_for_human":
        return "Answer needed"
    if item["status"] == "review_failed":
        return "Review failed"
    if item["status"] == "waiting_for_conductor":
        return "Reply recorded"
    return _PHASE[item["phase"]]


def summary(flow, titles, remaining, requires_flow=False):
    """Both views use the same evidence priority and the same condition for keeping a watch open."""
    active = flow["conductor"]
    pending = flow.get("pending", {})
    checks = flow["checks"]
    lanes, assignments = [], {}
    verified = flow["state_integrity"] == "matched_runner_manifest"

    def ticket(number):
        if not isinstance(number, str) or not number.isdecimal():
            return ""
        return " · " + (number + " " + " ".join(titles.get(number, "").split())[:96]).rstrip()

    for item in active:
        if item["ticket"]:
            assignments[item["ticket"]] = _work(item)
        if item["lane"] is not None:
            lanes.append("Lane %s · %s%s" % (item["lane"], _work(item), ticket(item["ticket"])))

    attention = [a["ticket"] for a in active if a["ticket"] and a["status"] in ("waiting_for_human", "review_failed")]

    def card(now, why, action, tone="active", watch=True):
        if active and not verified:
            why = "Unverified record. " + why
        return dict(now=now, why=why, next=action, tone=tone, lanes=lanes, assignments=assignments,
                    attention=attention, watch=watch)

    if flow["status"] == "unknown":
        return card("Run state unavailable", "The saved evidence could not be verified.",
                    "Inspect the run state and runner manifest before relying on checks.", "attention")
    failed = next((c for c in checks if c["status"] in ("failed", "interrupted")), None)
    human = next((a for a in active if a["status"] == "waiting_for_human"), None)
    rejected = next((a for a in active if a["status"] == "review_failed"), None)
    if human:
        why = "A question is waiting for you"
        if human["lane"] is not None:
            why += " on lane %s" % human["lane"]
        if failed:
            why += ". A check also needs attention"
        return card("Your answer is needed" + ticket(human["ticket"]), why + ".",
                    "Reply under Consulted (user) in the ticket and commit your answer.", "attention")
    if failed:
        return card("Check %s · %s" % (failed["status"], failed["check_id"]),
                    "The last verification attempt did not pass" + ticket(failed.get("ticket")) + ".",
                    "Inspect the check output, fix the cause and rerun it.", "attention")
    if pending.get("decisions"):
        decision = pending["decisions"][0]
        if decision["kind"] == "ask_human":
            return card("Your decision is needed" + ticket(decision["ticket"]), "The next step depends on your choice.",
                        "Review the options in Flow and reply with your choice.", "attention")
        return card("Agent decision pending" + ticket(decision["ticket"]), "A specialist must choose the next step.",
                    "Wait for the decision to be recorded in Flow.")
    if pending.get("change"):
        return card("Change awaiting approval", "A proposed change would alter this run.",
                    "Review the proposal in Flow and approve or discard it.", "attention")
    if rejected:
        return card("Review failed" + ticket(rejected["ticket"]), "The last recorded review requested changes.",
                    "Check the findings and run status before continuing.", "attention")
    running = next((c for c in checks if c["status"] == "running"), None)
    if running:
        return card("Running check · " + running["check_id"], "Verification is in progress" + ticket(running.get("ticket")) + ".",
                    "Wait for the result before moving on.")
    if active:
        item = active[0]
        why = item["reason"]
        if item["status"] == "waiting_for_review" and item["role"] == "pair reviewer":
            why = "The change needs both a specification review and a code review."
        if flow["status"] == "unavailable" and verified:
            why = "Last recorded handoff. " + why
        return card(_work(item) + ticket(item["ticket"]), why, item["next_action"])
    queued = next((c for c in checks if c["status"] == "pending"), None)
    if queued:
        return card("Check pending · " + queued["check_id"], "A required check has no result yet.",
                    "Advance the run to start verification.")
    if requires_flow and flow["status"] != "available":
        return card("Verification unavailable", "This plan requires checks with no saved results.",
                    "Inspect the run before signing off.", "attention")
    if not remaining and titles and flow["status"] == "available":
        return card("Build complete", "All tickets are closed and recorded checks passed.",
                    "Review the changes and the run record.", "done", False)
    if not remaining:
        return card("Tickets closed", "No active handoff or verification result is recorded.",
                    "Review the ticket answers before signing off.", "idle", False)
    return card("%d open ticket%s" % (remaining, "" if remaining == 1 else "s"),
                "No current handoff is recorded.", "See ticket status and dependencies below.", "idle")


def for_graph(top, feature, folder, rows):
    plan = Path(folder).parent
    flow = block_progress.collect(top, feature, plan_folder=plan)
    titles = {t["label"]: t["title"] for t in rows}
    remaining = sum(t["status"] not in ("resolved", "parked") for t in rows)
    return summary(flow, titles, remaining, (plan / "flow.json").is_file())
