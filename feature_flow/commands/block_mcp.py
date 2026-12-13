"""Local MCP transport for the read-only block operations."""

import json
from functools import partial

from feature_flow.commands import block_api, block_mcp_write
from feature_flow.commands.block_mcp_schemas import OUTPUT_SCHEMAS
from feature_flow.plan.block_catalog import catalog_list


def _server(top, write=False):
    from jsonschema import Draft202012Validator, ValidationError
    from mcp import types
    from mcp.server import Server

    def error_result(error):
        payload = error.as_dict()
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(payload, indent=2, allow_nan=False))],
            structuredContent=payload,
            isError=True,
        )

    server = Server("feature-flow-blocks")
    text = {"type": "string"}
    # Let the shared flow validator report invalid JSON document shapes, as the CLI does.
    flow_input = {"flow": {"description": "The inline JSON value to inspect."}}
    version = {"version": {"enum": [1, 2, 3], "description": "The catalog version; 3 serves the interpreter blocks."}}
    feature_input = {"feature": {"type": "string", "description": "The project's feature name."}}
    operations = {
        "list": ("List the block types of a catalog version (default 1).", dict(version), catalog_list),
        "get": ("Show the schemas and scaffold for a block type.", {"type": text, **version}, block_api.get_block),
        "profiles": ("Discover built-in specialties or a feature plan's local profiles.", feature_input,
                     partial(block_api.profiles, top)),
        "mode": ("Show a built-in mode as a flow definition (v1, or the v3 template with version 3).",
                 {"mode": text, **version}, block_api.get_mode),
        "validate": ("Validate an inline v1 flow document.", flow_input, block_api.validate),
        "explain": ("Preview an inline flow's steps, ownership and dependencies.", flow_input, block_api.explain),
        "book": ("List the book of blocks: its chapters in order, with their pages (version 3 adds the program chapters).",
                 dict(version), block_api.book),
        "page": ("Read one page of the book: parameters, a valid example flow, its ratchet class and evidence.",
                 {"page": text, **version}, block_api.book),
        "progress": (
            "Read recorded run progress for a feature.",
            feature_input,
            partial(block_api.read_evidence, "progress", top),
        ),
        "replay": (
            "Read a feature's recorded execution timeline.",
            feature_input,
            partial(block_api.read_evidence, "replay", top),
        ),
        "consultations": (
            "Read a feature's recorded consultations.",
            feature_input,
            partial(block_api.read_evidence, "consultations", top),
        ),
    }
    table = {action: (description, properties,
                      [] if action == "profiles" else [key for key in properties if key != "version"], handler, True)
             for action, (description, properties, handler) in operations.items()}
    names = {action: f"blocks_{action}" for action in table}
    table["drive_status"] = ("Read where a drive run is: its last progress lines, last wake and handoff state.",
                             feature_input, ["feature"], partial(block_api.drive_status, top), True)
    names["drive_status"] = "drive_status"  # the one tool that keeps its bare name
    if write:
        table.update(block_mcp_write.tools(top))
    tools = []
    calls = {}
    for action, (description, properties, required, handler, read_only) in table.items():
        name = names.get(action, f"blocks_{action}")
        schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
        tools.append(types.Tool(
            name=name,
            description=description,
            inputSchema=schema,
            outputSchema=OUTPUT_SCHEMAS[action],
            annotations=types.ToolAnnotations(
                readOnlyHint=read_only, openWorldHint=False, **({} if read_only else {"destructiveHint": False})),
        ))
        calls[name] = (handler, Draft202012Validator(schema))

    @server.list_tools()
    async def list_tools():
        return tools

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        try:
            if name not in calls:
                raise block_api.BlockCommandError("unknown_tool", f"Unknown block tool: {name}")
            handler, validator = calls[name]
            validator.validate(arguments)
            return handler(**arguments)
        except ValidationError as exc:
            return error_result(block_api.BlockCommandError("usage", exc.message))
        except block_api.BlockCommandError as exc:
            return error_result(exc)

    return server


async def _serve_stdio(top, write):
    from mcp.server.stdio import stdio_server

    server = _server(top, write)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def run(top, write=False):
    import asyncio

    asyncio.run(_serve_stdio(top, write))
