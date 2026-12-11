# Follow-ups: agent-context

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-schema-and-validation (left for later)

- 1. minor feature_flow/plan/block_catalog.py: _validator(3) and _versioned_blocks(3) overlay the context property by two different keys (schema title vs catalog name); they could drift if a title ever differs from its name. Use one source later. (no rule) (pair review)
- 2. minor feature_flow/plan/block_context.py: the pattern rejects \r, so CRLF-pasted context is refused. This matches the ticket, but tickets 06 and 07 should document it. (no rule) (pair review)
