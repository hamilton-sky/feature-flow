# Follow-ups: orchestrator-depth

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## story review (left for later)

- 1. minor feature_flow/conductor/buildchecks.py (ticket 03): `kept()` skips the test-first check for any ticket with a logged `TESTFIRST-PASS` whose base sits after its failing-test commit. It does not require the ticket to be in a story. Restrict `kept` with `stories.active(c) and stories.of(c, ticket)`, or confirm the wider behaviour is intended. (no rule) (feature review)
- 2. minor feature_flow/conductor/storylevel.py (ticket 01): `reason()` falls back to "the ticket declares Level: 3" whenever the level note has no "raised because"; a ticket level 3 through `Review: full` or `Type: convert` gets wrong wording. Pass the declared reason through, or word the fallback as "declared level 3". (no rule) (feature review)
- 3. minor feature_flow/conductor/storylevel.py (ticket 01): `record` only adds entries and never removes them; a ticket rebuilt without its Sensitive path stays on the checklist and keeps the story strict. Overwrite the ticket's entry when it is judged again. (no rule) (feature review)
- 4. minor feature_flow/plan/tickets.py (ticket 02): `status_of_text` takes the first word, so "Status: resolved." (trailing punctuation) is no longer seen as resolved by `repair.resolved_changed`. Strip trailing punctuation. (no rule) (feature review)
- 5. minor feature_flow/conductor/stories.py (ticket 02): `handoffs` reads `Handoff:` lines from everything after `\n## Answer`, including later sections such as `## Review findings`. Cut the Answer at the next `\n## ` heading. (no rule) (feature review)
- 1. minor feature_flow/conductor/buildchecks.py (ticket 03): `kept()` applies to reopened tickets outside a story too. Add a `stories.active(c) and stories.of(c, ticket)` guard, or confirm the wider behaviour. (no rule) (feature review)
- 2. minor feature_flow/conductor/phases/build.py (ticket 02): touched outside the original Touches; named as the ticket's Extra file and the plan was repaired. Left as is. (no rule) (feature review)
