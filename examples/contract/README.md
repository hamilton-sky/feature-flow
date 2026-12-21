# Contract examples

Synthetic, public fixtures for [tests/contract/run_contract.py](../../tests/contract/run_contract.py) and the
[integration contract](../../docs/integration-contract.md). They hold no secrets and call no model or network.

| File | Use |
|---|---|
| `worker.py` | Offline worker for `--launcher fake:<path>`. Answers every role; `CONTRACT_WORKER_MODE` (`noop`, `limit`, `ask`) and `CONTRACT_WORKER_ROUTE` change its behavior. |
| `plans/one-ticket/` | A one-ticket plan. |
| `plans/two-story/` | A plan with two stories (`readers`, `writers`) of two tickets each. |
| `check.py` | The project check both plans and the Quick scenarios run. It prints TAP so the gate counts it as test evidence. |

`{python}` in a plan's `commands.md` is replaced with the runner's interpreter when the plan is copied into a
temporary repository.
