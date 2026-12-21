"""JSON Schema for the public block tool results."""

_TEXT = {"type": "string"}
_NULLABLE_TEXT = {"type": ["string", "null"]}
_INTEGER = {"type": "integer"}
_BOOL = {"type": "boolean"}
_VERSION = {"enum": [1, 2, 3]}
_SCHEMA = {"type": "object", "description": "A JSON Schema document."}


def _array(items):
    return {"type": "array", "items": items}


def _record(fields, *optional):
    return {"type": "object", "properties": fields, "required": [key for key in fields if key not in optional]}


def _choice(*variants):
    return {"type": "object", "oneOf": list(variants)}


_TEXTS = _array(_TEXT)
_VALIDATION = _record({
    "valid": _BOOL,
    "checks": _TEXTS,
    "issues": _array(_record({"path": _TEXT, "code": _TEXT, "message": _TEXT})),
})
_STEP = _record({
    "id": _TEXT, "type": _TEXT, "version": _VERSION, "inputs": {"type": "object"},
    "reason": _TEXT, "needs": _TEXTS,
}, "needs")
_PREVIEW = _record({
    "steps": _array(_record({
        "id": _TEXT, "type": _TEXT, "owner": _NULLABLE_TEXT, "needs": _TEXTS, "reason": _TEXT,
        "version": {"enum": [1, 2, 3]}, "context": _TEXT,
    }, "version", "context")),
})

_CHECKOUT = {"head": _TEXT, "checkout": _TEXT, "command_digest": _TEXT}
_EVIDENCE = _record({
    **_CHECKOUT, "exit_code": _INTEGER, "timed_out": _BOOL, "output": _TEXT,
    "output_truncated": _BOOL, "worktree_changed": _BOOL, "output_digest": _TEXT,
})
_NULLABLE_EVIDENCE = {"anyOf": [_EVIDENCE, {"type": "null"}]}
_ATTEMPT_STATUS = ["running", "passed", "failed", "interrupted"]
_ATTEMPT = {
    **_CHECKOUT, "sequence": _INTEGER, "plan_revision": _TEXT,
    "status": {"enum": _ATTEMPT_STATUS}, "evidence": _NULLABLE_EVIDENCE,
}
_REPAIR = {"old_revision": _TEXT, "new_revision": _TEXT, "sequence": _INTEGER, "reason": _TEXT, "added": _TEXTS}
_PLAN = {"mode": _TEXT, "plan_revision": _TEXT, "flow_digest": _TEXT}

_CHECKS = _array(_record({
    "id": _TEXT, "check_id": _TEXT, "reason": _TEXT, "boundary": {"enum": ["ticket", "feature"]},
    "ticket": _TEXT, "added_in": _TEXT, "status": {"enum": ["pending", *_ATTEMPT_STATUS]},
    "attempts": _array(_record(_ATTEMPT)), "evidence": _NULLABLE_EVIDENCE,
}, "ticket"))
_CONDUCTOR = _array(_record({
    "phase": _TEXT, "role": _TEXT, "status": _TEXT, "reason": _TEXT, "next_action": _TEXT,
    "ticket": _NULLABLE_TEXT, "lane": {"type": ["integer", "null"]},
}))
_HANDOFFS = _array(_record({
    **dict.fromkeys(("phase", "ticket", "role", "profile", "source", "reason", "plan_revision",
                     "handoff", "prompt_sha256"), _TEXT),
    "lane": _INTEGER, "focus": _TEXTS, "outcome": _record({"status": _TEXT, "evidence": _TEXT, "revision": _TEXT}),
}, "focus", "outcome"))
_ROUTE = {"sequence": _INTEGER, "step": _TEXT, "boundary": _TEXT, "ticket": _NULLABLE_TEXT, "selected": _TEXT,
          "by": _TEXT, "reason": _TEXT}
_CHANGE = {"sequence": _INTEGER, "digest": _TEXT, "class": _TEXT, "outcome": _TEXT, "by": _TEXT, "summary": _TEXT}
_PENDING = _record({
    "decisions": _array(_record({
        "step": _TEXT, "ticket": _NULLABLE_TEXT, "kind": _TEXT, "by": _TEXT, "options": _TEXTS,
        "default": _TEXT, "asked": _INTEGER,
    })),
    "change": {"anyOf": [_record({**dict.fromkeys(("digest", "class", "summary", "approve", "discard"), _TEXT)}),
                         {"type": "null"}]},
})
_FLOW = {
    "routes": _array(_record({**_ROUTE, "kind": _TEXT, "plan_revision": _TEXT})),
    "changes": _array(_record({**_CHANGE, "old_revision": _TEXT, "new_revision": _NULLABLE_TEXT})),
    "pending": _PENDING, "current_step": _NULLABLE_TEXT,
}
_EVENTS = _array(_choice(
    _record({"kind": {"const": "repair"}, **_REPAIR}),
    _record({"kind": {"const": "route"}, **_ROUTE, "route_kind": _TEXT}),
    _record({"kind": {"const": "change"}, **_CHANGE}),
    _record({
        "kind": {"const": "check"}, **_ATTEMPT, "step": _TEXT, "check_id": _TEXT,
        "ticket": _NULLABLE_TEXT, "reason": _TEXT,
    }),
))
_CONSULTATIONS = _array(_record({
    "id": _INTEGER, "ticket": _TEXT, "lane": _INTEGER, "from": {"enum": ["build", "review"]},
    "role": _TEXT, "question": _TEXT, "status": {"enum": ["pending", "advised", "user_required", "user_answered", "reset"]},
    "checkout": _TEXT, "answer": _TEXT, "why": _TEXT,
}))


