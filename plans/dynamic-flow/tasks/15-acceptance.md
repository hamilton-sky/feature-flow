# Prove the bar end to end

Type: task
Status: open
Blocked by: 03, 06, 07, 09, 10, 11, 12, 13, 14
Test first: no
Level: 1

The acceptance ticket. It changes no file: it runs the map's bar and records the results in the Answer.

Run the acceptance tests (`python3 -m unittest discover -s plans/dynamic-flow/acceptance -v`, which the tester wrote from spec.md before the first ticket) and `bash tests/run.sh`, and record in the Answer: each command's last line, each story's result (stories 1 to 10, with bar cases 1 to 7 named), and each failing test with its cause. Show that the golden recordings and the trusted runner are unchanged since 0.49.0 (`git diff --stat 814d790 -- tests/py/golden scripts/flow-trust.py` prints nothing). If anything fails, do not fix it here: record it. Once every ticket is resolved, the conductor runs the acceptance tests itself and turns each failure into a fix ticket.

## Not in this ticket

- Any change to the code, the tests, the docs or `plans/dynamic-flow/acceptance/`: the tickets before this one, and the fix tickets the conductor adds.

## Done when

- `bash tests/run.sh` prints `0 failed` and exits 0.
- The golden runs pass (`python3 -m unittest discover -s tests/py -p "test_golden.py"` prints `OK`), and the recordings and `scripts/flow-trust.py` match 814d790 (the check below exits 0 and prints nothing).
- The Answer records the acceptance run's last line and each story's result.

```check
# The conductor runs this block before review.
$ bash tests/run.sh
prints , 0 failed
$ python3 -m unittest discover -s tests/py -p "test_golden.py"
prints OK
$ git diff --exit-code --stat 814d790 -- tests/py/golden scripts/flow-trust.py
exit 0
```

## Reference

- map.md § Destination (the bar), spec.md § Goal and the bar, § Stories, § Acceptance tests

## Answer

