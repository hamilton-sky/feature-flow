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

A client discovers twelve read tools. Use `blocks_profiles` to list the specialties available to each role, optionally including a named feature’s custom profiles. Use `blocks_list` and `blocks_get` for block definitions and scaffolds, `blocks_mode` for templates, and `blocks_validate` and `blocks_explain` for flow documents. The three evidence tools are `blocks_progress`, `blocks_replay` and `blocks_consultations`. Two more read tools serve the book of blocks: `blocks_book` lists its chapters and pages, and `blocks_page` gives one page with its parameters, a valid example, its ratchet class and the evidence it leaves. The same text is rendered in [`guides/flow-book.md`](../guides/flow-book.md). `drive_status` (named without the `blocks_` prefix) says where a `drive` run is and what last woke the orchestrator, read from the progress log and the handoff file, never the session token. The server's project is chosen at startup. Clients pass a feature name or JSON flow document. To start with a working example, fetch the small template, validate it, and ask the server to explain it.

## Let an agent write, with `--write`

Add `--write` to the server's arguments to offer five more tools: `blocks_diff` (classify a flow against its template) and `blocks_pending` (a feature's waiting decisions and change), both read-only; `blocks_save_draft` (write a flow that validates into an existing draft folder, `.feature-flow/state/draft/<feature>/flow.json`, and nowhere else); `blocks_propose` (send a change to the running flow, as `blocks propose` does); and `blocks_decide` (record a role's pick for a `decide` step, as the conductor's `decide` does). `blocks_propose` and `blocks_decide` also take the run's `session` and `trust` arguments, the `FLOW_SESSION` token and the latest `FLOW_TRUST` digest, and run through the trusted runner; they return the runner's lines and a new `trust` value to carry into the next call. A wrong session, a pick by the wrong role or an attempt to record the user's pick is refused (`session_refused`, `wrong_role`, `user_decision`).

No tool approves or discards a change, and none records a user's `ask_human` pick. A waiting change is answered by the user in the terminal or chat with `blocks propose --approve` or `--discard`.

Without `--write` the adapter exposes read operations only. Launching agents, changing acceptance criteria and dispatching external writes are separate capabilities.
