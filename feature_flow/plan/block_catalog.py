"""Read-only authoring catalog for the reviewed Block Flow v1 contract."""

import json
from copy import deepcopy
from functools import lru_cache
from graphlib import CycleError, TopologicalSorter
from importlib.resources import files
from itertools import islice


_MAX_ISSUES = 1024


class BlockValidationUnavailable(RuntimeError):
    """The optional Draft 2020-12 validator could not be imported."""


_ROUTE_WORDS = ("build", "stop")
_TICKET_FACTS = ("level", "touches", "ticket_field", "failures", "attempt", "check", "consult")


def _data(version=1):
    return files(__package__) / "block_data" / {2: "v2", 3: "v3"}.get(version, "v1")


def _read(resource):
    return json.loads(resource.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _block_schemas():
    resources = sorted((_data() / "blocks").iterdir(), key=lambda resource: resource.name)
    return {
        resource.name[:-len(".schema.json")]: _read(resource)
        for resource in resources if resource.name.endswith(".schema.json")
    }


@lru_cache(maxsize=1)
def _block_schemas_v2():
    resources = sorted((_data(2) / "blocks").iterdir(), key=lambda resource: resource.name)
    return {
        resource.name[:-len(".schema.json")]: _read(resource)
        for resource in resources if resource.name.endswith(".schema.json")
    }


@lru_cache(maxsize=1)
def _block_schemas_v3():
    resources = sorted((_data(3) / "blocks").iterdir(), key=lambda resource: resource.name)
    return {
        resource.name[:-len(".schema.json")]: _read(resource)
        for resource in resources if resource.name.endswith(".schema.json")
    }


def _versioned_blocks(version):
    """Map each block name to (schema, step version) for a catalog version."""
    blocks = {name: (schema, 1) for name, schema in _block_schemas().items()}
    if version in (2, 3):
        blocks.update({name: (schema, 2) for name, schema in _block_schemas_v2().items()})
    if version == 3:
        blocks.update({name: (schema, 3) for name, schema in _block_schemas_v3().items()})
        blocks = {name: (_overlaid(name, schema), step_version) for name, (schema, step_version) in blocks.items()}
    return dict(sorted(blocks.items()))


def _overlaid(name, schema):
    """The version 3 schema of a block that takes a context: a copy with the property added."""
    from feature_flow.plan import block_context
    return block_context.with_context(schema) if name in block_context.BLOCKS else schema


def catalog_list(version=1):
    """Return descriptions of the packaged blocks (v1 unless version is 2)."""
    return {
        "blocks": [
            {"type": name, "version": step_version, "description": schema["description"]}
            for name, (schema, step_version) in _versioned_blocks(version).items()
        ]
    }


def catalog_get(name, version=1):
    """Return the schemas and a fillable step scaffold for a block (v1 unless version is 2)."""
    schema, step_version = _versioned_blocks(version).get(name, (None, 1))
    if schema is None:
        raise ValueError("Unknown Block Flow v%d block: %s" % (version if version in (2, 3) else 1, name))
    inputs = {key: value for key, value in schema.items() if key != "x-resultSchema"}
    return {
        "input_schema": deepcopy(inputs),
        "result_schema": deepcopy(schema["x-resultSchema"]),
        "description": schema["description"],
        "scaffold": {
            "id": name,
            "type": name,
            "version": step_version,
            "inputs": deepcopy(schema["examples"][0]),
            "reason": "Describe why this step is needed.",
        },
    }


def sample_flow():
    """Return the packaged example flow."""
    return _read(_data() / "examples" / "export.flow.json")


@lru_cache(maxsize=3)
def _validator(version=1):
    try:
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
    except ImportError as exc:
        raise BlockValidationUnavailable(
            "Block Flow validation requires jsonschema. Install the extra with "
            "`python -m pip install 'feature-flow-cli[blocks]'` using the Python that runs Feature Flow."
        ) from exc

    flow = _read(_data(version) / "flow.schema.json")
    schemas = list(_block_schemas().values())
    if version in (2, 3):
        schemas += _block_schemas_v2().values()
    if version == 3:
        schemas += _block_schemas_v3().values()
        from feature_flow.plan import block_context
        schemas = [block_context.with_context(s) if s["title"] in block_context.BLOCKS else s for s in schemas]
    # Registry() rejects retrieval of references outside the supplied resources.
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema))
        for schema in (flow, *schemas)
    )
    return Draft202012Validator(flow, registry=registry)


