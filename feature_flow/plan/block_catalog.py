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


def _data():
    return files(__package__) / "block_data" / "v1"


def _read(resource):
    return json.loads(resource.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _block_schemas():
    resources = sorted((_data() / "blocks").iterdir(), key=lambda resource: resource.name)
    return {
        resource.name[:-len(".schema.json")]: _read(resource)
        for resource in resources if resource.name.endswith(".schema.json")
    }


def catalog_list():
    """Return descriptions of the packaged v1 blocks."""
    return {
        "blocks": [
            {"type": name, "version": 1, "description": schema["description"]}
            for name, schema in _block_schemas().items()
        ]
    }


def catalog_get(name):
    """Return the schemas and a fillable step scaffold for a v1 block."""
    schema = _block_schemas().get(name)
    if schema is None:
        raise ValueError("Unknown Block Flow v1 block: %s" % name)
    inputs = {key: value for key, value in schema.items() if key != "x-resultSchema"}
    return {
        "input_schema": deepcopy(inputs),
        "result_schema": deepcopy(schema["x-resultSchema"]),
        "description": schema["description"],
        "scaffold": {
            "id": name,
            "type": name,
            "version": 1,
            "inputs": deepcopy(schema["examples"][0]),
            "reason": "Describe why this step is needed.",
        },
    }


def sample_flow():
    """Return the packaged example flow."""
    return _read(_data() / "examples" / "export.flow.json")


@lru_cache(maxsize=1)
def _validator():
    try:
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
    except ImportError as exc:
        raise BlockValidationUnavailable(
            "Block Flow validation requires jsonschema. Install the extra with "
            "`python -m pip install 'feature-flow-cli[blocks]'` using the Python that runs Feature Flow."
        ) from exc

    flow = _read(_data() / "flow.schema.json")
    # Registry() rejects retrieval of references outside the supplied resources.
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema))
        for schema in (flow, *_block_schemas().values())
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


def _graph(steps):
    """Check ownership, dependencies and local references in schema-valid steps."""
    indexed = {step["id"]: step for step in steps}
    if len(indexed) != len(steps):
        return {}, [{"path": "$.steps", "code": "graph", "message": "Step IDs must be unique."}]

    paths = {step["id"]: "$.steps[%d]" % i for i, step in enumerate(steps)}
    owners, issues = {}, []

    def issue(step, message):
        issues.append({"path": paths[step], "code": "graph", "message": message})

    for name, step in indexed.items():
        inputs = step["inputs"]
        groups = ("then", "otherwise") if step["type"] == "when" else ("steps",)
        for group in groups:
            for child in inputs.get(group, []):
                if child not in indexed or child in owners:
                    issue(name, "Unknown or multiply owned child: " + child)
                else:
                    owners[child] = (name, group)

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
        if kind == "review" and inputs["on_fail"] not in ancestors[name]:
            issue(name, "on_fail must name an earlier dependency in this scope.")
        if kind == "ask_human":
            choices = {option["id"] for option in inputs["options"]}
            if len(choices) != len(inputs["options"]):
                issue(name, "Choice IDs must be unique.")
        if kind == "when":
            for ref in _decision_refs(inputs["condition"]):
                source = ref.get("decision", ref.get("review"))
                source_kind = "ask_human" if "decision" in ref else "review"
                if source not in ancestors[name] or indexed[source]["type"] != source_kind:
                    issue(name, "Condition requires a preceding %s step: %s" % (source_kind, source))
                elif source_kind == "ask_human" and ref["choice"] not in {
                    option["id"] for option in indexed[source]["inputs"]["options"]
                }:
                    issue(name, "Unknown decision choice: " + ref["choice"])
        if kind == "for_each_ticket" and inputs["lanes"] != "auto" and inputs["lanes"] > inputs.get("max_lanes", 4):
            issue(name, "Requested lanes exceed max_lanes.")
    return owners, issues


def _inspect(flow):
    checks = ["schema"]
    validator = _validator()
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
    return {
        "steps": [
            {
                "id": step["id"],
                "type": step["type"],
                "owner": owners[step["id"]][0] if step["id"] in owners else None,
                "needs": list(step.get("needs", [])),
                "reason": step["reason"],
            }
            for step in flow["steps"]
        ]
    }
