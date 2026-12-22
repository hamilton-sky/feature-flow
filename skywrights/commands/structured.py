"""Claude JSON transport. The existing role and engineering contracts remain authoritative."""
import json
from pathlib import Path
import re
import tempfile

from skywrights.commands import routing
from skywrights.plan import routing as plan_routing
from skywrights.conductor import contract
from skywrights.conductor.policy import engineering
from skywrights.infra import envvars

ROLES = {"feature-planner": "planner", "plan-reviewer": "plan-reviewer",
         "ticket-reviewer": "reviewer", "ticket-builder": "builder"}
STRING = {"type": "string"}
ACTIONS = ["proceed", "inform", "defer", "ask", "block"]
FIELDS = {k: STRING for k in ("summary", "reason", "evidence", "alternatives", "impact", "recommendation", "kind")}
FIELDS["reason"] = dict(STRING, description="One brief sentence. Aim for 160 characters. Maximum 400.")
FIELDS["action"] = {"type": "string", "enum": ACTIONS}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["body", "engineering", "status", "evidence", "verdict", "ask"],
    "properties": {
        "body": STRING, "evidence": STRING,
        "status": {"type": "string", "enum": list(contract.STATUSES)},
        "engineering": {"type": "array", "items": {"type": "object", "properties": FIELDS,
                        "required": ["action", "summary", "reason"], "additionalProperties": False}},
        "verdict": STRING, "ask": STRING,
    },
}
GUIDE = """
Return exactly one JSON object, no prose outside it. Encode the requested final lines as fields.
body contains all findings, reasoning and role-specific lines, excluding status, engineering,
evidence, ask and verdict lines. evidence is one nonempty line. status is the lowercase status.
verdict is the exact full terminal PLAN:, PLAN-REVIEW: or REVIEW: line, empty for builders or blocked.
ask is the consultation role or an empty string. engineering is an array of objects, empty if none.
Use only action, summary and reason for inform/proceed. For defer also include kind. For block also
include evidence. For ask also include evidence, alternatives, impact and recommendation. Each value
must be a short printable string of at most 400 characters. Never omit a required stop or finding.
"""
CONTROL = re.compile(r"^\s*(?:STATUS|ENGINEERING|ASK|EVIDENCE|PLAN|PLAN-REVIEW|REVIEW|ANSWER)\s*:", re.I)


ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "route": {"type": "string", "enum": list(plan_routing.ROUTES[1:])},
        "scope": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Individual repository-relative file names, no directories or glob patterns.",
        },
        "risk": {"type": "string", "enum": ["low", "normal", "high"]},
        "reason": {"type": "string"},
        "consult": {"type": "string", "enum": list(routing.CONSULTANTS)},
        "question": {"type": "string"},
    },
    "required": ["route", "scope", "risk", "reason"],
    "additionalProperties": False,
}


def assessment(facts):
    if isinstance(facts, dict) and facts.get("consult") is None and facts.get("question") is None:
        facts.pop("consult", None)
        facts.pop("question", None)
    encoded = json.dumps(facts, ensure_ascii=False)
    routing.assessment(encoded)  # Keep the engine's strict validation, including consultation requests.
    props = ROUTE_SCHEMA["properties"]
    if (
        set(facts) - set(props)
        or not set(ROUTE_SCHEMA["required"]).issubset(facts)
        or facts["route"] not in props["route"]["enum"]
        or facts["risk"] not in props["risk"]["enum"]
        or not isinstance(facts["scope"], list)
        or not all(isinstance(x, str) for x in facts["scope"])
        or not isinstance(facts["reason"], str)
        or not facts["reason"].strip()
        or ("question" in facts) != ("consult" in facts)
        or ("consult" in facts and facts["consult"] not in routing.CONSULTANTS)
    ):
        raise ValueError("routing_fields")
    return encoded


def configure(agent, definition, argv):
    if envvars.get("claude_structured") != "1":
        return
    if agent == "flow-scout" and definition["prompt"] == routing.ASSESS:
        schema = json.dumps(ROUTE_SCHEMA)
        definition["prompt"] += ("\nOnly one JSON object. consult is ONE string. Omit both consult and "
                                 "question unless a decision is missing. Schema: " + schema)
        argv[argv.index("--agents") + 1] = json.dumps({agent: definition})
        argv.extend(["--json-schema", schema])
        return
    if agent not in ROLES:
        return
    schema = json.dumps(SCHEMA)
    definition["prompt"] += GUIDE + schema
    if agent == "plan-reviewer" and envvars.get("plan_checklist") == "1":
        definition["prompt"] += "\nPut all 18 required CHECK lines in body. Keep the verdict only in verdict."
    if agent == "feature-planner":
        definition["prompt"] += ("\nFor multiple tickets put exactly one unbulleted line at column one in spec.md: "
                                 "Grouping: tickets <reason> or Grouping: stories <reason> with Story headers. "
                                 "Include ready and compatible counts, first start and shared path conflicts. "
                                 "Keep the verdict only in verdict. Never repeat terminal lines in body. "
                                 "Put all decisions in engineering. Preserve every blocker and question.")
    argv[argv.index("--agents") + 1] = json.dumps({agent: definition})
    argv.extend(["--json-schema", schema])


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate_field")
    return dict(pairs)


