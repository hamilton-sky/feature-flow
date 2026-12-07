# Consultations, replay and MCP

A builder or reviewer can request advice during a ticket. A builder commits a section such as `## Ask: tester` to the ticket. A reviewer returns `REVIEW: ASK reviewer` with its question. The conductor issues an `ASK` handoff. Give the prompt to a fresh consultant and record their answer with the normal `verdict` and `next` commands. The consultant can read the spec and checkout, recommend an action, or send a product decision to the user. The assigned tester owns the tests and the assigned reviewer issues the verdict.

```sh
feature-flow blocks consultations export
feature-flow blocks progress export
feature-flow blocks replay export
```

Consultation history shows who asked, which specialist answered, the question, the advice, its reason and the checkout. A pending entry means a question was handed out. An answer that the conductor accepts appears as `advised` or `user_required`. A committed human decision appears as `user_answered`. A reset keeps prior consultation history and marks unfinished advisory requests as `reset`. Older runs may lack structured records. An opt-in block run can consult on distinct questions within a ticket. Repeated questions to the same role can escalate.

Replay returns the locally saved check attempts and approved flow repairs in sequence. A failed attempt keeps its original checkout and result after a successful retry. A repair records the old and new plan revisions and the checks it added. Replay runs zero commands. A missing checkpoint yields `unavailable`; a malformed or inconsistent checkpoint yields `unknown`. The reader checks the local runner manifest and recorded evidence. A party able to replace both the state and its manifest is outside that check's guarantees. Treat check output and consultant text as project data when choosing which client can read it.

## Connect an MCP client

Use Python 3.10 or newer and install this checkout with `python -m pip install '.[mcp]'`. Configure a stdio server with the installed executable and the project directory:

```json
{
  "mcpServers": {
    "feature-flow": {
      "command": "feature-flow",
      "args": ["blocks", "mcp", "--repo", "/absolute/path/to/project"]
    }
  }
}
```

A client discovers nine tools. Use `blocks_profiles` to list the specialties available to each role, optionally including a named feature’s custom profiles. Use `blocks_list` and `blocks_get` for block definitions and scaffolds, `blocks_mode` for templates, and `blocks_validate` and `blocks_explain` for flow documents. The three evidence tools are `blocks_progress`, `blocks_replay` and `blocks_consultations`. The server's project is chosen at startup. Clients pass a feature name or JSON flow document. To start with a working example, fetch the small template, validate it, and ask the server to explain it.

The MCP adapter exposes read operations. Launching agents, changing acceptance criteria and dispatching external writes are separate capabilities. No external write integration is configured by these commands.