def _decision_refs(condition):
    if "decision" in condition or "review" in condition:
        yield condition
    elif "not" in condition:
        yield from _decision_refs(condition["not"])
    else:
        for child in condition.get("all", condition.get("any", [])):
            yield from _decision_refs(child)


def _condition_keys(condition):
    for key, value in condition.items():
        yield key
        if key == "not":
            yield from _condition_keys(value)
        elif key in ("all", "any"):
            for child in value:
                yield from _condition_keys(child)


def _child_groups(step, v2):
    inputs = step["inputs"]
    if step["type"] == "when":
        return [(group, inputs.get(group, [])) for group in ("then", "otherwise")]
    if v2 and step["type"] in ("decide", "ask_human"):
        return [("options", [name for option in inputs["options"] for name in option.get("then", [])])]
    return [("steps", inputs.get("steps", []))]


def _graph(steps, v2=False, template=frozenset()):
    """Check ownership, dependencies and local references in schema-valid steps."""
    indexed = {step["id"]: step for step in steps}
    if len(indexed) != len(steps):
        return {}, [{"path": "$.steps", "code": "graph", "message": "Step IDs must be unique."}]

    paths = {step["id"]: "$.steps[%d]" % i for i, step in enumerate(steps)}
    owners, issues = {}, []

    def issue(step, message):
        issues.append({"path": paths[step], "code": "graph", "message": message})

    if v2 and "stop" in indexed:
        issue("stop", "A step may not be called stop: it is a route word.")
    for name, step in indexed.items():
        for group, children in _child_groups(step, v2):
            for child in children:
                if v2 and group != "steps" and child in _ROUTE_WORDS:
                    continue
                if child in owners and v2 and group == "options" and owners[child] == (name, group):
                    continue
                if child not in indexed or child in owners:
                    issue(name, "Unknown or multiply owned child: " + child)
                else:
                    owners[child] = (name, group)
    if v2:
        for name, step in indexed.items():
            owner = owners.get(name, (None,))[0]
            if "at" in step and owner not in template | {None} and indexed[owner]["type"] in ("when", "decide", "ask_human"):
                issue(name, "at is allowed only on a step no when, decide or ask_human owns.")

    deps = {name: step.get("needs", []) for name, step in indexed.items()}
    for name, needs in deps.items():
        for other in needs:
            if other not in indexed or owners.get(other) != owners.get(name):
                issue(name, "Dependency must be a step in the same scope: " + other)

    owner_deps = {child: [owner] for child, (owner, _) in owners.items()}
    dep_sorter = TopologicalSorter(deps)
    for sorter in (dep_sorter, TopologicalSorter(owner_deps)):
        try:
            sorter.prepare()
        except CycleError as exc:
            cycle = exc.args[1]
            issue(cycle[0], "Cycle: " + " -> ".join(cycle))
    if issues:
        return owners, issues

    ancestors = {}
    while dep_sorter.is_active():
        ready = dep_sorter.get_ready()
        for name in ready:
            ancestors[name] = set(deps[name])
            for dep in deps[name]:
                ancestors[name].update(ancestors[dep])
        dep_sorter.done(*ready)

    for name, step in indexed.items():
        inputs = step["inputs"]
        kind = step["type"]
        if kind == "review" and v2 and name not in template:
            if inputs["on_fail"] not in _ROUTE_WORDS:
                issue(name, "on_fail of an appended review must be build or stop.")
        elif kind == "review" and inputs["on_fail"] not in ancestors[name]:
            issue(name, "on_fail must name an earlier dependency in this scope.")
        if kind == "ask_human" or (v2 and kind == "decide"):
            choices = {option["id"] for option in inputs["options"]}
            if len(choices) != len(inputs["options"]):
                issue(name, "Choice IDs must be unique.")
            if "default" in inputs and inputs["default"] not in choices:
                issue(name, "default must name one of the options: " + inputs["default"])
        if kind == "when":
            for ref in _decision_refs(inputs["condition"]):
                source = ref.get("decision", ref.get("review"))
                source_kind = "ask_human" if "decision" in ref else "review"
                kinds = ("ask_human", "decide") if v2 and source_kind == "ask_human" else (source_kind,)
                if source not in ancestors[name] or indexed[source]["type"] not in kinds:
                    issue(name, "Condition requires a preceding %s step: %s" % (" or ".join(kinds), source))
                elif source_kind == "ask_human" and ref["choice"] not in {
                    option["id"] for option in indexed[source]["inputs"]["options"]
                }:
                    issue(name, "Unknown decision choice: " + ref["choice"])
            if v2 and step.get("at") == "after_tickets":
                for fact in sorted(set(_condition_keys(inputs["condition"])) & set(_TICKET_FACTS)):
                    issue(name, "A when at after_tickets cannot use the ticket fact: " + fact)
        if kind == "for_each_ticket" and inputs["lanes"] != "auto" and inputs["lanes"] > inputs.get("max_lanes", 4):
            issue(name, "Requested lanes exceed max_lanes.")
    return owners, issues


