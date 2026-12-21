"""feature-flow report <feature>: what a run did, read from its log.

usage: feature-flow report <feature>
Reads .feature-flow/state/flow-<feature>.log (one `time,ticket,EVENT` line per step, the time in UTC) and prints, per
ticket, how many times it was built and reviewed and which checks failed, then the run's STOPs, resets
and handoffs, then plan vs reality (feature_flow/plan/reality.py): what each ticket planned to change next to what its
build changed. Read-only. It cannot see a trust-runner STOP (the runner stops before the conductor
logs anything): the session's own output shows those, so count them by hand.
"""

from feature_flow.commands.log_summary import (  # noqa: F401  (the code moved so the run's readers need not import this command)
    ACCEPTANCE_EVENTS, FAILS, RUN_EVENTS, USAGE, block_flow, main, render, summarize)