def payload(raw, role=None, *, diagnostics=None):
    envelope = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(envelope, dict) or envelope.get("is_error") is not False:
        raise ValueError("provider_failure")
    if "structured_output" in envelope:
        return envelope["structured_output"]
    if envelope.get("type") != "result" or envelope.get("subtype") != "success":
        raise ValueError("missing_output")
    body = envelope.get("result")
    if not isinstance(body, str):
        raise ValueError("missing_result")
    lines = body.strip().splitlines()
    if role == "planner" and "```json" in lines and lines[0] != "```json":
        # Retain explanatory prose as findings. Never select between competing answers.
        start = lines.index("```json")
        intro = "\n".join(lines[:start]).strip()
        if (lines[-1] != "```" or body.count("```") != 2 or len(intro) > 600
                or re.search(r"[{}\[\]:?]|~~~|\b(?:block(?:ed)?|failed|stop|reject(?:ed)?|ask|revise|invalid)\b",
                             intro, re.I)):
            raise ValueError("ambiguous_planner_response")
        data = json.loads("\n".join(lines[start + 1:-1]), object_pairs_hook=unique)
        if not isinstance(data, dict) or not isinstance(data.get("body"), str):
            raise ValueError("response_fields")
        if diagnostics is not None:
            diagnostics.append("planner_introduction")
        return dict(data, body=intro + "\n\n" + data["body"])
    if len(lines) >= 3 and lines[0] == '```json' and lines[-1] == '```':
        body = "\n".join(lines[1:-1])
    if role and not body.lstrip().startswith(("{", "[", '"', '```json')):
        return text_response(body, role, diagnostics=diagnostics)
    return json.loads(body, object_pairs_hook=unique)


def text_response(body, role, *, diagnostics=None):
    """Some named agents follow the original role format despite --json-schema.
    Require a complete, unambiguous terminal block. Never infer a decision from prose.
    """
    lines = body.strip().splitlines()
    # Named Claude agents can interleave live decision records with findings.
    # Only extract exact records before the first other control. Leave the
    # entire terminal block intact so extra decisions or verdicts still fail.
    findings, rows = [], []
    split = False
    for start, line in enumerate(lines):
        if line.startswith("ENGINEERING: "):
            rows.append(json.loads(line[len("ENGINEERING: "):], object_pairs_hook=unique))
        elif CONTROL.match(line):
            break
        else:
            if rows and line.strip():
                split = True
            findings.append(line)
    else:
        raise ValueError("missing_status" if rows else "missing_contract")
    footer = [line for line in lines[start:] if line.strip()]
    if not footer or not footer[0].startswith("STATUS: "):
        raise ValueError("missing_status")
    status = footer.pop(0)[len("STATUS: "):]
    ask = ""
    if footer and footer[0].startswith("ASK: "):
        ask = footer.pop(0)[len("ASK: "):]
    if not footer or not footer[0].startswith("EVIDENCE: "):
        raise ValueError("missing_evidence")
    evidence = footer.pop(0)[len("EVIDENCE: "):]
    if len(footer) > 1:
        raise ValueError("ambiguous_footer")
    verdict = footer[0] if footer else ""
    original = contract.parse(body, role)
    if original.status != status or (original.problem and status != "blocked"):
        raise ValueError("text_verdict_conflict")
    if len(engineering.reports(body, role)) != len(rows):
        raise ValueError("text_engineering_conflict")
    if split and diagnostics is not None:
        diagnostics.append("interleaved_engineering")
    return dict(body="\n".join(findings), status=status, evidence=evidence, ask=ask,
                verdict=verdict, engineering=rows)