def _inspect(flow):
    checks = ["schema"]
    version = flow.get("version") if isinstance(flow, dict) else None
    v2 = version == 2
    v3 = version == 3
    validator = _validator(version if v2 or v3 else 1)
    try:
        issues = [
            {"path": error.json_path, "code": "schema", "message": error.message}
            for error in islice(validator.iter_errors(flow), _MAX_ISSUES)
        ]
    except RecursionError:
        issues = [{"path": "$", "code": "schema", "message": "Flow is too deeply nested to validate."}]
    owners = {}
    if not issues:
        checks.append("local_graph")
        if v2:
            from feature_flow.plan.block_modes import mode_flow

            owners, issues = _graph(flow["steps"], True, {step["id"] for step in mode_flow(flow["flow"])["steps"]})
            if not issues:
                from feature_flow.plan.block_floor import check

                checks.append("floor")
                issues = check(flow)
        elif v3:
            from feature_flow.plan.block_rules_v3 import check as rules

            owners, issues = _graph(flow["steps"], True)
            if not issues:
                checks.append("rules")
                issues = rules(flow)
            if not issues:
                from feature_flow.plan.block_floor import check as floor

                checks.append("floor")
                issues = floor(flow)
        else:
            owners, issues = _graph(flow["steps"])
    return owners, {"valid": not issues, "checks": checks, "issues": issues[:_MAX_ISSUES]}


def validate_flow(flow):
    """Return Draft 2020-12 and local graph findings for a v1 flow."""
    _, result = _inspect(flow)
    return result


def explain_flow(flow):
    """Preview a valid flow in declaration order or return its validation findings."""
    owners, result = _inspect(flow)
    if not result["valid"]:
        return result
    from feature_flow.plan import block_context

    preview = [
        {
            "id": step["id"],
            "type": step["type"],
            "owner": owners[step["id"]][0] if step["id"] in owners else None,
            "needs": list(step.get("needs", [])),
            "reason": step["reason"],
        }
        for step in flow["steps"]
    ]
    if flow.get("version") in (2, 3):
        for entry, step in zip(preview, flow["steps"]):
            entry["version"] = step["version"]
    for entry, step in zip(preview, flow["steps"]):
        text = block_context.context_of(step)
        if text is not None:
            entry["context"] = text
    return {"steps": preview}
