"""Read-only projections of the five built-in modes into the Block Flow v1 schema.

The block inputs show the default path. Reasons carry legacy overrides and
dispatch details for which the authoring schema has no condition or action.
"""

from feature_flow.plan.modes import ORDER


def _step(name, kind, inputs, reason, *needs):
    step = {"id": name, "type": kind, "version": 1, "inputs": inputs, "reason": reason}
    if needs:
        step["needs"] = list(needs)
    return step


def _agent(name, role, guide, reason, *needs, access="read"):
    return _step(name, "agent", {"role": role, "guide": guide, "access": access}, reason, *needs)


def _decision(name, question, options, reason, *needs):
    return _step(name, "ask_human", {
        "question": question,
        "options": [{"id": key, "label": label} for key, label in options],
    }, reason, *needs)


def _gate(name, reason, *needs, cadence="each", checks=()):
    inputs = {"commands": ["Build", "Test", "Lint"], "cadence": cadence}
    if cadence == "batch":
        inputs["batch_size"] = 3
    if checks:
        inputs["checks"] = list(checks)
    return _step(name, "gate", inputs, reason, *needs)


def _chain_checks(names, after):
    reasons = {
        "floor-guard": "Protect the approved plan, tests and verification settings.",
        "footprint": "Check the diff against approved Touches paths when present.",
        "done-when": "Run the ticket's declared checks when present.",
        "ticket-acceptance": "Run mapped acceptance tests when available, retaining skips and product-owner rulings.",
        "test-first": "When required by the ticket, prove the test failed before the fix.",
    }
    checks = []
    for name in names:
        checks.append(_step(name, "run_check", {"check_id": name}, reasons[name], after))
        after = name
    return checks


def _boundary_review(pair):
    # The reviewed graph contract requires rework targets to live in the same
    # scope. Reviewer dispatch within this branch cannot target the outer build.
    dispatch = ["boundary-review"]
    if pair:
        reviewers = [
            _step("boundary-review", "parallel", {"steps": ["quality", "spec"], "limit": 2},
                  "In serial scheduling, run quality and specification reviewers side by side. A lane uses one."),
            _agent("quality", "ticket-reviewer", "review-quality", "Probe the boundary and assess quality."),
            _agent("spec", "ticket-reviewer", "review", "Check the ticket's scope and specification."),
        ]
    else:
        reviewers = [_agent("boundary-review", "ticket-reviewer", "review-single",
                            "One reviewer checks specification and quality and probes the boundary.")]
    return [
        _step("review-style", "when", {
            "condition": {"ticket_field": "Review", "equals": "full"},
            "then": ["full-spec", "full-quality"], "otherwise": dispatch,
        }, "Use the approved Review field. A failed ticket review goes back to its builder within the level's "
           "round cap. The outer builder is beyond this branch's rework scope.", "boundary-gate"),
        _agent("full-spec", "ticket-reviewer", "review", "Check specification before quality."),
        _agent("full-quality", "ticket-reviewer", "review-quality", "Give the ticket its separate quality pass.",
               "full-spec"),
        *reviewers,
    ]


