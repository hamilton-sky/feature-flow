"""Validate and reconcile the numbered plan review, independently of provider transport."""

import re
from pathlib import Path

from skywrights.plan import tickets
from skywrights.infra import envvars

IDS = set(range(1, 19))
OPTIONAL = {11, 13, 15, 17, 18}
ROW = re.compile(r"CHECK\s+(\d{1,2})\s+(PASS|FAIL|NA)\s+(.+)", re.I)
GUIDE = """
Review all 18 numbered checks in guides/plan-review.md in one pass, even after a failure.
In the response body put exactly one line per check, in this format:
CHECK 01 PASS <specific evidence>
CHECK 02 FAIL <file, problem, smallest correction>
Use the actual outcome of each check. Use NA with a reason only for 11 (brainstorm),
13 (flow), 15 (stories), 17 (test-first) or 18 (mutation) when inapplicable.
For 15 still verify grouping. No bullets, headings or code fences on CHECK lines.
Recheck previous failures against the new files and mark each corrected check PASS with proof.
Any FAIL requires a negative plan verdict. Keep engineering escalations and the assigned
terminal decision separate from these rows. Never copy an example as a verdict.
"""


def enabled():
    return envvars.get("plan_checklist") == "1"


def parse(text, status, previous=None, *, required=()):
    """Return private per-check evidence and stable transitions, or reject an incomplete record."""
    rows = {}
    for line in tickets.live_lines(text):
        if not re.match(r"CHECK\s+\d", line.strip(), re.I):
            continue
        match = ROW.fullmatch(line.strip())
        if not match or not match[3].strip():
            raise ValueError("malformed checklist row")
        number, decision, evidence = int(match[1]), match[2].upper(), match[3].strip()
        row = {"decision": decision, "evidence": evidence}
        if number in rows and rows[number] == row:
            continue
        if number in rows or number not in IDS or (decision == "NA" and number not in OPTIONAL):
            raise ValueError("invalid checklist ID or disposition")
        rows[number] = row
    if any(rows.get(n, {}).get("decision") == "NA" for n in required):
        raise ValueError("mandatory check marked inapplicable")
    if set(rows) != IDS:
        raise ValueError("incomplete checklist")
    failed = {n for n, row in rows.items() if row["decision"] == "FAIL"}
    if status != ("fail" if failed else "done"):
        raise ValueError("checklist contradicts verdict")
    prior = {int(n) for n, row in (previous or {}).items() if row["decision"] == "FAIL"}
    if any(rows[n]["decision"] == "NA" for n in prior):
        raise ValueError("previous failure needs explicit resolution")
    return dict(checks=rows, remaining=sorted(prior & failed), corrected=sorted(prior - failed),
                new=sorted(failed - prior))


def complete(checks, *, required=()):
    """Require the positive private record again at the approval boundary."""
    if not isinstance(checks, dict) or set(checks) != {str(n) for n in IDS}:
        return False
    for key, row in checks.items():
        if not isinstance(row, dict) or not isinstance(row.get("evidence"), str) or not row["evidence"].strip():
            return False
        if row.get("decision") != "PASS" and not (int(key) in OPTIONAL and int(key) not in required and row.get("decision") == "NA"):
            return False
    return True


BROWSER = """
Browser draft checks
- In the last ticket's Done when check block run Build and the full Test exactly as configured,
  each with exit 0. A path-specific test is insufficient. Keep the tester-owned feature
  Acceptance runner in commands.md only, separate from ticket headers and check blocks.
- For real data, avoid exact counts that vary with time. Use a controlled fixture for any fixed
  count. Make each new acceptance case fail on the original product for the intended reason.
- For stale responses arm requestfinished and requestfailed for the specific old request before
  triggering cancellation. Use a page-side signal tied to processing that response. Frames alone
  do not suffice. A mutation must deliver the old response and fail the named product assertion.
- In map.md cite primary URLs alongside each relied-on API or tool, including Node test reporter
  fields, path.matchesGlob, npm ci and git archive where used. Add a needs line for a network
  install in each affected check. Keep proof helpers under approved test paths outside test globs.
  Catch setup failures, skips and unexpected assertion errors. Emit one unambiguous final result.
"""


def required(draft, graph):
    """Disallow inapplicable outcomes where the plan itself calls for the check."""
    checks = set()
    if (draft / "brainstorm.md").is_file():
        checks.add(11)
    if (draft / "flow.json").is_file():
        checks.add(13)
    if graph.story:
        checks.add(15)
    if "yes" in graph.tf.values():
        checks.add(17)
    if any(re.search(r"\bmutat(?:ion|ions|e|ed|ing)\b|\bmutant\b", body, re.I)
           for body in (Path(p).read_text(encoding="utf-8").partition("\n## Answer")[0] for p in graph.path.values())):
        checks.add(18)
    return checks
