"""Private, per-attempt exports. Optional reporting cannot change a delivery verdict."""

from io import StringIO
import json
import sys

from feature_flow.commands import delivery, drive_result, retro
from feature_flow.commands import log_summary as report
from feature_flow.infra import git, redaction, state
from feature_flow.plan import tickets
from feature_flow.verify import checks


def status(top, feature):
    source = checks.flow_status(None, feature, "--json", cwd=top)
    if not source.ok:
        raise ValueError("cannot read the current ticket inventory")
    data = json.loads(source.out)
    saved = delivery.read(top, feature)
    if not saved or not saved.get("approvals"):
        return data
    approved = saved["approvals"][-1]
    run = state.load(state.state_path(top / state.STATE_DIR, feature))
    scope = approved["approved_scope"]
    rows = {t["label"]: t for t in data["tickets"]}
    available = set(rows)
    parked = approved["obligations"]["parked"]
    head = git.commit_sha("HEAD", cwd=top)
    pending = [n for n in scope if n not in parked and (
        rows.get(n, {}).get("status") not in tickets.DONE or not run.get("ticket_pass." + n))]
    outstanding = []
    if pending:
        outstanding.append("tickets")
    if available != set(scope):
        outstanding.append("inventory")
    if not head or run.get("completion_head") != head or not run.get("completion_verified"):
        outstanding.append("verification")
    if approved["obligations"]["acceptance"] and (not head or run.get("accept_sha") != head):
        outstanding.append("acceptance")
    if not head or run.get("delivery_review_head") != head or any(run.get(k) for k in (
            "review_conflict", "review_correction", "deferred", "reviewed", "review_repairs")):
        outstanding.append("review")
    data.update(delivery_id=saved["delivery_id"], approved_scope=scope, baseline=saved["approvals"][0]["reviewed_revision"],
                missing_tickets=sorted(set(scope) - available), unapproved_tickets=sorted(available - set(scope)),
                pending_tickets=pending, outstanding=outstanding,
                ready_tickets=[n for n in pending if rows.get(n, {}).get("ready")],
                deferred_reviews=[s.split(":")[0] for s in run.get("deferred", "").split()],
                pending_conflict=bool(run.get("review_conflict") or run.get("review_correction")),
                pending_repair=bool(run.get("pending_fix")), repair_reviews=run.get("review_repairs", "").split(),
                obligations=approved["obligations"], amendments=len(saved["approvals"]) - 1)
    return data


def export(top, result):
    feature = result["feature"]
    folder = top / state.STATE_DIR
    target = folder / "exports" / result["delivery_id"] / str(result["attempt"])

    def warn(name):
        result.setdefault("warnings", []).append(name + " unavailable")
        result.setdefault("export_failures", []).append(name)  # the verdict stays what the decision saved
        print("feature-flow: optional %s unavailable" % name, file=sys.stderr)

    try:
        if target.resolve() != target:
            raise ValueError("redirected export folder")
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        result["reports"] = str(target.relative_to(top))
    except (ValueError, OSError, RuntimeError):
        warn("report directory")
        return
    try:
        fields = ("feature", "delivery_id", "attempt", "strategy", "delivery_base", "base", "scope", "verification",
                  "approval_digest", "approved_scope", "outcome", "evidence", "obligations", "next_action")
        drive_result.write_json(target / "outcome.json", redaction.public({k: result[k] for k in fields if k in result}))
    except Exception:
        warn("outcome.json")
    try:
        snapshot = retro._read(folder, feature)
    except Exception:
        warn("retrospective")
    else:
        for fmt, name in (("json", "retro.json"), ("markdown", "retro.md")):
            try:
                drive_result.write_text(target / name, retro.render(snapshot, fmt) + "\n")
            except Exception:
                warn(name)
    if not result.get("driver_result"):
        return
    try:
        drive_result.write_json(target / "status.json", redaction.public(status(top, feature)))
    except Exception:
        warn("status.json")
    try:
        out = StringIO()
        if report.main([feature], out=out, err=StringIO()) != 0:
            raise ValueError("engineering report incomplete")
        drive_result.write_text(target / "report.txt", redaction.diagnostic(out.getvalue()))
    except Exception:
        warn("report.txt")
