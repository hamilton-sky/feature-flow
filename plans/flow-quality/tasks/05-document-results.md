# Introduce basic modes first and publish the measured comparison in docs

Type: task
Status: resolved
Blocked by: 01
Test first: no
Level: 1
Builder: docs
Acceptance: python3 -m unittest discover -s plans/flow-quality/acceptance -p test_read_the_evidence.py -v
Touches: README.md, docs/paired-benchmark.md, tests/py/test_release_and_links.py

Move the advanced Block Flow material below Modes. Keep the quick start clear and the existing absolute links to templates, specialties, routing, versions 2 and 3 and context accessible. Link the new `docs/paired-benchmark.md` with an absolute README URL and add a focused order and link regression.

Use ticket 01's runner and the operator's sanitized measurements only. The new local input is `.feature-flow/state/benchmark-results.json`. Explain how to repeat the trials, the two tasks and hidden scoring, tool and model versions or disclosed defaults, execution order and scope, timer boundaries, cache accounting and coverage. Reconcile the report's aggregate table with the source. Account for all eight attempts and separate errors, incomplete work, interventions and defects. Describe observed tradeoffs within each provider and the small sample's limitations. Do not extrapolate or fill gaps. If measurements are missing, report that dependency to the operator.

## Not in this ticket

- Paid execution belongs to the operator. No raw transcripts, local paths, tokens that grant access, external posting or user research changes.

## Done when

- `python3 tests/shard.py only test_release_and_links.py test_modes.py` prints `OK`, including README order and working absolute links.
- `python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json` prints `report matches` against the operator's eight measurements.
- Quick start and Modes precede advanced material. The report is reproducible and counts real outcomes, including any incomplete sessions and unknown usage.

```check
$ python3 tests/shard.py only test_release_and_links.py test_modes.py
exit 0
prints OK
$ python3 benchmarks/paired.py --check-report .feature-flow/state/benchmark-results.json
exit 0
prints report matches
needs operator-supplied sanitized trial results
```

## Reference

- Spec § Read the evidence and Interfaces. Existing field notes in `docs/field-run.md` are read-only.

## Answer

Commit 7357c8c moved Quick start and Modes ahead of the advanced Block Flow section and linked the measured pilot. The report discloses all three incomplete Claude attempts, the absence of human intervention and the limits of two small tasks. The offline check against the eight sanitized records printed `report matches`. All three reader acceptance cases passed.
