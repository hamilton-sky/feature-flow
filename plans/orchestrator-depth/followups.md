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

## story review (left for later)

- 1. minor feature_flow/conductor/depth.py (tickets 04 and 05): a level 3 ticket known only from the measured diff is not seen by the floor until after its build, so before that `depth s lighten` twice on a strict story can log `DEPTH s light->lightest`; once measured, `current()` clamps the story to light, so the review runs at light while the log says lightest. Rare corner; fix by making `floor()` read the same level 3 source `current()` clamps with, re-read at `begin_review`. (no rule) (feature review)
- 2. minor feature_flow/commands/drive.py (ticket 06): `call_timeout` parses with `int()`, accepting `1_0` and negatives (negative treated as 0); `settings._env_int` does the same. No change needed. (no rule) (feature review)
- 3. minor feature_flow/conductor/stories.py (ticket 04): inline `from feature_flow.conductor import depth` imports and the `numbers = _numbers` alias work around a circular import; worth a one-line note. (no rule) (feature review)
- 1. minor feature_flow/commands/drive.py (ticket 06): a negative FLOW_GATE_TIMEOUT is treated like 0 (30 minutes). Harmless. (no rule) (feature review)
- 2. minor feature_flow/conductor/phases/build.py (ticket 05): the second send_back in Build.judge (level 3 Gate, Done when and acceptance path) has no re-tighten call; the ticket asks only for the quick-check path. (no rule) (feature review)

## 07-docs-skills-release-and-the-bar (left for later)

- 1. minor docs/speed.md:57: the "four depths" bullet ends with a trailing space left from the removed "A level 3 ticket is built alone" sentence - strip it. (no rule) (pair review)
- 2. minor docs/speed.md (Orchestrator depth): the reason is described as "one line", but depth.py requires printable text of 2 to 4096 characters and refuses a reason starting with `re-tighten:`. Add the 4096 cap and the reserved prefix to the doc. (no rule) (pair review)

## feature review (left for later)

- 1. minor plans/orchestrator-depth/map.md (ticket 08): the 08 line says "2 known TEST WRONG failures recorded". After commit 45fed12 changed the two ruled-wrong tests, the acceptance run prints `OK`, so the line is stale. Update it to say the acceptance run is now OK. (no rule) (feature review)
- 2. minor plans/orchestrator-depth/acceptance/test_story_1_level_3_tickets_share_the_story_build.py (ticket 08): the test edits follow the product owner's ruling, make the tests more realistic and weaken no check. (no rule) (feature review)