def _build_steps(mode):
    checkpointed = mode in ("small", "feature")
    paired = mode in ("feature", "careful")
    default_lanes = {"feature": ("auto", 4), "careful": ("auto", 2)}.get(mode, (1, 1))
    per_session = {"fix": 4, "small": 6, "feature": 4, "careful": 3}[mode]
    settings = {"lanes": default_lanes[0], "max_lanes": default_lanes[1]}
    if mode == "small":
        settings["batch_size"] = 5
    reason = (
        f"Build ready tickets and hand off after {per_session} tickets by default for a person. "
        "Agent-driven runs hand off only with an explicit ticket limit. A legacy plan without Lanes uses one lane. "
        "An approved lane setting or FLOW_LANES can override the default. "
        "Dispatch a tester before the build when the plan names an Acceptance command and tests are due. "
        "Run the approved final Acceptance command when present. The approved Gate line can change cadence. "
        "Gate: off unsafe keeps the floor guard and footprint and calls for immediate review."
    )
    if mode == "fix":
        reason += " The diagnosis shortcut creates exactly one ticket."
    if mode == "small":
        reason += " Batch independent eligible tickets in serial fast scheduling with the gate on."
    base = []
    if paired:
        base.append(_gate("base-gate", "Run the approved full gate once before the tester or first ticket. "
                          "A red base stops the run. The legacy gate also reads Typecheck, Security and path checks."))
    work = [
        _step("smoke", "command", {"name": "Smoke", "timeout_seconds": 1800},
              "Run the plan's smoke check before work when configured. A failure stops the build handoff."),
        _agent("build", "ticket-builder", "debug" if mode == "fix" else "build",
               "Implement and commit the approved ticket. "
               + ("Scouts are off by default." if mode == "small" else
                  "Code and web scouts can help eligible first attempts when enabled."),
               "smoke", access="workspace"),
    ]
    tail = "build"
    if checkpointed:
        work.append(_step("quick-gate", "gate", {"commands": ["Build", "Quick", "Lint"], "cadence": "each"},
                          "Run the quick gate only when the plan has a usable Quick command. "
                          "A small batch can run its gate once for the batch.", tail))
        tail = "quick-gate"
    else:
        note = ("Use the approved full gate on every ticket, including the plan's Typecheck, Security and path checks."
                if mode == "careful" else
                "Use the approved ticket gate, including Typecheck, Security and path checks. "
                "Quick can substitute for Test before the last ticket or session boundary.")
        work.append(_gate("ticket-gate", note, tail))
        tail = "ticket-gate"
    names = ["floor-guard", "footprint"]
    if not checkpointed:
        names += ["done-when", "ticket-acceptance"]
    work.extend(_chain_checks(names + ["test-first"], tail))

    if checkpointed:
        work.append(_step("boundary", "when", {"condition": {"level": 3}, "then": ["boundary-gate", "review-style"]},
                          "Use effective level after the diff, including Sensitive paths and required raises. "
                          "Lower or unlevelled tickets defer their own full checks and review to the checkpoint.",
                          "test-first"))
        finalize = [
            _gate("boundary-gate", "A level 3 ticket keeps the approved full gate and its own mapped checks.",
                  checks=("done-when", "ticket-acceptance")),
            *_boundary_review(paired),
        ]
    else:
        work.append(_step("ticket-review", "review", {
            "reviewers": 2 if paired else 1, "rounds": "by-level", "scope": "ticket", "on_fail": "build",
        }, "Review the checked change. Review: full uses sequential specification and quality passes. "
           "Unlevelled tickets normally use those passes too, with a single pass for eligible small changes. "
           + ("A lane uses one reviewer for an ordinary leveled ticket." if paired else
              "Ordinary leveled tickets use one reviewer."), "test-first"))
        finalize = []

    end = []
    checkpoint_checks = ("done-when", "ticket-acceptance")
    if mode == "feature":
        work += [
            _gate("checkpoint", "After three deferred tickets, run their full gate and checks at HEAD before "
                  "selecting another ready ticket.", "boundary", cadence="batch", checks=checkpoint_checks),
            _agent("checkpoint-review", "ticket-reviewer", "review-feature",
                   "When the batch checkpoint completes, one reviewer reads the round before another ready ticket "
                   "starts. A failure opens a new fix ticket for the next checkpoint.", "checkpoint"),
        ]
        end.append(_gate("remainder-checkpoint", "Run the full gate and deferred checks for any remaining tickets "
                         "at HEAD. Skip when no tickets are deferred.", "tickets", cadence="end",
                         checks=checkpoint_checks))
    elif mode == "small":
        end.append(_gate("checkpoint", "Run the full gate and deferred checks at HEAD after the last ticket. "
                         "Skip when no tickets are deferred.", "tickets", cadence="end", checks=checkpoint_checks))
    if checkpointed or paired:
        note = ("Review the deferred tickets at the end when there are any." if mode == "small" else
                "Review the completed round when it contains deferred or already reviewed tickets.")
        end.append(_step("feature-review", "review", {
            "reviewers": 1, "rounds": 3, "scope": "feature", "on_fail": "tickets",
        }, note + " On failure the conductor opens a fix ticket and schedules it before reviewing again.",
            end[-1]["id"] if end else "tickets"))

    settings["steps"] = [step["id"] for step in work]
    prerequisites = ("base-gate",) if base else ()
    tickets = _step("tickets", "for_each_ticket", settings, reason, *prerequisites)
    return [*base, tickets, *end, *work, *finalize], [step["id"] for step in [*base, tickets, *end]]


