# Follow-ups: agent-context

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-schema-and-validation (left for later)

- 1. minor feature_flow/plan/block_catalog.py: _validator(3) and _versioned_blocks(3) overlay the context property by two different keys (schema title vs catalog name); they could drift if a title ever differs from its name. Use one source later. (no rule) (pair review)
- 2. minor feature_flow/plan/block_context.py: the pattern rejects \r, so CRLF-pasted context is refused. This matches the ticket, but tickets 06 and 07 should document it. (no rule) (pair review)

## 02-ratchet (left for later)

- 1. minor feature_flow/plan/block_ratchet.py: `classify` returns `none` when a template step's `context` is a non-string, for example `['x']`. `_core_v3` drops the key and `context_of` returns None for non-strings, so it sees no change. `block_propose` runs `validate_flow` first and calls an invalid flow forbidden, so this is not reachable through propose. To be safe when `classify` is called alone, treat a present non-string context as a change in `_context_changes`. (no rule) (pair review)
- 2. minor tests/py/timings.json: it has no entry for `test_step_context_ratchet`. Refresh it with `python3 tests/shard.py time`. (rule: CONTRIBUTING.md: refresh `tests/py/timings.json` after adding a test file) (pair review)
- 3. minor tests/py/test_step_context_ratchet.py: the first test calls `classify(added, with_context(added, ident, "Another note."))` twice. Store the result once. (no rule) (pair review)

## 03-prompt-section (left for later)

- 1. minor feature_flow/conductor/step_context.py: `lookup` with `kind="scout"` and `key=None` matches scout steps that have no `inputs.phase`. Nobody calls it that way yet. Tickets 04 and 05 should always pass a phase, or `lookup` should return `""` for a scout with no key. (no rule) (pair review)

## 04-build-and-review-prompts (left for later)

- 1. minor feature_flow/conductor/step_context.py: `_nested` calls the private `interpreter._approved_v3` and re-reads the approved `flow.json` from git. `of` has just done the same through `program_for`, so a keyed lookup that finds nothing in the program reads it twice. Expose a public accessor, or keep the raw flow on the `Program`, instead of reaching into a private function. (no rule) (pair review)
- 2. minor feature_flow/conductor/step_context.py: `of(ws, ...)` is passed a conductor (`ws.c`) by every caller, but the parameter is still named `ws`. `learnings.md` records this, but the signature doesn't say it. Rename the parameter. (no rule) (pair review)

## 05-ask-scout-tester-prompts (left for later)

- 1. minor feature_flow/conductor/step_context.py: scout_phase returns None for any pending phase outside SCOUT_PHASES. of(c, "scout", None) then matches a scout step whose inputs.phase is also None. I did not verify that the schema forbids such a step. Skip the context call in planning.one_scout when scout_phase(ws) is None. (no rule) (pair review)
- 2. minor feature_flow/conductor/phases/ask.py: ask_step is cleared on escalation (line 86) and when an answer is consumed (line 221). One path is still open: a consult step sets ask_step, the consultant never answers, and the ask stops at max_retries. The id then stays set, and a later reactive ask would take the stale step's context instead of ticket-ask's. Reset ask_step in the non-escalating hand_out path when the ask is not from a consult step. (no rule) (pair review)

## 06-show-the-context (left for later)

- 1. minor feature_flow/plan/lint.py: `_context_warnings` flattens only `\r\n`, `\n` and `\r`. The context schema pattern (`block_context.PROPERTY`) still allows `\x85`, ` (pair review)

## 07-book-docs-release (left for later)

- 1. minor feature_flow/plan/block_data/v3/book.json: the ticket asked for one new page, `context`. The change also adds v3 `agent` and `review` pages, which is why guides/flow-book.md changed by about 800 lines. The extra pages are accurate and the block docs point to them, and the book tests pass. Leave them in, but note the scope in the release record. (no rule) (pair review)
- 2. minor tests/py/test_blocks_v3_surface.py: this file is outside the ticket's Touches line, but the edit was needed. Line 101 pinned the exact page list of `program-steps`, and the new `context` page changes that list. The edit is the minimum, `list(NEW) + ["context"]`, and the file passes. (no rule) (pair review)

## 09-acceptance-fixes-1 (left for later)

- 1. minor feature_flow/plan/block_ratchet.py: The new `continue` hides the `added` entry for any v3 step that classes `stricter` and has a string `context`. A context is only schema-valid on `agent`, `review`, `scout`, `tester` and `consult` steps. A registered check step carrying a stray `inputs.context` would also lose its `stricter` entry. This cannot weaken the ratchet, because the context entry is `looser`, which is the same or higher severity, so a caller gains no bypass. It would be tighter to test the step type, or to rely on validation rejecting the stray context. (no rule) (pair review)
- 2. minor tests/py/test_step_context_ratchet.py: The new branch is covered only by acceptance story 4, which lives outside the repo's `tests/` shards that `tests/run.sh` runs. A unit test in `tests/py/` for an appended `scout`, `consult` or `review` with a context would pin it. This is low risk because the ticket says `Test first: no`. (no rule) (pair review)

## feature review (left for later)

- 1. minor plans/agent-context/map.md (ticket 08): The 08 Decisions line records the failed first run (`FAILED (failures=3)`, `467 passed, 0 failed`). It does not record the final green state, which only ticket 09's line implies. The golden diff there is also measured against `428941c^`, not the plan base. Nothing is wrong in the code, because round 1 fixed the failure. - Optionally append the final `OK` and `0 failed` results to the Decisions line. (no rule) (feature review)