def _history(fields, available, *optional):
    common = {"feature": _TEXT, "next_action": _NULLABLE_TEXT, **fields}
    return _choice(
        _record({**common, "status": {"const": "available"}, **available}, *optional),
        _record({**common, "status": {"enum": ["unavailable", "unknown"]}, "reason": _TEXT}, *optional),
    )


_PARAMETER = _record({"name": _TEXT, "type": _TEXT, "required": _BOOL, "description": _TEXT})
_RATCHET = {"enum": ["none", "stricter", "scope", "looser", "forbidden", None]}

_DIFF = _record({
    "mode": _TEXT, "class": {"enum": ["none", "stricter", "scope", "looser", "forbidden"]},
    "changes": _array(_record({"step": _NULLABLE_TEXT, "change": _TEXT, "class": _TEXT, "why": _TEXT})),
})

OUTPUT_SCHEMAS = {
    "list": _record({"blocks": _array(_record({"type": _TEXT, "version": _VERSION, "description": _TEXT}))}),
    "profiles": _record({"profiles": _array(_record({
        "role": _TEXT, "profile": _TEXT, "focus": _TEXTS, "source": {"enum": ["builtin", "plan"]},
    }))}),
    "get": _record({
        "input_schema": _SCHEMA, "result_schema": _SCHEMA, "scaffold": _STEP, "description": _TEXT,
    }),
    "mode": _record({"flow": _TEXT, "version": _VERSION, "steps": _array(_STEP)}),
    "book": _record({"chapters": _array(_record({
        "id": _TEXT, "title": _TEXT, "text": _TEXT, "pages": _array(_record({"id": _TEXT, "title": _TEXT})),
    }))}),
    "page": _record({
        "id": _TEXT, "title": _TEXT, "chapter": _TEXT, "block": _NULLABLE_TEXT,
        "version": {"type": ["integer", "null"]}, "purpose": _TEXT, "parameters": _array(_PARAMETER),
        "example": {"type": "object", "description": "A whole flow that passes blocks_validate."},
        "ratchet": _RATCHET, "evidence": _TEXT,
    }),
    "validate": _VALIDATION,
    "explain": _choice(_PREVIEW, _record({**_VALIDATION["properties"], "valid": {"const": False}})),
    "progress": _history(
        {"state_integrity": _TEXT, "conductor": _CONDUCTOR, "specialty_handoffs": _HANDOFFS, "checks": _CHECKS, "revisions": _array(_record(_REPAIR)), **_FLOW},
        {
            **_PLAN, "version": {"enum": [1, 2, 3]}, "path": _TEXT, "initial_revision": _TEXT,
            "commands_digest": _TEXT, "spec_digest": _NULLABLE_TEXT,
        },
        *_FLOW,
    ),
    "replay": _history({"events": _EVENTS}, _PLAN),
    "consultations": _record({
        "feature": _TEXT, "status": {"enum": ["available", "unavailable", "unknown"]},
        "entries": _CONSULTATIONS, "reason": _TEXT,
    }, "reason"),
    "diff": _choice(_DIFF, _record({**_VALIDATION["properties"], "valid": {"const": False}})),
    "drive_status": _record({
        "feature": _TEXT, "progress": _TEXTS, "wake": _NULLABLE_TEXT,
        "handoff": {"oneOf": [_record({
            "updated": _TEXT, "last_wake": _TEXT, "flow_edits": _TEXT, "stands": _TEXT, "followups": _TEXT,
        }), {"type": "null"}]},
    }),
    "pending": _PENDING,
    "save_draft": _record({"saved": {"const": True}, "path": _TEXT}),
    "propose": _record({
        "class": _TEXT, "digest": _TEXT, "outcome": {"enum": ["adopted", "pending", "refused"]},
        "lines": _TEXTS, "trust": _NULLABLE_TEXT,
    }),
    "decide": _record({"step": _TEXT, "pick": _TEXT, "lines": _TEXTS, "trust": _NULLABLE_TEXT}),
}
