"""The book of blocks: chapters and pages served from one source and rendered as a guide.

The source is block_data/v2/book.json, and block_data/v3/book.json for version 3. The parameters come from the block schemas, the
example is the mode's template plus the page's appended steps, and the ratchet class is
computed by the classifier, so none of them can drift from the code.
"""

import json
from copy import deepcopy
from functools import lru_cache
from importlib.resources import files

from feature_flow.plan import block_catalog, block_ratchet
from feature_flow.plan.block_modes import mode_flow
from feature_flow.plan.block_modes_v3 import mode_flow_v3

_CONTAINERS = {"tickets": "steps", "build-approved": "then"}


@lru_cache(maxsize=2)
def _book(version):
    """The version 2 book, or with version 3 that book followed by the program chapters and pages."""
    names = ("v2", "v3") if version == 3 else ("v2",)
    books = [json.loads((files(__package__) / "block_data" / name / "book.json").read_text(encoding="utf-8"))
             for name in names]
    return {key: [item for book in books for item in book[key]] for key in ("chapters", "pages")}


def _pages(version):
    return {item["id"]: item for item in _book(version)["pages"]}


def chapters(version=None):
    """Return the chapters in order, each with its pages' ids and titles (version 3 adds the program chapters)."""
    version = 3 if version == 3 else 2
    pages = _pages(version)
    return [
        {"id": chapter["id"], "title": chapter["title"], "text": chapter["text"],
         "pages": [{"id": ident, "title": pages[ident]["title"]} for ident in chapter["pages"]]}
        for chapter in _book(version)["chapters"]
    ]


def _kind(prop):
    if "enum" in prop:
        return "one of " + ", ".join(str(value) for value in prop["enum"])
    if "const" in prop:
        return "the value %s" % json.dumps(prop["const"])
    kind = prop.get("type")
    if isinstance(kind, list):
        return " or ".join(kind)
    if kind == "array":
        item = prop.get("items", {})
        inner = _kind(item) if item else ""
        return "array of %s" % inner if inner else "array"
    if kind:
        return kind
    variants = [_kind(item) for key in ("oneOf", "anyOf") for item in prop.get(key, [])]
    return " or ".join(dict.fromkeys(variants)) or "any value"


def _parameters(block, version):
    schema = block_catalog.catalog_get(block, version)["input_schema"]
    required = set(schema.get("required", []))
    return [
        {"name": name, "type": _kind(prop), "required": name in required,
         "description": prop.get("description", "")}
        for name, prop in schema["properties"].items()
    ]


def _example(source, version):
    flow = mode_flow_v3(source["mode"]) if version == 3 else mode_flow(source["mode"])
    flow["version"] = version
    flow["steps"] = flow["steps"] + deepcopy(source["steps"])
    for ident, needs in source.get("needs", {}).items():
        next(item for item in flow["steps"] if item["id"] == ident)["needs"] = list(needs)
    for ident, inputs in source.get("set_inputs", {}).items():
        next(item for item in flow["steps"] if item["id"] == ident)["inputs"].update(deepcopy(inputs))
    for ident, listed in source.get("listed", {}).items():
        step = next(item for item in flow["steps"] if item["id"] == ident)
        step["inputs"][_CONTAINERS[ident]] = step["inputs"][_CONTAINERS[ident]] + list(listed)
    for key in ("adopt", "unsafe"):
        if key in source:
            flow[key] = source[key]
    return flow


def page(page_id, version=None):
    """Return one page with parameters, a whole example flow and the ratchet class.

    A page id is found in the version 3 book unless version 1 or 2 limits the lookup to the version 2 book.
    """
    item = _pages(2 if version in (1, 2) else 3).get(page_id)
    if item is None:
        raise ValueError("Unknown book page: %s" % page_id)
    source = item["example"]
    flow_version = item.get("flow_version", 2)
    example = _example(source, flow_version)
    block = item["block"]
    template = mode_flow_v3(source["mode"]) if flow_version == 3 else mode_flow(source["mode"])
    ratchet = block_ratchet.classify(template, example)["class"] if block else None
    return {
        "id": item["id"], "title": item["title"], "chapter": item["chapter"],
        "block": block, "version": item["version"], "purpose": item["purpose"],
        "parameters": _parameters(block, item["version"]) if block else [],
        "example": example, "ratchet": ratchet, "evidence": item["evidence"],
    }


def render_markdown(version=3):
    """Return the whole book as Markdown. The same input gives the same text."""
    lines = [
        "# The book of blocks", "",
        "<!-- Generated from feature_flow/plan/block_data/v2/book.json and v3/book.json by `feature-flow blocks book --markdown`. Do not edit. -->",
        "",
        "How to compose a Block Flow, chapter by chapter. Each page gives a block's parameters,",
        "a whole example flow that passes `feature-flow blocks validate`, the ratchet class of adding it",
        "and the evidence it leaves. The same pages are served by `feature-flow blocks book [PAGE]`",
        "and over the MCP as `blocks_book` and `blocks_page`.", "",
    ]
    for chapter in chapters(version):
        lines += ["## %s" % chapter["title"], "", chapter["text"], ""]
        for entry in chapter["pages"]:
            item = page(entry["id"], 2 if version == 2 else 3)
            lines += ["### %s" % item["title"], "", "Page id: `%s`" % item["id"], "", item["purpose"], ""]
            if item["block"]:
                lines += ["Block: `%s` (version %d). Ratchet class of adding it: `%s`." % (
                    item["block"], item["version"], item["ratchet"]), ""]
                lines += ["Parameters:", ""]
                for param in item["parameters"]:
                    lines.append("- `%s` (%s, %s)%s" % (
                        param["name"], param["type"], "required" if param["required"] else "optional",
                        ": " + param["description"] if param["description"] else ""))
                lines.append("")
            lines += ["Evidence: %s" % item["evidence"], "", "Example:", "", "```json",
                      json.dumps(item["example"], indent=2, ensure_ascii=False), "```", ""]
    return "\n".join(lines).rstrip("\n") + "\n"
