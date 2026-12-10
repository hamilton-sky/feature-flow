# Prove the bar end to end

Type: task
Status: open
Blocked by: 11, 12
Test first: no
Level: 1

Run the map's bar. Do not change code in this ticket: if something fails, say which story or test and stop for a re-plan (a fix ticket is written by the conductor when the acceptance run fails).

- `bash tests/run.sh` prints `0 failed`, and `python3 tests/py/test_golden.py` compares every recording equal (no recording changed: `git status` shows nothing under `tests/py/golden/`).
- The bar's second half is the acceptance suite: a `flow.json` that moves the tester after ticket 1, adds a consult before review and makes the acceptance run an explicit block runs in that order (stories 2, 3 and 4). The conductor runs `python3 -m unittest discover -s plans/flow-interpreter/acceptance -v` itself once every ticket is resolved; record its result in the Answer.
- Record in the Answer: the number passed by `tests/run.sh`, the acceptance test count, and any follow-up.

## Not in this ticket

- Any code or doc change.

## Done when

- `bash tests/run.sh` prints `0 failed`.
- `python3 tests/py/test_golden.py` compares equal to every recording, and nothing under `tests/py/golden/` is modified.

```check
# The conductor runs this block before review.
$ bash tests/run.sh
prints 0 failed
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ python3 -c "import subprocess; o = subprocess.run(['git', 'status', '--porcelain', '--', 'tests/py/golden'], stdout=subprocess.PIPE, universal_newlines=True).stdout; print('golden clean', o.strip() == '')"
prints golden clean True
```

## Reference

- map.md (the bar), spec.md (Goal and the bar; Acceptance tests)

## Answer