def render(data, role):
    if not isinstance(data, dict) or set(data) != set(SCHEMA["required"]):
        raise ValueError("response_fields")
    for key in ("body", "status", "evidence", "verdict", "ask"):
        value = data[key]
        if not isinstance(value, str) or (key != "body" and value and not value.isprintable()):
            raise ValueError("invalid_" + key)
    if any(CONTROL.match(line) for line in data["body"].splitlines()):
        raise ValueError("ambiguous_body")
    status, verdict, ask = data["status"], data["verdict"], data["ask"]
    if status not in contract.ROLES[role].statuses or not data["evidence"].strip():
        raise ValueError("status_or_evidence")
    if (ask and (ask not in contract.TARGETS or status != "ask")) or (status == "ask" and not ask):
        raise ValueError("consultation_target")
    pattern = contract.ROLES[role].legacy
    if status == "blocked" or not pattern:
        if verdict:
            raise ValueError("unexpected_verdict")
    elif not pattern.fullmatch(verdict):
        raise ValueError("role_verdict")
    rows = data["engineering"]
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("engineering_shape")
    for row in rows:
        if not isinstance(row.get("action"), str) or row["action"] not in ACTIONS:
            raise ValueError("engineering_action")
        fields = {"action", "summary", "reason"}
        fields.update({"defer": ["kind"], "block": ["evidence"],
                       "ask": ["evidence", "alternatives", "impact", "recommendation"]}.get(row["action"], []))
        if set(row) != fields:
            raise ValueError("engineering_fields")
        for key, value in row.items():
            if not isinstance(value, str) or not value.strip() or len(value) > 400 or not value.isprintable():
                raise ValueError("engineering_" + key)
    lines = [data["body"]]
    lines.extend("ENGINEERING: " + json.dumps(row, ensure_ascii=False) for row in rows)
    lines.append("STATUS: " + status)
    if ask:
        lines.append("ASK: " + ask)
    lines.extend(["EVIDENCE: " + data["evidence"], verdict])
    text = "\n".join(lines).strip()
    parsed = contract.parse(text, role)
    if parsed.status != status or (parsed.problem and status != "blocked"):
        raise ValueError("verdict_conflict")
    if status == "blocked" and not rows:
        raise ValueError("missing_stop")
    if len(engineering.reports(text, role)) != len(rows):
        raise ValueError("hidden_reports")
    return text


def capture(agent, raw, reason):
    """Write only to an operator-provided private directory. Never print the provider payload."""
    location = envvars.get("private_diagnostics")
    if not location:
        return
    directory = Path(location)
    if not directory.is_absolute() or not directory.is_dir() or directory.is_symlink():
        raise ValueError("invalid private diagnostics directory")
    with tempfile.NamedTemporaryFile(dir=directory, prefix="response-", suffix=".json",
                                     mode="w", encoding="utf-8", delete=False) as out:
        json.dump(dict(role=agent, reason=reason, response=raw), out)


def correct_format(data, role):
    """Apply at most one presentation correction before full validation."""
    if not isinstance(data, dict):
        return data, None
    if role is None:
        if data.get("consult") is None and data.get("question") == "":
            return dict(data, question=None), "corrected_empty_question"
        return data, None
    body, verdict = data.get("body"), data.get("verdict")
    pattern = contract.ROLES[role].legacy
    if pattern and isinstance(body, str) and isinstance(verdict, str) and pattern.fullmatch(verdict):
        before, _, last = body.removesuffix("\n").removesuffix("\r").rpartition("\n")
        if last == verdict:
            return dict(data, body=before.removesuffix("\r")), "corrected_duplicate_verdict"
    rows = data.get("engineering")
    if isinstance(rows, list) and isinstance(body, str):
        for index, row in enumerate(rows):
            if not isinstance(row, dict) or row.get("action") != "inform":
                continue
            reason = row.get("reason")
            if not isinstance(reason, str) or not reason.isprintable() or not 400 < len(reason) <= 4096:
                continue
            # Keep the entire explanation in the private reply, and a sentence in the
            # short notice. Never shorten an authorization, deferral, stop or verdict.
            note = " [Full explanation in reply]"
            match = re.match(r"^(.{1,%d}[.!?])(?=\s)" % (399 - len(note)), reason)
            if match and match[1].strip(".!? "):
                updated = list(rows)
                updated[index] = dict(row, reason=match[1] + note)
                context = f"\nFull explanation for inform entry {index + 1}: {reason}"
                return dict(data, body=body + context, engineering=updated), "corrected_inform_reason"
    return data, None


def decode(agent, raw):
    try:
        role = None if agent == "flow-scout" else ROLES[agent]
        diagnostics = []
        data, correction = correct_format(payload(raw, role, diagnostics=diagnostics), role)
        text = assessment(data) if role is None else render(data, role)
        if correction or diagnostics or role is None:
            capture(agent, raw, correction or (diagnostics[0] if diagnostics else "routing"))
        return text
    except (ValueError, RecursionError, TypeError) as exc:
        code = str(exc) if re.fullmatch("[a-z_]+", str(exc)) else "invalid_json"
        if str(exc) == engineering.INVALID:
            code = "engineering_contract"
        capture(agent, raw, code)
        raise ValueError("Invalid structured response for " + agent + ": " + code) from None