def _build_flow(mode):
    steps, roots = _build_steps(mode)
    if mode == "fix":
        planning = [
            _agent("diagnose", "ticket-builder", "debug", "Reproduce the bug and identify its cause before editing."),
            _decision("diagnosis-approval", "Build the diagnosed fix?",
                      [("approve", "Build the fix"), ("edit", "Revise the diagnosis"), ("stop", "Diagnosis only")],
                      "A diagnosis-only request stops here. A changed diagnosis needs approval before the one-ticket "
                      "plan is written.", "diagnose"),
        ]
    else:
        note = {
            "small": "Start from the approved brief. Skip the brainstorm and the independent plan-review handoff.",
            "feature": "Start from the approved brief, with a brainstorm first when the idea needs options.",
            "careful": "Start from the approved brief. Offer a brainstorm and plan acceptance tests and mappings.",
        }[mode]
        planning = [_agent("plan", "feature-planner", "plan", note, access="workspace")]
        if mode != "small":
            planning.append(_agent("plan-review", "plan-reviewer", "plan-review", "Review the draft plan independently.",
                                   "plan"))
        planning.append(_decision("plan-approval", "Build the reviewed plan?" if mode != "small" else "Build the plan?",
                                  [("approve", "Build the plan"), ("revise", "Revise the plan")],
                                  "The guided workflow waits for approval unless the session is unattended.",
                                  planning[-1]["id"]))
    approval = planning[-1]["id"]
    enter = _step("build-approved", "when", {"condition": {"decision": approval, "choice": "approve"}, "then": roots},
                  "Start the build of the approved plan. Already frozen plans enter at the build stage.", approval)
    return [*planning, enter, *steps]


def _explore_flow():
    steps = [
        _decision("setup", "Which mode should follow exploration if the idea goes ahead?",
                  [("feature", "Feature, the default"), ("careful", "Careful")],
                  "The guided setup chooses the eventual build mode, plus brainstorm type, scouts and helpers."),
        _agent("explore", "flow-web", "brainstorm", "Scout existing approaches and inform the exploration verdict.",
               "setup"),
        _decision("go-no-go", "Proceed with the idea?", [("go", "Go"), ("no-go", "No-go")],
                  "When the brainstorm type is Explore, No-go stops here and leaves no brief. Go continues to a "
                  "brief. Other brainstorm types hand off the chosen option.", "explore"),
    ]
    for mode in ("feature", "careful"):
        handoff = mode + "-planning"
        steps += [
            _step(mode + "-on-go", "when", {"condition": {"all": [
                {"decision": "go-no-go", "choice": "go"}, {"decision": "setup", "choice": mode},
            ]}, "then": [handoff]}, f"Take the brief into {mode} planning only after Go.", "setup", "go-no-go"),
            _agent(handoff, "feature-planner", "plan", f"Hand the brief to the {mode} planner. Its plan approval "
                   "controls the build. An already frozen Mode: explore plan uses standard build settings.",
                   access="workspace"),
        ]
    return steps


def mode_flow(mode):
    """Return a fresh JSON flow describing the selected built-in mode."""
    if mode not in ORDER:
        raise ValueError(f"Unknown mode {mode!r}. Choose from {', '.join(ORDER)}.")
    return {"flow": mode, "version": 1, "steps": _explore_flow() if mode == "explore" else _build_flow(mode)}
