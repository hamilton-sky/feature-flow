# Follow-ups: stories

What the run left for later: minor findings of passing reviews, the findings a level 2 ticket passed with after 2 review rounds, and Done when checks this host could not pass. Each is a candidate for a cleanup ticket.

## 01-flow-edit-level-and-stdlib-check (left for later)

- 1. minor tests/py/timings.json: no entry for the new test_stdlib_imports; CONTRIBUTING.md asks for a refresh after adding a test file. shard.py handles a missing entry (it balances the file by size), so nothing breaks - run `python3 tests/shard.py time` in a later ticket or at the end (no rule beyond CONTRIBUTING.md's refresh line). (pair review)
- 2. minor tests/py/test_stdlib_imports.py: the ALLOWED list is copied from tests/stdlib_imports.py, so the two can drift (an import added to the helper's list is not tested). Import ALLOWED from the helper instead (no rule). (pair review)
- 3. minor tests/stdlib_imports.py: a nonexistent path argument is reported as "cannot parse" and a path that is a non-.py file is read as Python; both fail closed, so no hole. Acceptable as is (no rule). (pair review)
- 4. minor feature_flow/conductor/workspace.py: methods are bound by class-attribute assignment (`base_level = levelcalc.base_level`), a style used nowhere else in the conductor; it works and keeps the "looked up on the class" behaviour, and the comment explains it (no rule). (pair review)
